"""Looks of the CV: fonts, sizes, colours and spacing, but never content.

All templates are ATS-friendly by design: one column, real text, standard headings and
the same words in the same order. A template cannot change any of that, because it only
holds the values below.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Template:
    """One look, used by both the PDF and the DOCX writer. Sizes are in points.

    Attributes:
        word_font: Font name written into the DOCX. The PDF embeds Carlito, which
            has the same letter widths as Calibri.
        name_size: The candidate's name.
        heading_size: Section headings.
        body_size: Everything else.
        accent: Colour of name and headings as six hex digits.
        margin: Page margin on all sides.
        section_gap: Space above a heading.
        entry_gap: Space above a job or course.
        heading_line: Whether a thin line is drawn under each heading. It is a drawing,
            not characters, so a parser never reads it.
    """

    word_font: str
    name_size: float
    heading_size: float
    body_size: float
    accent: str
    margin: float
    section_gap: float
    entry_gap: float
    heading_line: bool


TEMPLATES = {
    "classic": Template(
        word_font="Calibri",
        name_size=20,
        heading_size=12.5,
        body_size=10.5,
        accent="1F3A5F",
        margin=50,
        section_gap=10,
        entry_gap=5,
        heading_line=False,
    ),
    "modern": Template(
        word_font="Calibri",
        name_size=26,
        heading_size=11.5,
        body_size=10,
        accent="0F766E",
        margin=56,
        section_gap=14,
        entry_gap=6,
        heading_line=True,
    ),
}
