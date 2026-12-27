"""The Writer agent: words the CV and the cover letter, using only confirmed facts.

Three steps on Claude Sonnet: `write_cv` and `write_cover_letter` make a draft,
`rewrite_claims` repairs only the claims the Fact-Checker rejected. The CV draft has no
field for employers, titles, dates or degrees, so the Writer cannot change them.
"""

import json

from pydantic import BaseModel

from app.agents.prompt_loader import facts_for_prompt, load_prompt
from app.config import settings
from app.llm import StructuredLLM
from app.schemas.checks import Verdict
from app.schemas.cv import Claim, CVDraft, DraftEntry
from app.schemas.job import JobProfile
from app.schemas.letter import LetterDraft
from app.schemas.profile import CandidateProfile


class RewrittenClaims(BaseModel):
    """The Writer's repairs; a rejected claim that is missing was given up."""

    claims: list[Claim]


async def write_cv(
    profile: CandidateProfile, job: JobProfile, has_cv: bool, llm: StructuredLLM
) -> CVDraft:
    """Write the first draft for this job.

    Args:
        profile: The facts the user confirmed.
        job: What the job asks for.
        has_cv: Path B; the Writer then gives a reason for each change.
        llm: The Writer's model (Sonnet).

    Returns:
        A draft in which every claim cites facts. Not checked for truth yet.

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the model gives no usable answer (503).
    """
    inputs = {
        "job": _job_for_prompt(job),
        "candidate_facts": facts_for_prompt(profile),
        "limits": f"At most {settings.max_bullets_per_entry} bullets per entry and "
        f"{settings.max_bullets_total} bullets in total.",
        "existing_cv": "yes" if has_cv else "no",
    }
    draft = await llm.structured(
        CVDraft,
        load_prompt("writer_cv"),
        inputs,
        check=lambda answer: _find_draft_problems(answer, profile),
    )
    return _enforce_limits(draft, profile)


def _job_for_prompt(job: JobProfile) -> str:
    """Show the Writer what it needs of the job: role, level and requirements."""
    return job.model_dump_json(include={"role", "seniority", "must_have", "nice_to_have"}, indent=1)


def _known_entries(profile: CandidateProfile) -> set[str]:
    """Collect the ids of every job, project and course in the facts."""
    return {fact.entry_id for fact in profile.facts if fact.entry_id}


def _find_draft_problems(draft: CVDraft, profile: CandidateProfile) -> list[str]:
    """Check the shape of a draft; whether it is true is the Fact-Checker's job.

    Args:
        draft: The model's answer.
        profile: The facts, for the entry ids that exist.

    Returns:
        One sentence per problem, sent back to the model once.
    """
    entry_ids = [entry.entry_id for entry in draft.entries]
    problems = [
        f"There is no entry {entry_id} in the facts."
        for entry_id in sorted(set(entry_ids) - _known_entries(profile))
    ]
    if len(entry_ids) != len(set(entry_ids)):
        problems.append("Use each entry_id once and put all its bullets there.")
    counts = [len(entry.bullets) for entry in draft.entries]
    if sum(counts) > settings.max_bullets_total or any(
        count > settings.max_bullets_per_entry for count in counts
    ):
        problems.append("Too many bullets; keep the most relevant ones within the limits.")
    return problems


def _enforce_limits(draft: CVDraft, profile: CandidateProfile) -> CVDraft:
    """Apply in code what the model still got wrong after its retry.

    The first bullets are kept, because the Writer puts the most relevant first.

    Args:
        draft: The model's answer.
        profile: The facts, for the entry ids that exist.

    Returns:
        A draft with each known entry once and no more bullets than allowed.
    """
    room = settings.max_bullets_total
    entries: dict[str, DraftEntry] = {}
    for entry in draft.entries:
        if entry.entry_id not in _known_entries(profile) or entry.entry_id in entries:
            continue
        bullets = entry.bullets[: min(settings.max_bullets_per_entry, room)]
        room -= len(bullets)
        entries[entry.entry_id] = entry.model_copy(update={"bullets": bullets})
    return draft.model_copy(update={"entries": list(entries.values())})


async def write_cover_letter(
    profile: CandidateProfile, job: JobProfile, llm: StructuredLLM
) -> LetterDraft:
    """Write the first draft of a cover letter for the same job.

    Args:
        profile: The facts the user confirmed; the same ones the CV rests on.
        job: What the job asks for.
        llm: The Writer's model (Sonnet).

    Returns:
        A draft in which every sentence cites facts. Not checked for truth yet.

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the model gives no usable answer (503).
    """
    known = {requirement.id for requirement in job.requirements()}
    limit = settings.max_letter_sentences

    def find_problems(answer: LetterDraft) -> list[str]:
        named = {rid for part in answer.paragraphs for rid in part.requirement_ids}
        problems = [f"There is no requirement {rid}." for rid in sorted(named - known)]
        if len(named) > settings.max_letter_requirements:
            problems.append(
                f"Name at most {settings.max_letter_requirements} requirement_ids in total."
            )
        if len(answer.as_cv_draft().summary) > limit:
            problems.append(f"Too long; write at most {limit} sentences.")
        return problems

    draft = await llm.structured(
        LetterDraft,
        load_prompt("writer_letter"),
        {
            "job": _job_for_prompt(job),
            "candidate_facts": facts_for_prompt(profile),
            "limits": f"At most {limit} sentences and {settings.max_letter_requirements} "
            "different requirement_ids in the whole letter.",
        },
        check=find_problems,
    )
    # What is still too long after the retry is cut at the end. Wrong requirement ids do
    # no harm: `build_letter` prints the first few that are in the job profile.
    written = draft.as_cv_draft()
    return draft.keep_only(written.model_copy(update={"summary": written.summary[:limit]}))


async def rewrite_claims(
    draft: CVDraft,
    failed: list[Verdict],
    profile: CandidateProfile,
    llm: StructuredLLM,
    prompt: str = "writer_rewrite",
) -> CVDraft:
    """Repair the rejected claims and leave every approved one untouched.

    Args:
        draft: The draft that was checked.
        failed: The verdicts that were not ``supported``.
        profile: The facts the user confirmed.
        llm: The Writer's model (Sonnet).
        prompt: ``writer_letter_rewrite`` for a letter, which is written as "I".

    Returns:
        The draft with repaired claims; those the Writer gave up are gone.

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the model gives no usable answer (503).
    """
    failed_ids = {verdict.claim_id for verdict in failed}
    answer = await llm.structured(
        RewrittenClaims,
        load_prompt(prompt),
        {
            "rejected_claims": _describe_rejected(draft, failed),
            "candidate_facts": facts_for_prompt(profile),
        },
    )
    # Only rejected ids are taken over: an approved claim cannot be changed here.
    repaired = {claim.id: claim for claim in answer.claims if claim.id in failed_ids}
    return replace_claims(draft, failed_ids, repaired)


def _describe_rejected(draft: CVDraft, failed: list[Verdict]) -> str:
    """List the rejected claims with their place on the CV and the reason."""
    place = {claim.id: "summary" for claim in draft.summary}
    place |= {claim.id: "skills" for claim in draft.skills}
    place |= {claim.id: entry.entry_id for entry in draft.entries for claim in entry.bullets}
    claims = {claim.id: claim for claim in draft.all_claims()}
    return "\n".join(
        json.dumps(
            {
                "id": verdict.claim_id,
                "place": place[verdict.claim_id],
                "text": claims[verdict.claim_id].text,
                "fact_ids": claims[verdict.claim_id].fact_ids,
                "change_reason": claims[verdict.claim_id].change_reason,
                "rejected_because": f"{verdict.verdict}: {verdict.reason}",
            },
            ensure_ascii=False,
        )
        for verdict in failed
    )


def replace_claims(draft: CVDraft, old_ids: set[str], new: dict[str, Claim]) -> CVDraft:
    """Swap claims in place, removing those without a replacement.

    Args:
        draft: The draft to change.
        old_ids: Claims that must not stay as they are.
        new: Replacements by claim id; empty to drop them all.

    Returns:
        A new draft with every other claim unchanged and in the same position.
    """

    def swap(claims: list[Claim]) -> list[Claim]:
        kept = (new.get(claim.id) if claim.id in old_ids else claim for claim in claims)
        return [claim for claim in kept if claim is not None]

    return draft.model_copy(
        update={
            "summary": swap(draft.summary),
            "entries": [
                entry.model_copy(update={"bullets": swap(entry.bullets)}) for entry in draft.entries
            ],
            "skills": swap(draft.skills),
        }
    )
