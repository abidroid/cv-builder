"""The ATS score: repeatable, and every point has a reason."""

import pytest

from app.ats import score_cv
from app.rendering.cv_document import build_document, draft_from_facts
from app.schemas.cv import CVDocument
from tests.builders import make_job, make_profile

FILLER = " word" * 150


def document() -> CVDocument:
    """Build a CV with all standard sections."""
    return build_document(make_profile(), draft_from_facts(make_profile()))


def test_perfect_cv_scores_100_every_time() -> None:
    job = make_job(("SQL",), ("Tableau",))
    cv = document()
    cv.experience[1].dates = "2019"

    reports = [score_cv(job, "SQL and Tableau" + FILLER, cv) for _ in range(3)]

    assert reports[0].score == 100
    assert reports[0] == reports[1] == reports[2]


def test_each_part_has_its_weight() -> None:
    report = score_cv(make_job(("SQL", "Excel"), ("Tableau",)), "SQL" + FILLER, document())

    assert report.max_points == {
        "must_have": 60,
        "nice_to_have": 15,
        "sections": 15,
        "format": 10,
    }
    # Half of the must-haves; the second job has no dates, which costs half the format.
    assert report.points == {"must_have": 30, "nice_to_have": 0, "sections": 15, "format": 5}
    assert report.missing_must_have == ["Excel"]
    assert report.missing_nice_to_have == ["Tableau"]
    assert report.notes == ["At least one job has no dates."]


def test_job_without_nice_to_haves_still_adds_up_to_100() -> None:
    report = score_cv(make_job(("SQL",)), "SQL" + FILLER, document())

    assert "nice_to_have" not in report.max_points
    assert sum(report.max_points.values()) == pytest.approx(100, abs=0.2)


@pytest.mark.parametrize(
    ("keyword", "text", "found"),
    [
        ("dashboards", "Built a dashboard", True),
        ("REST APIs", "Designed a REST API", True),
        ("Java", "Wrote JavaScript", False),
        ("SQL", "Used MySQL", False),
        ("Windows 11", "Installed Windows 10", False),
        ("C++", "Wrote C", False),
    ],
)
def test_fuzzy_match_accepts_plurals_but_not_other_tools(
    keyword: str, text: str, found: bool
) -> None:
    report = score_cv(make_job((keyword,)), text, document())

    assert (keyword in report.matched) is found


def test_missing_section_and_short_text_are_explained() -> None:
    cv = document().model_copy(update={"education": []})

    notes = score_cv(make_job(), "Power BI", cv).notes

    assert "The CV has no education section." in notes
    assert any("2 words" in note for note in notes)


def test_years_are_not_a_keyword() -> None:
    report = score_cv(make_job(("SQL", "3+ years", "5-7 years")), "SQL" + FILLER, document())

    assert report.matched == ["SQL"]
    assert report.missing_must_have == []
