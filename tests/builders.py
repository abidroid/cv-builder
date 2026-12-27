"""Small builders shared by the tests."""

from app.schemas.checks import Judgements
from app.schemas.cv import Claim, CVDraft, DraftEntry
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
from app.schemas.letter import LetterDraft, LetterParagraph
from app.schemas.profile import CandidateProfile, ContactInfo, Fact, FactType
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
    denied: tuple[str, ...] = (),
) -> AnswerReading:
    """Build the model's report about one answer."""
    return AnswerReading.model_validate(
        {
            "outcome": outcome,
            "facts": [fact.model_dump() for fact in facts],
            "covered_slot_ids": list(covered),
            "denied_slot_ids": list(denied),
            "follow_up": follow_up,
        }
    )


def make_fact(number: int, kind: FactType, value: str, entry_id: str | None = None) -> Fact:
    """Build a fact read from a CV; its quote is its value."""
    return Fact(
        id=f"f{number}",
        type=kind,
        value=value,
        entry_id=entry_id,
        source="cv_section",
        source_ref="Experience",
        quote=value,
    )


def make_profile() -> CandidateProfile:
    """Build a confirmed profile with two jobs, a degree, a project and two tools."""
    return CandidateProfile(
        contact=NO_CONTACT.model_copy(
            update={"full_name": "Sana Example", "email": "sana@example.com"}
        ),
        facts=[
            make_fact(1, "title", "Data Analyst", "exp1"),
            make_fact(2, "employer", "Northwind Retail", "exp1"),
            make_fact(3, "date", "Mar 2021 - Present", "exp1"),
            make_fact(4, "achievement", "Made weekly Power BI dashboards for 12 stores", "exp1"),
            make_fact(5, "tool", "Power BI"),
            make_fact(6, "employer", "Blue Harbor Foods", "exp2"),
            make_fact(7, "achievement", "Helped with the yearly stock count", "exp2"),
            make_fact(8, "degree", "BSc Statistics", "edu1"),
            make_fact(9, "institution", "Example University", "edu1"),
            make_fact(10, "tool", "Excel"),
            make_fact(11, "achievement", "Weather app that shows rain warnings", "proj1"),
            make_fact(12, "achievement", "Careful analyst who likes clear reports"),
        ],
    )


def claim(claim_id: str, text: str, *fact_ids: str, reason: str = "") -> Claim:
    """Build one claim."""
    return Claim(id=claim_id, text=text, fact_ids=list(fact_ids), change_reason=reason)


def make_draft(
    summary: list[Claim] | None = None,
    entries: list[DraftEntry] | None = None,
    skills: list[Claim] | None = None,
) -> CVDraft:
    """Build a draft; parts that are not given stay empty."""
    return CVDraft(
        summary=summary or [],
        entries=entries or [],
        skills=skills or [],
        section_order=["summary", "experience", "skills", "education"],
    )


def make_letter(*sentences: Claim, requirements: tuple[str, ...] = ()) -> LetterDraft:
    """Build a letter with one paragraph."""
    return LetterDraft(
        paragraphs=[LetterParagraph(requirement_ids=list(requirements), sentences=list(sentences))]
    )


def judge(**verdicts: str) -> Judgements:
    """Build the Fact-Checker model's answer, e.g. ``judge(c1="supported")``."""
    return Judgements.model_validate(
        {
            "judgements": [
                {"claim_id": claim_id, "reason": f"{verdict} because", "verdict": verdict}
                for claim_id, verdict in verdicts.items()
            ]
        }
    )
