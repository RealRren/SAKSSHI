"""Small request builders shared by the API tests."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

HEADERS = {"X-Reviewer": "officer-a"}
OTHER_HEADERS = {"X-Reviewer": "officer-b"}


def create_inspection(
    client: TestClient,
    *,
    household_ref: str = "HH-001",
    building_type: str = "load_bearing_wall_building",
) -> dict[str, Any]:
    response = client.post(
        "/inspections",
        json={
            "household_ref": household_ref,
            "gn_division": "GN-42",
            "building_type": building_type,
            "language": "si",
        },
        headers=HEADERS,
    )
    assert response.status_code == 201, response.text
    return response.json()


def upload_video(
    client: TestClient,
    inspection_id: str,
    clip: Path,
    component: str = "walls",
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    response = client.post(
        f"/inspections/{inspection_id}/clips",
        data={"component": component},
        files={"file": (clip.name, clip.read_bytes(), "video/mp4")},
        headers=headers or HEADERS,
    )
    assert response.status_code == 201, response.text
    return response.json()


def photo_bytes(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), color).save(buffer, "JPEG")
    return buffer.getvalue()


def upload_photo(
    client: TestClient,
    inspection_id: str,
    color: tuple[int, int, int],
    component: str = "walls",
    *,
    expect: int = 201,
) -> dict[str, Any]:
    response = client.post(
        f"/inspections/{inspection_id}/clips",
        data={"component": component},
        files={"file": ("photo.jpg", photo_bytes(color), "image/jpeg")},
        headers=HEADERS,
    )
    assert response.status_code == expect, response.text
    return response.json()


def detail(client: TestClient, inspection_id: str) -> dict[str, Any]:
    response = client.get(f"/inspections/{inspection_id}")
    assert response.status_code == 200, response.text
    return response.json()


def events(client: TestClient, inspection_id: str) -> list[dict[str, Any]]:
    response = client.get(f"/inspections/{inspection_id}/events")
    assert response.status_code == 200, response.text
    return response.json()
