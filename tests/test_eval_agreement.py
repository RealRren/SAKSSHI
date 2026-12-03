"""Inter-annotator agreement: matching B against A and Cohen's kappa (SPEC-007)."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from saakshi.eval.agreement import cohens_kappa, match_two_annotators
from saakshi.eval.labels import ClipLabels, LabelError, load_labels_dir

CODE = "wall_cracking_or_spalling"


def clip(clip_id: str, items: list[dict], annotator: str = "A") -> ClipLabels:
    return ClipLabels.model_validate(
        {
            "clip_id": clip_id,
            "source": "staged" if items else "undamaged",
            "component": "walls",
            "building_type": "load_bearing_wall_building",
            "annotator": annotator,
            "fps": 2,
            "items": items,
        }
    )


def item(start: int, end: int, code: str = CODE) -> dict:
    return {
        "indicator_code": code,
        "frame_start": start,
        "frame_end": end,
        "visibility": "visible",
    }


def test_kappa_matches_a_hand_computed_value() -> None:
    pairs = [(True, True), (False, False), (True, False), (False, False)]
    assert cohens_kappa(pairs) == pytest.approx(0.5)


def test_kappa_is_zero_when_agreement_is_chance() -> None:
    pairs = [(True, True), (False, False), (False, True), (True, False)]
    assert cohens_kappa(pairs) == pytest.approx(0.0)


def test_kappa_is_undefined_on_constant_answers() -> None:
    assert cohens_kappa([(True, True), (True, True)]) is None
    assert cohens_kappa([]) is None


def test_agreement_scores_b_against_a() -> None:
    a = [
        clip("c1", [item(4, 5)]),
        clip("c2", []),
        clip("c3", []),
        clip("c4", [item(20, 21)]),
    ]
    b = [
        clip("c1", [item(4, 5)], annotator="B"),
        clip("c2", [], annotator="B"),
        clip("c3", [item(40, 41)], annotator="B"),
        clip("c4", [], annotator="B"),
    ]
    result = match_two_annotators(a, b, tolerance=1)
    assert result["true_positives"] == 1
    assert result["false_positives"] == 1
    assert result["false_negatives"] == 1
    assert result["precision"] == pytest.approx(0.5)
    assert result["recall"] == pytest.approx(0.5)
    assert result["f1"] == pytest.approx(0.5)
    # "c1/c2 agree, c4 B missed, c3 B added" is chance-level agreement here.
    assert result["kappa"] == pytest.approx(0.0)
    assert result["decisions"] == 4


def test_agreement_rejects_mismatched_clip_sets() -> None:
    with pytest.raises(LabelError, match="label sets differ"):
        match_two_annotators([clip("c1", [item(1, 2)])], [clip("c2", [item(1, 2)])], 1)


def test_agreement_loads_two_label_directories(tmp_path: Path) -> None:
    def write(folder: Path, annotator: str, end: int) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        text = textwrap.dedent(
            f"""
            clip_id: c1
            source: staged
            component: walls
            building_type: load_bearing_wall_building
            annotator: {annotator}
            fps: 2
            items:
              - indicator_code: {CODE}
                frame_start: 4
                frame_end: {end}
                visibility: visible
            """
        )
        (folder / "c1.yaml").write_text(text, encoding="utf-8")

    write(tmp_path / "a", "A", 5)
    write(tmp_path / "b", "B", 8)
    from saakshi.eval.agreement import agreement_metrics

    result = agreement_metrics(tmp_path / "a", tmp_path / "b", tolerance=1)
    assert result["clips"] == 1
    assert result["true_positives"] == 1
    assert load_labels_dir(tmp_path / "a")[0].annotator == "A"
