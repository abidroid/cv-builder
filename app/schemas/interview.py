"""The interview: topics to cover (slots) and the question asked each turn."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Slot(BaseModel):
    """One topic the interview must cover, like a blank on a form.

    Attributes:
        id: Unique slot id.
        topic: What we need to learn.
        priority: Asked in this order: basics, must-haves, nice-to-haves, achievements.
        requirement_id: The job requirement behind the slot; None for basics.
        status: ``declined`` means the user has no such experience or skipped;
            nothing is ever filled in for them.
        followups: Follow-up questions already asked (limited in config).
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "s1",
                    "topic": "Experience with Power BI",
                    "priority": "must_have",
                    "requirement_id": "r2",
                    "status": "open",
                    "followups": 0,
                }
            ]
        }
    )

    id: str = Field(min_length=1)
    topic: str = Field(min_length=1, description="What we need to learn.")
    priority: Literal["basic", "must_have", "nice_to_have", "achievement"]
    requirement_id: str | None = Field(description="Job requirement id; null for basics.")
    status: Literal["open", "filled", "declined"] = "open"
    followups: int = Field(default=0, ge=0, description="Follow-ups already asked.")


class Question(BaseModel):
    """One question shown to the user; facts from the answer cite its id."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "q3",
                    "slot_id": "s1",
                    "text": "Which tools did you use to build those dashboards?",
                    "is_followup": True,
                }
            ]
        }
    )

    id: str = Field(min_length=1)
    slot_id: str = Field(description="The slot this question tries to fill.")
    text: str = Field(min_length=1, description="The question, in plain words.")
    is_followup: bool = Field(description="True if it follows up a vague answer.")
