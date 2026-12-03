"""API fixtures: tmp data dir, FakeClient injection. Offline only, no network."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Sequence

import pytest
from fastapi.testclient import TestClient

from saakshi.api.deps import get_llm_client, get_optional_llm_client
from saakshi.api.main import create_app
from saakshi.llm import FakeClient


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    monkeypatch.setenv("SAAKSHI_DATA_DIR", str(data_dir))
    return create_app(data_dir)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def install_fake(app) -> Callable[[Sequence[Any]], FakeClient]:
    """Queue canned model responses and override the LLM dependency."""

    def _install(responses: Sequence[Any]) -> FakeClient:
        fake = FakeClient(responses)
        app.dependency_overrides[get_llm_client] = lambda: fake
        app.dependency_overrides[get_optional_llm_client] = lambda: fake
        return fake

    yield _install
    app.dependency_overrides.clear()
