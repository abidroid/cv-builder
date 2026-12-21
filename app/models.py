"""SQLAlchemy ORM models (the relational tables in Neon).

Phase 0 defines `User` only; `CVSession` and `ActivityEvent` are added with
their own migrations when the session API is built.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
