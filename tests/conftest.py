"""Shared pytest fixtures.

Two kinds of app fixture:
- ``client``: fake database session, for tests that need no tables (/health, errors).
- ``db_engine``: the real Neon ``test`` branch (TEST_DATABASE_URL), tables created
  once per run and emptied before every test that uses them; skipped if unset.
"""

import asyncio
import os
import sys

# Set BEFORE importing the app: settings are read at import time. Environment
# variables beat .env, so tests always use dummy secrets and can never touch the
# dev database or call a real LLM. TEST_DATABASE_URL still comes from .env.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "postgresql://test:test@localhost:5432/unused"
os.environ["JWT_SECRET"] = "test-secret-not-for-production"
os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"

# psycopg's async mode cannot run on Windows' default (Proactor) event loop;
# the selector loop works. Linux (CI, Render) needs nothing.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from collections.abc import AsyncIterator  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from dotenv import dotenv_values  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from pydantic import SecretStr  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app import models  # noqa: E402, F401  # registers the tables on Base.metadata
from app.config import settings  # noqa: E402
from app.db import Base, create_db_engine, get_db  # noqa: E402
from app.main import create_app  # noqa: E402


class FakeSession:
    """Stands in for `AsyncSession` where a test needs no real database.

    Attributes:
        fail: When True, every call raises, simulating Neon being down.
    """

    def __init__(self, fail: bool = False) -> None:
        """Create the fake.

        Args:
            fail: Whether every call should raise.
        """
        self.fail = fail

    async def execute(self, *args: object, **kwargs: object) -> None:
        """Pretend to run a statement.

        Args:
            *args: Ignored.
            **kwargs: Ignored.

        Raises:
            ConnectionError: If the fake was set to fail.
        """
        if self.fail:
            raise ConnectionError("database down")

    async def connection(self) -> None:
        """Pretend to open a connection (used by `connect_with_retries`).

        Raises:
            ConnectionError: If the fake was set to fail.
        """
        if self.fail:
            raise ConnectionError("database down")


@pytest.fixture
def fake_session() -> FakeSession:
    """Return a working fake session; a test sets ``.fail = True`` to break it."""
    return FakeSession()


@pytest.fixture
def app(fake_session: FakeSession) -> FastAPI:
    """Build a fresh app whose database session is the fake."""
    application = create_app()
    application.dependency_overrides[get_db] = lambda: fake_session
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Yield an HTTP client that calls the app in-process (no real server)."""
    # raise_app_exceptions=False lets an unhandled error come back as our 500
    # response instead of crashing the test.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
def live_api_key() -> SecretStr:
    """Return the real Anthropic key from .env, for ``-m live`` tests only.

    Everything else keeps the dummy key set above, so a test that forgets to
    use `FakeLLM` fails instead of spending money.
    """
    key = dotenv_values(".env").get("ANTHROPIC_API_KEY")
    if not key:
        pytest.skip("ANTHROPIC_API_KEY is not set in .env; skipping live tests.")
    return SecretStr(key)


# --- Real database (Neon test branch) -----------------------------------------


@pytest.fixture(scope="session")
async def db_engine() -> AsyncIterator[AsyncEngine]:
    """Connect to the Neon ``test`` branch and create the tables once per run.

    NullPool opens a fresh connection for each use and closes it afterwards,
    so no connection outlives the test that opened it.
    """
    if settings.test_database_url is None:
        pytest.skip("TEST_DATABASE_URL is not set; skipping tests that need Neon.")
    engine = create_db_engine(settings.test_database_url.get_secret_value(), poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_sessionmaker(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Empty every table, then return a session factory bound to the test database.

    Truncating BEFORE each test (not after) means a crashed test can never
    leave rows behind that break the next one.
    """
    async with db_engine.begin() as conn:
        await conn.execute(text("TRUNCATE users RESTART IDENTITY CASCADE"))
    return async_sessionmaker(db_engine, expire_on_commit=False)
