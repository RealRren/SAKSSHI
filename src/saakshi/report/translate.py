"""One batched Gemini call translating observation descriptions to Sinhala.

The report never blocks on translation: any failure returns `(None, note)` and the
template prints the English text with that note (SPEC-005 section 4).
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .. import load_prompt
from ..llm import FilePart, LLMClient, Part, TextPart
from ..schemas import TranslationResponse
from ..trace import Tracer

TRANSLATE_PROMPT_FILE = "prompts/translate_si_v1.md"


def render_translate_prompt(descriptions: Sequence[str]) -> str:
    """Numbered input lines; the template's numbering is what maps back."""
    lines = "\n".join(
        f"{index}. {text}" for index, text in enumerate(descriptions, start=1)
    )
    return f"{load_prompt(Path(TRANSLATE_PROMPT_FILE).name)}\n\nInput lines:\n{lines}"


def _parse(descriptions: Sequence[str], parsed: TranslationResponse) -> dict[int, str]:
    """Accept only one Sinhala line per input line, with the same index."""
    translated: dict[int, str] = {}
    for item in parsed.items:
        if not 1 <= item.index <= len(descriptions):
            continue
        if not item.sinhala.strip():
            continue
        translated[item.index] = item.sinhala.strip()
    return translated


def translate_descriptions(
    descriptions: Sequence[str],
    *,
    client: LLMClient,
    model: str,
    tracer: Tracer,
) -> tuple[dict[str, str] | None, str | None]:
    """Return ({description_en: sinhala}, failure note). Never raises."""
    unique = list(dict.fromkeys(descriptions))
    if not unique:
        return {}, None

    prompt_text = render_translate_prompt(unique)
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
    "render_translate_prompt",
    "translate_descriptions",
]
