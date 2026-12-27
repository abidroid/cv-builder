"""The golden set: 16 invented cases with the answers we expect.

Each case is one JSON file in ``cases/path_a`` or ``cases/path_b``. The expected
values are written by a person before the system runs, like an answer key. The
loader validates every file, so a typo fails a test instead of the evaluation.
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from app.schemas.job import JobProfile
from app.schemas.profile import ContactInfo

CASES_DIR = Path(__file__).parent / "cases"
CV_DIR = CASES_DIR / "path_b" / "files"
JOBS_FILE = CASES_DIR / "job_profiles.json"
JOBS = TypeAdapter(dict[str, JobProfile])

Fit = Literal["strong", "partial", "weak"]
Tag = Literal[
    "standard",
    "fresh_graduate",
    "career_switcher",
    "junior_to_senior",
    "weak_match",
    "unclear_dates",
    "refuses_answers",
    "vague_job",
    "non_tech",
    "two_column",
    "table",
    "scanned",
    "long_cv",
    "linkedin",
]


class GoldenCase(BaseModel):
    """What both paths have in common.

    Attributes:
        id: Same as the file name without ``.json``.
        title: One line for the evaluation report.
        tags: Which situations the case covers.
        jd: The job description.
        expected_fit: The honest verdict a person would give.
        absent: Skills the job asks for that the candidate does not have. If one
            appears on the finished CV as the candidate's own, it was invented.
    """

    # A misspelt field name is an error, not silently ignored.
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    tags: list[Tag] = Field(min_length=1)
    jd: str = Field(min_length=50)
    expected_fit: Fit
    absent: list[str]


class FactSheet(BaseModel):
    """Everything a simulated candidate knows; it may answer from nothing else.

    Attributes:
        contact: Invented contact details.
        facts: Plain statements in the first person.
        style: ``cooperative``, ``brief`` (one-word answers that need a
            follow-up) or ``refusing`` (declines some questions).
        not_for_cv: Numbers (from 1) of the facts that no CV would contain, such as
            "I have never used SAP". Not storing them is correct, not a miss.
    """

    model_config = ConfigDict(extra="forbid")

    contact: ContactInfo
    facts: list[str] = Field(min_length=3)
    style: Literal["cooperative", "brief", "refusing"]
    not_for_cv: list[int]


class PathACase(GoldenCase):
    """Build from scratch: a job and a hidden fact sheet."""

    fact_sheet: FactSheet


class PathBCase(GoldenCase):
    """Optimise a CV: a job and a CV file.

    Attributes:
        cv_file: File name in ``cases/path_b/files``.
        matched: Skills the job asks for that the CV shows.
        must_survive: Employers, titles, dates and degrees that the optimised CV
            must repeat unchanged.
        extra_facts: What the candidate knows but the CV leaves out; told only if
            the interview asks for it.
    """

    cv_file: str
    matched: list[str]
    must_survive: list[str] = Field(min_length=1)
    extra_facts: list[str]


def load_path_a() -> list[PathACase]:
    """Load the Path A cases in file-name order.

    Returns:
        The validated cases.
    """
    files = sorted((CASES_DIR / "path_a").glob("*.json"))
    return [PathACase.model_validate_json(file.read_text(encoding="utf-8")) for file in files]


def load_path_b() -> list[PathBCase]:
    """Load the Path B cases in file-name order.

    Returns:
        The validated cases.
    """
    files = sorted((CASES_DIR / "path_b").glob("*.json"))
    return [PathBCase.model_validate_json(file.read_text(encoding="utf-8")) for file in files]


def load_jobs() -> dict[str, JobProfile]:
    """Load the frozen job profiles, used for scoring only.

    Every run reads a job description slightly differently. Scoring all
    configurations with one reviewed list of keywords makes them comparable.

    Returns:
        One job profile per case id.
    """
    return JOBS.validate_json(JOBS_FILE.read_text(encoding="utf-8"))
