"""The data shapes: examples are valid and unsafe data is rejected."""

import pytest
from pydantic import BaseModel, ValidationError

from app.schemas.checks import FactCheckReport
from app.schemas.cv import Claim, CVDocument, CVDraft
from app.schemas.gap import GapReport
from app.schemas.interview import Question, Slot
from app.schemas.job import JobProfile
from app.schemas.profile import CandidateProfile, ContactInfo, ExtractedCV, Fact
from app.schemas.results import AtsReport, Change
from app.schemas.state import CVState

MODELS = [
    Fact,
    ContactInfo,
    CandidateProfile,
    ExtractedCV,
    JobProfile,
    GapReport,
    Slot,
    Question,
    Claim,
    CVDraft,
    CVDocument,
    FactCheckReport,
    AtsReport,
    Change,
    CVState,
]


def example(model: type[BaseModel]) -> dict:
    """Return the first Swagger example of a model."""
    return model.model_json_schema()["examples"][0]


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.__name__)
def test_swagger_example_is_valid(model: type[BaseModel]) -> None:
    model.model_validate(example(model))


def test_claim_without_a_fact_is_rejected() -> None:
    with pytest.raises(ValidationError, match="fact_ids"):
        Claim(id="c1", text="Increased sales by 30%.", fact_ids=[], change_reason="")


def test_duplicate_fact_ids_are_rejected() -> None:
    data = example(CandidateProfile)
    data["facts"] = data["facts"] * 2

    with pytest.raises(ValidationError, match="Duplicate fact ids: f1"):
        CandidateProfile.model_validate(data)


def test_duplicate_requirement_ids_are_rejected() -> None:
    data = example(JobProfile)
    data["nice_to_have"][0]["id"] = data["must_have"][0]["id"]

    with pytest.raises(ValidationError, match="Requirement ids must be unique"):
        JobProfile.model_validate(data)


def test_duplicate_claim_ids_are_rejected() -> None:
    data = example(CVDraft)
    data["skills"][0]["id"] = data["summary"][0]["id"]

    with pytest.raises(ValidationError, match="Claim ids must be unique"):
        CVDraft.model_validate(data)


def test_draft_has_no_field_for_employer_title_or_dates() -> None:
    # The Writer cannot change these, because it has nowhere to write them.
    entry_fields = CVDraft.model_json_schema()["$defs"]["DraftEntry"]["properties"]

    assert set(entry_fields) == {"entry_id", "bullets"}


def test_failed_returns_only_unsupported_and_overstated_verdicts() -> None:
    verdicts = [
        {"claim_id": f"c{i}", "verdict": verdict, "reason": "r", "layer": "llm"}
        for i, verdict in enumerate(["supported", "unsupported", "overstated"])
    ]
    report = FactCheckReport.model_validate({"verdicts": verdicts})

    assert [verdict.claim_id for verdict in report.failed()] == ["c1", "c2"]


def test_state_survives_a_json_round_trip() -> None:
    # The checkpointer saves and reloads the state between interview turns.
    job = JobProfile.model_validate(example(JobProfile))
    state = CVState(session_id="s", path="B", jd_text="jd", cv_text="cv", job=job)

    assert CVState.model_validate_json(state.model_dump_json()) == state
