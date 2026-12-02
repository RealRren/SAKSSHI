"""Frame extraction: IDs, timestamps, stable hashes, metadata, invalid component."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from saakshi.frames import (
    FrameError,
    InvalidComponent,
    extract_frames,
    format_timestamp,
    probe_clip,
)


def test_extract_three_second_clip(test_clip: Path, tmp_path: Path) -> None:
    frames = extract_frames(test_clip, tmp_path / "run", "INS-0001", "walls", fps=2.0)

    # 3 s at 2 fps == 6 frames; ffmpeg's fps filter may land one either side.
    assert abs(len(frames) - 6) <= 1
    assert [frame.frame_id for frame in frames] == [
        f"INS-0001-walls-{index:04d}" for index in range(len(frames))
    ]
    assert [frame.t_ms for frame in frames] == [round(i * 1000 / 2.0) for i in range(len(frames))]
    assert all(Path(frame.path).is_file() for frame in frames)
    assert all(re.fullmatch(r"[0-9a-f]{64}", frame.sha256) for frame in frames)
    assert all(re.fullmatch(r"[0-9a-f]{16}", frame.phash) for frame in frames)

    index = json.loads((tmp_path / "run" / "frames_index.json").read_text(encoding="utf-8"))
    assert index["inspection_id"] == "INS-0001"
    assert index["component"] == "walls"
    assert index["fps"] == 2.0
    assert len(index["frames"]) == len(frames)
    assert index["clip"]["duration_s"] == pytest.approx(3.0, abs=0.5)
    assert index["clip"]["codec"]
    assert index["clip"]["width"] == 320 and index["clip"]["height"] == 240
    assert re.fullmatch(r"[0-9a-f]{64}", index["clip"]["sha256"])


def test_ids_and_hashes_are_stable_across_runs(test_clip: Path, tmp_path: Path) -> None:
    first = extract_frames(test_clip, tmp_path / "a", "INS-0002", "roof")
    second = extract_frames(test_clip, tmp_path / "b", "INS-0002", "roof")
    assert [(f.frame_id, f.sha256, f.phash) for f in first] == [
        (f.frame_id, f.sha256, f.phash) for f in second
    ]


def test_invalid_component_raises(test_clip: Path, tmp_path: Path) -> None:
    with pytest.raises(InvalidComponent):
        extract_frames(test_clip, tmp_path / "bad", "INS-0003", "chimney")


def test_invalid_fps_raises(test_clip: Path, tmp_path: Path) -> None:
    with pytest.raises(FrameError):
        extract_frames(test_clip, tmp_path / "bad", "INS-0004", "walls", fps=0)


def test_missing_clip_raises(tmp_path: Path) -> None:
    with pytest.raises(FrameError):
        probe_clip(tmp_path / "nope.mp4")


def test_format_timestamp() -> None:
    assert format_timestamp(0) == "00:00.0"
    assert format_timestamp(500) == "00:00.5"
    assert format_timestamp(10500) == "00:10.5"
    assert format_timestamp(61000) == "01:01.0"
