"""SPEC-010 reliability: per-model retries, fallback chains and honest model records."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Sequence

import pytest

from saakshi.extract import DEFAULT_EXTRACT_PROMPT, EXTRACT_PROMPT_V3, EXTRACT_PROMPT_V4, prompt_file_for
from saakshi.llm import (
    FallbackClient,
    ModelChain,
    ModelChainError,
    TextPart,
    load_model_chains,
    load_models,
    resolve_model_chain,
)
from saakshi.schemas import RecheckResult
from saakshi.trace import Tracer

ROOT = Path(__file__).resolve().parents[1]
OK = RecheckResult(supported="yes", reason="Visible in the cited frame.")


class HttpError(Exception):
    """A stand-in for google-genai's APIError: it carries an HTTP status."""

    def __init__(self, status: int, message: str | None = None) -> None:
        super().__init__(message or f"{status} UNAVAILABLE")
        self.code = status


class ScriptedClient:
    """Raises or answers exactly what the script says, and records the model asked."""

    def __init__(self, script: Sequence[Any]) -> None:
        self.script = list(script)
        self.calls: list[str] = []

    def generate_structured(self, parts: Sequence[Any], schema: type, model: str):
        self.calls.append(model)
        if not self.script:
            raise AssertionError("script exhausted")
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return "{}", item


def chained(script: Sequence[Any], *, fallbacks: Sequence[str] = ("model-b",)) -> tuple[FallbackClient, ScriptedClient, list[float]]:
    sleeps: list[float] = []
    inner = ScriptedClient(script)
    client = FallbackClient(
        inner,
        {"extraction": ModelChain("extraction", "model-a", fallbacks)},
        sleeper=sleeps.append,
        jitter=lambda delay: delay,
    )
    return client, inner, sleeps


def test_retryable_error_twice_then_success() -> None:
    client, inner, sleeps = chained([HttpError(503), HttpError(503), OK])
    raw, parsed = client.generate_structured(
        [TextPart("hi")], RecheckResult, ModelChain("extraction", "model-a", ["model-b"])
    )
    assert parsed.supported == "yes"
    assert inner.calls == ["model-a", "model-a", "model-a"]
    assert sleeps == [1.0, 2.0]  # backoff, and no real sleeping in the test
    assert client.last_model == "model-a"


@pytest.mark.parametrize("status", [429, 500, 503, 502])
def test_every_retryable_status_is_retried(status: int) -> None:
    client, inner, _ = chained([HttpError(status), OK])
    client.generate_structured([TextPart("hi")], RecheckResult, "model-a")
    assert inner.calls == ["model-a", "model-a"]


def test_network_error_is_retried() -> None:
    client, inner, _ = chained([ConnectionResetError("connection reset by peer"), OK])
    client.generate_structured([TextPart("hi")], RecheckResult, "model-a")
    assert inner.calls == ["model-a", "model-a"]


def test_exhausted_retries_fall_back_and_record_the_fallback_model() -> None:
    client, inner, _ = chained([HttpError(503)] * 6)
    with pytest.raises(ModelChainError) as caught:
        client.generate_structured([TextPart("hi")], RecheckResult, "model-a")
    assert inner.calls == ["model-a"] * 3 + ["model-b"] * 3
    message = str(caught.value)
    assert "model-a" in message and "model-b" in message
    assert "503" in message
    assert client.last_model is None


def test_fallback_model_is_used_and_recorded() -> None:
    client, inner, sleeps = chained([HttpError(503)] * 3 + [OK])
    _, parsed = client.generate_structured([TextPart("hi")], RecheckResult, "model-a")
    assert parsed.supported == "yes"
    assert inner.calls == ["model-a"] * 3 + ["model-b"]
    assert client.last_model == "model-b"
    assert sleeps == [1.0, 2.0]


def test_404_goes_straight_to_the_fallback() -> None:
    client, inner, sleeps = chained([HttpError(404), OK])
    client.generate_structured([TextPart("hi")], RecheckResult, "model-a")
    assert inner.calls == ["model-a", "model-b"]
    assert sleeps == []
    assert client.last_model == "model-b"


@pytest.mark.parametrize("status", [400, 401, 403])
def test_auth_and_bad_request_never_retry_or_fall_back(status: int) -> None:
    client, inner, sleeps = chained([HttpError(status), OK])
    with pytest.raises(ModelChainError) as caught:
        client.generate_structured([TextPart("hi")], RecheckResult, "model-a")
    assert inner.calls == ["model-a"]
    assert sleeps == []
    assert str(status) in str(caught.value)


def test_backoff_uses_exponential_delay_with_jitter() -> None:
    sleeps: list[float] = []
    inner = ScriptedClient([HttpError(503), HttpError(503), OK])
    client = FallbackClient(
        inner,
        {"extraction": ModelChain("extraction", "model-a")},
        sleeper=sleeps.append,
    )
    client.generate_structured([TextPart("hi")], RecheckResult, "model-a")
    assert len(sleeps) == 2
    assert 0.75 <= sleeps[0] <= 1.25  # 1 s +/-25%
    assert 1.5 <= sleeps[1] <= 2.5  # 2 s +/-25%


def test_model_chain_falls_back_only_to_configured_names() -> None:
    chain = load_model_chains()["extraction"]
    assert chain.models[0] == chain
    assert "gemini-3.5-flash-lite" in chain.models
    assert len(chain.models) == len(set(chain.models))


def test_every_role_has_a_chain_and_models_stay_in_config() -> None:
    chains = load_model_chains()
    assert set(chains) == {"extraction", "recheck", "comparison", "voice", "translation"}
    assert chains["extraction"].fallbacks
    assert chains["recheck"].fallbacks
    assert chains["voice"].fallbacks
    assert chains["translation"].fallbacks
    models = load_models()
    assert set(models) == set(chains)
    assert all(models[role] == str(chains[role]) for role in chains)


def test_resolve_model_chain_accepts_role_name_and_literal() -> None:
    chains = load_model_chains()
    assert resolve_model_chain(None, "recheck", chains) is chains["recheck"]
    assert resolve_model_chain("recheck", "extraction", chains) is chains["recheck"]
    literal = resolve_model_chain("some-other-model", "extraction", chains)
    assert literal.models == ("some-other-model",)
    with pytest.raises(Exception):
        resolve_model_chain("   ", "extraction", chains)


def test_default_extraction_prompt_is_v3_from_config() -> None:
    assert DEFAULT_EXTRACT_PROMPT == EXTRACT_PROMPT_V3
    assert prompt_file_for("extract_v3") == EXTRACT_PROMPT_V3
    assert prompt_file_for(DEFAULT_EXTRACT_PROMPT) == EXTRACT_PROMPT_V3


MODEL_NAME = re.compile(r"\bgemini-[0-9A-Za-z.\-]+")


def test_no_model_name_appears_outside_config_models_yaml() -> None:
    config = ROOT / "config" / "models.yaml"
    assert MODEL_NAME.findall(config.read_text(encoding="utf-8"))
    offenders: list[str] = []
    for directory in ("src", "web/src", "prompts", "scripts"):
        for path in (ROOT / directory).rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".ts", ".tsx", ".md", ".json", ".j2"}:
                continue
            if "node_modules" in path.parts:
                continue
            if MODEL_NAME.search(path.read_text(encoding="utf-8", errors="ignore")):
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_trace_records_the_model_that_actually_answered(tmp_path: Path) -> None:
    tracer = Tracer("INS-1", tmp_path, "prompts/recheck_v1.md", "prompt text")
    client, _, _ = chained([HttpError(503)] * 3 + [OK])
    tracer.call(client, [TextPart("hi")], RecheckResult, "model-a")
    record = json.loads((tmp_path / "INS-1.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert record["model"] == "model-b"
    assert record["requested_model"] == "model-a"
    assert tracer.last_model == "model-b"


def test_extract_v4_prompt_is_registered_and_adds_door_roof_damp_rules() -> None:
    # SPEC-012: v4 is v3 plus door, window, roof covering and damp rules.
    assert prompt_file_for("extract_v4") == EXTRACT_PROMPT_V4
    text = Path(EXTRACT_PROMPT_V4).read_text(encoding="utf-8")
    assert "door_or_window_damage" in text
    assert "roof_covering_damage" in text
    assert "damp_or_water_staining" in text
    assert "Officer note (if one is supplied):" in text

