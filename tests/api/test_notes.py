"""Officer notes (typed and voice), their audit trail and their limits (SPEC-009)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helpers import HEADERS, create_inspection, detail, events, upload_photo
from saakshi.api.deps import get_optional_llm_client
from saakshi.llm import LLMError
from saakshi.schemas import (
    ExtractionResponse,
    Observation,
    VoiceNoteResult,
)
from test_reports import build_assessed

COMPONENT = "walls"


def audio_bytes(tmp_path: Path, seconds: int = 2) -> tuple[bytes, str]:
    """A synthetic opus/webm tone, so no real voice is ever committed or needed."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is not on PATH; install it to run the voice-note tests")
    path = tmp_path / f"note-{seconds}.webm"
    result = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={seconds}",
            "-c:a",
            "libopus",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not path.is_file():
        pytest.skip(f"ffmpeg cannot encode opus here: {result.stderr.strip()}")
    return path.read_bytes(), "audio/webm"


def add_voice(client: TestClient, inspection_id: str, data: bytes, content_type: str):
    return client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/notes",
        data={"kind": "voice", "lang": "si"},
        files={"file": ("note.webm", data, content_type)},
        headers=HEADERS,
    )


def test_typed_note_is_stored_and_edits_keep_history(client: TestClient) -> None:
    inspection_id = create_inspection(client)["id"]

    first = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/notes",
        data={"kind": "typed", "text": "Crack above the door frame.", "lang": "en"},
        headers=HEADERS,
    )
    assert first.status_code == 201, first.text
    assert first.json()["note"]["kind"] == "typed"

    second = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/notes",
        data={"kind": "typed", "text": "Crack above the door frame, about a metre long."},
        headers=HEADERS,
    )
    assert second.status_code == 201, second.text

    notes = detail(client, inspection_id)["notes"]
    assert [row["text"] for row in notes] == [
        "Crack above the door frame.",
        "Crack above the door frame, about a metre long.",
    ]
    assert notes[-1]["created_by"] == "officer-a"
    assert [event["action"] for event in events(client, inspection_id)].count("note_added") == 2

    blank = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/notes",
        data={"kind": "typed", "text": "   "},
        headers=HEADERS,
    )
    assert blank.status_code == 422
    assert (
        client.post(
            f"/inspections/{inspection_id}/components/{COMPONENT}/notes",
            data={"kind": "typed", "text": "x"},
        ).status_code
        == 401
    )


def test_voice_note_is_summarised_and_audio_is_served(
    client: TestClient, install_fake, tmp_path: Path
) -> None:
    data, content_type = audio_bytes(tmp_path)
    inspection_id = create_inspection(client)["id"]
    install_fake(
        [
            VoiceNoteResult(
                detected_language="si",
                transcript_original="බිත්තියේ ඉරිතැලීමක් තියෙනවා",
                english_summary="The speaker reports a crack in the wall.",
                key_terms=["ඉරිතැලීම"],
                intelligible=True,
            )
        ]
    )

    created = add_voice(client, inspection_id, data, content_type)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["processed"] is True
    note = body["note"]
    assert note["kind"] == "voice"
    assert note["has_audio"] is True
    assert note["summary"]["english_summary"] == "The speaker reports a crack in the wall."
    assert note["summary"]["transcript_original"].startswith("බිත්තියේ")
    assert note["text"] is None  # audio is never transcribed into the note text

    served = client.get(f"/notes/{note['id']}/audio", headers=HEADERS)
    assert served.status_code == 200
    assert served.content == data
    assert client.get(f"/notes/{note['id']}/audio").status_code == 401
    assert client.get("/notes/9999/audio", headers=HEADERS).status_code == 404


def test_unintelligible_voice_note_is_kept_but_not_used(
    client: TestClient, install_fake, tmp_path: Path
) -> None:
    data, content_type = audio_bytes(tmp_path)
    inspection_id = create_inspection(client)["id"]
    install_fake(
        [
            VoiceNoteResult(
                detected_language="ta",
                transcript_original=None,
                english_summary="",
                key_terms=[],
                intelligible=False,
            )
        ]
    )

    created = add_voice(client, inspection_id, data, content_type)
    assert created.status_code == 201, created.text
    assert created.json()["processed"] is False
    summary = created.json()["note"]["summary"]
    assert summary["intelligible"] is False
    assert summary["english_summary"] == ""


def test_voice_call_failure_never_blocks_the_note(
    client: TestClient, tmp_path: Path
) -> None:
    data, content_type = audio_bytes(tmp_path)
    inspection_id = create_inspection(client)["id"]

    class FailingClient:
        def generate_structured(self, parts, schema, model):  # noqa: ANN001
            raise LLMError("Gemini call failed (canned)")

    client.app.dependency_overrides[get_optional_llm_client] = lambda: FailingClient()  # type: ignore[attr-defined]
    try:
        created = add_voice(client, inspection_id, data, content_type)
    finally:
        client.app.dependency_overrides.pop(get_optional_llm_client, None)  # type: ignore[attr-defined]

    assert created.status_code == 201, created.text
    assert created.json()["processed"] is False
    assert "Gemini call failed" in created.json()["note"]["summary"]["error"]
    assert created.json()["note"]["has_audio"] is True


def test_voice_note_longer_than_60_seconds_is_rejected(
    client: TestClient, tmp_path: Path
) -> None:
    data, content_type = audio_bytes(tmp_path, seconds=61)
    inspection_id = create_inspection(client)["id"]

    rejected = add_voice(client, inspection_id, data, content_type)
    assert rejected.status_code == 422, rejected.text
    assert "60 seconds" in rejected.json()["detail"]
    assert detail(client, inspection_id)["notes"] == []


def test_a_note_is_never_evidence(client: TestClient, install_fake) -> None:
    inspection_id = create_inspection(client)["id"]
    upload_photo(client, inspection_id, (10, 10, 10))
    client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/notes",
        data={"kind": "typed", "text": "There is a large crack on the wall."},
        headers=HEADERS,
    )
    # The model claims exactly what the note says, but cites no frames.
    ungrounded = Observation.model_construct(
        component=COMPONENT,
        indicator_code="wall_cracking_or_spalling",
        description_en="Large crack on the wall from the officer note.",
        frame_ids=[],
        visibility="visible",
        confidence="high",
    )
    fake = install_fake(
        [ExtractionResponse.model_construct(observations=[ungrounded])]
    )

    extracted = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    )
    assert extracted.status_code == 200, extracted.text
    body = extracted.json()
    assert body["stored"] == []
    assert len(body["rejected"]) == 1
    assert body["rejected"][0]["reason"] == "empty_frame_ids"
    assert body["officer_note_used"] is True

    prompt = " ".join(
        part.text
        for call in fake.calls
        for part in call["parts"]
        if hasattr(part, "text")
    )
    assert "OFFICER NOTE (context, not evidence)" in prompt
    assert "There is a large crack on the wall." in prompt
    assert "every observation must still cite at least one frame ID" in prompt


def test_report_shows_typed_and_voice_notes_without_audio(
    client: TestClient, install_fake, tmp_path: Path
) -> None:
    inspection_id, _ = build_assessed(client, install_fake)
    data, content_type = audio_bytes(tmp_path)

    client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/notes",
        data={"kind": "typed", "text": "Officer saw spalling near the window."},
        headers=HEADERS,
    )
    install_fake(
        [
            VoiceNoteResult(
                detected_language="ta",
                english_summary="The speaker reports a crack above the door.",
                key_terms=["crack"],
                intelligible=True,
            )
        ]
    )
    voice = add_voice(client, inspection_id, data, content_type)
    assert voice.status_code == 201, voice.text

    created = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "en"}, headers=HEADERS
    )
    assert created.status_code == 201, created.text
    html = client.get(f"/reports/{created.json()['id']}").text

    assert "Officer notes" in html
    assert "The speaker reports a crack above the door." in html
    assert "Machine summary of the voice note" in html
    assert "data:audio" not in html

    # The newest note per component wins: only the voice note for walls is shown.
    assert "Officer saw spalling near the window." not in html


def test_ta_report_uses_tamil_labels_original_and_fonts(
    client: TestClient, install_fake
) -> None:
    inspection_id, _ = build_assessed(client, install_fake)
    from saakshi.schemas import TranslationItem, TranslationResponse

    install_fake(
        [
            TranslationResponse(
                items=[
                    TranslationItem(index=1, text="முதல் A: சுவரில் விரிசல்."),
                    TranslationItem(index=2, text="முதல் B: அகன்ற விரிசல்."),
                    TranslationItem(index=3, text="அதிகாரி சேர்த்த விரிசல்."),
                ]
            )
        ]
    )

    created = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "ta"}, headers=HEADERS
    )
    assert created.status_code == 201, created.text
    html = client.get(f"/reports/{created.json()['id']}").text

    assert "வீட்டு சேத ஆதார அறிக்கை" in html  # ta report labels
    assert "முதல் A: சுவரில் விரிசல்." in html
    assert "இயந்திர மொழிபெயர்ப்பு" in html
    assert "Second A" in html  # the English original stays below
    assert "Noto Sans Tamil" in html  # Tamil subset is inlined (offline)
    # SPEC-009: the building type is translated, not left as a code.
    assert "சுமைதாங்கி சுவர் கட்டிடம்" in html
    assert "load_bearing_wall_building" not in html
