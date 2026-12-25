"""The one entry point of this package: any accepted file in, clean text out."""

import anyio

from app.exceptions import NoReadableTextError
from app.llm import StructuredLLM
from app.parsing.docx import read_docx
from app.parsing.pdf import read_pdf
from app.parsing.text import read_text
from app.parsing.validate import validate_upload
from app.parsing.vision import transcribe_pages
from app.schemas.documents import ParsedDocument


async def extract_text(filename: str, data: bytes, llm: StructuredLLM) -> ParsedDocument:
    """Validate a file, pick its parser and return the text.

    Parsing is CPU work, so it runs in a worker thread; otherwise one large PDF
    would freeze every other user's request.

    Args:
        filename: Name sent by the browser.
        data: The file's content, held in memory only.
        llm: Vision model; called only if the PDF has scanned pages.

    Returns:
        The text and how it was read.

    Raises:
        FileTooLargeError: 413.
        UnsupportedFileTypeError: 415.
        NoReadableTextError: Damaged, protected, or no text found (400).
        UpstreamUnavailableError: The vision model cannot be reached (503).
        LLMOutputError: The vision model gave no usable answer (503).
    """
    kind = await anyio.to_thread.run_sync(validate_upload, filename, data)
    if kind == "pdf":
        document = await _extract_pdf(data, llm)
    else:
        reader = read_docx if kind == "docx" else read_text
        document = ParsedDocument(kind=kind, text=await anyio.to_thread.run_sync(reader, data))
    if not document.text.strip():
        raise NoReadableTextError()
    return document


async def _extract_pdf(data: bytes, llm: StructuredLLM) -> ParsedDocument:
    """Read a PDF, using vision only for the pages that need it.

    Args:
        data: The file's content.
        llm: Vision model.

    Returns:
        All pages' text in page order; empty if nothing was readable.
    """
    pages = await anyio.to_thread.run_sync(read_pdf, data)
    scanned = [page.number for page in pages if page.is_scanned]
    transcribed = await transcribe_pages(data, scanned, llm) if scanned else {}
    # A page that vision could not read keeps the few characters it had, if any.
    texts = [transcribed.get(page.number, page.text) for page in pages]
    return ParsedDocument(
        kind="pdf",
        text="\n\n".join(text for text in texts if text),
        scanned_pages=scanned,
        unreadable_pages=[number for number in scanned if number not in transcribed],
    )
