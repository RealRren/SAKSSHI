"""Gather stored evidence, run every check, and keep flags in the store.

Re-running replaces open flags and keeps acknowledged ones (matched on code and
evidence), so an officer's acknowledgement survives later uploads.
"""

from __future__ import annotations

import json
from typing import Any

from .. import load_yaml
from ..store import Store
from .checks import (
    DEFAULT_LOCAL_TIMEZONE,
    Flag,
    FrameRef,
    MediaRef,
    Thresholds,
    capture_time_flags,
    clip_reused_elsewhere,
    clip_too_short,
    component_missing,
    frame_near_duplicate_elsewhere,
    media_reused_across_components,
    parse_time,
)

CONFIG_PATH = "config/integrity.yaml"


def load_thresholds() -> Thresholds:
    """Thresholds from `config/integrity.yaml`; never hard-coded in code."""
    data = load_yaml(CONFIG_PATH)
    severities = {
        str(code): str(severity)
        for code, severity in (data.get("severities") or {}).items()
    }
    return Thresholds(
        phash_distance=int(data["phash_distance_threshold"]),
        capture_time_future_grace_minutes=int(
            data["capture_time_future_grace_minutes"]
        ),
        capture_time_max_age_days=int(data["capture_time_max_age_days"]),
        min_clip_duration_s=float(data["min_clip_duration_s"]),
        required_components=tuple(str(item) for item in data["required_components"]),
        severities=severities,
        local_timezone=str(data.get("local_timezone") or DEFAULT_LOCAL_TIMEZONE),
    )


def _first_frames(store: Store) -> dict[int, str]:
    first: dict[int, str] = {}
    for frame in store.all_frames():
        first.setdefault(int(frame["clip_id"]), str(frame["frame_id"]))
    return first


def _media(store: Store, local_timezone: str) -> list[MediaRef]:
    first = _first_frames(store)
    rows: list[MediaRef] = []
    for clip in store.all_active_clips():
        metadata = json.loads(clip["metadata_json"] or "{}")
        rows.append(
            MediaRef(
                inspection_id=str(clip["inspection_id"]),
                clip_id=int(clip["id"]),
                component=str(clip["component"]),
                media_kind=str(clip["media_kind"]),
                sha256=str(clip["sha256"]),
                frame_id=first.get(int(clip["id"])),
                capture_time=parse_time(
                    metadata.get("capture_time") or metadata.get("creation_time"),
                    local_timezone,
                ),
                uploaded_at=parse_time(clip["uploaded_at"], local_timezone),
                duration_s=(
                    float(metadata["duration_s"])
                    if metadata.get("duration_s") is not None
                    else None
                ),
            )
        )
    return rows


def _frames(store: Store) -> list[FrameRef]:
    return [
        FrameRef(
            inspection_id=str(row["inspection_id"]),
            frame_id=str(row["frame_id"]),
            component=str(row["component"]),
            sha256=str(row["sha256"]),
            phash=str(row["phash"]),
        )
        for row in store.all_frames()
    ]


def run_checks(
    store: Store, inspection_id: str, thresholds: Thresholds | None = None
) -> list[Flag]:
    """Every flag that applies to one inspection, in a stable order."""
    settings = thresholds or load_thresholds()
    inspection = store.get_inspection(inspection_id)
    if inspection is None:
        raise ValueError(f"inspection not found: {inspection_id}")

    media = _media(store, settings.local_timezone)
    frames = _frames(store)
    own_media = [item for item in media if item.inspection_id == inspection_id]
    other_media = [item for item in media if item.inspection_id != inspection_id]
    own_frames = [item for item in frames if item.inspection_id == inspection_id]
    other_frames = [item for item in frames if item.inspection_id != inspection_id]

    flags: list[Flag] = []
    flags.extend(clip_reused_elsewhere(own_media, other_media, settings))
    flags.extend(frame_near_duplicate_elsewhere(own_frames, other_frames, settings))
    flags.extend(media_reused_across_components(own_frames, settings))
    flags.extend(
        capture_time_flags(
            own_media,
            parse_time(inspection["created_at"], settings.local_timezone),
            settings,
        )
    )
    flags.extend(clip_too_short(own_media, settings))
    flags.extend(component_missing((item.component for item in own_media), settings))
    return flags


def _evidence_json(flag: Flag) -> str:
    return json.dumps(flag.evidence, sort_keys=True, ensure_ascii=False)


def refresh_integrity(
    store: Store, inspection_id: str, thresholds: Thresholds | None = None
) -> list[dict[str, Any]]:
    """Recompute flags: replace open ones, keep acknowledged ones."""
    flags = run_checks(store, inspection_id, thresholds)
    existing = store.integrity_flags(inspection_id)
    acknowledged = {
        (row["code"], row["evidence_json"])
        for row in existing
        if row["status"] == "acknowledged"
    }
    store.delete_open_integrity_flags(inspection_id)
    seen: set[tuple[str, str]] = set()
    for flag in flags:
        evidence_json = _evidence_json(flag)
        key = (flag.code, evidence_json)
        if key in acknowledged or key in seen:
            continue
        seen.add(key)
        store.add_integrity_flag(
            inspection_id=inspection_id,
            code=flag.code,
            severity=flag.severity,
            component=flag.component,
            evidence=flag.evidence,
            explanation=flag.explanation,
        )
    return store.integrity_flags(inspection_id)


__all__ = ["CONFIG_PATH", "load_thresholds", "refresh_integrity", "run_checks"]
