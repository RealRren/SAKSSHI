"""JSON-lines trace of every model call (AGENTS.md: model, prompt hash, inputs, raw output)."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from pydantic import BaseModel

from . import load_prompt
from .llm import LLMClient, Part


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Tracer:
    """Writes one JSON line per model call to <directory>/<inspection_id>.jsonl."""

    def __init__(
        self,
        inspection_id: str,
        directory: str | Path = Path("traces"),
        prompt_file: str = "",
        prompt_text: str | None = None,
    ) -> None:
        self.inspection_id = inspection_id
        self.directory = Path(directory)
        self.prompt_file = prompt_file
        self.prompt_text = (
            prompt_text if prompt_text is not None else load_prompt(Path(prompt_file).name)
        )
        # The model that actually answered (SPEC-010: a fallback may have run).
        self.last_model: str | None = None

    @property
    def trace_path(self) -> Path:
        return self.directory / f"{self.inspection_id}.jsonl"

    def call(
        self,
        client: LLMClient,
        parts: Sequence[Part],
        schema: type[BaseModel],
        model: str,
        *,
        input_frame_ids: Sequence[str] | None = None,
        input_file_sha256: str | None = None,
        prompt_text: str | None = None,
    ) -> BaseModel:
        started = time.perf_counter()
        raw_text: str | None = None
        parsed: BaseModel | None = None
        error: str | None = None
        try:
            raw_text, parsed = client.generate_structured(parts, schema, model)
            return parsed
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            latency_ms = (time.perf_counter() - started) * 1000
            usage = getattr(client, "last_usage", None)
            answered = getattr(client, "last_model", None)
            actual = answered if isinstance(answered, str) and answered else str(model)
            self.last_model = actual
            self.write(
                model=actual,
                requested_model=str(model),
                prompt_sha256=sha256_text(
                    prompt_text if prompt_text is not None else self.prompt_text
                ),
                raw_text=raw_text,
                parsed=parsed,
                latency_ms=latency_ms,
                error=error,
                input_frame_ids=list(input_frame_ids) if input_frame_ids is not None else None,
                input_file_sha256=input_file_sha256,
                usage=usage if isinstance(usage, dict) else None,
            )

    def write(
        self,
        *,
        model: str,
        requested_model: str | None = None,
        prompt_sha256: str,
        raw_text: str | None,
        parsed: BaseModel | None,
        latency_ms: float,
        error: str | None = None,
        input_frame_ids: list[str] | None = None,
        input_file_sha256: str | None = None,
        prompt_file: str | None = None,
        usage: dict[str, int] | None = None,
    ) -> None:
        record: dict[str, Any] = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "model": model,
            "requested_model": requested_model or model,
            "prompt_file": prompt_file or self.prompt_file,
            "prompt_sha256": prompt_sha256,
            "input_frame_ids": input_frame_ids,
            "input_file_sha256": input_file_sha256,
            "raw_text": raw_text,
            "parsed": parsed.model_dump(mode="json") if parsed is not None else None,
            "latency_ms": round(latency_ms, 1),
            "error": error,
            "usage": usage,
        }
        self.directory.mkdir(parents=True, exist_ok=True)
        with self.trace_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
