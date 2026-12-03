"""App factory: `uvicorn saakshi.api.main:app`.

Data directory: `SAAKSHI_DATA_DIR` (default `./data/raw`). It holds
`saakshi.db` (SQLite), `media/` (uploaded clips, photos, extracted frames) and
`traces/` (one JSONL model trace per inspection).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from ..store import Store
from .deps import resolve_data_dir
from .routes import router


def create_app(data_dir: str | Path | None = None) -> FastAPI:
    resolved = resolve_data_dir(data_dir)
    (resolved / "media").mkdir(parents=True, exist_ok=True)
    (resolved / "traces").mkdir(parents=True, exist_ok=True)

    store = Store(resolved / "saakshi.db")
    try:
        store.initialise()
    finally:
        store.close()

    app = FastAPI(
        title="Saakshi inspection backend",
        version="0.1.0",
        description=(
            "One inspection end to end: capture, frame-ID grounded extraction, officer "
            "review with an audit trail, and the deterministic rules engine. "
            "X-Reviewer is a prototype identity, not authentication."
        ),
    )
    app.state.data_dir = resolved
    app.include_router(router)
    return app


app = create_app()
