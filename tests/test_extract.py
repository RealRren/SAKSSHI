"""Extraction with FakeClient: hallucination rejection, subsampling, trace line."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from saakshi.extract import run_extraction, select_frames
from saakshi.frames import Frame
from saakshi.llm import FakeClient, TextPart
from saakshi.schemas import ExtractionResponse, Observation

COMPONENT = "walls"
INSPECTION = "INS-9"


def make_frames(tmp_path: Path, count: int = 5) -> list[Frame]:
    frames: list[Frame] = []
    frames_dir = tmp_path / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        path = frames_dir / f"{index:04d}.jpg"
        Image.new("RGB", (8, 8), (index * 20, 10, 10)).save(path, "JPEG")
        frames.append(
            Frame(
                frame_id=f"{INSPECTION}-{COMPONENT}-{index:04d}",
                t_ms=index * 500,
                path=str(path),
                sha256="0" * 64,
                phash="0" * 16,
            )
        )
    return frames


def make_observation(frame_ids: list[str]) -> Observation:
    return Observation(
        component=COMPONENT,
        indicator_code="wall_cracking_or_spalling",
        description_en="Crack above the door frame.",
        frame_ids=frame_ids,
        visibility="visible",
        confidence="medium",
    )


def test_hallucinated_frame_id_is_rejected_and_traced(tmp_path: Path) -> None:
    frames = make_frames(tmp_path)
    grounded = make_observation(["INS-9-walls-0001"])
    hallucinated = make_observation(["INS-9-walls-0099"])
    client = FakeClient([ExtractionResponse(observations=[grounded, hallucinated])])

    run = run_extraction(
        frames,
        COMPONENT,
        client,
        "test-model",
        trace_dir=tmp_path / "traces",
    )

    assert [observation.frame_ids for observation in run.observations] == [["INS-9-walls-0001"]]
    assert len(run.rejected) == 1
    assert run.rejected[0].reason.startswith("frame_id_not_sent")
    assert run.sent_frame_ids == [frame.frame_id for frame in frames]
    assert run.inspection_id == INSPECTION
    assert run.model == "test-model"

    trace_lines = (tmp_path / "traces" / f"{INSPECTION}.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    assert len(trace_lines) == 1
    record = json.loads(trace_lines[0])
    assert record["model"] == "test-model"
    assert record["prompt_file"] == "prompts/extract_v1.md"
    assert record["prompt_sha256"] == run.prompt_sha256
    assert len(record["prompt_sha256"]) == 64
    assert record["input_frame_ids"] == run.sent_frame_ids
    assert record["input_file_sha256"] is None
    assert record["parsed"]["observations"]
    assert record["latency_ms"] >= 0
    assert record["error"] is None
    assert record["timestamp_utc"].endswith("+00:00")


def test_frame_labels_precede_images_and_prompt_is_last(tmp_path: Path) -> None:
    frames = make_frames(tmp_path, 2)
    client = FakeClient([ExtractionResponse(observations=[])])
    run_extraction(frames, COMPONENT, client, "test-model", trace_dir=tmp_path / "traces")

    parts = client.calls[0]["parts"]
    assert isinstance(parts[0], TextPart)
    assert parts[0].text == "FRAME INS-9-walls-0000 t=00:00.0"
    assert parts[2].text == "FRAME INS-9-walls-0001 t=00:00.5"
    assert parts[-1].text.startswith("You assist a Sri Lankan government officer")
    assert "wall_cracking_or_spalling" in parts[-1].text  # codes injected from rules YAML


def test_observation_of_another_component_is_rejected(tmp_path: Path) -> None:
    frames = make_frames(tmp_path)
    other = Observation(
        component="roof",
        indicator_code="wall_cracking_or_spalling",
        description_en="Wrong component.",
        frame_ids=["INS-9-walls-0000"],
        visibility="visible",
        confidence="low",
    )
    client = FakeClient([ExtractionResponse(observations=[other])])
    run = run_extraction(frames, COMPONENT, client, "test-model", trace_dir=tmp_path / "traces")
    assert run.observations == []
    assert run.rejected[0].reason.startswith("component_mismatch")


def test_subsample_respects_max_and_keeps_ends(tmp_path: Path) -> None:
    frames = make_frames(tmp_path, 200)
    selected = select_frames(frames, 60)
    assert len(selected) == 60
    assert selected[0] is frames[0]
    assert selected[-1] is frames[-1]
    assert select_frames(frames, 500) == frames
    assert len(select_frames(frames, 3)) == 3
    assert select_frames(frames, 1) == [frames[0]]
