"""Logging, request ids and Langfuse tracing.

Every request gets an id: the caller's ``X-Request-ID`` if it looks safe,
otherwise a new random one. The id is returned in the ``X-Request-ID`` header
and in every error body, and is printed on every log line, so one user
complaint ("request 3f2a... failed") leads straight to the exact log lines.

Tracing: one CV session is one trace in Langfuse, with a span per graph node and
the model calls (tokens, cost, time) inside. Without keys it is simply off.

Privacy: the per-request line holds method, path, status, latency and user id
only. CV text can also hide in error messages (a failed validation quotes its
input), so our logs and traces keep the type of an error, never its message.
"""

import logging
import os
import re
import time
import traceback
import uuid
from contextvars import ContextVar
from types import TracebackType
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langfuse import Langfuse, is_langfuse_span
from langfuse.langchain import CallbackHandler
from langfuse.types import MaskOtelSpansParams, MaskOtelSpansResult, OtelSpanPatch
from opentelemetry.sdk.trace.export import SpanExporter
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings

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


class PrivateFormatter(logging.Formatter):
    """Print where an error happened, but not its message."""

    def formatException(  # noqa: N802  # name given by the logging module
        self,
        ei: tuple[type[BaseException], BaseException, TracebackType | None]
        | tuple[None, None, None],
    ) -> str:
        """Describe an exception by its code lines and type only.

        Args:
            ei: Type, value and traceback, as the logging module passes them.

        Returns:
            The traceback without the message, which can quote a CV.
        """
        lines = traceback.format_tb(ei[2])
        name = ei[0].__name__ if ei[0] else "Unknown error"
        return "".join([*lines, f"{name} (message hidden: it can contain personal data)"])


def setup_logging(level: str = "INFO") -> None:
    """Configure root logging with the request id in every line.

    Args:
        level: Log level name, e.g. ``"INFO"`` or ``"DEBUG"``.
    """
    handler = logging.StreamHandler()
    handler.setFormatter(
        PrivateFormatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s")
    )
    handler.addFilter(RequestIdFilter())
    # force=True replaces handlers from earlier calls (tests, reloads) instead
    # of stacking them, which would print every line twice.
    logging.basicConfig(level=level.upper(), handlers=[handler], force=True)
    # Our middleware writes the per-request line; uvicorn's access log would
    # duplicate it without the request id or latency.
    logging.getLogger("uvicorn.access").disabled = True
    # Uvicorn prints crashes with its own handler, message included. Without that
    # handler its lines go through ours.
    logging.getLogger("uvicorn").handlers.clear()
    logging.getLogger("uvicorn").propagate = True
    # httpx logs every address it opens, including links that users paste.
    # The Anthropic library uses httpx2, which only repeats our activity log.
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)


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


# --- Tracing --------------------------------------------------------------------

_MASKED = "[masked]"
_ERROR_MESSAGE = "langfuse.observation.status_message"
_langfuse: Langfuse | None = None


def _mask_content(*, data: Any, **_: Any) -> str:
    """Replace any input, output or metadata of a span, whatever it is."""
    return _MASKED


def _mask_errors(*, params: MaskOtelSpansParams) -> MaskOtelSpansResult:
    """Remove error messages, which `_mask_content` never sees.

    Args:
        params: The spans about to be sent.

    Returns:
        One change per span that has a message. If this function fails, Langfuse
        sends nothing at all, which is the safe side.
    """
    patch = OtelSpanPatch(set_attributes={_ERROR_MESSAGE: _MASKED})
    return MaskOtelSpansResult(
        span_patches={
            key: patch for key, span in params.spans.items() if _ERROR_MESSAGE in span.attributes
        }
    )


def setup_tracing(exporter: SpanExporter | None = None, environment: str | None = None) -> None:
    """Connect to Langfuse if both keys are set; otherwise tracing stays off.

    Args:
        exporter: Tests collect the spans here instead of sending them.
        environment: Label in Langfuse, default ``APP_ENV``. The evaluation uses its
            own, so its runs do not mix with those of real users.
    """
    global _langfuse
    if settings.langfuse_public_key is None or settings.langfuse_secret_key is None:
        logger.info("Tracing is off: no Langfuse keys")
        return
    # Langfuse uploads images (scanned CV pages!) before it masks anything.
    os.environ["LANGFUSE_MEDIA_UPLOAD_ENABLED"] = "false"
    _langfuse = Langfuse(
        public_key=settings.langfuse_public_key.get_secret_value(),
        secret_key=settings.langfuse_secret_key.get_secret_value(),
        base_url=settings.langfuse_host,
        environment=environment or settings.app_env,
        mask=_mask_content,
        mask_otel_spans=_mask_errors,
        # The Anthropic library makes spans of its own. Sent as well, they would
        # count every call twice.
        should_export_span=is_langfuse_span,
        span_exporter=exporter,
    )


def trace_config(session_id: uuid.UUID, path: Literal["A", "B"]) -> RunnableConfig:
    """Tell LangGraph which saved interview to use and where to report its steps.

    Args:
        session_id: The CV session. Start, every answer and the generation are
            separate runs; the same id puts them all into one trace.
        path: Becomes a tag, so both paths can be compared.

    Returns:
        The config for one run of the graph.
    """
    config: RunnableConfig = {"configurable": {"thread_id": str(session_id)}}
    if _langfuse is None:
        return config
    trace_id = Langfuse.create_trace_id(seed=str(session_id))
    config["callbacks"] = [CallbackHandler(trace_context={"trace_id": trace_id})]
    config["metadata"] = {
        "langfuse_session_id": str(session_id),
        "langfuse_trace_name": "cv session",
        "langfuse_tags": [f"path-{path}"],
    }
    return config


def shutdown_tracing() -> None:
    """Send the spans that are still waiting, then disconnect."""
    global _langfuse
    if _langfuse is not None:
        _langfuse.shutdown()
        _langfuse = None
