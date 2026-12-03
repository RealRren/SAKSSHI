"""Evidence report: gating, contents, hash, versions, language (SPEC-005)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helpers import HEADERS, create_inspection, detail, events, upload_photo
from saakshi.api.deps import get_optional_llm_client
from saakshi.llm import LLMError
from saakshi.report import HASH_PLACEHOLDER, canonical_html
from saakshi.schemas import (
    ExtractionResponse,
    Observation,
    RecheckResult,
    TranslationItem,
    TranslationResponse,
)

COMPONENT = "walls"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "assessments"
FORBIDDEN = re.compile(
    r"\beligible\b|\bapproved\b|\bsafe\b|\bfraud\b|\bfake\b|compensation amount",
    re.IGNORECASE,
)
FINDINGS_CUT = "Not used as findings"


def observation(frame_ids: list[str], description: str) -> Observation:
    return Observation(
        component=COMPONENT,
        indicator_code="wall_cracking_or_spalling",
        description_en=description,
        frame_ids=frame_ids,
        visibility="visible",
        confidence="high",
    )


def load_input(name: str = "met_via_5_i_load_bearing.json") -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def extract(
    client: TestClient,
    inspection_id: str,
    descriptions: tuple[str, str, str],
    bogus_frame: str,
) -> list[dict]:
    """One extraction run: 3 grounded claims plus one ungrounded (rejected)."""
    frames = [f"{inspection_id}-{COMPONENT}-{index:04d}" for index in range(3)]
    return [
        ExtractionResponse(
            observations=[
                observation([frame], text)
                for frame, text in zip(frames, descriptions)
            ]
            + [observation([bogus_frame], "Invented frame claim.")]
        ),
        RecheckResult(supported="yes", reason="Visible in the cited frame."),
        RecheckResult(supported="yes", reason="Visible in the cited frame."),
        RecheckResult(supported="yes", reason="Visible in the cited frame."),
    ]


def view_frames(client: TestClient, inspection_id: str) -> None:
    for index in range(3):
        frame_id = f"{inspection_id}-{COMPONENT}-{index:04d}"
        assert client.get(f"/frames/{frame_id}", headers=HEADERS).status_code == 200


def build_assessed(client: TestClient, install_fake, *, report_lang: str = "en") -> tuple[str, dict]:
    """Reviewed inspection with findings in every status; ready for a report."""
    inspection_id = create_inspection(client)["id"]
    for color in ((10, 10, 10), (200, 120, 40), (40, 120, 200)):
        upload_photo(client, inspection_id, color)
    bogus = f"{inspection_id}-{COMPONENT}-0099"

    install_fake(extract(client, inspection_id, ("First A", "First B", "First C"), bogus))
    first = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    )
    assert first.status_code == 200, first.text

    install_fake(
        extract(client, inspection_id, ("Second A", "Second B", "Second C"), bogus)
    )
    second = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    )
    assert second.status_code == 200, second.text
    assert second.json()["superseded_observation_ids"]
    ids = [item["id"] for item in second.json()["stored"]]

    view_frames(client, inspection_id)
    accepted = client.patch(
        f"/observations/{ids[0]}", json={"action": "accept"}, headers=HEADERS
    )
    assert accepted.status_code == 200, accepted.text
    edited = client.patch(
        f"/observations/{ids[1]}",
        json={
            "action": "edit",
            "edits": {"description_en": "Second B, wider crack."},
            "reason": "Officer correction after review.",
        },
        headers=HEADERS,
    )
    assert edited.status_code == 200, edited.text
    rejected = client.patch(
        f"/observations/{ids[2]}",
        json={"action": "reject", "reason": "Wall not visible in the cited frame."},
        headers=HEADERS,
    )
    assert rejected.status_code == 200, rejected.text

    officer = client.post(
        f"/inspections/{inspection_id}/observations",
        json=observation([f"{inspection_id}-{COMPONENT}-0000"], "Officer-added crack.").model_dump(
            mode="json"
        ),
        headers=HEADERS,
    )
    assert officer.status_code == 201, officer.text

    put = client.put(
        f"/inspections/{inspection_id}/assessment-input",
        json=load_input(),
        headers=HEADERS,
    )
    assert put.status_code == 200, put.text
    assert client.post(f"/inspections/{inspection_id}/assess", headers=HEADERS).status_code == 200
    return inspection_id, detail(client, inspection_id)


def test_report_requires_an_assessment(client: TestClient) -> None:
    inspection_id = create_inspection(client)["id"]
    response = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "en"}, headers=HEADERS
    )
    assert response.status_code == 409
    assert "assessment" in response.json()["detail"]


def test_report_is_refused_while_observations_are_pending(
    client: TestClient, install_fake
) -> None:
    inspection_id = create_inspection(client)["id"]
    upload_photo(client, inspection_id, (10, 10, 10))
    frame = f"{inspection_id}-{COMPONENT}-0000"
    install_fake(
        [
            ExtractionResponse(observations=[observation([frame], "Pending claim.")]),
            RecheckResult(supported="yes", reason="Visible."),
        ]
    )
    assert (
        client.post(
            f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
        ).status_code
        == 200
    )
    response = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "en"}, headers=HEADERS
    )
    assert response.status_code == 409
    assert response.json()["detail"]["pending"]


def test_report_contents_hash_versions_and_events(client: TestClient, install_fake) -> None:
    inspection_id, body = build_assessed(client, install_fake)

    created = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "en"}, headers=HEADERS
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["version"] == 1
    assert payload["lang"] == "en"
    digest = payload["html_sha256"]

    first = client.get(f"/reports/{payload['id']}")
    assert first.status_code == 200
    assert first.headers["content-type"].startswith("text/html")
    html = first.text

    assert payload["report_ref"] in html
    assert "Wall cracking or spalling" in html
    assert f"{inspection_id}-{COMPONENT}-0000" in html  # accepted + officer-added frame
    assert "Second B, wider crack." in html
    assert "Officer-added crack." in html
    assert "Automated similarity checks; not forensic analysis." in html
    assert "Final decision rests with the Divisional Valuation Committee" in html

    findings_html = html.split(FINDINGS_CUT)[0]
    assert "Wall not visible in the cited frame." not in findings_html
    assert "Second C" not in findings_html  # rejected by the officer
    assert "First A" not in html  # superseded by the second extraction
    assert "Invented frame claim." not in html
    assert not FORBIDDEN.search(html)

    hashed = canonical_html(html, digest)
    assert hashlib.sha256(hashed.encode("utf-8")).hexdigest() == digest
    assert HASH_PLACEHOLDER not in html

    second = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "en"}, headers=HEADERS
    )
    assert second.status_code == 201, second.text
    assert second.json()["version"] == 2
    assert client.get(f"/reports/{payload['id']}").text == html

    listed = client.get(f"/inspections/{inspection_id}/reports")
    assert [row["version"] for row in listed.json()] == [2, 1]
    assert "html" not in listed.json()[0]

    actions = [event["action"] for event in events(client, inspection_id)]
    assert actions.count("report_generated") == 2

    assert body["counts"]["superseded"] == 3


def test_si_report_uses_sinhala_labels_and_english_originals(
    client: TestClient, install_fake
) -> None:
    inspection_id, _ = build_assessed(client, install_fake)
    install_fake(
        [
            TranslationResponse(
                items=[
                    TranslationItem(index=1, text="දෙවන A: බිත්තියේ ඉරිතැලීම."),
                    TranslationItem(index=2, text="දෙවන B: පළල් ඉරිතැලීම."),
                    TranslationItem(index=3, text="නිලධාරියා එක් කළ ඉරිතැලීම."),
                ]
            )
        ]
    )
    created = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "si"}, headers=HEADERS
    )
    assert created.status_code == 201, created.text
    html = client.get(f"/reports/{created.json()['id']}").text

    assert "සාක්ෂි වාර්තාව" in html
    assert "දෙවන A: බිත්තියේ ඉරිතැලීම." in html
    assert "යන්ත්‍රික පරිවර්තනය" in html
    assert "Second A" in html  # the English original stays below
    assert "Noto Sans Sinhala" in html  # fonts are embedded (offline)


def test_translation_failure_still_produces_a_report(client: TestClient, install_fake) -> None:
    inspection_id, _ = build_assessed(client, install_fake)

    class FailingClient:
        def generate_structured(self, parts, schema, model):  # noqa: ANN001
            raise LLMError("Gemini call failed (canned)")

    client.app.dependency_overrides[get_optional_llm_client] = lambda: FailingClient()  # type: ignore[attr-defined]
    try:
        created = client.post(
            f"/inspections/{inspection_id}/reports", json={"lang": "si"}, headers=HEADERS
        )
        assert created.status_code == 201, created.text
        html = client.get(f"/reports/{created.json()['id']}").text
        assert "පරිවර්තනය ලබාගත නොහැකි විය" in html
        assert "Second A" in html
    finally:
        client.app.dependency_overrides.pop(get_optional_llm_client, None)  # type: ignore[attr-defined]


def test_thumbnails_never_count_as_views(client: TestClient, install_fake) -> None:
    inspection_id = create_inspection(client)["id"]
    upload_photo(client, inspection_id, (10, 10, 10))
    frame = f"{inspection_id}-{COMPONENT}-0000"
    install_fake(
        [
            ExtractionResponse(observations=[observation([frame], "Claim.")]),
            RecheckResult(supported="yes", reason="Visible."),
        ]
    )
    extracted = client.post(
        f"/inspections/{inspection_id}/components/{COMPONENT}/extract", headers=HEADERS
    ).json()
    observation_id = extracted["stored"][0]["id"]

    thumb = client.get(f"/frames/{frame}?thumb=1", headers=HEADERS)
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"

    blocked = client.patch(
        f"/observations/{observation_id}", json={"action": "accept"}, headers=HEADERS
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["missing_frame_ids"] == [frame]

    assert client.get(f"/frames/{frame}", headers=HEADERS).status_code == 200
    accepted = client.patch(
        f"/observations/{observation_id}", json={"action": "accept"}, headers=HEADERS
    )
    assert accepted.status_code == 200, accepted.text


def test_report_listing_and_validation(client: TestClient) -> None:
    assert client.get("/reports/9999").status_code == 404
    assert client.get("/inspections/missing/reports").status_code == 404

    inspection_id = create_inspection(client)["id"]
    # SPEC-009: ta is a report language now; fr is still rejected.
    bad = client.post(
        f"/inspections/{inspection_id}/reports", json={"lang": "fr"}, headers=HEADERS
    )
    assert bad.status_code == 422


def test_report_label_files_have_the_same_keys() -> None:
    from saakshi.report import I18N_DIR

    en = json.loads((I18N_DIR / "en.json").read_text(encoding="utf-8"))
    si = json.loads((I18N_DIR / "si.json").read_text(encoding="utf-8"))
    assert set(en) == {key for key in si if not key.startswith("_")}
