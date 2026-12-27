"""Request and response bodies of the HTTP API (with Swagger examples)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.schemas.checks import FactCheckReport, RejectedClaim
from app.schemas.cv import Claim, CVDocument
from app.schemas.gap import GapReport
from app.schemas.interview import Exchange, Question
from app.schemas.job import JobProfile
from app.schemas.letter import CoverLetter
from app.schemas.profile import (
    CONTACT_EXAMPLE,
    FACT_EXAMPLE,
    CandidateProfile,
    ContactInfo,
    FactType,
)
from app.schemas.results import AtsReport, Change

CheckStatus = Literal["ok", "error"]
SessionStage = Literal["analysing", "interviewing", "review", "generating", "done", "failed"]
TemplateName = Literal["classic", "modern"]
LetterStatus = Literal["writing", "done", "failed"]

_SESSION_ID = "3f2a9c1e-5b7d-4e0f-8a6b-2c4d1e3f5a7b"


class ErrorDetail(BaseModel):
    """The inside of every error response.

    Attributes:
        code: Stable machine-readable name, e.g. ``session_not_found``.
        message: Human-readable explanation, safe to show to the user.
        request_id: Id of the failed request; quote it when reporting a problem.
    """

    code: str = Field(description="Stable machine-readable error name.")
    message: str = Field(description="Human-readable explanation.")
    request_id: str = Field(description="Request id, also in the X-Request-ID header.")


class ErrorResponse(BaseModel):
    """The one error shape used by every endpoint, for every status code."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "error": {
                        "code": "upstream_unavailable",
                        "message": "A required service is temporarily unavailable. "
                        "Please try again.",
                        "request_id": "3f2a9c1e5b7d4e0f8a6b2c4d1e3f5a7b",
                    }
                }
            ]
        }
    )

    error: ErrorDetail


# Status -> (description, example code, example message) for Swagger.
_ERRORS = {
    400: (
        "The input cannot be used.",
        "not_a_job_description",
        "This text does not look like a job description. Please paste a job posting.",
    ),
    401: ("Not logged in.", "invalid_credentials", "Please log in first."),
    404: ("Not found, or not yours.", "session_not_found", "This session does not exist."),
    409: (
        "Not possible in the current state.",
        "invalid_stage",
        "The interview is not finished yet.",
    ),
    413: ("The file is too large.", "file_too_large", "The file is larger than 5 MB."),
    415: (
        "This file type is not supported.",
        "unsupported_file_type",
        "Unsupported file type. Please upload a PDF, DOCX, TXT or MD file.",
    ),
    422: ("The request is not valid.", "validation_error", "body.text: Field required"),
    429: ("Too many requests.", "rate_limit_exceeded", "Too many requests. Try again in 60 s."),
    503: (
        "The AI service or the database is unavailable.",
        "upstream_unavailable",
        "A required service is temporarily unavailable. Please try again.",
    ),
}


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Describe a route's errors for Swagger, each with an example.

    Args:
        *statuses: The error codes the route can return.

    Returns:
        The value for FastAPI's ``responses=``.
    """
    documented: dict[int | str, dict[str, Any]] = {}
    for status in statuses:
        description, code, message = _ERRORS[status]
        example = {"error": {"code": code, "message": message, "request_id": "3f2a9c1e5b7d4e0f"}}
        documented[status] = {
            "model": ErrorResponse,
            "description": description,
            "content": {"application/json": {"example": example}},
        }
    return documented


class SignupRequest(BaseModel):
    """Body of ``POST /auth/signup``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "email": "sana@example.com",
                    "full_name": "Sana Example",
                    "password": "a-long-password",
                }
            ]
        }
    )

    email: EmailStr = Field(max_length=320)
    full_name: str = Field(min_length=1, max_length=200)
    # The upper limit stops somebody from keeping argon2 busy with a huge password.
    password: SecretStr = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    """An account as the API shows it: never any password data."""

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "3f2a9c1e-5b7d-4e0f-8a6b-2c4d1e3f5a7b",
                    "email": "sana@example.com",
                    "full_name": "Sana Example",
                    "created_at": "2026-12-28T10:00:00Z",
                }
            ]
        },
    )

    id: uuid.UUID
    email: str
    full_name: str
    created_at: datetime


class TokenResponse(BaseModel):
    """Body of a successful login, as the OAuth2 standard defines it."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"access_token": "header.payload.signature", "token_type": "bearer"}]
        }
    )

    access_token: str
    token_type: Literal["bearer"] = "bearer"


class HealthChecks(BaseModel):
    """Result per dependency.

    Attributes:
        database: Whether Neon answered ``SELECT 1`` in time.
    """

    database: CheckStatus


class HealthResponse(BaseModel):
    """Body of ``GET /health``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "status": "ok",
                    "version": "0.1.0",
                    "environment": "production",
                    "checks": {"database": "ok"},
                }
            ]
        }
    )

    status: CheckStatus = Field(description="``ok`` only if every check is ok.")
    version: str = Field(description="Deployed app version.")
    environment: str = Field(description="development, test or production.")
    checks: HealthChecks


class AnswerRequest(BaseModel):
    """Body of ``POST /sessions/{id}/answers``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "question_id": "q1",
                    "text": "I am a data analyst at Northwind Retail since March 2021.",
                }
            ]
        }
    )

    question_id: str = Field(
        description="Id of the question being answered. Stops a double click from answering "
        "the next question as well."
    )
    text: str = Field(description='The answer, or "skip" to move on.')


class FactEdit(BaseModel):
    """One fact as the user wants it. Source and quote are set by the server."""

    id: str | None = Field(default=None, description="Id of an existing fact; leave out if new.")
    type: FactType
    value: str = Field(min_length=1, max_length=2_000)
    entry_id: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z_]{1,20}\d{0,3}$",
        description="Job (exp1), course (edu1) or project (proj1) it belongs to.",
    )


class ProfileUpdate(BaseModel):
    """Body of ``PUT /sessions/{id}/profile``: the complete profile after editing.

    A fact that is missing from the list is deleted.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "contact": CONTACT_EXAMPLE,
                    "facts": [
                        {
                            "id": "f1",
                            "type": "title",
                            "value": "Senior Data Analyst",
                            "entry_id": "exp1",
                        },
                        {"type": "tool", "value": "Tableau"},
                    ],
                }
            ]
        }
    )

    contact: ContactInfo
    facts: list[FactEdit]


class GenerateRequest(BaseModel):
    """Body of ``POST /sessions/{id}/generate``."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"template": "classic"}]})

    template: TemplateName = Field(
        default="classic", description="Look of the files; each download can choose another."
    )


class GenerateResponse(BaseModel):
    """Answer to ``POST /sessions/{id}/generate``: accepted, not finished."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"id": _SESSION_ID, "stage": "generating"}]}
    )

    id: uuid.UUID
    stage: SessionStage


class LetterStartedResponse(BaseModel):
    """Answer to ``POST /sessions/{id}/cover-letter``: accepted, not finished."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"id": _SESSION_ID, "letter_status": "writing"}]}
    )

    id: uuid.UUID
    letter_status: LetterStatus


class LetterResponse(BaseModel):
    """The cover letter with the proof for each sentence."""

    status: LetterStatus
    document: CoverLetter | None = Field(description="The letter; only when done.")
    fact_check: FactCheckReport | None = Field(description="Last verdict on every sentence.")
    rejected_claims: list[RejectedClaim] = Field(description="Sentences that were stopped.")


class ActivityResponse(BaseModel):
    """One line of the Agent Activity panel."""

    model_config = ConfigDict(from_attributes=True)

    seq: int = Field(description="Sort by this; numbers can have gaps.")
    agent: str
    step: str
    decision: str
    verdicts: list[dict[str, str]] | None
    model: str | None
    prompt_version: str | None
    tokens_in: int
    tokens_out: int
    latency_ms: float
    created_at: datetime


class SessionSummary(BaseModel):
    """One line of the list of sessions."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": _SESSION_ID,
                    "path": "B",
                    "stage": "done",
                    "role": "Data Analyst",
                    "fit": "partial",
                    "ats_before": 52.0,
                    "ats_after": 81.0,
                    "created_at": "2026-12-28T10:00:00Z",
                    "expires_at": "2027-01-04T10:00:00Z",
                }
            ]
        }
    )

    id: uuid.UUID
    path: Literal["A", "B"]
    stage: SessionStage
    role: str = Field(description="The advertised job title.")
    fit: Literal["strong", "partial", "weak"] | None = Field(description="Path B only.")
    ats_before: float | None
    ats_after: float | None
    created_at: datetime
    expires_at: datetime = Field(description="The session is deleted at this time.")


class SessionResponse(BaseModel):
    """Everything about one session. Which parts are filled depends on ``stage``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": _SESSION_ID,
                    "path": "A",
                    "stage": "interviewing",
                    "created_at": "2026-12-28T10:00:00Z",
                    "expires_at": "2027-01-04T10:00:00Z",
                    "removed_lines": [],
                    "unreadable_pages": [],
                    "job": {
                        "is_job_description": True,
                        "role": "Data Analyst",
                        "seniority": "mid",
                        "must_have": [{"id": "r1", "text": "Power BI", "keywords": ["Power BI"]}],
                        "nice_to_have": [],
                        "keywords": ["Power BI"],
                    },
                    "gap_report": None,
                    "question": {
                        "id": "q2",
                        "slot_id": "s2",
                        "text": "What did you do before that?",
                        "kind": "opening",
                        "notice": "",
                    },
                    "questions_asked": 2,
                    "max_questions": 12,
                    "history": [],
                    "profile": {"contact": CONTACT_EXAMPLE, "facts": [FACT_EXAMPLE]},
                    "original_cv": None,
                    "ats_before": None,
                    "cv": None,
                    "claims": [],
                    "ats_after": None,
                    "change_log": [],
                    "fact_check": None,
                    "rejected_claims": [],
                    "letter": None,
                    "activity": [
                        {
                            "seq": 1,
                            "agent": "Analyst",
                            "step": "job analysis",
                            "decision": "1 must-have and 0 nice-to-have requirements",
                            "verdicts": None,
                            "model": "claude-haiku-5-5",
                            "prompt_version": "analyst_job.v1",
                            "tokens_in": 1500,
                            "tokens_out": 300,
                            "latency_ms": 2100.0,
                            "created_at": "2026-12-28T10:00:03Z",
                        }
                    ],
                }
            ]
        }
    )

    id: uuid.UUID
    path: Literal["A", "B"]
    stage: SessionStage = Field(description="Decides which screen the frontend shows.")
    created_at: datetime
    expires_at: datetime = Field(description="The session is deleted at this time.")
    removed_lines: list[str] = Field(
        description="Instructions to an AI that were cut out of the documents."
    )
    unreadable_pages: list[int] = Field(description="Scanned CV pages that could not be read.")
    job: JobProfile | None
    gap_report: GapReport | None = Field(description="Path B: matched, missing, transferable.")
    question: Question | None = Field(description="The open question; null if none.")
    questions_asked: int
    max_questions: int
    history: list[Exchange] = Field(description="The chat so far, without the open question.")
    profile: CandidateProfile | None = Field(description="All facts, each with its source.")
    original_cv: CVDocument | None = Field(description="Path B: the uploaded CV.")
    ats_before: AtsReport | None = Field(description="Path B: score of the uploaded CV.")
    cv: CVDocument | None = Field(description="The finished CV; only when done.")
    claims: list[Claim] = Field(
        description="Every line of the finished CV with the ids of the facts that prove it."
    )
    ats_after: AtsReport | None
    change_log: list[Change] = Field(description="Path B: what changed and why.")
    fact_check: FactCheckReport | None = Field(description="Last verdict on every claim.")
    rejected_claims: list[RejectedClaim] = Field(description="What the Fact-Checker stopped.")
    letter: LetterResponse | None = Field(description="Null until a cover letter is asked for.")
    activity: list[ActivityResponse]
