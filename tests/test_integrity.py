"""Integrity checks: pure functions, one test per check (SPEC-006)."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

import imagehash
from PIL import Image, ImageDraw

from saakshi.integrity import (
    FrameRef,
    MediaRef,
    Thresholds,
    capture_time_flags,
    clip_reused_elsewhere,
    clip_too_short,
    component_missing,
    frame_near_duplicate_elsewhere,
    hamming,
    load_thresholds,
    media_reused_across_components,
)
from saakshi.integrity.checks import parse_time

NOW = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
# Distinct enough patterns; the config threshold is tested separately.
T = Thresholds(
    phash_distance=10,
    capture_time_future_grace_minutes=5,
    capture_time_max_age_days=3,
    min_clip_duration_s=3,
    required_components=("roof", "walls", "foundation", "floor"),
    severities={
        "clip_reused_elsewhere": "warning",
        "frame_near_duplicate_elsewhere": "warning",
        "media_reused_across_components": "warning",
        "capture_time_missing": "info",
        "capture_time_after_upload": "warning",
        "capture_time_too_old": "warning",
        "clip_too_short": "info",
        "component_missing": "info",
    },
)


def patterned(seed: int, size: int = 256) -> Image.Image:
    image = Image.new("RGB", (size, size), (245, 245, 240))
    draw = ImageDraw.Draw(image)
    rng = random.Random(seed)
    for _ in range(8):
        x, y = rng.randrange(size - 80), rng.randrange(size - 80)
        draw.rectangle(
            [x, y, x + rng.randrange(20, 70), y + rng.randrange(20, 70)],
            fill=(rng.randrange(256), rng.randrange(256), rng.randrange(256)),
        )
    draw.ellipse([size // 3, size // 3, size // 2, size // 2], outline=(20, 20, 20), width=6)
    return image


def frame(
    frame_id: str,
    image: Image.Image,
    *,
    inspection_id: str = "insp-a",
    component: str = "walls",
    sha256: str | None = None,
) -> FrameRef:
    return FrameRef(
        inspection_id=inspection_id,
        frame_id=frame_id,
        component=component,
        sha256=sha256 or f"sha-{frame_id}",
        phash=str(imagehash.phash(image)),
    )


def media(
    *,
    inspection_id: str = "insp-a",
    clip_id: int = 1,
    component: str = "walls",
    sha256: str = "sha-a",
    media_kind: str = "video",
    capture_time: datetime | None = NOW,
    uploaded_at: datetime | None = NOW,
    duration_s: float | None = 6.0,
) -> MediaRef:
    return MediaRef(
        inspection_id=inspection_id,
        clip_id=clip_id,
        component=component,
        media_kind=media_kind,
        sha256=sha256,
        frame_id=f"{inspection_id}-{component}-0000",
        capture_time=capture_time,
        uploaded_at=uploaded_at,
        duration_s=duration_s,
    )


def test_config_thresholds_are_loaded_from_yaml() -> None:
    thresholds = load_thresholds()
    assert 0 <= thresholds.phash_distance <= 64
    assert thresholds.capture_time_future_grace_minutes == 5
    assert thresholds.capture_time_max_age_days == 3
    assert thresholds.min_clip_duration_s == 3
    assert thresholds.required_components == ("roof", "walls", "foundation", "floor")
    assert thresholds.severity("clip_reused_elsewhere") == "warning"
    assert thresholds.severity("component_missing") == "info"
    assert thresholds.local_timezone == "Asia/Colombo"


def test_same_file_in_another_inspection_is_flagged() -> None:
    flags = clip_reused_elsewhere(
        [media(sha256="same")],
        [media(inspection_id="insp-b", clip_id=7, component="roof", sha256="same")],
        T,
    )
    assert [flag.code for flag in flags] == ["clip_reused_elsewhere"]
    assert flags[0].severity == "warning"
    assert flags[0].evidence["other_inspection_id"] == "insp-b"
    assert flags[0].evidence["other_frame_id"] == "insp-b-roof-0000"
    assert "Possible reuse" in flags[0].explanation
    assert "fraud" not in flags[0].explanation.lower()


def test_different_files_are_not_flagged_as_reused() -> None:
    assert clip_reused_elsewhere([media(sha256="a")], [media(inspection_id="insp-b", sha256="b")], T) == []


def test_exact_duplicate_frame_in_another_inspection_is_flagged() -> None:
    image = patterned(1)
    flags = frame_near_duplicate_elsewhere(
        [frame("insp-a-walls-0000", image)],
        [frame("insp-b-roof-0000", image, inspection_id="insp-b", component="roof", sha256="sha-insp-a-walls-0000")],
        T,
    )
    assert [flag.code for flag in flags] == ["frame_near_duplicate_elsewhere"]
    assert flags[0].evidence["distance"] == 0
    assert flags[0].evidence["same_file"] is True
    assert flags[0].evidence["other_frame_id"] == "insp-b-roof-0000"


def test_resized_near_duplicate_is_flagged() -> None:
    image = patterned(2)
    resized = image.resize((128, 128), Image.Resampling.LANCZOS)
    duplicate = frame("insp-b-roof-0000", resized, inspection_id="insp-b", component="roof")
    assert hamming(frame("insp-a-walls-0000", image).phash, duplicate.phash) <= T.phash_distance

    flags = frame_near_duplicate_elsewhere(
        [frame("insp-a-walls-0000", image)], [duplicate], T
    )
    assert len(flags) == 1
    assert flags[0].evidence["same_file"] is False


def test_unrelated_pair_is_not_flagged() -> None:
    left = frame("insp-a-walls-0000", patterned(3))
    right = frame("insp-b-roof-0000", patterned(4), inspection_id="insp-b", component="roof")
    assert hamming(left.phash, right.phash) > T.phash_distance
    assert frame_near_duplicate_elsewhere([left], [right], T) == []


def test_same_file_under_two_components_is_flagged() -> None:
    image = patterned(5)
    frames = [
        frame("insp-a-walls-0000", image, sha256="same"),
        frame("insp-a-roof-0000", image, component="roof", sha256="same"),
    ]
    flags = media_reused_across_components(frames, T)
    assert [flag.code for flag in flags] == ["media_reused_across_components"]
    assert flags[0].evidence["kind"] == "file"
    assert {flags[0].component, flags[0].evidence["other_component"]} == {"walls", "roof"}


def test_near_duplicate_under_two_components_is_flagged() -> None:
    image = patterned(6)
    frames = [
        frame("insp-a-walls-0000", image),
        frame("insp-a-floor-0000", image.resize((192, 192)), component="floor"),
    ]
    flags = media_reused_across_components(frames, T)
    assert len(flags) == 1
    assert flags[0].evidence["kind"] == "frame"


def test_same_component_is_not_cross_component_reuse() -> None:
    image = patterned(7)
    frames = [
        frame("insp-a-walls-0000", image),
        frame("insp-a-walls-0001", image),
    ]
    assert media_reused_across_components(frames, T) == []


def test_missing_capture_time_is_info() -> None:
    flags = capture_time_flags([media(capture_time=None)], NOW, T)
    assert [flag.code for flag in flags] == ["capture_time_missing"]
    assert flags[0].severity == "info"


def test_capture_time_after_upload_is_flagged() -> None:
    flags = capture_time_flags(
        [media(capture_time=NOW + timedelta(minutes=30), uploaded_at=NOW)], NOW, T
    )
    assert [flag.code for flag in flags] == ["capture_time_after_upload"]
    assert flags[0].severity == "warning"


def test_capture_time_within_grace_is_not_flagged() -> None:
    flags = capture_time_flags(
        [media(capture_time=NOW + timedelta(minutes=4), uploaded_at=NOW)], NOW, T
    )
    assert flags == []


def test_capture_time_before_the_inspection_is_flagged() -> None:
    flags = capture_time_flags(
        [media(capture_time=NOW - timedelta(days=10), uploaded_at=NOW + timedelta(hours=1))],
        NOW,
        T,
    )
    assert [flag.code for flag in flags] == ["capture_time_too_old"]
    assert flags[0].evidence["max_age_days"] == 3


def test_fresh_capture_time_is_not_flagged() -> None:
    flags = capture_time_flags(
        [media(capture_time=NOW - timedelta(days=1), uploaded_at=NOW)], NOW, T
    )
    assert flags == []


def test_short_clip_is_flagged_and_photos_are_not() -> None:
    flags = clip_too_short([media(duration_s=2.4)], T)
    assert [flag.code for flag in flags] == ["clip_too_short"]
    assert flags[0].severity == "info"
    assert clip_too_short([media(duration_s=3.0)], T) == []
    assert clip_too_short([media(media_kind="image", duration_s=None)], T) == []


def test_missing_required_components_are_flagged() -> None:
    flags = component_missing(["walls"], T)
    assert [flag.component for flag in flags] == ["roof", "foundation", "floor"]
    assert all(flag.code == "component_missing" for flag in flags)
    assert component_missing(["roof", "walls", "foundation", "floor"], T) == []


def test_parse_time_accepts_iso_and_exif() -> None:
    # ffprobe creation_time is already UTC.
    assert parse_time("2026-12-03T10:00:00.000000Z") == datetime(
        2026, 12, 3, 10, 0, tzinfo=timezone.utc
    )
    # A naive EXIF time is local time (Asia/Colombo, UTC+5:30) -> 04:30 UTC.
    assert parse_time("2026:12:03 10:00:00") == datetime(
        2026, 12, 3, 4, 30, tzinfo=timezone.utc
    )
    assert parse_time("2026:12:03 10:00:00", "UTC") == datetime(
        2026, 12, 3, 10, 0, tzinfo=timezone.utc
    )
    assert parse_time(None) is None
    assert parse_time("not a time") is None


def test_naive_exif_equal_to_local_upload_time_is_not_after_upload() -> None:
    """The PR #6 review fix: EXIF is local time, upload time is UTC."""
    capture = parse_time("2026:12:03 10:00:00")  # 04:30 UTC in Colombo
    uploaded = datetime(2026, 12, 3, 4, 35, tzinfo=timezone.utc)
    created = datetime(2026, 12, 3, 5, 0, tzinfo=timezone.utc)
    assert capture_time_flags(
        [media(capture_time=capture, uploaded_at=uploaded)], created, T
    ) == []

    # Reading the same EXIF value as UTC is what used to raise a false warning.
    mistaken = parse_time("2026:12:03 10:00:00", "UTC")
    assert [
        flag.code
        for flag in capture_time_flags(
            [media(capture_time=mistaken, uploaded_at=uploaded)], created, T
        )
    ] == ["capture_time_after_upload"]
