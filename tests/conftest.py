"""Shared pytest fixtures.

Two kinds of app fixture:
- ``client``: fake database session, for tests that need no tables (/health, errors).
- ``db_engine``: the real Neon ``test`` branch (TEST_DATABASE_URL), tables created
  once per run and emptied before every test that uses them; skipped if unset.
"""

import asyncio
import os
import sys

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

# Set BEFORE importing the app: settings are read at import time. Environment
# variables beat .env, so tests always use dummy secrets and can never touch the
# dev database or call a real LLM. TEST_DATABASE_URL still comes from .env.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "postgresql://test:test@localhost:5432/unused"
os.environ["JWT_SECRET"] = "test-secret-not-for-production-0123456789"
os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"

# TEST_SCHEMA=a gives this run its own set of tables on the test branch, so several
# groups of database tests can run at the same time without emptying each other's.
TEST_SCHEMA = os.environ.get("TEST_SCHEMA", "public")
_test_url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(".env").get("TEST_DATABASE_URL")
if _test_url and TEST_SCHEMA != "public":
    os.environ["TEST_DATABASE_URL"] = (
        make_url(_test_url)
        .update_query_dict({"options": f"-csearch_path={TEST_SCHEMA}"})
        .render_as_string(hide_password=False)
    )

# psycopg's async mode cannot run on Windows' default (Proactor) event loop;
# the selector loop works. Linux (CI, Render) needs nothing.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from collections.abc import AsyncIterator, Awaitable, Callable  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from langchain_core.runnables import RunnableConfig  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402
from pydantic import SecretStr  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker  # noqa: E402

from app import models  # noqa: E402, F401  # registers the tables on Base.metadata
from app.config import settings  # noqa: E402
from app.db import Base, checkpoint_serializer, create_db_engine, get_db  # noqa: E402
from app.deps import get_pipeline, get_session_factory  # noqa: E402
from app.graph import Pipeline, build_graph  # noqa: E402
from app.llm import FakeLLM  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas.activity import ActivityEntry  # noqa: E402
from app.schemas.interview import MessageVerdict  # noqa: E402
from app.schemas.letter import LetterWork  # noqa: E402
from app.schemas.profile import CandidateProfile  # noqa: E402
from app.schemas.state import CVState  # noqa: E402
from app.security import create_access_token, limiter  # noqa: E402
from app.services.activity_service import create_activity_recorder  # noqa: E402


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

    Connections are pooled as in the real app: opening one to Neon takes over a
    second, and a flow test needs dozens. This is safe because all tests share one
    event loop (see pyproject.toml); a connection only works on the loop that
    opened it.
    """
    if settings.test_database_url is None:
        pytest.skip("TEST_DATABASE_URL is not set; skipping tests that need Neon.")
    engine = create_db_engine(settings.test_database_url.get_secret_value())
    async with engine.begin() as conn:
        await conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{TEST_SCHEMA}"'))
        # create_all skips tables that exist, so a new column would never arrive.
        await conn.run_sync(Base.metadata.drop_all)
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


@pytest.fixture(autouse=True)
def reset_rate_limits() -> None:
    """Start every test with fresh counters; they are shared by the whole process."""
    limiter.reset()


@pytest.fixture
def db_app(db_sessionmaker: async_sessionmaker[AsyncSession]) -> FastAPI:
    """Build an app on the Neon test branch; a test adds its own graph if needed."""

    async def test_db() -> AsyncIterator[AsyncSession]:
        async with db_sessionmaker() as session:
            yield session

    application = create_app()
    application.dependency_overrides[get_db] = test_db
    return application


@pytest.fixture
async def api(db_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Yield an HTTP client for the app on the test database, not logged in."""
    transport = httpx.ASGITransport(app=db_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
async def make_user(
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> Callable[[str], Awaitable[dict[str, str]]]:
    """Return a function that creates a user and gives back their auth header."""

    async def create(email: str) -> dict[str, str]:
        async with db_sessionmaker() as session:
            user = models.User(email=email, full_name="Test User", hashed_password="x")
            session.add(user)
            await session.commit()
        return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}

    return create


@pytest.fixture
def use_models(
    db_app: FastAPI, db_sessionmaker: async_sessionmaker[AsyncSession]
) -> Callable[[FakeLLM, FakeLLM], Pipeline]:
    """Return a function that gives the app a graph with two scripted models."""

    def install(haiku: FakeLLM, sonnet: FakeLLM) -> Pipeline:
        haiku.defaults = {MessageVerdict: MessageVerdict(kind="on_topic")}
        record = create_activity_recorder(db_sessionmaker)
        saver = InMemorySaver(serde=checkpoint_serializer())
        graph = build_graph(saver, lambda: haiku, lambda: sonnet, record)
        pipeline = Pipeline(graph, record, vision=lambda: haiku)
        db_app.dependency_overrides[get_pipeline] = lambda: pipeline
        db_app.dependency_overrides[get_session_factory] = lambda: db_sessionmaker
        return pipeline

    return install


# --- The graph with scripted models -------------------------------------------


class GraphHarness:
    """The real graph with scripted models, saving to memory.

    Attributes:
        haiku: The Analyst's script.
        sonnet: The Interviewer's script.
        activity: Every activity entry, in order.
        graph: The compiled graph.
    """

    def __init__(self, haiku: FakeLLM, sonnet: FakeLLM) -> None:
        """Build the graph around two scripts."""
        self.haiku = haiku
        # Most tests are not about the chat guard, so it lets everything pass.
        haiku.defaults = {MessageVerdict: MessageVerdict(kind="on_topic")}
        self.sonnet = sonnet
        self.activity: list[ActivityEntry] = []
        self.graph = build_graph(
            InMemorySaver(serde=checkpoint_serializer()),
            lambda: haiku,
            lambda: sonnet,
            self._record,
        )
        self._config: RunnableConfig = {"configurable": {"thread_id": "t"}}

    async def _record(self, entry: ActivityEntry) -> None:
        """Collect an entry instead of saving it to a database."""
        self.activity.append(entry)

    async def send(self, value: CVState | Command | None) -> CVState:
        """Run the graph until it pauses, and return the saved state."""
        await self.graph.ainvoke(value, self._config)
        return await self.state()

    async def answer(self, text: str) -> CVState:
        """Answer the current question."""
        return await self.send(Command(resume=text))

    async def ask_for_letter(self) -> CVState:
        """Ask for a cover letter after the CV, as the session service does."""
        await self.graph.aupdate_state(self._config, {"letter": LetterWork()}, as_node="finish")
        return await self.send(None)

    async def write_again(self, profile: CandidateProfile) -> CVState:
        """Generate the CV once more, as the session service does."""
        update = {"profile": profile}
        await self.graph.aupdate_state(self._config, update, as_node="review_profile")
        return await self.send(None)

    async def state(self) -> CVState:
        """Load the state from the checkpoint."""
        return CVState.model_validate((await self.graph.aget_state(self._config)).values)

    async def waiting_in(self) -> tuple[str, ...]:
        """Name the node(s) the graph will continue with; empty when finished."""
        return (await self.graph.aget_state(self._config)).next


@pytest.fixture
def harness() -> type[GraphHarness]:
    """Return the harness class; a test creates it with its own scripts."""
    return GraphHarness
