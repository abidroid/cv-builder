"""Check an upload before any parser touches it: size, name and real content.

The extension is only a claim. ``virus.exe`` renamed to ``cv.pdf`` still starts
with ``MZ``, so the first bytes ("magic bytes") must agree with the name.
"""

import io
import zipfile
from pathlib import PurePath

from app.config import settings
from app.exceptions import FileTooLargeError, NoReadableTextError, UnsupportedFileTypeError
from app.schemas.documents import FileKind

_KINDS: dict[str, FileKind] = {".pdf": "pdf", ".docx": "docx", ".txt": "txt", ".md": "md"}
_MB = 1024 * 1024
_UTF16_MARKS = (b"\xff\xfe", b"\xfe\xff")


def validate_upload(filename: str, data: bytes) -> FileKind:
    """Confirm an upload is an accepted type and size.

    Args:
        filename: Name sent by the browser; only its extension is used.
        data: The file's content.

    Returns:
        The file type, which decides the parser.

    Raises:
        FileTooLargeError: Over the size limit (413).
        UnsupportedFileTypeError: Wrong extension, or content that does not
            match it (415).
        NoReadableTextError: The file is empty (400).
    """
    if len(data) > settings.max_upload_mb * _MB:
        raise FileTooLargeError(f"The file is larger than {settings.max_upload_mb} MB.")
    kind = _KINDS.get(PurePath(filename).suffix.lower())
    if kind is None:
        raise UnsupportedFileTypeError()
    if not data.strip():
        raise NoReadableTextError("The file is empty.")

    if kind == "pdf":
        # The PDF format allows a little junk before the header.
        matches = b"%PDF-" in data[:1024]
    elif kind == "docx":
        matches = _is_docx(data)
    else:
        # Plain text has no magic bytes, but a binary file almost always
        # contains zero bytes. UTF-16 text does too, so accept its marker.
        matches = b"\x00" not in data or data.startswith(_UTF16_MARKS)
    if not matches:
        raise UnsupportedFileTypeError("The file's content does not match its extension.")
    return kind


def _is_docx(data: bytes) -> bool:
    """Tell a Word file from any other zip (xlsx, jar, plain zip).

    Args:
        data: The file's content.

    Returns:
        True if the zip contains Word's main document part.

    Raises:
        FileTooLargeError: If it would unpack to an unreasonable size. A
            "zip bomb" of a few KB can unpack to gigabytes and crash the server.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            parts = archive.infolist()
    except zipfile.BadZipFile:
        return False
    if sum(part.file_size for part in parts) > settings.max_docx_unpacked_mb * _MB:
        raise FileTooLargeError("The document unpacks to an unreasonable size.")
    return any(part.filename == "word/document.xml" for part in parts)
