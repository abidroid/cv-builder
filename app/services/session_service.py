"""CV sessions: start, answer, review, generate, cover letter, download, delete.

The row in ``cv_sessions`` knows the stage and the results; the LangGraph
checkpoint (same id) knows the interview. This service decides what is allowed in
which stage, moves the graph forward and copies the outcome into the row.

A database connection is given back (``commit``) before every slow model call.
"""

import asyncio
import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import anyio
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command
from sqlalchemy import ColumnElement, and_, delete, null, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.exceptions import (
    CVNotReadyError,
    DomainError,
    InvalidInputError,
    InvalidStageError,
    LetterNotReadyError,
    SessionNotFoundError,
)
from app.graph import Pipeline
from app.guardrails import check_length, contains_instructions
from app.models import ActivityEvent, CVSession
from app.observability import trace_config
from app.parsing.extract import extract_text
from app.parsing.jd_source import jd_from_file, jd_from_text, jd_from_url
from app.rendering.docx import render_docx
from app.rendering.pdf import render_pdf
from app.schemas.activity import ActivityEntry
from app.schemas.api import (
    ActivityResponse,
    AnswerRequest,
    LetterResponse,
    LetterStatus,
    ProfileUpdate,
    SessionResponse,
    SessionStage,
    SessionSummary,
    TemplateName,
)
from app.schemas.cv import CVDocument
from app.schemas.letter import CoverLetter, LetterWork
from app.schemas.profile import CandidateProfile, Fact
from app.schemas.state import CVState
from app.truth import find_conflicts

logger = logging.getLogger(__name__)

# Where the graph waits -> the stage the user sees. Nothing left to do = done.
_STAGE_BY_NODE: dict[str, SessionStage] = {
    "wait_for_answer": "interviewing",
    "read_answer": "interviewing",  # a model failed; the answer can be sent again
    "review_profile": "review",
}
# Stages in which the profile can be edited and a CV generated.
_AFTER_INTERVIEW: tuple[SessionStage, ...] = ("review", "done", "failed")
_NOT_FINISHED = "The interview is not finished yet."
_RUNNING = "The CV or its cover letter is being written. Please wait a moment."

# Sessions whose answer is being read right now. In memory: we run one process.
_busy: set[uuid.UUID] = set()


@dataclass(frozen=True)
class Upload:
    """An uploaded file, held in memory only."""

    filename: str
    data: bytes


@dataclass(frozen=True)
class SessionInput:
    """What the user gave to start a session: exactly one kind of job description."""

    path: Literal["A", "B"]
    jd_text: str | None = None
    jd_url: str | None = None
    jd_file: Upload | None = None
    cv_file: Upload | None = None


# --- Start ----------------------------------------------------------------------


async def start(
    db: AsyncSession, pipeline: Pipeline, owner_id: uuid.UUID, data: SessionInput
) -> SessionResponse:
    """Read the documents, analyse them and ask the first question.

    Args:
        db: Database session.
        pipeline: Graph, recorder and vision model.
        owner_id: The logged-in user.
        data: Path, job description and (Path B) CV.

    Returns:
        The new session, waiting for the first answer or the profile review.

    Raises:
        DomainError: Any problem with the input (400, 413, 415, 422) or the model
            (503). Nothing is kept then: the user simply submits again.
    """
    sources = [source for source in (data.jd_text, data.jd_url, data.jd_file) if source]
    if len(sources) != 1:
        raise InvalidInputError("Give the job description once: as text, file or link.")
    if (data.path == "B") != (data.cv_file is not None):
        raise InvalidInputError("Path B needs a CV file; Path A works without one.")
    await db.commit()

    vision = pipeline.vision()
    if data.jd_file:
        jd_text = await jd_from_file(data.jd_file.filename, data.jd_file.data, vision)
    elif data.jd_url:
        jd_text = await jd_from_url(data.jd_url)
    else:
        jd_text = jd_from_text(data.jd_text or "")
    check_length("job description", jd_text, settings.jd_min_chars, settings.jd_max_chars)
    cv = None
    if data.cv_file:
        cv = await extract_text(data.cv_file.filename, data.cv_file.data, vision)

    row = CVSession(owner_id=owner_id, path=data.path, stage="analysing")
    db.add(row)
    await db.commit()
    try:
        if vision.calls:
            await pipeline.record(
                ActivityEntry(
                    session_id=str(row.id),
                    agent="Analyst",
                    step="read scanned pages",
                    decision=f"{len(vision.calls)} pages read from images",
                    model=vision.calls[-1].model,
                    prompt_version=vision.calls[-1].prompt,
                    tokens_in=sum(call.tokens_in for call in vision.calls),
                    tokens_out=sum(call.tokens_out for call in vision.calls),
                    latency_ms=sum(call.latency_ms for call in vision.calls),
                )
            )
        first = CVState(
            session_id=str(row.id),
            path=data.path,
            jd_text=jd_text,
            cv_text=cv.text if cv else None,
            unreadable_pages=cv.unreadable_pages if cv else [],
        )
        await _advance(db, pipeline, row, first)
    except Exception:
        await _erase(db, pipeline.checkpointer, row.id)
        raise
    return await get_state(db, pipeline, owner_id, row.id)


# --- Read -----------------------------------------------------------------------


async def list_sessions(db: AsyncSession, owner_id: uuid.UUID) -> list[SessionSummary]:
    """List a user's sessions, newest first.

    Args:
        db: Database session.
        owner_id: The logged-in user.

    Returns:
        One short entry per session that has not expired.
    """
    query = (
        select(CVSession)
        .where(CVSession.owner_id == owner_id, CVSession.expires_at > datetime.now(UTC))
        .order_by(CVSession.created_at.desc())
    )
    return [
        SessionSummary(
            id=row.id,
            path=row.path,
            stage=_stage(row),
            role=(row.job_profile or {}).get("role", ""),
            fit=row.fit,
            ats_before=row.ats_before,
            ats_after=row.ats_after,
            created_at=row.created_at,
            expires_at=row.expires_at,
        )
        for row in await db.scalars(query)
    ]


async def get_state(
    db: AsyncSession, pipeline: Pipeline, owner_id: uuid.UUID, session_id: uuid.UUID
) -> SessionResponse:
    """Collect everything the frontend shows about one session.

    Args:
        db: Database session.
        pipeline: Gives access to the saved interview.
        owner_id: The logged-in user.
        session_id: The session.

    Returns:
        The state; results only when the CV is finished.

    Raises:
        SessionNotFoundError: Unknown, expired or somebody else's (404).
    """
    row = await _get_owned(db, owner_id, session_id)
    query = (
        select(ActivityEvent)
        .where(ActivityEvent.session_id == session_id)
        .order_by(ActivityEvent.seq)
    )
    events = (await db.scalars(query)).all()
    snapshot = await pipeline.graph.aget_state(_config(session_id))
    # Empty only if the server stopped before the first step was saved.
    state = CVState.model_validate(
        snapshot.values or {"session_id": str(session_id), "path": row.path, "jd_text": ""}
    )
    stage = _stage(row)
    done = stage == "done"
    return SessionResponse(
        id=row.id,
        path=state.path,
        stage=stage,
        created_at=row.created_at,
        expires_at=row.expires_at,
        removed_lines=state.removed_lines,
        unreadable_pages=state.unreadable_pages,
        job=state.job,
        gap_report=state.gap_report,
        question=state.current_question if stage == "interviewing" else None,
        questions_asked=state.questions_asked,
        max_questions=settings.max_interview_questions,
        history=state.history,
        # The row, not the checkpoint: it holds the user's edits.
        profile=CandidateProfile.model_validate(row.profile) if row.profile else None,
        original_cv=state.original_document,
        ats_before=state.ats_before,
        cv=state.document if done else None,
        claims=state.draft.all_claims() if done and state.draft else [],
        ats_after=state.ats_after if done else None,
        change_log=state.change_log if done else [],
        fact_check=state.fact_check if done else None,
        rejected_claims=state.rejected if done else [],
        letter=_letter_response(row, state.letter),
        activity=[ActivityResponse.model_validate(event) for event in events],
    )


# --- Interview and review -------------------------------------------------------


async def answer(
    db: AsyncSession,
    pipeline: Pipeline,
    owner_id: uuid.UUID,
    session_id: uuid.UUID,
    data: AnswerRequest,
) -> SessionResponse:
    """Give the user's answer to the graph and return the next question.

    Args:
        db: Database session.
        pipeline: The graph.
        owner_id: The logged-in user.
        session_id: The session.
        data: The answer and the id of the question it belongs to.

    Returns:
        The state with the next question, or in stage ``review``.

    Raises:
        SessionNotFoundError: Not this user's session (404).
        InvalidStageError: Not interviewing, or this question was already
            answered, e.g. by a double click (409).
        InvalidInputError: Empty or too long (422).
        UpstreamUnavailableError: The model failed (503). The question stays open
            and the same answer can be sent again.
    """
    row = await _get_owned(db, owner_id, session_id)
    if _stage(row) != "interviewing":
        raise InvalidStageError("There is no open question in this session.")
    text = data.text.strip()
    check_length("answer", text, 1, settings.answer_max_chars)
    await db.commit()

    with _only_one_at_a_time(session_id):
        config = _config(session_id)
        snapshot = await pipeline.graph.aget_state(config)
        question = CVState.model_validate(snapshot.values).current_question
        if question is None or question.id != data.question_id:
            raise InvalidStageError("This question was already answered.")
        if snapshot.next == ("read_answer",):
            # The model failed last time. Replace the saved answer, in case the
            # user changed it, and continue from there.
            await pipeline.graph.aupdate_state(
                config, {"last_answer": text}, as_node="wait_for_answer"
            )
            await _advance(db, pipeline, row, None)
        else:
            await _advance(db, pipeline, row, Command(resume=text))
    return await get_state(db, pipeline, owner_id, session_id)


async def update_profile(
    db: AsyncSession,
    pipeline: Pipeline,
    owner_id: uuid.UUID,
    session_id: uuid.UUID,
    data: ProfileUpdate,
) -> SessionResponse:
    """Save the facts and contact details as the user corrected them.

    A finished CV is removed, because it would no longer match the profile.

    Args:
        db: Database session.
        pipeline: Gives access to the original CV's facts.
        owner_id: The logged-in user.
        session_id: The session.
        data: The complete profile after editing.

    Returns:
        The state, in stage ``review``.

    Raises:
        SessionNotFoundError: Not this user's session (404).
        InvalidStageError: During the interview or while generating (409).
        InvalidInputError: Unknown ids, too much text, or instructions to an AI
            inside a fact (422).
    """
    row = await _get_owned(db, owner_id, session_id)
    if row.profile is None or _stage(row) not in _AFTER_INTERVIEW:
        raise InvalidStageError(_RUNNING if _stage(row) == "generating" else _NOT_FINISHED)
    check_length("profile", data.model_dump_json(), 0, settings.profile_max_chars)
    if any(contains_instructions(fact.value) for fact in data.facts):
        raise InvalidInputError("A fact contains instructions to an AI. Please reword it.")

    state = CVState.model_validate((await pipeline.graph.aget_state(_config(session_id))).values)
    original = state.original_profile.facts if state.original_profile else []
    current = CandidateProfile.model_validate(row.profile)
    profile = merge_profile(data, current, reserved=[fact.id for fact in original])
    await _claim(db, session_id, stage="review", profile=profile.model_dump(mode="json"))
    return await get_state(db, pipeline, owner_id, session_id)


def merge_profile(
    data: ProfileUpdate, current: CandidateProfile, reserved: list[str]
) -> CandidateProfile:
    """Combine the user's edits with the proof we already have.

    The browser sends no source or quote, so nobody can claim "from your CV" for
    something that is not in it.

    Args:
        data: The profile after editing.
        current: The profile before.
        reserved: Ids of the original CV's facts. A deleted one is never used
            again, or the change log would link two unrelated lines.

    Returns:
        Unchanged facts with their old proof; new and changed ones with the source
        ``profile_review``.

    Raises:
        InvalidInputError: If an id is unknown or used twice (422).
    """
    known = {fact.id: fact for fact in current.facts}
    given = [edit.id for edit in data.facts if edit.id is not None]
    if len(given) != len(set(given)) or not set(given) <= set(known):
        raise InvalidInputError("Each fact id must exist and be used once; leave it out if new.")
    numbers = [int(i[1:]) for i in [*known, *reserved] if i[1:].isdigit()]
    next_number = max(numbers, default=0) + 1

    facts = []
    for edit in data.facts:
        before = known.get(edit.id or "")
        if before and (before.type, before.value) == (edit.type, edit.value):
            facts.append(before.model_copy(update={"entry_id": edit.entry_id}))
            continue
        if before is None:
            fact_id, next_number = f"f{next_number}", next_number + 1
        else:
            fact_id = before.id
        facts.append(
            Fact(
                id=fact_id,
                type=edit.type,
                value=edit.value,
                entry_id=edit.entry_id,
                source="profile_review",
                source_ref="review",
                quote=edit.value,
            )
        )
    return CandidateProfile(contact=data.contact, facts=facts)


# --- Generate and download ------------------------------------------------------


async def claim_generation(
    db: AsyncSession, owner_id: uuid.UUID, session_id: uuid.UUID, template: TemplateName
) -> None:
    """Reserve the session for one generation run.

    Args:
        db: Database session.
        owner_id: The logged-in user.
        session_id: The session.
        template: The chosen look.

    Raises:
        SessionNotFoundError: Not this user's session (404).
        InvalidStageError: Interview not finished, no facts, two values for the same
            thing, or already running (409).
    """
    row = await _get_owned(db, owner_id, session_id)
    if _stage(row) == "generating":
        raise InvalidStageError(_RUNNING)
    if row.profile is None or _stage(row) not in _AFTER_INTERVIEW:
        raise InvalidStageError(_NOT_FINISHED)
    if not row.profile["facts"]:
        raise InvalidStageError("The profile has no facts. Please add some first.")
    if conflicts := find_conflicts(CandidateProfile.model_validate(row.profile)):
        kind = conflicts[0][0].type
        raise InvalidStageError(
            f"One job or course has more than one {kind}. "
            "Please choose at the review which is right."
        )
    await _claim(db, session_id, stage="generating", template=template)


async def claim_letter(db: AsyncSession, owner_id: uuid.UUID, session_id: uuid.UUID) -> None:
    """Reserve the session for writing one cover letter; an older letter is removed.

    Args:
        db: Database session.
        owner_id: The logged-in user.
        session_id: The session.

    Raises:
        SessionNotFoundError: Not this user's session (404).
        InvalidStageError: No finished CV, or a letter is already being written (409).
    """
    row = await _get_owned(db, owner_id, session_id)
    if _stage(row) != "done":
        raise InvalidStageError("Please generate the CV first; the letter uses the same facts.")
    result = await db.execute(
        update(CVSession)
        .where(CVSession.id == session_id, CVSession.stage == "done", _no_letter_running())
        .values(letter_status="writing", letter_json=null())
    )
    await db.commit()
    assert isinstance(result, CursorResult)
    if result.rowcount == 0:
        raise InvalidStageError(_RUNNING)


async def run_generation(
    sessions: async_sessionmaker[AsyncSession], pipeline: Pipeline, session_id: uuid.UUID
) -> None:
    """Write and check the CV. Runs in the background after the 202 response.

    Args:
        sessions: Opens a database session of its own.
        pipeline: The graph.
        session_id: A session reserved by `claim_generation`.
    """
    await _run_in_background(sessions, pipeline, session_id, task="generate")


async def run_letter(
    sessions: async_sessionmaker[AsyncSession], pipeline: Pipeline, session_id: uuid.UUID
) -> None:
    """Write and check the cover letter. Runs in the background after the 202 response.

    Args:
        sessions: Opens a database session of its own.
        pipeline: The graph.
        session_id: A session reserved by `claim_letter`.
    """
    await _run_in_background(sessions, pipeline, session_id, task="cover letter")


async def _run_in_background(
    sessions: async_sessionmaker[AsyncSession],
    pipeline: Pipeline,
    session_id: uuid.UUID,
    task: Literal["generate", "cover letter"],
) -> None:
    """Let the graph work without anybody waiting for the answer.

    Args:
        sessions: Opens a database session of its own.
        pipeline: The graph.
        session_id: The reserved session.
        task: What to write. If the letter fails, the CV is still finished.
    """
    is_letter = task == "cover letter"
    try:
        async with asyncio.timeout(settings.generation_timeout_s), sessions() as db:
            row = await db.get_one(CVSession, session_id)
            await db.commit()
            # "As if the review had just ended with this profile", or "as if the CV had
            # just been finished and a letter was wanted". Works the first time, after a
            # failure and for a repetition alike.
            change: dict[str, Any] = (
                {"letter": LetterWork()}
                if is_letter
                else {"profile": CandidateProfile.model_validate(row.profile)}
            )
            await pipeline.graph.aupdate_state(
                _config(session_id), change, as_node="finish" if is_letter else "review_profile"
            )
            await _advance(db, pipeline, row, None)
    except SessionNotFoundError:
        logger.info("Session was deleted during: %s", task)
    except Exception as exc:
        # Nobody waits for this task, so an error must end up in the session.
        reason = exc.code if isinstance(exc, DomainError) else type(exc).__name__
        logger.error("Background task failed: %s: %s", task, reason)
        failed = {"letter_status": "failed"} if is_letter else {"stage": "failed"}
        async with sessions() as db:
            await db.execute(update(CVSession).where(CVSession.id == session_id).values(**failed))
            await db.commit()
            await _erase_if_orphaned(db, pipeline.checkpointer, session_id)
        await pipeline.record(
            ActivityEntry(
                session_id=str(session_id),
                agent="System",
                step=task,
                decision=f"failed: {reason}",
            )
        )


async def render_file(
    db: AsyncSession,
    owner_id: uuid.UUID,
    session_id: uuid.UUID,
    content: Literal["cv", "letter"],
    kind: Literal["pdf", "docx"],
    template: TemplateName | None,
) -> bytes:
    """Make the PDF or DOCX of a finished CV or cover letter. Files are never stored.

    Args:
        db: Database session.
        owner_id: The logged-in user.
        session_id: The session.
        content: Which of the two documents.
        kind: The file format.
        template: The look; None takes the one chosen when the CV was generated.

    Returns:
        The file.

    Raises:
        SessionNotFoundError: Not this user's session (404).
        CVNotReadyError: No CV generated yet (404).
        LetterNotReadyError: No letter written yet (404).
        InvalidStageError: Still being generated (409).
    """
    row = await _get_owned(db, owner_id, session_id)
    if _stage(row) == "generating":
        raise InvalidStageError(_RUNNING)
    document: CVDocument | CoverLetter
    if content == "cv":
        if row.cv_json is None:
            raise CVNotReadyError()
        document = CVDocument.model_validate(row.cv_json)
    else:
        if _letter_status(row) == "writing":
            raise InvalidStageError(_RUNNING)
        if row.letter_json is None:
            raise LetterNotReadyError()
        document = CoverLetter.model_validate(row.letter_json)
    await db.commit()
    render = render_pdf if kind == "pdf" else render_docx
    look = template or row.template or "classic"
    return await anyio.to_thread.run_sync(render, document, look)


# --- Delete ---------------------------------------------------------------------


async def delete_session(
    db: AsyncSession, pipeline: Pipeline, owner_id: uuid.UUID, session_id: uuid.UUID
) -> None:
    """Delete a session with its interview, results and activity log.

    Args:
        db: Database session.
        pipeline: Knows where the interview is saved.
        owner_id: The logged-in user.
        session_id: The session.

    Raises:
        SessionNotFoundError: Not this user's session (404).
    """
    await _get_owned(db, owner_id, session_id)
    await _erase(db, pipeline.checkpointer, session_id)


async def delete_expired(db: AsyncSession, checkpointer: BaseCheckpointSaver) -> int:
    """Delete every session that is older than we promised to keep it.

    Args:
        db: Database session.
        checkpointer: Where the interviews are saved.

    Returns:
        How many sessions were deleted.
    """
    query = select(CVSession.id).where(CVSession.expires_at <= datetime.now(UTC))
    expired = (await db.scalars(query)).all()
    for session_id in expired:
        await _erase(db, checkpointer, session_id)
    return len(expired)


async def clean_up_regularly(
    sessions: async_sessionmaker[AsyncSession], checkpointer: BaseCheckpointSaver
) -> None:
    """Run `delete_expired` now and then once a day, until the app stops.

    Args:
        sessions: Opens a database session per run.
        checkpointer: Where the interviews are saved.
    """
    while True:
        try:
            async with sessions() as db:
                logger.info("Expired sessions deleted: %d", await delete_expired(db, checkpointer))
        except Exception as exc:  # a failed run must not end the loop; the next one repeats it
            logger.warning("Clean-up failed (%s)", type(exc).__name__)
        await asyncio.sleep(settings.cleanup_interval_hours * 3600)


# --- Helpers --------------------------------------------------------------------


def _config(session_id: uuid.UUID) -> RunnableConfig:
    """Tell LangGraph which saved interview to use."""
    return {"configurable": {"thread_id": str(session_id)}}


async def _get_owned(db: AsyncSession, owner_id: uuid.UUID, session_id: uuid.UUID) -> CVSession:
    """Load a session if it belongs to this user and has not expired, else 404."""
    row = await db.scalar(
        select(CVSession)
        .where(
            CVSession.id == session_id,
            CVSession.owner_id == owner_id,
            CVSession.expires_at > datetime.now(UTC),
        )
        # After `_advance` the row changed in the database: do not reuse the old object.
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise SessionNotFoundError()
    return row


def _stuck_since() -> datetime:
    """Return the moment before which a running session must have been interrupted."""
    return datetime.now(UTC) - timedelta(seconds=settings.generation_timeout_s + 30)


def _stage(row: CVSession) -> SessionStage:
    """Return the stage; work that a server restart cut off counts as failed."""
    if row.stage in ("analysing", "generating") and row.updated_at < _stuck_since():
        return "failed"
    return row.stage


def _letter_status(row: CVSession) -> LetterStatus | None:
    """Return the letter's status; like `_stage`, interrupted work counts as failed."""
    if row.letter_status == "writing" and row.updated_at < _stuck_since():
        return "failed"
    return row.letter_status


def _letter_response(row: CVSession, work: LetterWork | None) -> LetterResponse | None:
    """Describe the letter for the frontend; None if nobody asked for one.

    The row decides: the checkpoint still holds an old letter after the profile was edited.
    """
    status = _letter_status(row)
    if status is None:
        return None
    done = status == "done" and work is not None
    return LetterResponse(
        status=status,
        document=work.document if done else None,
        fact_check=work.fact_check if done else None,
        rejected_claims=work.rejected if done else [],
    )


def _no_letter_running() -> ColumnElement[bool]:
    """Say in SQL that no letter is being written, or that its writer is long dead."""
    return or_(
        CVSession.letter_status.is_(None),
        CVSession.letter_status != "writing",
        CVSession.updated_at < _stuck_since(),
    )


async def _claim(db: AsyncSession, session_id: uuid.UUID, **values: Any) -> None:
    """Change the stage only if no other request did so in the meantime.

    Check and change are one SQL statement, so of two clicks at the same moment
    only one can win. Earlier results are cleared. A letter in the making blocks this
    too: finishing later, it would put the old CV back.

    Args:
        db: Database session.
        session_id: The session.
        **values: Columns to set, including ``stage``.

    Raises:
        InvalidStageError: If the other request was faster (409).
    """
    free: ColumnElement[bool] = or_(
        CVSession.stage.in_(_AFTER_INTERVIEW),
        and_(CVSession.stage == "generating", CVSession.updated_at < _stuck_since()),
    )
    result = await db.execute(
        update(CVSession)
        .where(CVSession.id == session_id, free, _no_letter_running())
        .values(cv_json=null(), ats_after=None, letter_json=null(), letter_status=None, **values)
    )
    await db.commit()
    assert isinstance(result, CursorResult)
    if result.rowcount == 0:
        raise InvalidStageError(_RUNNING)


@contextmanager
def _only_one_at_a_time(session_id: uuid.UUID) -> Iterator[None]:
    """Refuse a second answer while the first one is still being read (409)."""
    if session_id in _busy:
        raise InvalidStageError("Your last answer is still being read.")
    _busy.add(session_id)
    try:
        yield
    finally:
        _busy.discard(session_id)


async def _advance(
    db: AsyncSession, pipeline: Pipeline, row: CVSession, value: CVState | Command | None
) -> None:
    """Run the graph until it pauses or ends, then copy the outcome into the row.

    Args:
        db: Database session; its connection is not in use during the run.
        pipeline: The graph.
        row: The session.
        value: The first state, an answer, or None to continue where it stopped.

    Raises:
        SessionNotFoundError: If the user deleted the session meanwhile (404).
    """
    session_id, config = row.id, trace_config(row.id, row.path)
    try:
        await pipeline.graph.ainvoke(value, config)
    except Exception:
        await _erase_if_orphaned(db, pipeline.checkpointer, session_id)
        raise
    snapshot = await pipeline.graph.aget_state(config)
    state = CVState.model_validate(snapshot.values)
    stage = _STAGE_BY_NODE[snapshot.next[0]] if snapshot.next else "done"

    def dump(part: Any) -> Any:
        return part.model_dump(mode="json") if part else null()

    letter = state.letter.document if state.letter else None
    result = await db.execute(
        update(CVSession)
        .where(CVSession.id == session_id)
        .values(
            stage=stage,
            job_profile=dump(state.job),
            profile=dump(state.profile),
            cv_json=dump(state.document),
            original_cv_json=dump(state.original_document),
            ats_before=state.ats_before.score if state.ats_before else None,
            ats_after=state.ats_after.score if state.ats_after else None,
            fit=state.gap_report.assessment.fit if state.gap_report else None,
            letter_json=dump(letter),
            letter_status="done" if letter else None,
        )
    )
    await db.commit()
    assert isinstance(result, CursorResult)
    if result.rowcount == 0:
        await _erase_if_orphaned(db, pipeline.checkpointer, session_id)
        raise SessionNotFoundError()


async def _erase(
    db: AsyncSession, checkpointer: BaseCheckpointSaver, session_id: uuid.UUID
) -> None:
    """Delete the interview, then the row (the activity log goes with it).

    In this order: if the second step fails, the row still shows what is left.
    """
    await checkpointer.adelete_thread(str(session_id))
    await db.execute(delete(CVSession).where(CVSession.id == session_id))
    await db.commit()


async def _erase_if_orphaned(
    db: AsyncSession, checkpointer: BaseCheckpointSaver, session_id: uuid.UUID
) -> None:
    """Clean up after a run whose session the user deleted in the meantime.

    The run went on saving checkpoints, and without a row nothing would ever
    delete that personal data.
    """
    exists = await db.scalar(select(CVSession.id).where(CVSession.id == session_id))
    await db.commit()
    if exists is None:
        await checkpointer.adelete_thread(str(session_id))
