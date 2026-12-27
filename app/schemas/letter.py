"""The cover letter: the Writer's draft, the finished letter, and the work in between.

The model writes only sentences about the person, and each is a `Claim` that cites
facts. Greeting, opening, closing and signature are written by code, so there is no
place for an uncited sentence such as "I have always admired your company".
"""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.checks import FactCheckReport, RejectedClaim
from app.schemas.cv import Claim, CVDraft
from app.schemas.profile import CONTACT_EXAMPLE, ContactInfo


class LetterParagraph(BaseModel):
    """One paragraph about the person.

    Attributes:
        requirement_ids: What the job asks for and this paragraph answers.
        sentences: One claim per sentence.
    """

    requirement_ids: list[str] = Field(
        description="Ids of the requirements this paragraph answers, e.g. r1. May be empty."
    )
    sentences: list[Claim] = Field(description="One claim per sentence.")


class LetterDraft(BaseModel):
    """The Writer's output for a letter."""

    paragraphs: list[LetterParagraph]

    @model_validator(mode="after")
    def check_unique_claim_ids(self) -> Self:
        """Reject duplicate ids, with the rule the CV draft already has.

        Returns:
            The validated draft.

        Raises:
            ValueError: If two sentences share an id.
        """
        self.as_cv_draft()
        return self

    def as_cv_draft(self) -> CVDraft:
        """Present the letter as a CV that has only a summary.

        Letter sentences and summary sentences obey the same rules, so the
        Fact-Checker and the repair step need no second version for letters.

        Returns:
            A draft with every sentence of the letter in its summary.
        """
        sentences = [claim for part in self.paragraphs for claim in part.sentences]
        return CVDraft(summary=sentences, entries=[], skills=[], section_order=[])

    def keep_only(self, repaired: CVDraft) -> Self:
        """Take over the repaired sentences and drop those that are gone.

        Args:
            repaired: Result of repairing `as_cv_draft`.

        Returns:
            A new draft without empty paragraphs.
        """
        left = {claim.id: claim for claim in repaired.all_claims()}
        paragraphs = [
            part.model_copy(
                update={"sentences": [left[c.id] for c in part.sentences if c.id in left]}
            )
            for part in self.paragraphs
        ]
        return self.model_copy(update={"paragraphs": [p for p in paragraphs if p.sentences]})


class CoverLetter(BaseModel):
    """The finished letter: the single source for the screen, the PDF and the DOCX.

    Attributes:
        opening: The job and what it asks for, copied from the job profile by code.
        body: Paragraphs of approved sentences, still with their fact ids.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "contact": CONTACT_EXAMPLE,
                    "greeting": "Dear Hiring Manager,",
                    "opening": "I am applying for the position of Data Analyst. "
                    "I would like to respond to these points of your job posting: Power BI.",
                    "body": [
                        [
                            {
                                "id": "c1",
                                "text": "At Northwind Retail I build Power BI dashboards.",
                                "fact_ids": ["f2", "f5"],
                                "change_reason": "",
                            }
                        ]
                    ],
                    "closing": "Thank you for reading my application. "
                    "I would be glad to tell you more in an interview.",
                    "sign_off": "Kind regards,",
                }
            ]
        }
    )

    contact: ContactInfo
    greeting: str
    opening: str
    body: list[list[Claim]]
    closing: str
    sign_off: str


class LetterWork(BaseModel):
    """Everything about one letter while it is written; kept in the session's state.

    Attributes:
        draft: The Writer's latest version.
        fact_check: The verdicts on it.
        rewrites: How often it went back to the Writer.
        rejected: Every sentence that failed.
        document: The finished letter.
    """

    draft: LetterDraft | None = None
    fact_check: FactCheckReport | None = None
    rewrites: int = 0
    rejected: list[RejectedClaim] = []
    document: CoverLetter | None = None
