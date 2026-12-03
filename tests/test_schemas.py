"""Schema validation: codes come from the rules YAML, bad values are rejected."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from saakshi.schemas import (
    Observation,
    RecheckResult,
    allowed_indicator_codes,
)


def make_observation(**overrides: object) -> Observation:
    payload = {
        "component": "walls",
        "indicator_code": "wall_cracking_or_spalling",
        "description_en": "Diagonal crack from a window corner.",
        "frame_ids": ["INS-1-walls-0000"],
        "visibility": "visible",
        "confidence": "medium",
    }
    payload.update(overrides)
    return Observation(**payload)


def test_codes_load_from_rules_yaml() -> None:
    codes = allowed_indicator_codes()
    assert "visible_foundation_cracks" in codes  # s5.III visible_only_signals
    assert "tin_sheets" in codes  # s5.VI wall_material
    assert "non_permanent_tin" in codes  # s5.VI roof_material
    assert codes[-1] == "other"
    assert len(codes) == len(set(codes))


def test_valid_observation_accepted() -> None:
    observation = make_observation(indicator_code="polythene_tarpaulin", visibility="needs_measurement")
    assert observation.component == "walls"
    assert observation.voice_note_excerpt is None


def test_unknown_indicator_code_rejected() -> None:
    with pytest.raises(ValidationError):
        make_observation(indicator_code="made_up_signal")


def test_bad_visibility_enum_rejected() -> None:
    with pytest.raises(ValidationError):
        make_observation(visibility="perhaps")


def test_bad_confidence_enum_rejected() -> None:
    with pytest.raises(ValidationError):
        make_observation(confidence="certain")


def test_bad_component_rejected() -> None:
    with pytest.raises(ValidationError):
        make_observation(component="chimney")


def test_empty_frame_ids_rejected() -> None:
    with pytest.raises(ValidationError):
        make_observation(frame_ids=[])


def test_description_length_limited() -> None:
    with pytest.raises(ValidationError):
        make_observation(description_en="x" * 201)


def test_recheck_enum() -> None:
    assert RecheckResult(supported="yes", reason="crack visible").supported == "yes"
    with pytest.raises(ValidationError):
        RecheckResult(supported="maybe", reason="?")
