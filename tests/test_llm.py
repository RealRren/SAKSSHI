"""LLM clients: missing key error and the deterministic fake."""

from __future__ import annotations

import pytest

from saakshi.llm import (
    FakeClient,
    GeminiClient,
    LLMError,
    MissingApiKeyError,
    TextPart,
    load_models,
)
from saakshi.schemas import RecheckResult


def test_missing_api_key_raises_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(MissingApiKeyError, match="GEMINI_API_KEY"):
        GeminiClient()


def test_blank_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "   ")
    with pytest.raises(MissingApiKeyError):
        GeminiClient()


def test_models_come_from_config() -> None:
    models = load_models()
    assert set(models) == {"extraction", "recheck", "comparison", "voice", "translation"}
    assert all(models.values())


def test_fake_client_returns_queued_parsed_model() -> None:
    client = FakeClient([RecheckResult(supported="no", reason="frame shows no crack")])
    raw, parsed = client.generate_structured([TextPart("hi")], RecheckResult, "test-model")
    assert parsed.supported == "no"
    assert "frame shows no crack" in raw
    assert client.calls[0]["model"] == "test-model"


def test_fake_client_without_responses_raises() -> None:
    client = FakeClient()
    with pytest.raises(LLMError):
        client.generate_structured([TextPart("hi")], RecheckResult, "test-model")
