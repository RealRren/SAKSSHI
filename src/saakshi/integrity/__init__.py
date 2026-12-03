"""Integrity checks over captured evidence (SPEC-006).

Flags are information for the officer and the committee, never verdicts: they
never block capture, review, assessment or report generation, and nothing here
says "fraud". The checks are automated similarity and metadata heuristics, not
forensic analysis.

Checks are plain functions over hashes and timestamps (`checks.py`); the store
glue is `service.py`. Every threshold lives in `config/integrity.yaml`.
"""

from __future__ import annotations

from .checks import (
    REUSE_WORDING,
    Flag,
    FrameRef,
    MediaRef,
    Thresholds,
    capture_time_flags,
    clip_reused_elsewhere,
    clip_too_short,
    component_missing,
    frame_near_duplicate_elsewhere,
    hamming,
    media_reused_across_components,
    parse_time,
)
from .metadata import image_capture_time
from .service import load_thresholds, refresh_integrity, run_checks

__all__ = [
    "REUSE_WORDING",
    "Flag",
    "FrameRef",
    "MediaRef",
    "Thresholds",
    "capture_time_flags",
    "clip_reused_elsewhere",
    "clip_too_short",
    "component_missing",
    "frame_near_duplicate_elsewhere",
    "hamming",
    "image_capture_time",
    "load_thresholds",
    "media_reused_across_components",
    "parse_time",
    "refresh_integrity",
    "run_checks",
]
