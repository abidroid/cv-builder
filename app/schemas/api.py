"""Request and response bodies of the HTTP API (with Swagger examples)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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
