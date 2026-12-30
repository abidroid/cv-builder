"""The fact store: everything the candidate told us, and where each fact came from.

This is the heart of the no-invention rule. The Analyst (Path B) and the
Interviewer add `Fact` items; the Writer may only cite them by id; the
Fact-Checker compares each claim with the facts it cites.
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.config import JsonDict

FactType = Literal[
    "employer",
    "title",
    "date",
    "degree",
    "institution",
    "certification",
    "skill",
    "tool",
    "metric",
    "achievement",
    "language",
]

# What stands in the header line of a job or course: one value of each kind per entry.
HEADER_TYPES: tuple[FactType, ...] = ("title", "employer", "date", "degree", "institution")

# Swagger examples, named here because larger schemas reuse them in their own examples.
FACT_EXAMPLE: JsonDict = {
    "id": "f1",
    "type": "title",
    "value": "Data Analyst",
    "entry_id": "exp1",
    "source": "cv_section",
    "source_ref": "Experience",
    "quote": "Data Analyst, Northwind Retail, Mar 2021 - Present",
}
CONTACT_EXAMPLE: JsonDict = {
    "full_name": "Sana Example",
    "email": "sana@example.com",
    "phone": "+00 000 0000000",
    "location": "Lahore, Pakistan",
    "links": ["https://example.com/sana"],
}


class Fact(BaseModel):
    """One thing the candidate stated, with the proof of where they stated it.

    Attributes:
        id: Unique within a profile; claims cite it.
        type: What kind of fact this is.
        value: The fact itself, e.g. ``Data Analyst`` or ``Mar 2021 - Present``.
        entry_id: Groups the facts of one job or course (``exp1``, ``edu1``);
            None for facts that belong to no single entry, such as a skill.
        source: Read from the CV, given in the interview, or typed by the user at the
            profile review.
        source_ref: The CV section heading, the interview question id, or ``review``.
        quote: The candidate's exact words that support the fact.
    """

    model_config = ConfigDict(json_schema_extra={"examples": [FACT_EXAMPLE]})

    id: str = Field(min_length=1, description="Unique fact id, e.g. f1.")
    type: FactType = Field(description="Kind of fact.")
    value: str = Field(min_length=1, description="The fact, as the candidate stated it.")
    entry_id: str | None = Field(
        description="Job or course this fact belongs to, e.g. exp1 or edu1; null if none."
    )
    source: Literal["cv_section", "interview", "profile_review"] = Field(
        description="Where the fact came from."
    )
    source_ref: str = Field(description="CV section heading, interview question id, or review.")
    quote: str = Field(min_length=1, description="The candidate's exact words, copied verbatim.")


class ContactInfo(BaseModel):
    """Contact details, kept apart from facts so prompts can leave them out.

    The Writer does not need a phone number to write a bullet point, so personal
    details go straight from here to the rendered CV.
    """

    model_config = ConfigDict(json_schema_extra={"examples": [CONTACT_EXAMPLE]})

    full_name: str | None = Field(description="Full name; null if not given.")
    email: str | None = Field(description="Email address; null if not given.")
    phone: str | None = Field(description="Phone number; null if not given.")
    location: str | None = Field(description="City and country; null if not given.")
    links: list[str] = Field(description="Profile or portfolio links; empty if none.")


class CandidateProfile(BaseModel):
    """Everything known about the candidate; the only source the Writer may use."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"contact": CONTACT_EXAMPLE, "facts": [FACT_EXAMPLE]}]}
    )

    contact: ContactInfo
    facts: list[Fact]

    @model_validator(mode="after")
    def check_unique_fact_ids(self) -> Self:
        """Reject duplicate ids: a claim citing one could point at two facts.

        Returns:
            The validated profile.

        Raises:
            ValueError: If two facts share an id.
        """
        ids = [fact.id for fact in self.facts]
        duplicates = sorted({fact_id for fact_id in ids if ids.count(fact_id) > 1})
        if duplicates:
            raise ValueError(f"Duplicate fact ids: {', '.join(duplicates)}")
        return self

    def entry_ids(self) -> list[str]:
        """List the jobs, projects and courses in the order they were given.

        Returns:
            Each ``entry_id`` once.
        """
        return list(dict.fromkeys(fact.entry_id for fact in self.facts if fact.entry_id))

    def values(self, *types: FactType, entry_id: str | None = None) -> list[str]:
        """Collect fact values of the given types.

        Args:
            *types: The kinds of fact wanted.
            entry_id: The job or course they belong to; None for facts without one.

        Returns:
            The values in the order they were given.
        """
        return [f.value for f in self.facts if f.type in types and f.entry_id == entry_id]


def section_of(entry_id: str | None) -> Literal["summary", "experience", "projects", "education"]:
    """Tell which CV section an entry belongs to.

    Args:
        entry_id: ``exp1``, ``proj1``, ``edu1``, ... or None for a general statement.

    Returns:
        The section; anything with an unusual id is treated as experience.
    """
    if entry_id is None:
        return "summary"
    if entry_id.startswith("edu"):
        return "education"
    return "projects" if entry_id.startswith("proj") else "experience"


class ExtractedFact(BaseModel):
    """What the model reports for one fact: where it stands, not what the text says.

    There is no quote field. The model gives line numbers and code copies those
    lines, so a quote cannot be made up. Code also adds the id and the source.
    """

    type: FactType = Field(description="Kind of fact.")
    value: str = Field(
        description="The fact in the CV's own words; empty if it is the whole of the cited lines."
    )
    entry_id: str | None = Field(
        description="Job, course or project this belongs to, e.g. exp1, edu1, proj1; null if none."
    )
    section: str = Field(description="CV section heading; Header for text above the first one.")
    first_line: int = Field(description="Number of the line where the fact starts.")
    last_line: int = Field(description="Number of the line where it ends; often the same.")


class ExtractedCV(BaseModel):
    """The Analyst's raw reading of a CV, before code turns it into a profile."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "contact": CONTACT_EXAMPLE,
                    "facts": [
                        {
                            "type": "title",
                            "value": "Data Analyst",
                            "entry_id": "exp1",
                            "section": "Experience",
                            "first_line": 6,
                            "last_line": 6,
                        }
                    ],
                }
            ]
        }
    )

    contact: ContactInfo
    facts: list[ExtractedFact]
