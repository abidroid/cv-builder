"""Read plain text and Markdown files."""


def read_text(data: bytes) -> str:
    r"""Decode a TXT or MD file.

    UTF-8 is tried first. Older Windows files are often cp1252, where decoding
    as UTF-8 fails, so that is the fallback. Markdown is kept as it is: the
    model reads it well, and stripping symbols could damage "C#" or "C++".

    Args:
        data: The file's content.

    Returns:
        The text with ``\n`` line endings.
    """
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")  # also drops Notepad's invisible marker
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    return "\n".join(text.splitlines()).strip()
