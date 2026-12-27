"""Build the finished cover letter: approved sentences inside a frame written by code.

Like `cv_document` for the CV: `LetterDraft` + job profile -> `CoverLetter` -> `Block`s,
which the PDF and the DOCX writer only style.
"""

from app.rendering.cv_document import Block, contact_blocks
from app.schemas.job import JobProfile
from app.schemas.letter import CoverLetter, LetterDraft
from app.schemas.profile import ContactInfo


def build_letter(contact: ContactInfo, job: JobProfile, draft: LetterDraft) -> CoverLetter:
    """Put the approved sentences into the fixed frame.

    Args:
        contact: For the header and the signature.
        job: Supplies the job title and the wording of its requirements.
        draft: The draft after fact-checking.

    Returns:
        The finished letter.
    """
    answered = {rid for part in draft.paragraphs for rid in part.requirement_ids}
    wanted = [item.text for item in job.requirements() if item.id in answered]
    opening = f"I am applying for the position of {job.role}."
    if wanted:
        opening += f" Your job posting asks for {_join(wanted)}."
    return CoverLetter(
        contact=contact,
        greeting="Dear Hiring Manager,",
        opening=opening,
        body=[part.sentences for part in draft.paragraphs],
        closing="Thank you for reading my application. "
        "I would be glad to tell you more in an interview.",
        sign_off="Kind regards,",
    )


def _join(items: list[str]) -> str:
    """Write a list as people do: "A, B and C"."""
    items = [item.rstrip(". ") for item in items]
    if len(items) == 1:
        return items[0]
    separator = "; " if any("," in item for item in items) else ", "
    return f"{separator.join(items[:-1])} and {items[-1]}"


def letter_blocks(letter: CoverLetter) -> list[Block]:
    """Lay out the letter as a list of paragraphs.

    Args:
        letter: The finished letter.

    Returns:
        The blocks in reading order.
    """
    body = [" ".join(claim.text for claim in sentences) for sentences in letter.body]
    paragraphs = [letter.greeting, letter.opening, *body, letter.closing, letter.sign_off]
    name = [Block("text", letter.contact.full_name)] if letter.contact.full_name else []
    return [
        *contact_blocks(letter.contact),
        *(Block("paragraph", text) for text in paragraphs),
        *name,
    ]
