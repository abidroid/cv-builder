"""The Analyst's three steps with scripted model answers.

The fake plays a model that makes mistakes; the tests prove that code catches them.
"""

import logging
from datetime import date

import pytest

from app.agents.analyst import analyse_gaps, analyse_job, parse_cv
from app.exceptions import LLMOutputError
from app.llm import FakeLLM
from app.schemas.gap import FitAssessment, GapItem, GapReport
from app.schemas.job import JobProfile, Requirement
from app.schemas.profile import CandidateProfile, ContactInfo, ExtractedCV, ExtractedFact, Fact
from app.truth import contains_verbatim
from tests.builders import NO_CONTACT

TODAY = date(2026, 12, 25)
JD = "Data Analyst wanted. You need 3+ years of SQL. Power BI is a plus."

CV = """\
Sana Mirza
Lahore, Pakistan | sana@example.com | www.example.com/in/sa
na-mirza

Experience
Data Analyst, Northwind Retail, Mar 2021 – Present
• Built weekly sales dashboards for 12 stores and presented them to the
regional managers.
Skills
SQL, JavaScript"""


def job_profile() -> JobProfile:
    """Build the job profile that fits `JD`."""
    return JobProfile(
        is_job_description=True,
        role="Data Analyst",
        seniority="mid",
        must_have=[Requirement(id="r1", text="3+ years of SQL", keywords=["SQL"])],
        nice_to_have=[Requirement(id="r2", text="Power BI", keywords=["Power BI"])],
        keywords=["SQL", "Power BI"],
    )


# --- Job step -------------------------------------------------------------------


async def test_job_step_sends_the_text_as_data_with_its_own_prompt() -> None:
    llm = FakeLLM(job_profile())

    assert await analyse_job(JD, llm) == job_profile()
    assert llm.received == [{"job_description": JD}]
    assert llm.calls[0].prompt == "analyst_job.v1"


async def test_keywords_that_are_not_in_the_job_description_are_removed() -> None:
    answer = job_profile()
    answer.keywords.append("Tableau")
    answer.must_have[0].keywords.append("PostgreSQL")

    assert await analyse_job(JD, FakeLLM(answer)) == job_profile()


async def test_text_that_is_not_a_job_description_is_reported_not_raised() -> None:
    recipe = JobProfile(
        is_job_description=False,
        role="",
        seniority="unspecified",
        must_have=[],
        nice_to_have=[],
        keywords=[],
    )

    job = await analyse_job("Boil the rice for ten minutes.", FakeLLM(recipe))

    assert not job.is_job_description


# --- CV step --------------------------------------------------------------------


def contact(**changes: str) -> ContactInfo:
    """Build the contact details that stand in `CV`, with optional changes."""
    details = {
        "full_name": "Sana Mirza",
        "email": "sana@example.com",
        "phone": None,
        "location": "Lahore, Pakistan",
        "links": ["www.example.com/in/sana-mirza"],
    }
    return ContactInfo.model_validate(details | changes)


def extracted(type_: str, value: str, first: int, last: int | None = None) -> ExtractedFact:
    """Build one answer of the model; lines are counted without blank ones."""
    return ExtractedFact.model_validate(
        {
            "type": type_,
            "value": value,
            "entry_id": "exp1",
            "section": "Experience",
            "first_line": first,
            "last_line": last or first,
        }
    )


GOOD_FACTS = [
    extracted("employer", "Northwind Retail", 5),
    extracted("title", "Data Analyst", 5),
    extracted("date", "Mar 2021 - Present", 5),
    extracted("achievement", "", 6, 7),
    extracted("skill", "SQL", 9),
]


async def test_every_fact_has_a_source_and_a_quote_from_the_cv() -> None:
    llm = FakeLLM(ExtractedCV(contact=contact(), facts=GOOD_FACTS))

    profile = await parse_cv(CV, llm)

    assert [fact.id for fact in profile.facts] == ["f1", "f2", "f3", "f4", "f5"]
    for fact in profile.facts:
        assert fact.source == "cv_section"
        assert fact.source_ref == "Experience"
        assert contains_verbatim(CV, fact.quote)
        assert contains_verbatim(fact.quote, fact.value)
    assert profile.contact == contact()
    assert len(llm.calls) == 1


async def test_model_sees_numbered_lines() -> None:
    llm = FakeLLM(ExtractedCV(contact=contact(), facts=[]))

    await parse_cv(CV, llm)

    assert "5: Data Analyst, Northwind Retail" in llm.received[0]["cv"]


async def test_empty_value_means_the_whole_quote_without_its_bullet() -> None:
    llm = FakeLLM(ExtractedCV(contact=contact(), facts=[extracted("achievement", "", 6, 7)]))

    fact = (await parse_cv(CV, llm)).facts[0]

    assert fact.value == fact.quote
    assert fact.value.startswith("Built weekly sales")
    assert fact.value.endswith("to the regional managers.")


@pytest.mark.parametrize(
    ("line", "header", "expected"),
    [
        (
            "Mathematics Teacher, Greenfield High School, Aug 2017 – Present",
            {"title": "", "employer": "Greenfield High School", "date": "Aug 2017 - Present"},
            "Mathematics Teacher",
        ),
        (
            "Greenfield High School | Mathematics Teacher (2017 - 2020)",
            {"title": "", "employer": "Greenfield High School", "date": "2017 - 2020"},
            "Mathematics Teacher",
        ),
        (
            "BSc Mathematics, Example University, 2011 - 2015",
            {"degree": "", "institution": "Example University", "date": "2011 - 2015"},
            "BSc Mathematics",
        ),
        (
            "Google Ads Specialist at Google",
            {"title": "", "employer": "Google"},
            "Google Ads Specialist",
        ),
        (
            "Google-Ads Specialist, Google",
            {"title": "Google-Ads Specialist", "employer": "Google"},
            "Google-Ads Specialist",
        ),
        (
            "Head of Sales, Europe, Northwind",
            {"title": "Head of Sales, Europe", "employer": "Northwind"},
            "Head of Sales, Europe",
        ),
        ("Freelance", {"title": "Freelance", "employer": "Freelance"}, "Freelance"),
    ],
    ids=["b07", "employer-first", "degree", "at", "hyphen", "comma-in-title", "same-word"],
)
async def test_header_line_is_taken_apart(line: str, header: dict[str, str], expected: str) -> None:
    answer = ExtractedCV(
        contact=NO_CONTACT,
        facts=[extracted(type_, value, 1) for type_, value in header.items()],
    )

    facts = (await parse_cv(line, FakeLLM(answer))).facts

    assert facts[0].value == expected
    assert all(fact.quote == line for fact in facts)
    assert [fact.value for fact in facts[1:]] == list(header.values())[1:]


async def test_corrected_answer_is_used_after_the_retry() -> None:
    wrong = ExtractedCV(contact=contact(), facts=[extracted("skill", "SQL", 5)])
    right = ExtractedCV(contact=contact(), facts=[extracted("skill", "SQL", 9)])
    llm = FakeLLM(wrong, right)

    assert [fact.value for fact in (await parse_cv(CV, llm)).facts] == ["SQL"]
    assert len(llm.calls) == 2


@pytest.mark.parametrize(
    "planted",
    [
        extracted("employer", "Google", 5),
        extracted("title", "Senior Data Analyst", 5),
        extracted("metric", "30%", 6),
        extracted("skill", "Java", 9),
        extracted("skill", "SQL", 99),
        extracted("skill", "SQL", 0, 9),
        extracted("skill", "SQL", 1, 9),
        extracted("achievement", "", 7, 6),
    ],
    ids=[
        "fake employer",
        "upgraded title",
        "invented number",
        "Java from JavaScript",
        "line does not exist",
        "line zero",
        "too many lines",
        "lines reversed",
    ],
)
async def test_unproven_fact_is_retried_then_dropped(
    planted: ExtractedFact, caplog: pytest.LogCaptureFixture
) -> None:
    answer = ExtractedCV(contact=contact(), facts=[*GOOD_FACTS, planted])
    llm = FakeLLM(answer, answer)

    with caplog.at_level(logging.WARNING):
        profile = await parse_cv(CV, llm)

    assert len(llm.calls) == 2
    assert len(profile.facts) == len(GOOD_FACTS)
    assert "Dropped 1 unproven CV facts" in caplog.text
    if planted.value:
        assert planted.value not in caplog.text


async def test_invented_contact_detail_becomes_null() -> None:
    answer = ExtractedCV(contact=contact(phone="+92 300 9999999"), facts=GOOD_FACTS)

    profile = await parse_cv(CV, FakeLLM(answer, answer))

    assert profile.contact == contact()


# --- Gap step -------------------------------------------------------------------


def candidate() -> CandidateProfile:
    """Build a candidate with one fact, f1: SQL."""
    fact = Fact(
        id="f1",
        type="skill",
        value="SQL",
        entry_id=None,
        source="cv_section",
        source_ref="Skills",
        quote="SQL, JavaScript",
    )
    return CandidateProfile(contact=contact(), facts=[fact])


def gap(requirement_id: str, status: str, *fact_ids: str, plausible: bool = False) -> GapItem:
    """Build the comparison result for one requirement."""
    return GapItem.model_validate(
        {
            "requirement_id": requirement_id,
            "status": status,
            "fact_ids": fact_ids,
            "plausible": plausible,
            "reason": "Because.",
        }
    )


def report(*items: GapItem) -> GapReport:
    """Build a gap report around the given items."""
    return GapReport(items=list(items), assessment=FitAssessment(fit="partial", reason="Because."))


GOOD_REPORT = report(gap("r1", "matched", "f1"), gap("r2", "missing", plausible=True))


async def test_consistent_gap_report_is_returned() -> None:
    llm = FakeLLM(GOOD_REPORT)

    assert await analyse_gaps(job_profile(), candidate(), TODAY, llm) == GOOD_REPORT
    assert llm.calls[0].prompt == "analyst_gap.v1"


async def test_gap_step_never_sees_contact_details() -> None:
    llm = FakeLLM(GOOD_REPORT)

    await analyse_gaps(job_profile(), candidate(), TODAY, llm)

    sent = " ".join(llm.received[0].values())
    assert "SQL" in sent
    assert "2026-12-25" in sent
    for private in ("Sana", "sana@example.com", "Lahore"):
        assert private not in sent


@pytest.mark.parametrize(
    "bad",
    [
        report(gap("r1", "matched", "f1")),
        report(gap("r1", "matched", "f1"), gap("r1", "matched", "f1"), gap("r2", "missing")),
        report(gap("r1", "matched", "f1"), gap("r2", "missing"), gap("r9", "missing")),
        report(gap("r1", "matched", "f7"), gap("r2", "missing")),
        report(gap("r1", "matched"), gap("r2", "missing")),
        report(gap("r1", "matched", "f1"), gap("r2", "missing", "f1")),
        report(gap("r1", "matched", "f1", plausible=True), gap("r2", "missing")),
    ],
    ids=[
        "requirement skipped",
        "requirement twice",
        "unknown requirement",
        "unknown fact",
        "match without proof",
        "missing with proof",
        "matched but plausible gap",
    ],
)
async def test_inconsistent_gap_report_is_retried_then_fails(bad: GapReport) -> None:
    assert (
        await analyse_gaps(job_profile(), candidate(), TODAY, FakeLLM(bad, GOOD_REPORT))
        == GOOD_REPORT
    )

    with pytest.raises(LLMOutputError):
        await analyse_gaps(job_profile(), candidate(), TODAY, FakeLLM(bad, bad))
