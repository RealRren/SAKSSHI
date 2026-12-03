"""LLM client protocol, the Gemini implementation and an offline fake."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, Sequence, TypeVar

from pydantic import BaseModel

from . import SaakshiError, load_yaml

DEFAULT_CONFIG_PATH = "config/models.yaml"
MODEL_KEYS = ("extraction", "comparison", "voice", "translation")


class LLMError(SaakshiError):
    """A model call failed or returned something the schema rejects."""


class MissingApiKeyError(LLMError):
    """GEMINI_API_KEY is not set."""


@dataclass(frozen=True)
class TextPart:
    text: str


@dataclass(frozen=True)
class FilePart:
    data: bytes
    mime_type: str


Part = TextPart | FilePart

TModel = TypeVar("TModel", bound=BaseModel)


class LLMClient(Protocol):
    def generate_structured(
        self, parts: Sequence[Part], schema: type[TModel], model: str
    ) -> tuple[str, TModel]:
        """Send parts, return (raw response text, parsed schema instance)."""


def load_models(path: str | Path | None = None) -> dict[str, str]:
    """Model names come only from config/models.yaml."""
    data = load_yaml(path or DEFAULT_CONFIG_PATH)
    models: dict[str, str] = {}
    for key in MODEL_KEYS:
        value = data.get(key)
        if not value or not isinstance(value, str):
            raise SaakshiError(f"{path or DEFAULT_CONFIG_PATH} is missing a model name for {key!r}")
        models[key] = value
    return models


MIME_OVERRIDES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".3gp": "audio/3gpp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}


def mime_for(path: str | Path) -> str:
    suffix = Path(path).suffix.lower()
    if suffix in MIME_OVERRIDES:
        return MIME_OVERRIDES[suffix]
    raise LLMError(f"unsupported media type: {path}")


class GeminiClient:
    """Official google-genai SDK, structured output constrained to a Pydantic schema."""

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key or not key.strip():
            raise MissingApiKeyError(
                "GEMINI_API_KEY is not set. Set the GEMINI_API_KEY environment "
                "variable (see README, 'Spike harness'); never commit it."
            )
        try:
            from google import genai
        except ImportError as exc:  # pragma: no cover - dependency is declared
            raise LLMError("google-genai is not installed: pip install -e .") from exc
        self._types = __import__("google.genai.types", fromlist=["types"])
        self._client = genai.Client(api_key=key)
        # Last call's token usage, when the SDK reports it (SPEC-007).
        self.last_usage: dict[str, int] | None = None

    def generate_structured(
        self, parts: Sequence[Part], schema: type[TModel], model: str
    ) -> tuple[str, TModel]:
        types = self._types
        contents: list[Any] = []
        for part in parts:
            if isinstance(part, TextPart):
                contents.append(part.text)
            else:
                contents.append(types.Part.from_bytes(data=part.data, mime_type=part.mime_type))
        try:
            response = self._client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        except Exception as exc:
            raise LLMError(f"Gemini call failed (model={model}): {exc}") from exc

        self.last_usage = self._usage(response)
        raw_text = getattr(response, "text", None) or ""
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, schema):
            return raw_text, parsed
        try:
            if isinstance(parsed, dict):
                return raw_text, schema.model_validate(parsed)
            if raw_text:
                return raw_text, schema.model_validate_json(raw_text)
        except Exception as exc:
            raise LLMError(
                f"Gemini response did not match {schema.__name__} (model={model}): {exc}"
            ) from exc
        raise LLMError(f"Gemini returned no parsable content for {schema.__name__} (model={model})")

    @staticmethod
    def _usage(response: Any) -> dict[str, int] | None:
        """Token counts when the SDK provides them; None otherwise."""
        meta = getattr(response, "usage_metadata", None)
        if meta is None:
            return None
        counts = {
            "prompt_tokens": int(getattr(meta, "prompt_token_count", 0) or 0),
            "output_tokens": int(getattr(meta, "candidates_token_count", 0) or 0),
            "total_tokens": int(getattr(meta, "total_token_count", 0) or 0),
        }
        if not any(counts.values()):
            return None
        return counts


FRAME_LABEL_RE = re.compile(r"^FRAME (\S+) t=")


class CannedClient:
    """Canned answers for `SAAKSHI_FAKE_LLM=1` (tests and UI development only).

    It reads the frame IDs the pipeline labelled in the request and always cites
    the first one, so the demo screens have something grounded to show. It also
    cites one frame that was never sent, so the evidence-check rejection path is
    visible. No network call, no key, never used for real footage.
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def generate_structured(
        self, parts: Sequence[Part], schema: type[TModel], model: str
    ) -> tuple[str, TModel]:
        from .schemas import (
            ExtractionResponse,
            Observation,
            RecheckResult,
            TranslationItem,
            TranslationResponse,
            VoiceNoteResult,
        )

        self.calls.append({"parts": list(parts), "schema": schema, "model": model})
        if schema is RecheckResult:
            result = RecheckResult(
                supported="yes",
                reason="CANNED RESPONSE: the cited frame appears to show the described damage.",
            )
            return json.dumps(result.model_dump(mode="json")), result  # type: ignore[return-value]

        if schema is TranslationResponse:
            lines = [
                line
                for part in parts
                if isinstance(part, TextPart)
                for line in part.text.splitlines()
                if line.strip()
            ]
            target = "TA" if "Tamil" in " ".join(lines) else "SI"
            # The prompt numbers each input line; canned output keeps that numbering.
            numbered = [line for line in lines if line[0].isdigit() and ". " in line]
            result = TranslationResponse(
                items=[
                    TranslationItem(
                        index=int(line.split(".", 1)[0]),
                        text=f"CANNED {target}: {line.split('. ', 1)[1]}",
                    )
                    for line in numbered
                ]
            )
            return json.dumps(result.model_dump(mode="json")), result  # type: ignore[return-value]

        if schema is VoiceNoteResult:
            result = VoiceNoteResult(
                detected_language="si",
                transcript_original=None,
                english_summary="CANNED: the speaker reports cracking on the wall.",
                key_terms=["cracks"],
                intelligible=True,
            )
            return json.dumps(result.model_dump(mode="json")), result  # type: ignore[return-value]

        frame_ids = [
            match.group(1)
            for part in parts
            if isinstance(part, TextPart)
            for match in [FRAME_LABEL_RE.match(part.text)]
            if match is not None
        ]
        if not frame_ids:
            raise LLMError("CannedClient found no frame labels in the request")
        first = frame_ids[0]
        prefix, component, idx = first.rsplit("-", 2)
        observations = [
            Observation(
                component=component,  # type: ignore[arg-type]
                indicator_code="wall_cracking_or_spalling",
                description_en="CANNED: cracking visible near the cited frame.",
                frame_ids=[first],
                visibility="visible",
                confidence="low",
            ),
            Observation(
                component=component,  # type: ignore[arg-type]
                indicator_code="visible_foundation_cracks",
                description_en="CANNED: ungrounded claim, must be rejected by the evidence check.",
                frame_ids=[f"{prefix}-{component}-{int(idx) + 900:04d}"],
                visibility="visible",
                confidence="low",
            ),
        ]
        parsed = ExtractionResponse(
            observations=observations,
            not_observable=["measurements"],
            notes="CANNED RESPONSE (SAAKSHI_FAKE_LLM=1); no model was called.",
        )
        return json.dumps(parsed.model_dump(mode="json")), parsed  # type: ignore[return-value]


class FakeClient:
    """Deterministic canned responses for offline tests. No network, no key."""

    def __init__(self, responses: Sequence[BaseModel | dict[str, Any] | str] | None = None) -> None:
        self._responses = list(responses or [])
        self.calls: list[dict[str, Any]] = []

    def generate_structured(
        self, parts: Sequence[Part], schema: type[TModel], model: str
    ) -> tuple[str, TModel]:
        self.calls.append({"parts": list(parts), "schema": schema, "model": model})
        if not self._responses:
            raise LLMError("FakeClient has no canned response queued")
        item = self._responses.pop(0)
        if isinstance(item, schema):
            return json.dumps(item.model_dump(mode="json")), item
        if isinstance(item, BaseModel):
            payload = item.model_dump(mode="json")
            return json.dumps(payload), schema.model_validate(payload)
        if isinstance(item, str):
            return item, schema.model_validate_json(item)
        return json.dumps(item), schema.model_validate(item)
