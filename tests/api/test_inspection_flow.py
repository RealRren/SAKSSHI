"""Full offline inspection flow with FakeClient (extract -> review -> assess)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from saakshi.schemas import ExtractionResponse, Observation, RecheckResult

from helpers import HEADERS, create_inspection, detail, events, upload_video

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "assessments"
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


def load_input(name: str = "met_via_5_i_load_bearing.json") -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_full_flow(client: TestClient, test_clip: Path, install_fake) -> None:
    inspection = create_inspection(client)
    inspection_id = inspection["id"]
    assert inspection["status"] == "draft"

    upload = upload_video(client, inspection_id, test_clip)
    assert len(upload["frames"]) == 6
    first, second, third, fourth = (
        f"{inspection_id}-{COMPONENT}-0001",
        f"{inspection_id}-{COMPONENT}-0002",
        f"{inspection_id}-{COMPONENT}-0003",
        f"{inspection_id}-{COMPONENT}-0099",
    )

    install_fake(
        [
            ExtractionResponse(
                observations=[
                    observation([first]),
                    observation([second, third], "Diagonal crack at the corner."),
                    observation([fourth], "Invented frame."),
                ]
            ),
            RecheckResult(supported="yes", reason="Crack visible in the cited frame."),
            RecheckResult(supported="no", reason="Corner is not visible."),
        ]
    )

    extracted = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    )
    assert extracted.status_code == 200, extracted.text
    payload = extracted.json()
    assert [item["review_status"] for item in payload["stored"]] == ["proposed", "unverified"]
    assert len(payload["rejected"]) == 1
    assert "frame_id_not_sent" in payload["rejected"][0]["reason"]

    accepted_id, unverified_id = (item["id"] for item in payload["stored"])
    body = detail(client, inspection_id)
    assert body["inspection"]["status"] == "extracted"
    assert len(body["rejected_observations"]) == 1
    assert [item["review_status"] for item in body["observations"]] == [
        "proposed",
        "unverified",
    ]

    # /assess refuses while anything is still proposed or unverified.
    assert client.post(f"/inspections/{inspection_id}/assess", headers=HEADERS).status_code == 409

    # D9: accepting without having viewed the cited frame is refused.
    unviewed = client.patch(
        f"/observations/{accepted_id}", json={"action": "accept"}, headers=HEADERS
    )
    assert unviewed.status_code == 409
    assert unviewed.json()["detail"]["missing_frame_ids"] == [first]

    frame_response = client.get(f"/frames/{first}", headers=HEADERS)
    assert frame_response.status_code == 200
    assert frame_response.headers["content-type"] == "image/jpeg"

    accepted = client.patch(
        f"/observations/{accepted_id}", json={"action": "accept"}, headers=HEADERS
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["review_status"] == "accepted"
    assert accepted.json()["reviewer"] == "officer-a"

    # Only some cited frames viewed: still refused.
    assert client.get(f"/frames/{second}", headers=HEADERS).status_code == 200
    partial = client.patch(
        f"/observations/{unverified_id}", json={"action": "accept"}, headers=HEADERS
    )
    assert partial.status_code == 409
    assert partial.json()["detail"]["missing_frame_ids"] == [third]

    assert client.get(f"/frames/{third}", headers=HEADERS).status_code == 200
    rejected = client.patch(
        f"/observations/{unverified_id}",
        json={"action": "reject", "reason": "Corner not visible in the clip."},
        headers=HEADERS,
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["review_status"] == "rejected"
    assert rejected.json()["review_reason"] == "Corner not visible in the clip."

    # Rejected observations are never deleted or changed.
    again = client.patch(
        f"/observations/{unverified_id}", json={"action": "accept"}, headers=HEADERS
    )
    assert again.status_code == 409
    still_there = detail(client, inspection_id)["observations"]
    assert [item["review_status"] for item in still_there] == ["accepted", "rejected"]

    put = client.put(
        f"/inspections/{inspection_id}/assessment-input",
        json=load_input(),
        headers=HEADERS,
    )
    assert put.status_code == 200, put.text

    assessed = client.post(f"/inspections/{inspection_id}/assess", headers=HEADERS)
    assert assessed.status_code == 200, assessed.text
    result = assessed.json()["result"]
    assert result["status"] == "criterion_met"
    assert all(
        criterion["status"]
        in {
            "criterion_met",
            "criterion_not_met",
            "needs_measurement",
            "needs_nbro_certificate",
            "insufficient_evidence",
            "refer_to_divisional_valuation_committee",
        }
        for criterion in result["criteria"]
    )
    final = detail(client, inspection_id)
    assert final["inspection"]["status"] == "assessed"
    assert final["latest_assessment"]["ruleset_id"] == result["ruleset_id"]
    assert final["latest_assessment"]["result"]["status"] == "criterion_met"

    actions = [event["action"] for event in events(client, inspection_id)]
    assert actions == [
        "inspection_created",
        "clip_uploaded",
        "extraction_run",
        "frame_viewed",
        "observation_accepted",
        "frame_viewed",
        "frame_viewed",
        "observation_rejected",
        "assessment_input_updated",
        "assessment_created",
    ]
    assert all(event["actor"] == "officer-a" for event in events(client, inspection_id))

    listed = client.get("/inspections", params={"status": "assessed"}).json()
    assert [item["id"] for item in listed] == [inspection_id]
    assert listed[0]["counts"] == {
        "observations": 2,
        "proposed": 0,
        "unverified": 0,
        "accepted": 1,
        "edited": 0,
        "officer_added": 0,
        "rejected": 1,
        "superseded": 0,
        "integrity_warnings": 0,
        "flagged": 1,
    }


def test_edit_requires_reason_and_revalidates_frames(
    client: TestClient, test_clip: Path, install_fake
) -> None:
    inspection_id = create_inspection(client)["id"]
    upload_video(client, inspection_id, test_clip)
    frame_id = f"{inspection_id}-{COMPONENT}-0002"
    install_fake(
        [
            ExtractionResponse(observations=[observation([frame_id])]),
            RecheckResult(supported="yes", reason="Visible."),
        ]
    )
    extracted = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    ).json()
    observation_id = extracted["stored"][0]["id"]
    client.get(f"/frames/{frame_id}", headers=HEADERS)

    no_reason = client.patch(
        f"/observations/{observation_id}",
        json={"action": "edit", "edits": {"description_en": "Wider crack."}},
        headers=HEADERS,
    )
    assert no_reason.status_code == 422

    bad_frame = client.patch(
        f"/observations/{observation_id}",
        json={
            "action": "edit",
            "edits": {"frame_ids": [f"{inspection_id}-{COMPONENT}-0098"]},
            "reason": "Officer correction.",
        },
        headers=HEADERS,
    )
    assert bad_frame.status_code == 422

    edited = client.patch(
        f"/observations/{observation_id}",
        json={
            "action": "edit",
            "edits": {"description_en": "Wider crack, 3 mm.", "confidence": "high"},
            "reason": "Officer correction after review.",
        },
        headers=HEADERS,
    )
    assert edited.status_code == 200, edited.text
    body = edited.json()
    assert body["review_status"] == "edited"
    assert body["observation"]["description_en"] == "Wider crack, 3 mm."
    assert body["review_reason"] == "Officer correction after review."


def test_assess_without_input_is_refused(client: TestClient) -> None:
    inspection_id = create_inspection(client)["id"]
    response = client.post(f"/inspections/{inspection_id}/assess", headers=HEADERS)
    assert response.status_code == 409
    assert "assessment input" in response.json()["detail"]
