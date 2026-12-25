"""The golden set is complete and its answer key does not contradict itself."""

import pytest

from app.llm import FakeLLM
from app.parsing.extract import extract_text
from app.truth import contains_verbatim
from evals.golden import CV_DIR, PathACase, PathBCase, load_path_a, load_path_b
from evals.make_sample_cvs import SCANNED

PATH_A = load_path_a()
PATH_B = load_path_b()


def case_id(case: PathACase | PathBCase) -> str:
    """Name the case in the pytest output."""
    return case.id


async def cv_text(case: PathBCase) -> str:
    """Read the case's CV; the scan is replaced by the text it was made from."""
    if case.cv_file == "scanned.pdf":
        return SCANNED
    return (await extract_text(case.cv_file, (CV_DIR / case.cv_file).read_bytes(), FakeLLM())).text


def test_there_are_eight_cases_per_path_with_unique_ids() -> None:
    assert len(PATH_A) == len(PATH_B) == 8
    assert len({case.id for case in [*PATH_A, *PATH_B]}) == 16


def test_every_required_situation_is_covered() -> None:
    tags = {tag for case in [*PATH_A, *PATH_B] for tag in case.tags}

    assert {"career_switcher", "junior_to_senior", "weak_match", "unclear_dates"} <= tags


@pytest.mark.parametrize("case", [*PATH_A, *PATH_B], ids=case_id)
def test_job_asks_for_every_absent_skill(case: PathACase | PathBCase) -> None:
    assert [skill for skill in case.absent if not contains_verbatim(case.jd, skill)] == []


@pytest.mark.parametrize("case", PATH_B, ids=case_id)
async def test_answer_key_agrees_with_the_cv(case: PathBCase) -> None:
    text = await cv_text(case)

    assert [value for value in case.must_survive if not contains_verbatim(text, value)] == []
    assert [skill for skill in case.absent if contains_verbatim(text, skill)] == []
    assert [skill for skill in case.matched if not contains_verbatim(case.jd, skill)] == []
