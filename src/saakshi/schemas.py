"""Pydantic schemas for the spike harness (docs/03_MVP_SPEC.md section 3)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal, get_args

from pydantic import BaseModel, Field

from . import load_yaml

Component = Literal[
    "roof",
    "walls",
    "foundation",
    "floor",
    "doors_windows",
    "electrical",
    "water_marks",
    "surroundings_slope",
]
COMPONENTS: tuple[str, ...] = get_args(Component)

RULES_PATH = "config/rules/ndrsc_drs_10_2026.yaml"


@lru_cache(maxsize=1)
def allowed_indicator_codes() -> tuple[str, ...]:
    """Allowed indicator codes, loaded from the rules YAML (never duplicated in code).

    Visible-only signals from s5.III plus the material codes used by s5.VI
    (wall_material / roof_material values), plus "other".
    """
    rules = load_yaml(RULES_PATH)
    codes: list[str] = []
    for criterion in rules.get("criteria", []):
        kind = criterion.get("kind")
        if kind == "any_indicator":
            codes.extend(criterion.get("visible_only_signals", []))
        elif kind == "any_of":
            for condition in criterion.get("conditions", []):
                if condition.get("input") in ("wall_material", "roof_material"):
                    value = condition.get("value")
                    if isinstance(value, list):
                        codes.extend(str(item) for item in value)
    codes.append("other")
    unique = tuple(dict.fromkeys(codes))
    if len(unique) < 2:
        raise ValueError(f"no indicator codes found in {RULES_PATH}")
    return unique


_INDICATOR_CODES = allowed_indicator_codes()

# Literal with the codes unpacked from config; pydantic rejects anything else.
IndicatorCode = Literal[_INDICATOR_CODES]  # type: ignore[valid-type]


class Observation(BaseModel):
    """One damage observation, grounded by frame IDs the code has seen."""

    component: Component
    indicator_code: IndicatorCode
    description_en: str = Field(max_length=200)
    frame_ids: list[str] = Field(min_length=1)
    visibility: Literal["visible", "needs_measurement"]
    confidence: Literal["low", "medium", "high"]
    voice_note_excerpt: str | None = None


class ExtractionResponse(BaseModel):
    observations: list[Observation] = Field(default_factory=list)
    not_observable: list[str] = Field(default_factory=list)
    notes: str = ""


class RecheckResult(BaseModel):
    supported: Literal["yes", "no", "unclear"]
    reason: str


class VoiceResult(BaseModel):
    """E5 output: voice note -> English summary, key terms, detected language."""

    language_detected: str
    english_summary: str
    key_terms: list[str] = Field(default_factory=list)
    intelligible: bool
    notes: str = ""


class TimestampItem(BaseModel):
    description_en: str = Field(max_length=200)
    mm_ss: str = Field(pattern=r"^\d{2}:\d{2}$")


class VideoTimestampsResponse(BaseModel):
    """E4 output: native video input asked for MM:SS per damage item."""

    items: list[TimestampItem] = Field(default_factory=list)
    notes: str = ""


class RejectedObservation(BaseModel):
    observation: Observation
    reason: str


class TranslationItem(BaseModel):
    """One translated line (`text`) for one numbered English input line (D10)."""

    index: int = Field(ge=1)
    text: str = Field(min_length=1)


class TranslationResponse(BaseModel):
    """Gemini output for the batched description translation of one report."""

    items: list[TranslationItem] = Field(default_factory=list)


class VoiceNoteResult(BaseModel):
    """SPEC-009 voice note: what was said, in which language, and whether it was clear."""

    detected_language: str
    transcript_original: str | None = None
    english_summary: str = ""
    key_terms: list[str] = Field(default_factory=list)
    intelligible: bool = True
