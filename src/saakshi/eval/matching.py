"""Matching predictions to labels and computing metrics (pure, no model).

A prediction matches a label item when the indicator code is equal and at least
one cited frame index falls inside the label's range widened by the tolerance.
Each label item matches once; pairs are taken greedily, best overlap first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class LabelRef:
    """One labelled item, with its inclusive frame range."""

    index: int
    indicator_code: str
    frame_start: int
    frame_end: int
    visibility: str


@dataclass(frozen=True)
class Prediction:
    """One grounded model observation, as cited frame indices."""

    indicator_code: str
    frame_indices: tuple[int, ...]
    visibility: str
    recheck: str | None = None
    observation_index: int = 0


@dataclass(frozen=True)
class Match:
    prediction_index: int
    label_index: int
    overlap: int


@dataclass(frozen=True)
class ClipScore:
    matches: tuple[Match, ...]
    false_positives: tuple[int, ...]
    false_negatives: tuple[int, ...]
    grounded: tuple[int, ...]
    true_positives: int = 0
    per_indicator: dict[str, dict[str, int]] = field(default_factory=dict)
    recheck: dict[str, int] = field(default_factory=dict)
    visibility_correct: int = 0
    visibility_checked: int = 0


def _in_range(prediction: Prediction, label: LabelRef, tolerance: int) -> int:
    low = label.frame_start - tolerance
    high = label.frame_end + tolerance
    return sum(1 for index in prediction.frame_indices if low <= index <= high)


def match_predictions(
    labels: Sequence[LabelRef],
    predictions: Sequence[Prediction],
    tolerance: int,
) -> tuple[list[Match], list[int], list[int]]:
    """Return (matches, false-positive prediction indices, unmatched label indices)."""
    candidates: list[tuple[int, int, int, int]] = []
    for prediction_index, prediction in enumerate(predictions):
        for label_index, label in enumerate(labels):
            if prediction.indicator_code != label.indicator_code:
                continue
            overlap = _in_range(prediction, label, tolerance)
            if overlap:
                candidates.append((-overlap, prediction_index, label_index, overlap))
    candidates.sort()

    used_predictions: set[int] = set()
    used_labels: set[int] = set()
    matches: list[Match] = []
    for _, prediction_index, label_index, overlap in candidates:
        if prediction_index in used_predictions or label_index in used_labels:
            continue
        used_predictions.add(prediction_index)
        used_labels.add(label_index)
        matches.append(Match(prediction_index, label_index, overlap))

    false_positives = [
        index for index in range(len(predictions)) if index not in used_predictions
    ]
    false_negatives = [index for index in range(len(labels)) if index not in used_labels]
    return matches, false_positives, false_negatives


def grounded_predictions(
    labels: Sequence[LabelRef],
    predictions: Sequence[Prediction],
    tolerance: int,
) -> list[int]:
    """Predictions whose cited frames fall inside some label range of the same code."""
    grounded: list[int] = []
    for prediction_index, prediction in enumerate(predictions):
        if any(
            prediction.indicator_code == label.indicator_code
            and _in_range(prediction, label, tolerance) > 0
            for label in labels
        ):
            grounded.append(prediction_index)
    return grounded


def score_clip(
    labels: Sequence[LabelRef],
    predictions: Sequence[Prediction],
    tolerance: int,
) -> ClipScore:
    matches, false_positives, false_negatives = match_predictions(
        labels, predictions, tolerance
    )
    per_indicator: dict[str, dict[str, int]] = {}

    def bucket(code: str) -> dict[str, int]:
        return per_indicator.setdefault(code, {"tp": 0, "fp": 0, "fn": 0})

    for match in matches:
        bucket(predictions[match.prediction_index].indicator_code)["tp"] += 1
    for index in false_positives:
        bucket(predictions[index].indicator_code)["fp"] += 1
    for index in false_negatives:
        bucket(labels[index].indicator_code)["fn"] += 1

    recheck_counts = {"yes_tp": 0, "yes_not_tp": 0, "other_tp": 0, "other_not_tp": 0}
    matched_predictions = {match.prediction_index for match in matches}
    for index, prediction in enumerate(predictions):
        is_tp = index in matched_predictions
        if (prediction.recheck or "").strip().lower() == "yes":
            recheck_counts["yes_tp" if is_tp else "yes_not_tp"] += 1
        else:
            recheck_counts["other_tp" if is_tp else "other_not_tp"] += 1

    visibility_correct = 0
    visibility_checked = 0
    for match in matches:
        prediction = predictions[match.prediction_index]
        label = labels[match.label_index]
        if prediction.visibility in ("visible", "needs_measurement"):
            visibility_checked += 1
            if prediction.visibility == label.visibility:
                visibility_correct += 1

    return ClipScore(
        matches=tuple(matches),
        false_positives=tuple(false_positives),
        false_negatives=tuple(false_negatives),
        grounded=tuple(grounded_predictions(labels, predictions, tolerance)),
        true_positives=len(matches),
        per_indicator=per_indicator,
        recheck=recheck_counts,
        visibility_correct=visibility_correct,
        visibility_checked=visibility_checked,
    )


def ratio(numerator: float, denominator: float) -> float | None:
    return None if denominator == 0 else numerator / denominator


def summarize(scores: Sequence[ClipScore]) -> dict[str, Any]:
    """Micro and macro precision/recall/F1, grounding and secondary metrics."""
    tp = sum(score.true_positives for score in scores)
    fp = sum(len(score.false_positives) for score in scores)
    fn = sum(len(score.false_negatives) for score in scores)

    per_indicator: dict[str, dict[str, int]] = {}
    for score in scores:
        for code, counts in score.per_indicator.items():
            bucket = per_indicator.setdefault(code, {"tp": 0, "fp": 0, "fn": 0})
            for key in ("tp", "fp", "fn"):
                bucket[key] += counts[key]

    precisions: list[float] = []
    recalls: list[float] = []
    f1s: list[float] = []
    for counts in per_indicator.values():
        p = ratio(counts["tp"], counts["tp"] + counts["fp"])
        r = ratio(counts["tp"], counts["tp"] + counts["fn"])
        if p is not None:
            precisions.append(p)
        if r is not None:
            recalls.append(r)
        if p is not None and r is not None and p + r > 0:
            f1s.append(2 * p * r / (p + r))

    recheck = {"yes_tp": 0, "yes_not_tp": 0, "other_tp": 0, "other_not_tp": 0}
    for score in scores:
        for key in recheck:
            recheck[key] += score.recheck.get(key, 0)

    valid = sum(len(score.grounded) + len(score.false_positives) for score in scores)
    grounded = sum(len(score.grounded) for score in scores)
    visibility_checked = sum(score.visibility_checked for score in scores)
    visibility_correct = sum(score.visibility_correct for score in scores)

    return {
        "clips": len(scores),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "macro_precision": (sum(precisions) / len(precisions)) if precisions else None,
        "macro_recall": (sum(recalls) / len(recalls)) if recalls else None,
        "macro_f1": (sum(f1s) / len(f1s)) if f1s else None,
        "per_indicator": per_indicator,
        "valid_predictions": valid,
        "grounded_predictions": grounded,
        "grounding_rate": ratio(grounded, valid),
        "recheck": recheck,
        "visibility_correct": visibility_correct,
        "visibility_checked": visibility_checked,
        "visibility_accuracy": ratio(visibility_correct, visibility_checked),
    }


def format_ratio(value: float | None) -> str:
    """Stable three-decimal display; an undefined metric is an em dash."""
    return "—" if value is None else f"{value:.3f}"


def merge_counts(target: dict[str, Any], extra: Mapping[str, Any]) -> dict[str, Any]:
    """Add a runner-only counter (invalid IDs) to a summary without losing keys."""
    for key, value in extra.items():
        target[key] = value
    return target
