"""The Writer's code: shape checks, limits and repairs that touch nothing else."""

from app.agents.writer import RewrittenClaims, rewrite_claims, write_cv
from app.llm import FakeLLM
from app.schemas.checks import Verdict
from app.schemas.cv import CVDraft, DraftEntry
from tests.builders import claim, make_draft, make_job, make_profile


def draft_with(entry_id: str, count: int) -> CVDraft:
    """Build a draft with ``count`` bullets under one entry."""
    bullets = [claim(f"c{n}", f"Bullet {n}", "f4") for n in range(count)]
    return make_draft(entries=[DraftEntry(entry_id=entry_id, bullets=bullets)])


async def test_writer_sees_no_contact_details() -> None:
    llm = FakeLLM(draft_with("exp1", 1))

    await write_cv(make_profile(), make_job(), True, llm)

    assert "Northwind Retail" in llm.received[0]["candidate_facts"]
    assert "sana@example.com" not in str(llm.received)
    assert llm.received[0]["existing_cv"] == "yes"


async def test_too_many_bullets_are_cut_after_one_retry() -> None:
    llm = FakeLLM(draft_with("exp1", 9), draft_with("exp1", 8))

    draft = await write_cv(make_profile(), make_job(), False, llm)

    assert len(llm.calls) == 2
    assert [bullet.id for bullet in draft.entries[0].bullets] == [f"c{n}" for n in range(6)]


async def test_invented_job_is_removed() -> None:
    llm = FakeLLM(draft_with("exp7", 1), draft_with("exp7", 1))

    draft = await write_cv(make_profile(), make_job(), False, llm)

    assert draft.entries == []


async def test_rewrite_changes_only_the_rejected_claims() -> None:
    draft = make_draft(
        summary=[
            claim("c1", "Good.", "f1"),
            claim("c2", "Bad.", "f1"),
            claim("c3", "Hopeless.", "f1"),
        ]
    )
    failed = [
        Verdict(claim_id=i, verdict="unsupported", reason="No.", layer="llm") for i in ("c2", "c3")
    ]
    # The model repairs c2, gives up on c3 and wrongly touches the approved c1.
    llm = FakeLLM(
        RewrittenClaims(claims=[claim("c2", "Better.", "f1"), claim("c1", "Hacked.", "f1")])
    )

    result = await rewrite_claims(draft, failed, make_profile(), llm)

    assert [c.text for c in result.summary] == ["Good.", "Better."]
    assert "Good." not in llm.received[0]["rejected_claims"]
