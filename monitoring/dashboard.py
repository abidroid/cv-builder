"""Create or update the Langfuse dashboard: ``uv run python -m monitoring.dashboard``.

As code, so that it can be built again in another project and every number on it can be
explained. Langfuse calls this part of its API unstable; if it changes, only this file
is affected. A second start updates the same dashboard, so its address stays the same.
"""

from dataclasses import dataclass, field

from langfuse import get_client
from langfuse.api.unstable.dashboard_widgets.types import (
    DashboardWidgetChartConfigInput,
    DashboardWidgetChartType,
    DashboardWidgetDimension,
    DashboardWidgetFilter,
    DashboardWidgetMetric,
    DashboardWidgetView,
)
from langfuse.api.unstable.dashboards.types import CreateDashboardPlacementRequest_Widget

from app.observability import setup_tracing
from monitoring.metrics import AGENT_STEPS, MODEL_CALLS, PATHS, Row, any_of

NAME = "CV Builder: agents"
_BARS, _TABLE = "HORIZONTAL_BAR", "PIVOT_TABLE"
# Without the calls from before `NAMED_SINCE`: one huge bar would hide the agents.
_OLD_NAME = {**any_of("name", ["ChatAnthropic"]), "operator": "none of"}
_NAMED_CALLS = [*MODEL_CALLS, _OLD_NAME]
_PATH_CALLS = [*MODEL_CALLS, any_of("tags", list(PATHS))]


@dataclass(frozen=True)
class Widget:
    """One chart.

    Attributes:
        metrics: Pairs of measure and aggregation.
        dimensions: Group by these columns.
        filters: Only these records.
        place: Column, row, width and height in a grid of 12 columns. A table must be
            high enough for its rows, or the next widget covers them.
    """

    name: str
    description: str
    chart: str
    metrics: list[tuple[str, str]]
    place: tuple[int, int, int, int]
    dimensions: list[str] = field(default_factory=lambda: ["name"])
    filters: list[Row] = field(default_factory=lambda: _NAMED_CALLS)


WIDGETS = [
    Widget("Latency p50 per agent step", "Half of the calls were faster (ms)", _BARS,
           [("latency", "p50")], (0, 0, 6, 6)),
    Widget("Latency p95 per agent step", "Only 1 in 20 calls was slower (ms)", _BARS,
           [("latency", "p95")], (6, 0, 6, 6)),
    Widget("Tokens per agent step", "Input and output tokens", _TABLE,
           [("inputTokens", "sum"), ("outputTokens", "sum"), ("count", "count")],
           (0, 6, 6, 9)),
    Widget("Cost per agent step", "US dollars", _BARS, [("totalCost", "sum")], (6, 6, 6, 9)),
    Widget("Latency, tokens and cost per path", "path-A: from scratch, path-B: optimise a CV",
           _TABLE, [("latency", "p50"), ("latency", "p95"), ("totalTokens", "sum"),
                    ("totalCost", "sum")], (0, 15, 12, 5), ["tags"], _PATH_CALLS),
    Widget("Finished CVs per path", "Divide the cost per path by this: cost per CV", _BARS,
           [("count", "count")], (0, 20, 6, 6), ["tags"],
           [MODEL_CALLS[0], any_of("name", ["finish"])]),
    Widget("Steps per agent and level", "ERROR against DEFAULT gives the error rate", _TABLE,
           [("count", "count")], (6, 20, 6, 18), ["name", "level"], AGENT_STEPS),
    Widget("Failed steps per path", "Empty is good", _BARS, [("count", "count")],
           (0, 26, 6, 6), ["tags"],
           [any_of("level", ["ERROR"]), *AGENT_STEPS]),
    Widget("Rewrites asked for by the Fact-Checker", "Rises when the Writer invents more", _BARS,
           [("count", "count")], (0, 32, 6, 6), ["name"],
           [MODEL_CALLS[0], any_of("name", ["rewrite_claims", "rewrite_letter"])]),
]  # fmt: skip


def main() -> None:
    """Create what is missing and update what exists; widgets are found by their name."""
    setup_tracing()  # reads the keys from .env
    api = get_client().api.unstable
    boards = api.dashboards.list(limit=100).data
    board = next((board for board in boards if board.name == NAME), None)
    if board is None:
        board = api.dashboards.create(name=NAME, description="Per agent step and per path")
    placed = {
        api.dashboard_widgets.get(item.widget_id).name: item
        for item in api.dashboards.get(board.id).definition.widgets
        if item.type == "widget"
    }
    for widget in WIDGETS:
        content = {
            "description": widget.description,
            "dimensions": [DashboardWidgetDimension(field=name) for name in widget.dimensions],
            "metrics": [DashboardWidgetMetric(measure=m, agg=a) for m, a in widget.metrics],
            "filters": [DashboardWidgetFilter(**item) for item in widget.filters],
            "chart_type": DashboardWidgetChartType(widget.chart),
            "chart_config": DashboardWidgetChartConfigInput(row_limit=20),
        }
        x, y, width, height = widget.place
        place = {"x": x, "y": y, "width": width, "height": height}
        if known := placed.get(widget.name):
            api.dashboard_widgets.update(known.widget_id, **content)
            api.dashboards.update_placement(board.id, known.id, **place)
            continue
        created = api.dashboard_widgets.create(
            name=widget.name, view=DashboardWidgetView.OBSERVATIONS, **content
        )
        api.dashboards.add_placement(
            board.id,
            request=CreateDashboardPlacementRequest_Widget(widget_id=created.id, **place),
        )
    print(f'"{NAME}" is up to date: {len(WIDGETS)} widgets. Open it under Dashboards.')


if __name__ == "__main__":
    main()
