"""One-command end-to-end smoke check against fake mode (canned model output).

Run it with ffmpeg on PATH:

    SAAKSHI_FAKE_LLM=1 .venv/Scripts/python scripts/e2e_smoke.py     # Windows
    SAAKSHI_FAKE_LLM=1 .venv/bin/python scripts/e2e_smoke.py         # POSIX

Flow: create -> upload the generated test clip -> analyse -> view frames ->
accept -> assessment input -> assess. Synthetic data only; no real footage.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ["SAAKSHI_FAKE_LLM"] = "1"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from saakshi.api.main import create_app  # noqa: E402

HEADERS = {"X-Reviewer": "e2e-smoke"}


def make_clip(directory: Path) -> Path:
    """A 3-second synthetic clip, identical in spirit to the pytest fixture."""
    path = directory / "testsrc.mp4"
    base = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=3:size=320x240:rate=25",
    ]
    for codec in (["-c:v", "libx264", "-pix_fmt", "yuv420p"], ["-c:v", "mpeg4"]):
        result = subprocess.run(base + codec + [str(path)], capture_output=True, text=True)
        if result.returncode == 0 and path.is_file():
            return path
    raise SystemExit(f"ffmpeg could not write the test clip: {result.stderr.strip()}")


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    print(f"ok  {message}")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="saakshi-e2e-") as temp:
        workdir = Path(temp)
        app = create_app(workdir / "data")
        with TestClient(app) as client:
            health = client.get("/health").json()
            check(health["fake_llm"] is True, "health reports fake_llm=true")

            ruleset = client.get("/ruleset").json()
            building_type = next(iter(ruleset["weights"]))
            component = "walls"

            created = client.post(
                "/inspections",
                json={
                    "household_ref": "HH-E2E-0001",
                    "gn_division": "GN-E2E",
                    "building_type": building_type,
                    "language": "en",
                },
                headers=HEADERS,
            )
            check(created.status_code == 201, f"inspection created ({created.status_code})")
            inspection_id = created.json()["id"]

            clip = make_clip(workdir)
            upload = client.post(
                f"/inspections/{inspection_id}/clips",
                data={"component": component},
                files={"file": (clip.name, clip.read_bytes(), "video/mp4")},
                headers=HEADERS,
            )
            check(upload.status_code == 201, f"clip uploaded ({upload.status_code})")
            frames = upload.json()["frames"]
            check(len(frames) >= 2, f"{len(frames)} frames extracted")

            extracted = client.post(
                f"/inspections/{inspection_id}/components/{component}/extract",
                headers=HEADERS,
            )
            check(extracted.status_code == 200, f"analyse ran ({extracted.status_code})")
            stored = extracted.json()["stored"]
            rejected = extracted.json()["rejected"]
            check(len(stored) >= 1, f"{len(stored)} grounded observation(s) stored")
            check(len(rejected) >= 1, f"{len(rejected)} ungrounded claim(s) rejected")

            details = client.get(f"/inspections/{inspection_id}").json()
            observation = details["observations"][0]
            for frame_id in observation["observation"]["frame_ids"]:
                viewed = client.get(f"/frames/{frame_id}", headers=HEADERS)
                check(viewed.status_code == 200, f"frame {frame_id} opened")
                check(
                    viewed.headers["content-type"].startswith("image/"),
                    "frame served as an image",
                )

            accepted = client.patch(
                f"/observations/{observation['id']}",
                json={"action": "accept"},
                headers=HEADERS,
            )
            check(accepted.status_code == 200, f"observation accepted ({accepted.status_code})")

            weights = {entry["key"]: 10.0 for entry in ruleset["weights"][building_type]}
            payload = {"building_type": building_type, "component_damage_percent": weights}
            stored_input = client.put(
                f"/inspections/{inspection_id}/assessment-input", json=payload, headers=HEADERS
            )
            check(stored_input.status_code == 200, f"assessment input stored ({stored_input.status_code})")

            assessed = client.post(f"/inspections/{inspection_id}/assess", headers=HEADERS)
            check(assessed.status_code == 200, f"assessment ran ({assessed.status_code})")
            result = assessed.json()["result"]
            check(
                result["status"] in ruleset["allowed_outputs"],
                f"overall status is a ruleset status: {result['status']}",
            )
            print(f"\nPASS: {inspection_id} assessed as {result['status']}")


if __name__ == "__main__":
    main()
