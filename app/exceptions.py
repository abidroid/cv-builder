"""Domain exceptions raised by services and lower layers.

Services never import FastAPI's ``HTTPException``; they raise one of these and
the single handler in `app.main` turns it into the standard error body
``{"error": {"code", "message", "request_id"}}``. Each class declares its own
HTTP status, so the mapping lives next to the error, not inside the services.
Later phases add their own subclasses here (SessionNotFoundError, ...).
"""


class DomainError(Exception):
    """Base class for every expected, user-facing error.

    Attributes:
        status_code: HTTP status the API returns for this error.
        code: Stable machine-readable name the frontend can switch on.
        message: Human-readable explanation, safe to show to the user.
        headers: Extra response headers, e.g. ``WWW-Authenticate`` on 401.
    """

    status_code: int = 500
    code: str = "internal_error"
    default_message: str = "An unexpected error occurred."

    def __init__(self, message: str | None = None, headers: dict[str, str] | None = None) -> None:
        """Create the error with an optional custom message and headers.

        Args:
            message: Overrides the class's default message when given.
            headers: Extra headers to send with the error response.
        """
        self.message = message or self.default_message
        self.headers = headers
        super().__init__(self.message)


class UpstreamUnavailableError(DomainError):
    """An external service (Anthropic, OpenAI, Neon) still failed after retries."""

    status_code = 503
    code = "upstream_unavailable"
    default_message = "A required service is temporarily unavailable. Please try again."
