"""Job descriptions from text, files and links; no test touches the network."""

import socket
from collections.abc import Callable
from pathlib import Path

import anyio
import httpx
import pytest

from app.config import settings
from app.exceptions import JobUrlError, NoReadableTextError
from app.llm import FakeLLM
from app.parsing.jd_source import jd_from_file, jd_from_text, jd_from_url

PLAIN_PDF = Path(__file__).parents[2] / "evals" / "cases" / "path_b" / "files" / "plain.pdf"
POSTING = """<html><body><nav>Home Careers Login</nav><article><h1>Data Analyst</h1>
<p>We are looking for a data analyst with at least three years of SQL experience to join
our retail reporting team in Lahore.</p><p>You will build dashboards in Power BI and present
the results to store managers every month.</p></article><footer>Cookies</footer></body></html>"""


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve names without a network: ``internal.test`` is private."""

    async def getaddrinfo(host: str, *args: object, **kwargs: object) -> list:
        names = {"jobs.test": "93.184.215.14", "internal.test": "10.0.0.5"}
        if host not in names and not host[0].isdigit() and ":" not in host:
            raise socket.gaierror("unknown host")
        return [(None, None, None, "", (names.get(host, host), 0))]

    monkeypatch.setattr(anyio, "getaddrinfo", getaddrinfo)


def transport(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.MockTransport:
    """Answer requests with a function instead of the network."""
    return httpx.MockTransport(handler)


def never_called(request: httpx.Request) -> httpx.Response:
    """Fail the test if a forbidden address is actually opened."""
    raise AssertionError(f"Opened {request.url}")


async def test_url_returns_the_posting_without_page_chrome() -> None:
    text = await jd_from_url(
        "https://jobs.test/1", transport(lambda r: httpx.Response(200, html=POSTING))
    )

    assert "three years of SQL" in text
    assert "Login" not in text
    assert "Cookies" not in text


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data",  # cloud servers' internal address
        "http://internal.test/",  # public-looking name, private address
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "https://jobs.test:8000/",
        "file:///etc/passwd",
        "ftp://jobs.test/",
        "not a link",
        "http://unknown.test/",
    ],
)
async def test_forbidden_links_are_never_opened(url: str) -> None:
    with pytest.raises(JobUrlError) as caught:
        await jd_from_url(url, transport(never_called))
    assert caught.value.status_code == 400


async def test_redirect_to_a_private_address_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "jobs.test"
        return httpx.Response(302, headers={"location": "http://internal.test/admin"})

    with pytest.raises(JobUrlError):
        await jd_from_url("https://jobs.test/1", transport(handler))


async def test_relative_redirect_is_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        return httpx.Response(200, html=POSTING)

    assert "SQL" in await jd_from_url("https://jobs.test/old", transport(handler))


async def test_endless_redirects_stop() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(302, headers={"location": "/again"})

    with pytest.raises(JobUrlError):
        await jd_from_url("https://jobs.test/1", transport(handler))
    assert len(requests) == settings.jd_url_max_redirects + 1


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404, html=POSTING),
        httpx.Response(200, content=b"%PDF-", headers={"content-type": "application/pdf"}),
        httpx.Response(200, html="<html><body></body></html>"),
        httpx.Response(200, html="a" * (settings.jd_url_max_mb * 1024 * 1024 + 1)),
    ],
    ids=["not-found", "not-a-page", "no-text", "too-large"],
)
async def test_unusable_pages_are_400(response: httpx.Response) -> None:
    with pytest.raises(JobUrlError):
        await jd_from_url("https://jobs.test/1", transport(lambda r: response))


async def test_slow_site_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "jd_url_timeout_s", 0.05)

    async def handler(request: httpx.Request) -> httpx.Response:
        await anyio.sleep(5)
        return httpx.Response(200, html=POSTING)

    with pytest.raises(JobUrlError):
        await jd_from_url("https://jobs.test/1", httpx.MockTransport(handler))


async def test_file_uses_the_same_parsers_as_a_cv() -> None:
    assert "Power BI" in await jd_from_file("jd.pdf", PLAIN_PDF.read_bytes(), FakeLLM())


def test_pasted_text_is_trimmed_and_must_not_be_empty() -> None:
    assert jd_from_text("  We need SQL \n") == "We need SQL"
    with pytest.raises(NoReadableTextError):
        jd_from_text(" \n ")
