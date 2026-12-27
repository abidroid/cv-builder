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

from app.schemas.profile import CandidateProfile, Fact

PROMPTS_DIR = Path(__file__).parent / "prompts"

# The release in use where it is not the first. One list for the agents and for the
# single-agent baseline, so the evaluation always compares them on the same prompts.
CURRENT_VERSIONS = {
    "interviewer_answer": 2,
    "interviewer_questions": 2,
    "writer_cv": 2,
    "fact_checker": 2,
}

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
def load_prompt(name: str, version: int | None = None, directory: Path = PROMPTS_DIR) -> Prompt:
    """Read a prompt file once and reuse it afterwards.

    Args:
        name: Agent step, e.g. ``analyst_job``.
        version: Which release to load; by default the one in `CURRENT_VERSIONS`, else 1.
        directory: Where the file is; the evaluation keeps its prompts apart.

    Returns:
        The prompt.

    Raises:
        FileNotFoundError: If that version does not exist.
    """
    version = version or CURRENT_VERSIONS.get(name, 1)
    path = directory / f"{name}.v{version}.md"
    return Prompt(name=name, version=version, text=path.read_text(encoding="utf-8").strip())


def fact_for_prompt(fact: Fact) -> dict[str, str | None]:
    """Choose what a model sees of one fact.

    Args:
        fact: The fact.

    Returns:
        Its type, value and entry_id. A degree from the interview also carries the
        person's words as ``said``: only they show whether it was finished, and
        without them the Writer has to guess.
    """
    shown = fact.model_dump(include={"type", "value", "entry_id"})
    if fact.type == "degree" and fact.source == "interview":
        shown["said"] = fact.quote
    return shown


def facts_for_prompt(profile: CandidateProfile) -> str:
    """List the facts without contact details or sources.

    Args:
        profile: The candidate.

    Returns:
        One JSON object per line: the id and what `fact_for_prompt` shows.
    """
    return "\n".join(
        json.dumps({"id": fact.id, **fact_for_prompt(fact)}, ensure_ascii=False)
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
