"""Create the Langfuse dashboard: ``uv run python -m monitoring.dashboard``.

As code, so that it can be built again in another project and every number on it can be
explained. Langfuse calls this part of its API unstable; if it changes, only this file
is affected. A second start stops instead of making a second dashboard.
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
from monitoring.metrics import AGENT_STEPS, MODEL_CALLS, NODES, PATHS, Row, any_of

NAME = "CV Builder: agents"
_BARS, _TABLE = "HORIZONTAL_BAR", "PIVOT_TABLE"
_PATH_CALLS = [*MODEL_CALLS, any_of("tags", list(PATHS))]


@dataclass(frozen=True)
class Widget:
    """One chart.

    Attributes:
        metrics: Pairs of measure and aggregation.
        dimensions: Group by these columns.
        filters: Only these records.
        width: Out of 12 columns.
    """

    name: str
    description: str
    chart: str
    metrics: list[tuple[str, str]]
    dimensions: list[str] = field(default_factory=lambda: ["name"])
    filters: list[Row] = field(default_factory=lambda: MODEL_CALLS)
    width: int = 6


WIDGETS = [
    Widget("Latency p50 per agent step", "Half of the calls were faster (ms)", _BARS,
           [("latency", "p50")]),
    Widget("Latency p95 per agent step", "Only 1 in 20 calls was slower (ms)", _BARS,
           [("latency", "p95")]),
    Widget("Tokens per agent step", "Input and output tokens", _TABLE,
           [("inputTokens", "sum"), ("outputTokens", "sum"), ("count", "count")]),
    Widget("Cost per agent step", "US dollars", _BARS, [("totalCost", "sum")]),
    Widget("Latency, tokens and cost per path", "path-A: from scratch, path-B: optimise a CV",
           _TABLE, [("latency", "p50"), ("latency", "p95"), ("totalTokens", "sum"),
                    ("totalCost", "sum")], ["tags"], _PATH_CALLS, 12),
    Widget("Finished CVs per path", "Divide the cost per path by this: cost per CV", _BARS,
           [("count", "count")], ["tags"], [MODEL_CALLS[0], any_of("name", ["finish"])]),
    Widget("Steps per agent and level", "ERROR against DEFAULT gives the error rate", _TABLE,
           [("count", "count")], ["name", "level"], AGENT_STEPS),
    Widget("Failed steps per path", "Empty is good", _BARS, [("count", "count")], ["tags"],
           [any_of("level", ["ERROR"]), *AGENT_STEPS]),
    Widget("Rewrites asked for by the Fact-Checker", "Rises when the Writer invents more", _BARS,
           [("count", "count")], ["name"],
           [MODEL_CALLS[0], any_of("name", ["rewrite_claims", "rewrite_letter"])]),
]  # fmt: skip


def main() -> None:
    """Create the widgets and place them two in a row."""
    unknown = {n for w in WIDGETS for f in w.filters if f["column"] == "name" for n in f["value"]}
    assert unknown <= {*NODES, "finish"}, "A widget asks for a graph node that does not exist"
    setup_tracing()  # reads the keys from .env
    api = get_client().api.unstable
    if any(board.name == NAME for board in api.dashboards.list(limit=100).data):
        raise SystemExit(f'"{NAME}" exists already. Delete it in Langfuse to build it again.')

    board = api.dashboards.create(name=NAME, description="Per agent step and per path")
    x = y = 0
    for widget in WIDGETS:
        created = api.dashboard_widgets.create(
            name=widget.name,
            description=widget.description,
            view=DashboardWidgetView.OBSERVATIONS,
            dimensions=[DashboardWidgetDimension(field=name) for name in widget.dimensions],
            metrics=[DashboardWidgetMetric(measure=m, agg=a) for m, a in widget.metrics],
            filters=[DashboardWidgetFilter(**item) for item in widget.filters],
            chart_type=DashboardWidgetChartType(widget.chart),
            chart_config=DashboardWidgetChartConfigInput(row_limit=20),
        )
        if x + widget.width > 12:
            x, y = 0, y + 6
        api.dashboards.add_placement(
            board.id,
            request=CreateDashboardPlacementRequest_Widget(
                widget_id=created.id, x=x, y=y, width=widget.width, height=6
            ),
        )
        x += widget.width
    print(f'Created "{NAME}" with {len(WIDGETS)} widgets. Open it in Langfuse under Dashboards.')


if __name__ == "__main__":
    main()
