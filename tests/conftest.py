"""Shared fixtures. Offline only: no network, no API key."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def test_clip(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A deterministic ~3 s synthetic clip, generated with ffmpeg (no real footage)."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is not on PATH; install it to run the frame tests")
    path = tmp_path_factory.mktemp("clip") / "testsrc.mp4"
    base = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=3:size=320x240:rate=25",
    ]
    attempts = (["-c:v", "libx264", "-pix_fmt", "yuv420p"], ["-c:v", "mpeg4"])
    errors = []
    for codec in attempts:
        result = subprocess.run(base + codec + [str(path)], capture_output=True, text=True)
        if result.returncode == 0 and path.is_file():
            return path
        errors.append(result.stderr.strip())
    pytest.fail("could not generate the fixture clip: " + " | ".join(errors))
