"""The ATS score: plain arithmetic, so every point can be explained and repeated.

An applicant tracking system (ATS) searches a CV for the job's keywords and
expects standard sections. The same function scores the original and the new CV.
"""

import re

from rapidfuzz import fuzz

from app.schemas.cv import CVDocument
from app.schemas.job import JobProfile, Requirement
from app.schemas.results import AtsReport
from app.truth import contains_verbatim, normalise

_WEIGHTS = {"must_have": 60, "nice_to_have": 15, "sections": 15, "format": 10}
# About half a page to two full pages.
_MIN_WORDS, _MAX_WORDS = 120, 1000
# "dashboard" and "dashboards" score 95. Short words are compared exactly, because
# one letter makes another word there ("Java", "Lava").
_FUZZY_SCORE = 90
_FUZZY_MIN_CHARS = 6
# "3+ years" is a condition, not a search word. We never add a calculated number to a
# CV, so counting it would take points nobody could earn.
_YEARS = re.compile(r"\d+\s*(?:\+|-\s*\d+)?\s*(?:years?|yrs?)\b", re.IGNORECASE)


def score_cv(job: JobProfile, text: str, document: CVDocument) -> AtsReport:
    """Score one CV against one job.

    Args:
        job: The keywords to look for.
        text: Everything written on the CV. For an uploaded CV this is its raw text,
            so a fact we failed to parse does not make the original look worse.
        document: The same CV as structured data, for sections and dates.

    Returns:
        The score with matched and missing keywords.
    """
    must = _keywords(job.must_have)
    nice = [word for word in _keywords(job.nice_to_have) if word not in must]
    if not must and not nice:
        must = list(dict.fromkeys(job.keywords))  # a vague job without clear requirements
    found = {word for word in [*must, *nice] if _is_in(text, word)}

    sections, section_notes = _check_sections(document)
    layout, layout_notes = _check_format(text, document)
    # Share of each part that is earned, 0 to 1. A part the job says nothing about is
    # left out, and the other parts are scaled up to 100 together.
    shares = {"sections": sections, "format": layout}
    if must:
        shares["must_have"] = len(found.intersection(must)) / len(must)
    if nice:
        shares["nice_to_have"] = len(found.intersection(nice)) / len(nice)
    total = sum(_WEIGHTS[part] for part in shares)
    max_points = {p: 100 * w / total for p, w in _WEIGHTS.items() if p in shares}
    points = {part: shares[part] * most for part, most in max_points.items()}

    return AtsReport(
        score=min(100.0, round(sum(points.values()), 1)),
        points={part: round(value, 1) for part, value in points.items()},
        max_points={part: round(value, 1) for part, value in max_points.items()},
        matched=[word for word in [*must, *nice] if word in found],
        missing_must_have=[word for word in must if word not in found],
        missing_nice_to_have=[word for word in nice if word not in found],
        notes=[*section_notes, *layout_notes],
    )


def _keywords(requirements: list[Requirement]) -> list[str]:
    """Collect the keywords of some requirements, each once, in order, without years."""
    words = (word for r in requirements for word in r.keywords)
    return list(dict.fromkeys(word for word in words if not _YEARS.match(word)))


def _is_in(text: str, keyword: str) -> bool:
    """Look for a keyword, accepting small differences such as a plural.

    Args:
        text: The CV text.
        keyword: One or more words.

    Returns:
        True if the CV contains it.
    """
    if contains_verbatim(text, keyword):
        return True
    # A digit makes another product or version ("Windows 10", "Windows 11").
    if len(keyword) < _FUZZY_MIN_CHARS or any(char.isdigit() for char in keyword):
        return False
    words = re.findall(r"[\w+#]+", normalise(text))
    wanted = " ".join(re.findall(r"[\w+#]+", normalise(keyword)))
    size = len(wanted.split())
    windows = (" ".join(words[i : i + size]) for i in range(len(words) - size + 1))
    return any(fuzz.ratio(wanted, window) >= _FUZZY_SCORE for window in windows)


def _check_sections(document: CVDocument) -> tuple[float, list[str]]:
    """Check the four standard sections; projects can stand in for experience.

    Args:
        document: The CV.

    Returns:
        The share present (0 to 1) and a note for each missing one.
    """
    present = {
        "summary": bool(document.summary),
        "experience": bool(document.experience or document.projects),
        "education": bool(document.education),
        "skills": bool(document.skills),
    }
    notes = [f"The CV has no {name} section." for name, there in present.items() if not there]
    return sum(present.values()) / len(present), notes


def _check_format(text: str, document: CVDocument) -> tuple[float, list[str]]:
    """Check length and dates, half of the points each.

    Args:
        text: The CV text, for the word count.
        document: The CV, for the dates of each job.

    Returns:
        The share earned (0, 0.5 or 1) and a note for each problem.
    """
    notes = []
    count = len(text.split())
    if not _MIN_WORDS <= count <= _MAX_WORDS:
        notes.append(f"{count} words; a CV of one to two pages has {_MIN_WORDS} to {_MAX_WORDS}.")
    if any(not job.dates for job in document.experience):
        notes.append("At least one job has no dates.")
    return 1 - len(notes) / 2, notes
