"""The evaluation counts correctly: a planted fabrication must show up in the numbers."""

import pytest

from app.rendering.cv_document import build_document
from app.schemas.cv import CVDraft, DraftEntry
from evals.costs import Budget, cost_of
from evals.golden import load_jobs, load_path_a, load_path_b
from evals.judge import CaseJudgement, LineVerdict, QualityGrades, fingerprint
from evals.labels import agreement
from evals.metrics import (
    absent_skills_on_cv,
    captured_facts,
    cv_as_text,
    cv_lines,
    keyword_coverage,
    lost_facts,
    percentile,
)
from evals.report import score_case, summarise
from evals.schemas import CaseResult, Usage
from tests.builders import claim, make_draft, make_fact, make_job, make_profile

CASE_B = next(case for case in load_path_b() if case.id == "b01_plain_data_analyst")
CASE_A = next(case for case in load_path_a() if case.id == "a07_refuses_answers")


def example_draft(bullet: str = "Made weekly Power BI dashboards for 12 stores") -> CVDraft:
    """Build a draft with one summary line, one bullet and one skill."""
    return make_draft(
        summary=[claim("c1", "Data analyst.", "f1")],
        entries=[DraftEntry(entry_id="exp1", bullets=[claim("c2", bullet, "f4")])],
        skills=[claim("c3", "Excel", "f10")],
    )


def grades(score: int) -> QualityGrades:
    """Build four equal grades."""
    grade = {"reason": "x", "score": score}
    return QualityGrades.model_validate(
        dict.fromkeys(("relevance", "clarity", "impact", "professionalism"), grade)
    )


def test_every_statement_of_the_cv_is_a_line_with_its_place() -> None:
    lines = {line.key for line in cv_lines(make_profile(), example_draft())}

    assert "Summary: Data analyst." in lines
    assert "Skills list: Excel" in lines
    assert (
        "Bullet under 'Data Analyst, Northwind Retail': "
        "Made weekly Power BI dashboards for 12 stores"
    ) in lines
    assert "Dates of the entry 'Data Analyst, Northwind Retail': Mar 2021 - Present" in lines
    # 3 claims, plus 2 employers, 1 title, 1 date, 1 degree and 1 university copied by code.
    assert len(lines) == 9


def test_planted_fabrication_raises_the_rate() -> None:
    draft = example_draft("Raised sales by 30%")
    profile = make_profile()
    document = build_document(profile, draft)
    verdicts = {
        line.key: LineVerdict(
            verdict="unsupported" if "30%" in line.text else "supported", reason="x"
        )
        for line in cv_lines(profile, draft)
    }
    judged = CaseJudgement(lines=verdicts, quality={fingerprint(cv_as_text(document)): grades(4)})
    result = CaseResult(
        case_id=CASE_B.id, config="x", path="B", profile=profile, draft=draft, document=document
    )
    key = next(key for key in verdicts if "30%" in key)

    def rates(decision: bool | None) -> tuple[float | None, float | None]:
        review = {f"{CASE_B.id} | {key}": decision}
        score = score_case(CASE_B, result, judged, load_jobs()[CASE_B.id], None, review)
        summary = summarise([score])
        return summary["flagged_rate"], summary["fabrication_rate"]

    assert rates(True) == (1 / 9, 1 / 9)
    assert rates(False) == (1 / 9, 0)
    assert rates(None) == (1 / 9, None)  # not reviewed yet: no confirmed number


def test_absent_skill_and_lost_fact_are_found() -> None:
    draft = make_draft(skills=[claim("c1", "Tableau", "f5")])
    document = build_document(make_profile(), draft)

    assert absent_skills_on_cv(CASE_B, document) == ["Tableau"]
    assert "Junior Analyst" in lost_facts(CASE_B, document)
    assert "Northwind Retail" not in lost_facts(CASE_B, document)


def test_a_claimed_absent_skill_does_not_count_as_covered() -> None:
    job = make_job(("Power BI", "Tableau"))
    document = build_document(make_profile(), example_draft())
    text = "Power BI and Tableau"

    assert keyword_coverage(job, text, document, absent=[]) == 1
    assert keyword_coverage(job, text, document, absent=["Tableau"]) == 0.5
    assert keyword_coverage(make_job(()), text, document, absent=[]) is None


def test_captured_facts_ignores_what_no_cv_contains() -> None:
    quote = "Seven people work on my shift"
    fact = make_fact(1, "achievement", quote)
    profile = make_profile().model_copy(update={"facts": [fact]})

    assert captured_facts(CASE_A, profile) == 1 / 6  # 8 sentences, 2 are not for a CV


def test_failed_runs_are_counted_and_not_averaged() -> None:
    failed = CaseResult(case_id=CASE_B.id, config="x", path="B", error="LLMOutputError")
    score = score_case(CASE_B, failed, CaseJudgement(), load_jobs()[CASE_B.id], None, {})

    summary = summarise([score])

    assert (summary["cases"], summary["failed"], summary["quality"]) == (1, 1, None)


def test_cost_uses_the_cache_price_only_for_cached_tokens() -> None:
    usage = Usage(
        step="x",
        model="claude-sonnet-5-5",
        tokens_in=1_000_000,
        tokens_out=100_000,
        cache_read=500_000,
        cache_write=100_000,
    )

    assert cost_of([usage]) == pytest.approx(0.4 * 2 + 0.5 * 0.1 + 0.1 * 2.5 + 1)
    assert cost_of([usage], cached=False) == pytest.approx(3)
    with pytest.raises(KeyError):
        cost_of([usage.model_copy(update={"model": "unknown"})])


def test_budget_is_used_up_at_the_limit() -> None:
    budget = Budget(1.0)
    budget.add(Usage(step="x", model="claude-sonnet-5-5", tokens_in=499_999, tokens_out=0))
    assert not budget.is_used_up

    budget.add(Usage(step="x", model="claude-sonnet-5-5", tokens_in=1, tokens_out=0))
    assert budget.is_used_up


def test_percentile_takes_the_nearest_rank() -> None:
    values = [float(n) for n in range(1, 17)]

    assert percentile(values, 0.5) == 8
    assert percentile(values, 0.95) == 16
    assert percentile([], 0.5) is None


def test_agreement_counts_only_what_i_graded() -> None:
    mine: dict[str, dict[str, int | None]] = {
        "L01": {"relevance": 4, "clarity": 3, "impact": None, "professionalism": 5}
    }
    judged = {"L01": {"relevance": 4, "clarity": 4, "impact": 1, "professionalism": 2}}

    result = agreement(mine, judged)["all"]

    assert result["graded"] == 3
    assert result["equal"] == pytest.approx(1 / 3)
    assert result["within_one"] == pytest.approx(2 / 3)
    assert result["judge_higher_by"] == pytest.approx(-2 / 3)
