"""FastAPI dependencies shared by routes (database sessions; later user, graph, LLMs).

Type aliases such as ``SessionDep`` keep route signatures short and make every
dependency swappable in tests through ``app.dependency_overrides``.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import connect_with_retries, get_db

# Lazy session: connects on first query. Only /health uses it, under its own timeout.
LazySessionDep = Annotated[AsyncSession, Depends(get_db)]


async def connected_session(session: LazySessionDep) -> AsyncSession:
    """Return the request's session with a live connection, opened with retries.

    Args:
        session: The lazy session from `get_db`.

    Returns:
        The same session, now connected.

    Raises:
        UpstreamUnavailableError: If Neon cannot be reached (503).
    """
    await connect_with_retries(session)
    return session


# What every normal route uses: Neon reached (with retries) before any work starts.
SessionDep = Annotated[AsyncSession, Depends(connected_session)]
