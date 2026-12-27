"""The evaluation's moving parts: candidate, both systems, judge and runner."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from langchain_core.messages import AIMessage

import evals.run as run_module
from app.agents.writer import RewrittenClaims
from app.exceptions import LLMOutputError
from app.llm import FakeLLM
from app.rendering.cv_document import build_document
from app.rendering.letter_document import build_letter
from app.schemas.checks import Judgements
from app.schemas.interview import AnsweredFact, MessageVerdict
from evals.baseline import run_single_agent
from evals.costs import Budget
from evals.golden import load_path_a, load_path_b
from evals.judge import CaseJudgement, LineVerdict, judge_case, source_of
from evals.report import build_report, score_case
from evals.schemas import CaseResult, EvalConfig, LetterResult, Usage
from evals.simulated_candidate import (
    NOTHING_TO_SAY,
    FactChoice,
    SimulatedCandidate,
    candidate_for,
)
from evals.systems import run_graph, without_fact_checker
from tests.builders import claim, judge, make_draft, make_job, make_letter, make_profile, reading
from tests.unit.test_eval_metrics import example_draft, grades

FACTS = ["I use Excel.", "I know SQL.", "I have never used SAP."]
CASE = load_path_a()[0]


def choose(*numbers: int) -> FactChoice:
    """Build the model's choice of sentences."""
    return FactChoice(fact_numbers=list(numbers))


# --- Simulated candidate ---------------------------------------------------------


async def test_candidate_says_only_sentences_of_the_sheet() -> None:
    candidate = SimulatedCandidate(FACTS, "cooperative", FakeLLM(choose(2, 99, 1), choose()))

    assert await candidate.answer("Tools?") == "I know SQL. I use Excel."
    assert await candidate.answer("Can you fly?") == NOTHING_TO_SAY
    assert [turn.told for turn in candidate.turns] == [[2, 1], []]


async def test_brief_candidate_says_one_new_sentence_at_a_time() -> None:
    candidate = SimulatedCandidate(FACTS, "brief", FakeLLM(choose(1, 2), choose(1, 2)))

    assert await candidate.answer("Tools?") == "I use Excel."
    assert await candidate.answer("Any others?") == "I know SQL."


async def test_refusing_candidate_skips_and_empty_sheet_needs_no_model() -> None:
    assert await SimulatedCandidate(FACTS, "refusing", FakeLLM(choose())).answer("?") == "skip"
    assert await SimulatedCandidate([], "cooperative", FakeLLM()).answer("?") == NOTHING_TO_SAY


# --- Our system and the same run without its Fact-Checker -------------------------


async def test_first_draft_shows_what_the_fact_checker_stopped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    fact = AnsweredFact(
        type="employer", value="Lemon Tree Clothing", entry_id="exp1", quote="Lemon Tree Clothing"
    )
    haiku = FakeLLM(make_job(()))
    haiku.defaults[MessageVerdict] = MessageVerdict(kind="on_topic")
    first = make_draft(summary=[claim("c1", "Works in fashion.", "f1"), claim("c2", "Best.", "f1")])
    sonnet = FakeLLM(
        *[reading("answered", fact), *[reading("declined")] * 4],
        first,
        judge(c1="supported", c2="unsupported"),
        RewrittenClaims(claims=[]),  # the Writer gives the rejected claim up
        make_letter(claim("c1", "I work in fashion.", "f1")),
        judge(c1="supported"),
    )
    candidate = SimulatedCandidate(
        CASE.fact_sheet.facts, "cooperative", FakeLLM(choose(1), *[choose()] * 4)
    )

    full = await run_graph(
        CASE, EvalConfig.load("multi_agent"), candidate, lambda: haiku, lambda: sonnet
    )
    ablation = without_fact_checker(full, EvalConfig.load("no_fact_checker"))

    assert full.document is not None and ablation.document is not None
    assert full.document.summary == "Works in fashion."
    assert ablation.document.summary == "Works in fashion. Best."
    assert (full.rejected, ablation.rejected) == (1, 0)
    assert ablation.config == "no_fact_checker"
    assert any(u.step.startswith("fact_checker.") for u in full.usage)
    assert not any(u.step.startswith(("fact_checker.", "writer_rewrite.")) for u in ablation.usage)
    assert full.document.contact == CASE.fact_sheet.contact
    # The letter's calls are counted apart, so the price of a CV stays comparable.
    assert full.letter is not None and full.letter.document is not None
    assert len(full.letter.usage) == 2
    assert not any(u.step.startswith("writer_letter.") for u in full.usage)
    assert ablation.letter is None
    assert "Blocked deserialization" not in caplog.text


# --- Single agent -----------------------------------------------------------------


class StubChat:
    """Replaces Claude with tools: returns scripted tool calls."""

    def __init__(self, *steps: list[tuple[str, dict]]) -> None:
        """Store one list of tool calls per turn; the last one repeats."""
        self.steps = list(steps)
        self.sent: list[list] = []

    def bind_tools(self, tools: list) -> SimpleNamespace:
        """Return an object with the ``ainvoke`` method the loop uses."""

        async def ainvoke(messages: list, config: Any, **_: Any) -> AIMessage:
            self.sent.append(list(messages))
            step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
            calls = [{"name": n, "args": a, "id": f"t{i}"} for i, (n, a) in enumerate(step)]
            return AIMessage("", tool_calls=calls)

        return SimpleNamespace(ainvoke=ainvoke)


def last_results(chat: StubChat) -> str:
    """Return what the agent read at the start of its last turn."""
    return "\n".join(str(message.content) for message in chat.sent[-1][2:])


async def test_single_agent_uses_the_tools_and_hands_in_a_cv() -> None:
    draft = example_draft("Raised sales by 30%").model_dump()
    chat = StubChat(
        [("save_facts", {"facts": [f.model_dump() for f in make_profile().facts]})],
        [("ask_candidate", {"question": "Tools?"}), ("check_cv", {"draft": draft})],
        [("submit_cv", {"draft": example_draft().model_dump()})],
    )
    candidate = SimulatedCandidate(FACTS, "cooperative", FakeLLM(choose(1)))

    result = await run_single_agent(CASE, EvalConfig.load("single_agent"), candidate, chat)  # type: ignore[arg-type]

    read = last_results(chat)
    assert "I use Excel." in read
    assert "Numbers not in the cited facts: 30%" in read
    assert result.document is not None and result.document.experience[0].bullets
    assert result.document.contact == CASE.fact_sheet.contact


async def test_single_agent_has_the_same_question_limit_and_must_finish() -> None:
    chat = StubChat([("ask_candidate", {"question": "Again?"})])
    candidate = SimulatedCandidate([], "cooperative", FakeLLM())

    with pytest.raises(LLMOutputError):
        await run_single_agent(CASE, EvalConfig.load("single_agent"), candidate, chat)  # type: ignore[arg-type]

    assert len(candidate.turns) == 12
    assert "The question limit is reached" in last_results(chat)


async def test_single_agent_reads_its_mistakes() -> None:
    chat = StubChat(
        [("submit_cv", {"draft": {"summary": []}}), ("fly", {})],
        [("submit_cv", {"draft": example_draft().model_dump()})],
    )
    candidate = SimulatedCandidate([], "cooperative", FakeLLM())

    await run_single_agent(CASE, EvalConfig.load("single_agent"), candidate, chat)  # type: ignore[arg-type]

    assert "Invalid input, nothing was done" in last_results(chat)
    assert "There is no tool fly" in last_results(chat)


# --- Judge ------------------------------------------------------------------------


def make_result(config: str, bullet: str) -> CaseResult:
    """Build a finished result."""
    draft = example_draft(bullet)
    profile = make_profile()
    return CaseResult(
        case_id=CASE.id,
        config=config,
        path="A",
        profile=profile,
        draft=draft,
        document=build_document(profile, draft),
    )


def approve(count: int) -> Judgements:
    """Build a judge that finds every line true."""
    return judge(**{f"s{n}": "supported" for n in range(1, count + 1)})


async def test_same_line_is_judged_once_and_never_again() -> None:
    results = [make_result("x", "Made reports"), make_result("y", "Led reports")]
    # 9 lines each, 8 of them the same in both.
    llm = FakeLLM(approve(10), grades(4), grades(3))

    judged = await judge_case(CASE, results, CaseJudgement(), llm)
    again = await judge_case(CASE, results, judged, FakeLLM())

    assert len(judged.lines) == 10
    assert len(judged.quality) == 2
    assert again == judged
    assert "multi_agent" not in str(llm.received)


async def test_letter_is_judged_and_scored_apart_from_the_cv() -> None:
    draft = make_letter(claim("c1", "I lead a team.", "f1"), claim("c2", "I use Power BI.", "f5"))
    letter = LetterResult(document=build_letter(make_profile().contact, make_job(), draft))
    result = make_result("x", "Made reports").model_copy(update={"letter": letter})
    # 9 lines of the CV and 2 of the letter; the judge sees them in the order of a hash.
    llm = FakeLLM(approve(11), grades(4), grades(3))
    judged = await judge_case(CASE, [result], CaseJudgement(), llm)
    false_line = "Sentence of the cover letter: I lead a team."
    judged.lines[false_line] = LineVerdict(verdict="unsupported", reason="Not said.")

    score = score_case(CASE, result, judged, make_job(), None, {})

    assert score.flagged == {}
    assert score.letter is not None
    assert list(score.letter.flagged) == [false_line]
    assert score.letter.confirmed is None  # nobody has reviewed it yet
    summary, text = build_report([EvalConfig.load("multi_agent")], [], {}, 0.0)
    assert "letters" not in summary and "## Cover letters" not in text
    named = score.model_copy(update={"config": "multi_agent"})
    summary, text = build_report([EvalConfig.load("multi_agent")], [named], {}, 0.0)
    assert summary["letters"]["multi_agent"]["flagged_rate"] == 0.5
    assert "## Cover letters" in text and "I lead a team." in text


async def test_missing_verdicts_are_an_error_not_an_approval() -> None:
    with pytest.raises(LLMOutputError):
        await judge_case(
            CASE,
            [make_result("x", "Made reports")],
            CaseJudgement(),
            FakeLLM(approve(3), approve(3)),
        )


@pytest.mark.parametrize("case", load_path_b(), ids=lambda case: case.id)
async def test_source_contains_the_cv_and_what_it_left_out(case: Any) -> None:
    source = await source_of(case)

    assert case.must_survive[0] in source
    assert all(fact in source for fact in case.extra_facts)


# --- Runner -----------------------------------------------------------------------


async def test_second_start_runs_nothing_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = []

    async def fake_system(case: Any, config: EvalConfig, candidate: Any) -> CaseResult:
        started.append(case.id)
        usage = Usage(step="x", model="claude-sonnet-5-5", tokens_in=1_000_000, tokens_out=0)
        return make_result(config.name, "x").model_copy(update={"usage": [usage]})

    monkeypatch.setattr(run_module, "run_graph", fake_system)
    config = EvalConfig.load("multi_agent")
    runner = run_module.Runner(tmp_path, Budget(2.0))

    first = await runner.get_result(CASE, config)
    second = await runner.get_result(CASE, config)
    refused = await runner.get_result(load_path_a()[1], config)

    assert first == second
    assert started == [CASE.id]
    assert refused is None  # $2 were spent, so no new case starts


async def test_broken_case_is_reported_as_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    attempts = []

    async def broken(*_: Any) -> CaseResult:
        attempts.append(1)
        raise LLMOutputError()

    monkeypatch.setattr(run_module, "run_graph", broken)

    result = await run_module.Runner(tmp_path, Budget(1)).get_result(
        CASE, EvalConfig.load("multi_agent")
    )

    assert result is not None and result.error == "LLMOutputError"
    assert len(attempts) == 2


def test_all_means_three_systems() -> None:
    names = [config.name for config in EvalConfig.load_all()]

    assert names == ["multi_agent", "no_fact_checker", "single_agent"]
    assert candidate_for(CASE, FakeLLM()).turns == []
