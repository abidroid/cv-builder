"""Every error, whatever its source, uses one shape and carries the request id.

Shape: ``{"error": {"code", "message", "request_id"}}``. Test-only routes are
added to the app here to trigger a validation error and an unhandled crash.
"""

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from app.exceptions import UpstreamUnavailableError
from app.observability import REQUEST_ID_HEADER


class EchoBody(BaseModel):
    """Body of the test-only echo route."""

    answer: str


@pytest.fixture
def app_with_test_routes(app: FastAPI) -> FastAPI:
    """Add routes that fail in known ways to the test app."""

    async def echo(body: EchoBody) -> dict[str, str]:
        return {"answer": body.answer}

    async def crash() -> None:
        raise RuntimeError("secret internal detail")

    async def upstream_down() -> None:
        raise UpstreamUnavailableError()

    app.add_api_route("/_test/echo", echo, methods=["POST"])
    app.add_api_route("/_test/crash", crash, methods=["GET"])
    app.add_api_route("/_test/upstream", upstream_down, methods=["GET"])
    return app


def assert_error_shape(response: httpx.Response, status: int, code: str) -> None:
    """Check status, code and that the body's request id matches the header."""
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "request_id"}
    assert body["error"]["code"] == code
    assert body["error"]["request_id"] == response.headers[REQUEST_ID_HEADER]


async def test_unknown_route_returns_404_in_error_shape(client: httpx.AsyncClient) -> None:
    response = await client.get("/no-such-route")

    assert_error_shape(response, 404, "not_found")


async def test_wrong_method_returns_405_in_error_shape(client: httpx.AsyncClient) -> None:
    response = await client.post("/health")

    assert_error_shape(response, 405, "method_not_allowed")


async def test_validation_error_returns_422_without_echoing_values(
    client: httpx.AsyncClient, app_with_test_routes: FastAPI
) -> None:
    response = await client.post("/_test/echo", json={"answer": 12345, "secret": "hunter2"})

    assert_error_shape(response, 422, "validation_error")
    assert "body.answer" in response.json()["error"]["message"]
    assert "12345" not in response.text
    assert "hunter2" not in response.text


async def test_domain_error_uses_its_declared_status(
    client: httpx.AsyncClient, app_with_test_routes: FastAPI
) -> None:
    response = await client.get("/_test/upstream")

    assert_error_shape(response, 503, "upstream_unavailable")


async def test_unhandled_error_returns_generic_500(
    client: httpx.AsyncClient, app_with_test_routes: FastAPI
) -> None:
    response = await client.get("/_test/crash")

    assert_error_shape(response, 500, "internal_error")
    assert "secret internal detail" not in response.text


async def test_safe_incoming_request_id_is_reused(client: httpx.AsyncClient) -> None:
    response = await client.get("/health", headers={REQUEST_ID_HEADER: "my-trace-123"})

    assert response.headers[REQUEST_ID_HEADER] == "my-trace-123"


async def test_unsafe_incoming_request_id_is_replaced(client: httpx.AsyncClient) -> None:
    # Spaces and symbols could forge or break log lines, so the id is replaced.
    response = await client.get("/health", headers={REQUEST_ID_HEADER: "x FAKE LOG LINE; drop"})

    new_id = response.headers[REQUEST_ID_HEADER]
    assert len(new_id) == 32  # a fresh uuid4 hex
    assert "FAKE" not in new_id
