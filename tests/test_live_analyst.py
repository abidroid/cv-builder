"""The Analyst on the real Claude Haiku: ``uv run pytest -m live -v``."""

from datetime import date

import pytest
from pydantic import SecretStr

from app.agents.analyst import analyse_gaps, analyse_job, parse_cv
from app.config import settings
from app.llm import LLMClient, create_llm
from app.parsing.extract import extract_text
from app.truth import contains_verbatim
from evals.golden import CV_DIR, load_path_b

pytestmark = pytest.mark.live

RECIPE = (
    "Chicken karahi for four people. You need 1 kg of chicken, four tomatoes, ginger, garlic "
    "and green chillies. Fry the chicken for ten minutes, add the tomatoes and cook until dry."
)


@pytest.fixture
def haiku(live_api_key: SecretStr) -> LLMClient:
    """Return a real Haiku client."""
    return create_llm(settings.model_haiku, settings.effort_haiku, api_key=live_api_key)


async def test_recipe_is_not_a_job_description(haiku: LLMClient) -> None:
    job = await analyse_job(RECIPE, haiku)

    assert not job.is_job_description
    assert job.requirements() == []


async def test_weak_match_is_called_weak_and_every_fact_is_proven(haiku: LLMClient) -> None:
    case = next(case for case in load_path_b() if "weak_match" in case.tags)
    document = await extract_text(case.cv_file, (CV_DIR / case.cv_file).read_bytes(), haiku)

    job = await analyse_job(case.jd, haiku)
    profile = await parse_cv(document.text, haiku)
    report = await analyse_gaps(job, profile, date.today(), haiku)

    assert report.assessment.fit == "weak"
    values = {fact.value for fact in profile.facts}
    assert set(case.must_survive) <= values
    for fact in profile.facts:
        assert contains_verbatim(document.text, fact.quote)
        assert contains_verbatim(fact.quote, fact.value)
