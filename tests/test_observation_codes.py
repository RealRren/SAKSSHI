"""SPEC-010 non-structural codes: registry, labels, rules isolation and the report."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from saakshi.report import build_report
from saakshi.rules import AssessmentInput, evaluate, load_ruleset
from saakshi.schemas import (
    Observation,
    allowed_indicator_codes,
    is_non_indicator_code,
    non_indicator_code_labels,
    non_indicator_codes,
    observation_code_label,
    rules_indicator_codes,
)
from saakshi.eval.labels import LabelItem

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = (
    "surface_finish_damage",
    "damp_or_water_staining",
    "flood_debris_or_silt",
    "roof_covering_damage",
    "door_or_window_damage",
    "electrical_fixture_damage",
)


def test_the_six_non_indicator_codes_are_registered() -> None:
    assert non_indicator_codes() == EXPECTED
    assert all(is_non_indicator_code(code) for code in EXPECTED)
    assert not is_non_indicator_code("wall_cracking_or_spalling")


def test_every_code_has_an_en_si_ta_label() -> None:
    labels = non_indicator_code_labels()
    for code in EXPECTED:
        for lang in ("en", "si", "ta"):
            assert labels[code][lang].strip()
        assert observation_code_label(code, "ta") == labels[code]["ta"]
    assert observation_code_label("wall_cracking_or_spalling", "en") is None


def test_allowed_codes_are_rules_codes_plus_non_indicators_plus_other() -> None:
    allowed = allowed_indicator_codes()
    assert allowed[-1] == "other"
    assert allowed == (*rules_indicator_codes(), *EXPECTED, "other")
    assert len(allowed) == len(set(allowed))


def test_observation_accepts_a_non_indicator_code() -> None:
    observation = Observation(
        component="walls",
        indicator_code="surface_finish_damage",
        description_en="Peeling paint, no crack visible.",
        frame_ids=["INS-1-walls-0000"],
        visibility="visible",
        confidence="low",
    )
    assert observation.indicator_code == "surface_finish_damage"


def test_label_files_accept_non_indicator_codes() -> None:
    item = LabelItem(
        indicator_code="damp_or_water_staining",
        frame_start=0,
        frame_end=0,
        visibility="visible",
    )
    assert item.indicator_code == "damp_or_water_staining"


def test_non_indicator_codes_never_touch_a_criterion() -> None:
    ruleset = load_ruleset()
    rules_text = (ROOT / "config" / "rules" / "ndrsc_drs_10_2026.yaml").read_text(encoding="utf-8")
    for code in EXPECTED:
        assert code not in rules_text
        for criterion in ruleset.criteria:
            assert code not in criterion.visible_only_signals
            assert all(code != child.id for child in criterion.children)
    # The engine sees only officer-confirmed inputs, and its answer is unchanged.
    baseline = evaluate(ruleset, AssessmentInput(building_type="load_bearing_wall_building"))
    assert baseline.status in ("needs_measurement", "insufficient_evidence")


def _assessment() -> dict:
    ruleset = load_ruleset()
    result = evaluate(ruleset, AssessmentInput(building_type="load_bearing_wall_building"))
    return {"result": result.model_dump(mode="json"), "created_by": "officer-a"}


def _row(code: str, description: str) -> dict:
    payload = {
        "component": "walls",
        "indicator_code": code,
        "description_en": description,
        "frame_ids": ["HH-1-walls-0000"],
        "visibility": "visible",
        "confidence": "low",
    }
    return {
        "component": "walls",
        "review_status": "accepted",
        "reviewer": "officer-a",
        "review_reason": None,
        "payload_json": json.dumps(payload),
    }


def _report(rows: list[dict]) -> str:
    ruleset = load_ruleset()
    return build_report(
        report_ref="HH-1-R01",
        version=1,
        lang="en",
        generated_at=datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc),
        inspection={
            "household_ref": "HH-1",
            "gn_division": "GN-1",
            "building_type": "load_bearing_wall_building",
            "created_at": "2026-12-03T09:00:00",
        },
        observations=rows,
        rejected=[],
        assessment=_assessment(),
        assessment_input=None,
        frames={},
        ruleset=ruleset,
        integrity_flags=[],
        notes=[],
    )


def test_report_puts_non_indicator_findings_in_their_own_group() -> None:
    html = _report(
        [
            _row("wall_cracking_or_spalling", "Diagonal crack below the window."),
            _row("surface_finish_damage", "Peeling paint; no crack visible."),
        ]
    )
    assert "Findings by component" in html
    assert "Other recorded damage (not an NBRO indicator)" in html
    other_at = html.index("Other recorded damage")
    # The structural finding stays with the indicators; the finish one moves below.
    assert html.index("Diagonal crack below the window.") < other_at
    assert html.index("Peeling paint; no crack visible.") > other_at
    assert "surface_finish_damage" in html[other_at:]


def test_live_mislabel_fixture_still_shows_its_own_code() -> None:
    """A canned answer like the live run: peeling paint labelled structural.

    Prompt behaviour can only be judged on new real data; the report must at
    least show what was recorded, under the code that was recorded.
    """
    html = _report(
        [_row("wall_cracking_or_spalling", "Peeling paint and damp marks on the wall.")]
    )
    assert "wall_cracking_or_spalling" in html
    assert "Peeling paint and damp marks on the wall." in html
    assert "Other recorded damage" not in html


def test_live_run_label_is_a_real_label_only_entry() -> None:
    from saakshi.eval.labels import load_labels

    labels = load_labels(ROOT / "evaluation" / "labels" / "live-walls-01.yaml")
    assert labels.clip_id == "live-walls-01"
    assert labels.source == "real"
    assert [item.indicator_code for item in labels.items] == [
        "surface_finish_damage",
        "damp_or_water_staining",
    ]


@pytest.mark.parametrize("lang", ["en", "si", "ta"])
def test_report_labels_the_other_group_in_every_language(lang: str) -> None:
    ruleset = load_ruleset()
    html = build_report(
        report_ref="HH-2-R01",
        version=1,
        lang=lang,
        generated_at=datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc),
        inspection={
            "household_ref": "HH-2",
            "gn_division": "GN-2",
            "building_type": "load_bearing_wall_building",
            "created_at": "2026-12-03T09:00:00",
        },
        observations=[_row("surface_finish_damage", "Peeling paint; no crack visible.")],
        rejected=[],
        assessment=_assessment(),
        assessment_input=None,
        frames={},
        ruleset=ruleset,
        integrity_flags=[],
        notes=[],
    )
    assert non_indicator_code_labels()["surface_finish_damage"][lang] in html
