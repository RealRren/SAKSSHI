"""Loader: the shipped ruleset loads, and broken rulesets fail loudly."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from saakshi.rules import (
    DEFAULT_RULESET_PATH,
    OPERATORS,
    RulesetError,
    load_ruleset,
)

ROOT = Path(__file__).resolve().parents[2]
RULES_PATH = ROOT / DEFAULT_RULESET_PATH


@pytest.fixture(scope="module")
def raw() -> dict:
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def ruleset():
    return load_ruleset(RULES_PATH)


def write_ruleset(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def test_shipped_ruleset_loads(ruleset) -> None:
    assert ruleset.ruleset_id == "ndrsc_drs_10_2026"
    assert [criterion.section for criterion in ruleset.criteria] == [
        "5.I",
        "5.II",
        "5.III",
        "5.IV",
        "5.VI",
    ]
    assert ruleset.building_types == ("load_bearing_wall_building", "concrete_building")
    assert "criterion_met" in ruleset.allowed_outputs


def test_ops_implemented_match_operators_of_record() -> None:
    assert set(OPERATORS) == {">=", ">", "==", "in"}


def test_weights_sum_to_100(ruleset) -> None:
    for building_type in ruleset.building_types:
        assert sum(ruleset.weights_for(building_type).values()) == 100


def test_material_codes_come_from_the_yaml(ruleset) -> None:
    codes = ruleset.material_codes
    assert "tin_sheets" in codes["wall_material"]
    assert "illuk_reeds" in codes["roof_material"]


def test_missing_section_is_rejected(tmp_path: Path, raw: dict) -> None:
    data = copy.deepcopy(raw)
    del data["criteria"][1]["section"]
    with pytest.raises(RulesetError) as excinfo:
        load_ruleset(write_ruleset(tmp_path, data))
    assert "section" in str(excinfo.value)


def test_unknown_operator_is_rejected(tmp_path: Path, raw: dict) -> None:
    data = copy.deepcopy(raw)
    data["criteria"][1]["operator"] = "=>"
    with pytest.raises(RulesetError) as excinfo:
        load_ruleset(write_ruleset(tmp_path, data))
    assert "operator" in str(excinfo.value)


def test_unknown_operator_inside_indicator_is_rejected(tmp_path: Path, raw: dict) -> None:
    data = copy.deepcopy(raw)
    data["criteria"][2]["indicators"][0]["operator"] = "approx"
    with pytest.raises(RulesetError) as excinfo:
        load_ruleset(write_ruleset(tmp_path, data))
    assert "operator" in str(excinfo.value)


def test_missing_source_url_is_rejected(tmp_path: Path, raw: dict) -> None:
    data = copy.deepcopy(raw)
    del data["source_url"]
    with pytest.raises(RulesetError) as excinfo:
        load_ruleset(write_ruleset(tmp_path, data))
    assert "source_url" in str(excinfo.value)


def test_unknown_allowed_output_is_rejected(tmp_path: Path, raw: dict) -> None:
    data = copy.deepcopy(raw)
    data["allowed_outputs"] = [*data["allowed_outputs"], "eligible"]
    with pytest.raises(RulesetError) as excinfo:
        load_ruleset(write_ruleset(tmp_path, data))
    assert "eligible" in str(excinfo.value)


def test_any_indicator_without_children_is_rejected(tmp_path: Path, raw: dict) -> None:
    data = copy.deepcopy(raw)
    data["criteria"][2]["indicators"] = []
    with pytest.raises(RulesetError) as excinfo:
        load_ruleset(write_ruleset(tmp_path, data))
    assert "5.III" in str(excinfo.value)


def test_weights_that_do_not_sum_to_100_are_rejected(tmp_path: Path, raw: dict) -> None:
    data = copy.deepcopy(raw)
    data["weights_s5_V"]["load_bearing_wall_building"]["roof"] = 20
    with pytest.raises(RulesetError) as excinfo:
        load_ruleset(write_ruleset(tmp_path, data))
    assert "100" in str(excinfo.value)


def test_missing_ruleset_file_names_the_path() -> None:
    with pytest.raises(Exception) as excinfo:
        load_ruleset("config/rules/nope.yaml")
    assert "nope.yaml" in str(excinfo.value)


def test_gitattributes_pins_lf() -> None:
    text = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert text.strip() == "* text=auto eol=lf"
