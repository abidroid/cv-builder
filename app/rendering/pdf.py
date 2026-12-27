"""Write a CV or cover letter as a PDF with ReportLab: one column of real, selectable text."""

import io
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, HRFlowable, Paragraph, SimpleDocTemplate

from app.rendering.cv_document import Block
from app.rendering.letter_document import lay_out
from app.rendering.templates import TEMPLATES, Template
from app.schemas.cv import CVDocument
from app.schemas.letter import CoverLetter

_FONTS = Path(__file__).parent / "fonts"


@lru_cache
def _register_fonts() -> None:
    """Load Carlito once.

    ReportLab's built-in fonts only know Western European letters. Carlito also has
    e.g. Polish and Turkish ones, and it is embedded, so the server needs no fonts.
    """
    pdfmetrics.registerFont(TTFont("Carlito", _FONTS / "Carlito-Regular.ttf"))
    pdfmetrics.registerFont(TTFont("Carlito-Bold", _FONTS / "Carlito-Bold.ttf"))
    # Tells ReportLab which font <b> means.
    pdfmetrics.registerFontFamily("Carlito", normal="Carlito", bold="Carlito-Bold")


def render_pdf(document: CVDocument | CoverLetter, template: str = "classic") -> bytes:
    """Create the PDF file. CPU work: call it in a thread from async code.

    Args:
        document: The finished CV or letter.
        template: A key of `TEMPLATES`.

    Returns:
        The file's bytes.
    """
    _register_fonts()
    look = TEMPLATES[template]
    styles = _build_styles(look)
    title, blocks = lay_out(document)
    buffer = io.BytesIO()
    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=look.margin,
        rightMargin=look.margin,
        topMargin=look.margin,
        bottomMargin=look.margin,
        title=title,
        author=document.contact.full_name or "",
    )
    story: list[Flowable] = []
    for block in blocks:
        story.append(_to_paragraph(block, styles))
        if block.kind == "heading" and look.heading_line:
            story.append(_heading_line(look))
    pdf.build(story)
    return buffer.getvalue()


def _build_styles(look: Template) -> dict[str, ParagraphStyle]:
    """Create one paragraph style per kind of block.

    Args:
        look: The template.

    Returns:
        Styles by block kind.
    """
    body = ParagraphStyle(
        "text", fontName="Carlito", fontSize=look.body_size, leading=look.body_size * 1.25
    )
    accent = HexColor(f"#{look.accent}")
    return {
        "text": body,
        "paragraph": ParagraphStyle("paragraph", body, spaceBefore=look.body_size),
        "contact": ParagraphStyle("contact", body, spaceAfter=2),
        "name": ParagraphStyle(
            "name",
            fontName="Carlito-Bold",
            fontSize=look.name_size,
            leading=look.name_size * 1.25,
            textColor=accent,
        ),
        # keepWithNext: a heading never stands alone at the bottom of a page.
        "heading": ParagraphStyle(
            "heading",
            fontName="Carlito-Bold",
            fontSize=look.heading_size,
            leading=look.heading_size * 1.25,
            textColor=accent,
            spaceBefore=look.section_gap,
            spaceAfter=2,
            keepWithNext=True,
        ),
        "entry": ParagraphStyle("entry", body, spaceBefore=look.entry_gap, keepWithNext=True),
        "bullet": ParagraphStyle("bullet", body, leftIndent=12, bulletIndent=2, spaceBefore=1),
    }


def _heading_line(look: Template) -> HRFlowable:
    """Draw the line under a heading; it stays on the page of the text below it."""
    line = HRFlowable("100%", 0.6, color=HexColor(f"#{look.accent}"), spaceBefore=0, spaceAfter=3)
    line.keepWithNext = True
    return line


def _to_paragraph(block: Block, styles: dict[str, ParagraphStyle]) -> Paragraph:
    """Turn a block into a ReportLab paragraph.

    Args:
        block: The words and their kind.
        styles: Result of `_build_styles`.

    Returns:
        The styled paragraph.
    """
    # ReportLab reads its text as markup: "R&D <b>" would break the page, and an
    # <img> tag typed by a user would make our server open a file or address.
    text = escape(block.text)
    if block.kind == "entry":
        text = f"<b>{text}</b>{escape(block.rest)}"
    return Paragraph(text, styles[block.kind], bulletText="•" if block.kind == "bullet" else None)
