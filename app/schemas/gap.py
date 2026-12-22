"""Path B: how the CV compares with the job, and how honest a match it is."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class GapItem(BaseModel):
    """The comparison result for one job requirement.

    Attributes:
        requirement_id: The `Requirement` this is about.
        status: ``matched`` (the CV shows it), ``transferable`` (related
            experience only) or ``missing``.
        fact_ids: Facts that support a match or a transferable link.
        plausible: Whether the candidate may well have it but left it out; the
            Interviewer only asks about plausible gaps.
        reason: One sentence explaining the decision.
    """

    requirement_id: str = Field(description="Id of the job requirement.")
    status: Literal["matched", "transferable", "missing"]
    fact_ids: list[str] = Field(description="Supporting fact ids; empty when missing.")
    plausible: bool = Field(description="Worth asking the candidate about.")
    reason: str = Field(description="One sentence explaining the decision.")


class FitAssessment(BaseModel):
    """An honest overall verdict, shown to the user even when it is weak."""

    fit: Literal["strong", "partial", "weak"]
    reason: str = Field(description="One or two plain sentences for the user.")


class GapReport(BaseModel):
    """The Analyst's gap analysis: one item per requirement."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "items": [
                        {
                            "requirement_id": "r1",
                            "status": "matched",
                            "fact_ids": ["f4"],
                            "plausible": False,
                            "reason": "The CV lists SQL under Skills.",
                        },
                        {
                            "requirement_id": "r2",
                            "status": "missing",
                            "fact_ids": [],
                            "plausible": True,
                            "reason": "Built dashboards, but the CV names no tool.",
                        },
                    ],
                    "assessment": {
                        "fit": "partial",
                        "reason": "SQL is covered; Power BI is not mentioned.",
                    },
                }
            ]
        }
    )

    items: list[GapItem]
    assessment: FitAssessment
