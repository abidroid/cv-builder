"""The LangGraph graph: which step runs when, for both paths.

Each node reads the shared `CVState`, calls one agent step and returns only the
fields it changed; LangGraph merges them and saves the state after every step.
The agents do the thinking; this file only connects them.

After the review the Writer and the Fact-Checker take turns until every claim is
approved or the rewrite limit is reached; what still fails is dropped.

A cover letter is a second, shorter round of the same loop. It starts only when the
user asks for it: ``letter`` is then set in the state of a finished CV.

The graph pauses in two places with ``interrupt()``: after every question, and
for the profile review. To continue, call it again with the same thread_id and
``Command(resume=...)``. If a model call failed instead, call it with ``None``:
the finished steps, including the user's answer, are already saved.
"""

import asyncio
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from app.agents.analyst import analyse_gaps, analyse_job, parse_cv
from app.agents.fact_checker import check_draft
from app.agents.interviewer import (
    ask_next_slot,
    is_skip,
    next_step,
    plan_slots,
    read_answer,
    tasks_of_another_job,
    write_questions,
)
from app.agents.writer import replace_claims, rewrite_claims, write_cover_letter, write_cv
from app.ats import score_cv
from app.changelog import build_change_log
from app.config import settings
from app.exceptions import LLMOutputError, NotAJobDescriptionError
from app.guardrails import classify_message, contains_instructions, remove_instructions
from app.llm import StructuredLLM
from app.rendering.cv_document import build_document, document_text, draft_from_facts
from app.rendering.letter_document import build_letter
from app.schemas.activity import ActivityEntry, RecordActivity, summarise_verdicts
from app.schemas.checks import FactCheckReport, RejectedClaim, Verdict
from app.schemas.cv import CVDraft
from app.schemas.interview import AnswerReading, MessageKind
from app.schemas.letter import LetterDraft, LetterWork
from app.schemas.profile import CandidateProfile, ContactInfo
from app.schemas.state import CVState

# Returns a new client per step, so each client's call log belongs to one step.
LLMFactory = Callable[[], StructuredLLM]
Update = dict[str, Any]


@dataclass(frozen=True)
class Pipeline:
    """Everything a service needs to run a session; built once at startup.

    Attributes:
        graph: The compiled graph.
        record: Saves one line of the activity log.
        vision: Makes the model that reads scanned pages, before the graph starts.
    """

    graph: CompiledStateGraph
    record: RecordActivity
    vision: LLMFactory

    @property
    def checkpointer(self) -> BaseCheckpointSaver:
        """The store that holds every session's saved state."""
        assert isinstance(self.graph.checkpointer, BaseCheckpointSaver)
        return self.graph.checkpointer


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
            sonnet: Makes the model of the Interviewer, Writer and Fact-Checker.
            record: Saves one line of the activity log.
        """
        self._haiku = haiku
        self._sonnet = sonnet
        self._record = record

    async def _log(
        self,
        state: CVState,
        agent: str,
        step: str,
        decision: str,
        llm: StructuredLLM | None = None,
        verdicts: list[Verdict] | None = None,
    ) -> None:
        """Write one activity line, adding up the calls the step made.

        Args:
            state: Supplies the session id.
            agent: e.g. ``Analyst``.
            step: e.g. ``gap analysis``.
            decision: Ids and counts only, never text from the user.
            llm: The client used for this step only; None for plain code.
            verdicts: The Fact-Checker's verdicts, saved without their reasons.
        """
        calls = llm.calls if llm else []
        last = calls[-1] if calls else None
        await self._record(
            ActivityEntry(
                session_id=state.session_id,
                agent=agent,
                step=step,
                decision=decision,
                verdicts=summarise_verdicts(verdicts) if verdicts else None,
                model=last.model if last else None,
                prompt_version=last.prompt if last else None,
                tokens_in=sum(call.tokens_in for call in calls),
                tokens_out=sum(call.tokens_out for call in calls),
                latency_ms=sum(call.latency_ms for call in calls),
            )
        )

    async def scan_documents(self, state: CVState) -> Update:
        """Cut hidden instructions out of the documents before any agent sees them.

        Args:
            state: The new session.

        Returns:
            The cleaned texts and what was removed; nothing if they were clean.
        """
        jd_text, from_jd = remove_instructions(state.jd_text)
        cv_text, from_cv = remove_instructions(state.cv_text or "")
        if not from_jd and not from_cv:
            return {}
        decision = (
            f"instructions to an AI removed: {len(from_jd)} from the job description, "
            f"{len(from_cv)} from the CV"
        )
        await self._log(state, "Guardrails", "document scan", decision)
        return {
            "jd_text": jd_text,
            "cv_text": cv_text or None,
            "removed_lines": [*from_jd, *from_cv],
        }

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
        return {"profile": profile, "original_profile": profile}

    async def analyse_gaps(self, state: CVState) -> Update:
        """Compare the CV with the job (Path B, after both parallel steps).

        Args:
            state: Needs ``job``, ``profile`` and ``cv_text``.

        Returns:
            The gap report, and the original CV with its ATS score.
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
        original = build_document(state.profile, draft_from_facts(state.profile))
        before = score_cv(state.job, state.cv_text or "", original)
        return {"gap_report": report, "original_document": original, "ats_before": before}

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
        reading = await self._read_if_allowed(state, llm)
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
        if state.profile and (repeated := tasks_of_another_job(state.profile, reading.facts)):
            # The number only: it explains a missing task without showing its text.
            decision += f"; {len(repeated)} tasks of another job not stored again"
        await self._log(state, "Interviewer", "read answer", decision, llm)
        return _interview_update(after)

    async def _read_if_allowed(self, state: CVState, llm: StructuredLLM) -> AnswerReading:
        """Read the answer unless the guard says it does not belong here.

        The guard and the Interviewer work at the same time, so the user does not
        wait longer. The guard decides on its own: a message that fools the
        Interviewer is still thrown away.

        Args:
            state: Needs ``current_question`` and ``last_answer``.
            llm: The Interviewer's model.

        Returns:
            What the answer says, or ``off_topic`` without facts if it was blocked.
        """
        assert state.current_question is not None
        answer = state.last_answer
        if is_skip(answer):
            return await read_answer(state, llm)
        guard = self._haiku()
        kind: MessageKind = "manipulation"
        blocked = AnswerReading(
            outcome="off_topic", facts=[], covered_slot_ids=[], denied_slot_ids=[], follow_up=""
        )
        reading = blocked
        if not contains_instructions(answer):
            kind, reading = await asyncio.gather(
                classify_message(state.current_question.text, answer, guard),
                read_answer(state, llm),
            )
        decision = f"{state.current_question.id}: {kind}"
        await self._log(state, "Guardrails", "chat check", decision, guard)
        return reading if kind == "on_topic" else blocked

    async def review_profile(self, state: CVState) -> Update:
        """Pause until the user has checked every fact; nothing is written before that.

        Args:
            state: The session after the interview.

        Returns:
            The profile as the user confirmed it.
        """
        return {"profile": CandidateProfile.model_validate(interrupt({"kind": "profile_review"}))}

    async def write_cv(self, state: CVState) -> Update:
        """Write the first draft from the confirmed facts.

        Args:
            state: Needs ``job`` and a ``profile`` with facts.

        Returns:
            The draft, with the results of any earlier run cleared.
        """
        assert state.job is not None and state.profile is not None
        llm = self._sonnet()
        draft = await write_cv(state.profile, state.job, state.path == "B", llm)
        await self._log(state, "Writer", "write CV", f"{len(draft.all_claims())} claims", llm)
        return {"draft": draft, "fact_check": None, "rewrites": 0, "rejected": [], "letter": None}

    async def check_facts(self, state: CVState) -> Update:
        """Check every new claim with code and then with the model.

        Args:
            state: Needs ``draft`` and ``profile``.

        Returns:
            One verdict per claim.
        """
        assert state.draft is not None and state.profile is not None
        llm = self._sonnet()
        report = await check_draft(state.draft, state.profile, llm, state.fact_check)
        decision = _count_verdicts(report, state.rewrites)
        await self._log(state, "Fact-Checker", "check claims", decision, llm, report.verdicts)
        return {"fact_check": report}

    async def rewrite_claims(self, state: CVState) -> Update:
        """Send the rejected claims back to the Writer, with the reasons.

        Args:
            state: Needs ``draft``, ``profile`` and a ``fact_check`` with failures.

        Returns:
            The repaired draft and the rejected wording, kept for the user.
        """
        assert state.draft is not None and state.profile is not None
        assert state.fact_check is not None
        llm = self._sonnet()
        failed = state.fact_check.failed()
        draft = await rewrite_claims(state.draft, failed, state.profile, llm)
        remaining = {claim.id for claim in draft.all_claims()}
        given_up = {verdict.claim_id for verdict in failed} - remaining
        decision = f"{len(failed) - len(given_up)} claims rewritten, {len(given_up)} given up"
        await self._log(state, "Writer", "rewrite claims", decision, llm)
        return {
            "draft": draft,
            "rewrites": state.rewrites + 1,
            "rejected": [
                *state.rejected,
                *_describe_rejected(state.draft, state.fact_check, state.rewrites, given_up),
            ],
        }

    async def finish(self, state: CVState) -> Update:
        """Drop what still fails, then build the CV, the scores and the change log.

        Plain code, no model: these results must be exact and repeatable.

        Args:
            state: Needs ``job``, ``profile``, ``draft`` and ``fact_check``.

        Returns:
            Every result the user sees.
        """
        assert state.job is not None and state.profile is not None
        assert state.draft is not None and state.fact_check is not None
        failed = state.fact_check.failed()
        failed_ids = {verdict.claim_id for verdict in failed}
        rejected = [
            *state.rejected,
            *_describe_rejected(state.draft, state.fact_check, state.rewrites, failed_ids),
        ]
        draft = replace_claims(state.draft, failed_ids, {})
        if failed:
            decision = f"{', '.join(sorted(failed_ids))} dropped after {state.rewrites} rewrites"
            await self._log(state, "Fact-Checker", "drop claims", decision, verdicts=failed)

        document = build_document(state.profile, draft)
        after = score_cv(state.job, document_text(document), document)
        update: Update = {
            "draft": draft,
            "rejected": rejected,
            "document": document,
            "ats_after": after,
        }
        decision = f"ATS score {after.score}"
        if state.original_profile and state.ats_before:
            dropped = [item for item in rejected if item.action == "dropped"]
            changes = build_change_log(state.original_profile, state.profile, draft, dropped)
            update["change_log"] = changes
            decision = (
                f"ATS score {state.ats_before.score} -> {after.score}; {len(changes)} changes"
            )
        await self._log(state, "System", "score and change log", decision)
        return update

    async def write_letter(self, state: CVState) -> Update:
        """Write the first draft of the cover letter from the same facts as the CV.

        Args:
            state: Needs ``job`` and ``profile``.

        Returns:
            New work on a letter, without results of an earlier one.
        """
        assert state.job is not None and state.profile is not None
        llm = self._sonnet()
        draft = await write_cover_letter(state.profile, state.job, llm)
        count = len(draft.as_cv_draft().summary)
        await self._log(state, "Writer", "write cover letter", f"{count} sentences", llm)
        return {"letter": LetterWork(draft=draft)}

    async def check_letter(self, state: CVState) -> Update:
        """Check the letter with the same two layers as the CV.

        Args:
            state: Needs ``profile`` and a letter draft.

        Returns:
            One verdict per sentence.
        """
        work, draft = _letter_in_work(state)
        assert state.profile is not None
        llm = self._sonnet()
        report = await check_draft(draft.as_cv_draft(), state.profile, llm, work.fact_check)
        decision = _count_verdicts(report, work.rewrites)
        await self._log(state, "Fact-Checker", "check letter", decision, llm, report.verdicts)
        return {"letter": work.model_copy(update={"fact_check": report})}

    async def rewrite_letter(self, state: CVState) -> Update:
        """Send the rejected sentences back to the Writer, with the reasons.

        Args:
            state: Needs ``profile`` and a checked letter with failures.

        Returns:
            The repaired letter and the rejected wording.
        """
        work, draft = _letter_in_work(state)
        assert state.profile is not None and work.fact_check is not None
        llm = self._sonnet()
        failed = work.fact_check.failed()
        before = draft.as_cv_draft()
        after = await rewrite_claims(before, failed, state.profile, llm, "writer_letter_rewrite")
        remaining = {claim.id for claim in after.all_claims()}
        given_up = {verdict.claim_id for verdict in failed} - remaining
        decision = f"{len(failed) - len(given_up)} sentences rewritten, {len(given_up)} given up"
        await self._log(state, "Writer", "rewrite letter", decision, llm)
        rejected = _describe_rejected(before, work.fact_check, work.rewrites, given_up)
        return {
            "letter": work.model_copy(
                update={
                    "draft": draft.keep_only(after),
                    "rewrites": work.rewrites + 1,
                    "rejected": [*work.rejected, *rejected],
                }
            )
        }

    async def finish_letter(self, state: CVState) -> Update:
        """Drop what still fails and put the rest into the letter's fixed frame.

        Args:
            state: Needs ``job``, ``profile`` and a checked letter.

        Returns:
            The finished letter.

        Raises:
            LLMOutputError: If no sentence survived; an empty letter helps nobody (503).
        """
        work, draft = _letter_in_work(state)
        assert state.job is not None and state.profile is not None
        assert work.fact_check is not None
        failed = work.fact_check.failed()
        failed_ids = {verdict.claim_id for verdict in failed}
        before = draft.as_cv_draft()
        final = draft.keep_only(replace_claims(before, failed_ids, {}))
        rejected = _describe_rejected(before, work.fact_check, work.rewrites, failed_ids)
        if failed:
            decision = f"{', '.join(sorted(failed_ids))} dropped after {work.rewrites} rewrites"
            await self._log(state, "Fact-Checker", "drop sentences", decision, verdicts=failed)
        if not final.paragraphs:
            raise LLMOutputError("No sentence of the letter could be verified. Please try again.")
        letter = build_letter(state.profile.contact, state.job, final)
        return {
            "letter": work.model_copy(
                update={
                    "draft": final,
                    "rejected": [*work.rejected, *rejected],
                    "document": letter,
                }
            )
        }


def _letter_in_work(state: CVState) -> tuple[LetterWork, LetterDraft]:
    """Return the letter and its draft, which exist once `write_letter` has run."""
    assert state.letter is not None and state.letter.draft is not None
    return state.letter, state.letter.draft


def _count_verdicts(report: FactCheckReport, rewrites: int) -> str:
    """Sum up a check for the activity log."""
    count = Counter(verdict.verdict for verdict in report.verdicts)
    return (
        f"draft {rewrites + 1}: {count['supported']} supported, "
        f"{count['unsupported']} unsupported, {count['overstated']} overstated"
    )


def _describe_rejected(
    draft: CVDraft, report: FactCheckReport, rewrites: int, dropped: set[str]
) -> list[RejectedClaim]:
    """Record the failed claims of a draft before they disappear.

    Args:
        draft: The checked draft.
        report: The verdicts on it.
        rewrites: How often it was rewritten before.
        dropped: Ids of claims that will not come back.

    Returns:
        One entry per failed claim.
    """
    claims = {claim.id: claim for claim in draft.all_claims()}
    return [
        RejectedClaim(
            draft=rewrites + 1,
            claim=claims[verdict.claim_id],
            verdict=verdict,
            action="dropped" if verdict.claim_id in dropped else "rewritten",
        )
        for verdict in report.failed()
    ]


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


def route_after_review(state: CVState) -> Literal["write_cv", "review_profile"]:
    """Without a single fact there is nothing to write, so ask for the profile again."""
    return "write_cv" if state.profile and state.profile.facts else "review_profile"


def route_after_check(state: CVState) -> Literal["rewrite_claims", "finish"]:
    """Repair failed claims while rewrites are left; otherwise finish without them."""
    assert state.fact_check is not None
    if state.fact_check.failed() and state.rewrites < settings.max_rewrites:
        return "rewrite_claims"
    return "finish"


def route_after_finish(state: CVState) -> Literal["write_letter", "__end__"]:
    """A finished CV is the end, unless the user has asked for a cover letter."""
    return "write_letter" if state.letter else END


def route_after_letter_check(state: CVState) -> Literal["rewrite_letter", "finish_letter"]:
    """The rule of `route_after_check`, applied to the letter."""
    work, _ = _letter_in_work(state)
    assert work.fact_check is not None
    if work.fact_check.failed() and work.rewrites < settings.max_rewrites:
        return "rewrite_letter"
    return "finish_letter"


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
        sonnet: Makes the model of the Interviewer, Writer and Fact-Checker.
        record: Saves one line of the activity log.

    Returns:
        The graph. One instance serves every session; the thread_id tells them apart.
    """
    nodes = Nodes(haiku, sonnet, record)
    graph = StateGraph(CVState)
    graph.add_node("scan_documents", nodes.scan_documents)
    graph.add_node("analyse_job", nodes.analyse_job)
    graph.add_node("parse_cv", nodes.parse_cv)
    graph.add_node("analyse_gaps", nodes.analyse_gaps)
    graph.add_node("plan_interview", nodes.plan_interview)
    graph.add_node("wait_for_answer", nodes.wait_for_answer)
    graph.add_node("read_answer", nodes.read_answer)
    graph.add_node("review_profile", nodes.review_profile)
    graph.add_node("write_cv", nodes.write_cv)
    graph.add_node("check_facts", nodes.check_facts)
    graph.add_node("rewrite_claims", nodes.rewrite_claims)
    graph.add_node("finish", nodes.finish)
    graph.add_node("write_letter", nodes.write_letter)
    graph.add_node("check_letter", nodes.check_letter)
    graph.add_node("rewrite_letter", nodes.rewrite_letter)
    graph.add_node("finish_letter", nodes.finish_letter)

    graph.add_edge(START, "scan_documents")
    graph.add_conditional_edges("scan_documents", route_by_path, ["analyse_job", "parse_cv"])
    graph.add_conditional_edges("analyse_job", route_after_job)
    # In Path B both parallel steps lead here. LangGraph waits until all steps
    # that started together are done, so the gap step runs once, with both results.
    graph.add_edge("parse_cv", "analyse_gaps")
    graph.add_edge("analyse_gaps", "plan_interview")
    graph.add_conditional_edges("plan_interview", route_interview)
    graph.add_edge("wait_for_answer", "read_answer")
    graph.add_conditional_edges("read_answer", route_interview)
    graph.add_conditional_edges("review_profile", route_after_review)
    graph.add_edge("write_cv", "check_facts")
    graph.add_conditional_edges("check_facts", route_after_check)
    graph.add_edge("rewrite_claims", "check_facts")
    graph.add_conditional_edges("finish", route_after_finish)
    graph.add_edge("write_letter", "check_letter")
    graph.add_conditional_edges("check_letter", route_after_letter_check)
    graph.add_edge("rewrite_letter", "check_letter")
    graph.add_edge("finish_letter", END)
    return graph.compile(checkpointer=checkpointer)
