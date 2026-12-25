"""The Analyst's three steps with scripted model answers.

The fake plays a model that makes mistakes; the tests prove that code catches them.
"""

from app.agents.analyst import analyse_job
from app.llm import FakeLLM
from app.schemas.job import JobProfile, Requirement

JD = "Data Analyst wanted. You need 3+ years of SQL. Power BI is a plus."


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
