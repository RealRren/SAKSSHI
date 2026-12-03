"""Property tests for the rules engine (Hypothesis)."""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshi.rules import AssessmentInput, DEFAULT_RULESET_PATH, evaluate, load_ruleset
from saakshi.rules.loader import WEIGHT_META_KEYS

RULESET = load_ruleset(DEFAULT_RULESET_PATH)
PERCENT = st.floats(min_value=0, max_value=100, allow_nan=False, allow_infinity=False)
BUILDING_TYPES = st.sampled_from(list(RULESET.building_types))
NUMERIC = st.one_of(
    st.none(),
    st.floats(min_value=0, max_value=1000, allow_nan=False, allow_infinity=False),
)
FLAG = st.one_of(st.none(), st.booleans())


@st.composite
def weighed_assessment(draw: st.DrawFn) -> dict[str, Any]:
    """A building type with a full set of component percentages for that type."""
    building_type = draw(BUILDING_TYPES)
    components = draw(
        st.fixed_dictionaries({key: PERCENT for key in RULESET.weights_for(building_type)})
    )
    return {"building_type": building_type, "component_damage_percent": components}


@st.composite
def nullable_measures(draw: st.DrawFn) -> dict[str, Any]:
    ratio = st.one_of(st.none(), st.floats(min_value=0, max_value=1, allow_nan=False))
    walls = [*RULESET.material_codes["wall_material"], "permanent"]
    roofs = [*RULESET.material_codes["roof_material"], "permanent"]
    return {
        "foundation_affected_percent_of_length": draw(NUMERIC),
        "wall_tilt_mm": draw(NUMERIC),
        "load_capacity_reduction_percent": draw(NUMERIC),
        "out_of_plumb_ratio": draw(ratio),
        "rcc_crack_width_mm": draw(NUMERIC),
        "level_or_settlement_ratio": draw(ratio),
        "structural_connection_failure": draw(FLAG),
        "continuous_cracking_observed": draw(FLAG),
        "nbro_landslide_recommendation": draw(FLAG),
        "nbro_unsuitable_certificate": draw(FLAG),
        "permanent_foundation_min_450mm": draw(FLAG),
        "wall_material": draw(st.one_of(st.none(), st.sampled_from(walls))),
        "roof_material": draw(st.one_of(st.none(), st.sampled_from(roofs))),
    }


def build(payload: dict[str, Any]):
    return evaluate(RULESET, AssessmentInput.model_validate(payload))


@given(building_type=BUILDING_TYPES)
def test_weights_sum_to_100_for_every_building_type(building_type: str) -> None:
    weights = RULESET.weights_for(building_type)
    assert all(weight >= 0 for weight in weights.values())
    assert sum(weights.values()) == pytest.approx(100)


def test_meta_keys_are_not_treated_as_building_types() -> None:
    for key in WEIGHT_META_KEYS & set(RULESET.weights_s5_V):
        assert key not in RULESET.building_types


@settings(max_examples=60, deadline=None)
@given(payload=weighed_assessment(), bump=st.floats(min_value=0, max_value=100))
def test_weighted_percent_never_decreases_when_a_component_rises(
    payload: dict[str, Any], bump: float
) -> None:
    components = payload["component_damage_percent"]
    component = sorted(components)[0]
    base = build(payload)

    raised = dict(payload)
    raised["component_damage_percent"] = dict(components)
    raised["component_damage_percent"][component] = min(100.0, components[component] + bump)
    higher = build(raised)

    assert base.weighted_damage.percent is not None
    assert higher.weighted_damage.percent is not None
    assert higher.weighted_damage.percent >= base.weighted_damage.percent


@settings(max_examples=80, deadline=None)
@given(payload=weighed_assessment(), rest=nullable_measures())
def test_every_status_is_an_allowed_output(
    payload: dict[str, Any], rest: dict[str, Any]
) -> None:
    result = build({**payload, **rest})
    observed = {result.status}
    for item in result.criteria:
        observed.add(item.status)
        observed.update(child.status for child in item.indicators)
    assert observed <= set(RULESET.allowed_outputs)
    assert result.referral.endswith("(Guideline 10/2026 s5.VIII)")
