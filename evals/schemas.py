"""The shapes shared by the evaluation modules: configuration, usage and results.

Every configuration ends in the same `CaseResult`, so the metrics and the judge
treat all of them alike and never need to know which system wrote a CV.
"""

from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict

from app.config import Effort
from app.schemas.cv import CVDocument, CVDraft
from app.schemas.letter import CoverLetter
from app.schemas.profile import CandidateProfile

CONFIG_DIR = Path(__file__).parent / "configs"
PROMPT_DIR = Path(__file__).parent / "prompts"


class EvalConfig(BaseModel):
    """One system to measure, read from ``configs/<name>.yaml``.

    Attributes:
        name: Same as the file name.
        description: One line for the report.
        system: ``graph`` (our four agents) or ``single_agent``.
        effort_sonnet: How much Sonnet thinks.
        first_draft_of: Take the first draft of this configuration's run instead of
            running anything: the same system without its Fact-Checker.
        letter: Also write a cover letter after each CV.
        cases: Only these case ids; empty means all.
        in_all: Whether ``--config all`` includes it.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    system: Literal["graph", "single_agent"]
    effort_sonnet: Effort
    first_draft_of: str | None = None
    letter: bool = False
    cases: list[str] = []
    in_all: bool = True

    @classmethod
    def load(cls, name: str) -> Self:
        """Read one configuration file."""
        return cls.model_validate(yaml.safe_load((CONFIG_DIR / f"{name}.yaml").read_text("utf-8")))

    @classmethod
    def load_all(cls) -> list[Self]:
        """Read every configuration that belongs to ``--config all``."""
        found = [cls.load(file.stem) for file in sorted(CONFIG_DIR.glob("*.yaml"))]
        return [config for config in found if config.in_all]


class Usage(BaseModel):
    """What one step cost.

    Attributes:
        step: Prompt name and version, or the tool-using turn of the single agent.
        tokens_in: All input tokens, cached ones included.
        cache_read: The part of ``tokens_in`` read from the cache.
        cache_write: The part of ``tokens_in`` written to the cache.
    """

    step: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: float = 0.0
    cache_read: int = 0
    cache_write: int = 0


class Turn(BaseModel):
    """One interview question and the simulated candidate's answer.

    Attributes:
        told: Numbers of the sheet facts in the answer; empty if there was none.
    """

    question: str
    answer: str
    told: list[int]


class LetterResult(BaseModel):
    """The cover letter of one case, with its own cost and time.

    They are kept apart so that "cost per CV" means the same as in earlier runs.

    Attributes:
        error: Type of the error if there is no letter; the CV does not suffer from it.
        rejected: How many sentences the Fact-Checker stopped.
    """

    document: CoverLetter | None = None
    error: str | None = None
    rejected: int = 0
    usage: list[Usage] = []
    seconds: float = 0.0


class CaseResult(BaseModel):
    """Everything one configuration produced for one golden case.

    Attributes:
        error: Type of the error if the run failed twice; the CV is then missing.
        draft: The final claims, after the Fact-Checker where there is one.
        first_draft: The claims before any check (graph only).
        fit: The system's verdict on the match (graph, Path B only).
        rejected: How many claims the Fact-Checker stopped.
        usage: The system's own calls, not those of the simulated candidate.
        candidate_usage: The simulated candidate's calls; test equipment, not product cost.
        seconds: Time a user would have waited, without the candidate's thinking.
        letter: The cover letter, if the configuration writes one.
    """

    case_id: str
    config: str
    path: Literal["A", "B"]
    error: str | None = None
    profile: CandidateProfile | None = None
    draft: CVDraft | None = None
    first_draft: CVDraft | None = None
    document: CVDocument | None = None
    fit: str | None = None
    rejected: int = 0
    turns: list[Turn] = []
    usage: list[Usage] = []
    candidate_usage: list[Usage] = []
    seconds: float = 0.0
    letter: LetterResult | None = None
