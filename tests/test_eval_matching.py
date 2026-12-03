"""Prediction/label matching and metric maths (SPEC-007)."""

from __future__ import annotations

import pytest

from saakshi.eval.matching import (
    LabelRef,
    Prediction,
    grounded_predictions,
    match_predictions,
    score_clip,
    summarize,
)

CODE = "wall_cracking_or_spalling"
OTHER = "visible_foundation_cracks"


def label(index: int, start: int, end: int, code: str = CODE) -> LabelRef:
    return LabelRef(index=index, indicator_code=code, frame_start=start, frame_end=end, visibility="visible")


def prediction(indices: tuple[int, ...], code: str = CODE, recheck: str | None = "yes") -> Prediction:
    return Prediction(
        indicator_code=code,
        frame_indices=indices,
        visibility="visible",
        recheck=recheck,
    )


def test_exact_range_matches() -> None:
    matches, fps, fns = match_predictions([label(0, 4, 11)], [prediction((7,))], 1)
    assert [(m.prediction_index, m.label_index) for m in matches] == [(0, 0)]
    assert fps == [] and fns == []


def test_tolerance_boundary_matches_just_outside_does_not() -> None:
    inside = match_predictions([label(0, 4, 11)], [prediction((3,))], 1)
    assert len(inside[0]) == 1
    outside = match_predictions([label(0, 4, 11)], [prediction((2,))], 1)
    assert outside[0] == []
    assert outside[1] == [0]
    assert outside[2] == [0]


def test_zero_tolerance_requires_the_range() -> None:
    assert match_predictions([label(0, 4, 11)], [prediction((3,))], 0)[0] == []


def test_wrong_code_never_matches() -> None:
    matches, fps, fns = match_predictions([label(0, 4, 11)], [prediction((7,), code=OTHER)], 1)
    assert matches == []
    assert fps == [0] and fns == [0]


def test_two_predictions_for_one_label_give_one_tp_and_one_fp() -> None:
    score = score_clip([label(0, 4, 11)], [prediction((5,)), prediction((6,))], 1)
    assert score.true_positives == 1
    assert len(score.false_positives) == 1
    assert score.false_negatives == ()


def test_empty_labels_make_every_prediction_a_false_positive() -> None:
    score = score_clip([], [prediction((0,)), prediction((1,))], 1)
    assert score.true_positives == 0
    assert len(score.false_positives) == 2
    assert score.grounded == ()


def test_greedy_prefers_the_best_overlap() -> None:
    # Both predictions sit inside the range; the label can only take one.
    score = score_clip([label(0, 4, 11)], [prediction((5, 6)), prediction((7,))], 1)
    matched = score.matches[0]
    assert matched.prediction_index == 0
    assert matched.overlap == 2
    assert score.false_positives == (1,)


def test_grounding_counts_predictions_inside_some_range_of_the_same_code() -> None:
    predictions = [prediction((5,)), prediction((6,)), prediction((40,)), prediction((7,), code=OTHER)]
    # Two predictions point inside the label range and are grounded, even though
    # only one of them can be a TP.
    assert grounded_predictions([label(0, 4, 11)], predictions, 1) == [0, 1]


def test_visibility_accuracy_uses_matched_items_only() -> None:
    matched = Prediction(indicator_code=CODE, frame_indices=(5,), visibility="visible")
    wrong = Prediction(indicator_code=CODE, frame_indices=(9,), visibility="needs_measurement")
    score = score_clip([label(0, 4, 4), label(1, 8, 10)], [matched, wrong], 1)
    assert score.visibility_checked == 2
    assert score.visibility_correct == 1


def test_recheck_table_is_two_by_two() -> None:
    score = score_clip(
        [label(0, 4, 4)],
        [prediction((4,), recheck="yes"), prediction((20,), recheck="no"), prediction((22,), recheck="unclear")],
        1,
    )
    assert score.recheck == {"yes_tp": 1, "yes_not_tp": 0, "other_tp": 0, "other_not_tp": 2}


def test_metric_maths_on_a_hand_computed_fixture() -> None:
    # TP=2, FP=1, FN=1: precision 2/3, recall 2/3, F1 2/3, micro == macro here.
    scores = [
        score_clip([label(0, 4, 4)], [prediction((4,))], 1),
        score_clip([label(0, 10, 10)], [prediction((10,))], 1),
        score_clip([], [prediction((30,))], 1),
        score_clip([label(0, 50, 50)], [], 1),
    ]
    summary = summarize(scores)
    assert summary["true_positives"] == 2
    assert summary["false_positives"] == 1
    assert summary["false_negatives"] == 1
    assert summary["precision"] == pytest.approx(2 / 3)
    assert summary["recall"] == pytest.approx(2 / 3)
    assert summary["f1"] == pytest.approx(2 / 3)
    assert summary["macro_precision"] == pytest.approx(2 / 3)
    assert summary["macro_recall"] == pytest.approx(2 / 3)
    assert summary["macro_f1"] == pytest.approx(2 / 3)
    assert summary["grounding_rate"] == pytest.approx(2 / 3)
    assert summary["per_indicator"][CODE] == {"tp": 2, "fp": 1, "fn": 1}


def test_macro_averages_over_indicators_and_micro_does_not() -> None:
    scores = [
        score_clip([label(0, 4, 4)], [prediction((4,))], 1),  # CODE: 1 TP
        score_clip([], [prediction((9,), code=OTHER), prediction((10,), code=OTHER)], 1),
    ]
    summary = summarize(scores)
    # Micro: 1 TP, 2 FP -> 1/3. Macro: CODE 1.0, OTHER 0.0 -> 0.5.
    assert summary["precision"] == pytest.approx(1 / 3)
    assert summary["macro_precision"] == pytest.approx(0.5)


def test_empty_summary_has_undefined_ratios() -> None:
    summary = summarize([])
    assert summary["precision"] is None
    assert summary["grounding_rate"] is None
