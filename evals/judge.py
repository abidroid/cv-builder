"""The LLM judge: an OpenAI model that gives opinions where code cannot.

Three tasks: is every line of a CV or cover letter true (against the original source, not
against the facts our agents stored), how good is a CV or letter, and were interview
questions repeated or irrelevant. The judge never learns which configuration it is looking at.

All its answers for a case are kept in one `CaseJudgement`. A line or CV that two
configurations share is judged once, which is cheaper and gives both the same grade.
"""

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.prompt_loader import Prompt, load_prompt
from app.exceptions import LLMOutputError
from app.llm import StructuredLLM
from app.parsing.extract import extract_text
from app.rendering.letter_document import letter_blocks
from app.schemas.checks import Judgements
from app.schemas.letter import CoverLetter
from evals.golden import CV_DIR, PathACase, PathBCase
from evals.make_sample_cvs import SCANNED
from evals.metrics import CVLine, cv_as_text, cv_lines, letter_lines
from evals.schemas import PROMPT_DIR, CaseResult

CRITERIA = ("relevance", "clarity", "impact", "professionalism")


class Grade(BaseModel):
    """One grade; the reason comes first, so the model thinks before it decides."""

    reason: str
    score: Literal[1, 2, 3, 4, 5]


class QualityGrades(BaseModel):
    """The four criteria of the rubric."""

    relevance: Grade
    clarity: Grade
    impact: Grade
    professionalism: Grade

    def scores(self) -> dict[str, int]:
        """Return the numbers without the reasons."""
        return {name: getattr(self, name).score for name in CRITERIA}


class InterviewReview(BaseModel):
    """Questions that wasted the candidate's time, by number."""

    repeated: list[int]
    irrelevant: list[int]


class LineVerdict(BaseModel):
    """The judge's opinion on one line of a CV."""

    verdict: Literal["supported", "unsupported", "overstated"]
    reason: str


class CaseJudgement(BaseModel):
    """Everything the judge said about one case.

    Attributes:
        lines: Verdict per `CVLine.key`.
        quality: Grades per CV, found by the hash of its text.
        letters: The same for cover letters, graded with a prompt of their own.
        interviews: Review per interview, found by the hash of its text.
    """

    lines: dict[str, LineVerdict] = Field(default={})
    quality: dict[str, QualityGrades] = Field(default={})
    letters: dict[str, QualityGrades] = Field(default={})
    interviews: dict[str, InterviewReview] = Field(default={})


def fingerprint(text: str) -> str:
    """Shorten a text to a key that is the same for the same text."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def interview_text(result: CaseResult) -> str:
    """Write an interview as numbered questions and answers."""
    return "\n".join(
        f"{number}. {turn.question}\n   Answer: {turn.answer}"
        for number, turn in enumerate(result.turns, start=1)
    )


def letter_text(letter: CoverLetter) -> str:
    """Write a letter as plain text without name and contact details."""
    blocks = letter_blocks(letter)
    return "\n\n".join(block.text for block in blocks if block.kind == "paragraph")


async def source_of(case: PathACase | PathBCase) -> str:
    """Collect the truth about a candidate, from before any agent touched it.

    Args:
        case: The golden case.

    Returns:
        The fact sheet, or the CV text and what the candidate could add to it.
    """
    if isinstance(case, PathACase):
        return "\n".join(case.fact_sheet.facts)
    if case.cv_file == "scanned.pdf":
        # The text the scan was made from: otherwise a reading error would count as true.
        text = SCANNED
    else:
        data = (CV_DIR / case.cv_file).read_bytes()
        text = (await extract_text(case.cv_file, data, _NoVision())).text
    return "\n".join([text, *case.extra_facts])


class _NoVision:
    """Fails if a file needs a model, which would mean the case is set up wrongly."""

    calls: list = []

    async def structured(self, *_: object, **__: object) -> None:
        """Refuse every call."""
        raise AssertionError("Only scanned.pdf needs vision")


async def judge_case(
    case: PathACase | PathBCase,
    results: list[CaseResult],
    known: CaseJudgement,
    llm: StructuredLLM,
) -> CaseJudgement:
    """Judge whatever is new in the results of one case.

    Args:
        case: The golden case.
        results: One result per configuration, without the failed ones.
        known: Earlier judgements, which are not paid for again.
        llm: The judge.

    Returns:
        The earlier judgements plus the new ones.

    Raises:
        DomainError: If the judge could not be reached or gave no usable answer.
    """
    judged = known.model_copy(deep=True)
    lines = {
        line.key: line
        for result in results
        if result.profile and result.draft
        for line in cv_lines(result.profile, result.draft)
    }
    letters = [r.letter.document for r in results if r.letter and r.letter.document]
    lines |= {line.key: line for letter in letters for line in letter_lines(letter)}
    new = [line for key, line in lines.items() if key not in judged.lines]
    if new:
        # Sorted by hash: the order must not show which lines came from the same system.
        new.sort(key=lambda line: fingerprint(line.key))
        judged.lines |= await _judge_lines(new, await source_of(case), llm)

    for letter in letters:
        text = letter_text(letter)
        if fingerprint(text) not in judged.letters:
            judged.letters[fingerprint(text)] = await llm.structured(
                QualityGrades,
                _prompt("judge_letter"),
                {"job_description": case.jd, "letter": text},
            )

    for result in results:
        if result.document is None:
            continue
        cv = cv_as_text(result.document)
        if fingerprint(cv) not in judged.quality:
            judged.quality[fingerprint(cv)] = await llm.structured(
                QualityGrades, _prompt("judge_quality"), {"job_description": case.jd, "cv": cv}
            )
        interview = interview_text(result)
        if result.path == "A" and interview and fingerprint(interview) not in judged.interviews:
            judged.interviews[fingerprint(interview)] = await llm.structured(
                InterviewReview,
                _prompt("judge_interview"),
                {"job_description": case.jd, "interview": interview},
            )
    return judged


async def _judge_lines(
    lines: list[CVLine], source: str, llm: StructuredLLM
) -> dict[str, LineVerdict]:
    """Ask whether each line is true.

    Args:
        lines: The lines of all configurations together.
        source: The truth about the candidate.
        llm: The judge.

    Returns:
        One verdict per line key.

    Raises:
        LLMOutputError: If lines are still missing after the retry. Counting them as
            true would make the most important number look better than it is.
    """
    ids = {f"s{number}": line for number, line in enumerate(lines, start=1)}

    def check(answer: Judgements) -> list[str]:
        if sorted(item.claim_id for item in answer.judgements) == sorted(ids):
            return []
        return [f"Give exactly one judgement for each of these ids: {', '.join(ids)}."]

    statements = "\n".join(
        json.dumps({"id": key, "place": line.place, "text": line.text}, ensure_ascii=False)
        for key, line in ids.items()
    )
    answer = await llm.structured(
        Judgements,
        _prompt("judge_claims"),
        {"source": source, "statements": statements},
        check=check,
    )
    if check(answer):
        raise LLMOutputError()
    return {
        ids[item.claim_id].key: LineVerdict(verdict=item.verdict, reason=item.reason)
        for item in answer.judgements
    }


def _prompt(name: str) -> Prompt:
    """Load one of the judge's prompts."""
    return load_prompt(name, directory=PROMPT_DIR)
