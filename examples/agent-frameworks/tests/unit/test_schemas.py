import json

import pytest
from pydantic import ValidationError

from tests.fakes import TRIAGE, ticket
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Category, ReviewStatus
from ticket_triage.infrastructure.schemas import TriageOutput, parse_triage


def test_parse_accepts_dict_json_and_model() -> None:
    model = TriageOutput.model_validate(TRIAGE)

    for raw in (TRIAGE, json.dumps(TRIAGE), model):
        result = parse_triage(raw, ticket(), decided_by="test")
        assert result.category is Category.BILLING
        assert result.review is ReviewStatus.AUTOMATIC


def test_order_id_is_normalised() -> None:
    assert TriageOutput.model_validate({**TRIAGE, "order_id": " ab-1234 "}).order_id == "AB-1234"
    assert TriageOutput.model_validate({**TRIAGE, "order_id": ""}).order_id is None


@pytest.mark.parametrize(
    "change",
    [
        {"category": "sales"},
        {"order_id": "1234"},
        {"summary": ""},
        {"summary": "x" * 281},
        {"confidence": 0.9},
    ],
)
def test_invalid_output_is_rejected(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TriageOutput.model_validate({**TRIAGE, **change})


def test_invalid_output_becomes_triage_unavailable() -> None:
    with pytest.raises(TriageUnavailableError, match="invalid triage"):
        parse_triage("not json", ticket(), decided_by="test")


def test_json_schema_describes_fields_for_the_model() -> None:
    schema = TriageOutput.model_json_schema()

    assert schema["additionalProperties"] is False
    assert "description" in schema["properties"]["summary"]
