"""Small builders shared by the interview and graph tests."""

from app.schemas.gap import FitAssessment, GapItem, GapReport
from app.schemas.interview import (
    AnsweredFact,
    AnswerReading,
    PlannedQuestion,
    Question,
    QuestionPlan,
    Slot,
)
from app.schemas.job import JobProfile, Requirement
from app.schemas.profile import CandidateProfile, ContactInfo
from app.schemas.state import CVState

NO_CONTACT = ContactInfo(full_name=None, email=None, phone=None, location=None, links=[])
JD = "We are hiring a Data Analyst with SQL and Power BI. Tableau is a plus."


def make_job(must: tuple[str, ...] = ("Power BI",), nice: tuple[str, ...] = ()) -> JobProfile:
    """Build a job whose requirements are numbered r1, r2, ... in order."""
    texts = [*must, *nice]
    requirements = [Requirement(id=f"r{n}", text=t, keywords=[t]) for n, t in enumerate(texts, 1)]
    return JobProfile(
        is_job_description=True,
        role="Data Analyst",
        seniority="mid",
        must_have=requirements[: len(must)],
        nice_to_have=requirements[len(must) :],
        keywords=texts,
    )


def make_gaps(*plausible: str, others: tuple[str, ...] = ()) -> GapReport:
    """Build a report where ``plausible`` ids are worth asking about, ``others`` are not."""
    items = [
        GapItem(
            requirement_id=rid,
            status="missing",
            fact_ids=[],
            plausible=rid in plausible,
            reason="x",
        )
        for rid in (*plausible, *others)
    ]
    return GapReport(items=items, assessment=FitAssessment(fit="partial", reason="x"))


def make_plan(*slot_ids: str) -> QuestionPlan:
    """Build the model's opening questions for these slots."""
    return QuestionPlan(
        questions=[PlannedQuestion(slot_id=s, question=f"Tell me about {s}?") for s in slot_ids]
    )


def make_state(
    question: str = "Have you used Power BI?", answer: str = "", slots: list[Slot] | None = None
) -> CVState:
    """Build a session in the middle of an interview, waiting on slot s1."""
    return CVState(
        session_id="t",
        path="A",
        jd_text=JD,
        profile=CandidateProfile(contact=NO_CONTACT, facts=[]),
        slots=slots
        or [
            Slot(id="s1", topic="Power BI", priority="must_have", requirement_id="r1"),
            Slot(id="s2", topic="SQL", priority="must_have", requirement_id="r2", question="SQL?"),
        ],
        current_question=Question(id="q1", slot_id="s1", text=question, kind="opening"),
        questions_asked=1,
        last_answer=answer,
    )


def tool(value: str, quote: str) -> AnsweredFact:
    """Build a tool fact as the model would report it."""
    return AnsweredFact(type="tool", value=value, entry_id=None, quote=quote)


def reading(
    outcome: str,
    *facts: AnsweredFact,
    follow_up: str = "",
    covered: tuple[str, ...] = (),
) -> AnswerReading:
    """Build the model's report about one answer."""
    return AnswerReading.model_validate(
        {
            "outcome": outcome,
            "facts": [fact.model_dump() for fact in facts],
            "covered_slot_ids": list(covered),
            "follow_up": follow_up,
        }
    )
