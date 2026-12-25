"""The Path B change log: what is different from the uploaded CV, and why.

Old and new lines are linked by fact id, not by comparing texts: each bullet of
the original is one fact, and each new line cites the facts it came from. So the
link is exact even when no word is the same.
"""

from typing import Literal

from app.schemas.checks import RejectedClaim
from app.schemas.cv import Claim, CVDraft
from app.schemas.profile import CandidateProfile, section_of
from app.schemas.results import Change
from app.truth import contains_verbatim, normalise

_NOT_VERIFIED = "The new wording could not be verified, so the line was left out."
_DELETED = "You removed it at the profile review."
_LESS_RELEVANT = "Left out as less relevant to this job, to keep the CV short."


def build_change_log(
    original: CandidateProfile,
    confirmed: CandidateProfile,
    draft: CVDraft,
    dropped: list[RejectedClaim],
) -> list[Change]:
    """Compare the uploaded CV with the finished one.

    Args:
        original: The facts as parsed from the upload.
        confirmed: The facts after the interview and the user's review.
        draft: The final draft, without dropped claims.
        dropped: Claims the Fact-Checker stopped for good.

    Returns:
        Text changes, then removed lines, then skills. Unchanged lines are left out.
    """
    old_lines = {fact.id: fact for fact in original.facts if fact.type == "achievement"}
    placed: list[tuple[Literal["summary", "experience", "projects", "education"], Claim]] = [
        ("summary", claim) for claim in draft.summary
    ]
    placed += [(section_of(e.entry_id), claim) for e in draft.entries for claim in e.bullets]

    changes = []
    for section, claim in placed:
        before = " / ".join(old_lines[i].value for i in claim.fact_ids if i in old_lines)
        if _same(before, claim.text):
            continue
        changes.append(
            Change(
                kind="reworded" if before else "added",
                section=section,
                before=before,
                after=claim.text,
                reason=claim.change_reason or "Based on facts you confirmed.",
            )
        )

    used = {fact_id for _, claim in placed for fact_id in claim.fact_ids}
    still_there = {fact.id for fact in confirmed.facts}
    stopped = {fact_id for rejected in dropped for fact_id in rejected.claim.fact_ids}
    for fact in old_lines.values():
        if fact.id in used:
            continue
        if fact.id not in still_there:
            reason = _DELETED
        else:
            reason = _NOT_VERIFIED if fact.id in stopped else _LESS_RELEVANT
        changes.append(
            Change(
                kind="removed",
                section=section_of(fact.entry_id),
                before=fact.value,
                after="",
                reason=reason,
            )
        )
    return changes + _compare_skills(original, draft)


def _same(old: str, new: str) -> bool:
    """Compare two lines, ignoring case, spacing and the final full stop."""
    return normalise(old).rstrip(".") == normalise(new).rstrip(".")


def _compare_skills(original: CandidateProfile, draft: CVDraft) -> list[Change]:
    """List skills that are new or gone.

    Args:
        original: The facts as parsed from the upload.
        draft: The final draft.

    Returns:
        One change per skill.
    """
    old = [fact.value for fact in original.facts if fact.type in ("skill", "tool")]
    old_names = {normalise(skill) for skill in old}
    added = [
        Change(
            kind="added",
            section="skills",
            before="",
            after=claim.text,
            reason=claim.change_reason or "Based on facts you confirmed.",
        )
        for claim in draft.skills
        if normalise(claim.text) not in old_names
    ]
    removed = [
        Change(kind="removed", section="skills", before=skill, after="", reason=_LESS_RELEVANT)
        for skill in dict.fromkeys(old)
        # "Python" is not gone if "Python (pandas)" is still there.
        if not any(contains_verbatim(claim.text, skill) for claim in draft.skills)
    ]
    return added + removed
