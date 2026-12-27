"""The cover letter: the same truth loop as the CV, and its own place in the API."""

import logging

import pytest
from langgraph.types import Command

from app.agents.writer import RewrittenClaims
from app.config import settings
from app.exceptions import LLMOutputError
from app.llm import FakeLLM
from app.schemas.letter import CoverLetter
from tests.builders import claim, judge, make_draft, make_job, make_letter, make_plan, make_profile
from tests.conftest import GraphHarness
from tests.test_graph_routing import PATH_A, steps

CV = (make_draft(skills=[claim("c1", "Power BI", "f5")]), judge(c1="supported"))
HONEST = claim("c1", "At Northwind Retail I make weekly Power BI dashboards.", "f2", "f4")
PLANTED = claim("c2", "At Google I led 40 people.", "f7")


def sentences(letter: CoverLetter) -> list[str]:
    """List the sentences that the model wrote."""
    return [item.text for part in letter.body for item in part]


async def finish_cv(harness: type[GraphHarness], *letter_answers: object) -> GraphHarness:
    """Run a session up to the finished CV; the script goes on with the letter."""
    run = harness(FakeLLM(make_job()), FakeLLM(make_plan("s4"), *CV, *letter_answers))
    await run.send(PATH_A)
    for _ in range(5):
        await run.answer("skip")
    await run.send(Command(resume=make_profile().model_dump()))
    return run


async def test_letter_is_written_only_on_request(
    harness: type[GraphHarness], caplog: pytest.LogCaptureFixture
) -> None:
    run = await finish_cv(harness, make_letter(HONEST, requirements=("r1",)), judge(c1="supported"))
    assert await run.waiting_in() == ()
    assert (await run.state()).letter is None

    with caplog.at_level(logging.WARNING):
        state = await run.ask_for_letter()

    letter = state.letter.document
    assert sentences(letter) == [HONEST.text]
    assert letter.opening.endswith("points of your job posting: Power BI.")
    assert letter.contact.full_name == "Sana Example"
    assert steps(run)[-2:] == ["write cover letter", "check letter"]
    assert state.document.skills == ["Power BI"]  # the CV stays as it was
    assert "deserializ" not in caplog.text.lower()


async def test_planted_lie_is_dropped_after_two_rewrites(harness: type[GraphHarness]) -> None:
    def again(text: str) -> tuple[RewrittenClaims, ...]:
        return (RewrittenClaims(claims=[claim("c2", text, "f7")]),)

    # Every version breaks a code rule, so the model is asked about c1 only.
    run = await finish_cv(
        harness,
        make_letter(HONEST, PLANTED),
        judge(c1="supported"),
        *again("At Google I counted stock."),
        *again("I counted stock 40 times."),
    )

    state = await run.ask_for_letter()

    assert state.letter.rewrites == settings.max_rewrites
    assert sentences(state.letter.document) == [HONEST.text]
    assert [(r.draft, r.action) for r in state.letter.rejected] == [
        (1, "rewritten"),
        (2, "rewritten"),
        (3, "dropped"),
    ]
    assert "Google" in state.letter.rejected[0].verdict.reason
    assert "Google" not in " ".join(entry.model_dump_json() for entry in run.activity)


async def test_letter_without_a_true_sentence_fails(harness: type[GraphHarness]) -> None:
    run = await finish_cv(harness, make_letter(PLANTED), RewrittenClaims(claims=[]))

    with pytest.raises(LLMOutputError):
        await run.ask_for_letter()

    state = await run.state()
    assert state.letter.document is None
    assert state.document is not None


async def test_new_cv_removes_the_old_letter(harness: type[GraphHarness]) -> None:
    run = await finish_cv(harness, make_letter(HONEST), judge(c1="supported"), *CV)
    await run.ask_for_letter()

    state = await run.write_again(make_profile())

    assert state.letter is None
    assert await run.waiting_in() == ()
