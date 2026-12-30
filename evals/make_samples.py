"""Turn six evaluation results into the sample CVs in ``samples/``.

Run with ``uv run python -m evals.make_samples``. No model is called: the CVs and
letters are the ones the evaluation judge already compared, line by line, with the
candidate's own facts. A CV made only for this folder would not have been checked.
"""

import asyncio
import shutil
from pathlib import Path

from app.ats import score_cv
from app.changelog import build_change_log
from app.llm import haiku
from app.parsing.extract import extract_text
from app.rendering.cv_document import build_document, document_text, draft_from_facts
from app.rendering.docx import render_docx
from app.rendering.pdf import render_pdf
from app.schemas.job import JobProfile
from app.schemas.results import AtsReport, Change
from evals.golden import CV_DIR, PathACase, PathBCase, load_jobs, load_path_a, load_path_b
from evals.schemas import CaseResult, Turn

RESULTS_DIR = Path(__file__).parent / "results"
SAMPLES_DIR = Path(__file__).parent.parent / "samples"

# Case id -> the run it is taken from: the newest one that contains the case.
SAMPLES = {
    "a01_marketing_standard": "2026-12-27-letters",
    "a04_junior_to_senior": "2026-12-27-phase9",
    "a05_weak_match": "2026-12-27-letters",
    "b01_plain_data_analyst": "2026-12-27-letters",
    "b02_two_column_backend": "2026-12-27-letters",
    "b07_career_switcher": "2026-12-27-phase9",
}


def load_result(case_id: str) -> CaseResult:
    """Read the saved result of the four agents for one sample.

    Args:
        case_id: A key of ``SAMPLES``.

    Returns:
        The result with CV, letter, facts and interview.
    """
    file = RESULTS_DIR / SAMPLES[case_id] / "multi_agent" / f"{case_id}.json"
    return CaseResult.model_validate_json(file.read_text(encoding="utf-8"))


def fact_sheet_text(case: PathACase) -> str:
    """Write down everything the invented candidate knows, which is the only source of a CV.

    Args:
        case: The golden case.

    Returns:
        Markdown.
    """
    contact = case.fact_sheet.contact
    details = [contact.full_name, contact.location, contact.phone, contact.email]
    facts = "\n".join(f"{n}. {fact}" for n, fact in enumerate(case.fact_sheet.facts, start=1))
    header = " | ".join(detail for detail in details if detail)
    return f"# Fact sheet\n\nInvented person: {header}\n\n{facts}\n"


def interview_text(turns: list[Turn]) -> str:
    """Write down the interview.

    Args:
        turns: Questions of the Interviewer and answers of the simulated candidate.

    Returns:
        Markdown.
    """
    parts = [
        f"**{n}. {turn.question}**\n\n{turn.answer}\n" for n, turn in enumerate(turns, start=1)
    ]
    return "# Interview\n\n" + "\n".join(parts)


def ats_text(reports: dict[str, AtsReport]) -> str:
    """Show one or two ATS reports side by side.

    Args:
        reports: Column title -> report, e.g. ``Before`` and ``After``.

    Returns:
        Markdown.
    """

    def row(label: str, cells: list[str]) -> str:
        return f"| {label} | " + " | ".join(cell or "none" for cell in cells) + " |"

    columns = list(reports.values())
    rows = [row("", list(reports)).replace("|  |", "| |"), "| --- |" + " --- |" * len(columns)]
    rows.append(row("**Score (0 to 100)**", [f"**{report.score:g}**" for report in columns]))
    for part, most in columns[0].max_points.items():
        points = [f"{report.points[part]:g} of {most:g}" for report in columns]
        rows.append(row(part.replace("_", " ").capitalize(), points))
    rows.append(row("Keywords found", [", ".join(report.matched) for report in columns]))
    missing = [", ".join(report.missing_must_have) for report in columns]
    rows.append(row("Missing must-haves", missing))
    missing = [", ".join(report.missing_nice_to_have) for report in columns]
    rows.append(row("Missing nice-to-haves", missing))
    rows.append(row("Notes", [" ".join(report.notes) for report in columns]))
    return "# ATS report\n\n" + "\n".join(rows) + "\n"


def change_log_text(changes: list[Change]) -> str:
    """Show what is different from the uploaded CV, and why.

    Args:
        changes: The change log of Path B.

    Returns:
        Markdown.
    """
    rows = [
        f"| {change.kind} | {change.section} | {change.before} | {change.after} | {change.reason} |"
        for change in changes
    ]
    head = "| Change | Section | Before | After | Reason |\n| --- | --- | --- | --- | --- |\n"
    return "# Change log\n\n" + head + "\n".join(rows) + "\n"


async def compare_with_original(
    case: PathBCase, result: CaseResult, job: JobProfile
) -> tuple[AtsReport, list[Change]]:
    """Score the uploaded CV and list the changes, with the product's own functions.

    The result file holds only the facts after the interview. Those with the source
    ``cv_section`` are the ones that came from the upload.

    Args:
        case: Names the uploaded file.
        result: The finished CV and its facts.
        job: The keywords to look for.

    Returns:
        The ATS report before, and the change log.
    """
    assert result.profile is not None and result.draft is not None
    facts = [fact for fact in result.profile.facts if fact.source == "cv_section"]
    original = result.profile.model_copy(update={"facts": facts})
    # The model is only a parameter here: every sample CV has a text layer.
    upload = await extract_text(case.cv_file, (CV_DIR / case.cv_file).read_bytes(), haiku())
    before = score_cv(job, upload.text, build_document(original, draft_from_facts(original)))
    return before, build_change_log(original, result.profile, result.draft, dropped=[])


async def make_sample(case: PathACase | PathBCase, job: JobProfile) -> None:
    """Write the folder of one sample: inputs, interview, CV, letter and reports.

    Args:
        case: The golden case with the inputs.
        job: The frozen job profile of the case.

    Raises:
        ValueError: If the saved result has no CV or no letter.
    """
    result = load_result(case.id)
    if result.document is None or result.letter is None or result.letter.document is None:
        raise ValueError(f"{case.id} has no finished CV and letter")
    folder = SAMPLES_DIR / f"path_{result.path.lower()}" / case.id
    folder.mkdir(parents=True, exist_ok=True)
    texts = {"job_description.txt": case.jd + "\n", "interview.md": interview_text(result.turns)}
    after = score_cv(job, document_text(result.document), result.document)
    if isinstance(case, PathACase):
        texts["fact_sheet.md"] = fact_sheet_text(case)
        texts["ats_report.md"] = ats_text({"Score": after})
    else:
        shutil.copyfile(CV_DIR / case.cv_file, folder / f"original_cv{Path(case.cv_file).suffix}")
        before, changes = await compare_with_original(case, result, job)
        texts["ats_report.md"] = ats_text({"Before": before, "After": after})
        texts["change_log.md"] = change_log_text(changes)
    for name, text in texts.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    for name, document in {"cv": result.document, "cover_letter": result.letter.document}.items():
        (folder / f"{name}.pdf").write_bytes(render_pdf(document))
        (folder / f"{name}.docx").write_bytes(render_docx(document))


async def main() -> None:
    """Write all samples."""
    jobs = load_jobs()
    for case in [*load_path_a(), *load_path_b()]:
        if case.id in SAMPLES:
            await make_sample(case, jobs[case.id])
            print(f"samples: {case.id}")


if __name__ == "__main__":
    asyncio.run(main())
