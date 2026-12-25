"""Save the Agent Activity log to Neon."""

import logging
import uuid

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import ActivityEvent
from app.schemas.activity import ActivityEntry, RecordActivity

logger = logging.getLogger(__name__)


def create_activity_recorder(sessions: async_sessionmaker[AsyncSession]) -> RecordActivity:
    """Build the function the graph calls after each agent step.

    Args:
        sessions: Opens database sessions. Each entry gets its own, because two
            parallel steps must not share one connection.

    Returns:
        An async function that saves one entry.
    """

    async def record(entry: ActivityEntry) -> None:
        """Save one entry; a failure is logged and does not stop the interview."""
        values = entry.model_dump(exclude={"session_id"})
        try:
            async with sessions() as session:
                session.add(ActivityEvent(session_id=uuid.UUID(entry.session_id), **values))
                await session.commit()
        except (SQLAlchemyError, OSError) as exc:
            # The user's answer matters more than a line in the log.
            logger.warning("Activity not saved: step=%s (%s)", entry.step, type(exc).__name__)

    return record
