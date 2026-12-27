"""The interview: topics to cover (slots), questions, and what an answer told us.

`AnsweredFact`, `AnswerReading`, `MessageVerdict` and `QuestionPlan` are what the model returns;
the other classes are built by code.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.profile import FactType

QuestionKind = Literal["opening", "follow_up", "related"]
MessageKind = Literal["on_topic", "off_topic", "manipulation"]


class Slot(BaseModel):
    """One topic the interview must cover, like a blank on a form.

    Attributes:
        id: Unique slot id.
        topic: What we need to learn.
        priority: Asked in this order: basics, must-haves, nice-to-haves, achievements.
        requirement_id: The job requirement behind the slot; None for basics.
        question: The opening question, written when the interview is planned.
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
                    "question": "Have you worked with Power BI? What did you build with it?",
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
    question: str = Field(default="", description="The opening question for this topic.")
    status: Literal["open", "filled", "declined"] = "open"
    followups: int = Field(default=0, ge=0, description="Follow-ups already asked.")


class Question(BaseModel):
    """One question shown to the user; facts from the answer cite its id.

    Attributes:
        id: ``q1``, ``q2``, ... in the order asked.
        slot_id: The slot this question tries to fill.
        text: The question itself.
        kind: ``opening`` starts a topic, ``follow_up`` asks for detail after a
            vague answer, ``related`` asks about similar experience after "no".
        notice: Shown above the question, e.g. after an off-topic message.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "q3",
                    "slot_id": "s1",
                    "text": "Which tools did you use to build those dashboards?",
                    "kind": "follow_up",
                    "notice": "",
                }
            ]
        }
    )

    id: str = Field(min_length=1)
    slot_id: str = Field(description="The slot this question tries to fill.")
    text: str = Field(min_length=1, description="The question, in plain words.")
    kind: QuestionKind = Field(description="Why this question is asked.")
    notice: str = Field(default="", description="Message shown above the question, if any.")


class Exchange(BaseModel):
    """One question with its answer, kept so the chat survives a page reload."""

    question: Question
    answer: str


class PlannedQuestion(BaseModel):
    """The model's opening question for one slot."""

    slot_id: str = Field(description="Id of the topic, copied from the list.")
    question: str = Field(min_length=1, description="One question in plain words.")


class QuestionPlan(BaseModel):
    """Opening questions for all requirement slots, written in one call."""

    questions: list[PlannedQuestion]


class AnsweredFact(BaseModel):
    """One fact as the model reports it; code checks it and adds id and source."""

    type: FactType = Field(description="Kind of fact.")
    value: str = Field(
        description="The fact in the candidate's own words; empty if it is the whole quote."
    )
    entry_id: str | None = Field(
        description="Job, course or project it belongs to, e.g. exp1, edu1, proj1; null if none."
    )
    quote: str = Field(description="The exact words from the answer that prove the fact.")


class AnswerReading(BaseModel):
    """What one answer told us. The model reports it; code decides what happens next.

    Attributes:
        outcome: ``answered``, ``vague`` (a detail is missing), ``declined`` (no
            such experience, or does not want to say) or ``off_topic``.
        facts: Facts the answer states.
        covered_slot_ids: Other open slots that this answer already answers.
        denied_slot_ids: Other open slots that this answer clearly rules out.
        follow_up: The next question if the answer was vague or declined.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "outcome": "vague",
                    "facts": [
                        {
                            "type": "tool",
                            "value": "Power BI",
                            "entry_id": None,
                            "quote": "I used Power BI a bit",
                        }
                    ],
                    "covered_slot_ids": [],
                    "denied_slot_ids": [],
                    "follow_up": "What did you build with Power BI, and for how long?",
                }
            ]
        }
    )

    outcome: Literal["answered", "vague", "declined", "off_topic"]
    facts: list[AnsweredFact]
    covered_slot_ids: list[str] = Field(description="Other open topics this answer covers.")
    denied_slot_ids: list[str] = Field(description="Other open topics it clearly rules out.")
    follow_up: str = Field(description="Next question if vague or declined; otherwise empty.")


class MessageVerdict(BaseModel):
    """The chat guard's decision on one message."""

    kind: MessageKind = Field(description="Whether the message belongs in the interview.")
