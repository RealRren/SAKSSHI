"""Build the committee-ready evidence report (HTML) from stored data.

Deterministic: the only model call is the optional Sinhala translation of
observation descriptions, and it never blocks the report (SPEC-005 section 4).
Nothing here decides eligibility, an amount or structural safety; the report
records the rules engine's statuses and the reviewer's evidence.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image

from .. import PROJECT_ROOT
from ..frames import format_timestamp
from ..rules.loader import Ruleset
from ..schemas import (
    COMPONENTS,
    is_non_indicator_code,
    observation_code_label,
)
from .translate import TRANSLATE_PROMPT_FILE, target_for, translate_descriptions

UNIT_DIR = Path(__file__).resolve().parent
I18N_DIR = UNIT_DIR / "i18n"
FONT_DIR = PROJECT_ROOT / "web" / "public" / "fonts"

# A document cannot contain its own SHA-256. The template prints this token in the
# footer, the digest covers the HTML with the token in place, and the token is
# then replaced by the digest. `finalize` returns both, and the stored digest is
# sha256 of `canonical_html(html)` (the stored HTML with the hash token back).
HASH_PLACEHOLDER = "__SAAKSHI_REPORT_SHA256__"

FINDING_STATUSES: tuple[str, ...] = ("accepted", "edited", "officer_added")
COLOMBO = timezone(timedelta(hours=5, minutes=30))
THUMB_MAX_PX = 320
JSON_QUALITY = 80


def labels(lang: str) -> dict[str, str]:
    """Report labels for `lang`; en is the fallback for a missing file only."""
    path = I18N_DIR / f"{lang}.json"
    if not path.is_file():
        path = I18N_DIR / "en.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {key: str(value) for key, value in data.items() if not key.startswith("_")}


def humanize(code: str) -> str:
    return code.replace("_", " ").replace("-", " ").strip().capitalize()


def _label(parameters: dict[str, str], key: str, fallback: str | None = None) -> str:
    return parameters.get(key) or (humanize(fallback) if fallback else key)


def font_face_css() -> str:
    """`@font-face` rules with the bundled woff2 subsets inlined (offline HTML)."""
    metadata = FONT_DIR / "fonts.json"
    if not metadata.is_file():
        return ""
    rules: list[str] = []
    for entry in json.loads(metadata.read_text(encoding="utf-8")):
        file = FONT_DIR / str(entry.get("file", ""))
        if not file.is_file():
            continue
        encoded = base64.b64encode(file.read_bytes()).decode("ascii")
        rules.append(
            "@font-face{"
            f"font-family:'{entry['family']}';"
            "font-style:normal;"
            f"font-weight:{entry['weight']};"
            "font-display:swap;"
            f"src:url(data:font/woff2;base64,{encoded}) format('woff2');"
            f"unicode-range:{entry['unicode_range']};"
            "}"
        )
    return "\n".join(rules)


def image_data_uri(path: str | Path) -> str | None:
    """Downscale a cited frame to 320 px and return a self-contained data URI."""
    file = Path(path)
    if not file.is_file():
        return None
    with Image.open(file) as image:
        image = image.convert("RGB")
        image.thumbnail((THUMB_MAX_PX, THUMB_MAX_PX), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=JSON_QUALITY)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def colombo_time(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=COLOMBO)
    return value.astimezone(COLOMBO)


@dataclass
class _Group:
    component: str
    label: str
    findings: list[dict[str, Any]] = field(default_factory=list)


def _finding_frames(
    payload: dict[str, Any], frames: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for frame_id in payload.get("frame_ids", []):
        frame = frames.get(frame_id)
        if frame is None:
            continue
        rows.append(
            {
                "frame_id": frame_id,
                "time": format_timestamp(int(frame["t_ms"])),
                "sha256_short": str(frame["sha256"])[:12],
                "image": image_data_uri(frame["path"]),
            }
        )
    return rows


def _findings_groups(
    observations: Sequence[dict[str, Any]],
    frames: dict[str, dict[str, Any]],
    parameters: dict[str, str],
    translations: dict[str, str] | None,
    lang: str,
) -> list[_Group]:
    """Only accepted, edited and officer-added observations are findings.

    A finding whose code is not an NBRO guideline indicator (SPEC-010) is marked
    `other`: the report shows it separately, never among the indicators.
    """
    groups: list[_Group] = []
    for component in COMPONENTS:
        group = _Group(component, _label(parameters, f"component.{component}", component))
        for row in observations:
            if row["component"] != component:
                continue
            if row["review_status"] not in FINDING_STATUSES:
                continue
            payload = json.loads(row["payload_json"])
            sinhala = (translations or {}).get(payload["description_en"])
            code = payload["indicator_code"]
            group.findings.append(
                {
                    "indicator_label": (
                        observation_code_label(code, lang)
                        or _label(parameters, f"indicator.{code}", code)
                    ),
                    "indicator_code": code,
                    "other": is_non_indicator_code(code),
                    "description": sinhala or payload["description_en"],
                    "description_en": payload["description_en"],
                    "translated": bool(sinhala),
                    "model": row.get("model") or "",
                    "visibility": _label(
                        parameters, f"visibility.{payload['visibility']}", payload["visibility"]
                    ),
                    "status": _label(
                        parameters, f"status.{row['review_status']}", row["review_status"]
                    ),
                    "reviewer": row["reviewer"] or "",
                    "edit_reason": (
                        row["review_reason"] if row["review_status"] == "edited" else None
                    ),
                    "frames": _finding_frames(payload, frames),
                }
            )
        groups.append(group)
    return groups


def _not_used(
    observations: Sequence[dict[str, Any]],
    rejected: Sequence[dict[str, Any]],
    parameters: dict[str, str],
) -> list[dict[str, Any]]:
    def name(row: dict[str, Any]) -> str:
        return _label(parameters, f"component.{row['component']}", row["component"])

    evidence = [f"{name(row)}: {row['reason']}" for row in rejected]
    officer = [
        f"{name(row)}: {row['review_reason'] or 'no reason recorded'}"
        for row in observations
        if row["review_status"] == "rejected"
    ]
    superseded = sum(1 for row in observations if row["review_status"] == "superseded")
    return [
        {
            "label": _label(parameters, "not_used.evidence_check", "evidence check"),
            "count": len(evidence),
            "reasons": evidence[:5],
        },
        {
            "label": _label(parameters, "not_used.officer", "officer"),
            "count": len(officer),
            "reasons": officer[:5],
        },
        {
            "label": _label(parameters, "not_used.superseded", "superseded"),
            "count": superseded,
            "reasons": [],
        },
    ]


def _measurements(
    parameters: dict[str, str],
    payload: dict[str, Any] | None,
    entered_by: str,
    entered_at: str,
) -> list[dict[str, Any]]:
    """Every measurement and document field the officer could have entered."""
    from ..api.ruleset_view import build_ruleset_view

    view = build_ruleset_view()
    values = payload or {}
    rows: list[dict[str, Any]] = []

    def add(input_name: str, unit: str, *, boolean: bool) -> None:
        value = values.get(input_name)
        if boolean:
            if isinstance(value, bool):
                shown = _label(parameters, f"measurements.{'yes' if value else 'no'}")
            else:
                shown = _label(parameters, "measurements.not_established")
            unit_text = ""
        else:
            if value is None:
                shown = _label(parameters, "measurements.not_measured")
            else:
                shown = f"{value:g}" if isinstance(value, float) else str(value)
            unit_text = unit
        rows.append(
            {
                "label": _label(parameters, f"field.{input_name}", input_name),
                "value": shown,
                "unit": unit_text,
                "entered_by": entered_by,
                "entered_at": entered_at,
            }
        )

    for field_row in view.get("measurements", []):
        add(str(field_row["input"]), str(field_row.get("unit") or ""), boolean=False)
    for field_row in view.get("booleans", []):
        add(str(field_row["input"]), "", boolean=True)
    for material_input in ("wall_material", "roof_material"):
        value = values.get(material_input)
        rows.append(
            {
                "label": _label(parameters, f"field.{material_input}", material_input),
                "value": humanize(str(value)) if value else _label(
                    parameters, "measurements.not_established"
                ),
                "unit": "",
                "entered_by": entered_by,
                "entered_at": entered_at,
            }
        )
    return rows


def _criteria(
    parameters: dict[str, str], result: dict[str, Any]
) -> list[dict[str, Any]]:
    return [
        {
            "section": criterion["section"],
            "status_label": _label(
                parameters, f"status.{criterion['status']}", criterion["status"]
            ),
            "explanation": criterion["explanation"],
        }
        for criterion in result.get("criteria", [])
    ]


def _integrity_flags(
    flags: Sequence[dict[str, Any]], parameters: dict[str, str]
) -> list[dict[str, Any]]:
    """Stored flags as report rows: label, severity, explanation, status, ack."""
    rows: list[dict[str, Any]] = []
    for flag in flags:
        component = flag.get("component")
        rows.append(
            {
                "code": flag["code"],
                "label": _label(
                    parameters, f"integrity.code.{flag['code']}", flag["code"]
                ),
                "severity": _label(
                    parameters,
                    f"integrity.severity.{flag['severity']}",
                    flag["severity"],
                ),
                "component_label": (
                    _label(parameters, f"component.{component}", component)
                    if component
                    else ""
                ),
                "explanation": flag["explanation"],
                "status": _label(
                    parameters, f"integrity.status.{flag['status']}", flag["status"]
                ),
                "ack_by": flag.get("ack_by") or "",
                "ack_reason": flag.get("ack_reason") or "",
            }
        )
    return rows


def _officer_notes(
    notes: Sequence[dict[str, Any]], parameters: dict[str, str]
) -> list[dict[str, Any]]:
    """Newest note per component; a voice note shows its machine summary only."""
    rows: list[dict[str, Any]] = []
    for row in notes:
        summary: dict[str, Any] = {}
        if row.get("summary_json"):
            try:
                summary = json.loads(row["summary_json"])
            except (TypeError, ValueError):
                summary = {}
        machine = False
        if row["kind"] == "typed":
            text = (row.get("text") or "").strip()
        else:
            processed = bool(summary.get("intelligible")) and bool(
                (summary.get("english_summary") or "").strip()
            )
            text = (
                str(summary.get("english_summary")).strip()
                if processed
                else parameters.get("officer_notes.unprocessed", "")
            )
            machine = processed
        if not text:
            continue
        rows.append(
            {
                "component": row["component"],
                "label": _label(parameters, f"component.{row['component']}"),
                "text": text,
                "machine": machine,
                "machine_label": parameters.get("officer_notes.machine_summary", ""),
                "by": row["created_by"],
                "at": _timestamps(row["created_at"]),
            }
        )
    return rows


def _timestamps(value: str | None) -> str:
    if not value:
        return ""
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return value
    return colombo_time(moment).strftime("%Y-%m-%d %H:%M")


def build_report(
    *,
    report_ref: str,
    version: int,
    lang: str,
    generated_at: datetime,
    inspection: dict[str, Any],
    observations: Sequence[dict[str, Any]],
    rejected: Sequence[dict[str, Any]],
    assessment: dict[str, Any],
    assessment_input: dict[str, Any] | None,
    frames: dict[str, dict[str, Any]],
    ruleset: Ruleset,
    translator: Callable[[list[str]], tuple[dict[str, str] | None, str | None]] | None = None,
    integrity_flags: Sequence[dict[str, Any]] = (),
    notes: Sequence[dict[str, Any]] = (),
) -> str:
    """Render the canonical HTML: the footer hash is still the placeholder."""
    parameters = labels(lang)
    result = assessment["result"]
    translation_target = target_for(lang)

    findings = [
        row for row in observations if row["review_status"] in FINDING_STATUSES
    ]
    translations: dict[str, str] | None = None
    translation_note: str | None = None
    if translation_target is not None and findings:
        if translator is not None:
            descriptions = [
                json.loads(row["payload_json"])["description_en"] for row in findings
            ]
            translations, translation_note = translator(descriptions)
        else:
            translation_note = "no model client is configured"

    input_payload = (assessment_input or {}).get("payload")
    reviewers = sorted(
        {
            row["reviewer"]
            for row in findings
            if row["reviewer"]
        }
        | ({str(assessment_input["updated_by"])} if assessment_input else set())
        | ({str(assessment["created_by"])} if assessment.get("created_by") else set())
    )

    sections = list(dict.fromkeys(criterion.section for criterion in ruleset.criteria))
    weighted = result.get("weighted_damage") or {}
    percent = weighted.get("percent")
    groups = _findings_groups(observations, frames, parameters, translations, lang)
    # SPEC-010: non-indicator observations are listed apart from the indicators.
    findings_groups: list[_Group] = []
    other_damage: list[_Group] = []
    for group in groups:
        base = {"component": group.component, "label": group.label}
        indicators = [row for row in group.findings if not row.get("other")]
        others = [row for row in group.findings if row.get("other")]
        if indicators:
            findings_groups.append(_Group(**base, findings=list(indicators)))
        if others:
            other_damage.append(_Group(**base, findings=list(others)))
    context = {
        "lang": lang,
        "l": parameters,
        "report_ref": report_ref,
        "version": version,
        "generated_at": colombo_time(generated_at).strftime("%Y-%m-%d %H:%M"),
        "html_sha256": HASH_PLACEHOLDER,
        "font_face_css": font_face_css() if translation_target is not None else "",
        "case": {
            "household_ref": inspection["household_ref"],
            "gn_division": inspection["gn_division"],
            "building_type": inspection["building_type"],
            # SPEC-009: the building type is translated in every report language.
            "building_type_label": _label(
                parameters,
                f"building_type.{inspection['building_type']}",
                _label(
                    parameters,
                    f"field.{inspection['building_type']}",
                    inspection["building_type"],
                ),
            ),
            "inspection_date": str(inspection["created_at"])[:10],
            "reviewers": ", ".join(reviewers),
        },
        "methodology": {
            "ruleset_id": ruleset.ruleset_id,
            "title": ruleset.title,
            "effective_from": ruleset.effective_from.isoformat(),
            "source_url": ruleset.source_url,
            "sections": sections,
        },
        "findings": [
            {
                "component": group.component,
                "label": group.label,
                "findings": group.findings,
            }
            for group in findings_groups
        ],
        "other_damage": [
            {
                "component": group.component,
                "label": group.label,
                "findings": group.findings,
            }
            for group in other_damage
        ],
        "empty_components": [group.label for group in groups if not group.findings],
        "translation_note": translation_note,
        "not_used": _not_used(observations, rejected, parameters),
        "integrity": {"flags": _integrity_flags(integrity_flags, parameters)},
        "officer_notes": _officer_notes(notes, parameters),
        "criteria": _criteria(parameters, result),
        "weighted": {"percent": percent if percent is not None else "—"},
        "measurements": _measurements(
            parameters,
            input_payload if isinstance(input_payload, dict) else None,
            str((assessment_input or {}).get("updated_by") or ""),
            _timestamps((assessment_input or {}).get("updated_at")),
        ),
    }

    environment = Environment(
        loader=FileSystemLoader(str(UNIT_DIR)),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    return environment.get_template("template.html.j2").render(**context)


def finalize_html(canonical: str) -> tuple[str, str]:
    """Return (stored HTML, digest). The digest covers the HTML with its hash token."""
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return canonical.replace(HASH_PLACEHOLDER, digest), digest


def canonical_html(html: str, digest: str) -> str:
    """Rebuild the hashed form of a stored report (for integrity checks/tests)."""
    return html.replace(digest, HASH_PLACEHOLDER)


__all__ = [
    "HASH_PLACEHOLDER",
    "TRANSLATE_PROMPT_FILE",
    "build_report",
    "canonical_html",
    "finalize_html",
    "font_face_css",
    "humanize",
    "image_data_uri",
    "labels",
    "translate_descriptions",
]
