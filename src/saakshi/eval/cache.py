"""Response cache: re-score a run without new API calls.

Each request is keyed by the model, the response schema and the exact contents
of the request (texts and file bytes), so the same key is derived from the clip
sha256, the prompt sha256 and the model plus the sent frames. With
`--reuse-cache` a missing key is an error, never a hidden API call.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Sequence, TypeVar

from pydantic import BaseModel

from .. import SaakshiError
from ..llm import FilePart, LLMClient, Part, TextPart

TModel = TypeVar("TModel", bound=BaseModel)


class CacheMiss(SaakshiError):
    """`--reuse-cache` was asked for a request that was never cached."""


def request_key(parts: Sequence[Part], schema: type[BaseModel], model: str) -> str:
    payload = {
        "model": model,
        "schema": schema.__name__,
        "parts": [
            {"text": part.text}
            if isinstance(part, TextPart)
            else {
                "file": hashlib.sha256(part.data).hexdigest(),
                "mime": part.mime_type,
            }
            for part in parts
        ],
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()


class CachingClient:
    """A client wrapper that stores and replays raw responses."""

    def __init__(
        self,
        inner: LLMClient,
        cache_dir: str | Path,
        *,
        reuse_only: bool = False,
        slot: str = "run1",
    ) -> None:
        self.inner = inner
        self.cache_dir = Path(cache_dir) / slot
        self.reuse_only = reuse_only
        self.hits = 0
        self.misses = 0
        self._last_model: str | None = None

    @property
    def last_usage(self) -> dict[str, int] | None:
        return getattr(self.inner, "last_usage", None)

    @property
    def last_model(self) -> str | None:
        """The model that produced the last response (the request's model on a hit)."""
        return self._last_model

    @property
    def inner_name(self) -> str:
        return getattr(self.inner, "inner_name", type(self.inner).__name__)

    def _path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def generate_structured(
        self, parts: Sequence[Part], schema: type[TModel], model: str
    ) -> tuple[str, TModel]:
        key = request_key(parts, schema, model)
        path = self._path(key)
        if path.is_file():
            self.hits += 1
            entry: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            self._last_model = str(entry.get("model") or model)
            return str(entry["raw"]), schema.model_validate(entry["parsed"])
        self.misses += 1
        if self.reuse_only:
            raise CacheMiss(
                "no cached response for this request; "
                f"run once without --reuse-cache first ({schema.__name__}, model={model})"
            )
        raw, parsed = self.inner.generate_structured(parts, schema, model)
        answered = getattr(self.inner, "last_model", None)
        self._last_model = answered if isinstance(answered, str) and answered else str(model)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "model": model,
                    "schema": schema.__name__,
                    "raw": raw,
                    "parsed": parsed.model_dump(mode="json"),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return raw, parsed
