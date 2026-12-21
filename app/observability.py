"""Logging and request ids (Langfuse tracing is added in Phase 5).

Every request gets an id: the caller's ``X-Request-ID`` if it looks safe,
otherwise a new random one. The id is returned in the ``X-Request-ID`` header
and in every error body, and is printed on every log line, so one user
complaint ("request 3f2a... failed") leads straight to the exact log lines.

Privacy: the per-request line holds method, path, status, latency and user id
only. Never log bodies, CV text, contact details, passwords or tokens.
"""

import logging
import re
import time
import uuid
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"
# Accept a caller's id only if it is short and plain, so it cannot inject fake
# log lines or huge strings into our logs.
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")

# The current request's id, for code that has no access to `request`
# (a ContextVar is per request even when many requests run concurrently).
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

logger = logging.getLogger("app.request")


class RequestIdFilter(logging.Filter):
    """Add ``record.request_id`` to every log record so the format can print it."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Attach the current request id unless the record already has one.

        Args:
            record: The log record being emitted.

        Returns:
            Always True: the filter only enriches records, it never drops them.
        """
        if not hasattr(record, "request_id"):
            record.request_id = request_id_var.get()
        return True


def setup_logging(level: str = "INFO") -> None:
    """Configure root logging with the request id in every line.

    Args:
        level: Log level name, e.g. ``"INFO"`` or ``"DEBUG"``.
    """
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s")
    )
    handler.addFilter(RequestIdFilter())
    # force=True replaces handlers from earlier calls (tests, reloads) instead
    # of stacking them, which would print every line twice.
    logging.basicConfig(level=level.upper(), handlers=[handler], force=True)
    # Our middleware writes the per-request line; uvicorn's access log would
    # duplicate it without the request id or latency.
    logging.getLogger("uvicorn.access").disabled = True


def new_request_id(incoming: str | None) -> str:
    """Reuse a safe incoming request id or create a new one.

    Args:
        incoming: Value of the caller's ``X-Request-ID`` header, if any.

    Returns:
        The id to use for this request.
    """
    if incoming and _SAFE_REQUEST_ID.match(incoming):
        return incoming
    return uuid.uuid4().hex


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Give each request an id, time it, and log one summary line."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Run the request with an id; log method, path, status, latency and user.

        Args:
            request: The incoming request.
            call_next: Passes the request on to the rest of the app.

        Returns:
            The app's response, with the ``X-Request-ID`` header added.
        """
        request_id = new_request_id(request.headers.get(REQUEST_ID_HEADER))
        # request.state is shared with the exception handlers, which need the
        # id to put it in the error body.
        request.state.request_id = request_id
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        # If the app raises, no response comes back; the 500 handler answers it.
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            latency_ms = (time.perf_counter() - start) * 1000
            # The auth dependency sets user_id (Phase 5); "-" when anonymous.
            user_id = getattr(request.state, "user_id", None) or "-"
            logger.info(
                "method=%s path=%s status=%d latency_ms=%.1f user_id=%s",
                request.method,
                request.url.path,
                status_code,
                latency_ms,
                user_id,
            )
            request_id_var.reset(token)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
