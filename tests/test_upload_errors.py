"""Parsing errors reach the client with the right status and error shape.

A test-only route, so this also runs without a database (CI). The real route is
tested in ``test_sessions_path_b.py``.
"""

from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, UploadFile

from app.config import settings
from app.llm import FakeLLM
from app.parsing.extract import extract_text
from app.schemas.documents import PageTranscription

SCANNED = Path(__file__).parents[1] / "evals" / "cases" / "path_b" / "files" / "scanned.pdf"


@pytest.fixture
def upload_app(app: FastAPI) -> FastAPI:
    """Add an upload route whose vision model cannot read anything."""

    async def upload(file: UploadFile) -> dict[str, str]:
        llm = FakeLLM(PageTranscription(readable=False, text=""))
        document = await extract_text(file.filename or "", await file.read(), llm)
        return {"text": document.text}

    app.add_api_route("/_test/upload", upload, methods=["POST"])
    return app


@pytest.mark.parametrize(
    ("filename", "data", "status", "code"),
    [
        ("cv.exe", b"MZ", 415, "unsupported_file_type"),
        ("cv.txt", b"a" * (settings.max_upload_mb * 1024 * 1024 + 1), 413, "file_too_large"),
        ("scanned.pdf", SCANNED.read_bytes(), 400, "no_readable_text"),
    ],
    ids=["wrong-type", "too-large", "unreadable-scan"],
)
async def test_upload_errors(
    client: httpx.AsyncClient,
    upload_app: FastAPI,
    filename: str,
    data: bytes,
    status: int,
    code: str,
) -> None:
    response = await client.post("/_test/upload", files={"file": (filename, data)})

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
