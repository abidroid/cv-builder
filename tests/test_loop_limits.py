"""Every loop must end on its own: questions, follow-ups and off-topic turns."""

from app.config import settings
from app.llm import FakeLLM
from app.schemas.state import CVState
from tests.builders import JD, make_job, make_plan, reading, tool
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
