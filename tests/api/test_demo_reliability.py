"""SPEC-011: model outages, retry metadata and the upload cap on the API."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from helpers import HEADERS, create_inspection, photo_bytes, upload_photo
from saakshi.api.deps import get_llm_client, get_optional_llm_client
from saakshi.llm import FallbackClient, ModelCallError, load_model_chains
from saakshi.schemas import ExtractionResponse, Observation, RecheckResult


def _observation(frame_id: str) -> Observation:
    return Observation(
        component="walls",
        indicator_code="wall_cracking_or_spalling",
        description_en="Crack above the door.",
        frame_ids=[frame_id],
        visibility="visible",
        confidence="medium",
    )


class ScriptedClient:
    """Each item is either a response or an exception to raise, in call order."""

    def __init__(self, script: Sequence[Any]) -> None:
        self.script = list(script)
        self.calls: list[str] = []

    def generate_structured(self, parts: Sequence[Any], schema: type[BaseModel], model: str):
        self.calls.append(model)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        parsed = schema.model_validate(item.model_dump(mode="json"))
        return parsed.model_dump_json(), parsed


def _install(app, inner: ScriptedClient) -> FallbackClient:
    wrapped = FallbackClient(inner, load_model_chains(), sleeper=lambda _s: None)
    app.dependency_overrides[get_llm_client] = lambda: wrapped
    app.dependency_overrides[get_optional_llm_client] = lambda: wrapped
    return wrapped


def _busy(model: str) -> ModelCallError:
    return ModelCallError("503 UNAVAILABLE high demand", model=model, status=503)


@pytest.fixture
def inspection(client: TestClient) -> tuple[str, str]:
    inspection_id = create_inspection(client)["id"]
    frame_id = upload_photo(client, inspection_id, (120, 30, 30))["frames"][0]
    return inspection_id, frame_id


def test_retries_are_reported_in_extract_response(app, client, inspection) -> None:
    inspection_id, frame_id = inspection
    _install(
        app,
        ScriptedClient(
            [
                _busy("x"),
                ExtractionResponse(observations=[_observation(frame_id)]),
                RecheckResult(supported="yes", reason="Visible."),
            ]
        ),
    )
    response = client.post(
        f"/inspections/{inspection_id}/components/walls/extract", headers=HEADERS
    )
    assert response.status_code == 200, response.text
    assert response.json()["retries"] == 1


def test_all_models_busy_gives_503_and_keeps_pending_findings(app, client, inspection) -> None:
    inspection_id, frame_id = inspection
    _install(
        app,
        ScriptedClient(
            [
                ExtractionResponse(observations=[_observation(frame_id)]),
                RecheckResult(supported="yes", reason="Visible."),
            ]
        ),
    )
    first = client.post(f"/inspections/{inspection_id}/components/walls/extract", headers=HEADERS)
    assert first.status_code == 200
    pending_id = first.json()["stored"][0]["id"]

    chain_models = len(load_model_chains()["extraction"].models)
    _install(app, ScriptedClient([_busy("x")] * (3 * chain_models)))
    second = client.post(f"/inspections/{inspection_id}/components/walls/extract", headers=HEADERS)
    assert second.status_code == 503
    detail = second.json()["detail"]
    assert detail["code"] == "models_busy"
    assert len(detail["attempts"]) == 3 * chain_models

    rows = client.get(f"/inspections/{inspection_id}", headers=HEADERS).json()["observations"]
    still = next(row for row in rows if row["id"] == pending_id)
    assert still["review_status"] == "proposed"  # not superseded by a failed run


def test_failed_recheck_keeps_finding_as_unverified(app, client, inspection) -> None:
    inspection_id, frame_id = inspection
    chain_models = len(load_model_chains()["recheck"].models)
    _install(
        app,
        ScriptedClient(
            [ExtractionResponse(observations=[_observation(frame_id)])]
            + [_busy("x")] * (3 * chain_models)
        ),
    )
    response = client.post(
        f"/inspections/{inspection_id}/components/walls/extract", headers=HEADERS
    )
    assert response.status_code == 200, response.text
    assert response.json()["stored"][0]["review_status"] == "unverified"


def test_upload_over_cap_is_413(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("SAAKSHI_MAX_UPLOAD_MB", "1")
    inspection_id = create_inspection(client)["id"]
    big = photo_bytes((1, 2, 3)) + b"\0" * (1024 * 1024 + 10)
    response = client.post(
        f"/inspections/{inspection_id}/clips",
        data={"component": "walls"},
        files={"file": ("big.jpg", big, "image/jpeg")},
        headers=HEADERS,
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "too_large"
