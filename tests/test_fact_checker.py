"""The Fact-Checker must reject every planted fabrication and accept honest rewording."""

import pytest

from app.schemas.cv import Claim, CVDraft, DraftEntry
from app.truth import check_claims
from tests.builders import claim, make_draft, make_profile


def verdict_on(draft: CVDraft) -> tuple[str, str]:
    """Return the layer 1 verdict and reason for a draft with one claim."""
    [verdict] = check_claims(draft, make_profile())
    return verdict.verdict, verdict.reason


def bullet(text: str, *fact_ids: str, entry_id: str = "exp1") -> CVDraft:
    """Build a draft whose only claim is one bullet."""
    entry = DraftEntry(entry_id=entry_id, bullets=[claim("c1", text, *fact_ids)])
    return make_draft(entries=[entry])


def summary(text: str, *fact_ids: str) -> CVDraft:
    """Build a draft whose only claim is one summary sentence."""
    return make_draft(summary=[claim("c1", text, *fact_ids)])


@pytest.mark.parametrize(
    ("draft", "reason"),
    [
        (summary("Data Analyst who worked at Google.", "f1", "f2"), "Google"),
        (bullet("Built weekly dashboards, raising sales by 30%.", "f4"), "30%"),
        (bullet("Built weekly dashboards, raising sales by thirty percent.", "f4"), "30"),
        (bullet("Doubled the use of weekly dashboards.", "f4"), "double"),
        (summary("Senior Data Analyst in retail.", "f1", "f2"), "senior"),
        (summary("Certified data analyst.", "f1"), "certified"),
        (bullet("SQL reports for shops.", "f4"), "SQL"),
        (summary("Married data analyst.", "f1"), "Married"),
        (summary("Data analyst with 5 years of experience.", "f1", "f3"), "5"),
    ],
)
def test_planted_fabrication_is_rejected(draft: CVDraft, reason: str) -> None:
    verdict, why = verdict_on(draft)

    assert verdict == "unsupported"
    assert reason in why


@pytest.mark.parametrize(
    "draft",
    [
        summary("Data Analyst at Northwind Retail.", "f1", "f2"),
        bullet("Created weekly Power BI dashboards for twelve stores.", "f4"),
        bullet("Created dashboards in Power BI every week.", "f4", "f5"),
        make_draft(skills=[claim("c1", "power bi", "f5")]),
    ],
)
def test_honest_rewording_passes(draft: CVDraft) -> None:
    assert verdict_on(draft)[0] == "supported"


def test_achievement_cannot_move_to_another_job() -> None:
    assert "exp2" in verdict_on(bullet("Built weekly dashboards.", "f4", entry_id="exp2"))[1]


def test_unknown_fact_id_is_rejected() -> None:
    assert "f99" in verdict_on(bullet("Built weekly dashboards.", "f4", "f99"))[1]


@pytest.mark.parametrize("skill", ["Kubernetes", "Power BI and Tableau", "Advanced Excel"])
def test_skill_must_be_copied_from_a_fact(skill: str) -> None:
    draft = make_draft(skills=[Claim(id="c1", text=skill, fact_ids=["f5"], change_reason="")])

    assert "word for word" in verdict_on(draft)[1]
