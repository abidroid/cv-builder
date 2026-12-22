"""Get the job description from pasted text, an uploaded file or a link.

Opening a link that a user typed is risky: our server could be asked to open
``http://localhost`` or a cloud provider's internal address and show the result
(server-side request forgery, SSRF). `_check_public` therefore refuses any
address that is not on the public internet, for the link and every redirect.
"""

import ipaddress
import socket

import anyio
import httpx
import trafilatura

from app.config import settings
from app.exceptions import JobUrlError, NoReadableTextError
from app.llm import StructuredLLM
from app.parsing.extract import extract_text

# Some sites refuse requests that do not say what they are.
_HEADERS = {"User-Agent": "cv-builder/0.1", "Accept": "text/html,text/plain"}


def jd_from_text(text: str) -> str:
    """Clean a pasted job description.

    Args:
        text: What the user pasted.

    Returns:
        The text without surrounding space.

    Raises:
        NoReadableTextError: If it is empty (400).
    """
    if not text.strip():
        raise NoReadableTextError("The job description is empty.")
    return text.strip()


async def jd_from_file(filename: str, data: bytes, llm: StructuredLLM) -> str:
    """Read an uploaded job description with the same parsers as a CV.

    Args:
        filename: Name sent by the browser.
        data: The file's content.
        llm: Vision model, used only for scanned pages.

    Returns:
        The text; raises the same errors as `extract_text`.
    """
    return (await extract_text(filename, data, llm)).text


async def jd_from_url(url: str, transport: httpx.AsyncBaseTransport | None = None) -> str:
    """Download a job posting and keep only its main text.

    Args:
        url: Link to a public web page.
        transport: Replaces the network in tests.

    Returns:
        The posting without menus, footers and adverts.

    Raises:
        JobUrlError: If the link is not allowed, cannot be opened in time, or
            holds no readable text (400). The user can paste the text instead.
    """
    # Two retries for a failed connection; httpx does not retry by default.
    transport = transport or httpx.AsyncHTTPTransport(retries=2)
    timeout = settings.jd_url_timeout_s
    try:
        # httpx's timeout is per network step; fail_after limits the whole
        # download, so a server sending one byte at a time cannot hold us.
        with anyio.fail_after(timeout):
            async with httpx.AsyncClient(
                transport=transport, timeout=timeout, headers=_HEADERS
            ) as client:
                page = await _download(client, url)
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError):
        raise JobUrlError() from None
    text = await anyio.to_thread.run_sync(trafilatura.extract, page)
    if not text:
        raise JobUrlError()
    return text


async def _download(client: httpx.AsyncClient, url: str) -> bytes:
    """Fetch a page, checking every redirect and stopping at the size limit.

    Args:
        client: HTTP client that does not follow redirects by itself.
        url: The first address.

    Returns:
        The page's raw bytes.

    Raises:
        JobUrlError: Forbidden address, error status, wrong content type, too
            large, or too many redirects.
    """
    max_bytes = settings.jd_url_max_mb * 1024 * 1024
    for _ in range(settings.jd_url_max_redirects + 1):
        await _check_public(httpx.URL(url))
        async with client.stream("GET", url) as response:
            if response.has_redirect_location:
                url = str(response.url.join(response.headers["location"]))
                continue
            content_type = response.headers.get("content-type", "")
            if response.status_code != 200 or not content_type.startswith("text/"):
                raise JobUrlError()
            page = b""
            # Count while downloading: a Content-Length header can be false.
            async for chunk in response.aiter_bytes():
                page += chunk
                if len(page) > max_bytes:
                    raise JobUrlError("That page is too large. Please paste the text instead.")
            return page
    raise JobUrlError()


async def _check_public(url: httpx.URL) -> None:
    """Refuse links that do not lead to the public internet.

    Args:
        url: Address about to be opened.

    Raises:
        JobUrlError: If the scheme or port is unusual, the host is unknown, or
            any of its IP addresses is private, local or reserved.
    """
    if url.scheme not in ("http", "https") or not url.host or url.port not in (None, 80, 443):
        raise JobUrlError("Only normal http and https links are supported.")
    try:
        records = await anyio.getaddrinfo(url.host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise JobUrlError() from None
    for record in records:
        address = ipaddress.ip_address(record[4][0])
        # ::ffff:127.0.0.1 is 127.0.0.1 written as IPv6; judge the real address.
        address = getattr(address, "ipv4_mapped", None) or address
        if not address.is_global or address.is_multicast:
            raise JobUrlError("That link does not lead to a public web page.")
