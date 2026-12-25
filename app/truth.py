"""Deterministic truth checks: plain code, no language model.

Phase 2 uses `contains_verbatim` to prove that a fact the Analyst extracted
really stands in the CV. The Fact-Checker's layer 1 rules (Phase 4) join it here.
"""

import re

# PDFs and models write the same dash or quote mark in different ways.
_SAME_CHARACTER = str.maketrans(
    {"–": "-", "—": "-", "‐": "-", "‑": "-", "−": "-", "’": "'", "‘": "'", "“": '"', "”": '"'}
)


def normalise(text: str) -> str:
    """Remove differences that do not change meaning.

    Args:
        text: Any text.

    Returns:
        The text with single spaces, plain dashes and quotes, and lower case.
    """
    return " ".join(text.translate(_SAME_CHARACTER).split()).casefold()


def contains_verbatim(text: str, value: str) -> bool:
    """Check that ``value`` stands in ``text`` as whole words.

    Whole words matter: "Java" must not be proven by a line about "JavaScript".

    Args:
        text: The source, e.g. a CV line.
        value: What should be found in it.

    Returns:
        True if found, ignoring case, spacing and dash style. An empty value
        proves nothing, so it returns False.
    """
    needle = normalise(value)
    if not needle:
        return False
    # Not \b: that fails after a symbol, so "C++" would never be found. A "+" or
    # "#" after the value makes it another word: "C" is not proven by "C++".
    # The [.,] parts keep numbers whole: "5%" is not proven by "12.5%".
    pattern = rf"(?<!\w)(?<!\d[.,]){re.escape(needle)}(?![\w+#])(?![.,]\d)"
    return re.search(pattern, normalise(text)) is not None
