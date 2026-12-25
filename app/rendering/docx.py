"""Write the CV as an editable Word file with python-docx.

Uses Word's own "Heading 1" and "List Bullet" styles, because ATS parsers and
screen readers recognise sections by style, not by letter size.
"""

import io

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.styles.style import ParagraphStyle

from app.rendering.cv_document import to_blocks
from app.rendering.templates import TEMPLATES, Template
from app.schemas.cv import CVDocument

_STYLE_NAMES = {
    "name": "Title",
    "contact": "Normal",
    "heading": "Heading 1",
    "entry": "Normal",
    "bullet": "List Bullet",
    "text": "Normal",
}


def render_docx(document: CVDocument, template: str = "classic") -> bytes:
    """Create the DOCX file. CPU work: call it in a thread from async code.

    Args:
        document: The finished CV.
        template: A key of `TEMPLATES`.

    Returns:
        The file's bytes.
    """
    look = TEMPLATES[template]
    word = Document()
    word.core_properties.title = "Curriculum Vitae"
    word.core_properties.author = document.contact.full_name or ""
    section = word.sections[0]
    section.page_width, section.page_height = Pt(595), Pt(842)  # A4, as in the PDF
    section.left_margin = section.right_margin = Pt(look.margin)
    section.top_margin = section.bottom_margin = Pt(look.margin)
    _style_document(word, look)

    for block in to_blocks(document):
        paragraph = word.add_paragraph(style=_STYLE_NAMES[block.kind])
        paragraph.add_run(block.text).bold = True if block.kind == "entry" else None
        if block.kind == "entry":
            paragraph.add_run(block.rest)
            paragraph.paragraph_format.space_before = Pt(look.entry_gap)
            paragraph.paragraph_format.keep_with_next = True
    buffer = io.BytesIO()
    word.save(buffer)
    return buffer.getvalue()


def _style_document(word, look: Template) -> None:  # noqa: ANN001  # docx has no public type
    """Apply the template to the Word styles, so the user can restyle the CV at once.

    Args:
        word: The new document.
        look: The template.
    """
    sizes = {
        "Normal": look.body_size,
        "List Bullet": look.body_size,
        "Title": look.name_size,
        "Heading 1": look.heading_size,
    }
    for name, size in sizes.items():
        style: ParagraphStyle = word.styles[name]
        style.font.name = look.word_font
        style.font.size = Pt(size)
        style.paragraph_format.space_before = Pt(0)
        style.paragraph_format.space_after = Pt(1)
        if name in ("Title", "Heading 1"):
            style.font.bold = True
            style.font.color.rgb = RGBColor.from_string(look.accent)
            # These styles name a theme font, which would win over font.name.
            fonts = style.element.rPr.rFonts
            for attribute in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                fonts.attrib.pop(qn(attribute), None)
    # Word draws a line under its Title style; the PDF has none.
    title = word.styles["Title"].element.pPr
    title.remove(title.find(qn("w:pBdr")))
    word.styles["Heading 1"].paragraph_format.space_before = Pt(look.section_gap)
