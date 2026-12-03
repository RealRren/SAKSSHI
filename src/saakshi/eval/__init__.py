"""Evaluation runner: labelled clips -> reproducible model/grounding metrics.

Nothing here is a model call by itself: the runner reuses the SPEC-001 pipeline
(`run_extraction`, `validate_frame_ids`, `recheck`) and only adds labels,
matching, metrics and the generated results file. Every number in
`evaluation/RESULTS.md` must come from here.
"""

from __future__ import annotations

from .agreement import agreement_metrics, cohens_kappa, match_two_annotators
from .labels import ClipLabels, LabelItem, load_labels, load_labels_dir, load_tolerance
from .matching import (
    ClipScore,
    LabelRef,
    Prediction,
    match_predictions,
    score_clip,
    summarize,
)
from .report import render_results, write_results
from .runner import EvalError, run_evaluation

__all__ = [
    "ClipLabels",
    "ClipScore",
    "EvalError",
    "LabelItem",
    "LabelRef",
    "Prediction",
    "agreement_metrics",
    "cohens_kappa",
    "load_labels",
    "load_labels_dir",
    "load_tolerance",
    "match_predictions",
    "match_two_annotators",
    "render_results",
    "run_evaluation",
    "score_clip",
    "summarize",
    "write_results",
]
