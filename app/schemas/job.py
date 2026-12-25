"""What the job asks for: the Analyst's structured reading of a job description."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Requirement(BaseModel):
    """One thing the employer asks for.

    Attributes:
        id: Unique within the job profile; gaps and interview slots refer to it.
        text: The requirement in a few words, e.g. ``3+ years of SQL``.
        keywords: Terms an ATS would search for, e.g. ``["SQL"]``.
    """

    id: str = Field(min_length=1, description="Unique requirement id, e.g. r1.")
    text: str = Field(min_length=1, description="The requirement in a few words.")
    keywords: list[str] = Field(description="Terms an ATS would search for.")


class JobProfile(BaseModel):
    """A job description as structured data; produced first on both paths.

    Requirements are listed in the job description's order of importance,
    because the interview asks about the most important ones first.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "is_job_description": True,
                    "role": "Data Analyst",
                    "seniority": "mid",
                    "must_have": [{"id": "r1", "text": "3+ years of SQL", "keywords": ["SQL"]}],
                    "nice_to_have": [{"id": "r2", "text": "Power BI", "keywords": ["Power BI"]}],
                    "keywords": ["SQL", "Power BI", "dashboards"],
                }
            ]
        }
    )

    is_job_description: bool = Field(
        description="False if the text is not a job description (e.g. a recipe)."
    )
    role: str = Field(description="Job title advertised; empty if not a job description.")
    seniority: Literal["intern", "junior", "mid", "senior", "lead", "unspecified"] = Field(
        description="Level asked for; unspecified if the text does not say."
    )
    must_have: list[Requirement] = Field(description="Required, most important first.")
    nice_to_have: list[Requirement] = Field(description="Optional, most important first.")
    keywords: list[str] = Field(description="All important terms, for the ATS score.")

    def requirements(self) -> list[Requirement]:
        """List every requirement, must-haves first.

        Returns:
            Must-have and nice-to-have requirements in one list.
        """
        return [*self.must_have, *self.nice_to_have]

    @model_validator(mode="after")
    def check_unique_requirement_ids(self) -> Self:
        """Reject duplicate ids: gaps and interview slots refer to them.

        Returns:
            The validated job profile.

        Raises:
            ValueError: If two requirements share an id.
        """
        ids = [requirement.id for requirement in self.requirements()]
        if len(ids) != len(set(ids)):
            raise ValueError("Requirement ids must be unique across must_have and nice_to_have")
        return self
