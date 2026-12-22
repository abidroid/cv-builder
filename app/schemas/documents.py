"""What parsing produces: the text of one file and how it was read."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FileKind = Literal["pdf", "docx", "txt", "md"]


class PageTranscription(BaseModel):
    """What the vision model returns for one scanned page."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"readable": True, "text": "Sana Example\nData Analyst"}]}
    )

    readable: bool = Field(description="False if the page is blank or too blurred to read.")
    text: str = Field(description="Exact transcription; empty if not readable.")


class ParsedDocument(BaseModel):
    """The clean text of an uploaded file; the file itself is discarded.

    Attributes:
        kind: The real file type.
        text: All text in reading order.
        scanned_pages: 1-based pages read by the vision model.
        unreadable_pages: Scanned pages that could not be read, so the user can
            be told instead of silently losing part of their CV.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "kind": "pdf",
                    "text": "Sana Example\nData Analyst",
                    "scanned_pages": [2],
                    "unreadable_pages": [],
                }
            ]
        }
    )

    kind: FileKind
    text: str
    scanned_pages: list[int] = []
    unreadable_pages: list[int] = []
