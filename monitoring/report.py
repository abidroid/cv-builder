"""Write the monitoring report: ``uv run python -m monitoring.report``.

It holds what the dashboard shows, plus the two numbers a dashboard widget cannot
calculate because they divide one count by another: cost per CV and error rate.
"""

import argparse
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from langfuse import Langfuse, get_client

from app.observability import setup_tracing
from monitoring.metrics import (
    AGENT_STEPS,
    AGENTS,
    ENVIRONMENTS,
    MODEL_CALLS,
    NAMED_SINCE,
    NODES,
    PATHS,
    Row,
    agent_of,
    any_of,
    number,
    path_of,
    query,
)

REPORT = Path(__file__).parents[1] / "docs" / "evidence" / "monitoring-report.md"
_LATENCY = [("latency", "p50"), ("latency", "p95")]
_USAGE = [
    ("count", "count"),
    ("inputTokens", "sum"),
    ("outputTokens", "sum"),
    ("totalCost", "sum"),
]


def table(head: list[str], rows: list[list[str]]) -> str:
    """Write a Markdown table; the first column is text, the others are numbers."""
    lines = ["| " + " | ".join(head) + " |", "| --- |" + " ---: |" * (len(head) - 1)]
    return "\n".join([*lines, *("| " + " | ".join(row) + " |" for row in rows)])


def error_rates(steps: list[Row], group: Callable[[Row], str | None]) -> dict[str, tuple[int, int]]:
    """Count failed and all steps per group.

    Args:
        steps: Rows with ``level`` and ``count_count``.
        group: Names the group of a row; None leaves the row out.

    Returns:
        Group -> (failed, all).
    """
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for row in steps:
        name = group(row)
        if name is None:
            continue
        count = int(number(row, "count_count"))
        counts[name][0] += count if row["level"] == "ERROR" else 0
        counts[name][1] += count
    return {name: (failed, total) for name, (failed, total) in counts.items()}


def show_errors(rates: dict[str, tuple[int, int]], group: str) -> str:
    """Write "1 of 40 (2.5%)"."""
    failed, total = rates.get(group, (0, 0))
    return f"{failed} of {total} ({failed / total:.1%})" if total else "–"


def cost_per_cv(calls: list[Row], finished: list[Row]) -> dict[str, tuple[int, float]]:
    """Divide the cost of all model calls of a path by its finished CVs.

    Interrupted and failed sessions count too: they cost money and gave no CV.

    Args:
        calls: Rows with ``tags`` and ``sum_totalCost``.
        finished: Rows with ``tags`` and ``count_count`` of the node ``finish``.

    Returns:
        Path tag -> (finished CVs, US dollars per CV). Paths without a CV are left out.
    """
    cost: dict[str | None, float] = defaultdict(float)
    for row in calls:
        cost[path_of(row)] += number(row, "sum_totalCost")
    cvs: dict[str | None, int] = defaultdict(int)
    for row in finished:
        cvs[path_of(row)] += int(number(row, "count_count"))
    return {path: (cvs[path], cost[path] / cvs[path]) for path in PATHS if cvs[path]}


def build_report(client: Langfuse, since: datetime) -> str:
    """Collect the numbers and write them as Markdown.

    Args:
        client: The Langfuse connection.
        since: Only traces from this time on.

    Returns:
        The report.
    """
    by_prompt = query(client, ["name"], [*_USAGE, *_LATENCY], MODEL_CALLS, since)
    by_prompt.sort(key=lambda row: (AGENTS + ["Other"]).index(agent_of(row["name"])))
    by_path = query(client, ["tags"], [*_USAGE, *_LATENCY], MODEL_CALLS, since)
    steps = query(client, ["name", "tags", "level"], [("count", "count")], AGENT_STEPS, since)
    environments = any_of("environment", ENVIRONMENTS)
    finished = query(
        client, ["tags"], [("count", "count")], [environments, any_of("name", ["finish"])], since
    )

    def usage(row: Row) -> list[str]:
        return [
            f"{number(row, 'count_count'):,.0f}",
            f"{number(row, 'p50_latency') / 1000:.1f} s",
            f"{number(row, 'p95_latency') / 1000:.1f} s",
            f"{number(row, 'sum_inputTokens'):,.0f}",
            f"{number(row, 'sum_outputTokens'):,.0f}",
            f"${number(row, 'sum_totalCost'):.3f}",
        ]

    head = ["Calls", "p50", "p95", "Tokens in", "Tokens out", "Cost"]
    agents = error_rates(steps, lambda row: NODES[row["name"]])
    paths = error_rates(steps, path_of)
    costs = cost_per_cv(by_path, finished)
    path_rows = [
        [
            title,
            *(f(costs[path]) if path in costs else "–" for f in (_cvs, _cost)),
            show_errors(paths, path),
        ]
        for path, title in PATHS.items()
    ]
    return "\n".join(
        [
            "# Monitoring report",
            "",
            f"From Langfuse, traces from {since:%d %b %Y %H:%M} UTC to "
            f"{datetime.now(UTC):%d %b %Y %H:%M} UTC, environments: {', '.join(ENVIRONMENTS)}.",
            "Made by `uv run python -m monitoring.report`.",
            "",
            "## Model calls per agent step",
            "",
            table(
                ["Agent", "Prompt", *head],
                [[agent_of(row["name"]), f"`{row['name']}`", *usage(row)] for row in by_prompt],
            ),
            "",
            "## Model calls per path",
            "",
            table(
                ["Path", *head],
                [[PATHS[path], *usage(row)] for row in by_path if (path := path_of(row))],
            ),
            "",
            "## Cost per CV and error rate per path",
            "",
            table(["Path", "Finished CVs", "Cost per CV", "Failed steps"], path_rows),
            "",
            "Cost per CV is the cost of every model call of the path, cover letters and "
            "unfinished sessions included, divided by the finished CVs.",
            "",
            "## Error rate per agent",
            "",
            table(
                ["Agent", "Failed steps"],
                [[agent, show_errors(agents, agent)] for agent in AGENTS if agent in agents],
            ),
            "",
            "A step is one graph node. The guardrail runs inside the Interviewer's step.",
            "",
        ]
    )


def _cvs(entry: tuple[int, float]) -> str:
    """Show the number of finished CVs."""
    return str(entry[0])


def _cost(entry: tuple[int, float]) -> str:
    """Show the dollars per CV."""
    return f"${entry[1]:.3f}"


def main() -> None:
    """Read the command line and write the file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", type=datetime.fromisoformat, default=NAMED_SINCE)
    args = parser.parse_args()
    setup_tracing()  # reads the keys from .env
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(build_report(get_client(), args.since), "utf-8", newline="\n")
    print(f"Report: {REPORT}")


if __name__ == "__main__":
    main()
