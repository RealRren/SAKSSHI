"""Shared FastAPI dependencies: data directory, store, reviewer header, model client."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

from fastapi import Header, HTTPException, Request

from ..llm import CannedClient, FallbackClient, GeminiClient, LLMClient, load_model_chains
from ..store import Store

DEFAULT_DATA_DIR = "data/raw"
REVIEWER_HEADER = "X-Reviewer"
FAKE_LLM_ENV = "SAAKSHI_FAKE_LLM"


DEFAULT_MAX_UPLOAD_MB = 200


def max_upload_bytes() -> int:
    """Upload cap (SPEC-011): SAAKSHI_MAX_UPLOAD_MB, default 200 MB."""
    raw = (os.environ.get("SAAKSHI_MAX_UPLOAD_MB") or "").strip()
    megabytes = int(raw) if raw.isdigit() and int(raw) > 0 else DEFAULT_MAX_UPLOAD_MB
    return megabytes * 1024 * 1024


def fake_llm_enabled() -> bool:
    """`SAAKSHI_FAKE_LLM=1` swaps in canned model output. Tests and UI dev only."""
    return os.environ.get(FAKE_LLM_ENV, "").strip().lower() in ("1", "true", "yes", "on")


def resolve_data_dir(explicit: str | Path | None = None) -> Path:
    """`SAAKSHI_DATA_DIR` (default `./data/raw`) holds the SQLite file and media."""
    if explicit is not None:
        path = Path(explicit)
    else:
        path = Path(os.environ.get("SAAKSHI_DATA_DIR") or DEFAULT_DATA_DIR)
    path = path.resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_data_dir(request: Request) -> Path:
    return request.app.state.data_dir


def get_store(request: Request) -> Iterator[Store]:
    """One SQLite connection per request; closed when the response is done."""
    store = Store(request.app.state.data_dir / "saakshi.db")
    try:
        yield store
    finally:
        store.close()


def require_reviewer(
    x_reviewer: str | None = Header(
        default=None,
        alias=REVIEWER_HEADER,
        description="Prototype identity. Not real authentication.",
    ),
) -> str:
    """Every write and frame view needs a reviewer identity."""
    reviewer = (x_reviewer or "").strip()
    if not reviewer:
        raise HTTPException(
            status_code=401,
            detail=f"{REVIEWER_HEADER} header is required (prototype identity, not authentication)",
        )
    return reviewer


def get_optional_llm_client() -> LLMClient | None:
    """The model client, or None when unavailable: a report must never block on it."""
    try:
        return get_llm_client()
    except HTTPException:
        return None


def get_llm_client() -> LLMClient:
    """The real model client only when GEMINI_API_KEY is set; tests override this.

    Every call goes through FallbackClient: per-model retries and the configured
    fallback chain (SPEC-010). A request that used a fallback records that model.
    """
    chains = load_model_chains()
    if fake_llm_enabled():
        return FallbackClient(CannedClient(), chains)
    if not (os.environ.get("GEMINI_API_KEY") or "").strip():
        raise HTTPException(
            status_code=503,
            detail=(
                "GEMINI_API_KEY is not set. Set the GEMINI_API_KEY environment variable "
                "to run extraction."
            ),
        )
    try:
        return FallbackClient(GeminiClient(), chains)
    except Exception as exc:  # pragma: no cover - configuration failure
        raise HTTPException(status_code=503, detail=str(exc)) from exc
