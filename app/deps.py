"""FastAPI dependencies shared by routes: database, logged-in user, graph, models.

Type aliases such as ``SessionDep`` keep route signatures short and make every
dependency swappable in tests through ``app.dependency_overrides``.
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import connect_with_retries, get_db
from app.exceptions import InvalidCredentialsError
from app.models import User
from app.services import auth_service

# Reads the "Authorization: Bearer" header and gives Swagger its Authorize button.
# auto_error=False: we answer a missing token ourselves, in our own error shape.
_bearer = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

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


async def get_current_user(
    request: Request, db: SessionDep, token: Annotated[str | None, Depends(_bearer)]
) -> User:
    """Let the request through only with a valid token.

    Args:
        request: Remembers the user id for the log line and the rate limits.
        db: Database session.
        token: The bearer token, or None.

    Returns:
        The logged-in user.

    Raises:
        InvalidCredentialsError: If the token is missing or not valid (401).
    """
    if token is None:
        raise InvalidCredentialsError("Please log in first.")
    user = await auth_service.get_user(db, token)
    request.state.user_id = str(user.id)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_graph(request: Request) -> CompiledStateGraph:
    """Return the graph that was built once at startup."""
    return request.app.state.graph


GraphDep = Annotated[CompiledStateGraph, Depends(get_graph)]


def get_checkpointer(graph: GraphDep) -> BaseCheckpointSaver:
    """Return the store that holds the saved interviews."""
    assert isinstance(graph.checkpointer, BaseCheckpointSaver)
    return graph.checkpointer


CheckpointerDep = Annotated[BaseCheckpointSaver, Depends(get_checkpointer)]
