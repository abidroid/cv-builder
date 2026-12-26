"""``GET /health``: liveness and database check, used by Render's health check."""

from fastapi import APIRouter

from app.deps import LazySessionDep
from app.schemas.api import HealthResponse, error_responses
from app.services.health_service import check_health

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    summary="Check that the API and its database are up",
    description=(
        "Public. Runs `SELECT 1` on the Neon database with a 3-second timeout. "
        "Returns 200 when everything is reachable, 503 otherwise. Render calls it "
        "to decide whether the instance is healthy."
    ),
    response_model=HealthResponse,
    status_code=200,
    responses=error_responses(503),
)
async def health(session: LazySessionDep) -> HealthResponse:
    """Report whether the service and its database are healthy.

    Args:
        session: The request's database session.

    Returns:
        The health report.
    """
    return await check_health(session)
