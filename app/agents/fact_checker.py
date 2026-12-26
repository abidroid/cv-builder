"""The Fact-Checker agent: decides whether each claim says only what its facts say.

Layer 1 is plain code (`app.truth.check_claims`) and catches invented ids, numbers,
names and skills. Layer 2 is Claude Sonnet and judges meaning, e.g. "led" for
"helped with". The model sees claims and cited facts only: not the job, not the
other facts, not the Writer's prompt, so it cannot be talked into agreeing.
"""

import json

from app.agents.prompt_loader import load_prompt
from app.llm import StructuredLLM
from app.schemas.checks import FactCheckReport, Judgements, Verdict
from app.schemas.cv import Claim, CVDraft
from app.schemas.profile import CandidateProfile
from app.truth import check_claims


async def check_draft(
    draft: CVDraft,
    profile: CandidateProfile,
    llm: StructuredLLM,
    previous: FactCheckReport | None = None,
) -> FactCheckReport:
    """Check every claim of a draft with both layers.

    Args:
        draft: The Writer's draft or its repaired version.
        profile: The facts the user confirmed.
        llm: The Fact-Checker's model (Sonnet).
        previous: The report on the draft before the repair. Claims approved there
            did not change, so the model is not asked about them again.

    Returns:
        One verdict per claim, in the draft's order.

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the model gives no usable answer (503).
    """
    approved = {
        verdict.claim_id: verdict
        for verdict in (previous.verdicts if previous else [])
        if verdict.verdict == "supported"
    }
    by_rules = check_claims(draft, profile)
    passed = {verdict.claim_id for verdict in by_rules if verdict.verdict == "supported"}
    to_judge = [
        claim for claim in draft.all_claims() if claim.id in passed and claim.id not in approved
    ]
    judged = await _judge_meaning(to_judge, profile, llm) if to_judge else {}
    # A claim that failed layer 1 is in neither `approved` nor `judged`, so its
    # layer 1 verdict stays.
    return FactCheckReport(
        verdicts=[
            approved.get(verdict.claim_id) or judged.get(verdict.claim_id) or verdict
            for verdict in by_rules
        ]
    )


async def _judge_meaning(
    claims: list[Claim], profile: CandidateProfile, llm: StructuredLLM
) -> dict[str, Verdict]:
    """Ask the model about claims that broke no rule.

    Args:
        claims: The claims to judge; at least one.
        profile: Where the cited facts are looked up.
        llm: The Fact-Checker's model.

    Returns:
        A verdict for every claim. One the model did not judge, or judged twice,
        fails: without an approval nothing goes on the CV.
    """
    facts = {fact.id: fact for fact in profile.facts}
    lines = [
        json.dumps(
            {
                "id": claim.id,
                "text": claim.text,
                "facts": [
                    facts[fact_id].model_dump(include={"type", "value", "entry_id"})
                    for fact_id in claim.fact_ids
                ],
            },
            ensure_ascii=False,
        )
        for claim in claims
    ]
    expected = sorted(claim.id for claim in claims)

    def check(answer: Judgements) -> list[str]:
        if sorted(judgement.claim_id for judgement in answer.judgements) == expected:
            return []
        return [f"Give exactly one judgement for each of these ids: {', '.join(expected)}."]

    answer = await llm.structured(
        Judgements, load_prompt("fact_checker"), {"claims": "\n".join(lines)}, check=check
    )

    verdicts = {}
    for claim_id in expected:
        found = [judgement for judgement in answer.judgements if judgement.claim_id == claim_id]
        verdicts[claim_id] = (
            Verdict(
                claim_id=claim_id, verdict=found[0].verdict, reason=found[0].reason, layer="llm"
            )
            if len(found) == 1
            else Verdict(
                claim_id=claim_id,
                verdict="unsupported",
                reason="The Fact-Checker gave no clear verdict.",
                layer="llm",
            )
        )
    return verdicts
