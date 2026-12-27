"""The monitoring report's own arithmetic, and that its names match the product."""

import inspect

from app.graph import build_graph
from monitoring.dashboard import WIDGETS
from monitoring.metrics import AGENTS, NODES, agent_of, path_of
from monitoring.report import cost_per_cv, error_rates, show_errors


def test_cost_per_cv_counts_unfinished_sessions_too() -> None:
    calls = [
        {"tags": ["path-A"], "sum_totalCost": 0.3},
        {"tags": ["path-A"], "sum_totalCost": 0.1},
        {"tags": ["path-B"], "sum_totalCost": 0.5},
        {"tags": None, "sum_totalCost": 9},
    ]
    finished = [{"tags": ["path-A"], "count_count": "2"}]

    assert cost_per_cv(calls, finished) == {"path-A": (2, 0.2)}


def test_error_rate_per_agent_and_path() -> None:
    steps = [
        {"name": "write_cv", "tags": ["path-A"], "level": "DEFAULT", "count_count": 3},
        {"name": "write_letter", "tags": ["path-B"], "level": "ERROR", "count_count": 1},
        {"name": "check_facts", "tags": [], "level": "DEFAULT", "count_count": 2},
    ]
    agents = error_rates(steps, lambda row: NODES[row["name"]])

    assert agents == {"Writer": (1, 4), "Fact-Checker": (0, 2)}
    assert show_errors(agents, "Writer") == "1 of 4 (25.0%)"
    assert show_errors(agents, "Analyst") == "–"
    assert error_rates(steps, path_of) == {"path-A": (0, 3), "path-B": (1, 1)}


def test_names_match_the_graph() -> None:
    """A renamed node would silently disappear from the error rate."""
    source = inspect.getsource(build_graph)

    assert all(f'"{node}"' in source for node in NODES)
    assert set(NODES.values()) <= set(AGENTS)
    assert agent_of("writer_letter.v1") == "Writer"
    assert agent_of("ChatAnthropic") == "Other"


def test_widgets_do_not_overlap_and_ask_for_real_steps() -> None:
    cells = [
        (column, row)
        for x, y, width, height in (widget.place for widget in WIDGETS)
        for column in range(x, x + width)
        for row in range(y, y + height)
    ]
    assert len(cells) == len(set(cells))
    assert max(column for column, _ in cells) < 12

    wanted = {n for w in WIDGETS for f in w.filters if f["column"] == "name" for n in f["value"]}
    assert wanted <= {*NODES, "finish", "ChatAnthropic"}
