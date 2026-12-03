"""Saakshi spike harness: frame-ID grounded observations from short clips."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

__version__ = "0.1.0"


class SaakshiError(Exception):
    """Base class for errors this package raises on purpose."""


def project_root() -> Path:
    """Repo root (overridable with SAAKSHI_ROOT for tests and installs)."""
    override = os.environ.get("SAAKSHI_ROOT")
    if override:
        return Path(override).resolve()
    return Path(__file__).resolve().parents[2]


PROJECT_ROOT = project_root()
CONFIG_DIR = PROJECT_ROOT / "config"
PROMPTS_DIR = PROJECT_ROOT / "prompts"


def load_yaml(relative_path: str | Path) -> dict[str, Any]:
    """Load a YAML file relative to the repo root. Clear error if absent."""
    path = Path(relative_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if not path.is_file():
        raise SaakshiError(f"missing config file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise SaakshiError(f"{path} did not contain a YAML mapping")
    return data


def load_prompt(name: str) -> str:
    """Return prompt text for a file under prompts/ (e.g. 'extract_v1.md')."""
    path = PROMPTS_DIR / name
    if not path.is_file():
        raise SaakshiError(f"missing prompt file: {path}")
    return path.read_text(encoding="utf-8").strip()
