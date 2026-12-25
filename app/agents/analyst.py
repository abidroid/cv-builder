"""The Analyst agent: reads documents and fills in structured records.

Three steps, all on Claude Haiku: `analyse_job` (both paths), `parse_cv` and
`analyse_gaps` (Path B). The model does the reading; plain code then checks what
can be checked exactly, so an answer is never trusted just because it has the
right shape.
"""

from app.agents.prompt_loader import load_prompt
from app.llm import StructuredLLM
from app.schemas.job import JobProfile
from app.truth import contains_verbatim


async def analyse_job(jd_text: str, llm: StructuredLLM) -> JobProfile:
    """Turn a job description into a list of requirements and keywords.

    Args:
        jd_text: The job description.
        llm: The Analyst's model (Haiku).

    Returns:
        The job profile. ``is_job_description`` is False for any other text; the
        caller decides what to tell the user.

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the model gives no usable answer (503).
    """
    job = await llm.structured(JobProfile, load_prompt("analyst_job"), {"job_description": jd_text})
    return _keep_real_keywords(job, jd_text)


def _keep_real_keywords(job: JobProfile, jd_text: str) -> JobProfile:
    """Remove keywords the job description does not contain.

    The ATS score counts keywords, so an invented one would cost the candidate
    points for something the employer never asked for.

    Args:
        job: The model's answer.
        jd_text: The job description.

    Returns:
        A copy with only the keywords found in the text.
    """

    def real(keywords: list[str]) -> list[str]:
        return [keyword for keyword in keywords if contains_verbatim(jd_text, keyword)]

    must_have = [r.model_copy(update={"keywords": real(r.keywords)}) for r in job.must_have]
    nice_to_have = [r.model_copy(update={"keywords": real(r.keywords)}) for r in job.nice_to_have]
    return job.model_copy(
        update={
            "must_have": must_have,
            "nice_to_have": nice_to_have,
            "keywords": real(job.keywords),
        }
    )
