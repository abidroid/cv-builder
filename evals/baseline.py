"""The single-agent baseline: one Sonnet agent does everything our four agents do.

It gets the same prompts (joined into one), the same limits and the same code tools:
layer 1 checks, ATS score and CV builder. What it lacks is what we want to measure:
separate roles, an independent Fact-Checker, and code that decides the next step.

The loop is written out instead of using an agent library, because it is short: call
the model, run the tools it asked for, send the results back, until it submits.
"""

import time
import uuid
from datetime import date
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolCall,
    ToolMessage,
)
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field, ValidationError

from app.agents.prompt_loader import load_prompt, wrap_inputs
from app.ats import score_cv
from app.config import settings
from app.exceptions import LLMOutputError, UpstreamUnavailableError
from app.llm import create_chat, is_provider_error
from app.observability import trace_config
from app.rendering.cv_document import build_document, document_text
from app.schemas.cv import CVDraft
from app.schemas.job import JobProfile
from app.schemas.profile import CandidateProfile, ContactInfo, Fact
from app.truth import check_claims
from evals.golden import PathACase, PathBCase
from evals.schemas import PROMPT_DIR, CaseResult, EvalConfig, Usage
from evals.simulated_candidate import SimulatedCandidate
from evals.systems import Stopwatch, read_cv

# The steps Path A does not have are left out of its prompt, as in our system.
_CV_PROMPTS = ("analyst_cv", "analyst_gap")
_PROMPTS = (
    "analyst_job",
    *_CV_PROMPTS,
    "interviewer_questions",
    "interviewer_answer",
    "writer_cv",
    "writer_rewrite",
    "fact_checker",
)
# 12 questions with a save after each, plus analysis, checks and submission.
_MAX_TURNS = 40
# One call may list all facts of a long CV, which Haiku does for our system.
_TIMEOUT_S = 240.0


class save_job(BaseModel):  # noqa: N801  # the class name is the tool name
    """Save your analysis of the job description."""

    job: JobProfile


class save_facts(BaseModel):  # noqa: N801
    """Save facts about the candidate. A fact with an existing id replaces the old one."""

    facts: list[Fact]


class save_contact(BaseModel):  # noqa: N801
    """Save the contact details from the CV. Never ask the candidate for them."""

    contact: ContactInfo


class ask_candidate(BaseModel):  # noqa: N801
    """Ask the candidate one question and get the answer."""

    question: str = Field(min_length=1)


class check_cv(BaseModel):  # noqa: N801
    """Check a CV with code: rules broken per claim, ATS score and missing keywords."""

    draft: CVDraft


class submit_cv(BaseModel):  # noqa: N801
    """Hand in the final CV. This ends the work."""

    draft: CVDraft


_TOOLS: dict[str, type[BaseModel]] = {
    tool.__name__: tool
    for tool in (save_job, save_facts, save_contact, ask_candidate, check_cv, submit_cv)
}


class _Desk:
    """What the agent has produced so far, and the tools that change it."""

    def __init__(self, candidate: SimulatedCandidate) -> None:
        """Start with an empty desk."""
        self.candidate = candidate
        self.job: JobProfile | None = None
        self.contact = ContactInfo(full_name=None, email=None, phone=None, location=None, links=[])
        self.facts: dict[str, Fact] = {}
        self.checks = 0
        self.final: CVDraft | None = None

    @property
    def profile(self) -> CandidateProfile:
        """The facts saved so far."""
        return CandidateProfile(contact=self.contact, facts=list(self.facts.values()))

    async def run_tool(self, call: ToolCall) -> str:
        """Run one tool.

        Args:
            call: The tool's name and arguments, as the model wrote them.

        Returns:
            What the model gets to read. Mistakes are explained, not raised, so the
            agent can correct them, as our own agents can.
        """
        if call["name"] not in _TOOLS:
            return f"There is no tool {call['name']}."
        try:
            request = _TOOLS[call["name"]].model_validate(call["args"])
        except ValidationError as exc:
            return f"Invalid input, nothing was done:\n{exc}"
        match request:
            case save_job():
                self.job = request.job
                return "Saved."
            case save_contact():
                self.contact = request.contact
                return "Saved."
            case save_facts():
                self.facts |= {fact.id: fact for fact in request.facts}
                return f"Saved. You have {len(self.facts)} facts."
            case ask_candidate():
                return await self._ask(request.question)
            case check_cv():
                return self._check(request.draft)
            case submit_cv():
                self.final = request.draft
                return "Submitted."
        raise AssertionError("Every tool is handled above")

    async def _ask(self, question: str) -> str:
        """Pass a question on, up to the limit that our interviewer has too."""
        asked = len(self.candidate.turns)
        if asked >= settings.max_interview_questions:
            return "The question limit is reached. Write the CV with what you have."
        answer = await self.candidate.answer(question)
        return wrap_inputs({"user_answer": answer}) + f"\n(question q{asked + 1})"

    def _check(self, draft: CVDraft) -> str:
        """Report what code finds, for as many drafts as our Writer may write."""
        if self.checks > settings.max_rewrites:
            return "The check limit is reached. Remove what is not certain and submit."
        self.checks += 1
        failed = [v for v in check_claims(draft, self.profile) if v.verdict != "supported"]
        lines = [f"{verdict.claim_id}: {verdict.reason}" for verdict in failed]
        report = "\n".join(lines) or "No rule is broken."
        if self.job:
            document = build_document(self.profile, draft)
            ats = score_cv(self.job, document_text(document), document)
            report += (
                f"\nATS score {ats.score}. "
                f"Missing keywords: {', '.join(ats.missing_must_have) or 'none'}."
            )
        return report


async def run_single_agent(
    case: PathACase | PathBCase,
    config: EvalConfig,
    candidate: SimulatedCandidate,
    chat: BaseChatModel | None = None,
) -> CaseResult:
    """Run the single agent on one case.

    Args:
        case: The golden case.
        config: Supplies the effort level.
        candidate: Answers the questions.
        chat: Overrides the model (tests).

    Returns:
        The finished CV in the same form as the graph's.

    Raises:
        UpstreamUnavailableError: If a model call failed for good.
        LLMOutputError: If the agent stopped without handing in a CV.
    """
    path = "A" if isinstance(case, PathACase) else "B"
    usage: list[Usage] = []
    watch = Stopwatch()
    desk = _Desk(candidate)
    documents = {"today": date.today().isoformat(), "job_description": case.jd}
    if isinstance(case, PathBCase):
        with watch:
            documents["cv"], reading = await read_cv(case)
        usage += reading

    chat = chat or create_chat(settings.model_sonnet, config.effort_sonnet, timeout=_TIMEOUT_S)
    model = chat.bind_tools(list(_TOOLS.values()))
    messages: list[BaseMessage] = [
        SystemMessage(_system_prompt(path)),
        HumanMessage(wrap_inputs(documents)),
    ]
    trace = trace_config(uuid.uuid4(), path)
    for _ in range(_MAX_TURNS):
        with watch:
            reply = await _call(model, messages, trace, usage)
        messages.append(reply)
        if not reply.tool_calls:
            messages.append(HumanMessage("Go on with a tool. The work ends with submit_cv."))
        for call in reply.tool_calls:
            messages.append(ToolMessage(await desk.run_tool(call), tool_call_id=call["id"]))
        if desk.final:
            break
    if desk.final is None:
        raise LLMOutputError()

    if isinstance(case, PathACase):  # typed by the user, as in our system
        desk.contact = case.fact_sheet.contact
    return CaseResult(
        case_id=case.id,
        config=config.name,
        path=path,
        profile=desk.profile,
        draft=desk.final,
        document=build_document(desk.profile, desk.final),
        turns=candidate.turns,
        usage=usage,
        candidate_usage=candidate.usage,
        seconds=watch.seconds,
    )


def _system_prompt(path: str) -> str:
    """Join the agent's own instructions with the prompts of our agents."""
    names = [name for name in _PROMPTS if path == "B" or name not in _CV_PROMPTS]
    guides = [load_prompt(name) for name in names]
    limits = (
        f"Limits: {settings.max_interview_questions} questions, {settings.max_rewrites + 1} calls "
        f"of check_cv, {settings.max_bullets_per_entry} bullets per entry, "
        f"{settings.max_bullets_total} bullets in total."
    )
    own = load_prompt("single_agent", directory=PROMPT_DIR).text
    return "\n\n".join([own, limits, *(f"# Guide: {g.name}\n\n{g.text}" for g in guides)])


async def _call(
    model: Runnable[Any, Any], messages: list[BaseMessage], trace: Any, usage: list[Usage]
) -> AIMessage:
    """Ask for the agent's next step and record what it cost.

    Args:
        model: Sonnet with the tools.
        messages: The whole conversation; it is sent again every time.
        trace: Where Langfuse puts this call.
        usage: Receives the cost record.

    Returns:
        The model's reply.

    Raises:
        UpstreamUnavailableError: If the call failed after the SDK's retries.
    """
    start = time.perf_counter()
    try:
        # The growing conversation is cached: without that, this baseline would cost
        # several times more for a reason that has nothing to do with its design.
        reply = await model.ainvoke(messages, trace, cache_control={"type": "ephemeral"})
    except Exception as exc:
        if not is_provider_error(exc):
            raise
        raise UpstreamUnavailableError() from None
    used = reply.usage_metadata or {}
    details = used.get("input_token_details", {})
    usage.append(
        Usage(
            step="single_agent.v1",
            model=settings.model_sonnet,
            tokens_in=used.get("input_tokens", 0),
            tokens_out=used.get("output_tokens", 0),
            latency_ms=(time.perf_counter() - start) * 1000,
            cache_read=details.get("cache_read", 0) or 0,
            cache_write=(details.get("cache_creation", 0) or 0)
            + (details.get("ephemeral_5m_input_tokens", 0) or 0),
        )
    )
    return reply
