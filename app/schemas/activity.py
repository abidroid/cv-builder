"""One line of the Agent Activity log, as the graph reports it."""

from collections.abc import Awaitable, Callable

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.checks import Verdict


class ActivityEntry(BaseModel):
    """What one agent step did and what it cost.

    Privacy: ``decision`` may hold ids, counts and fixed words only, never text
    from the CV, the job description or an answer.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "session_id": "3f2a9c1e-5b7d-4e0f-8a6b-2c4d1e3f5a7b",
                    "agent": "Analyst",
                    "step": "gap analysis",
                    "decision": "fit: partial; 5 matched, 1 transferable, 2 missing",
                    "model": "claude-haiku-5-5",
                    "prompt_version": "analyst_gap.v1",
                    "tokens_in": 2100,
                    "tokens_out": 640,
                    "latency_ms": 4200.0,
                }
            ]
        }
    )

    session_id: str
    agent: str
    step: str
    decision: str = Field(max_length=500)
    verdicts: list[dict[str, str]] | None = Field(
        default=None, description="Fact-Checker only: claim id, verdict and layer."
    )
    model: str | None = Field(default=None, description="Null when no model was called.")
    prompt_version: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0


def summarise_verdicts(verdicts: list[Verdict]) -> list[dict[str, str]]:
    """Prepare verdicts for the log.

    Args:
        verdicts: The Fact-Checker's verdicts.

    Returns:
        The same without the reasons, because a reason quotes the CV. The user can
        still read them: they are kept in the session state.
    """
    return [verdict.model_dump(exclude={"reason"}) for verdict in verdicts]


# The graph calls this after each step. Passing it in keeps the graph free of
# database code: the app saves to Neon, tests collect entries in a list.
RecordActivity = Callable[[ActivityEntry], Awaitable[None]]
