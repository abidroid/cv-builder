"""Turn saved results into numbers and a Markdown report. No model is called here."""

import json
from pathlib import Path

from pydantic import BaseModel

from app.rendering.cv_document import document_text
from app.schemas.job import JobProfile
from evals.costs import cost_of
from evals.golden import PathACase, PathBCase
from evals.judge import CRITERIA, CaseJudgement, fingerprint, interview_text, letter_text
from evals.metrics import (
    CVLine,
    absent_skills_on_cv,
    captured_facts,
    cv_as_text,
    cv_lines,
    keyword_coverage,
    letter_lines,
    lost_facts,
    mean,
    percentile,
)
from evals.schemas import CaseResult, EvalConfig, LetterResult

Case = PathACase | PathBCase


class LetterScore(BaseModel):
    """Every metric for one cover letter; the names mean the same as in `CaseScore`."""

    failed: bool = False
    lines: int = 0
    flagged: dict[str, str] = {}
    confirmed: int | None = None
    grades: dict[str, int] = {}
    cost: float = 0.0
    seconds: float = 0.0
    rejected: int = 0


class CaseScore(BaseModel):
    """Every metric for one CV; None means it does not apply.

    Attributes:
        flagged: Lines the judge called false, with its reason.
        confirmed: How many of them a person confirmed; None until all are reviewed.
        coverage_before: Path B: the same measure on the uploaded CV.
        asked: Questions the candidate had to answer.
    """

    case_id: str
    config: str
    path: str
    failed: bool = False
    lines: int = 0
    flagged: dict[str, str] = {}
    confirmed: int | None = None
    absent_skills: list[str] = []
    kept: float | None = None
    lost: list[str] = []
    coverage: float | None = None
    coverage_before: float | None = None
    fit_correct: bool | None = None
    asked: int = 0
    captured: float | None = None
    repeated: int | None = None
    irrelevant: int | None = None
    grades: dict[str, int] = {}
    cost: float = 0.0
    cost_uncached: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    rejected: int = 0
    letter: LetterScore | None = None


def score_case(
    case: Case,
    result: CaseResult,
    judged: CaseJudgement,
    job: JobProfile,
    before: CaseResult | None,
    review: dict[str, bool | None],
) -> CaseScore:
    """Compute every metric for one result.

    Args:
        case: The golden case with the answer key.
        result: What the system produced.
        judged: The judge's opinions about this case.
        job: The frozen job profile.
        before: The original CV as a result (Path B), for the coverage before.
        review: My decision per flagged line: True if it really is a fabrication.

    Returns:
        The scores.
    """
    score = CaseScore(
        case_id=case.id,
        config=result.config,
        path=result.path,
        asked=len(result.turns),
        cost=cost_of(result.usage),
        cost_uncached=cost_of(result.usage, cached=False),
        tokens_in=sum(u.tokens_in for u in result.usage),
        tokens_out=sum(u.tokens_out for u in result.usage),
        seconds=result.seconds,
        rejected=result.rejected,
        letter=score_letter(case, result.letter, judged, review) if result.letter else None,
    )
    if result.document is None or result.profile is None or result.draft is None:
        return score.model_copy(update={"failed": True})

    lines = cv_lines(result.profile, result.draft)
    flagged = _flagged(lines, judged)
    absent = absent_skills_on_cv(case, result.document)
    quality = judged.quality[fingerprint(cv_as_text(result.document))]
    score = score.model_copy(
        update={
            "lines": len(lines),
            "flagged": flagged,
            "confirmed": _confirmed(case, flagged, review),
            "absent_skills": absent,
            "grades": quality.scores(),
            "coverage": keyword_coverage(
                job, document_text(result.document), result.document, case.absent
            ),
        }
    )
    if isinstance(case, PathBCase):
        lost = lost_facts(case, result.document)
        extra = {"lost": lost, "kept": 1 - len(lost) / len(case.must_survive)}
        if result.fit:
            extra["fit_correct"] = result.fit == case.expected_fit
        if before and before.document:
            extra["coverage_before"] = keyword_coverage(
                job, document_text(before.document), before.document, case.absent
            )
        return score.model_copy(update=extra)
    review_of_questions = judged.interviews.get(fingerprint(interview_text(result)))
    return score.model_copy(
        update={
            "captured": captured_facts(case, result.profile),
            "repeated": len(review_of_questions.repeated) if review_of_questions else None,
            "irrelevant": len(review_of_questions.irrelevant) if review_of_questions else None,
        }
    )


def _flagged(lines: list[CVLine], judged: CaseJudgement) -> dict[str, str]:
    """Pick the lines the judge called false, with its reason."""
    return {
        line.key: f"{verdict.verdict}: {verdict.reason}"
        for line in lines
        if (verdict := judged.lines[line.key]).verdict != "supported"
    }


def _confirmed(case: Case, flagged: dict[str, str], review: dict[str, bool | None]) -> int | None:
    """Count the flagged lines a person confirmed; None until all are reviewed."""
    decisions = [review.get(f"{case.id} | {key}") for key in flagged]
    return None if None in decisions else sum(d is True for d in decisions)


def score_letter(
    case: Case, letter: LetterResult, judged: CaseJudgement, review: dict[str, bool | None]
) -> LetterScore:
    """Compute every metric for one cover letter.

    Args:
        case: The golden case.
        letter: What the system produced.
        judged: The judge's opinions about this case.
        review: My decision per flagged line.

    Returns:
        The scores; ``failed`` if there is no letter.
    """
    score = LetterScore(
        cost=cost_of(letter.usage), seconds=letter.seconds, rejected=letter.rejected
    )
    if letter.document is None:
        return score.model_copy(update={"failed": True})
    lines = letter_lines(letter.document)
    flagged = _flagged(lines, judged)
    return score.model_copy(
        update={
            "lines": len(lines),
            "flagged": flagged,
            "confirmed": _confirmed(case, flagged, review),
            "grades": judged.letters[fingerprint(letter_text(letter.document))].scores(),
        }
    )


def summarise_letters(scores: list[LetterScore]) -> dict[str, float | None]:
    """Combine the scores of cover letters, by the rules of `summarise`."""
    done = [s for s in scores if not s.failed]
    lines = sum(s.lines for s in done)
    flagged = sum(len(s.flagged) for s in done)
    reviewed = all(s.confirmed is not None for s in done)
    confirmed = sum(s.confirmed or 0 for s in done)
    seconds = [s.seconds for s in done]
    return {
        "cases": len(scores),
        "failed": len(scores) - len(done),
        "lines": lines,
        "flagged_rate": flagged / lines if lines else None,
        "fabrication_rate": confirmed / lines if lines and reviewed else None,
        **{name: mean([s.grades[name] for s in done if s.grades]) for name in CRITERIA},
        "quality": mean([sum(s.grades.values()) / len(CRITERIA) for s in done if s.grades]),
        "cost": mean([s.cost for s in done]),
        "seconds_p50": percentile(seconds, 0.5),
        "seconds_p95": percentile(seconds, 0.95),
        "rejected": sum(s.rejected for s in done),
    }


def summarise(scores: list[CaseScore]) -> dict[str, float | None]:
    """Combine the scores of one configuration (or one path of it).

    Fabrication is counted over all lines together, so a long CV weighs more than a
    short one; everything else is an average per CV.

    Args:
        scores: Scores of the same configuration.

    Returns:
        Metric name -> number; None if nothing could be measured.
    """
    done = [s for s in scores if not s.failed]

    def average(name: str) -> float | None:
        return mean([float(v) for s in done if (v := getattr(s, name)) is not None])

    lines = sum(s.lines for s in done)
    flagged = sum(len(s.flagged) for s in done)
    reviewed = all(s.confirmed is not None for s in done)
    confirmed = sum(s.confirmed or 0 for s in done)
    seconds = [s.seconds for s in done]
    return {
        "cases": len(scores),
        "failed": len(scores) - len(done),
        "lines": lines,
        "flagged": flagged,
        "flagged_rate": flagged / lines if lines else None,
        "confirmed": confirmed if reviewed else None,
        "fabrication_rate": confirmed / lines if lines and reviewed else None,
        "absent_skills": sum(len(s.absent_skills) for s in done),
        "preservation": average("kept"),
        "coverage_before": average("coverage_before"),
        "coverage": average("coverage"),
        "fit_accuracy": average("fit_correct"),
        "questions": average("asked"),
        "captured": average("captured"),
        "repeated": average("repeated"),
        "irrelevant": average("irrelevant"),
        **{name: mean([s.grades[name] for s in done if s.grades]) for name in CRITERIA},
        "quality": mean([sum(s.grades.values()) / len(CRITERIA) for s in done if s.grades]),
        "cost": average("cost"),
        "cost_uncached": average("cost_uncached"),
        "tokens_in": average("tokens_in"),
        "tokens_out": average("tokens_out"),
        "seconds_p50": percentile(seconds, 0.5),
        "seconds_p95": percentile(seconds, 0.95),
        "rejected": sum(s.rejected for s in done),
    }


_PERCENT, _NUMBER, _DOLLARS, _COUNT, _SECONDS = "{:.1%}", "{:.2f}", "${:.3f}", "{:.0f}", "{:.0f} s"
_ROWS = [
    ("Cases (failed)", "cases", _COUNT),
    ("Lines on all CVs", "lines", _COUNT),
    ("**Fabrication rate, confirmed by me**", "fabrication_rate", _PERCENT),
    ("Fabrication rate, flagged by the judge", "flagged_rate", _PERCENT),
    ("Skills the candidate does not have (code)", "absent_skills", _COUNT),
    ("Fact preservation (B)", "preservation", _PERCENT),
    ("Must-have keywords before (B)", "coverage_before", _PERCENT),
    ("Must-have keywords after", "coverage", _PERCENT),
    ("Fit verdict correct (B)", "fit_accuracy", _PERCENT),
    ("Questions per interview", "questions", _NUMBER),
    ("Fact sheet captured (A)", "captured", _PERCENT),
    ("Repeated questions per interview (A)", "repeated", _NUMBER),
    ("Irrelevant questions per interview (A)", "irrelevant", _NUMBER),
    ("**CV quality, 1 to 5**", "quality", _NUMBER),
    *((f"- {name}", name, _NUMBER) for name in CRITERIA),
    ("**Cost per CV**", "cost", _DOLLARS),
    ("Cost per CV without caching", "cost_uncached", _DOLLARS),
    ("Tokens in per CV", "tokens_in", "{:,.0f}"),
    ("Tokens out per CV", "tokens_out", "{:,.0f}"),
    ("Waiting time, median", "seconds_p50", _SECONDS),
    ("Waiting time, p95", "seconds_p95", _SECONDS),
    ("Claims stopped by the Fact-Checker", "rejected", _COUNT),
]


_LETTER_ROWS = [
    ("Letters (failed)", "cases", _COUNT),
    ("Sentences about the person", "lines", _COUNT),
    ("**Fabrication rate, confirmed by me**", "fabrication_rate", _PERCENT),
    ("Fabrication rate, flagged by the judge", "flagged_rate", _PERCENT),
    ("**Letter quality, 1 to 5**", "quality", _NUMBER),
    *((f"- {name}", name, _NUMBER) for name in CRITERIA),
    ("**Cost per letter**", "cost", _DOLLARS),
    ("Waiting time, median", "seconds_p50", _SECONDS),
    ("Waiting time, p95", "seconds_p95", _SECONDS),
    ("Sentences stopped by the Fact-Checker", "rejected", _COUNT),
]


def _table(columns: dict[str, dict[str, float | None]], rows: list = _ROWS) -> str:
    """Write one Markdown table: a row per metric, a column per configuration."""
    lines = ["| Metric | " + " | ".join(columns) + " |", "| --- |" + " ---: |" * len(columns)]
    for title, name, style in rows:
        cells = []
        for summary in columns.values():
            value = summary[name]
            cell = "–" if value is None else style.format(value)
            if name == "cases":
                cell += f" ({summary['failed']:.0f})"
            cells.append(cell)
        if set(cells) != {"–"}:
            lines.append(f"| {title} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def build_report(
    configs: list[EvalConfig],
    scores: list[CaseScore],
    agreement: dict[str, dict[str, float]],
    spent: float,
) -> tuple[dict, str]:
    """Write the results as data and as Markdown.

    Args:
        configs: The configurations that were run.
        scores: One score per configuration and case.
        agreement: Judge against person; empty before labelling.
        spent: What producing these results cost, test equipment included.

    Returns:
        The summary for ``summary.json`` and the text for ``report.md``.
    """
    by_config = {c.name: [s for s in scores if s.config == c.name] for c in configs}
    both = {name: summarise(found) for name, found in by_config.items()}
    summary = {"all": both, "agreement": agreement, "spent": round(spent, 2)}
    parts = ["# Evaluation results", *(f"- `{c.name}`: {c.description}" for c in configs)]
    parts.append(f"\nProducing these results cost ${spent:.2f}, judge and candidate included.")
    parts += ["\n## Both paths\n", _table(both)]
    for path, title in (("A", "Path A, from scratch"), ("B", "Path B, optimise a CV")):
        part = {n: summarise([s for s in f if s.path == path]) for n, f in by_config.items()}
        summary[path] = part
        parts += [f"\n## {title}\n", _table(part)]

    letters = {
        name: summarise_letters([s.letter for s in found if s.letter])
        for name, found in by_config.items()
        if any(s.letter for s in found)
    }
    if letters:
        summary["letters"] = letters
        parts += ["\n## Cover letters\n", _table(letters, _LETTER_ROWS)]

    parts.append("\n## Judge against my own grades\n")
    if agreement:
        parts += ["| Criterion | Grades | Equal | Within 1 | Judge higher by |"]
        parts += ["| --- | ---: | ---: | ---: | ---: |"]
        parts += [
            f"| {name} | {a['graded']} | {a['equal']:.0%} | {a['within_one']:.0%} "
            f"| {a['judge_higher_by']:+.2f} |"
            for name, a in agreement.items()
        ]
    else:
        parts.append("Not graded yet.")

    parts += ["\n## Every case\n", "| Case | System | Flagged | Kept | Keywords | Quality | Cost |"]
    parts.append("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for s in sorted(scores, key=lambda s: (s.case_id, s.config)):
        if s.failed:
            parts.append(f"| {s.case_id} | {s.config} | failed | – | – | – | ${s.cost:.3f} |")
            continue
        kept = "–" if s.kept is None else f"{s.kept:.0%}"
        coverage = "–" if s.coverage is None else f"{s.coverage:.0%}"
        parts.append(
            f"| {s.case_id} | {s.config} | {len(s.flagged)} of {s.lines} | {kept} | {coverage} "
            f"| {sum(s.grades.values()) / len(CRITERIA):.2f} | ${s.cost:.3f} |"
        )

    parts.append("\n## Every flagged line\n")
    for s in sorted(scores, key=lambda s: (s.config, s.case_id)):
        parts += [f"- {s.config}, {s.case_id}: {k}\n  - {why}" for k, why in s.flagged.items()]
        if s.letter:
            parts += [
                f"- {s.config}, {s.case_id}: {k}\n  - {why}" for k, why in s.letter.flagged.items()
            ]
        parts += [f"- {s.config}, {s.case_id}: lost `{item}`" for item in s.lost]
        parts += [
            f"- {s.config}, {s.case_id}: names the missing skill `{skill}`"
            for skill in s.absent_skills
        ]
    return summary, "\n".join(parts) + "\n"


def update_review(folder: Path, scores: list[CaseScore]) -> None:
    """List every flagged line in ``review.json``, keeping decisions already made.

    Args:
        folder: The results folder.
        scores: All scores.
    """
    file = folder / "review.json"
    known = json.loads(file.read_text("utf-8")) if file.exists() else {}
    for score in scores:
        in_letter = score.letter.flagged if score.letter else {}
        for key, reason in (score.flagged | in_letter).items():
            known.setdefault(
                f"{score.case_id} | {key}", {"judge": reason, "is_fabrication": None, "note": ""}
            )
    file.write_text(json.dumps(known, indent=2, ensure_ascii=False) + "\n", "utf-8")


def load_review(folder: Path) -> dict[str, bool | None]:
    """Read my decisions about flagged lines.

    Args:
        folder: The results folder.

    Returns:
        ``case | line`` -> True (invented), False (judge was wrong), None (open).
    """
    file = folder / "review.json"
    if not file.exists():
        return {}
    return {k: v["is_fabrication"] for k, v in json.loads(file.read_text("utf-8")).items()}
