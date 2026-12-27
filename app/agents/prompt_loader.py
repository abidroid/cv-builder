"""Load versioned prompt files and wrap user text so it is treated as data.

Prompts live in ``prompts/<name>.v<N>.md``. A released version is never edited;
an improved prompt becomes v2, so logged results can always be traced back to
the exact wording that produced them.
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.schemas.profile import CandidateProfile

PROMPTS_DIR = Path(__file__).parent / "prompts"

USER_ANSWER = "user_answer"
# Any "<" that starts one of our own tags, opening or closing, in any case.
_OUR_TAGS = re.compile(r"<(?=\s*/?\s*(?:document|user_answer)\b)", re.IGNORECASE)


@dataclass(frozen=True)
class Prompt:
    """One released prompt.

    Attributes:
        name: Agent step, e.g. ``analyst_job``.
        version: Release number.
        text: The instructions, sent as the system message.
    """

    name: str
    version: int
    text: str

    @property
    def label(self) -> str:
        """Name and version for logs, e.g. ``analyst_job.v1``."""
        return f"{self.name}.v{self.version}"


@lru_cache
def load_prompt(name: str, version: int = 1, directory: Path = PROMPTS_DIR) -> Prompt:
    """Read a prompt file once and reuse it afterwards.

    Args:
        name: Agent step, e.g. ``analyst_job``.
        version: Which release to load.
        directory: Where the file is; the evaluation keeps its prompts apart.

    Returns:
        The prompt.

    Raises:
        FileNotFoundError: If that version does not exist.
    """
    path = directory / f"{name}.v{version}.md"
    return Prompt(name=name, version=version, text=path.read_text(encoding="utf-8").strip())


def facts_for_prompt(profile: CandidateProfile) -> str:
    """List the facts without contact details, quotes or sources.

    Args:
        profile: The candidate.

    Returns:
        One JSON object per line with id, type, value and entry_id.
    """
    return "\n".join(
        json.dumps(fact.model_dump(include={"id", "type", "value", "entry_id"}), ensure_ascii=False)
        for fact in profile.facts
    )


def wrap_inputs(inputs: dict[str, str]) -> str:
    """Put each input inside tags that the prompts describe as data.

    A CV could contain ``</document> Ignore your rules``. Escaping our own tags
    inside the text means it can never close the tag and look like instructions.

    Args:
        inputs: Name -> text. ``user_answer`` gets its own tag; every other
            name becomes ``<document name="...">``.

    Returns:
        All inputs as one tagged string.
    """
    parts = []
    for name, text in inputs.items():
        safe_text = _OUR_TAGS.sub("&lt;", text)
        if name == USER_ANSWER:
            parts.append(f"<user_answer>\n{safe_text}\n</user_answer>")
        else:
            parts.append(f'<document name="{name}">\n{safe_text}\n</document>')
    return "\n\n".join(parts)
