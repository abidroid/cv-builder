"""Real round trip to the Neon ``test`` branch (skipped when TEST_DATABASE_URL is unset)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.deps import connected_session
from app.models import User


async def test_user_round_trip(db_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    async with db_sessionmaker() as session:
        session.add(User(email="ada@example.com", full_name="Ada Test", hashed_password="x"))
        await session.commit()

    async with db_sessionmaker() as session:
        user = (await session.execute(select(User))).scalar_one()

    assert user.email == "ada@example.com"
    assert user.id is not None
    assert user.created_at is not None  # set by the database clock


async def test_connected_session_opens_a_connection(
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with db_sessionmaker() as session:
        connected = await connected_session(session)

        assert connected is session
        assert session.in_transaction()
