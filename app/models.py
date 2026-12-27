"""SQLAlchemy ORM models (the relational tables in Neon).

Deleting a user deletes their sessions, and deleting a session deletes its
activity log: the database does this itself (``ON DELETE CASCADE``). LangGraph's
checkpoint tables live in the same database but are managed by LangGraph.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.config import settings
from app.db import Base


def _expiry() -> datetime:
    """Return the moment a session created now must be deleted."""
    return datetime.now(UTC) + timedelta(days=settings.session_ttl_days)


class User(Base):
    """An account that owns CV sessions.

    Attributes:
        id: Random UUID, so ids cannot be guessed or counted.
        email: Login name, unique across all users.
        full_name: Display name.
        hashed_password: Argon2 hash; the plain password is never stored.
        created_at: Set by the database when the row is inserted.
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # 320 = the longest valid email address (64 local part + @ + 255 domain).
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    hashed_password: Mapped[str] = mapped_column(String(255))
    # server_default: the database clock sets it, so every row uses one time source.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CVSession(Base):
    """One CV being built or optimised; the id is also the LangGraph thread_id.

    Attributes:
        id: Session id and thread id, so the row and its checkpoints belong together.
        owner_id: The user; only they may see the session.
        path: ``A`` (build from scratch) or ``B`` (optimise a CV).
        stage: analysing, interviewing, review, generating, done or failed.
        job_profile: Result of the job analysis.
        profile: The candidate profile, including the user's edits.
        cv_json: The finished CV; PDF and DOCX are rendered from it on demand.
        original_cv_json: Path B: the uploaded CV in the same shape.
        ats_before: Path B: score of the original CV.
        ats_after: Score of the finished CV.
        fit: strong, partial or weak.
        template: Chosen CV layout.
        letter_json: The finished cover letter, if the user asked for one.
        letter_status: writing, done, failed, or None. Not a stage: the CV stays
            available while its letter is written.
        created_at: Set by the database.
        updated_at: Changed on every update.
        expires_at: After this moment the session is deleted.
    """

    __tablename__ = "cv_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    path: Mapped[Literal["A", "B"]] = mapped_column(String(1))
    stage: Mapped[str] = mapped_column(String(20), default="analysing")
    job_profile: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    cv_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    original_cv_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ats_before: Mapped[float | None] = mapped_column(Float)
    ats_after: Mapped[float | None] = mapped_column(Float)
    fit: Mapped[str | None] = mapped_column(String(10))
    template: Mapped[str | None] = mapped_column(String(20))
    letter_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    letter_status: Mapped[Literal["writing", "done", "failed"] | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    # Indexed: the clean-up task looks for expired sessions.
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_expiry, index=True
    )


class ActivityEvent(Base):
    """One agent step, shown in the Agent Activity panel. Never holds CV text.

    Attributes:
        id: Random UUID.
        session_id: The session it belongs to.
        seq: Number given by the database, used to sort. Two parallel steps cannot
            get the same one, which "highest so far + 1" in our code could.
        agent: e.g. ``Analyst``.
        step: e.g. ``gap analysis``.
        decision: Short text with ids and counts only.
        verdicts: The Fact-Checker's verdicts, if any.
        model: Model id; None for steps that are plain code.
        prompt_version: e.g. ``analyst_gap.v1``.
        tokens_in: Input tokens, including a retry.
        tokens_out: Output tokens, including a retry.
        latency_ms: Time spent waiting for the model.
        created_at: Set by the database.
    """

    __tablename__ = "activity_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cv_sessions.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True))
    agent: Mapped[str] = mapped_column(String(50))
    step: Mapped[str] = mapped_column(String(50))
    decision: Mapped[str] = mapped_column(String(500))
    verdicts: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    model: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(100))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
