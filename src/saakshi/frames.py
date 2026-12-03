"""Frame extraction (ffmpeg) and clip metadata (ffprobe). Deterministic by design."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import imagehash
from PIL import Image
from pydantic import BaseModel

from . import SaakshiError
from .schemas import COMPONENTS


class FrameError(SaakshiError):
    """ffmpeg/ffprobe problem or unusable input."""


class FfmpegNotFound(FrameError):
    """ffmpeg and/or ffprobe is not on PATH."""


class InvalidComponent(FrameError):
    """The component is not one of the checklist components."""


class Frame(BaseModel):
    frame_id: str
    t_ms: int
    path: str
    sha256: str
    phash: str


class ClipMetadata(BaseModel):
    path: str
    sha256: str
    duration_s: float | None = None
    creation_time: str | None = None
    codec: str | None = None
    width: int | None = None
    height: int | None = None


def format_timestamp(t_ms: int) -> str:
    """mm:ss.s used in frame labels and reports (e.g. 10500 -> '00:10.5')."""
    total = t_ms / 1000
    minutes = int(total // 60)
    seconds = total - 60 * minutes
    return f"{minutes:02d}:{seconds:04.1f}"


def require_ffmpeg() -> None:
    missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
    if missing:
        raise FfmpegNotFound(
            "ffmpeg/ffprobe not found on PATH (missing: "
            + ", ".join(missing)
            + "). Install ffmpeg (e.g. `winget install Gyan.FFmpeg`) and reopen the terminal."
        )


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(command: list[str], action: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise FrameError(f"{action} failed (exit {result.returncode}): {detail[-500:]}")
    return result


def probe_clip(clip: str | Path) -> ClipMetadata:
    """Read duration, container creation_time, codec, size and file hash via ffprobe."""
    require_ffmpeg()
    path = Path(clip)
    if not path.is_file():
        raise FrameError(f"clip not found: {path}")
    result = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        "ffprobe",
    )
    data = json.loads(result.stdout or "{}")
    format_info = data.get("format") or {}
    tags = {str(k).lower(): v for k, v in (format_info.get("tags") or {}).items()}
    video_streams = [
        stream for stream in data.get("streams") or [] if stream.get("codec_type") == "video"
    ]
    stream = video_streams[0] if video_streams else {}

    duration = format_info.get("duration") or stream.get("duration")
    try:
        duration_s: float | None = float(duration)
    except (TypeError, ValueError):
        duration_s = None
    return ClipMetadata(
        path=str(path),
        sha256=file_sha256(path),
        duration_s=duration_s,
        creation_time=tags.get("creation_time"),
        codec=stream.get("codec_name"),
        width=stream.get("width"),
        height=stream.get("height"),
    )


def _check_args(fps: float, component: str) -> None:
    if component not in COMPONENTS:
        raise InvalidComponent(
            f"invalid component {component!r}; expected one of: {', '.join(COMPONENTS)}"
        )
    if not isinstance(fps, (int, float)) or fps <= 0:
        raise FrameError(f"fps must be a positive number, got {fps!r}")


def extract_frames(
    clip: str | Path,
    out_dir: str | Path,
    inspection_id: str,
    component: str,
    fps: float = 2.0,
) -> list[Frame]:
    """Extract frames at a fixed rate and write frames_index.json into out_dir.

    Frame IDs are `{inspection_id}-{component}-{idx:04d}` with idx from 0 and
    t_ms = round(idx * 1000 / fps). The same input and fps give the same IDs,
    frame bytes and hashes.
    """
    _check_args(fps, component)
    require_ffmpeg()
    clip_path = Path(clip)
    if not clip_path.is_file():
        raise FrameError(f"clip not found: {clip_path}")

    out_path = Path(out_dir)
    frames_dir = out_path / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale in frames_dir.glob("*.jpg"):
        stale.unlink()

    _run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(clip_path),
            "-vf",
            f"fps={fps:g}",
            "-q:v",
            "2",
            str(frames_dir / "%04d.jpg"),
        ],
        "ffmpeg frame extraction",
    )

    frames: list[Frame] = []
    files = sorted(frames_dir.glob("*.jpg"))
    for idx, frame_path in enumerate(files):
        with Image.open(frame_path) as image:
            phash = str(imagehash.phash(image))
        frames.append(
            Frame(
                frame_id=f"{inspection_id}-{component}-{idx:04d}",
                t_ms=round(idx * 1000 / fps),
                path=str(frame_path),
                sha256=file_sha256(frame_path),
                phash=phash,
            )
        )

    metadata = probe_clip(clip_path)
    index = {
        "inspection_id": inspection_id,
        "component": component,
        "fps": fps,
        "clip": metadata.model_dump(),
        "frames": [frame.model_dump() for frame in frames],
    }
    (out_path / "frames_index.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return frames
