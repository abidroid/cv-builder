"""The graph: Path A or B, the review stop, failures and what gets logged."""

import logging

import pytest
from langgraph.types import Command

from app.exceptions import NotAJobDescriptionError, UpstreamUnavailableError
from app.llm import FakeLLM
from app.schemas.job import JobProfile
from app.schemas.profile import ExtractedCV, ExtractedFact
from app.schemas.state import CVState
from tests.builders import (
    JD,
    NO_CONTACT,
    claim,
    judge,
    make_draft,
    make_gaps,
    make_job,
    make_plan,
    make_profile,
    reading,
    tool,
)
from tests.conftest import GraphHarness

PATH_A = CVState(session_id="t", path="A", jd_text=JD)
PATH_B = CVState(session_id="t", path="B", jd_text=JD, cv_text="Skills\nSQL")
CV = ExtractedCV(
    contact=NO_CONTACT,
    facts=[
        ExtractedFact(
            type="tool", value="SQL", entry_id=None, section="Skills", first_line=2, last_line=2
        )
    ],
)


class HaikuBySchema(FakeLLM):
    """Answers by requested type: parallel steps may call in either order."""

    def _next_answer(self, schema, prompt, inputs):  # noqa: ANN001, ANN202
        """Move the first answer of the wanted type to the front."""
        self._answers.sort(key=lambda answer: not isinstance(answer, schema))
        return super()._next_answer(schema, prompt, inputs)


def steps(harness: GraphHarness) -> list[str]:
    """Name the logged steps in order."""
    return [entry.step for entry in harness.activity]


async def test_path_a_never_parses_a_cv(harness: type[GraphHarness]) -> None:
    run = harness(FakeLLM(make_job()), FakeLLM(make_plan("s4")))

    state = await run.send(PATH_A)

    assert steps(run) == ["job analysis", "plan"]
    assert await run.waiting_in() == ("wait_for_answer",)
    assert state.current_question.id == "q1"
    assert state.gap_report is None


async def test_path_b_runs_job_and_cv_steps_then_one_gap_step(
    harness: type[GraphHarness],
) -> None:
    job = make_job(("SQL", "Power BI"))
    run = harness(HaikuBySchema(job, CV, make_gaps("r2", others=("r1",))), FakeLLM(make_plan("s1")))

    state = await run.send(PATH_B)

    assert sorted(steps(run)[:2]) == ["CV parsing", "job analysis"]
    assert steps(run)[2:] == ["gap analysis", "plan"]
    assert [slot.requirement_id for slot in state.slots] == ["r2"]
    assert [fact.value for fact in state.profile.facts] == ["SQL"]


async def test_no_plausible_gap_goes_straight_to_review(harness: type[GraphHarness]) -> None:
    run = harness(HaikuBySchema(make_job(), CV, make_gaps(others=("r1",))), FakeLLM())

    state = await run.send(PATH_B)

    assert await run.waiting_in() == ("review_profile",)
    assert state.questions_asked == 0
    assert run.sonnet.calls == []


async def test_recipe_is_rejected(harness: type[GraphHarness]) -> None:
    recipe = JobProfile(
        is_job_description=False,
        role="",
        seniority="unspecified",
        must_have=[],
        nice_to_have=[],
        keywords=[],
    )
    run = harness(FakeLLM(recipe), FakeLLM())

    with pytest.raises(NotAJobDescriptionError) as error:
        await run.send(PATH_A)

    assert error.value.status_code == 400
    assert run.activity[0].decision == "rejected: not a job description"


async def test_path_b_writes_only_after_the_user_confirmed(
    harness: type[GraphHarness],
) -> None:
    draft = make_draft(skills=[claim("c1", "SQL", "f1")])
    run = harness(
        HaikuBySchema(make_job(), CV, make_gaps(others=("r1",))),
        FakeLLM(draft, judge(c1="supported")),
    )
    state = await run.send(PATH_B)
    assert state.draft is None
    edited = state.profile.model_copy(
        update={"contact": NO_CONTACT.model_copy(update={"full_name": "Sana Example"})}
    )

    state = await run.send(Command(resume=edited.model_dump()))

    assert await run.waiting_in() == ()
    assert steps(run)[-3:] == ["write CV", "check claims", "score and change log"]
    assert state.document.contact.full_name == "Sana Example"
    assert state.document.skills == ["SQL"]
    assert state.original_document.skills == ["SQL"]
    assert state.ats_before is not None and state.ats_after is not None
    assert state.change_log == []


async def test_path_a_ends_with_a_cv_but_no_comparison(harness: type[GraphHarness]) -> None:
    run = harness(
        FakeLLM(make_job()),
        FakeLLM(
            make_plan("s4"),
            make_draft(skills=[claim("c1", "Power BI", "f5")]),
            judge(c1="supported"),
        ),
    )
    await run.send(PATH_A)
    for _ in range(5):
        await run.answer("skip")

    state = await run.send(Command(resume=make_profile().model_dump()))

    assert await run.waiting_in() == ()
    assert state.document.experience[0].employer == "Northwind Retail"
    assert state.ats_after.matched == ["Power BI"]
    assert state.ats_before is None and state.original_document is None


async def test_empty_profile_goes_back_to_the_review(harness: type[GraphHarness]) -> None:
    run = harness(HaikuBySchema(make_job(), CV, make_gaps(others=("r1",))), FakeLLM())
    await run.send(PATH_B)

    await run.send(Command(resume={"contact": NO_CONTACT.model_dump(), "facts": []}))

    assert await run.waiting_in() == ("review_profile",)
    assert run.sonnet.calls == []


async def test_model_failure_keeps_the_answer(harness: type[GraphHarness]) -> None:
    """After an outage the interview continues; the user need not type again."""
    ok = reading("answered", tool("Tableau", "I know Tableau"))
    run = harness(FakeLLM(make_job()), FakeLLM(make_plan("s4"), UpstreamUnavailableError(), ok))
    await run.send(PATH_A)

    with pytest.raises(UpstreamUnavailableError):
        await run.answer("I know Tableau")
    assert await run.waiting_in() == ("read_answer",)
    state = await run.send(None)  # None = carry on where you stopped

    assert [fact.value for fact in state.profile.facts] == ["Tableau"]
    assert state.current_question.id == "q2"


async def test_activity_log_holds_no_user_text(harness: type[GraphHarness]) -> None:
    answer = reading("answered", tool("Tableau", "I know Tableau"), follow_up="")
    run = harness(FakeLLM(make_job()), FakeLLM(make_plan("s4"), answer))
    await run.send(PATH_A)
    await run.answer("I know Tableau")

    logged = " ".join(entry.model_dump_json() for entry in run.activity)

    assert "Tableau" not in logged
    assert "Power BI" not in logged
    assert run.activity[-1].decision == "q1 (s1) answered, 1 facts; next: opening on s2"


async def test_saved_state_uses_only_allowed_types(
    harness: type[GraphHarness], caplog: pytest.LogCaptureFixture
) -> None:
    """A type missing from CHECKPOINTED_TYPES would come back as a plain dict."""
    run = harness(
        HaikuBySchema(make_job(), CV, make_gaps("r1")),
        FakeLLM(make_plan("s1"), reading("off_topic")),
    )
    with caplog.at_level(logging.WARNING):
        await run.send(PATH_B)
        await run.answer("What's the weather?")

    assert "deserializ" not in caplog.text.lower()
