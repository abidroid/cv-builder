"""PDF and DOCX: both open, hold the same text, and fit two pages."""

import io

import pymupdf
import pytest
from docx import Document

from app.ats import score_cv
from app.config import settings
from app.llm import FakeLLM
from app.parsing.extract import extract_text
from app.rendering.cv_document import build_document, document_text, draft_from_facts, to_blocks
from app.rendering.docx import render_docx
from app.rendering.letter_document import build_letter
from app.rendering.pdf import render_pdf
from app.rendering.templates import TEMPLATES
from app.schemas.cv import CVDocument, DraftEntry
from app.schemas.profile import CandidateProfile
from tests.builders import claim, make_draft, make_fact, make_job, make_letter, make_profile

EVERY_TEMPLATE = pytest.mark.parametrize("template", TEMPLATES)
# A real sentence of 30 words, the longest one the prompts allow.
LONG_LINE = (
    "Coordinated the stock planning process with purchasing, logistics and finance "
    "colleagues, prepared monthly forecasts for twelve product groups, and presented "
    "delivery risks to store managers before every seasonal campaign started."
)


def pdf_words(data: bytes) -> list[str]:
    """Extract the PDF's text as words; line breaks differ from the DOCX."""
    with pymupdf.open(stream=data) as pdf:
        return " ".join(page.get_text() for page in pdf).replace("•", " ").split()


def docx_words(data: bytes) -> list[str]:
    """Extract the DOCX's text as words."""
    return " ".join(p.text for p in Document(io.BytesIO(data)).paragraphs).split()


def finished_cv() -> CVDocument:
    """Build a small finished CV."""
    draft = make_draft(
        summary=[claim("c1", "Data analyst in retail.", "f1")],
        entries=[
            DraftEntry(entry_id="exp1", bullets=[claim("c2", "Built dashboards.", "f4")]),
            DraftEntry(entry_id="proj1", bullets=[claim("c3", "Weather app.", "f11")]),
        ],
        skills=[claim("c4", "Power BI", "f5")],
    )
    return build_document(make_profile(), draft)


def test_names_and_dates_come_from_the_facts() -> None:
    document = finished_cv()

    assert document.experience[0].model_dump() == {
        "employer": "Northwind Retail",
        "title": "Data Analyst",
        "dates": "Mar 2021 - Present",
        "bullets": ["Built dashboards."],
    }
    # A job without bullets stays, so no gap appears in the work history.
    assert document.experience[1].employer == "Blue Harbor Foods"
    assert document.projects == ["Weather app."]
    assert document.education[0].degree == "BSc Statistics"


def test_section_the_writer_forgot_is_still_printed() -> None:
    headings = [block.text for block in to_blocks(finished_cv()) if block.kind == "heading"]

    assert headings == ["Summary", "Experience", "Skills", "Education", "Projects"]


def test_original_cv_keeps_the_candidates_words() -> None:
    document = build_document(make_profile(), draft_from_facts(make_profile()))

    assert document.summary == "Careful analyst who likes clear reports"
    assert document.experience[0].bullets == ["Made weekly Power BI dashboards for 12 stores"]
    assert document.skills == ["Power BI", "Excel"]


@EVERY_TEMPLATE
def test_pdf_and_docx_hold_the_same_text(template: str) -> None:
    document = finished_cv()
    expected = " ".join(block.text + block.rest for block in to_blocks(document)).split()

    assert pdf_words(render_pdf(document, template)) == expected
    assert docx_words(render_docx(document, template)) == expected


@EVERY_TEMPLATE
def test_files_are_ats_friendly(template: str) -> None:
    """One column of text under standard headings; no table, picture or text box."""
    word = Document(io.BytesIO(render_docx(finished_cv(), template)))

    headings = [p.text for p in word.paragraphs if p.style.name == "Heading 1"]
    assert "Experience" in headings
    assert word.tables == []
    assert word.inline_shapes._inline_lst == []
    assert "txbxContent" not in word.element.xml
    with pymupdf.open(stream=render_pdf(finished_cv(), template)) as pdf:
        lefts = {round(block[0]) for block in pdf[0].get_text("blocks")}
        assert pdf[0].get_images() == []
    assert max(lefts) - min(lefts) < 20  # bullets are indented; nothing starts further right


@EVERY_TEMPLATE
async def test_a_parser_scores_the_file_like_the_original(template: str) -> None:
    """Read our own PDF as an ATS would, and compare the scores."""
    document, job = finished_cv(), make_job(("Power BI", "SQL"), ("dashboards",))
    expected = score_cv(job, document_text(document), document)

    parsed = await extract_text("cv.pdf", render_pdf(document, template), FakeLLM())

    report = score_cv(job, parsed.text, document)
    # Not the notes: they quote the word count, and a parser counts each "•" as a word.
    assert (report.score, report.matched) == (expected.score, expected.matched)
    assert expected.matched == ["Power BI", "dashboards"]


@EVERY_TEMPLATE
def test_letter_fits_one_page_and_both_files_agree(template: str) -> None:
    sentences = [claim(f"c{n}", LONG_LINE, "f4") for n in range(settings.max_letter_sentences)]
    draft = make_letter(*sentences, requirements=("r1",))
    letter = build_letter(make_profile().contact, make_job(), draft)

    pdf_file = render_pdf(letter, template)

    assert pdf_words(pdf_file) == docx_words(render_docx(letter, template))
    assert "Dear Hiring Manager," in " ".join(pdf_words(pdf_file))
    with pymupdf.open(stream=pdf_file) as pdf:
        assert len(pdf) == 1
        assert pdf.metadata["title"] == "Cover Letter"


def test_markup_and_accents_are_printed_as_typed() -> None:
    text = 'R&D <b>lead</b> <img src="file:///secret"/> in Łódź, İzmir and São Paulo'
    document = finished_cv().model_copy(update={"summary": text})

    for words in (pdf_words(render_pdf(document)), docx_words(render_docx(document))):
        assert text in " ".join(words)


@EVERY_TEMPLATE
def test_largest_allowed_cv_fits_two_pages(template: str) -> None:
    line = LONG_LINE
    assert len(line.split()) == 30
    facts = []
    for job in range(6):
        entry = f"exp{job}"
        facts += [
            make_fact(job * 4 + 1, "title", "Senior Project Coordinator", entry),
            make_fact(job * 4 + 2, "employer", "Northwind Retail International", entry),
            make_fact(job * 4 + 3, "date", "Mar 2021 - Present", entry),
        ]
    profile = CandidateProfile(contact=make_profile().contact, facts=facts)
    per_job = [6, 6, 4, 2, 1, 1]
    assert sum(per_job) == settings.max_bullets_total
    draft = make_draft(
        summary=[claim("s", " ".join([line] * 2), "f1")],
        entries=[
            DraftEntry(
                entry_id=f"exp{job}",
                bullets=[claim(f"c{job}-{n}", line, "f1") for n in range(count)],
            )
            for job, count in enumerate(per_job)
        ],
        skills=[claim(f"k{n}", "Stakeholder management", "f1") for n in range(15)],
    )

    with pymupdf.open(stream=render_pdf(build_document(profile, draft), template)) as pdf:
        assert len(pdf) <= 2
