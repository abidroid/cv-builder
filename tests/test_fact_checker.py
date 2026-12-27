"""The Fact-Checker must reject every planted fabrication and accept honest rewording."""

import pytest

from app.agents.fact_checker import check_draft
from app.llm import FakeLLM
from app.schemas.cv import Claim, CVDraft, DraftEntry
from app.truth import check_claims
from tests.builders import claim, judge, make_draft, make_fact, make_profile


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


def degree_verdict(text: str, said: str, source: str = "interview") -> str:
    """Check one summary sentence against a degree and the words that proved it."""
    degree = make_fact(1, "degree", "BA in English").model_copy(
        update={"quote": said, "source": source}
    )
    profile = make_profile().model_copy(update={"facts": [degree]})
    [verdict] = check_claims(summary(text, "f1"), profile)
    return verdict.verdict


@pytest.mark.parametrize(
    "said",
    ["I studied for a BA in English", "BA in English", "I have not finished my BA in English"],
)
def test_degree_is_not_called_finished_without_proof(said: str) -> None:
    """Case a03: "studied for a BA" became "Holds a BA"."""
    assert degree_verdict("Holds a BA in English.", said) == "unsupported"
    assert degree_verdict("Studied for a BA in English.", said) == "supported"


@pytest.mark.parametrize(
    "said",
    ["I have a BA in English", "I studied for a BA in English and graduated in 2020"],
)
def test_finished_degree_may_be_called_finished(said: str) -> None:
    assert degree_verdict("Holds a BA in English.", said) == "supported"


def test_finished_degree_is_not_called_ongoing() -> None:
    """Case a02, second evaluation: "I finished my BS" became "Pursuing a BS"."""
    assert degree_verdict("Pursuing a BA in English.", "I finished my BA in English") != "supported"
    assert degree_verdict("Pursuing a BA in English.", "I am studying for a BA") == "supported"


async def test_model_sees_what_was_said_about_a_degree() -> None:
    degree = make_fact(1, "degree", "BA in English").model_copy(
        update={"quote": "I finished my BA in English", "source": "interview"}
    )
    profile = make_profile().model_copy(update={"facts": [degree]})
    llm = FakeLLM(judge(c1="supported"))

    await check_draft(summary("BA in English.", "f1"), profile, llm)

    assert "I finished my BA in English" in llm.received[0]["claims"]


def test_degree_on_the_uploaded_cv_is_not_doubted() -> None:
    assert degree_verdict("BA in English graduate.", "BA in English", "cv_section") == "supported"


def test_achievement_cannot_move_to_another_job() -> None:
    assert "exp2" in verdict_on(bullet("Built weekly dashboards.", "f4", entry_id="exp2"))[1]


def test_letter_may_say_i_but_not_invent_a_name() -> None:
    honest = make_draft(summary=[claim("c1", "At Northwind Retail I made dashboards.", "f2", "f4")])
    invented = make_draft(summary=[claim("c1", "At Google I made dashboards.", "f4")])

    assert check_claims(honest, make_profile())[0].verdict == "supported"
    assert "Google" in check_claims(invented, make_profile())[0].reason


def test_month_may_be_spelled_out_but_not_changed() -> None:
    right = make_draft(summary=[claim("c1", "Analyst since March 2021.", "f1", "f3")])
    wrong = make_draft(summary=[claim("c1", "Analyst since May 2021.", "f1", "f3")])

    assert check_claims(right, make_profile())[0].verdict == "supported"
    assert "May" in check_claims(wrong, make_profile())[0].reason


def test_unknown_fact_id_is_rejected() -> None:
    assert "f99" in verdict_on(bullet("Built weekly dashboards.", "f4", "f99"))[1]


@pytest.mark.parametrize("skill", ["Kubernetes", "Power BI and Tableau", "Advanced Excel"])
def test_skill_must_be_copied_from_a_fact(skill: str) -> None:
    draft = make_draft(skills=[Claim(id="c1", text=skill, fact_ids=["f5"], change_reason="")])

    assert "word for word" in verdict_on(draft)[1]


# --- Both layers together -------------------------------------------------------

TWO_CLAIMS = make_draft(
    summary=[
        claim("c1", "Data analyst in retail.", "f1", "f2"),
        claim("c2", "Worked at Google.", "f2"),
    ]
)


async def test_model_sees_only_claims_that_passed_layer_1_and_their_facts() -> None:
    llm = FakeLLM(judge(c1="supported"))

    report = await check_draft(TWO_CLAIMS, make_profile(), llm)

    [sent] = llm.received
    assert list(sent) == ["claims"]
    assert "Northwind Retail" in sent["claims"]
    for hidden in ("Google", "Power BI", "sana@example.com"):
        assert hidden not in sent["claims"]
    assert [(v.claim_id, v.verdict, v.layer) for v in report.verdicts] == [
        ("c1", "supported", "llm"),
        ("c2", "unsupported", "rules"),
    ]


async def test_overstated_claim_fails() -> None:
    draft = bullet("Led the yearly stock count.", "f7", entry_id="exp2")

    report = await check_draft(draft, make_profile(), FakeLLM(judge(c1="overstated")))

    assert [verdict.verdict for verdict in report.failed()] == ["overstated"]


async def test_claim_without_a_verdict_fails() -> None:
    llm = FakeLLM(judge(), judge(c9="supported"))

    report = await check_draft(summary("Data analyst.", "f1"), make_profile(), llm)

    assert report.failed()[0].reason == "The Fact-Checker gave no clear verdict."


async def test_approved_claims_are_not_judged_again() -> None:
    draft = make_draft(summary=[claim("c1", "Data analyst.", "f1"), claim("c2", "Analyst.", "f1")])
    first = await check_draft(
        draft, make_profile(), FakeLLM(judge(c1="supported", c2="overstated"))
    )
    llm = FakeLLM(judge(c2="supported"))

    second = await check_draft(draft, make_profile(), llm, previous=first)

    assert '"c1"' not in llm.received[0]["claims"]
    assert second.failed() == []
