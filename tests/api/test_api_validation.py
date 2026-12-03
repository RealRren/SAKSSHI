"""Identity, privacy and grounding validation at the API boundary."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from helpers import (
    HEADERS,
    create_inspection,
    detail,
    events,
    upload_video,
)
from saakshi.schemas import Observation

COMPONENT = "walls"


def test_missing_reviewer_is_401(client: TestClient, test_clip: Path) -> None:
    inspection = client.post(
        "/inspections",
        json={
            "household_ref": "HH-001",
            "gn_division": "GN-42",
            "building_type": "load_bearing_wall_building",
            "language": "en",
        },
    )
    assert inspection.status_code == 401

    inspection_id = create_inspection(client)["id"]
    upload = upload_video(client, inspection_id, test_clip)
    frame_id = upload["frames"][0]

    assert (
        client.get(f"/frames/{frame_id}", headers={"X-Reviewer": "   "}).status_code == 401
    )
    assert client.get(f"/frames/{frame_id}").status_code == 401
    assert (
        client.put(
            f"/inspections/{inspection_id}/assessment-input",
            json={"building_type": "load_bearing_wall_building"},
        ).status_code
        == 401
    )
    assert client.patch("/observations/1", json={"action": "accept"}).status_code == 401
    assert client.post(f"/inspections/{inspection_id}/assess").status_code == 401
    assert (
        client.post(
            f"/inspections/{inspection_id}/observations",
            json={
                "component": COMPONENT,
                "indicator_code": "wall_cracking_or_spalling",
                "description_en": "Crack.",
                "frame_ids": [frame_id],
                "visibility": "visible",
                "confidence": "low",
            },
        ).status_code
        == 401
    )


def test_nic_like_household_ref_is_422(client: TestClient) -> None:
    for value in ("901234567V", "199012345678", "901234567x", "901 234 567 V"):
        response = client.post(
            "/inspections",
            json={
                "household_ref": value,
                "gn_division": "GN-42",
                "building_type": "load_bearing_wall_building",
                "language": "en",
            },
            headers=HEADERS,
        )
        assert response.status_code == 422, value
        assert "NIC" in response.text

    ok = client.post(
        "/inspections",
        json={
            "household_ref": "HH-2026-0042",
            "gn_division": "GN-42",
            "building_type": "load_bearing_wall_building",
            "language": "ta",
        },
        headers=HEADERS,
    )
    assert ok.status_code == 201, ok.text


def test_unknown_building_type_and_status_are_422(client: TestClient) -> None:
    bad = client.post(
        "/inspections",
        json={
            "household_ref": "HH-1",
            "gn_division": "GN-42",
            "building_type": "skyscraper",
            "language": "en",
        },
        headers=HEADERS,
    )
    assert bad.status_code == 422
    assert client.get("/inspections", params={"status": "done"}).status_code == 422


def test_officer_added_observation_must_cite_this_component(
    client: TestClient, test_clip: Path
) -> None:
    inspection_id = create_inspection(client)["id"]
    wall_frames = upload_video(client, inspection_id, test_clip)["frames"]
    roof_frames = upload_video(client, inspection_id, test_clip, component="roof")["frames"]

    def body(frame_id: str) -> dict:
        return {
            "component": COMPONENT,
            "indicator_code": "wall_cracking_or_spalling",
            "description_en": "Officer spotted a crack.",
            "frame_ids": [frame_id],
            "visibility": "visible",
            "confidence": "high",
        }

    foreign = client.post(
        f"/inspections/{inspection_id}/observations",
        json=body(roof_frames[0]),
        headers=HEADERS,
    )
    assert foreign.status_code == 422
    # The roof frame is not part of this component's index, so it is not a valid citation.
    assert "roof" in foreign.json()["detail"]

    unknown = client.post(
        f"/inspections/{inspection_id}/observations",
        json=body(f"{inspection_id}-{COMPONENT}-0999"),
        headers=HEADERS,
    )
    assert unknown.status_code == 422

    added = client.post(
        f"/inspections/{inspection_id}/observations",
        json=body(wall_frames[0]),
        headers=HEADERS,
    )
    assert added.status_code == 201, added.text
    assert added.json()["review_status"] == "officer_added"
    assert added.json()["source"] == "officer"
    assert Observation.model_validate(added.json()["observation"]).frame_ids == [wall_frames[0]]

    body_detail = detail(client, inspection_id)
    assert body_detail["inspection"]["status"] == "in_review"
    assert [item["review_status"] for item in body_detail["observations"]] == ["officer_added"]
    assert "observation_added" in [event["action"] for event in events(client, inspection_id)]
