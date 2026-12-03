"""One batched Gemini call translating observation descriptions to Sinhala or Tamil.

The report never blocks on translation: any failure returns `(None, note)` and the
template prints the English text with that note (SPEC-005 section 4, SPEC-009).
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .. import load_prompt
from ..llm import FilePart, LLMClient, Part, TextPart
from ..schemas import TranslationResponse
from ..trace import Tracer

TRANSLATE_PROMPT_FILE = "prompts/translate_si_v1.md"

# Report language -> (prompt file, language name used in error notes).
TRANSLATION_TARGETS: dict[str, tuple[str, str]] = {
    "si": (TRANSLATE_PROMPT_FILE, "Sinhala"),
    "ta": ("prompts/translate_ta_v1.md", "Tamil"),
}


def target_for(lang: str) -> tuple[str, str] | None:
    """(prompt file, language name) for a report language, or None if it is not translated."""
    return TRANSLATION_TARGETS.get(lang)


def render_translate_prompt(descriptions: Sequence[str], lang: str = "si") -> str:
    """Numbered input lines; the template's numbering is what maps back."""
    target = TRANSLATION_TARGETS.get(lang)
    if target is None:
        raise ValueError(f"no translation target for language {lang!r}")
    lines = "\n".join(
        f"{index}. {text}" for index, text in enumerate(descriptions, start=1)
    )
    return f"{load_prompt(Path(target[0]).name)}\n\nInput lines:\n{lines}"


def _parse(descriptions: Sequence[str], parsed: TranslationResponse) -> dict[int, str]:
    """Accept only one translated line per input line, with the same index."""
    translated: dict[int, str] = {}
    for item in parsed.items:
        if not 1 <= item.index <= len(descriptions):
            continue
        if not item.text.strip():
            continue
        translated[item.index] = item.text.strip()
    return translated


def translate_descriptions(
    descriptions: Sequence[str],
    *,
    client: LLMClient,
    model: str,
    tracer: Tracer,
    lang: str = "si",
) -> tuple[dict[str, str] | None, str | None]:
    """Return ({description_en: translation}, failure note). Never raises."""
    target = TRANSLATION_TARGETS.get(lang)
    if target is None:
        return None, f"no translation target for language {lang!r}"
    unique = list(dict.fromkeys(descriptions))
    if not unique:
        return {}, None

    prompt_text = render_translate_prompt(unique, lang)
    parts: list[Part] = [TextPart(prompt_text)]
    try:
        parsed = tracer.call(
            client,
            parts,
            TranslationResponse,
            model,
            prompt_text=prompt_text,
        )
    except Exception as exc:  # noqa: BLE001 - the report must never block
        return None, f"{type(exc).__name__}: {exc}"

    translated = _parse(unique, parsed)  # type: ignore[arg-type]
    if not translated:
        return None, "the translation returned no usable lines"
    mapping = {
        text: translated[index]
        for index, text in enumerate(unique, start=1)
        if index in translated
    }
    missing = [text for text in unique if text not in mapping]
    if missing:
        return None, f"the translation skipped {len(missing)} of {len(unique)} lines"
    return mapping, None


__all__ = [
    "FilePart",
    "TRANSLATE_PROMPT_FILE",
    "TRANSLATION_TARGETS",
    "render_translate_prompt",
    "target_for",
    "translate_descriptions",
]
