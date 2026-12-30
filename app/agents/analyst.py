"""The Analyst agent: reads documents and fills in structured records.

Three steps, all on Claude Haiku: `analyse_job` (both paths), `parse_cv` and
`analyse_gaps` (Path B). The model does the reading; plain code then checks what
can be checked exactly, so an answer is never trusted just because it has the
right shape.
"""

import logging
from datetime import date

from app.agents.prompt_loader import facts_for_prompt, load_prompt
from app.config import settings
from app.exceptions import LLMOutputError
from app.llm import StructuredLLM
from app.schemas.gap import GapReport
from app.schemas.job import JobProfile
from app.schemas.profile import (
    HEADER_TYPES,
    CandidateProfile,
    ContactInfo,
    ExtractedCV,
    ExtractedFact,
    Fact,
)
from app.truth import contains_verbatim, normalise, without_part

logger = logging.getLogger(__name__)

# What PDF, Word and plain-text CVs put in front of a list item.
_BULLETS = "•◦▪‣·*- \t"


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


async def parse_cv(cv_text: str, llm: StructuredLLM) -> CandidateProfile:
    """Turn a CV into facts, each with the exact words that prove it.

    The model sees numbered lines and answers with line numbers; code copies the
    quotes. A fact whose value is not on its lines is sent back once, then
    dropped: no proof, no fact.

    Args:
        cv_text: The CV's text from `extract_text`.
        llm: The Analyst's model (Haiku).

    Returns:
        The candidate's contact details and facts (``f1``, ``f2``, ...).

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the model gives no usable answer (503).
    """
    lines = [line.strip() for line in cv_text.splitlines() if line.strip()]
    numbered = "\n".join(f"{number}: {line}" for number, line in enumerate(lines, start=1))
    answer = await llm.structured(
        ExtractedCV,
        load_prompt("analyst_cv"),
        {"cv": numbered},
        check=lambda cv: _find_cv_problems(cv, lines),
    )
    proven = [fact for fact in answer.facts if _is_proven(fact, lines)]
    if len(proven) < len(answer.facts):
        # The number only: the facts themselves are private.
        logger.warning("Dropped %d unproven CV facts", len(answer.facts) - len(proven))
    facts = [_to_fact(f"f{n}", fact, lines) for n, fact in enumerate(proven, start=1)]
    return CandidateProfile(
        contact=_keep_real_contact(answer.contact, lines), facts=_separate_header(facts)
    )


def _copy_quote(fact: ExtractedFact, lines: list[str]) -> str:
    """Copy the lines a fact points to.

    Args:
        fact: The model's answer, with 1-based line numbers.
        lines: The CV's lines.

    Returns:
        The words on those lines without the bullet sign; empty if the numbers
        are impossible or cover more than ``max_quote_lines``.
    """
    count = fact.last_line - fact.first_line + 1
    if fact.first_line < 1 or fact.last_line > len(lines):
        return ""
    if not 1 <= count <= settings.max_quote_lines:
        return ""
    return " ".join(lines[fact.first_line - 1 : fact.last_line]).lstrip(_BULLETS)


def _is_proven(fact: ExtractedFact, lines: list[str]) -> bool:
    """Check that a fact's value really stands on the lines it cites.

    Args:
        fact: The model's answer.
        lines: The CV's lines.

    Returns:
        True if the lines exist and contain the value. An empty value means "the
        whole quote", which is true by definition.
    """
    quote = _copy_quote(fact, lines)
    if not fact.value.strip():
        return bool(quote)
    return contains_verbatim(quote, fact.value)


def _to_fact(fact_id: str, fact: ExtractedFact, lines: list[str]) -> Fact:
    """Build the stored fact from a proven answer.

    Args:
        fact_id: Id given by code, so it is always unique.
        fact: A fact that passed `_is_proven`.
        lines: The CV's lines.

    Returns:
        The fact with its quote and source.
    """
    quote = _copy_quote(fact, lines)
    return Fact(
        id=fact_id,
        type=fact.type,
        value=fact.value.strip() or quote,
        entry_id=fact.entry_id,
        source="cv_section",
        source_ref=fact.section,
        quote=quote,
    )


def _separate_header(facts: list[Fact]) -> list[Fact]:
    """Take employer, dates and so on out of a title that was read together with them.

    From "Teacher, Greenfield School, 2017 - 2020" the model sometimes takes the whole
    line as the job title, and the CV would then show employer and dates twice. The
    entry's other facts say what does not belong to it, so this needs no guess.

    Args:
        facts: Every fact of the CV.

    Returns:
        The same facts; only header values can be shorter. Quotes never change.
    """
    separated = []
    for fact in facts:
        others = [
            other.value
            for other in facts
            if fact.entry_id
            and other.entry_id == fact.entry_id
            and other.type in HEADER_TYPES
            and other.type != fact.type
        ]
        if fact.type in HEADER_TYPES and fact.type != "date":
            value = _cut_all(fact.value, others)
            if value != fact.value and contains_verbatim(fact.quote, value):
                fact = fact.model_copy(update={"value": value})
        separated.append(fact)
    return separated


def _cut_all(value: str, parts: list[str]) -> str:
    """Cut parts off both ends until none is left; the longest first.

    Repeated, because the employer reaches the end only after the dates are gone.
    """
    before = None
    while value != before:
        before = value
        for part in sorted(parts, key=len, reverse=True):
            value = without_part(value, part)
    return value


def _in_cv(value: str, lines: list[str]) -> bool:
    """Check that a contact detail stands in the CV.

    Spaces are ignored because a narrow column can break a link over two lines.

    Args:
        value: Name, email, phone, location or link.
        lines: The CV's lines.

    Returns:
        True if it is there.
    """
    squeezed = normalise(value).replace(" ", "")
    return bool(squeezed) and squeezed in normalise(" ".join(lines)).replace(" ", "")


def _keep_real_contact(contact: ContactInfo, lines: list[str]) -> ContactInfo:
    """Empty every contact detail that is not in the CV.

    Args:
        contact: The model's answer.
        lines: The CV's lines.

    Returns:
        Contact details that all come from the CV.
    """

    def real(value: str | None) -> str | None:
        return value if value and _in_cv(value, lines) else None

    return ContactInfo(
        full_name=real(contact.full_name),
        email=real(contact.email),
        phone=real(contact.phone),
        location=real(contact.location),
        links=[link for link in contact.links if _in_cv(link, lines)],
    )


def _find_cv_problems(cv: ExtractedCV, lines: list[str]) -> list[str]:
    """Describe every unproven part of the answer, so the model can correct it.

    Args:
        cv: The model's answer.
        lines: The CV's lines.

    Returns:
        One sentence per problem; empty if everything is proven.
    """
    problems = [
        f"{fact.type} '{fact.value}' is not on lines {fact.first_line}-{fact.last_line} "
        f"(cite at most {settings.max_quote_lines} lines and copy the CV's exact words)."
        for fact in cv.facts
        if not _is_proven(fact, lines)
    ]
    if _keep_real_contact(cv.contact, lines) != cv.contact:
        problems.append("A contact detail is not in the CV; copy it exactly or use null.")
    return problems


async def analyse_gaps(
    job: JobProfile, profile: CandidateProfile, today: date, llm: StructuredLLM
) -> GapReport:
    """Compare the candidate's facts with every requirement of the job.

    Args:
        job: Result of `analyse_job`.
        profile: Result of `parse_cv`.
        today: A model does not know the date, so it could not count the years of
            a job that lasts until "Present".
        llm: The Analyst's model (Haiku).

    Returns:
        One item per requirement and an honest overall fit.

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the report is still inconsistent after the retry (503).
    """

    def check(report: GapReport) -> list[str]:
        return _find_gap_problems(report, job, profile)

    inputs = {
        "job": job.model_dump_json(
            include={"role", "seniority", "must_have", "nice_to_have"}, indent=1
        ),
        "candidate_facts": facts_for_prompt(profile),
        "today": today.isoformat(),
    }
    report = await llm.structured(GapReport, load_prompt("analyst_gap"), inputs, check=check)
    if check(report):
        # Unlike a CV fact, a missing requirement cannot simply be left out: the
        # user would never learn about that gap.
        raise LLMOutputError()
    return report


def _find_gap_problems(report: GapReport, job: JobProfile, profile: CandidateProfile) -> list[str]:
    """Check a gap report against the job and the facts it talks about.

    Args:
        report: The model's answer.
        job: The requirements that must each appear once.
        profile: The facts that may be cited.

    Returns:
        One sentence per problem; empty if the report is consistent.
    """
    expected = [requirement.id for requirement in job.requirements()]
    reported = [item.requirement_id for item in report.items]
    known_facts = {fact.id for fact in profile.facts}

    problems = []
    if sorted(reported) != sorted(expected):
        problems.append(f"Give exactly one item for each of these ids: {', '.join(expected)}.")
    for item in report.items:
        unknown = [fact_id for fact_id in item.fact_ids if fact_id not in known_facts]
        if unknown:
            problems.append(f"{item.requirement_id}: unknown fact ids {', '.join(unknown)}.")
        if (item.status == "missing") == bool(item.fact_ids):
            problems.append(
                f"{item.requirement_id}: matched and transferable need fact_ids; missing has none."
            )
        if item.status == "matched" and item.plausible:
            problems.append(f"{item.requirement_id}: a matched requirement is not a gap.")
    return problems
