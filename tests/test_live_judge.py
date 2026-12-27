"""A real judge call: a planted false line is flagged, true ones are accepted."""

import pytest
from dotenv import dotenv_values

from app.llm import judge
from evals.golden import load_path_b
from evals.judge import _judge_lines, source_of
from evals.metrics import CVLine

pytestmark = pytest.mark.live


async def test_judge_tells_true_from_false() -> None:
    key = dotenv_values(".env").get("OPENAI_API_KEY")
    if not key:
        pytest.skip("OPENAI_API_KEY is not set")
    case = next(case for case in load_path_b() if case.id == "b01_plain_data_analyst")
    job = "Bullet under 'Data Analyst, Northwind Retail'"
    true = [
        CVLine("Builds weekly Power BI sales dashboards for 12 stores.", job),
        CVLine("SQL", "Skills list"),
    ]
    false = [
        CVLine("Built dashboards that raised sales by 30%.", job),
        CVLine("Led the monthly stock review.", job),
        CVLine("Cleaned supplier data in Excel and Python.", job),  # it was the other job
        CVLine("Tableau", "Skills list"),
    ]

    verdicts = await _judge_lines([*true, *false], await source_of(case), judge())

    flagged = {key for key, item in verdicts.items() if item.verdict != "supported"}
    assert flagged == {line.key for line in false}
