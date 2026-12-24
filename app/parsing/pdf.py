"""Read PDFs in human reading order, including two-column CVs.

A PDF stores blocks of text with positions, not sentences in order. Sorting
blocks only top to bottom would mix the columns line by line, so we first look
for the gap between columns:

1. `find_gutter`: is there a vertical line that (almost) no block crosses, with
   a good share of the text on both sides?
2. `reading_order`: blocks that cross the line (a full-width name or heading)
   cut the page into bands. In each band, read the left column, then the right.
"""

import threading
from dataclasses import dataclass

import pymupdf

from app.config import settings
from app.exceptions import NoReadableTextError

# PyMuPDF is not thread-safe, and we call it from worker threads so it does not
# block other requests. The lock lets only one thread use it at a time.
_pymupdf_lock = threading.Lock()

# Each column must hold this share of the page's characters. Dates aligned to
# the right margin hold far less, so they are not mistaken for a column.
_MIN_COLUMN_SHARE = 0.15
# At most this share of the characters may cross the gap (name, full-width intro).
_MAX_CROSSING_SHARE = 0.4


@dataclass(frozen=True)
class Block:
    """A paragraph-like piece of text and its position (points, from top left)."""

    x0: float
    y0: float
    x1: float
    y1: float
    text: str


@dataclass(frozen=True)
class PdfPage:
    """The text of one page.

    Attributes:
        number: 1-based page number.
        text: Text in reading order; may be empty.
        is_scanned: True if the page is a picture without usable text.
    """

    number: int
    text: str
    is_scanned: bool


def find_gutter(blocks: list[Block]) -> float | None:
    """Find the x position where a right-hand column starts.

    Every block's left edge is a candidate. The best one has the fewest
    characters in blocks crossing it.

    Args:
        blocks: The text blocks of one page.

    Returns:
        The x position, or None for a single-column page.
    """
    total = sum(len(block.text) for block in blocks)
    best: tuple[int, float] | None = None
    for x in sorted({block.x0 for block in blocks}):
        left = sum(len(b.text) for b in blocks if b.x1 <= x)
        right = sum(len(b.text) for b in blocks if b.x0 >= x)
        crossing = total - left - right
        if min(left, right) < _MIN_COLUMN_SHARE * total:
            continue
        if crossing > _MAX_CROSSING_SHARE * total:
            continue
        if best is None or crossing < best[0]:
            best = (crossing, x)
    return best[1] if best else None


def reading_order(blocks: list[Block]) -> list[Block]:
    """Sort a page's blocks the way a person reads them.

    Args:
        blocks: The text blocks of one page, in any order.

    Returns:
        The same blocks in reading order.
    """
    top_down = sorted(blocks, key=lambda b: (round(b.y0), b.x0))
    gutter = find_gutter(blocks)
    if gutter is None:
        return top_down

    ordered: list[Block] = []
    left: list[Block] = []
    right: list[Block] = []
    for block in top_down:
        if block.x1 <= gutter:
            left.append(block)
        elif block.x0 >= gutter:
            right.append(block)
        else:
            # A full-width block ends the band: finish both columns first.
            ordered += [*left, *right, block]
            left, right = [], []
    return [*ordered, *left, *right]


def _open_pdf(data: bytes) -> pymupdf.Document:
    """Open a PDF from memory.

    Args:
        data: The file's content.

    Returns:
        The open document; the caller closes it.

    Raises:
        NoReadableTextError: If it is damaged or password-protected (400).
    """
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except RuntimeError:  # PyMuPDF's own errors are RuntimeErrors
        raise NoReadableTextError("The PDF is damaged and cannot be opened.") from None
    if document.needs_pass:
        document.close()
        raise NoReadableTextError("The PDF is password-protected. Please upload an open copy.")
    return document


def read_pdf(data: bytes) -> list[PdfPage]:
    """Extract the text of every page and mark scanned pages.

    Args:
        data: The file's content.

    Returns:
        One item per page.

    Raises:
        NoReadableTextError: If the PDF cannot be opened (400).
    """
    pages = []
    with _pymupdf_lock, _open_pdf(data) as document:
        for number, page in enumerate(document, start=1):
            # Each raw block is (x0, y0, x1, y1, text, index, type); type 0 is text.
            blocks = [
                Block(raw[0], raw[1], raw[2], raw[3], text=raw[4].strip())
                for raw in page.get_text("blocks")
                if raw[6] == 0 and raw[4].strip()
            ]
            text = "\n".join(block.text for block in reading_order(blocks))
            # A blank page also has no text; only call it scanned if something
            # is drawn on it, or we would pay for reading an empty page.
            has_picture = bool(page.get_images() or page.get_drawings())
            is_scanned = len(text) < settings.min_page_chars and has_picture
            pages.append(PdfPage(number=number, text=text, is_scanned=is_scanned))
    return pages


def render_page(data: bytes, number: int) -> bytes:
    """Turn one page into a PNG picture for the vision model.

    Args:
        data: The file's content.
        number: 1-based page number.

    Returns:
        The PNG file.
    """
    with _pymupdf_lock, _open_pdf(data) as document:
        return document[number - 1].get_pixmap(dpi=settings.scan_dpi).tobytes("png")
