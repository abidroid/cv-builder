"""Health check: is the database reachable right now?"""

import asyncio
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.exceptions import UpstreamUnavailableError
from app.schemas.api import HealthChecks, HealthResponse

logger = logging.getLogger(__name__)


async def check_health(session: AsyncSession) -> HealthResponse:
    """Run ``SELECT 1`` on Neon under a short timeout.

    No retries on purpose: a health check must answer fast, and Render calls
    it again every few seconds, which already acts as the retry.

    Args:
        session: The request's (lazy) database session.

    Returns:
        ``status="ok"`` with the version and per-check results.

    Raises:
        UpstreamUnavailableError: If the database did not answer in time (503),
            so Render marks the instance unhealthy.
    """
    try:
        await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=settings.health_timeout_s)
    except Exception as exc:  # any failure (timeout, refused, auth) means unhealthy
        # Type only: driver messages can contain the connection string's host.
        logger.warning("Health check failed: database (%s)", type(exc).__name__)
        raise UpstreamUnavailableError("The database is not reachable.") from exc
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        environment=settings.app_env,
        checks=HealthChecks(database="ok"),
    )
