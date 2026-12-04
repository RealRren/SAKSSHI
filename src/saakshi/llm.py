"""LLM client protocol, the Gemini implementation and an offline fake."""

from __future__ import annotations

import json
import os
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence, TypeVar

from pydantic import BaseModel

from . import SaakshiError, load_yaml

DEFAULT_CONFIG_PATH = "config/models.yaml"
MODEL_KEYS = ("extraction", "recheck", "comparison", "voice", "translation")

# SPEC-010 reliability: what a failed call means for retry and fallback.
RETRY_STATUSES: frozenset[int] = frozenset({429})
FALLBACK_STATUSES: frozenset[int] = frozenset({404})
FATAL_STATUSES: frozenset[int] = frozenset({400, 401, 403})
MAX_ATTEMPTS = 3
BASE_DELAY_S = 1.0
JITTER_FRACTION = 0.25
NETWORK_ERROR_MARKERS = (
    "timeout",
    "timed out",
    "deadline exceeded",
    "connection reset",
    "connection aborted",
    "connection refused",
    "connection error",
    "temporarily unavailable",
    "service unavailable",
    "network is unreachable",
    "dns",
)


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
    """Primary model names, one per role, from config/models.yaml only."""
    target = path or DEFAULT_CONFIG_PATH
    data = load_yaml(target)
    models: dict[str, str] = {}
    for key in MODEL_KEYS:
        value = data.get(key)
        if not value or not isinstance(value, str):
            raise SaakshiError(f"{target} is missing a model name for {key!r}")
        models[key] = value
    return models


class ModelChain(str):
    """A role's model name plus its fallbacks.

    Subclasses str so the primary name can be stored, logged and cached exactly as
    before; `.models` is what the retry/fallback client actually tries in order.
    """

    role: str
    primary: str
    fallbacks: tuple[str, ...]

    def __new__(cls, role: str, primary: str, fallbacks: Sequence[str] = ()) -> ModelChain:
        ordered = tuple(dict.fromkeys(name for name in fallbacks if name and name != primary))
        instance = str.__new__(cls, primary)
        instance.role = role
        instance.primary = primary
        instance.fallbacks = ordered
        return instance

    @property
    def models(self) -> tuple[str, ...]:
        return (self.primary, *self.fallbacks)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"ModelChain({self.role!r}, {self.primary!r}, {list(self.fallbacks)!r})"


def load_model_chains(path: str | Path | None = None) -> dict[str, ModelChain]:
    """Role -> ModelChain, including `<role>_fallbacks`, from config/models.yaml."""
    target = path or DEFAULT_CONFIG_PATH
    data = load_yaml(target)
    chains: dict[str, ModelChain] = {}
    for role in MODEL_KEYS:
        primary = data.get(role)
        if not primary or not isinstance(primary, str):
            raise SaakshiError(f"{target} is missing a model name for {role!r}")
        fallbacks = data.get(f"{role}_fallbacks", [])
        if fallbacks is None:
            fallbacks = []
        if not isinstance(fallbacks, list) or any(
            not isinstance(name, str) or not name.strip() for name in fallbacks
        ):
            raise SaakshiError(
                f"{target}: {role}_fallbacks must be a list of model names"
            )
        chains[role] = ModelChain(role, primary, fallbacks)
    return chains


def resolve_model_chain(
    value: str | ModelChain | None, role: str, chains: Mapping[str, ModelChain] | None = None
) -> ModelChain:
    """`--model` may name a role, repeat a configured model name, or be a literal."""
    table = dict(chains or load_model_chains())
    if value is None:
        return table[role]
    if isinstance(value, ModelChain):
        return value
    text = value.strip()
    if not text:
        raise SaakshiError("--model must be a config role or a model name")
    if text in table:
        return table[text]
    # A literal model name has no configured fallbacks: it is used as given.
    return ModelChain(role, text)


def http_status(exc: BaseException) -> int | None:
    """The HTTP status an exception carries, if any (google-genai and friends)."""
    for attribute in ("status_code", "code"):
        value = getattr(exc, attribute, None)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if isinstance(status, int):
        return status
    match = re.search(r"\b(?:4\d{2}|5\d{2})\b", str(exc))
    if match:
        return int(match.group(0))
    return None


def error_kind(exc: BaseException) -> str:
    """`retry` (same model again), `fallback` (next model) or `fatal` (give up)."""
    status = http_status(exc)
    if status is not None:
        if status in FATAL_STATUSES:
            return "fatal"
        if status in FALLBACK_STATUSES:
            return "fallback"
        if status in RETRY_STATUSES or 500 <= status < 600:
            return "retry"
        return "fatal"
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return "retry"
    text = str(exc).lower()
    if any(marker in text for marker in NETWORK_ERROR_MARKERS):
        return "retry"
    return "fatal"


class ModelCallError(LLMError):
    """One model call failed; `status` keeps the HTTP code for retry decisions."""

    def __init__(self, message: str, *, model: str, status: int | None) -> None:
        super().__init__(message)
        self.model = model
        self.status = status


@dataclass(frozen=True)
class ModelAttempt:
    model: str
    attempt: int
    error: str


class ModelChainError(LLMError):
    """Every model in the chain failed; the message lists each model's last error."""

    def __init__(self, role: str, attempts: Sequence[ModelAttempt], last: BaseException) -> None:
        self.role = role
        self.attempts = tuple(attempts)
        self.last_error = last
        lines: list[str] = []
        for model in dict.fromkeys(attempt.model for attempt in attempts):
            mine = [attempt for attempt in attempts if attempt.model == model]
            lines.append(f"{model} ({len(mine)} attempt(s)): {mine[-1].error}")
        super().__init__(f"every model failed for {role}: " + "; ".join(lines))


def backoff_seconds(attempt: int, *, jitter: Callable[[float], float] | None = None) -> float:
    """1 s, 2 s, 4 s ... with +/-25% jitter; `attempt` is the failed attempt number."""
    delay = BASE_DELAY_S * (2 ** (attempt - 1))
    spread = jitter or (lambda value: random.uniform(1 - JITTER_FRACTION, 1 + JITTER_FRACTION) * value)
    return max(0.0, float(spread(delay)))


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
            # Keep the HTTP status: the retry/fallback client decides from it.
            raise ModelCallError(
                f"Gemini call failed (model={model}): {exc}",
                model=model,
                status=http_status(exc),
            ) from exc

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


def client_kind(client: LLMClient) -> str:
    """The underlying client's class name, looking through wrappers."""
    inner = getattr(client, "inner_name", None)
    if isinstance(inner, str):
        return inner
    return type(client).__name__


class FallbackClient:
    """Retry and model fallback for every call (SPEC-010 section 1).

    For one model: 3 attempts on a retryable error (429, 5xx, network), sleeping
    1 s then 2 s with +/-25% jitter. Once its attempts are spent, the next model in
    the chain is tried. A 404 (model gone for this account) skips straight to the
    next model. A 400/401/403 fails immediately: no retry, no fallback.

    `sleeper` and `jitter` are injectable so tests never wait.
    """

    def __init__(
        self,
        client: LLMClient,
        chains: Mapping[str, ModelChain] | None = None,
        *,
        attempts: int = MAX_ATTEMPTS,
        sleeper: Callable[[float], None] = time.sleep,
        jitter: Callable[[float], float] | None = None,
    ) -> None:
        if attempts < 1:
            raise SaakshiError(f"attempts must be >= 1, got {attempts}")
        self.client = client
        self.chains: dict[str, ModelChain] = dict(chains or load_model_chains())
        self.attempts = attempts
        self._sleep = sleeper
        self._jitter = jitter
        self.last_model: str | None = None
        self.last_attempts: list[ModelAttempt] = []
        self.sleeps: list[float] = []
        self._by_name: dict[str, ModelChain] = {}
        for chain in self.chains.values():
            for name in chain.models:
                self._by_name.setdefault(name, chain)

    @property
    def inner_name(self) -> str:
        return type(self.client).__name__

    @property
    def calls(self) -> list[dict[str, Any]]:
        return getattr(self.client, "calls", [])

    @property
    def last_usage(self) -> dict[str, int] | None:
        usage = getattr(self.client, "last_usage", None)
        return usage if isinstance(usage, dict) else None

    def models_for(self, model: str | ModelChain) -> tuple[str, ...]:
        """The ordered models to try: an explicit chain, a configured name, or one name."""
        if isinstance(model, ModelChain):
            return model.models
        text = str(model).strip()
        if not text:
            raise SaakshiError("no model given")
        chain = self.chains.get(text) or self._by_name.get(text)
        return chain.models if chain is not None else (text,)

    def generate_structured(
        self, parts: Sequence[Part], schema: type[TModel], model: str
    ) -> tuple[str, TModel]:
        role = model.role if isinstance(model, ModelChain) else str(model)
        models = self.models_for(model)
        attempts: list[ModelAttempt] = []
        last: BaseException | None = None
        for name in models:
            for attempt in range(1, self.attempts + 1):
                try:
                    result = self.client.generate_structured(parts, schema, name)
                except Exception as exc:  # noqa: BLE001 - classified below
                    last = exc
                    attempts.append(
                        ModelAttempt(name, attempt, f"{type(exc).__name__}: {exc}")
                    )
                    self.last_attempts = attempts
                    kind = error_kind(exc)
                    if kind == "fatal":
                        raise ModelChainError(role, attempts, exc) from exc
                    if kind == "retry" and attempt < self.attempts:
                        delay = backoff_seconds(attempt, jitter=self._jitter)
                        self.sleeps.append(delay)
                        self._sleep(delay)
                        continue
                    break
                else:
                    self.last_model = name
                    self.last_attempts = attempts
                    return result
        assert last is not None  # the loops always record an error before exiting
        raise ModelChainError(role, attempts, last) from last
