"""Run one golden case through the real graph, as a user would.

Only the edges differ from production: the simulated candidate answers instead of a
person, the state is kept in memory instead of Neon, and the profile is confirmed
unchanged at the review. A real user could correct mistakes there, so the results
are a lower bound.
"""

import time
import uuid
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.config import settings
from app.db import checkpoint_serializer
from app.exceptions import DomainError, InvalidStageError
from app.graph import LLMFactory, build_graph
from app.llm import create_llm, haiku
from app.observability import trace_config
from app.parsing.extract import extract_text
from app.rendering.cv_document import build_document
from app.schemas.activity import ActivityEntry
from app.schemas.letter import LetterWork
from app.schemas.state import CVState
from evals.golden import CV_DIR, PathACase, PathBCase
from evals.schemas import CaseResult, EvalConfig, LetterResult, Usage
from evals.simulated_candidate import SimulatedCandidate, to_usage

# The steps that disappear when the Fact-Checker is taken out.
_CHECKING_STEPS = ("fact_checker.", "writer_rewrite.")


class Stopwatch:
    """Adds up the time the system works, so the candidate's time is not counted."""

    def __init__(self) -> None:
        """Start at zero."""
        self.seconds = 0.0

    def __enter__(self) -> None:
        """Start measuring."""
        self._start = time.perf_counter()

    def __exit__(self, *_: object) -> None:
        """Stop measuring and add the time."""
        self.seconds += time.perf_counter() - self._start


async def read_cv(case: PathBCase, make_llm: LLMFactory = haiku) -> tuple[str, list[Usage]]:
    """Read the CV file with the product's own parser.

    Args:
        case: A Path B case.
        make_llm: The model for scanned pages.

    Returns:
        The text and what reading scanned pages cost.
    """
    vision = make_llm()
    cv = await extract_text(case.cv_file, (CV_DIR / case.cv_file).read_bytes(), vision)
    return cv.text, [to_usage(call) for call in vision.calls]


async def run_graph(
    case: PathACase | PathBCase,
    config: EvalConfig,
    candidate: SimulatedCandidate,
    make_haiku: LLMFactory = haiku,
    make_sonnet: LLMFactory | None = None,
) -> CaseResult:
    """Run the four agents on one case.

    Args:
        case: The golden case.
        config: Supplies the effort level.
        candidate: Answers the questions.
        make_haiku: The Analyst's model (tests pass a fake).
        make_sonnet: The other agents' model; by default Sonnet at the config's effort.

    Returns:
        The finished CV with everything the metrics need.

    Raises:
        DomainError: If a model call failed for good.
    """
    usage: list[Usage] = []
    watch = Stopwatch()

    async def record(entry: ActivityEntry) -> None:
        if entry.model:
            usage.append(
                Usage(
                    step=entry.prompt_version or entry.step,
                    model=entry.model,
                    tokens_in=entry.tokens_in,
                    tokens_out=entry.tokens_out,
                    latency_ms=entry.latency_ms,
                )
            )

    def sonnet_at_effort() -> Any:
        return create_llm(settings.model_sonnet, config.effort_sonnet)

    graph = build_graph(
        InMemorySaver(serde=checkpoint_serializer()),
        make_haiku,
        make_sonnet or sonnet_at_effort,
        record,
    )
    path = "A" if isinstance(case, PathACase) else "B"
    session_id = uuid.uuid4()
    thread = trace_config(session_id, path)

    async def advance(step: CVState | Command) -> CVState:
        # A plain dict, because the checkpoint may only rebuild the types it lists.
        start = step.model_dump() if isinstance(step, CVState) else step
        with watch:
            await graph.ainvoke(start, thread)
        return CVState.model_validate((await graph.aget_state(thread)).values)

    cv_text = None
    if isinstance(case, PathBCase):
        with watch:
            cv_text, reading = await read_cv(case, make_haiku)
        usage += reading
    state = await advance(
        CVState(session_id=str(session_id), path=path, jd_text=case.jd, cv_text=cv_text)
    )
    while state.current_question:
        reply = await candidate.answer(state.current_question.text)
        state = await advance(Command(resume=reply))

    assert state.profile is not None
    profile = state.profile
    if isinstance(case, PathACase):  # the user types contact details at the review
        profile = profile.model_copy(update={"contact": case.fact_sheet.contact})
    state = await advance(Command(resume=profile.model_dump()))
    if state.document is None:
        raise InvalidStageError("The interview gave no facts, so there is no CV.")

    cv_usage, usage[:] = list(usage), []  # from here on, `record` collects the letter's calls
    letter = await _write_letter(graph, thread, usage) if config.letter else None

    return CaseResult(
        case_id=case.id,
        config=config.name,
        path=path,
        profile=state.profile,
        draft=state.draft,
        first_draft=await _first_draft(graph, thread),
        document=state.document,
        fit=state.gap_report.assessment.fit if state.gap_report else None,
        rejected=len(state.rejected),
        turns=candidate.turns,
        usage=cv_usage,
        candidate_usage=candidate.usage,
        seconds=watch.seconds,
        letter=letter,
    )


async def _write_letter(graph: Any, thread: Any, usage: list[Usage]) -> LetterResult:
    """Ask for a cover letter in the finished session, as the session service does.

    Args:
        graph: The compiled graph.
        thread: The session.
        usage: Receives the model calls while the graph runs.

    Returns:
        The letter, or the error that stopped it.
    """
    watch = Stopwatch()
    error = None
    await graph.aupdate_state(thread, {"letter": LetterWork()}, as_node="finish")
    try:
        with watch:
            await graph.ainvoke(None, thread)
    except DomainError as exc:
        error = type(exc).__name__
    work = CVState.model_validate((await graph.aget_state(thread)).values).letter
    assert work is not None
    return LetterResult(
        document=work.document,
        error=error,
        rejected=len(work.rejected),
        usage=list(usage),
        seconds=watch.seconds,
    )


async def _first_draft(graph: Any, thread: Any) -> Any:
    """Find the Writer's first draft in the saved history, before any check."""
    async for snapshot in graph.aget_state_history(thread):
        if snapshot.next == ("check_facts",) and snapshot.values.get("rewrites") == 0:
            return CVState.model_validate(snapshot.values).draft
    raise AssertionError("Every finished run has a first draft")


def without_fact_checker(result: CaseResult, config: EvalConfig) -> CaseResult:
    """Show what the same run would have delivered without its Fact-Checker.

    Interview, facts and first draft are identical, so any difference between the two
    results comes from the Fact-Checker and not from luck.

    Args:
        result: A finished run of the full system.
        config: The configuration without the Fact-Checker.

    Returns:
        The first draft as a finished CV, without the cost and time of checking.
    """
    if result.error or result.profile is None or result.first_draft is None:
        return result.model_copy(update={"config": config.name})
    checking = [u for u in result.usage if u.step.startswith(_CHECKING_STEPS)]
    return result.model_copy(
        update={
            "config": config.name,
            "draft": result.first_draft,
            "document": build_document(result.profile, result.first_draft),
            "rejected": 0,
            "letter": None,  # letters are only measured with their check
            "usage": [u for u in result.usage if u not in checking],
            # Checking steps run one after the other, so their times can be subtracted.
            "seconds": result.seconds - sum(u.latency_ms for u in checking) / 1000,
        }
    )
