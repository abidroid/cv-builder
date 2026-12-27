"""Run the whole evaluation with one command.

``uv run python -m evals.run --config all`` runs every configuration on every golden
case, lets the judge look at the results and writes the report. Each result is saved
as soon as it exists: a second start continues where the first one stopped and pays
only for what is missing.
"""

import argparse
import asyncio
import json
import logging
from datetime import date
from pathlib import Path

from app.exceptions import DomainError
from app.llm import judge as create_judge
from app.observability import setup_tracing, shutdown_tracing
from app.rendering.cv_document import build_document, draft_from_facts
from evals.baseline import run_single_agent
from evals.costs import Budget
from evals.golden import PathACase, PathBCase, load_jobs, load_path_a, load_path_b
from evals.judge import CaseJudgement, judge_case
from evals.labels import load_agreement
from evals.langfuse_sync import upload
from evals.report import CaseScore, build_report, load_review, score_case, update_review
from evals.schemas import CaseResult, EvalConfig, Usage
from evals.simulated_candidate import candidate_for, to_usage
from evals.systems import run_graph, without_fact_checker

RESULTS_DIR = Path(__file__).parent / "results"
# More would hit the rate limits, and waiting for them would falsify the latency.
_AT_THE_SAME_TIME = 4

logger = logging.getLogger("evals")


class Runner:
    """One evaluation run and its folder."""

    def __init__(self, folder: Path, budget: Budget) -> None:
        """Prepare the folder.

        Args:
            folder: ``evals/results/<date>``; may hold results of an earlier start.
            budget: Stops the run when it gets too expensive.
        """
        self.folder = folder
        self.budget = budget
        self._slots = asyncio.Semaphore(_AT_THE_SAME_TIME)

    def load(self, config: str, case_id: str) -> CaseResult | None:
        """Read a saved result, or None if there is none."""
        file = self.folder / config / f"{case_id}.json"
        return CaseResult.model_validate_json(file.read_text("utf-8")) if file.exists() else None

    def save(self, result: CaseResult) -> None:
        """Write a result to its file."""
        file = self.folder / result.config / f"{result.case_id}.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(result.model_dump_json(indent=1) + "\n", "utf-8")

    async def get_result(
        self, case: PathACase | PathBCase, config: EvalConfig
    ) -> CaseResult | None:
        """Take the saved result or run the system.

        Args:
            case: The golden case.
            config: The system.

        Returns:
            The result, with ``error`` set if it failed twice; None if the budget was
            used up before it could start.
        """
        saved = self.load(config.name, case.id)
        if saved and not saved.error:
            return saved
        if config.first_draft_of:
            full = await self.get_result(case, EvalConfig.load(config.first_draft_of))
            if full is None:
                return None
            result = without_fact_checker(full, config)
            self.save(result)
            return result

        async with self._slots:
            if self.budget.is_used_up:
                logger.warning("Budget used up: %s %s not started", config.name, case.id)
                return None
            result = await self._run(case, config)
        self.save(result)
        return result

    async def _run(self, case: PathACase | PathBCase, config: EvalConfig) -> CaseResult:
        """Run one case, a second time if the first attempt failed."""
        system = run_graph if config.system == "graph" else run_single_agent
        error = ""
        for _ in range(2):
            candidate = candidate_for(case)
            try:
                result = await system(case, config, candidate)
            except Exception as exc:  # one broken case must not lose the others
                error = type(exc).__name__
                logger.warning("%s %s failed: %s", config.name, case.id, error, exc_info=True)
                continue
            self.budget.add(*_all_usage(result))
            logger.info(
                "%s %s done in %.0f s; spent $%.2f",
                config.name,
                case.id,
                result.seconds,
                self.budget.spent,
            )
            return result
        path = "A" if isinstance(case, PathACase) else "B"
        return CaseResult(case_id=case.id, config=config.name, path=path, error=error)

    async def judge(
        self, case: PathACase | PathBCase, results: list[CaseResult]
    ) -> tuple[CaseJudgement, list[Usage]]:
        """Judge what is new for one case and save it.

        Args:
            case: The golden case.
            results: The results of all configurations for it.

        Returns:
            All judgements about the case and what the new ones cost.
        """
        file = self.folder / "judge" / f"{case.id}.json"
        known = CaseJudgement()
        if file.exists():
            known = CaseJudgement.model_validate_json(file.read_text("utf-8"))
        llm = create_judge()
        async with self._slots:
            judged = await judge_case(case, [r for r in results if not r.error], known, llm)
        if llm.calls:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(judged.model_dump_json(indent=1) + "\n", "utf-8")
        usage = [to_usage(call) for call in llm.calls]
        self.budget.add(*usage)
        return judged, usage


async def original_cv(case: PathBCase, result: CaseResult | None) -> CaseResult | None:
    """Rebuild the uploaded CV from the original facts, for the numbers "before".

    Args:
        case: The golden case.
        result: The full system's run, which parsed the CV.

    Returns:
        The original in the form of a result; None if that run is missing.
    """
    if result is None or result.profile is None:
        return None
    facts = [fact for fact in result.profile.facts if fact.source == "cv_section"]
    profile = result.profile.model_copy(update={"facts": facts})
    draft = draft_from_facts(profile)
    return CaseResult(
        case_id=case.id,
        config="original",
        path="B",
        profile=profile,
        draft=draft,
        document=build_document(profile, draft),
    )


async def evaluate(
    configs: list[EvalConfig], case_ids: list[str], folder: Path, max_cost: float
) -> list[CaseScore]:
    """Run, judge, score and report.

    Args:
        configs: The systems to compare.
        case_ids: Only these cases; empty means all.
        folder: Where results are kept.
        max_cost: US dollars after which no new case starts.

    Returns:
        One score per configuration and case.
    """
    runner = Runner(folder, Budget(max_cost))
    jobs = load_jobs()
    cases = [
        case for case in [*load_path_a(), *load_path_b()] if not case_ids or case.id in case_ids
    ]

    async def one_case(case: PathACase | PathBCase) -> tuple:
        # One after the other, because `no_fact_checker` reuses the result of `multi_agent`.
        wanted = [c for c in configs if not c.cases or case.id in c.cases]
        results = [r for c in wanted if (r := await runner.get_result(case, c)) is not None]
        judged, usage = await runner.judge(case, results)
        return case, results, judged, usage

    finished = await asyncio.gather(*(one_case(case) for case in cases))
    review = load_review(folder)
    scores, judgements = [], {}
    for case, results, judged, usage in finished:
        judgements[case.id] = judged
        before = None
        if isinstance(case, PathBCase):
            full = next((r for r in results if r.config != "single_agent"), None)
            before = await original_cv(case, full)
        for result in results:
            scores.append(score_case(case, result, judged, jobs[case.id], before, review))
        _add_judge_cost(folder, usage)

    update_review(folder, scores)
    agreement = load_agreement(judgements)
    spent = _total_cost(folder, configs)
    summary, text = build_report(configs, scores, agreement, spent)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", "utf-8")
    (folder / "scores.json").write_text(
        json.dumps([s.model_dump() for s in scores], indent=1, ensure_ascii=False) + "\n", "utf-8"
    )
    (folder / "report.md").write_text(text, "utf-8")
    return scores


def _add_judge_cost(folder: Path, usage: list[Usage]) -> None:
    """Append the judge's new calls to its own cost file."""
    if not usage:
        return
    with (folder / "judge" / "usage.jsonl").open("a", encoding="utf-8") as file:
        file.writelines(call.model_dump_json() + "\n" for call in usage)


def _all_usage(result: CaseResult) -> list[Usage]:
    """List every call that producing a result needed, except the judge's."""
    letter = result.letter.usage if result.letter else []
    return [*result.usage, *result.candidate_usage, *letter]


def _total_cost(folder: Path, configs: list[EvalConfig]) -> float:
    """Add up what the saved results cost, however many starts it took."""
    budget = Budget(0)
    for config in configs:
        if config.first_draft_of:
            continue  # its calls are part of the full run
        for file in (folder / config.name).glob("*.json"):
            result = CaseResult.model_validate_json(file.read_text("utf-8"))
            budget.add(*_all_usage(result))
    judge_usage = folder / "judge" / "usage.jsonl"
    if judge_usage.exists():
        lines = judge_usage.read_text("utf-8").splitlines()
        budget.add(*(Usage.model_validate_json(line) for line in lines))
    return budget.spent


def main() -> None:
    """Read the command line and run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="all", help="all, or the name of one file in configs/")
    parser.add_argument("--cases", nargs="*", default=[], help="only these case ids")
    parser.add_argument("--out", default=date.today().isoformat(), help="folder in evals/results/")
    parser.add_argument("--max-cost", type=float, default=5.0, help="US dollars per start")
    parser.add_argument("--no-langfuse", action="store_true", help="do not upload the scores")
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")
    logger.setLevel(logging.INFO)
    configs = EvalConfig.load_all() if args.config == "all" else [EvalConfig.load(args.config)]
    folder = RESULTS_DIR / args.out
    folder.mkdir(parents=True, exist_ok=True)
    setup_tracing(environment="evaluation")
    try:
        scores = asyncio.run(evaluate(configs, args.cases, folder, args.max_cost))
        if not args.no_langfuse:
            upload(scores, run_name=args.out)
    except DomainError as exc:
        # The judge is unreachable: all CVs are saved, so simply start again.
        raise SystemExit(f"Stopped: {exc}. Start the same command again to continue.") from None
    finally:
        shutdown_tracing()
    print(f"Report: {folder / 'report.md'}")


if __name__ == "__main__":
    main()
