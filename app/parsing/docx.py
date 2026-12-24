"""Read Word files: headers, paragraphs and tables in document order.

Many CV templates are built from tables, and python-docx's ``.paragraphs``
silently skips those, so we walk paragraphs and tables together.
"""

import io
import zipfile
from collections.abc import Iterator

import docx
from docx.document import Document
from docx.opc.exceptions import OpcError
from docx.section import _Header
from docx.table import Table, _Cell
from lxml.etree import XMLSyntaxError  # type: ignore[import-untyped]  # lxml has no type hints

from app.exceptions import NoReadableTextError


def read_docx(data: bytes) -> str:
    """Extract all text from a Word file.

    Args:
        data: The file's content.

    Returns:
        The text, one paragraph or table row per line.

    Raises:
        NoReadableTextError: If the file is damaged (400).
    """
    try:
        document = docx.Document(io.BytesIO(data))
        # Contact details are often in the page header, outside the body.
        # A dict keeps the order and drops headers repeated across sections.
        headers = dict.fromkeys(
            line for section in document.sections for line in _lines(section.header)
        )
        lines = [*headers, *_lines(document)]
    except (OpcError, XMLSyntaxError, KeyError, ValueError, zipfile.BadZipFile):
        raise NoReadableTextError("The Word file is damaged and cannot be read.") from None
    return "\n".join(lines)


def _lines(container: Document | _Header | _Cell) -> Iterator[str]:
    """Yield the text lines of a document, header or table cell, in order.

    Args:
        container: Anything that holds paragraphs and tables.

    Yields:
        Non-empty lines.
    """
    for item in container.iter_inner_content():
        if isinstance(item, Table):
            yield from _table_lines(item)
        elif item.text.strip():
            yield item.text.strip()


def _table_lines(table: Table) -> Iterator[str]:
    """Yield a table's text row by row.

    A data row ("Analyst | 2021 - 2023") stays on one line. A row used for
    layout, with several lines in a cell, is read cell by cell instead, so a
    sidebar is not mixed with the main column.

    Args:
        table: The table to read; may contain nested tables.

    Yields:
        Non-empty lines.
    """
    for row in table.rows:
        # python-docx returns a merged cell once per column it spans; the dict
        # keeps each underlying cell element (_tc) only once.
        cells = {cell._tc: cell for cell in row.cells}.values()
        texts = [lines for cell in cells if (lines := list(_lines(cell)))]
        if all(len(lines) == 1 for lines in texts):
            if texts:
                yield " | ".join(lines[0] for lines in texts)
        else:
            for lines in texts:
                yield from lines
