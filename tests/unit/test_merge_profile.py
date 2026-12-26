"""The profile review: what the user edits, and what proof each fact keeps."""

import pytest

from app.exceptions import InvalidInputError
from app.schemas.api import FactEdit, ProfileUpdate
from app.services.session_service import merge_profile
from tests.builders import make_profile


def edit(*facts: FactEdit) -> ProfileUpdate:
    """Build an update with these facts."""
    return ProfileUpdate(contact=make_profile().contact, facts=list(facts))


def test_unchanged_fact_keeps_its_proof_and_changed_fact_loses_it() -> None:
    before = make_profile()

    after = merge_profile(
        edit(
            FactEdit(id="f1", type="title", value="Data Analyst", entry_id="exp1"),
            FactEdit(id="f5", type="tool", value="Power BI Desktop"),
        ),
        before,
        reserved=[],
    )

    assert after.facts[0] == before.facts[0]
    assert after.facts[1].id == "f5"
    assert (after.facts[1].source, after.facts[1].quote) == ("profile_review", "Power BI Desktop")


def test_new_fact_never_gets_the_id_of_a_deleted_one() -> None:
    after = merge_profile(
        edit(FactEdit(type="tool", value="Excel")), make_profile(), reserved=["f40"]
    )

    assert after.facts[0].id == "f41"


@pytest.mark.parametrize("ids", [["f99"], ["f1", "f1"]])
def test_unknown_or_repeated_ids_are_refused(ids: list[str]) -> None:
    facts = [FactEdit(id=fact_id, type="tool", value="SQL") for fact_id in ids]

    with pytest.raises(InvalidInputError):
        merge_profile(edit(*facts), make_profile(), reserved=[])
