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
OBSERVATION_CODES_PATH = "config/observation_codes.yaml"
CODE_LANGUAGES: tuple[str, ...] = ("en", "si", "ta")


@lru_cache(maxsize=1)
def non_indicator_code_labels() -> dict[str, dict[str, str]]:
    """Non-indicator codes and their en/si/ta labels, from config/observation_codes.yaml.

    These are recorded as evidence only: the rules engine never reads this file.
    """
    data = load_yaml(OBSERVATION_CODES_PATH)
    entries = data.get("non_indicator_codes")
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{OBSERVATION_CODES_PATH} has no non_indicator_codes")
    labels: dict[str, dict[str, str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"{OBSERVATION_CODES_PATH}: each entry must be a mapping")
        code = entry.get("code")
        if not isinstance(code, str) or not code.strip():
            raise ValueError(f"{OBSERVATION_CODES_PATH}: an entry has no code")
        if code in labels:
            raise ValueError(f"{OBSERVATION_CODES_PATH}: duplicate code {code!r}")
        labels_for_code = entry.get("labels")
        if not isinstance(labels_for_code, dict):
            raise ValueError(f"{OBSERVATION_CODES_PATH}: {code!r} has no labels")
        missing = [
            lang
            for lang in CODE_LANGUAGES
            if not str(labels_for_code.get(lang) or "").strip()
        ]
        if missing:
            raise ValueError(
                f"{OBSERVATION_CODES_PATH}: {code!r} has no label for {missing}"
            )
        labels[code] = {lang: str(labels_for_code[lang]) for lang in CODE_LANGUAGES}
    return labels


def non_indicator_codes() -> tuple[str, ...]:
    """Codes that are recorded as evidence but are not guideline indicators."""
    return tuple(non_indicator_code_labels())


def is_non_indicator_code(code: str) -> bool:
    return code in non_indicator_code_labels()


def observation_code_label(code: str, lang: str) -> str | None:
    """The non-indicator label for `lang`; None for any other code."""
    labels_for_code = non_indicator_code_labels().get(code)
    if labels_for_code is None:
        return None
    return labels_for_code.get(lang) or labels_for_code.get("en")


@lru_cache(maxsize=1)
def rules_indicator_codes() -> tuple[str, ...]:
    """The guideline-side codes: s5.III visible signals plus s5.VI material codes."""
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
    unique = tuple(dict.fromkeys(codes))
    if len(unique) < 2:
        raise ValueError(f"no indicator codes found in {RULES_PATH}")
    return unique


@lru_cache(maxsize=1)
def allowed_indicator_codes() -> tuple[str, ...]:
    """Every code the model may return, loaded from both YAMLs (never in code).

    Guideline codes (rules YAML) + non-indicator codes (observation_codes.yaml) +
    "other". The two sets must not overlap: one code means one thing.
    """
    guideline = rules_indicator_codes()
    extra = non_indicator_codes()
    overlap = sorted(set(guideline) & set(extra))
    if overlap:
        raise ValueError(
            f"codes appear in both the rules YAML and {OBSERVATION_CODES_PATH}: {overlap}"
        )
    return tuple(dict.fromkeys((*guideline, *extra, "other")))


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
