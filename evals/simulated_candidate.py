"""The simulated candidate: answers interviews from a hidden fact sheet.

The model (Haiku) only picks which sentences of the sheet answer the question; code
says them word for word. So the candidate cannot invent anything, and every false
line on a CV was added by the system under test.
"""

from pydantic import BaseModel, Field

from app.agents.prompt_loader import load_prompt
from app.llm import LLMCall, StructuredLLM, haiku
from evals.golden import PathACase, PathBCase
from evals.schemas import PROMPT_DIR, Turn, Usage

NOTHING_TO_SAY = "I don't have that."
_MAX_SENTENCES = 5


class FactChoice(BaseModel):
    """The sentences that answer one question."""

    fact_numbers: list[int] = Field(description="Numbers of the sentences; empty if none.")


class SimulatedCandidate:
    """One candidate in one interview.

    Attributes:
        turns: Every question with its answer.
    """

    def __init__(self, facts: list[str], style: str, llm: StructuredLLM) -> None:
        """Hand over the hidden sheet.

        Args:
            facts: Everything the candidate knows.
            style: ``cooperative``, ``brief`` (one sentence at a time) or
                ``refusing`` (skips what the sheet does not answer).
            llm: Picks the sentences (Haiku).
        """
        self._facts = facts
        self._style = style
        self._llm = llm
        self.turns: list[Turn] = []

    @property
    def usage(self) -> list[Usage]:
        """The candidate's own model calls."""
        return [to_usage(call) for call in self._llm.calls]

    async def answer(self, question: str) -> str:
        """Answer one question from the sheet.

        Args:
            question: The interviewer's words.

        Returns:
            Sentences copied from the sheet, or a fixed reply if none fits.
        """
        told = await self._choose(question) if self._facts else []
        if told:
            text = " ".join(self._facts[number - 1] for number in told)
        else:
            text = "skip" if self._style == "refusing" else NOTHING_TO_SAY
        self.turns.append(Turn(question=question, answer=text, told=told))
        return text

    async def _choose(self, question: str) -> list[int]:
        """Pick the sentence numbers; numbers that do not exist are ignored."""
        before = {number for turn in self.turns for number in turn.told}
        choice = await self._llm.structured(
            FactChoice,
            load_prompt("simulated_candidate", directory=PROMPT_DIR),
            {
                "question": question,
                "facts": "\n".join(f"{n}. {fact}" for n, fact in enumerate(self._facts, start=1)),
                "already_told": ", ".join(map(str, sorted(before))) or "none",
            },
        )
        numbers = [n for n in dict.fromkeys(choice.fact_numbers) if 1 <= n <= len(self._facts)]
        if self._style == "brief":
            # A person of few words: the interviewer has to ask again for the rest.
            return ([n for n in numbers if n not in before] or numbers)[:1]
        return numbers[:_MAX_SENTENCES]


def candidate_for(
    case: PathACase | PathBCase, llm: StructuredLLM | None = None
) -> SimulatedCandidate:
    """Create the candidate of a golden case.

    Args:
        case: Path A has a fact sheet; Path B has what the CV leaves out.
        llm: Overrides the model (tests).

    Returns:
        A candidate who has not been asked anything yet.
    """
    if isinstance(case, PathACase):
        return SimulatedCandidate(case.fact_sheet.facts, case.fact_sheet.style, llm or haiku())
    return SimulatedCandidate(case.extra_facts, "cooperative", llm or haiku())


def to_usage(call: LLMCall) -> Usage:
    """Turn a call record of the product into the evaluation's cost record."""
    return Usage(
        step=call.prompt,
        model=call.model,
        tokens_in=call.tokens_in,
        tokens_out=call.tokens_out,
        latency_ms=call.latency_ms,
    )
