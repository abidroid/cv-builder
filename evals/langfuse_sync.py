"""Copy the golden set and the scores to Langfuse, to compare runs in its dashboard.

The files in ``evals/results`` remain the source; Langfuse only shows them. Without
keys nothing happens. The golden set is synthetic, so uploading it is safe.
"""

import logging
from typing import Any

from langfuse import Langfuse, get_client
from langfuse.experiment import Evaluation

from app.config import settings
from evals.golden import load_path_a, load_path_b
from evals.report import CaseScore

DATASET = "cv-builder-golden-set"

logger = logging.getLogger("evals")


def upload(scores: list[CaseScore], run_name: str) -> None:
    """Create or update the dataset and add one experiment run per configuration.

    Args:
        scores: The scores of all configurations.
        run_name: Usually the date; the configuration is added to it.
    """
    if settings.langfuse_public_key is None or settings.langfuse_secret_key is None:
        logger.info("Langfuse upload skipped: no keys")
        return
    client = get_client()
    client.create_dataset(name=DATASET, description="16 invented cases, see evals/cases")
    for case in [*load_path_a(), *load_path_b()]:
        client.create_dataset_item(
            dataset_name=DATASET,
            id=case.id,  # the same id updates the item instead of adding a second one
            input={"case": case.id, "job_description": case.jd},
            expected_output={"fit": case.expected_fit, "absent_skills": case.absent},
            metadata={"title": case.title, "tags": case.tags},
        )
    items = {item.id: item for item in client.get_dataset(DATASET).items}
    for config in dict.fromkeys(score.config for score in scores):
        found = {s.case_id: s for s in scores if s.config == config and not s.failed}
        _upload_run(client, f"{run_name} {config}", found, items)


def _upload_run(
    client: Langfuse, name: str, scores: dict[str, CaseScore], items: dict[str, Any]
) -> None:
    """Add the finished scores of one configuration as an experiment.

    Args:
        client: The Langfuse connection.
        name: Name of the run.
        scores: Case id -> score.
        items: Case id -> dataset item.
    """

    def look_up(*, item: Any, **_: Any) -> str:
        return item.id  # the CV exists already; nothing is generated again

    def evaluate(*, output: str, **_: Any) -> list[Evaluation]:
        return [Evaluation(name=n, value=v) for n, v in _numbers(scores[output]).items()]

    client.run_experiment(
        name=DATASET,
        run_name=name,
        data=[items[case_id] for case_id in scores],
        task=look_up,
        evaluators=[evaluate],
        max_concurrency=4,
    )


def _numbers(score: CaseScore) -> dict[str, float]:
    """Pick the numbers worth comparing in the dashboard."""
    numbers = {
        "flagged_rate": len(score.flagged) / score.lines,
        "fact_preservation": score.kept,
        "keyword_coverage": score.coverage,
        "facts_captured": score.captured,
        "cv_quality": sum(score.grades.values()) / len(score.grades),
        "cost_usd": score.cost,
        "seconds": score.seconds,
    }
    if score.letter and not score.letter.failed:
        numbers["letter_flagged_rate"] = len(score.letter.flagged) / score.letter.lines
        numbers["letter_quality"] = sum(score.letter.grades.values()) / len(score.letter.grades)
        numbers["letter_cost_usd"] = score.letter.cost
    return {name: value for name, value in numbers.items() if value is not None}
