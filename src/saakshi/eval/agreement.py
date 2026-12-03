"""Inter-annotator agreement: one annotator's labels scored against another's."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from .labels import ClipLabels, LabelError, load_labels_dir, load_tolerance
from .matching import LabelRef, Prediction, score_clip, summarize


def _label_refs(labels: ClipLabels) -> list[LabelRef]:
    return [
        LabelRef(
            index=index,
            indicator_code=item.indicator_code,
            frame_start=item.frame_start,
            frame_end=item.frame_end,
            visibility=item.visibility,
        )
        for index, item in enumerate(labels.items)
    ]


def _predictions(labels: ClipLabels) -> list[Prediction]:
    """Annotator B's items, with every frame of their range as the cited frames."""
    return [
        Prediction(
            indicator_code=item.indicator_code,
            frame_indices=tuple(range(item.frame_start, item.frame_end + 1)),
            visibility=item.visibility,
            observation_index=index,
        )
        for index, item in enumerate(labels.items)
    ]


def cohens_kappa(pairs: Sequence[tuple[bool, bool]]) -> float | None:
    """Cohen's kappa for paired yes/no decisions; None when it is undefined."""
    if not pairs:
        return None
    total = len(pairs)
    observed = sum(1 for left, right in pairs if left == right) / total
    left_yes = sum(1 for left, _ in pairs if left) / total
    right_yes = sum(1 for _, right in pairs if right) / total
    expected = left_yes * right_yes + (1 - left_yes) * (1 - right_yes)
    if expected >= 1:
        return None
    return (observed - expected) / (1 - expected)


def _codes(labels: Sequence[ClipLabels]) -> list[str]:
    seen: set[str] = set()
    for clip in labels:
        seen.update(item.indicator_code for item in clip.items)
    return sorted(seen)


def match_two_annotators(
    a: Sequence[ClipLabels], b: Sequence[ClipLabels], tolerance: int
) -> dict[str, Any]:
    """Score annotator B against annotator A (clip by clip, and per code)."""
    a_by_id = {clip.clip_id: clip for clip in a}
    b_by_id = {clip.clip_id: clip for clip in b}
    if set(a_by_id) != set(b_by_id):
        only_a = sorted(set(a_by_id) - set(b_by_id))
        only_b = sorted(set(b_by_id) - set(a_by_id))
        raise LabelError(
            "annotator label sets differ: "
            f"only in A: {only_a or 'none'}; only in B: {only_b or 'none'}"
        )

    codes = _codes([*a, *b])
    scores = []
    clip_rows: list[dict[str, Any]] = []
    kappa_pairs: list[tuple[bool, bool]] = []
    per_code_pairs: dict[str, list[tuple[bool, bool]]] = {code: [] for code in codes}

    for clip_id in sorted(a_by_id):
        clip_a = a_by_id[clip_id]
        clip_b = b_by_id[clip_id]
        if clip_a.component != clip_b.component:
            raise LabelError(f"{clip_id}: annotators disagree on the component")
        score = score_clip(_label_refs(clip_a), _predictions(clip_b), tolerance)
        scores.append(score)
        clip_rows.append(
            {
                "clip_id": clip_id,
                "true_positives": score.true_positives,
                "false_positives": len(score.false_positives),
                "false_negatives": len(score.false_negatives),
            }
        )
        for code in codes:
            left = any(item.indicator_code == code for item in clip_a.items)
            right = any(item.indicator_code == code for item in clip_b.items)
            kappa_pairs.append((left, right))
            per_code_pairs[code].append((left, right))

    summary = summarize(scores)
    return {
        "clips": len(clip_rows),
        "tolerance": tolerance,
        "true_positives": summary["true_positives"],
        "false_positives": summary["false_positives"],
        "false_negatives": summary["false_negatives"],
        "precision": summary["precision"],
        "recall": summary["recall"],
        "f1": summary["f1"],
        "kappa": cohens_kappa(kappa_pairs),
        "kappa_by_code": {code: cohens_kappa(pairs) for code, pairs in per_code_pairs.items()},
        "decisions": len(kappa_pairs),
        "per_clip": clip_rows,
    }


def agreement_metrics(
    dir_a: str | Path,
    dir_b: str | Path,
    tolerance: int | None = None,
) -> dict[str, Any]:
    """Load both label sets and score B against A."""
    settings = load_tolerance() if tolerance is None else tolerance
    return match_two_annotators(
        load_labels_dir(dir_a), load_labels_dir(dir_b), settings
    )
