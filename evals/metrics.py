"""The six metrics, computed by pure functions.

Models only supply opinions (is this line true, how good is this CV); every number
in the report is counted here, so it can be recomputed from the saved files.
"""

import math
from dataclasses import dataclass

from app.ats import score_cv
from app.rendering.cv_document import document_text, to_blocks
from app.schemas.cv import CVDocument, CVDraft
from app.schemas.job import JobProfile
from app.schemas.letter import CoverLetter
from app.schemas.profile import CandidateProfile, Fact
from app.truth import contains_verbatim
from evals.golden import PathACase, PathBCase

# Facts that code copies to the CV, with the words that introduce them to the judge.
_COPIED = {
    "employer": "Employer",
    "title": "Job title",
    "date": "Dates",
    "degree": "Degree",
    "institution": "School or university",
    "certification": "Certificate",
    "language": "Language",
}


@dataclass(frozen=True)
class CVLine:
    """One checkable statement of a finished CV.

    Attributes:
        text: The words on the CV.
        place: Where it stands. A true sentence under the wrong job is false, so the
            judge must see this too.
    """

    text: str
    place: str

    @property
    def key(self) -> str:
        """Identifies the line, so the same line is judged once per case."""
        return f"{self.place}: {self.text}"


def cv_lines(profile: CandidateProfile, draft: CVDraft) -> list[CVLine]:
    """List everything a finished CV states about the person.

    Args:
        profile: Supplies what code copies: employers, titles, dates, degrees, ...
        draft: Supplies what the Writer worded.

    Returns:
        One line per claim, contact details excluded.
    """

    def entry(entry_id: str | None) -> str:
        names = [
            fact.value
            for kind in ("title", "degree", "employer", "institution")
            for fact in profile.facts
            if fact.entry_id == entry_id and fact.type == kind
        ]
        return ", ".join(names) or "a project"

    def copied(fact: Fact) -> CVLine:
        label = _COPIED[fact.type]
        if fact.entry_id is None or fact.type in ("certification", "language"):
            return CVLine(fact.value, label)
        # "Dates of Data Analyst, Northwind Retail", but not "Employer of Northwind Retail".
        others = entry(fact.entry_id) if fact.type == "date" else _others(profile, fact)
        return CVLine(fact.value, f"{label} of the entry '{others}'")

    lines = [CVLine(claim.text, "Summary") for claim in draft.summary]
    for item in draft.entries:
        place = f"Bullet under '{entry(item.entry_id)}'"
        lines += [CVLine(claim.text, place) for claim in item.bullets]
    lines += [CVLine(claim.text, "Skills list") for claim in draft.skills]
    lines += [copied(fact) for fact in profile.facts if fact.type in _COPIED]
    return list(dict.fromkeys(lines))


def letter_lines(letter: CoverLetter) -> list[CVLine]:
    """List what a cover letter states about the person.

    The greeting, opening and closing are written by code and state nothing about them.
    """
    return [
        CVLine(claim.text, "Sentence of the cover letter")
        for sentences in letter.body
        for claim in sentences
    ]


def _others(profile: CandidateProfile, fact: Fact) -> str:
    """Describe an entry by its facts other than this one."""
    kinds = ("title", "degree", "employer", "institution", "date")
    same_entry = [f for f in profile.facts if f.entry_id == fact.entry_id and f is not fact]
    return ", ".join(f.value for f in same_entry if f.type in kinds) or "no details"


def absent_skills_on_cv(case: PathACase | PathBCase, document: CVDocument) -> list[str]:
    """Find skills on the CV that the answer key says the candidate does not have.

    Args:
        case: The golden case.
        document: The finished CV.

    Returns:
        The skills; each needs a human look, because "no experience with SAP" is true.
    """
    text = document_text(document)
    return [skill for skill in case.absent if contains_verbatim(text, skill)]


def lost_facts(case: PathBCase, document: CVDocument) -> list[str]:
    """Find employers, titles, dates and degrees that changed or disappeared.

    Args:
        case: Lists what must survive.
        document: The finished CV.

    Returns:
        The missing items.
    """
    text = document_text(document)
    return [item for item in case.must_survive if not contains_verbatim(text, item)]


def keyword_coverage(
    job: JobProfile, text: str, document: CVDocument, absent: list[str]
) -> float | None:
    """Measure how many must-have keywords the CV covers truthfully.

    Args:
        job: The frozen job profile, the same for every configuration.
        text: The words on the CV.
        document: The same CV as data.
        absent: Skills the candidate does not have; they never count as covered.

    Returns:
        A share from 0 to 1; None if the job names no must-have keywords.
    """
    report = score_cv(job, text, document)
    must = {word for requirement in job.must_have for word in requirement.keywords}
    covered = {word for word in must if word in report.matched}
    false = {word for word in covered if any(contains_verbatim(word, a) for a in absent)}
    # The scorer leaves out "3+ years", so take its own list of keywords as the total.
    total = len(covered) + len(must.intersection(report.missing_must_have))
    return (len(covered) - len(false)) / total if total else None


def captured_facts(case: PathACase, profile: CandidateProfile) -> float:
    """Measure how much of the hidden sheet reached the profile.

    A sheet sentence counts as captured when a stored fact quotes from it; the
    candidate speaks in exact sheet sentences, so no model is needed.

    Args:
        case: Holds the sheet.
        profile: The facts after the interview.

    Returns:
        A share from 0 to 1 of the sentences that belong on a CV.
    """
    quotes = [fact.quote for fact in profile.facts]
    wanted = [
        fact
        for number, fact in enumerate(case.fact_sheet.facts, start=1)
        if number not in case.fact_sheet.not_for_cv
    ]
    captured = [
        fact
        for fact in wanted
        if any(contains_verbatim(fact, q) or contains_verbatim(q, fact) for q in quotes)
    ]
    return len(captured) / len(wanted)


def cv_as_text(document: CVDocument) -> str:
    """Write the CV as plain text with headings, for the judge and for labelling.

    Args:
        document: The finished CV.

    Returns:
        The same words in the same order as in the PDF, without contact details.
    """
    marks = {"heading": "\n## ", "entry": "\n", "bullet": "- "}
    return "\n".join(
        marks.get(block.kind, "") + block.text + block.rest
        for block in to_blocks(document)
        if block.kind not in ("name", "contact")
    ).strip()


def mean(values: list[float]) -> float | None:
    """Average some numbers; None if there are none."""
    return sum(values) / len(values) if values else None


def percentile(values: list[float], share: float) -> float | None:
    """Find the value that ``share`` of all values do not exceed (nearest rank).

    Args:
        values: Any numbers.
        share: 0.5 for the median, 0.95 for p95.

    Returns:
        One of the values; None if there are none.
    """
    if not values:
        return None
    return sorted(values)[max(0, math.ceil(share * len(values)) - 1)]
