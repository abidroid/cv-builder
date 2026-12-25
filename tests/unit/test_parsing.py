"""Validation, reading order and the parsers, on the synthetic sample CVs."""

import io
import zipfile
from pathlib import Path

import pymupdf
import pytest

from app.config import settings
from app.exceptions import (
    DomainError,
    FileTooLargeError,
    NoReadableTextError,
    UnsupportedFileTypeError,
    UpstreamUnavailableError,
)
from app.llm import FakeLLM
from app.parsing.docx import read_docx
from app.parsing.extract import extract_text
from app.parsing.pdf import Block, find_gutter, read_pdf, reading_order
from app.parsing.text import read_text
from app.parsing.validate import validate_upload
from app.schemas.documents import PageTranscription

SAMPLES = Path(__file__).parents[2] / "evals" / "cases" / "path_b" / "files"


def sample(name: str) -> bytes:
    """Read one sample CV."""
    return (SAMPLES / name).read_bytes()


def make_zip(name: str, content: bytes = b"x") -> bytes:
    """Build a zip holding one file."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, content)
    return buffer.getvalue()


def assert_in_order(text: str, *parts: str) -> None:
    """Check that the parts appear in the text one after another."""
    positions = [text.index(part) for part in parts]
    assert positions == sorted(positions)


# --- validate.py --------------------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("cv.exe", b"MZ\x90\x00"),
        ("cv", b"%PDF-1.7"),  # no extension
        ("cv.pdf", b"MZ\x90\x00 renamed program"),
        ("cv.docx", b"%PDF-1.7 renamed PDF"),
        ("cv.docx", make_zip("xl/workbook.xml")),  # an Excel file is a zip too
        ("cv.txt", b"MZ\x90\x00 binary"),
    ],
)
def test_wrong_type_is_415(filename: str, data: bytes) -> None:
    with pytest.raises(UnsupportedFileTypeError) as caught:
        validate_upload(filename, data)
    assert caught.value.status_code == 415


def test_size_limit_is_exact_and_gives_413() -> None:
    limit = settings.max_upload_mb * 1024 * 1024
    assert validate_upload("cv.txt", b"a" * limit) == "txt"

    with pytest.raises(FileTooLargeError) as caught:
        validate_upload("cv.txt", b"a" * (limit + 1))
    assert caught.value.status_code == 413


def test_zip_bomb_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "max_docx_unpacked_mb", 1)
    bomb = make_zip("word/document.xml", b"0" * (2 * 1024 * 1024))
    assert len(bomb) < 10_000  # tiny on disk

    with pytest.raises(FileTooLargeError):
        validate_upload("cv.docx", bomb)


def test_empty_file_is_400() -> None:
    with pytest.raises(NoReadableTextError) as caught:
        validate_upload("cv.txt", b"  \n")
    assert caught.value.status_code == 400


# --- pdf.py -------------------------------------------------------------------


def test_two_columns_are_read_left_then_right() -> None:
    text = read_pdf(sample("two_column.pdf"))[0].text

    assert_in_order(
        text, "Bilal Hashmi", "Contact", "Skills", "Languages", "Urdu", "Experience", "Projects"
    )


def test_full_width_block_splits_the_page_into_bands() -> None:
    def block(x0: float, y0: float, x1: float, text: str) -> Block:
        return Block(x0, y0, x1, y0 + 10, text * 10)

    blocks = [
        block(300, 0, 500, "B"),
        block(0, 0, 200, "A"),
        block(0, 50, 500, "C"),
        block(300, 100, 500, "E"),
        block(0, 100, 200, "D"),
    ]

    assert [b.text[0] for b in reading_order(blocks)] == ["A", "B", "C", "D", "E"]


def test_right_aligned_dates_are_not_a_column() -> None:
    # Reading them as a column would separate every date from its job.
    blocks = []
    for y in (0, 100, 200):
        blocks.append(Block(0, y, 300, y + 10, "Data Analyst, Northwind Retail"))
        blocks.append(Block(420, y, 500, y + 10, "2021-23"))
        blocks.append(Block(0, y + 20, 480, y + 60, "Built weekly dashboards. " * 8))

    assert find_gutter(blocks) is None


def test_long_cv_has_six_pages_and_keeps_all_of_them() -> None:
    pages = read_pdf(sample("long_six_pages.pdf"))

    assert len(pages) == 6
    assert "Kamran Sheikh" in pages[0].text
    assert "Project Management Professional" in pages[-1].text


@pytest.mark.parametrize("name", ["plain.pdf", "scanned.pdf"])
def test_only_the_scan_is_marked_as_scanned(name: str) -> None:
    assert read_pdf(sample(name))[0].is_scanned == (name == "scanned.pdf")


def test_blank_page_is_not_sent_to_vision() -> None:
    with pymupdf.open() as document:
        document.new_page()
        assert read_pdf(document.tobytes())[0].is_scanned is False


def test_damaged_pdf_is_400() -> None:
    with pytest.raises(NoReadableTextError):
        read_pdf(b"%PDF-1.7 this is not really a PDF")


def test_password_protected_pdf_is_400() -> None:
    with pymupdf.open(stream=sample("plain.pdf"), filetype="pdf") as document:
        locked = document.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret")

    with pytest.raises(NoReadableTextError, match="password"):
        read_pdf(locked)


# --- docx.py and text.py ------------------------------------------------------


def test_docx_keeps_header_and_tables_in_order() -> None:
    text = read_docx(sample("table.docx"))

    assert_in_order(text, "omar.farooqi@example.com", "Omar Farooqi", "Experience", "Skills")
    assert "May 2019 - Present | Site Engineer | Granite Road Works" in text
    # Layout table: the whole left cell comes before the right one.
    assert_in_order(text, "AutoCAD\nQuantity surveying\nExcel", "BSc Civil Engineering")


def test_damaged_docx_is_400() -> None:
    with pytest.raises(NoReadableTextError):
        read_docx(make_zip("word/document.xml"))


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_encodings(encoding: str) -> None:
    assert read_text("Résumé\r\nC++".encode(encoding)) == "Résumé\nC++"


# --- extract.py (with vision faked) -------------------------------------------


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("plain.pdf", "Sana Mirza"),
        ("two_column.pdf", "Bilal Hashmi"),
        ("table.docx", "Omar Farooqi"),
        ("long_six_pages.pdf", "Kamran Sheikh"),
        ("linkedin_export.pdf", "Hina Qureshi"),
    ],
)
async def test_text_files_never_call_the_model(name: str, expected: str) -> None:
    llm = FakeLLM()  # no answers prepared: any call would fail

    document = await extract_text(name, sample(name), llm)

    assert expected in document.text
    assert document.scanned_pages == []


async def test_scanned_page_is_transcribed() -> None:
    llm = FakeLLM(PageTranscription(readable=True, text="Farah Siddiqui\nHR Officer"))

    document = await extract_text("scanned.pdf", sample("scanned.pdf"), llm)

    assert document.text == "Farah Siddiqui\nHR Officer"
    assert document.scanned_pages == [1]
    assert llm.calls[0].prompt == "vision_transcribe.v1"


async def test_no_text_and_vision_fails_is_400() -> None:
    llm = FakeLLM(PageTranscription(readable=False, text=""))

    with pytest.raises(NoReadableTextError) as caught:
        await extract_text("scanned.pdf", sample("scanned.pdf"), llm)
    assert caught.value.status_code == 400


async def test_mixed_pdf_reports_the_page_it_could_not_read() -> None:
    with (
        pymupdf.open(stream=sample("plain.pdf"), filetype="pdf") as document,
        pymupdf.open(stream=sample("scanned.pdf"), filetype="pdf") as scan,
    ):
        document.insert_pdf(scan)
        mixed = document.tobytes()
    llm = FakeLLM(PageTranscription(readable=False, text=""))

    result = await extract_text("mixed.pdf", mixed, llm)

    assert "Sana Mirza" in result.text
    assert result.scanned_pages == result.unreadable_pages == [2]


async def test_vision_outage_stays_503() -> None:
    # Our provider being down is not the user's fault, so not a 400.
    with pytest.raises(UpstreamUnavailableError):
        await extract_text(
            "scanned.pdf", sample("scanned.pdf"), FakeLLM(UpstreamUnavailableError())
        )


async def test_too_many_scanned_pages_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "max_scanned_pages", 0)
    llm = FakeLLM()

    with pytest.raises(DomainError, match="scanned pages"):
        await extract_text("scanned.pdf", sample("scanned.pdf"), llm)
    assert llm.calls == []  # refused before spending anything
