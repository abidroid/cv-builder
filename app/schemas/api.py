"""Request and response bodies of the HTTP API (with Swagger examples)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

CheckStatus = Literal["ok", "error"]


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
