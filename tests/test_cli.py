"""CLI surface: every command has --help, and a missing key fails clearly."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMANDS = ("frames", "extract", "recheck", "voice", "video-timestamps", "rules")


def run_cli(*args: str, cwd: Path = ROOT, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "saakshi.cli", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )


def test_top_level_help_lists_every_command() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    for command in COMMANDS:
        assert command in result.stdout


@pytest.mark.parametrize("command", COMMANDS)
def test_subcommand_help(command: str) -> None:
    result = run_cli(command, "--help")
    assert result.returncode == 0
    assert command.replace("-", " ") in result.stdout or "usage" in result.stdout


def test_extract_without_api_key_fails_clearly(test_clip: Path, tmp_path: Path) -> None:
    env = {key: value for key, value in os.environ.items() if key != "GEMINI_API_KEY"}
    result = run_cli(
        "extract",
        "--clip",
        str(test_clip),
        "--inspection",
        "INS-CLI",
        "--component",
        "walls",
        cwd=tmp_path,
        env=env,
    )
    assert result.returncode == 1
    assert "GEMINI_API_KEY" in result.stderr


def test_recheck_without_extraction_fails_clearly(tmp_path: Path) -> None:
    result = run_cli(
        "recheck", "--inspection", "INS-NONE", "--component", "walls", cwd=tmp_path
    )
    assert result.returncode == 1
    assert "extraction.json" in result.stderr
