"""Key parity and safety of the en/si/ta dictionaries (SPEC-009)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "src" / "i18n"
REPORT = ROOT / "src" / "saakshi" / "report" / "i18n"
FORBIDDEN = ("eligible", "approved", "safe", "fraud", "fake", "compensation amount")


def load(directory: Path, lang: str) -> dict[str, str]:
    data = json.loads((directory / f"{lang}.json").read_text(encoding="utf-8"))
    return {
        key: str(value)
        for key, value in data.items()
        if not key.startswith("_")
    }


@pytest.mark.parametrize("directory", [WEB, REPORT], ids=["web", "report"])
@pytest.mark.parametrize("lang", ["si", "ta"])
def test_dictionary_has_exactly_the_english_keys(directory: Path, lang: str) -> None:
    english = load(directory, "en")
    translated = load(directory, lang)
    assert sorted(english) == sorted(translated)
    assert all(translated[key].strip() for key in translated)


@pytest.mark.parametrize("directory", [WEB, REPORT], ids=["web", "report"])
@pytest.mark.parametrize("lang", ["si", "ta"])
def test_translated_dictionaries_are_flagged_for_review(directory: Path, lang: str) -> None:
    data = json.loads((directory / f"{lang}.json").read_text(encoding="utf-8"))
    assert data["_review_status"] == "needs native speaker review"


@pytest.mark.parametrize("directory", [WEB, REPORT], ids=["web", "report"])
@pytest.mark.parametrize("lang", ["en", "si", "ta"])
def test_no_forbidden_decision_words(directory: Path, lang: str) -> None:
    texts = load(directory, lang)
    # Whole words only: "structural safety" is a legitimate negation, not a claim.
    patterns = [re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE) for word in FORBIDDEN]
    offending = [
        f"{key}={value}"
        for key, value in texts.items()
        if any(pattern.search(value) for pattern in patterns)
    ]
    assert offending == []


def test_report_covers_both_building_types() -> None:
    english = load(REPORT, "en")
    for building_type in ("load_bearing_wall_building", "concrete_building"):
        assert f"building_type.{building_type}" in english
    for lang in ("si", "ta"):
        translated = load(REPORT, lang)
        assert translated["building_type.load_bearing_wall_building"]
        assert translated["building_type.concrete_building"]
