"""Read scanned PDF pages with Claude Haiku's vision.

The model only transcribes. Its text then goes through the same steps as any
other CV (injection scan, fact extraction, quote check), so a scan gets no
shortcut around them.
"""

import anyio

from app.agents.prompt_loader import load_prompt
from app.config import settings
from app.exceptions import NoReadableTextError
from app.llm import StructuredLLM
from app.parsing.pdf import render_page
from app.schemas.documents import PageTranscription


async def transcribe_pages(
    data: bytes, page_numbers: list[int], llm: StructuredLLM
) -> dict[int, str]:
    """Transcribe scanned pages, one at a time.

    One at a time on purpose: an uncompressed A4 page takes several MB, and the
    API has 512 MB for everything. Each picture is freed before the next one.

    Args:
        data: The PDF's content.
        page_numbers: 1-based numbers of the scanned pages.
        llm: The vision model (Haiku).

    Returns:
        Page number -> text, without the pages that could not be read.

    Raises:
        NoReadableTextError: If there are too many scanned pages (400).
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the model gives no usable answer (503).
    """
    if len(page_numbers) > settings.max_scanned_pages:
        raise NoReadableTextError(
            f"The file has more than {settings.max_scanned_pages} scanned pages. "
            "Please upload a text PDF or DOCX."
        )
    prompt = load_prompt("vision_transcribe")
    texts = {}
    for number in page_numbers:
        image = await anyio.to_thread.run_sync(render_page, data, number)
        page = await llm.structured(PageTranscription, prompt, inputs={}, images=[image])
        if page.readable and page.text.strip():
            texts[number] = page.text.strip()
    return texts
