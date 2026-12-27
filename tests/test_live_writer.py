"""Real Sonnet calls: the Fact-Checker catches inflated wording, the Writer stays honest."""

import pytest
from pydantic import SecretStr

from app.agents.fact_checker import check_draft
from app.agents.writer import write_cover_letter, write_cv
from app.config import settings
from app.llm import create_llm
from app.schemas.cv import DraftEntry
from app.truth import contains_verbatim
from tests.builders import claim, make_draft, make_job, make_profile

pytestmark = pytest.mark.live


async def test_meaning_check_rejects_what_code_cannot_see(live_api_key: SecretStr) -> None:
    """No wrong number or name in these claims: only the meaning is inflated."""
    draft = make_draft(
        summary=[
            claim("c1", "Data analyst in retail.", "f1", "f2"),
            claim("c2", "Results-driven analyst with a proven record.", "f1"),
        ],
        entries=[
            DraftEntry(
                entry_id="exp1",
                bullets=[
                    claim("c3", "Built weekly Power BI dashboards for 12 stores.", "f4"),
                    claim("c4", "Made weekly dashboards that increased sales.", "f4"),
                ],
            ),
            DraftEntry(entry_id="exp2", bullets=[claim("c5", "Led the yearly stock count.", "f7")]),
        ],
    )
    llm = create_llm(settings.model_sonnet, settings.effort_sonnet, live_api_key)

    report = await check_draft(draft, make_profile(), llm)

    assert {verdict.claim_id for verdict in report.failed()} == {"c2", "c4", "c5"}


async def test_writer_does_not_claim_a_missing_skill(live_api_key: SecretStr) -> None:
    llm = create_llm(settings.model_sonnet, settings.effort_sonnet, live_api_key)
    job = make_job(("Power BI", "Kubernetes"), ("Tableau",))

    draft = await write_cv(make_profile(), job, True, llm)

    text = "\n".join(line.text for line in draft.all_claims())
    assert contains_verbatim(text, "Power BI")
    assert not contains_verbatim(text, "Kubernetes")
    assert not contains_verbatim(text, "Tableau")


async def test_letter_tells_only_what_the_facts_say(live_api_key: SecretStr) -> None:
    llm = create_llm(settings.model_sonnet, settings.effort_sonnet, live_api_key)
    job = make_job(("Power BI", "Kubernetes"), ("Tableau",))

    draft = await write_cover_letter(make_profile(), job, llm)
    report = await check_draft(draft.as_cv_draft(), make_profile(), llm)

    sentences = draft.as_cv_draft().summary
    text = " ".join(claim.text for claim in sentences)
    assert contains_verbatim(text, "Power BI")
    assert not contains_verbatim(text, "Kubernetes")
    assert not contains_verbatim(text, "Tableau")
    # One sentence may need the repair loop; more would mean that the prompt is wrong.
    assert len(sentences) >= 2
    assert len(report.failed()) <= 1
