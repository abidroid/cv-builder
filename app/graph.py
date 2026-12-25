"""The LangGraph graph: which step runs when, for both paths.

Each node reads the shared `CVState`, calls one agent step and returns only the
fields it changed; LangGraph merges them and saves the state after every step.
The agents do the thinking; this file only connects them.

The graph pauses in two places with ``interrupt()``: after every question, and
for the profile review. To continue, call it again with the same thread_id and
``Command(resume=...)``. If a model call failed instead, call it with ``None``:
the finished steps, including the user's answer, are already saved.
"""

from collections import Counter
from collections.abc import Callable
from datetime import date
from typing import Any, Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from app.agents.analyst import analyse_gaps, analyse_job, parse_cv
from app.agents.interviewer import (
    ask_next_slot,
    next_step,
    plan_slots,
    read_answer,
    write_questions,
)
from app.exceptions import NotAJobDescriptionError
from app.llm import StructuredLLM
from app.schemas.activity import ActivityEntry, RecordActivity
from app.schemas.profile import CandidateProfile, ContactInfo
from app.schemas.state import CVState

# Returns a new client per step, so each client's call log belongs to one step.
LLMFactory = Callable[[], StructuredLLM]
Update = dict[str, Any]

# What an interview turn can change.
_INTERVIEW_FIELDS = (
    "profile",
    "slots",
    "current_question",
    "questions_asked",
    "offtopic_in_a_row",
    "history",
)


class Nodes:
    """The graph's steps, with the models and the activity log they need."""

    def __init__(self, haiku: LLMFactory, sonnet: LLMFactory, record: RecordActivity) -> None:
        """Keep what the nodes need.

        Args:
            haiku: Makes the Analyst's model.
            sonnet: Makes the Interviewer's model.
            record: Saves one line of the activity log.
        """
        self._haiku = haiku
        self._sonnet = sonnet
        self._record = record

    async def _log(
        self, state: CVState, agent: str, step: str, decision: str, llm: StructuredLLM
    ) -> None:
        """Write one activity line, adding up the calls the step made.

        Args:
            state: Supplies the session id.
            agent: e.g. ``Analyst``.
            step: e.g. ``gap analysis``.
            decision: Ids and counts only, never text from the user.
            llm: The client used for this step only.
        """
        last = llm.calls[-1] if llm.calls else None
        await self._record(
            ActivityEntry(
                session_id=state.session_id,
                agent=agent,
                step=step,
                decision=decision,
                model=last.model if last else None,
                prompt_version=last.prompt if last else None,
                tokens_in=sum(call.tokens_in for call in llm.calls),
                tokens_out=sum(call.tokens_out for call in llm.calls),
                latency_ms=sum(call.latency_ms for call in llm.calls),
            )
        )

    async def analyse_job(self, state: CVState) -> Update:
        """Read the job description (both paths).

        Args:
            state: Needs ``jd_text``.

        Returns:
            The job profile.

        Raises:
            NotAJobDescriptionError: If the text is something else (400).
        """
        llm = self._haiku()
        job = await analyse_job(state.jd_text, llm)
        decision = (
            f"{len(job.must_have)} must-have and {len(job.nice_to_have)} nice-to-have requirements"
            if job.is_job_description
            else "rejected: not a job description"
        )
        await self._log(state, "Analyst", "job analysis", decision, llm)
        if not job.is_job_description:
            raise NotAJobDescriptionError()
        return {"job": job}

    async def parse_cv(self, state: CVState) -> Update:
        """Turn the CV into facts (Path B, at the same time as the job step).

        Args:
            state: Needs ``cv_text``.

        Returns:
            The candidate profile.
        """
        assert state.cv_text is not None
        llm = self._haiku()
        profile = await parse_cv(state.cv_text, llm)
        await self._log(state, "Analyst", "CV parsing", f"{len(profile.facts)} facts", llm)
        return {"profile": profile}

    async def analyse_gaps(self, state: CVState) -> Update:
        """Compare the CV with the job (Path B, after both parallel steps).

        Args:
            state: Needs ``job`` and ``profile``.

        Returns:
            The gap report.
        """
        assert state.job is not None and state.profile is not None
        llm = self._haiku()
        report = await analyse_gaps(state.job, state.profile, date.today(), llm)
        count = Counter(item.status for item in report.items)
        decision = (
            f"fit: {report.assessment.fit}; {count['matched']} matched, "
            f"{count['transferable']} transferable, {count['missing']} missing"
        )
        await self._log(state, "Analyst", "gap analysis", decision, llm)
        return {"gap_report": report}

    async def plan_interview(self, state: CVState) -> Update:
        """Choose the topics, write the questions and ask the first one.

        Args:
            state: Needs ``job``; in Path B also ``profile`` and ``gap_report``.

        Returns:
            The slots and the first question (none if there is nothing to ask).
        """
        assert state.job is not None
        llm = self._sonnet()
        # Path A starts empty. Contact details are typed at the profile review,
        # so they never pass through a model.
        profile = state.profile or CandidateProfile(
            contact=ContactInfo(full_name=None, email=None, phone=None, location=None, links=[]),
            facts=[],
        )
        slots = await write_questions(
            plan_slots(state.job, state.gap_report), state.job, profile, llm
        )
        await self._log(state, "Interviewer", "plan", f"{len(slots)} topics to cover", llm)
        return _interview_update(
            ask_next_slot(state.model_copy(update={"profile": profile, "slots": slots}))
        )

    async def wait_for_answer(self, state: CVState) -> Update:
        """Pause until the user answers. Does nothing else, on purpose.

        On resume LangGraph runs a node again from its first line. A model call
        in here would be paid for twice and could change the question.

        Args:
            state: Needs ``current_question``.

        Returns:
            The user's answer.
        """
        assert state.current_question is not None
        return {"last_answer": interrupt(state.current_question.model_dump())}

    async def read_answer(self, state: CVState) -> Update:
        """Turn the answer into facts and choose the next question.

        Args:
            state: Needs ``current_question`` and ``last_answer``.

        Returns:
            New facts, updated slots and the next question (none = finished).
        """
        assert state.current_question is not None
        llm = self._sonnet()
        reading = await read_answer(state, llm)
        after = next_step(state, reading)
        upcoming = after.current_question
        if upcoming is None:
            outlook = "interview finished"
        elif upcoming.id == state.current_question.id:
            outlook = "same question again"
        else:
            outlook = f"next: {upcoming.kind} on {upcoming.slot_id}"
        decision = (
            f"{state.current_question.id} ({state.current_question.slot_id}) {reading.outcome}, "
            f"{len(reading.facts)} facts; {outlook}"
        )
        await self._log(state, "Interviewer", "read answer", decision, llm)
        return _interview_update(after)

    async def review_profile(self, state: CVState) -> Update:
        """Pause until the user has checked every fact; nothing is written before that.

        Args:
            state: The session after the interview.

        Returns:
            The profile as the user confirmed it.
        """
        return {"profile": CandidateProfile.model_validate(interrupt({"kind": "profile_review"}))}


def _interview_update(state: CVState) -> Update:
    """Pick the fields an interview turn can change out of a full state."""
    return {name: getattr(state, name) for name in _INTERVIEW_FIELDS}


def route_by_path(state: CVState) -> list[str]:
    """Choose the first steps. Code, not a model: the input decides the path.

    Args:
        state: The new session.

    Returns:
        The job step alone (Path A) or the job and CV steps in parallel (Path B).
    """
    return ["analyse_job"] if state.path == "A" else ["analyse_job", "parse_cv"]


def route_after_job(state: CVState) -> Literal["plan_interview", "analyse_gaps"]:
    """Path A has no CV to compare, so it skips the gap step."""
    return "plan_interview" if state.path == "A" else "analyse_gaps"


def route_interview(state: CVState) -> Literal["wait_for_answer", "review_profile"]:
    """Keep interviewing while there is a question; otherwise go to the review."""
    return "wait_for_answer" if state.current_question else "review_profile"


def build_graph(
    checkpointer: BaseCheckpointSaver,
    haiku: LLMFactory,
    sonnet: LLMFactory,
    record: RecordActivity,
) -> CompiledStateGraph:
    """Connect the nodes and compile the graph.

    Args:
        checkpointer: Saves the state after each step; ``interrupt()`` needs it.
        haiku: Makes the Analyst's model.
        sonnet: Makes the Interviewer's model.
        record: Saves one line of the activity log.

    Returns:
        The graph. One instance serves every session; the thread_id tells them apart.
    """
    nodes = Nodes(haiku, sonnet, record)
    graph = StateGraph(CVState)
    graph.add_node("analyse_job", nodes.analyse_job)
    graph.add_node("parse_cv", nodes.parse_cv)
    graph.add_node("analyse_gaps", nodes.analyse_gaps)
    graph.add_node("plan_interview", nodes.plan_interview)
    graph.add_node("wait_for_answer", nodes.wait_for_answer)
    graph.add_node("read_answer", nodes.read_answer)
    graph.add_node("review_profile", nodes.review_profile)

    graph.add_conditional_edges(START, route_by_path, ["analyse_job", "parse_cv"])
    graph.add_conditional_edges("analyse_job", route_after_job)
    # In Path B both parallel steps lead here. LangGraph waits until all steps
    # that started together are done, so the gap step runs once, with both results.
    graph.add_edge("parse_cv", "analyse_gaps")
    graph.add_edge("analyse_gaps", "plan_interview")
    graph.add_conditional_edges("plan_interview", route_interview)
    graph.add_edge("wait_for_answer", "read_answer")
    graph.add_conditional_edges("read_answer", route_interview)
    graph.add_edge("review_profile", END)
    return graph.compile(checkpointer=checkpointer)
