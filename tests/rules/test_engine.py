"""Engine: boundaries, any_of/any_indicator semantics, input errors, allowed statuses."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from saakshi.rules import (
    AssessmentInput,
    DEFAULT_RULESET_PATH,
    REFERRAL_TEXT,
    RuleInputError,
    RulesetError,
    evaluate,
    known_inputs,
    load_ruleset,
)

ROOT = Path(__file__).resolve().parents[2]
RULESET = load_ruleset(ROOT / DEFAULT_RULESET_PATH)
FIXTURES = ROOT / "tests" / "fixtures" / "assessments"
RAW = yaml.safe_load((ROOT / DEFAULT_RULESET_PATH).read_text(encoding="utf-8"))
LOAD_BEARING = RULESET.weights_for("load_bearing_wall_building")


def assessment(**overrides: Any) -> AssessmentInput:
    """A fully-not-met starting point; tests override what they care about."""
    base: dict[str, Any] = {
        "building_type": "load_bearing_wall_building",
        "component_damage_percent": {"foundation_and_load_bearing_walls": 0},
    }
    base.update(overrides)
    return AssessmentInput.model_validate(base)


def criterion(result, section: str):
    return next(item for item in result.criteria if item.section == section)


def indicator(result, indicator_id: str):
    for item in result.criteria:
        for child in item.indicators:
            if child.id == indicator_id:
                return child
    raise AssertionError(f"indicator {indicator_id} not in trace")


# --- 5.I weighted percentage boundaries -------------------------------------

def weighted_inputs(foundation: float, roof: float, electrical: float, floor: float):
    return {
        "foundation_and_load_bearing_walls": foundation,
        "roof": roof,
        "electrical": electrical,
        "floor": floor,
    }


@pytest.mark.parametrize(
    ("components", "percent", "expected"),
    [
        (weighted_inputs(80, 40, 29, 0), 64.9, "criterion_not_met"),
        (weighted_inputs(80, 40, 30, 0), 65.0, "criterion_met"),
        (weighted_inputs(80, 40, 30, 2), 65.1, "criterion_met"),
    ],
)
def test_s5_i_boundary(components: dict[str, float], percent: float, expected: str) -> None:
    result = evaluate(RULESET, assessment(component_damage_percent=components))
    assert result.weighted_damage.percent == pytest.approx(percent)
    assert criterion(result, "5.I").status == expected
    if expected == "criterion_met":
        assert result.status == "criterion_met"


def test_s5_i_uses_the_building_type_weights() -> None:
    concrete = RULESET.weights_for("concrete_building")
    components = {key: 50.0 for key in concrete}
    result = evaluate(
        RULESET,
        assessment(building_type="concrete_building", component_damage_percent=components),
    )
    assert result.weighted_damage.percent == 50.0
    assert criterion(result, "5.I").status == "criterion_not_met"
    assert set(result.weighted_damage.weights) == set(concrete)


def test_s5_i_missing_component_is_needs_measurement() -> None:
    result = evaluate(
        RULESET,
        assessment(component_damage_percent={"foundation_and_load_bearing_walls": 90}),
    )
    five_i = criterion(result, "5.I")
    assert five_i.status == "needs_measurement"
    assert result.weighted_damage.percent is None
    assert set(five_i.missing_inputs) == {"roof", "electrical", "floor"}
    assert "missing" in five_i.explanation


def test_s5_i_is_flagged_advisory_with_unresolved_interpretation() -> None:
    result = evaluate(RULESET, assessment(component_damage_percent=weighted_inputs(80, 40, 30, 0)))
    five_i = criterion(result, "5.I")
    assert five_i.advisory is True
    assert five_i.advisory_note == "interpretation unresolved"
    assert result.weighted_damage.advisory is True


def test_s5_i_threshold_comes_from_the_yaml() -> None:
    five_i = next(item for item in RAW["criteria"] if item["section"] == "5.I")
    result = evaluate(RULESET, assessment(component_damage_percent=weighted_inputs(80, 40, 30, 0)))
    assert criterion(result, "5.I").threshold == five_i["value"]
    assert criterion(result, "5.I").operator == five_i["operator"]


# --- 5.III / 5.IV measurement boundaries ------------------------------------

@pytest.mark.parametrize(
    ("field", "below", "above", "indicator_id"),
    [
        ("foundation_affected_percent_of_length", 40, 40.1, "foundation_length_affected"),
        ("wall_tilt_mm", 25, 25.01, "wall_tilt"),
        ("load_capacity_reduction_percent", 35, 35.1, "load_capacity_reduction"),
        ("out_of_plumb_ratio", 0.0067, 0.00671, "out_of_plumb"),
        ("rcc_crack_width_mm", 0.3, 0.31, "rcc_crack_width"),
    ],
)
def test_s5_iii_boundaries(field: str, below: float, above: float, indicator_id: str) -> None:
    not_met = evaluate(RULESET, assessment(**{field: below}))
    assert indicator(not_met, indicator_id).status == "criterion_not_met"
    met = evaluate(RULESET, assessment(**{field: above}))
    assert indicator(met, indicator_id).status == "criterion_met"
    assert criterion(met, "5.III").status == "criterion_met"


@pytest.mark.parametrize(("below", "above"), [(0.0067, 0.00671)])
def test_s5_iv_boundary(below: float, above: float) -> None:
    assert criterion(
        evaluate(RULESET, assessment(level_or_settlement_ratio=below)), "5.IV"
    ).status == "criterion_not_met"
    assert criterion(
        evaluate(RULESET, assessment(level_or_settlement_ratio=above)), "5.IV"
    ).status == "criterion_met"


def test_s5_iii_boolean_indicator() -> None:
    result = evaluate(RULESET, assessment(structural_connection_failure=True))
    assert indicator(result, "structural_connection_failure").status == "criterion_met"
    assert criterion(result, "5.IV").status == "needs_measurement"


# --- 5.VI temporary house ---------------------------------------------------

def wall_codes() -> list[str]:
    return list(RULESET.material_codes["wall_material"])


def roof_codes() -> list[str]:
    return list(RULESET.material_codes["roof_material"])


@pytest.mark.parametrize("code", wall_codes())
def test_s5_vi_temporary_wall_codes_met(code: str) -> None:
    result = evaluate(RULESET, assessment(wall_material=code))
    assert criterion(result, "5.VI").status == "criterion_met"
    assert result.status == "criterion_met"


@pytest.mark.parametrize("code", roof_codes())
def test_s5_vi_non_permanent_roof_codes_met(code: str) -> None:
    result = evaluate(RULESET, assessment(roof_material=code))
    assert criterion(result, "5.VI").status == "criterion_met"


def test_s5_vi_permanent_with_foundation_is_not_met() -> None:
    result = evaluate(
        RULESET,
        assessment(
            component_damage_percent=weighted_inputs(0, 0, 0, 0),
            wall_material="permanent",
            roof_material="permanent",
            permanent_foundation_min_450mm=True,
        ),
    )
    assert criterion(result, "5.VI").status == "criterion_not_met"
    assert result.status == "needs_measurement"  # 5.III/5.IV still unmeasured


def test_s5_vi_all_none_is_needs_measurement() -> None:
    result = evaluate(RULESET, assessment())
    assert criterion(result, "5.VI").status == "needs_measurement"


def test_s5_vi_has_no_permanent_foundation() -> None:
    result = evaluate(RULESET, assessment(permanent_foundation_min_450mm=False))
    assert indicator(result, "no_permanent_foundation").status == "criterion_met"
    assert criterion(result, "5.VI").status == "criterion_met"


# --- Overall combination ----------------------------------------------------

def test_overall_needs_nbro_when_only_that_is_pending() -> None:
    result = evaluate(
        RULESET,
        AssessmentInput.model_validate(
            {
                "building_type": "load_bearing_wall_building",
                "component_damage_percent": weighted_inputs(0, 0, 0, 0),
                "foundation_affected_percent_of_length": 10,
                "wall_tilt_mm": 1,
                "load_capacity_reduction_percent": 1,
                "out_of_plumb_ratio": 0.0001,
                "rcc_crack_width_mm": 0.01,
                "level_or_settlement_ratio": 0.0001,
                "structural_connection_failure": False,
                "continuous_cracking_observed": False,
                "nbro_landslide_recommendation": False,
                "wall_material": "permanent",
                "roof_material": "permanent",
                "permanent_foundation_min_450mm": True,
            }
        ),
    )
    assert criterion(result, "5.II").status == "needs_nbro_certificate"
    assert criterion(result, "5.III").status == "criterion_not_met"
    assert result.status == "needs_nbro_certificate"


def test_overall_prefers_measurement_over_nbro_when_both_pending() -> None:
    result = evaluate(RULESET, assessment())
    assert criterion(result, "5.II").status == "needs_nbro_certificate"
    assert result.status == "needs_measurement"


def test_any_one_criterion_met_is_enough() -> None:
    result = evaluate(RULESET, assessment(nbro_unsuitable_certificate=True))
    assert criterion(result, "5.II").status == "criterion_met"
    assert result.status == "criterion_met"


# --- Input errors -----------------------------------------------------------

def test_unknown_component_key_is_an_error() -> None:
    with pytest.raises(RuleInputError):
        evaluate(RULESET, assessment(component_damage_percent={"roof_eaves": 50}))


@pytest.mark.parametrize("value", [-1, 101])
def test_component_percentage_out_of_range_is_a_validation_error(value: float) -> None:
    with pytest.raises(ValidationError):
        AssessmentInput.model_validate(
            {
                "building_type": "load_bearing_wall_building",
                "component_damage_percent": {"roof": value},
            }
        )


def test_unknown_building_type_is_an_error() -> None:
    with pytest.raises(RulesetError):
        evaluate(RULESET, assessment(building_type="timber_hut"))


def test_unknown_material_code_is_an_error() -> None:
    with pytest.raises(RuleInputError):
        evaluate(RULESET, assessment(wall_material="mud_and_stone"))


def test_material_codes_are_building_type_independent() -> None:
    result = evaluate(RULESET, assessment(roof_material="non_permanent_tin"))
    assert criterion(result, "5.VI").status == "criterion_met"


# --- Trace shape and grounding ---------------------------------------------

def test_every_result_carries_citation_and_explanation() -> None:
    result = evaluate(RULESET, assessment(wall_tilt_mm=30))
    for item in result.criteria:
        assert item.section
        assert item.inputs_used
        assert item.explanation
        assert item.status in RULESET.allowed_outputs
        for child in item.indicators:
            assert child.section == item.section
            assert child.inputs_used == [child.input]
            assert child.status in RULESET.allowed_outputs
    assert indicator(result, "wall_tilt").explanation == (
        "wall_tilt_mm 30 > 25 → met (s5.III)"
    )


def test_referral_text_is_fixed() -> None:
    result = evaluate(RULESET, assessment())
    assert result.referral == REFERRAL_TEXT
    assert "Divisional Valuation Committee" in result.referral


@pytest.mark.parametrize("fixture", sorted(FIXTURES.glob("*.json")), ids=lambda p: p.name)
def test_fixtures_produce_allowed_statuses(fixture: Path) -> None:
    result = evaluate(RULESET, AssessmentInput.model_validate(json.loads(fixture.read_text())))
    observed = [result.status] + [item.status for item in result.criteria]
    for item in result.criteria:
        observed.extend(child.status for child in item.indicators)
    assert set(observed) <= set(RULESET.allowed_outputs)
    assert not {"eligible", "not_eligible", "safe", "unsafe"} & set(observed)


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        ("met_via_5_i_load_bearing.json", "criterion_met"),
        ("met_via_5_i_concrete.json", "criterion_met"),
        ("met_via_5_vi.json", "criterion_met"),
        ("needs_measurement.json", "needs_measurement"),
        ("not_met.json", "criterion_not_met"),
    ],
)
def test_fixture_expectations(fixture: str, expected: str) -> None:
    payload = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))
    assert evaluate(RULESET, AssessmentInput.model_validate(payload)).status == expected


def test_every_yaml_input_maps_to_an_input_field() -> None:
    names: set[str] = set()
    for criterion in RAW["criteria"]:
        if criterion.get("input"):
            names.add(criterion["input"])
        for child in criterion.get("indicators", []) + criterion.get("conditions", []):
            names.add(child["input"])
    assert names
    assert names <= known_inputs(), f"unmapped YAML inputs: {sorted(names - known_inputs())}"


def test_criterion_ids_and_sections_come_from_the_yaml() -> None:
    assert [item.id for item in RULESET.criteria] == [c["id"] for c in RAW["criteria"]]


# --- visible_only_signals never satisfy a criterion -------------------------

VISIBLE_SIGNALS = next(
    criterion["visible_only_signals"]
    for criterion in RAW["criteria"]
    if criterion["section"] == "5.III"
)


@pytest.mark.parametrize("signal", VISIBLE_SIGNALS)
def test_visible_only_signal_is_not_an_input(signal: str) -> None:
    assert signal not in known_inputs()
    for criterion in RAW["criteria"]:
        assert criterion.get("input") != signal
        for child in criterion.get("indicators", []) + criterion.get("conditions", []):
            assert child["input"] != signal


@pytest.mark.parametrize("signal", VISIBLE_SIGNALS)
def test_visible_only_signal_cannot_be_supplied(signal: str) -> None:
    with pytest.raises(ValidationError):
        AssessmentInput.model_validate(
            {
                "building_type": "load_bearing_wall_building",
                "component_damage_percent": weighted_inputs(0, 0, 0, 0),
                signal: True,
            }
        )


def test_visible_signals_alone_never_meet_a_criterion() -> None:
    # Worst case for the "visual evidence is enough" mistake: components at zero,
    # every measurable input absent. Nothing can turn that into a met criterion.
    result = evaluate(
        RULESET, assessment(component_damage_percent=weighted_inputs(0, 0, 0, 0))
    )
    assert result.status == "needs_measurement"
    assert all(item.status != "criterion_met" for item in result.criteria)
    assert result.weighted_damage.percent == 0
