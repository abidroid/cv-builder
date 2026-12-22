"""The Fact-Checker's output: one verdict per claim."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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
