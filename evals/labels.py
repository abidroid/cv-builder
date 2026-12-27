"""Compare the judge with a person: a blind sheet to grade, then the agreement.

``uv run python -m evals.labels <results folder>`` writes three files to
``evals/labels/``: ``sheet.md`` (12 CVs without the name of the system that wrote
them), ``grades.json`` (to fill in) and ``key.json`` (which CV is which; do not open
it before grading).
"""

import json
import random
import sys
from pathlib import Path

from evals.golden import load_path_a, load_path_b
from evals.judge import CRITERIA, CaseJudgement, fingerprint
from evals.metrics import cv_as_text, mean
from evals.schemas import PROMPT_DIR, CaseResult

LABEL_DIR = Path(__file__).parent / "labels"
SAMPLE_SIZE = 12
_SYSTEMS = ("multi_agent", "single_agent")


def choose(results: list[CaseResult], seed: int = 35) -> list[CaseResult]:
    """Pick the CVs to grade: each from another case, half per system.

    Args:
        results: Finished runs.
        seed: Fixed, so the choice can be repeated and is not mine.

    Returns:
        Up to `SAMPLE_SIZE` results in random order.
    """
    rng = random.Random(seed)
    finished = {(r.config, r.case_id): r for r in results if r.document}
    case_ids = sorted({case_id for _, case_id in finished})
    rng.shuffle(case_ids)
    chosen = [
        finished[key]
        for number, case_id in enumerate(case_ids)
        if (key := (_SYSTEMS[number % 2], case_id)) in finished
    ]
    return chosen[:SAMPLE_SIZE]


def write_sheet(results: list[CaseResult], folder: Path = LABEL_DIR) -> None:
    """Write the sheet, the empty grades and the key.

    Args:
        results: Finished runs.
        folder: Where to write.

    Raises:
        FileExistsError: If grades exist already; a new sheet would destroy them.
    """
    grades_file = folder / "grades.json"
    if grades_file.exists():
        raise FileExistsError(f"{grades_file} exists; delete it first to start again")
    jobs = {case.id: case.jd for case in [*load_path_a(), *load_path_b()]}
    chosen = {f"L{n:02}": result for n, result in enumerate(choose(results), start=1)}
    rubric = (PROMPT_DIR / "judge_quality.v1.md").read_text("utf-8")
    parts = [
        "# CVs to grade",
        "Grade each CV from 1 to 5 on the four criteria and write the numbers into "
        "`grades.json`. Do not look at the report or at `key.json` before you finish. "
        "The rubric is the one the judge gets:",
        "> " + rubric.replace("\n", "\n> "),
    ]
    for label, result in chosen.items():
        assert result.document is not None
        parts += [
            f"---\n\n# {label}",
            f"**The job**\n\n{jobs[result.case_id]}",
            f"**The CV**\n\n```text\n{cv_as_text(result.document)}\n```",
        ]
    key = {
        label: {
            "config": result.config,
            "case_id": result.case_id,
            "cv": fingerprint(cv_as_text(result.document)),
        }
        for label, result in chosen.items()
        if result.document
    }
    empty = {label: dict.fromkeys(CRITERIA) for label in chosen}
    folder.mkdir(exist_ok=True)
    (folder / "sheet.md").write_text("\n\n".join(parts) + "\n", "utf-8")
    (folder / "key.json").write_text(json.dumps(key, indent=2) + "\n", "utf-8")
    grades_file.write_text(json.dumps(empty, indent=2) + "\n", "utf-8")


def agreement(
    mine: dict[str, dict[str, int | None]], judged: dict[str, dict[str, int]]
) -> dict[str, dict[str, float]]:
    """Compare the two sets of grades.

    Args:
        mine: Label -> criterion -> my grade; None where I have not graded yet.
        judged: The same from the judge.

    Returns:
        Per criterion and for ``all``: share of equal grades, share within one point,
        and how much higher the judge grades on average. Empty without my grades.
    """
    pairs: dict[str, list[tuple[int, int]]] = {name: [] for name in CRITERIA}
    for label, grades in mine.items():
        for name, grade in grades.items():
            if grade is not None and label in judged:
                pairs[name].append((grade, judged[label][name]))
    pairs["all"] = [pair for found in pairs.values() for pair in found]
    return {
        name: {
            "graded": len(found),
            "equal": mean([float(a == b) for a, b in found]) or 0.0,
            "within_one": mean([float(abs(a - b) <= 1) for a, b in found]) or 0.0,
            "judge_higher_by": mean([float(b - a) for a, b in found]) or 0.0,
        }
        for name, found in pairs.items()
        if found
    }


def load_agreement(
    judgements: dict[str, CaseJudgement], folder: Path = LABEL_DIR
) -> dict[str, dict[str, float]]:
    """Read my grades and compare them with the judge's for the same CVs.

    Args:
        judgements: The judge's answers per case.
        folder: Where the sheet was written.

    Returns:
        See `agreement`; empty if there is no sheet, or it belongs to other CVs.
    """
    if not (folder / "grades.json").exists():
        return {}
    mine = json.loads((folder / "grades.json").read_text("utf-8"))
    key = json.loads((folder / "key.json").read_text("utf-8"))
    judged = {
        label: judgements[item["case_id"]].quality[item["cv"]].scores()
        for label, item in key.items()
        if item["case_id"] in judgements and item["cv"] in judgements[item["case_id"]].quality
    }
    return agreement(mine, judged)


if __name__ == "__main__":
    files = Path(sys.argv[1]).glob("*/*.json")
    write_sheet(
        [
            CaseResult.model_validate_json(file.read_text("utf-8"))
            for file in sorted(files)
            if file.parent.name in _SYSTEMS
        ]
    )
    print(f"Open {LABEL_DIR / 'sheet.md'} and fill in {LABEL_DIR / 'grades.json'}")
