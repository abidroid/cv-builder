"""Swagger: every route is described, has its error codes and examples."""

from app.main import create_app

SPEC = create_app().openapi()
OPERATIONS = {
    f"{method.upper()} {path}": operation
    for path, methods in SPEC["paths"].items()
    for method, operation in methods.items()
}
PUBLIC = {"GET /health", "POST /auth/signup", "POST /auth/login"}


def _resolve(schema: dict) -> dict:
    """Follow a reference to a named schema."""
    name = schema.get("$ref", "").rpartition("/")[2]
    return SPEC["components"]["schemas"][name] if name else schema


def test_all_planned_routes_exist() -> None:
    session = "/sessions/{session_id}"
    assert set(OPERATIONS) == PUBLIC | {
        "GET /auth/me",
        "DELETE /me",
        "POST /sessions",
        "GET /sessions",
        f"GET {session}",
        f"POST {session}/answers",
        f"PUT {session}/profile",
        f"POST {session}/generate",
        f"GET {session}/cv.pdf",
        f"GET {session}/cv.docx",
        f"POST {session}/cover-letter",
        f"GET {session}/cover-letter.pdf",
        f"GET {session}/cover-letter.docx",
        f"DELETE {session}",
    }


def test_every_route_is_documented_with_examples() -> None:
    for name, operation in OPERATIONS.items():
        assert operation["summary"] and operation["description"] and operation["tags"], name
        assert "503" in operation["responses"], name
        assert ("401" in operation["responses"]) or name in PUBLIC, name
        assert bool(operation.get("security")) == (name not in PUBLIC), name
        for status, response in operation["responses"].items():
            for content in response.get("content", {}).values():
                schema = _resolve(content.get("schema", {}))
                schema = _resolve(schema.get("items", schema))
                assert "example" in content or "examples" in schema, f"{name} {status}"
        body = operation.get("requestBody", {}).get("content", {}).get("application/json")
        assert body is None or "examples" in _resolve(body["schema"]), name


def test_errors_use_our_shape_not_the_default_one() -> None:
    assert "HTTPValidationError" not in SPEC["components"]["schemas"]
