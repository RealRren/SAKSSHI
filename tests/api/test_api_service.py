"""`/ruleset`, `/health` and the canned test-mode client, plus superseded rows."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from helpers import HEADERS, create_inspection, detail, events, upload_video
from saakshi.schemas import ExtractionResponse, Observation, RecheckResult
from saakshi import load_yaml

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "assessments"
YAML_PATH = Path(__file__).resolve().parents[2] / "config" / "rules" / "ndrsc_drs_10_2026.yaml"
COMPONENT = "walls"


def observation(frame_ids: list[str], description: str = "Crack above the door.") -> Observation:
    return Observation(
        component=COMPONENT,
        indicator_code="wall_cracking_or_spalling",
        description_en=description,
        frame_ids=frame_ids,
        visibility="visible",
        confidence="medium",
    )


def test_ruleset_endpoint_comes_from_the_yaml(client: TestClient) -> None:
    response = client.get("/ruleset")
    assert response.status_code == 200, response.text
    view = response.json()
    yaml_data = load_yaml(YAML_PATH)

    assert view["ruleset_id"] == yaml_data["ruleset_id"]
    assert view["effective_from"] == str(yaml_data["effective_from"])
    assert view["allowed_outputs"] == yaml_data["allowed_outputs"]

    weights = view["weights"]
    assert set(weights) == set(yaml_data["weights_s5_V"]) - {"advisory"}
    for building_type, entries in weights.items():
        assert [entry["key"] for entry in entries] == list(
            yaml_data["weights_s5_V"][building_type]
        )
        assert sum(entry["percent"] for entry in entries) == 100
    assert view["weights_advisory"] is True
    assert view["weight_input"] == "component_damage_percent"

    assert view["components"][0] == "roof"
    assert len(view["components"]) == 8
    assert "wall_cracking_or_spalling" in view["indicator_codes"]

    assert view["materials"]["wall_material"][-1] == "permanent"
    assert "polythene_tarpaulin" in view["materials"]["wall_material"]
    assert "illuk_reeds" in view["materials"]["roof_material"]

    measurements = {field["input"]: field for field in view["measurements"]}
    assert measurements["wall_tilt_mm"]["unit"] == "mm"
    assert measurements["wall_tilt_mm"]["section"] == "5.III"
    assert measurements["level_or_settlement_ratio"]["section"] == "5.IV"
    assert "component_damage_percent" not in measurements
    assert "weighted_damage_percent" not in measurements

    booleans = {field["input"]: field for field in view["booleans"]}
    assert booleans["nbro_unsuitable_certificate"]["nbro"] is True
    assert booleans["nbro_landslide_recommendation"]["nbro"] is True
    assert booleans["nbro_landslide_recommendation"]["section"] == "5.III"
    assert booleans["structural_connection_failure"]["nbro"] is False


def test_health_reports_real_mode_by_default(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "fake_llm": False}


def test_fake_mode_flags_health_and_uses_canned_output(
    client: TestClient, test_clip: Path, monkeypatch
) -> None:
    monkeypatch.setenv("SAAKSHI_FAKE_LLM", "1")
    assert client.get("/health").json()["fake_llm"] is True

    inspection_id = create_inspection(client)["id"]
    upload_video(client, inspection_id, test_clip)
    extracted = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    )
    assert extracted.status_code == 200, extracted.text
    payload = extracted.json()
    assert payload["model"]  # still recorded from config/models.yaml
    assert [item["review_status"] for item in payload["stored"]] == ["proposed"]
    # The canned client also cites a frame that was never sent, so the evidence
    # check rejects it: the rejection path stays visible in test mode.
    assert len(payload["rejected"]) == 1
    assert "frame_id_not_sent" in payload["rejected"][0]["reason"]
    assert "CANNED" in payload["rejected"][0]["observation"]["description_en"]


def test_reextract_supersedes_instead_of_deleting(
    client: TestClient, test_clip: Path, install_fake
) -> None:
    inspection_id = create_inspection(client)["id"]
    upload = upload_video(client, inspection_id, test_clip)
    frame_id = upload["frames"][0]

    install_fake(
        [
            ExtractionResponse(
                observations=[
                    observation([frame_id], "First model claim."),
                    observation([frame_id], "Second model claim."),
                ]
            ),
            RecheckResult(supported="yes", reason="Visible."),
            RecheckResult(supported="yes", reason="Visible."),
        ]
    )
    first = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    )
    assert first.status_code == 200, first.text
    first_ids = [item["id"] for item in first.json()["stored"]]

    install_fake(
        [
            ExtractionResponse(observations=[observation([frame_id], "Re-run claim.")]),
            RecheckResult(supported="yes", reason="Visible."),
        ]
    )
    second = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    )
    assert second.status_code == 200, second.text
    assert second.json()["superseded_observation_ids"] == first_ids

    body = detail(client, inspection_id)
    by_id = {item["id"]: item for item in body["observations"]}
    for observation_id in first_ids:
        row = by_id[observation_id]
        assert row["review_status"] == "superseded"
        assert row["review_reason"] == "superseded_by_reextraction"
    assert [item["review_status"] for item in body["observations"]].count("superseded") == 2
    assert body["counts"]["superseded"] == 2
    assert body["counts"]["proposed"] == 1

    extraction_events = [
        event for event in events(client, inspection_id) if event["action"] == "extraction_run"
    ]
    assert extraction_events[-1]["before"] == {"superseded_observation_ids": first_ids}

    # Superseded rows do not block the assessment; the new claim is reviewed.
    new_id = second.json()["stored"][0]["id"]
    client.get(f"/frames/{frame_id}", headers=HEADERS)
    accepted = client.patch(
        f"/observations/{new_id}", json={"action": "accept"}, headers=HEADERS
    )
    assert accepted.status_code == 200, accepted.text

    stored_input = json.loads(
        (FIXTURES / "met_via_5_i_load_bearing.json").read_text(encoding="utf-8")
    )
    assert (
        client.put(
            f"/inspections/{inspection_id}/assessment-input",
            json=stored_input,
            headers=HEADERS,
        ).status_code
        == 200
    )
    assessed = client.post(f"/inspections/{inspection_id}/assess", headers=HEADERS)
    assert assessed.status_code == 200, assessed.text
    assert assessed.json()["result"]["status"] == "criterion_met"
