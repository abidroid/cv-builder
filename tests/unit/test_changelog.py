"""The change log: each kind of change, linked by fact id."""

from app.changelog import build_change_log
from app.schemas.checks import RejectedClaim, Verdict
from app.schemas.cv import DraftEntry
from app.schemas.profile import CandidateProfile
from tests.builders import claim, make_draft, make_fact, make_profile


def test_unchanged_cv_has_no_text_changes() -> None:
    draft = make_draft(
        entries=[
            DraftEntry(
                entry_id="exp1",
                bullets=[claim("c1", "Made weekly Power BI dashboards for 12 stores.", "f4")],
            )
        ]
    )

    log = build_change_log(make_profile(), make_profile(), draft, [])

    assert [c.kind for c in log if c.section == "experience"] == ["removed"]  # f7 only


def test_every_kind_of_change_is_listed_with_its_reason() -> None:
    original = make_profile()
    # The user deleted f11 at the review; f7 was rejected; f12 was simply not used.
    confirmed = CandidateProfile(
        contact=original.contact, facts=[f for f in original.facts if f.id != "f11"]
    )
    draft = make_draft(
        summary=[claim("c1", "Data Analyst at Northwind Retail.", "f1", "f2", reason="New.")],
        entries=[
            DraftEntry(
                entry_id="exp1",
                bullets=[claim("c2", "Built Power BI dashboards.", "f4", reason="Tool first.")],
            )
        ],
        skills=[claim("c3", "Power BI", "f5"), claim("c4", "dashboards", "f4")],
    )
    stopped = RejectedClaim(
        draft=3,
        claim=claim("c9", "Led the stock count.", "f7"),
        verdict=Verdict(claim_id="c9", verdict="overstated", reason="x", layer="llm"),
        action="dropped",
    )

    log = build_change_log(original, confirmed, draft, [stopped])

    assert [(c.kind, c.section, c.before or c.after) for c in log] == [
        ("added", "summary", "Data Analyst at Northwind Retail."),
        ("reworded", "experience", "Made weekly Power BI dashboards for 12 stores"),
        ("removed", "experience", "Helped with the yearly stock count"),
        ("removed", "projects", "Weather app that shows rain warnings"),
        ("removed", "summary", "Careful analyst who likes clear reports"),
        ("added", "skills", "dashboards"),
        ("removed", "skills", "Excel"),
    ]
    assert log[1].reason == "Tool first."
    assert "could not be verified" in log[2].reason
    assert "You removed it" in log[3].reason
    assert "less relevant" in log[4].reason


def test_skill_kept_in_a_longer_form_is_not_reported_as_removed() -> None:
    profile = make_profile()
    profile.facts += [make_fact(20, "tool", "Python"), make_fact(21, "tool", "Python (pandas)")]
    draft = make_draft(skills=[claim("c1", "Python (pandas)", "f21")])

    log = build_change_log(profile, profile, draft, [])

    assert [c.before for c in log if c.section == "skills"] == ["Power BI", "Excel"]
