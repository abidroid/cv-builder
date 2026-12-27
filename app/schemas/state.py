"""The shared state passed through every graph node and saved after each one."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.checks import FactCheckReport, RejectedClaim
from app.schemas.cv import CVDocument, CVDraft
from app.schemas.gap import GapReport
from app.schemas.interview import Exchange, Question, Slot
from app.schemas.job import JobProfile
from app.schemas.letter import LetterWork
from app.schemas.profile import CandidateProfile
from app.schemas.results import AtsReport, Change


class CVState(BaseModel):
    """Everything one session knows so far, like a folder passed desk to desk.

    Fields start empty and are filled as the steps run. Uploaded files are not
    kept here, only their text: the state is written to the database after
    every step, and we promise not to store uploads.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "session_id": "3f2a9c1e-5b7d-4e0f-8a6b-2c4d1e3f5a7b",
                    "path": "A",
                    "jd_text": "We are hiring a Data Analyst with SQL...",
                }
            ]
        }
    )

    session_id: str
    path: Literal["A", "B"] = Field(description="A: build from scratch. B: optimise a CV.")
    jd_text: str
    cv_text: str | None = Field(default=None, description="Path B only.")

    removed_lines: list[str] = Field(
        default=[], description="Instructions to an AI that were cut out of the documents."
    )

    unreadable_pages: list[int] = Field(
        default=[], description="Scanned CV pages that could not be read."
    )

    # Analyse
    job: JobProfile | None = None
    profile: CandidateProfile | None = None
    gap_report: GapReport | None = None
    original_profile: CandidateProfile | None = Field(
        default=None, description="Path B: the facts as parsed, before interview and edits."
    )

    # Gather (the counters enforce the loop limits in config)
    slots: list[Slot] = []
    current_question: Question | None = Field(
        default=None, description="Waiting for an answer; null before and after the interview."
    )
    last_answer: str = Field(default="", description="The answer being read now.")
    history: list[Exchange] = []
    questions_asked: int = 0
    offtopic_in_a_row: int = 0

    # Write and verify
    draft: CVDraft | None = None
    fact_check: FactCheckReport | None = None
    rewrites: int = 0
    rejected: list[RejectedClaim] = Field(default=[], description="Every claim that failed.")

    # Results
    original_document: CVDocument | None = Field(default=None, description="Path B only.")
    document: CVDocument | None = None
    ats_before: AtsReport | None = Field(default=None, description="Path B only.")
    ats_after: AtsReport | None = None
    change_log: list[Change] = Field(default=[], description="Path B only.")
    letter: LetterWork | None = Field(
        default=None, description="Null until the user asks for a cover letter."
    )


# The types a saved state may contain. A checkpoint names the class to rebuild, so
# only these are allowed: a tampered row cannot make us load anything else.
# A new type in `CVState` must be added here.
CHECKPOINTED_TYPES: list[type[BaseModel]] = [
    JobProfile,
    CandidateProfile,
    GapReport,
    Slot,
    Question,
    Exchange,
    CVDraft,
    FactCheckReport,
    RejectedClaim,
    CVDocument,
    AtsReport,
    Change,
    LetterWork,
]
