"""The verbatim check that every extracted fact must pass."""

import pytest

from app.truth import contains_verbatim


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
