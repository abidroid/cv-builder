"""Pause and resume on the Neon ``test`` branch, as after a server restart."""

import uuid

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.db import open_checkpointer
from app.graph import build_graph
from app.llm import FakeLLM
from app.models import ActivityEvent, CVSession, User
from app.schemas.interview import MessageVerdict
from app.schemas.state import CVState
from app.services.activity_service import create_activity_recorder
from tests.builders import JD, make_job, make_plan, reading, tool


async def test_interview_resumes_after_a_restart_and_is_logged(
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with db_sessionmaker() as session:
        user = User(email="ada@example.com", full_name="Ada Test", hashed_password="x")
        session.add(user)
        await session.flush()
        cv_session = CVSession(owner_id=user.id, path="A")
        session.add(cv_session)
        await session.commit()

    url = settings.test_database_url.get_secret_value()
    session_id = str(cv_session.id)
    config = {"configurable": {"thread_id": session_id}}
    record = create_activity_recorder(db_sessionmaker)

    def new_graph(checkpointer, haiku: FakeLLM, sonnet: FakeLLM) -> CompiledStateGraph:  # noqa: ANN001
        return build_graph(checkpointer, lambda: haiku, lambda: sonnet, record)

    async with open_checkpointer(url) as checkpointer:
        graph = new_graph(checkpointer, FakeLLM(make_job()), FakeLLM(make_plan("s4")))
        await graph.ainvoke(CVState(session_id=session_id, path="A", jd_text=JD), config)

    # New pool, new graph, new models: only Neon remembers the interview.
    async with open_checkpointer(url) as checkpointer:
        sonnet = FakeLLM(reading("answered", tool("Tableau", "I know Tableau")))
        guard = FakeLLM(MessageVerdict(kind="on_topic"))
        graph = new_graph(checkpointer, guard, sonnet)
        try:
            await graph.ainvoke(Command(resume="I know Tableau"), config)
            state = CVState.model_validate((await graph.aget_state(config)).values)
        finally:
            await checkpointer.adelete_thread(session_id)

    assert state.current_question.id == "q2"
    assert [fact.value for fact in state.profile.facts] == ["Tableau"]
    assert len(sonnet.calls) == 1  # the first question was not written again

    async with db_sessionmaker() as session:
        query = select(ActivityEvent).order_by(ActivityEvent.seq)
        events = (await session.execute(query)).scalars().all()
    assert [event.step for event in events] == [
        "job analysis",
        "plan",
        "chat check",
        "read answer",
    ]
    assert "Tableau" not in " ".join(event.decision for event in events)


async def test_failed_activity_write_does_not_raise(
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    from app.schemas.activity import ActivityEntry

    record = create_activity_recorder(db_sessionmaker)
    unknown_session = str(uuid.uuid4())
    await record(ActivityEntry(session_id=unknown_session, agent="x", step="x", decision="x"))
