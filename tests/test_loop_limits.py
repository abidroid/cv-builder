"""Every loop must end on its own: questions, follow-ups, off-topic turns, rewrites."""

import logging

import pytest
from langgraph.types import Command

from app.agents.writer import RewrittenClaims
from app.config import settings
from app.llm import FakeLLM
from app.schemas.cv import CVDraft, DraftEntry
from app.schemas.state import CVState
from tests.builders import (
    JD,
    claim,
    judge,
    make_draft,
    make_job,
    make_plan,
    make_profile,
    reading,
    tool,
)
from tests.conftest import GraphHarness

START = CVState(session_id="t", path="A", jd_text=JD)
OFF_TOPIC = reading("off_topic")


async def start(harness: type[GraphHarness], *answers: object, must: int = 1) -> GraphHarness:
    """Start a Path A interview about ``must`` requirements."""
    job = make_job(tuple(f"Skill {n}" for n in range(must)))
    plan = make_plan(*(f"s{n}" for n in range(4, 4 + must)))
    run = harness(FakeLLM(job), FakeLLM(plan, *answers))
    await run.send(START)
    return run


async def test_interview_stops_at_twelve_questions(harness: type[GraphHarness]) -> None:
    run = await start(harness, must=20)

    for _ in range(settings.max_interview_questions):
        assert await run.waiting_in() == ("wait_for_answer",)
        state = await run.answer("skip")

    assert await run.waiting_in() == ("review_profile",)
    assert state.questions_asked == 12
    assert any(slot.status == "open" for slot in state.slots)


async def test_follow_ups_count_towards_the_limit(harness: type[GraphHarness]) -> None:
    vague = reading("vague", follow_up="Which one?")
    run = await start(harness, *[vague] * 12, must=20)

    for _ in range(12):
        state = await run.answer("some")

    assert state.current_question is None
    assert state.questions_asked == 12


async def test_interview_ends_when_no_topic_is_left(harness: type[GraphHarness]) -> None:
    run = await start(harness)

    for _ in range(5):  # 3 basics + 1 requirement + 1 achievement
        state = await run.answer("skip")

    assert await run.waiting_in() == ("review_profile",)
    assert state.questions_asked == 5
    assert state.profile.facts == []


async def test_three_off_topic_turns_end_the_interview(harness: type[GraphHarness]) -> None:
    run = await start(harness, *[OFF_TOPIC] * 3)

    first = await run.answer("Tell me a joke")
    assert first.current_question.id == "q1"
    assert "stay with your CV" in first.current_question.notice
    assert run.activity[-1].decision == "q1 (s1) off_topic, 0 facts; same question again"
    await run.answer("Tell me a joke")
    state = await run.answer("Tell me a joke")

    assert await run.waiting_in() == ("review_profile",)
    assert state.questions_asked == 1  # redirects are not counted


async def test_a_good_answer_resets_the_off_topic_count(harness: type[GraphHarness]) -> None:
    good = reading("answered", tool("SQL", "SQL"))
    run = await start(harness, OFF_TOPIC, OFF_TOPIC, good, OFF_TOPIC)

    for text in ("joke", "joke", "SQL", "joke"):
        state = await run.answer(text)

    assert state.offtopic_in_a_row == 1
    assert state.current_question.id == "q2"


# --- Writer and Fact-Checker ---------------------------------------------------


def draft_with_bad_claim() -> CVDraft:
    """Build a draft with one good claim and one that inflates its fact."""
    return make_draft(
        summary=[claim("c1", "Data analyst in retail.", "f1")],
        entries=[DraftEntry(entry_id="exp2", bullets=[claim("c2", "Led the count.", "f7")])],
    )


async def write(harness: type[GraphHarness], *answers: object) -> GraphHarness:
    """Skip the interview, confirm a profile and let the Writer start."""
    run = harness(FakeLLM(make_job()), FakeLLM(make_plan("s4"), draft_with_bad_claim(), *answers))
    await run.send(START)
    for _ in range(5):
        await run.answer("skip")
    await run.send(Command(resume=make_profile().model_dump()))
    return run


async def test_claim_that_keeps_failing_is_dropped_after_two_rewrites(
    harness: type[GraphHarness], caplog: pytest.LogCaptureFixture
) -> None:
    second = RewrittenClaims(claims=[claim("c2", "Managed the count.", "f7")])
    third = RewrittenClaims(claims=[claim("c2", "Ran the count.", "f7")])
    with caplog.at_level(logging.WARNING):
        run = await write(
            harness,
            judge(c1="supported", c2="overstated"),
            second,
            judge(c2="overstated"),
            third,
            judge(c2="overstated"),
        )
    state = await run.state()

    assert await run.waiting_in() == ()
    assert state.rewrites == settings.max_rewrites == 2
    assert state.document.summary == "Data analyst in retail."
    assert state.document.experience[1].bullets == []
    assert [(r.draft, r.claim.text, r.action) for r in state.rejected] == [
        (1, "Led the count.", "rewritten"),
        (2, "Managed the count.", "rewritten"),
        (3, "Ran the count.", "dropped"),
    ]
    drop = next(entry for entry in run.activity if entry.step == "drop claims")
    assert drop.decision == "c2 dropped after 2 rewrites"
    assert drop.verdicts == [{"claim_id": "c2", "verdict": "overstated", "layer": "llm"}]
    # Neither CV text nor the reasons, which quote it, may reach the log.
    logged = " ".join(entry.model_dump_json() for entry in run.activity)
    assert "count" not in logged and "because" not in logged
    # Every new type in the state is on the checkpoint allow-list.
    assert "deserializ" not in caplog.text.lower()


async def test_repaired_claim_ends_the_loop_early(harness: type[GraphHarness]) -> None:
    repaired = RewrittenClaims(claims=[claim("c2", "Helped with the yearly count.", "f7")])
    run = await write(
        harness, judge(c1="supported", c2="overstated"), repaired, judge(c2="supported")
    )
    state = await run.state()

    assert state.rewrites == 1
    assert state.document.experience[1].bullets == ["Helped with the yearly count."]
    assert not any(entry.step == "drop claims" for entry in run.activity)
