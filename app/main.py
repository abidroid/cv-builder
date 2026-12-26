"""FastAPI application factory: middleware, routers, exception handlers, lifespan.

Request flow: RequestIdMiddleware -> CORS -> router -> route -> service. Any
exception on the way is turned into ``{"error": {code, message, request_id}}``
by the handlers registered here, the only place that maps errors to statuses.
No business logic lives in this module.
"""

import logging
import time
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.db import SessionLocal, engine, open_checkpointer
from app.exceptions import DomainError, UpstreamUnavailableError
from app.graph import build_graph
from app.llm import haiku, sonnet
from app.observability import REQUEST_ID_HEADER, RequestIdMiddleware, setup_logging
from app.routes import auth, health
from app.schemas.api import ErrorDetail, ErrorResponse
from app.security import limiter
from app.services.activity_service import create_activity_recorder

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Run startup work once before serving and cleanup once at shutdown.

    The graph is built once and shared by all requests: it holds no session data,
    which lives in Neon under each session's thread_id.

    Args:
        app: The application being started.

    Yields:
        Control back to FastAPI while the app serves requests.
    """
    try:
        async with open_checkpointer(settings.database_url.get_secret_value()) as checkpointer:
            app.state.graph = build_graph(
                checkpointer, haiku, sonnet, create_activity_recorder(SessionLocal)
            )
            logger.info(
                "Startup complete (env=%s, version=%s)", settings.app_env, settings.app_version
            )
            yield
    finally:
        # Close pooled Neon connections cleanly instead of letting them be dropped.
        await engine.dispose()


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build a response in the API's single error shape.

    Args:
        request: The failed request; supplies the request id.
        status_code: HTTP status to return.
        code: Machine-readable error name.
        message: Human-readable explanation.
        headers: Extra headers, e.g. ``WWW-Authenticate``.

    Returns:
        A JSON response with the ``X-Request-ID`` header set.
    """
    request_id = getattr(request.state, "request_id", "-")
    body = ErrorResponse(error=ErrorDetail(code=code, message=message, request_id=request_id))
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(),
        headers={**(headers or {}), REQUEST_ID_HEADER: request_id},
    )


async def domain_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map any `DomainError` raised by a service to its declared status.

    Args:
        request: The failed request.
        exc: The raised exception (always a `DomainError`, given how it is registered).

    Returns:
        The standard error response.
    """
    # Starlette types handlers as taking any Exception; this narrows the type.
    assert isinstance(exc, DomainError)
    return error_response(request, exc.status_code, exc.code, exc.message, exc.headers)


async def http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Give framework errors (unknown route 404, wrong method 405) our shape.

    Args:
        request: The failed request.
        exc: A Starlette `HTTPException`.

    Returns:
        The standard error response, e.g. code ``not_found``.
    """
    assert isinstance(exc, StarletteHTTPException)
    phrase = HTTPStatus(exc.status_code).phrase
    code = phrase.lower().replace(" ", "_").replace("-", "_")
    message = exc.detail if isinstance(exc.detail, str) else phrase
    return error_response(request, exc.status_code, code, message, exc.headers)


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Turn request validation failures into a 422 in our shape.

    Only field locations and messages are reported, never the submitted
    values, which could be passwords or CV text.

    Args:
        request: The failed request.
        exc: FastAPI's `RequestValidationError`.

    Returns:
        A 422 error response such as ``"body.answer: Field required"``.
    """
    assert isinstance(exc, RequestValidationError)
    problems = [
        f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}" for err in exc.errors()
    ]
    return error_response(request, 422, "validation_error", "; ".join(problems[:5]))


async def rate_limit_handler(request: Request, exc: Exception) -> JSONResponse:
    """Answer 429 and say when to try again.

    Args:
        request: The refused request; slowapi left the limit it broke on it.
        exc: slowapi's `RateLimitExceeded`.

    Returns:
        The standard error response with a ``Retry-After`` header.
    """
    assert isinstance(exc, RateLimitExceeded)
    limit, keys = request.state.view_rate_limit
    reset_at = limiter.limiter.get_window_stats(limit, *keys)[0]
    seconds = max(1, int(reset_at - time.time()) + 1)
    message = f"Too many requests. Try again in {seconds} seconds."
    headers = {"Retry-After": str(seconds)}
    return error_response(request, 429, "rate_limit_exceeded", message, headers)


async def database_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Turn a database connection lost in the middle of a request into a 503.

    `connected_session` already retries opening the connection; this catches a
    failure later on (Neon suspended, network dropped). That is not the
    client's fault and may work again shortly, so 503 rather than 500.

    Args:
        request: The failed request.
        exc: SQLAlchemy's `OperationalError` or `InterfaceError`.

    Returns:
        The standard 503 error response.
    """
    # Type only: driver messages can contain the database host.
    logger.warning("Database unavailable during the request (%s)", type(exc).__name__)
    error = UpstreamUnavailableError()
    return error_response(request, error.status_code, error.code, error.message)


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch anything unexpected: log the full trace, return a generic 500.

    Args:
        request: The failed request.
        exc: Any exception no other handler caught.

    Returns:
        A 500 error response that reveals no internal details.
    """
    logger.error("Unhandled error", exc_info=exc)
    return error_response(request, 500, "internal_error", "An unexpected error occurred.")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns:
        The configured app. Tests call this to get a fresh instance.
    """
    setup_logging(settings.log_level)
    app = FastAPI(
        title="AI CV Builder & Optimizer",
        version=settings.app_version,
        description=(
            "Builds a CV from an interview (Path A) or tailors an existing CV to a job "
            "description (Path B), without inventing a single fact.\n\n"
            'Every error returns `{"error": {"code", "message", "request_id"}}`.'
        ),
        lifespan=lifespan,
    )
    # The Next.js frontend runs on another origin, so the browser needs CORS.
    # Auth uses bearer tokens, not cookies, so credentials are not needed.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    # Added last, so it is the outermost layer and also times CORS preflights.
    app.add_middleware(RequestIdMiddleware)

    app.state.limiter = limiter  # slowapi looks for it here
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)
    app.add_exception_handler(OperationalError, database_error_handler)
    app.add_exception_handler(InterfaceError, database_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    app.include_router(health.router)
    app.include_router(auth.router)
    return app


app = create_app()
