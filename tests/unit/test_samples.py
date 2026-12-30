"""The committed samples are complete, open, and agree with each other."""

from pathlib import Path

import pymupdf
import pytest
from docx import Document

from app.rendering.cv_document import document_text
from evals.make_samples import SAMPLES, SAMPLES_DIR, load_result

INPUT_FILE = {"a": "fact_sheet.md", "b": "original_cv.pdf"}


def sample_folder(case_id: str) -> Path:
    """Find the folder of one sample."""
    return SAMPLES_DIR / f"path_{case_id[0]}" / case_id


def test_at_least_three_samples_per_path() -> None:
    for path in ("a", "b"):
        assert sum(case_id.startswith(path) for case_id in SAMPLES) >= 3


@pytest.mark.parametrize("case_id", SAMPLES)
def test_sample_has_its_inputs(case_id: str) -> None:
    for name in ("job_description.txt", "interview.md", "ats_report.md", INPUT_FILE[case_id[0]]):
        assert (sample_folder(case_id) / name).stat().st_size > 0


@pytest.mark.parametrize("case_id", SAMPLES)
@pytest.mark.parametrize("name", ["cv", "cover_letter"])
def test_pdf_and_docx_hold_the_same_words(case_id: str, name: str) -> None:
    folder = sample_folder(case_id)
    with pymupdf.open(folder / f"{name}.pdf") as pdf:
        in_pdf = " ".join(page.get_text() for page in pdf).replace("•", " ").split()
        assert len(pdf) <= 2
    in_docx = " ".join(p.text for p in Document(str(folder / f"{name}.docx")).paragraphs).split()

    assert in_pdf == in_docx


@pytest.mark.parametrize("case_id", SAMPLES)
def test_sample_shows_the_evaluated_cv(case_id: str) -> None:
    """A sample edited by hand would no longer be the CV that the judge checked."""
    document = load_result(case_id).document
    assert document is not None
    with pymupdf.open(sample_folder(case_id) / "cv.pdf") as pdf:
        in_pdf = " ".join(page.get_text() for page in pdf).replace("•", " ").split()

    assert in_pdf == document_text(document).split()
