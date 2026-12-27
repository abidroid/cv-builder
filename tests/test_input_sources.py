"""Every way to hand in a job posting or a CV, over HTTP (bonus B5).

The parsers have unit tests of their own. Here we prove that each source reaches the
agents: the scripted models record the text they were given.
"""

import io
from collections.abc import Awaitable, Callable
from pathlib import Path

import docx
import httpx
import pytest

from app.graph import Pipeline
from app.llm import FakeLLM
from app.parsing import jd_source
from app.rendering.cv_document import build_document
from app.rendering.pdf import render_pdf
from app.schemas.profile import CandidateProfile, ExtractedCV
from tests.builders import JD, NO_CONTACT, claim, make_draft, make_gaps, make_job, make_plan
from tests.test_graph_routing import HaikuBySchema

UseModels = Callable[[FakeLLM, FakeLLM], Pipeline]
MakeUser = Callable[[str], Awaitable[dict[str, str]]]

FILES = Path(__file__).parents[1] / "evals" / "cases" / "path_b" / "files"
POSTING = f"{JD} You will present monthly results to the store managers."


def posting_as_docx() -> bytes:
    """Write the job posting as a Word file."""
    word, buffer = docx.Document(), io.BytesIO()
    word.add_paragraph(POSTING)
    word.save(buffer)
    return buffer.getvalue()


def posting_as_pdf() -> bytes:
    """Write the job posting as a PDF, with our own renderer."""
    draft = make_draft(summary=[claim("c1", POSTING, "f1")])
    empty = CandidateProfile(contact=NO_CONTACT, facts=[])
    return render_pdf(build_document(empty, draft))


@pytest.mark.parametrize(
    ("name", "make_file"), [("job.pdf", posting_as_pdf), ("job.docx", posting_as_docx)]
)
async def test_job_posting_as_a_file(
    name: str,
    make_file: Callable[[], bytes],
    api: httpx.AsyncClient,
    use_models: UseModels,
    make_user: MakeUser,
) -> None:
    ada = await make_user("ada@example.com")
    haiku = FakeLLM(make_job())
    use_models(haiku, FakeLLM(make_plan("s4")))

    started = await api.post(
        "/sessions", headers=ada, data={"path": "A"}, files={"jd_file": (name, make_file())}
    )

    assert started.status_code == 201
    assert started.json()["stage"] == "interviewing"
    assert "monthly results" in " ".join(str(haiku.received).split())


async def test_job_posting_as_a_link(
    api: httpx.AsyncClient,
    use_models: UseModels,
    make_user: MakeUser,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def public(url: httpx.URL) -> None:
        """Skip the DNS check, which has its own tests."""

    html = f"<html><body><nav>Login</nav><article><p>{POSTING}</p></article></body></html>"
    site = httpx.MockTransport(lambda request: httpx.Response(200, html=html))
    monkeypatch.setattr(jd_source, "_check_public", public)
    monkeypatch.setattr(jd_source.httpx, "AsyncHTTPTransport", lambda **_: site)
    ada = await make_user("ada@example.com")
    haiku = FakeLLM(make_job())
    use_models(haiku, FakeLLM(make_plan("s4")))

    link = {"path": "A", "jd_url": "https://jobs.example.com/1"}
    started = await api.post("/sessions", headers=ada, data=link)

    assert started.status_code == 201
    assert "monthly results" in str(haiku.received)
    assert "Login" not in str(haiku.received)


@pytest.mark.parametrize(
    ("name", "data", "expected"),
    [
        ("cv.txt", b"Sana Example\nSkills\nExcel and Power BI", "Excel and Power BI"),
        ("cv.md", b"# Sana Example\n\n## Skills\n\n- Excel and Power BI", "Excel and Power BI"),
        ("Profile.pdf", (FILES / "linkedin_export.pdf").read_bytes(), "Juniper Media"),
    ],
    ids=["txt", "markdown", "linkedin-export"],
)
async def test_cv_as_text_markdown_or_linkedin_export(
    name: str,
    data: bytes,
    expected: str,
    api: httpx.AsyncClient,
    use_models: UseModels,
    make_user: MakeUser,
) -> None:
    ada = await make_user("ada@example.com")
    parsed = ExtractedCV(contact=NO_CONTACT, facts=[])
    haiku = HaikuBySchema(make_job(), parsed, make_gaps("r1"))
    use_models(haiku, FakeLLM(make_plan("s1")))

    started = await api.post(
        "/sessions",
        headers=ada,
        data={"path": "B", "jd_text": JD},
        files={"cv_file": (name, data)},
    )

    assert started.status_code == 201, started.text
    assert expected in str(haiku.received)
