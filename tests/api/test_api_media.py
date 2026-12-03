"""Capture behaviour: video replaces its component clip, photos accumulate."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from helpers import create_inspection, detail, events, upload_photo, upload_video
from saakshi.schemas import ExtractionResponse

COMPONENT = "walls"


def test_video_reupload_replaces_clip_and_logs_event(
    client: TestClient, test_clip: Path
) -> None:
    inspection_id = create_inspection(client)["id"]
    first = upload_video(client, inspection_id, test_clip)
    second = upload_video(client, inspection_id, test_clip)

    assert first["clip_id"] != second["clip_id"]
    body = detail(client, inspection_id)
    assert len(body["clips"]) == 1
    assert body["clips"][0]["id"] == second["clip_id"]
    assert body["clips"][0]["frames"] == 6

    actions = [event["action"] for event in events(client, inspection_id)]
    assert actions == ["inspection_created", "clip_uploaded", "clip_replaced"]
    replaced = events(client, inspection_id)[-1]
    assert replaced["before"][0]["id"] == first["clip_id"]
    assert replaced["after"]["clip_id"] == second["clip_id"]


def test_photos_accumulate_with_upload_order_ids(
    client: TestClient, install_fake
) -> None:
    inspection_id = create_inspection(client)["id"]
    first = upload_photo(client, inspection_id, (10, 10, 10))
    second = upload_photo(client, inspection_id, (200, 120, 40))

    assert first["frames"] == [f"{inspection_id}-{COMPONENT}-0000"]
    assert second["frames"] == [f"{inspection_id}-{COMPONENT}-0001"]

    body = detail(client, inspection_id)
    assert body["inspection"]["status"] == "captured"
    assert [clip["media_kind"] for clip in body["clips"]] == ["image", "image"]

    fake = install_fake([ExtractionResponse(observations=[])])
    extracted = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract",
        headers={"X-Reviewer": "officer-a"},
    )
    assert extracted.status_code == 200, extracted.text
    assert extracted.json()["sent_frame_ids"] == [
        f"{inspection_id}-{COMPONENT}-0000",
        f"{inspection_id}-{COMPONENT}-0001",
    ]
    labels = [part.text for part in fake.calls[0]["parts"] if hasattr(part, "text")]
    assert labels[0] == f"FRAME {inspection_id}-{COMPONENT}-0000 t=00:00.0"
    assert labels[1] == f"FRAME {inspection_id}-{COMPONENT}-0001 t=00:00.0"
    assert labels[-1].startswith("You assist a Sri Lankan government officer")


def test_photo_limit_is_ten_per_component(client: TestClient) -> None:
    inspection_id = create_inspection(client)["id"]
    for index in range(10):
        upload_photo(client, inspection_id, (index * 20, 30, 30))

    eleventh = upload_photo(client, inspection_id, (250, 250, 250), expect=409)
    assert "10 photos" in eleventh["detail"]

    body = detail(client, inspection_id)
    assert len(body["clips"]) == 10
    assert sum(clip["frames"] for clip in body["clips"]) == 10

    # Other components are unaffected by the cap.
    upload_photo(client, inspection_id, (5, 200, 5), component="roof")
    assert len(detail(client, inspection_id)["clips"]) == 11
