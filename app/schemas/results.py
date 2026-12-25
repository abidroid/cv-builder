"""What plain code reports about the finished CV: the ATS score and the change log."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AtsReport(BaseModel):
    """How well a CV matches the words and shape an ATS looks for.

    Attributes:
        score: 0 to 100; the sum of the points below.
        points: Points earned per part (must-have, nice-to-have, sections, format).
        max_points: Points possible per part, so every lost point is visible.
        matched: Keywords found in the CV.
        missing_must_have: Required keywords that are not in the CV.
        missing_nice_to_have: Optional keywords that are not in the CV.
        notes: Plain sentences about missing sections, length or dates.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "score": 70.0,
                    "points": {
                        "must_have": 30.0,
                        "nice_to_have": 15.0,
                        "sections": 15.0,
                        "format": 10.0,
                    },
                    "max_points": {
                        "must_have": 60.0,
                        "nice_to_have": 15.0,
                        "sections": 15.0,
                        "format": 10.0,
                    },
                    "matched": ["SQL", "Python"],
                    "missing_must_have": ["Power BI"],
                    "missing_nice_to_have": [],
                    "notes": [],
                }
            ]
        }
    )

    score: float = Field(ge=0, le=100)
    points: dict[str, float]
    max_points: dict[str, float]
    matched: list[str]
    missing_must_have: list[str]
    missing_nice_to_have: list[str]
    notes: list[str]


class Change(BaseModel):
    """One line of the Path B change log.

    Attributes:
        kind: ``reworded``, ``added`` (from the interview) or ``removed``.
        section: Where on the CV it happened.
        before: The original wording; empty if added.
        after: The new wording; empty if removed.
        reason: Why, in one sentence.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "kind": "reworded",
                    "section": "experience",
                    "before": "Made dashboards for shops in Power BI",
                    "after": "Built Power BI dashboards for shops.",
                    "reason": "Puts the tool the job asks for first.",
                }
            ]
        }
    )

    kind: Literal["reworded", "added", "removed"]
    section: Literal["summary", "experience", "projects", "education", "skills"]
    before: str
    after: str
    reason: str
