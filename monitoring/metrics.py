"""Ask Langfuse for numbers about our traces.

Two kinds of records matter. A *generation* is one model call, named after its prompt
("writer_cv.v2"): it has tokens, cost and latency. A *node span* is one step of the
graph ("write_cv"): it also shows steps that failed before or after the model call.
Traces hold no CV text (see `app/observability.py`), so nothing here is private.
"""

import json
from datetime import UTC, datetime
from typing import Any

from langfuse import Langfuse

# Model calls got their names in this phase; older ones are all called "ChatAnthropic".
NAMED_SINCE = datetime(2026, 12, 27, 12, 10, tzinfo=UTC)
# Not "sdk-experiment": those traces only copy evaluation scores and call no model.
ENVIRONMENTS = ["production", "development", "evaluation"]
PATHS = {"path-A": "A, from scratch", "path-B": "B, optimise a CV"}

# Start of the prompt name -> agent.
_PROMPTS = {
    "analyst_": "Analyst",
    "interviewer_": "Interviewer",
    "writer_": "Writer",
    "fact_checker": "Fact-Checker",
    "guardrail_": "Guardrail",
}
# Graph node -> agent, for the error rate.
NODES = {
    "analyse_job": "Analyst",
    "parse_cv": "Analyst",
    "analyse_gaps": "Analyst",
    "plan_interview": "Interviewer",
    "read_answer": "Interviewer",
    "write_cv": "Writer",
    "rewrite_claims": "Writer",
    "write_letter": "Writer",
    "rewrite_letter": "Writer",
    "check_facts": "Fact-Checker",
    "check_letter": "Fact-Checker",
}
AGENTS = [*dict.fromkeys(_PROMPTS.values())]

Row = dict[str, Any]


def agent_of(prompt: str) -> str:
    """Name the agent that uses a prompt, or "Other"."""
    return next((agent for start, agent in _PROMPTS.items() if prompt.startswith(start)), "Other")


def any_of(column: str, values: list[str]) -> Row:
    """Build a filter: the column has one of these values. ``tags`` is a list itself."""
    kind = "arrayOptions" if column == "tags" else "stringOptions"
    return {"column": column, "operator": "any of", "type": kind, "value": values}


# One model call / one step of an agent, in every environment that runs the product.
MODEL_CALLS = [any_of("environment", ENVIRONMENTS), any_of("type", ["GENERATION"])]
AGENT_STEPS = [any_of("environment", ENVIRONMENTS), any_of("name", list(NODES))]


def query(
    client: Langfuse,
    dimensions: list[str],
    metrics: list[tuple[str, str]],
    filters: list[Row],
    since: datetime,
) -> list[Row]:
    """Count and add up records in Langfuse.

    Args:
        client: The Langfuse connection.
        dimensions: Group by these columns.
        metrics: Pairs of measure and aggregation, e.g. ``("latency", "p95")``.
        filters: Only these records, see `any_of`.
        since: Only records from this time on.

    Returns:
        One row per group; a metric is called ``p95_latency``.
    """
    request = {
        "view": "observations",
        "dimensions": [{"field": name} for name in dimensions],
        "metrics": [{"measure": m, "aggregation": a} for m, a in metrics],
        "filters": filters,
        "fromTimestamp": since.isoformat(),
        "toTimestamp": datetime.now(UTC).isoformat(),
        "config": {"row_limit": 1000},
    }
    return list(client.api.metrics.metrics(query=json.dumps(request)).data)


def path_of(row: Row) -> str | None:
    """Read the path from a row's tags."""
    return next((tag for tag in row["tags"] or [] if tag in PATHS), None)


def number(row: Row, name: str) -> float:
    """Read a metric; Langfuse sends large counts as text and an empty sum as null."""
    return float(row.get(name) or 0)
