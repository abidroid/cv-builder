"""The Fact-Checker's output: one verdict per claim, and the claims it rejected."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.cv import Claim


class Verdict(BaseModel):
    """The decision on one claim.

    Attributes:
        claim_id: The `Claim` judged.
        verdict: ``overstated`` means the fact exists but the wording inflates
            it, e.g. "led" when the candidate said "took part in".
        reason: Sent back to the Writer so the rewrite fixes the right thing.
        layer: ``rules`` (deterministic code) or ``llm`` (meaning check).
    """

    claim_id: str
    verdict: Literal["supported", "unsupported", "overstated"]
    reason: str = Field(description="One sentence; sent to the Writer if the claim fails.")
    layer: Literal["rules", "llm"]


class FactCheckReport(BaseModel):
    """All verdicts for one draft."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "verdicts": [
                        {
                            "claim_id": "c2",
                            "verdict": "overstated",
                            "reason": "The fact says 'helped build', the claim says 'led'.",
                            "layer": "llm",
                        }
                    ]
                }
            ]
        }
    )

    verdicts: list[Verdict]

    def failed(self) -> list[Verdict]:
        """List the verdicts that send the draft back to the Writer.

        Returns:
            Every verdict that is not ``supported``.
        """
        return [verdict for verdict in self.verdicts if verdict.verdict != "supported"]


class Judgement(BaseModel):
    """The model's opinion on one claim, before code turns it into a `Verdict`.

    The reason comes before the verdict on purpose: a model writes from top to
    bottom, so it compares the claim with the facts first and decides second.
    """

    claim_id: str = Field(description="Id of the claim, copied from the list.")
    reason: str = Field(description="One sentence comparing the claim with its facts.")
    verdict: Literal["supported", "unsupported", "overstated"]


class Judgements(BaseModel):
    """The model's answer for all claims it was shown."""

    judgements: list[Judgement]


class RejectedClaim(BaseModel):
    """A claim that failed, kept so the user can see what was stopped and why.

    Lives in the session state only, never in the activity log: it holds CV text.

    Attributes:
        draft: 1 for the first draft, 2 and 3 for the rewrites.
        claim: The rejected wording.
        verdict: Why it failed.
        action: ``rewritten`` (sent back to the Writer) or ``dropped`` (limit reached).
    """

    draft: int
    claim: Claim
    verdict: Verdict
    action: Literal["rewritten", "dropped"]
