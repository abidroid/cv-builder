"""The verbatim check for extracted facts, and the search for contradictions."""

import pytest

from app.schemas.profile import CandidateProfile
from app.truth import contains_verbatim, find_conflicts
from tests.builders import NO_CONTACT, make_fact, make_profile


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Skills: Python (pandas), C++, C#, .NET", "C++"),
        ("Skills: Python (pandas), C++, C#, .NET", ".NET"),
        ("Skills: Python (pandas), C++, C#, .NET", "Python"),
        ("DATA ANALYST", "Data Analyst"),
        ("Mar 2021 – Present", "Mar 2021 - Present"),
        ("collected feedback after each\nphase.", "after each phase"),
    ],
)
def test_value_is_found(text: str, value: str) -> None:
    assert contains_verbatim(text, value)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Wrote JavaScript for the shop", "Java"),
        ("Skills: C++, C#", "C"),
        ("Increased sales by 120%", "20%"),
        ("Grew traffic by 12.5%", "5%"),
        ("Served 1,200 customers", "1"),
        ("Data Analyst, Northwind Retail", "Senior Data Analyst"),
        ("Data Analyst", ""),
    ],
)
def test_value_is_not_found(text: str, value: str) -> None:
    assert not contains_verbatim(text, value)


def test_two_dates_for_one_job_are_a_conflict() -> None:
    facts = [
        make_fact(1, "date", "2019 - 2021", "exp1"),
        make_fact(2, "date", "2020", "exp1"),
        make_fact(3, "date", "2015", "exp2"),
    ]

    conflicts = find_conflicts(CandidateProfile(contact=NO_CONTACT, facts=facts))

    assert [[fact.id for fact in group] for group in conflicts] == [["f1", "f2"]]


def test_tasks_and_other_spellings_are_no_conflict() -> None:
    profile = make_profile()  # two jobs, a course, several tools
    profile.facts += [
        make_fact(20, "date", "MAR 2021 \u2013 present", "exp1"),
        make_fact(21, "achievement", "Trained new staff", "exp1"),
    ]

    assert find_conflicts(profile) == []
