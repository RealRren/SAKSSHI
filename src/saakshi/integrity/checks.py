"""Pure integrity checks: given hashes, timestamps and config, return flags.

Deterministic, no model, no I/O. Explanations are informational and never
claim fraud, tampering or an automated decision.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Iterable, Sequence

import imagehash

# Every reuse flag starts with this phrase; the UI and report use it as-is.
REUSE_WORDING = "Possible reuse — check"

MAX_MATCHES_PER_CLIP = 3

# EXIF DateTimeOriginal carries no timezone; the configured local zone is used.
DEFAULT_LOCAL_TIMEZONE = "Asia/Colombo"
_FIXED_OFFSETS = {
    "Asia/Colombo": timedelta(hours=5, minutes=30),
    "UTC": timedelta(0),
}


@dataclass(frozen=True)
class MediaRef:
    """One active clip or photo, with the metadata the checks need."""

    inspection_id: str
    clip_id: int
    component: str
    media_kind: str
    sha256: str
    frame_id: str | None = None
    capture_time: datetime | None = None
    uploaded_at: datetime | None = None
    duration_s: float | None = None


@dataclass(frozen=True)
class FrameRef:
    """One extracted frame (or photo), already hashed."""

    inspection_id: str
    frame_id: str
    component: str
    sha256: str
    phash: str


@dataclass(frozen=True)
class Thresholds:
    phash_distance: int
    capture_time_future_grace_minutes: int
    capture_time_max_age_days: int
    min_clip_duration_s: float
    required_components: tuple[str, ...]
    severities: dict[str, str] = field(default_factory=dict)
    local_timezone: str = DEFAULT_LOCAL_TIMEZONE

    def severity(self, code: str) -> str:
        return self.severities.get(code, "info")


@dataclass(frozen=True)
class Flag:
    """One raised flag, before storage."""

    code: str
    severity: str
    component: str | None
    evidence: dict[str, Any]
    explanation: str


def local_zone(name: str) -> tzinfo:
    """The configured local zone, with a fixed-offset fallback without tzdata."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(name)
    except Exception:  # noqa: BLE001 - Windows without tzdata, or unknown zone
        offset = _FIXED_OFFSETS.get(name)
        if offset is None:
            raise ValueError(
                f"unknown local timezone {name!r} and no tz database is available; "
                "install tzdata or use a zone with a built-in fallback"
            ) from None
        return timezone(offset, name)


def parse_time(
    value: Any, local_timezone: str = DEFAULT_LOCAL_TIMEZONE
) -> datetime | None:
    """Parse ffprobe/ISO timestamps and EXIF `YYYY:MM:DD HH:MM:SS` to UTC.

    EXIF has no timezone: a naive value is read in `local_timezone` (config
    `integrity.yaml: local_timezone`) and converted to UTC. ffprobe
    `creation_time` is already UTC and is left alone. Unparseable values give
    None, which becomes `capture_time_missing`.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    moment: datetime | None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            moment = datetime.strptime(text, "%Y:%m:%d %H:%M:%S")
        except ValueError:
            return None
    if moment is None:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=local_zone(local_timezone))
    return moment.astimezone(timezone.utc)


def hamming(left: str, right: str) -> int:
    """pHash Hamming distance (0..64 for the default 8x8 hash)."""
    return int(imagehash.hex_to_hash(left) - imagehash.hex_to_hash(right))


def _seconds(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


def clip_reused_elsewhere(
    media: Sequence[MediaRef],
    others: Sequence[MediaRef],
    thresholds: Thresholds,
) -> list[Flag]:
    """The same file (sha256) is already stored in another inspection."""
    by_sha: dict[str, list[MediaRef]] = {}
    for other in others:
        by_sha.setdefault(other.sha256, []).append(other)
    flags: list[Flag] = []
    for item in media:
        matches = [
            other
            for other in by_sha.get(item.sha256, [])
            if other.inspection_id != item.inspection_id
        ][:MAX_MATCHES_PER_CLIP]
        for other in matches:
            flags.append(
                Flag(
                    code="clip_reused_elsewhere",
                    severity=thresholds.severity("clip_reused_elsewhere"),
                    component=item.component,
                    evidence={
                        "sha256": item.sha256,
                        "clip_id": item.clip_id,
                        "component": item.component,
                        "frame_id": item.frame_id,
                        "other_clip_id": other.clip_id,
                        "other_component": other.component,
                        "other_inspection_id": other.inspection_id,
                        "other_frame_id": other.frame_id,
                    },
                    explanation=(
                        f"{REUSE_WORDING}: this file is byte-identical to a "
                        f"{other.media_kind} in inspection {other.inspection_id} "
                        f"(component {other.component})."
                    ),
                )
            )
    return flags


def frame_near_duplicate_elsewhere(
    frames: Sequence[FrameRef],
    other_frames: Sequence[FrameRef],
    thresholds: Thresholds,
) -> list[Flag]:
    """A frame is visually close to the best-matching frame of another inspection."""
    flags: list[Flag] = []
    for frame in frames:
        best: tuple[int, FrameRef] | None = None
        for other in other_frames:
            if other.inspection_id == frame.inspection_id:
                continue
            distance = hamming(frame.phash, other.phash)
            if best is None or distance < best[0]:
                best = (distance, other)
        if best is None or best[0] > thresholds.phash_distance:
            continue
        distance, other = best
        same_file = frame.sha256 == other.sha256
        flags.append(
            Flag(
                code="frame_near_duplicate_elsewhere",
                severity=thresholds.severity("frame_near_duplicate_elsewhere"),
                component=frame.component,
                evidence={
                    "frame_id": frame.frame_id,
                    "component": frame.component,
                    "other_frame_id": other.frame_id,
                    "other_component": other.component,
                    "other_inspection_id": other.inspection_id,
                    "distance": distance,
                    "same_file": same_file,
                },
                explanation=(
                    f"{REUSE_WORDING}: the closest frame in inspection "
                    f"{other.inspection_id} (component {other.component}) is at pHash "
                    f"distance {distance} of 64"
                    + ("; the file bytes are identical." if same_file else ".")
                ),
            )
        )
    return flags


def media_reused_across_components(
    frames: Sequence[FrameRef],
    thresholds: Thresholds,
) -> list[Flag]:
    """The same file, or a near-duplicate frame, sits under two components."""
    best_by_pair: dict[tuple[str, str], tuple[int, FrameRef, FrameRef]] = {}
    ordered = list(frames)
    for index, left in enumerate(ordered):
        for right in ordered[index + 1 :]:
            if left.component == right.component:
                continue
            distance = hamming(left.phash, right.phash)
            if distance > thresholds.phash_distance:
                continue
            key = tuple(sorted((left.component, right.component)))
            if key not in best_by_pair or distance < best_by_pair[key][0]:
                best_by_pair[key] = (distance, left, right)

    flags: list[Flag] = []
    for key in sorted(best_by_pair):
        distance, left, right = best_by_pair[key]
        same_file = left.sha256 == right.sha256
        flags.append(
            Flag(
                code="media_reused_across_components",
                severity=thresholds.severity("media_reused_across_components"),
                component=left.component,
                evidence={
                    "kind": "file" if same_file else "frame",
                    "sha256": left.sha256 if same_file else None,
                    "frame_id": left.frame_id,
                    "component": left.component,
                    "other_frame_id": right.frame_id,
                    "other_component": right.component,
                    "distance": distance,
                },
                explanation=(
                    f"{REUSE_WORDING}: "
                    + (
                        "the same file"
                        if same_file
                        else f"a visually similar frame (pHash distance {distance} of 64)"
                    )
                    + f" also appears under component {right.component}."
                ),
            )
        )
    return flags


def capture_time_flags(
    media: Sequence[MediaRef],
    inspection_created_at: datetime | None,
    thresholds: Thresholds,
) -> list[Flag]:
    """Missing, future and stale capture timestamps."""
    flags: list[Flag] = []
    for item in media:
        base = {
            "clip_id": item.clip_id,
            "component": item.component,
            "media_kind": item.media_kind,
            "frame_id": item.frame_id,
        }
        if item.capture_time is None:
            flags.append(
                Flag(
                    code="capture_time_missing",
                    severity=thresholds.severity("capture_time_missing"),
                    component=item.component,
                    evidence=dict(base),
                    explanation=(
                        "Capture time is missing from the file metadata, so when this "
                        f"{item.media_kind} was recorded cannot be checked."
                    ),
                )
            )
            continue
        if item.uploaded_at is not None:
            latest = item.uploaded_at + timedelta(
                minutes=thresholds.capture_time_future_grace_minutes
            )
            if item.capture_time > latest:
                minutes = (item.capture_time - item.uploaded_at).total_seconds() / 60
                flags.append(
                    Flag(
                        code="capture_time_after_upload",
                        severity=thresholds.severity("capture_time_after_upload"),
                        component=item.component,
                        evidence={
                            **base,
                            "capture_time": item.capture_time.isoformat(),
                            "uploaded_at": item.uploaded_at.isoformat(),
                            "minutes_after_upload": round(minutes, 1),
                        },
                        explanation=(
                            "The file's capture time is "
                            f"{_seconds(minutes)} min after it was uploaded; the device "
                            "clock or the file timestamp may be wrong."
                        ),
                    )
                )
        if inspection_created_at is not None:
            oldest = inspection_created_at - timedelta(
                days=thresholds.capture_time_max_age_days
            )
            if item.capture_time < oldest:
                days = (inspection_created_at - item.capture_time).total_seconds() / 86400
                flags.append(
                    Flag(
                        code="capture_time_too_old",
                        severity=thresholds.severity("capture_time_too_old"),
                        component=item.component,
                        evidence={
                            **base,
                            "capture_time": item.capture_time.isoformat(),
                            "inspection_created_at": inspection_created_at.isoformat(),
                            "days_before_inspection": round(days, 1),
                            "max_age_days": thresholds.capture_time_max_age_days,
                        },
                        explanation=(
                            "The file's capture time is "
                            f"{_seconds(days)} days before this inspection was created "
                            f"(limit {thresholds.capture_time_max_age_days} days)."
                        ),
                    )
                )
    return flags


def clip_too_short(
    media: Sequence[MediaRef], thresholds: Thresholds
) -> list[Flag]:
    """Video shorter than the capture guidance asks for."""
    flags: list[Flag] = []
    for item in media:
        if item.media_kind != "video" or item.duration_s is None:
            continue
        if item.duration_s >= thresholds.min_clip_duration_s:
            continue
        flags.append(
            Flag(
                code="clip_too_short",
                severity=thresholds.severity("clip_too_short"),
                component=item.component,
                evidence={
                    "clip_id": item.clip_id,
                    "component": item.component,
                    "duration_s": item.duration_s,
                    "min_duration_s": thresholds.min_clip_duration_s,
                },
                explanation=(
                    f"The clip is {_seconds(item.duration_s)} s long; the guidance asks "
                    f"for at least {_seconds(thresholds.min_clip_duration_s)} s held on "
                    "any damage."
                ),
            )
        )
    return flags


def component_missing(
    components: Iterable[str], thresholds: Thresholds
) -> list[Flag]:
    """A required component has no media at all."""
    present = set(components)
    flags: list[Flag] = []
    for component in thresholds.required_components:
        if component in present:
            continue
        flags.append(
            Flag(
                code="component_missing",
                severity=thresholds.severity("component_missing"),
                component=component,
                evidence={"component": component, "required": True},
                explanation=f"No media was captured for the required component {component}.",
            )
        )
    return flags
