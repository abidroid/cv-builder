"""Async database setup for Neon PostgreSQL: engine, sessions, LangGraph checkpointer.

Driver: psycopg 3 (``postgresql+psycopg://``). It is the same driver the
LangGraph Postgres checkpointer needs, so the app uses one driver, and it
accepts Neon's ``?sslmode=require`` query string as-is.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import settings
from app.exceptions import UpstreamUnavailableError
from app.schemas.state import CHECKPOINTED_TYPES

logger = logging.getLogger(__name__)

# Errors that mean "could not reach the database" and are worth another try:
# Neon may be waking from suspend, or the network may have blipped.
CONNECTION_ERRORS = (OperationalError, InterfaceError, OSError, TimeoutError)

# Seconds psycopg waits for a new connection before giving up (the retry below
# then tries again). Without it a dead network could hang a request for minutes.
CONNECT_TIMEOUT_S = 10


def to_psycopg_url(raw_url: str) -> URL:
    """Point a Neon connection string at SQLAlchemy's psycopg 3 driver.

    Args:
        raw_url: Connection string exactly as copied from the Neon console
            (``postgresql://user:pass@host/db?sslmode=require``).

    Returns:
        The same URL with the ``postgresql+psycopg`` driver name; query
        parameters such as ``sslmode`` are kept, psycopg understands them.
    """
    return make_url(raw_url).set(drivername="postgresql+psycopg")


def create_db_engine(database_url: str, **engine_kwargs: Any) -> AsyncEngine:
    """Create an async engine configured for Neon serverless PostgreSQL.

    Args:
        database_url: Neon connection string (any ``postgresql://`` form).
        **engine_kwargs: Extra options for `create_async_engine`, for example
            ``poolclass=NullPool`` for Alembic and the test suite.

    Returns:
        A configured `AsyncEngine`. No connection is opened until first use.
    """
    return create_async_engine(
        to_psycopg_url(database_url),
        connect_args={"connect_timeout": CONNECT_TIMEOUT_S},
        # Neon suspends idle computes and drops their connections, so test each
        # pooled connection before use and never keep one longer than 5 minutes.
        pool_pre_ping=True,
        pool_recycle=300,
        # A database error would otherwise quote the values, e.g. a whole profile.
        hide_parameters=True,
        **engine_kwargs,
    )


engine = create_db_engine(settings.database_url.get_secret_value())

# expire_on_commit=False keeps attributes loaded after commit, so a service can
# return an object it just saved without a lazy reload (which async cannot do).
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Parent class of every ORM model; its metadata describes all tables."""


async def connect_with_retries(session: AsyncSession) -> None:
    """Open the session's connection now, retrying with exponential backoff.

    A session normally connects lazily on its first query, in the middle of a
    service. Connecting up front means a Neon outage is retried in one place
    and becomes a clean 503 before any work is done.

    Args:
        session: The new session.

    Raises:
        UpstreamUnavailableError: If the database is still unreachable after
            ``settings.db_max_retries`` attempts (503).
    """
    retrying = AsyncRetrying(
        retry=retry_if_exception_type(CONNECTION_ERRORS),
        stop=stop_after_attempt(settings.db_max_retries),
        wait=wait_exponential(multiplier=0.5, max=4),
    )
    try:
        async for attempt in retrying:
            with attempt:
                await session.connection()
    except RetryError as exc:
        # Exception type only: driver messages can contain the host name.
        cause = exc.last_attempt.exception()
        logger.warning(
            "Database unreachable after %d attempts (%s)",
            settings.db_max_retries,
            type(cause).__name__,
        )
        raise UpstreamUnavailableError() from exc


async def get_db() -> AsyncIterator[AsyncSession]:
    """Provide one database session per request (FastAPI dependency).

    The session connects lazily. /health uses it directly (it has its own
    short timeout); every other route goes through `app.deps.SessionDep`,
    which connects it first with retries. Tests override this one function
    to swap in a fake or the Neon test branch.

    Yields:
        An `AsyncSession`, closed automatically when the request finishes.
    """
    async with SessionLocal() as session:
        yield session


def checkpoint_serializer() -> JsonPlusSerializer:
    """Build the serializer that turns a saved state back into our Pydantic objects.

    Returns:
        A serializer that rebuilds the types in ``CHECKPOINTED_TYPES`` only.
    """
    return JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINTED_TYPES)


@asynccontextmanager
async def open_checkpointer(database_url: str) -> AsyncIterator[AsyncPostgresSaver]:
    """Open the store where LangGraph saves every session's state.

    It has its own pool because LangGraph uses psycopg directly, not SQLAlchemy.

    Args:
        database_url: Neon connection string (any ``postgresql://`` form).

    Yields:
        A checkpointer whose tables exist. The pool closes when the block ends.
    """
    # psycopg wants a plain "postgresql://" address without SQLAlchemy's driver name.
    conninfo = (
        to_psycopg_url(database_url)
        .set(drivername="postgresql")
        .render_as_string(hide_password=False)
    )
    pool: AsyncConnectionPool[AsyncConnection[DictRow]] = AsyncConnectionPool(
        conninfo,
        # Keep nothing open while idle: Neon suspends and drops idle connections.
        min_size=0,
        max_size=5,
        # Test a connection before use, and never keep one longer than 5 minutes
        # (the same rules as the SQLAlchemy engine above).
        check=AsyncConnectionPool.check_connection,
        max_lifetime=300,
        open=False,
        kwargs={
            # LangGraph needs these: each statement is saved at once, and rows are dicts.
            "autocommit": True,
            "row_factory": dict_row,
            "prepare_threshold": 0,
            "connect_timeout": CONNECT_TIMEOUT_S,
        },
    )
    async with pool:
        checkpointer = AsyncPostgresSaver(pool, serde=checkpoint_serializer())
        # Creates LangGraph's own tables the first time, then does nothing.
        await checkpointer.setup()
        yield checkpointer
