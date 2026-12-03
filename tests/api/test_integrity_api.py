"""Integrity flags end to end: raising, acknowledging, reporting (SPEC-006)."""

from __future__ import annotations

import io
import random

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from helpers import HEADERS, create_inspection, events
from test_reports import build_assessed

COMPONENT = "walls"


def patterned_photo(seed: int, size: int = 192, quality: int = 92) -> bytes:
    """A patterned JPEG: solid test colours all hash alike and prove nothing."""
    image = Image.new("RGB", (size, size), (245, 245, 240))
    draw = ImageDraw.Draw(image)
    rng = random.Random(seed)
    for _ in range(8):
        x, y = rng.randrange(size - 60), rng.randrange(size - 60)
        draw.rectangle(
            [x, y, x + rng.randrange(15, 50), y + rng.randrange(15, 50)],
            fill=(rng.randrange(256), rng.randrange(256), rng.randrange(256)),
        )
    draw.ellipse([size // 3, size // 3, size // 2, size // 2], outline=(20, 20, 20), width=5)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality)
    return buffer.getvalue()


def upload(
    client: TestClient, inspection_id: str, data: bytes, component: str = COMPONENT
) -> dict:
    response = client.post(
        f"/inspections/{inspection_id}/clips",
        data={"component": component},
        files={"file": ("photo.jpg", data, "image/jpeg")},
        headers=HEADERS,
    )
    assert response.status_code == 201, response.text
    return response.json()


def flags(client: TestClient, inspection_id: str) -> list[dict]:
    response = client.get(f"/inspections/{inspection_id}/integrity")
    assert response.status_code == 200, response.text
    return response.json()["flags"]


def codes(rows: list[dict]) -> list[str]:
    return [row["code"] for row in rows]


def test_checks_run_after_upload_and_flag_missing_components(
    client: TestClient,
) -> None:
    inspection_id = create_inspection(client)["id"]
    upload(client, inspection_id, patterned_photo(1))

    rows = flags(client, inspection_id)
    missing = [row for row in rows if row["code"] == "component_missing"]
    assert [row["component"] for row in missing] == ["roof", "foundation", "floor"]
    assert all(row["severity"] == "info" for row in missing)
    # Browser photos carry no EXIF, so the capture time is honestly missing.
    assert "capture_time_missing" in codes(rows)


def test_reused_photo_is_flagged_in_the_second_inspection(
    client: TestClient,
) -> None:
    data = patterned_photo(2)
    first = create_inspection(client, household_ref="HH-100")["id"]
    upload(client, first, data)
    second = create_inspection(client, household_ref="HH-200")["id"]
    upload(client, second, data)

    rows = flags(client, second)
    assert "clip_reused_elsewhere" in codes(rows)
    assert "frame_near_duplicate_elsewhere" in codes(rows)

    near = next(row for row in rows if row["code"] == "frame_near_duplicate_elsewhere")
    assert near["evidence"]["distance"] == 0
    assert near["evidence"]["other_inspection_id"] == first
    assert near["evidence"]["frame_id"] == f"{second}-{COMPONENT}-0000"

    reused = next(row for row in rows if row["code"] == "clip_reused_elsewhere")
    assert reused["evidence"]["other_clip_id"] != reused["evidence"]["clip_id"]
    assert reused["explanation"].startswith("Possible reuse — check")
    assert "fraud" not in reused["explanation"].lower()

    # The dashboard count is separate from `flagged` (rejected observations).
    listed = client.get("/inspections", params={"status": "captured"}).json()
    row = next(item for item in listed if item["id"] == second)
    assert row["counts"]["integrity_warnings"] >= 1
    assert row["counts"]["flagged"] == 0


def test_acknowledged_flag_survives_a_rerun(client: TestClient) -> None:
    inspection_id = create_inspection(client)["id"]
    upload(client, inspection_id, patterned_photo(3))

    target = next(
        row for row in flags(client, inspection_id) if row["code"] == "component_missing"
    )
    acknowledged = client.patch(
        f"/integrity-flags/{target['id']}",
        json={"reason": "Roof filmed separately by the technical officer."},
        headers=HEADERS,
    )
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["status"] == "acknowledged"
    assert acknowledged.json()["ack_by"] == "officer-a"
    assert acknowledged.json()["ack_reason"].startswith("Roof filmed")

    rerun = client.post(f"/inspections/{inspection_id}/integrity", headers=HEADERS)
    assert rerun.status_code == 200, rerun.text

    rows = flags(client, inspection_id)
    matches = [
        row
        for row in rows
        if row["code"] == "component_missing" and row["evidence"] == target["evidence"]
    ]
    assert len(matches) == 1
    assert matches[0]["id"] == target["id"]
    assert matches[0]["status"] == "acknowledged"

    actions = [event["action"] for event in events(client, inspection_id)]
    assert "integrity_checks_run" in actions
    assert "integrity_flag_acknowledged" in actions


def test_acknowledging_requires_a_reason_and_a_reviewer(client: TestClient) -> None:
    inspection_id = create_inspection(client)["id"]
    upload(client, inspection_id, patterned_photo(4))
    flag_id = flags(client, inspection_id)[0]["id"]

    missing = client.patch(f"/integrity-flags/{flag_id}", json={}, headers=HEADERS)
    assert missing.status_code == 422
    blank = client.patch(
        f"/integrity-flags/{flag_id}", json={"reason": "   "}, headers=HEADERS
    )
    assert blank.status_code == 422
    anonymous = client.patch(f"/integrity-flags/{flag_id}", json={"reason": "Checked."})
    assert anonymous.status_code == 401
    unknown = client.patch(
        "/integrity-flags/9999", json={"reason": "Checked."}, headers=HEADERS
    )
    assert unknown.status_code == 404

    accepted = client.patch(
        f"/integrity-flags/{flag_id}", json={"reason": "Checked."}, headers=HEADERS
    )
    assert accepted.status_code == 200
    twice = client.patch(
        f"/integrity-flags/{flag_id}", json={"reason": "Checked again."}, headers=HEADERS
    )
    assert twice.status_code == 409


def test_integrity_flags_never_block_review_assessment_or_the_report(
    client: TestClient, install_fake
) -> None:
    inspection_id, _ = build_assessed(client, install_fake)
    rows = flags(client, inspection_id)
    assert "component_missing" in codes(rows)

    assessed = client.get(f"/inspections/{inspection_id}").json()["latest_assessment"]
    assert assessed is not None

    created = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "en"}, headers=HEADERS
    )
    assert created.status_code == 201, created.text
    html = client.get(f"/reports/{created.json()['id']}").text

    assert "Integrity checks" in html
    assert "Required component missing" in html
    assert "Automated similarity checks; not forensic analysis." in html
    assert "Open" in html
    for word in ("fraud", "fake"):
        assert word not in html.lower()


def test_integrity_listing_requires_an_inspection(client: TestClient) -> None:
    assert client.get("/inspections/missing/integrity").status_code == 404
    assert client.post("/inspections/missing/integrity", headers=HEADERS).status_code == 404
