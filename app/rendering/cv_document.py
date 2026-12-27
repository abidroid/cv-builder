"""Build the finished CV once, for every output format.

``CVDraft`` (approved wording) + facts -> ``CVDocument`` -> a list of `Block`s.
The PDF and the DOCX writer only style these blocks. Neither decides what is
written, so both files always contain the same text in the same order.
"""

from dataclasses import dataclass
from typing import Literal, get_args

from app.schemas.cv import (
    Claim,
    CVDocument,
    CVDraft,
    DraftEntry,
    EducationEntry,
    ExperienceEntry,
    SectionName,
)
from app.schemas.profile import CandidateProfile, ContactInfo, section_of

_SEPARATOR = " | "


@dataclass(frozen=True)
class Block:
    """One paragraph of the CV.

    Attributes:
        kind: Which style it gets. ``entry`` is the line above a job's bullets, and
            ``paragraph`` is the text of a letter, with space above.
        text: The words; the bold part of an ``entry``.
        rest: What follows the bold part of an ``entry``.
    """

    kind: Literal["name", "contact", "heading", "entry", "bullet", "text", "paragraph"]
    text: str
    rest: str = ""


def build_document(profile: CandidateProfile, draft: CVDraft) -> CVDocument:
    """Combine approved wording with names and dates copied from the facts.

    Every job and course of the profile is on the CV, even without bullets:
    leaving one out would create a gap the user did not ask for.

    Args:
        profile: The confirmed facts and contact details.
        draft: The draft after fact-checking.

    Returns:
        The finished CV.
    """
    bullets = {e.entry_id: [claim.text for claim in e.bullets] for e in draft.entries}
    experience, projects, education = [], [], []
    for entry_id in profile.entry_ids():
        lines = bullets.get(entry_id, [])
        dates = ", ".join(profile.values("date", entry_id=entry_id))
        section = section_of(entry_id)
        if section == "projects":
            projects += lines
        elif section == "education":
            education.append(
                EducationEntry(
                    degree=", ".join(profile.values("degree", entry_id=entry_id)),
                    institution=", ".join(profile.values("institution", entry_id=entry_id)),
                    dates=dates,
                    details=lines,
                )
            )
        else:
            experience.append(
                ExperienceEntry(
                    employer=", ".join(profile.values("employer", entry_id=entry_id)),
                    title=", ".join(profile.values("title", entry_id=entry_id)),
                    dates=dates,
                    bullets=lines,
                )
            )
    # A degree that was not tied to a course still belongs on the CV.
    education += [
        EducationEntry(degree=degree, institution="", dates="", details=[])
        for degree in profile.values("degree")
    ]
    return CVDocument(
        contact=profile.contact,
        summary=" ".join(claim.text for claim in draft.summary),
        experience=experience,
        projects=projects,
        education=education,
        skills=[claim.text for claim in draft.skills],
        certifications=[fact.value for fact in profile.facts if fact.type == "certification"],
        languages=[fact.value for fact in profile.facts if fact.type == "language"],
        # The Writer's order first; a section it forgot is added at the end.
        section_order=list(dict.fromkeys([*draft.section_order, *get_args(SectionName)])),
    )


def draft_from_facts(profile: CandidateProfile) -> CVDraft:
    """Write a CV with the candidate's own words: every fact is its own claim.

    Turns an uploaded CV into the same shape as the finished one, so both can be
    scored and shown in the same way.

    Args:
        profile: The facts as parsed from the upload.

    Returns:
        A draft in which nothing was reworded.
    """

    def verbatim(types: tuple[str, ...], entry_id: str | None) -> list[Claim]:
        return [
            Claim(id=fact.id, text=fact.value, fact_ids=[fact.id], change_reason="")
            for fact in profile.facts
            if fact.type in types and fact.entry_id == entry_id
        ]

    return CVDraft(
        summary=verbatim(("achievement",), None),
        entries=[
            DraftEntry(entry_id=entry_id, bullets=verbatim(("achievement",), entry_id))
            for entry_id in profile.entry_ids()
        ],
        skills=verbatim(("skill", "tool"), None),
        section_order=list(get_args(SectionName)),
    )


def to_blocks(document: CVDocument) -> list[Block]:
    """Lay out the CV as a list of paragraphs.

    Args:
        document: The finished CV.

    Returns:
        The blocks in reading order; sections without content are left out.
    """
    blocks = contact_blocks(document.contact)
    for section in document.section_order:
        content = _section_blocks(document, section)
        if content:
            blocks += [Block("heading", section.capitalize()), *content]
    return blocks


def contact_blocks(contact: ContactInfo) -> list[Block]:
    """Lay out the header that the CV and the letter share: name and contact details."""
    details = [contact.location, contact.phone, contact.email, *contact.links]
    blocks = [Block("name", contact.full_name)] if contact.full_name else []
    if any(details):
        blocks.append(Block("contact", _SEPARATOR.join(part for part in details if part)))
    return blocks


def _section_blocks(document: CVDocument, section: SectionName) -> list[Block]:
    """Lay out one section without its heading; empty if it has no content."""
    if section == "summary":
        return [Block("text", document.summary)] if document.summary else []
    if section == "experience":
        blocks = []
        for job in document.experience:
            blocks += _entry_blocks([job.title, job.employer, job.dates], job.bullets)
        return blocks
    if section == "education":
        blocks = []
        for course in document.education:
            blocks += _entry_blocks(
                [course.degree, course.institution, course.dates], course.details
            )
        return blocks
    if section == "projects":
        return [Block("bullet", line) for line in document.projects]
    items: list[str] = getattr(document, section)  # skills, certifications or languages
    return [Block("text", ", ".join(items))] if items else []


def _entry_blocks(header: list[str], bullets: list[str]) -> list[Block]:
    """Lay out one job or course: a header line, then its bullets."""
    known = [part for part in header if part]
    top = [Block("entry", known[0], "".join(_SEPARATOR + p for p in known[1:]))] if known else []
    return top + [Block("bullet", line) for line in bullets]


def document_text(document: CVDocument) -> str:
    """Return the CV as plain text, one paragraph per line, for the ATS score."""
    return "\n".join(block.text + block.rest for block in to_blocks(document))
