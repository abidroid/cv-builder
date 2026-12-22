"""GET /health: 200 when the database answers, 503 in the error shape when not."""

import httpx

from tests.conftest import FakeSession


async def test_health_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "ok"}
    assert body["environment"] == "test"
    assert body["version"]


async def test_health_database_down_returns_503(
    client: httpx.AsyncClient, fake_session: FakeSession
) -> None:
    fake_session.fail = True

    response = await client.get("/health")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "upstream_unavailable"
    assert error["request_id"] == response.headers["X-Request-ID"]
    # The driver's message ("database down") must never reach the client.
    assert "database down" not in response.text
