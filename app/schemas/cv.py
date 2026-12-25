"""The CV in two forms: the Writer's draft (with citations) and the final document.

`CVDraft` contains only what the Writer is allowed to word: summary, bullets and
skills, each citing facts. It has no field for an employer, title, date or
degree; code copies those from the facts when it builds the `CVDocument`, so
the Writer cannot change them. The PDF and the DOCX both render `CVDocument`.
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.profile import CONTACT_EXAMPLE, ContactInfo

SectionName = Literal[
    "summary", "experience", "projects", "education", "skills", "certifications", "languages"
]


class Claim(BaseModel):
    """One statement on the CV and the facts it rests on.

    Attributes:
        id: Unique within a draft; the Fact-Checker's verdict refers to it.
        text: The wording that would appear on the CV.
        fact_ids: At least one supporting fact. A claim without a source is
            invalid output, so the schema itself rejects it.
        change_reason: Path B: why the wording changed, for the change log.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "c1",
                    "text": "Built weekly sales dashboards in Power BI for 12 stores.",
                    "fact_ids": ["f5", "f6"],
                    "change_reason": "Names the tool the job description asks for.",
                }
            ]
        }
    )

    id: str = Field(min_length=1, description="Unique claim id, e.g. c1.")
    text: str = Field(min_length=1, description="Wording that appears on the CV.")
    fact_ids: list[str] = Field(min_length=1, description="Ids of the supporting facts.")
    change_reason: str = Field(description="Why the original wording changed; empty if it did not.")


class DraftEntry(BaseModel):
    """The Writer's bullets for one job, identified only by its entry id."""

    entry_id: str = Field(description="entry_id used in the facts, e.g. exp1, proj1 or edu1.")
    bullets: list[Claim]


class CVDraft(BaseModel):
    """The Writer's output: every line is a `Claim`, so every line is checkable."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "summary": [
                        {
                            "id": "c1",
                            "text": "Data analyst with retail experience.",
                            "fact_ids": ["f1", "f2"],
                            "change_reason": "",
                        }
                    ],
                    "entries": [
                        {
                            "entry_id": "exp1",
                            "bullets": [
                                {
                                    "id": "c2",
                                    "text": "Built weekly sales dashboards.",
                                    "fact_ids": ["f5"],
                                    "change_reason": "",
                                }
                            ],
                        }
                    ],
                    "skills": [
                        {"id": "c3", "text": "SQL", "fact_ids": ["f4"], "change_reason": ""}
                    ],
                    "section_order": ["summary", "skills", "experience", "education"],
                }
            ]
        }
    )

    summary: list[Claim] = Field(description="Summary, one claim per sentence.")
    entries: list[DraftEntry] = Field(description="Bullets per job, project or course.")
    skills: list[Claim] = Field(description="One skill or tool per claim.")
    section_order: list[SectionName] = Field(description="Sections, most relevant first.")

    def all_claims(self) -> list[Claim]:
        """Collect every claim in the draft, whatever section it is in.

        Returns:
            Summary sentences, bullets and skills in one list.
        """
        bullets = [claim for entry in self.entries for claim in entry.bullets]
        return [*self.summary, *bullets, *self.skills]

    @model_validator(mode="after")
    def check_unique_claim_ids(self) -> Self:
        """Reject duplicate claim ids: a verdict must refer to exactly one claim.

        Returns:
            The validated draft.

        Raises:
            ValueError: If two claims share an id.
        """
        ids = [claim.id for claim in self.all_claims()]
        if len(ids) != len(set(ids)):
            raise ValueError("Claim ids must be unique within a draft")
        return self


class ExperienceEntry(BaseModel):
    """One job on the final CV; employer, title and dates are copied from facts."""

    employer: str
    title: str
    dates: str
    bullets: list[str]


class EducationEntry(BaseModel):
    """One qualification on the final CV, copied from facts."""

    degree: str
    institution: str
    dates: str
    details: list[str]


class CVDocument(BaseModel):
    """The finished CV: the single source for the PDF, the DOCX and the ATS score."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "contact": CONTACT_EXAMPLE,
                    "summary": "Data analyst with retail experience.",
                    "experience": [
                        {
                            "employer": "Northwind Retail",
                            "title": "Data Analyst",
                            "dates": "Mar 2021 - Present",
                            "bullets": ["Built weekly sales dashboards."],
                        }
                    ],
                    "projects": [],
                    "education": [
                        {
                            "degree": "BSc Statistics",
                            "institution": "Example University",
                            "dates": "2016 - 2020",
                            "details": [],
                        }
                    ],
                    "skills": ["SQL"],
                    "certifications": [],
                    "languages": ["English", "Urdu"],
                    "section_order": ["summary", "skills", "experience", "education"],
                }
            ]
        }
    )

    contact: ContactInfo
    summary: str
    experience: list[ExperienceEntry]
    projects: list[str] = Field(description="One line per project statement.")
    education: list[EducationEntry]
    skills: list[str]
    certifications: list[str]
    languages: list[str]
    section_order: list[SectionName]
