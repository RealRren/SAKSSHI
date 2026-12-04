"""Inspection API: create -> capture -> extract -> review -> assess, with an audit log.

Nothing here is an automated decision: the assessment response carries the
ruleset's statuses (`criterion_met`, `needs_measurement`, ...) only.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, get_args

import imagehash
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .. import load_prompt
from ..extract import (
    DEFAULT_EXTRACT_PROMPT,
    render_extract_prompt,
    run_extraction,
)
from ..frames import Frame, extract_frames, file_sha256, probe_clip
from ..grounding import recheck, validate_frame_ids
from ..integrity import image_capture_time, refresh_integrity
from ..llm import (
    FilePart,
    LLMClient,
    LLMError,
    ModelChainError,
    TextPart,
    load_model_chains,
)
from ..report import (
    COLOMBO,
    FINDING_STATUSES,
    build_report,
    finalize_html,
    translate_descriptions,
)
from ..report.translate import target_for
from ..rules import AssessmentInput, evaluate, load_ruleset
from ..schemas import COMPONENTS, Observation, RecheckResult, VoiceNoteResult
from ..store import PENDING_REVIEW_STATUSES, Store
from ..trace import Tracer
from .deps import (
    fake_llm_enabled,
    max_upload_bytes,
    get_data_dir,
    get_llm_client,
    get_optional_llm_client,
    get_store,
    require_reviewer,
)
from .ruleset_view import build_ruleset_view

router = APIRouter()

InspectionStatus = Literal["draft", "captured", "extracted", "in_review", "assessed"]
INSPECTION_STATUSES: tuple[str, ...] = get_args(InspectionStatus)

NIC_OLD = re.compile(r"^\d{9}[VXvx]$")
NIC_NEW = re.compile(r"^\d{12}$")

IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png"}
VIDEO_TYPES = {"video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm"}

MAX_IMAGES_PER_COMPONENT = 10
THUMB_MAX_PX = 320
# SPEC-009: a voice note is at most 60 seconds; the browser caps it and the
# server rejects anything longer using the ffprobe duration.
MAX_NOTE_SECONDS = 60
AUDIO_TYPES = {
    "audio/webm": ".webm",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
}
VOICE_PROMPT_FILE = "prompts/voice_v2.md"


class InspectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    household_ref: str = Field(min_length=1, max_length=64)
    gn_division: str = Field(min_length=1, max_length=120)
    building_type: str = Field(min_length=1)
    language: Literal["si", "ta", "en"]

    @field_validator("household_ref")
    @classmethod
    def _not_a_nic(cls, value: str) -> str:
        cleaned = re.sub(r"[\s-]", "", value)
        if NIC_OLD.match(cleaned) or NIC_NEW.match(cleaned):
            raise ValueError(
                "household_ref looks like a Sri Lankan NIC; use a pseudonymous reference"
            )
        return value

    @field_validator("building_type")
    @classmethod
    def _known_building_type(cls, value: str) -> str:
        allowed = load_ruleset().building_types
        if value not in allowed:
            raise ValueError(f"building_type must be one of {list(allowed)}")
        return value


class ReviewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["accept", "edit", "reject"]
    edits: dict[str, Any] | None = None
    reason: str | None = None


def _require_inspection(store: Store, inspection_id: str) -> dict[str, Any]:
    inspection = store.get_inspection(inspection_id)
    if inspection is None:
        raise HTTPException(status_code=404, detail=f"inspection not found: {inspection_id}")
    return inspection


def _payload(row: dict[str, Any]) -> dict[str, Any]:
    return json.loads(row["payload_json"])


def _flag_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "inspection_id": row["inspection_id"],
        "code": row["code"],
        "severity": row["severity"],
        "component": row["component"],
        "evidence": json.loads(row["evidence_json"]),
        "explanation": row["explanation"],
        "status": row["status"],
        "ack_by": row["ack_by"],
        "ack_reason": row["ack_reason"],
        "created_at": row["created_at"],
    }


def _note_text(row: dict[str, Any] | None) -> str | None:
    """The latest note's context text: typed text, or a processed voice summary."""
    if row is None:
        return None
    if row["kind"] == "typed":
        text = (row.get("text") or "").strip()
        return text or None
    summary = _note_summary(row)
    if not summary.get("intelligible"):
        return None
    text = str(summary.get("english_summary") or "").strip()
    return text or None


def _note_summary(row: dict[str, Any]) -> dict[str, Any]:
    if not row.get("summary_json"):
        return {}
    try:
        value = json.loads(str(row["summary_json"]))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _note_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "inspection_id": row["inspection_id"],
        "component": row["component"],
        "kind": row["kind"],
        "text": row["text"],
        "lang": row["lang"],
        "summary": _note_summary(row) or None,
        "has_audio": bool(row["audio_path"]),
        "created_by": row["created_by"],
        "created_at": row["created_at"],
    }


def _observation_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "inspection_id": row["inspection_id"],
        "component": row["component"],
        "source": row["source"],
        "review_status": row["review_status"],
        "review_reason": row["review_reason"],
        "reviewer": row["reviewer"],
        "reviewed_at": row["reviewed_at"],
        "model": row["model"],
        "prompt_sha256": row["prompt_sha256"],
        "observation": _payload(row),
        "recheck": json.loads(row["recheck_json"]) if row["recheck_json"] else None,
    }


def _frames(rows: list[dict[str, Any]]) -> list[Frame]:
    keys = ("frame_id", "t_ms", "path", "sha256", "phash")
    return [Frame(**{key: row[key] for key in keys}) for row in rows]


def _require_frames(
    store: Store, inspection_id: str, component: str
) -> list[dict[str, Any]]:
    rows = store.frames_for_component(inspection_id, component)
    if not rows:
        raise HTTPException(
            status_code=409,
            detail=f"no frames for component {component!r}; upload a clip or photos first",
        )
    return rows


def _check_views(
    store: Store, inspection_id: str, reviewer: str, frame_ids: list[str]
) -> None:
    """D9: a reviewer may only accept/edit claims whose every cited frame they saw."""
    missing = store.missing_views(inspection_id, reviewer, frame_ids)
    if missing:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "reviewer has not viewed every cited frame",
                "missing_frame_ids": missing,
            },
        )


def _thumbnail(data_dir: Path, frame_sha256: str, path: Path) -> bytes:
    """Downscaled JPEG (longest side 320 px), cached by file hash; never logs a view.

    The cache key is the file hash, not the frame ID: replacing a clip reuses the
    same frame IDs with new pixels.
    """
    cache_dir = data_dir / "thumbs"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / f"{str(frame_sha256)[:32]}.jpg"
    if cached.is_file():
        return cached.read_bytes()
    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((THUMB_MAX_PX, THUMB_MAX_PX), Image.Resampling.LANCZOS)
        image.save(cached, "JPEG", quality=80)
    return cached.read_bytes()


def _component_frames(store: Store, inspection_id: str, component: str) -> list[str]:
    return [row["frame_id"] for row in store.frames_for_component(inspection_id, component)]


def _set_status_if(store: Store, inspection_id: str, allowed: tuple[str, ...], new: str) -> None:
    inspection = store.get_inspection(inspection_id)
    if inspection is not None and inspection["status"] in allowed:
        store.set_status(inspection_id, new)


def _event(
    store: Store,
    inspection_id: str,
    actor: str,
    action: str,
    *,
    target: str | None = None,
    before: Any = None,
    after: Any = None,
) -> None:
    store.add_event(
        inspection_id=inspection_id,
        actor=actor,
        action=action,
        target=target,
        before=before,
        after=after,
    )


# --- service metadata ----------------------------------------------------


@router.get("/health")
def health() -> dict[str, Any]:
    """`fake_llm` is true only for the canned test-mode client."""
    return {"status": "ok", "fake_llm": fake_llm_enabled()}


@router.get("/ruleset")
def ruleset() -> dict[str, Any]:
    """Weights, materials, fields and statuses, all from `config/rules/*.yaml`."""
    return build_ruleset_view()


# --- inspections ---------------------------------------------------------


@router.post("/inspections", status_code=201)
def create_inspection(
    body: InspectionCreate,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
) -> dict[str, Any]:
    inspection_id = f"insp-{uuid.uuid4().hex[:10]}"
    inspection = store.create_inspection(
        inspection_id=inspection_id,
        household_ref=body.household_ref,
        gn_division=body.gn_division,
        building_type=body.building_type,
        language=body.language,
    )
    _event(
        store,
        inspection_id,
        reviewer,
        "inspection_created",
        target=f"inspection:{inspection_id}",
        after=inspection,
    )
    return inspection


@router.get("/inspections")
def list_inspections(
    status: InspectionStatus | None = Query(default=None),
    store: Store = Depends(get_store),
) -> list[dict[str, Any]]:
    rows = store.list_inspections(status)
    return [
        {
            "id": row["id"],
            "household_ref": row["household_ref"],
            "status": row["status"],
            "gn_division": row["gn_division"],
            "building_type": row["building_type"],
            "created_at": row["created_at"],
            "counts": store.counts(row["id"]),
        }
        for row in rows
    ]


@router.get("/inspections/{inspection_id}")
def inspection_detail(
    inspection_id: str, store: Store = Depends(get_store)
) -> dict[str, Any]:
    inspection = _require_inspection(store, inspection_id)
    clips = [
        {
            "id": clip["id"],
            "component": clip["component"],
            "media_kind": clip["media_kind"],
            "sha256": clip["sha256"],
            "metadata": json.loads(clip["metadata_json"]),
            "uploaded_at": clip["uploaded_at"],
            "frames": store.clip_frame_count(clip["id"]),
            "frame_ids": store.frame_ids_for_clip(int(clip["id"])),
        }
        for clip in store.active_clips(inspection_id)
    ]
    return {
        "inspection": inspection,
        "clips": clips,
        "observations": [_observation_view(row) for row in store.observations(inspection_id)],
        "rejected_observations": [
            {
                "id": row["id"],
                "component": row["component"],
                "reason": row["reason"],
                "observation": _payload(row),
            }
            for row in store.rejected(inspection_id)
        ],
        "assessment_input": store.get_assessment_input(inspection_id),
        "latest_assessment": store.latest_assessment(inspection_id),
        "notes": [_note_view(row) for row in store.notes(inspection_id)],
        "counts": store.counts(inspection_id),
    }


@router.get("/inspections/{inspection_id}/events")
def inspection_events(
    inspection_id: str, store: Store = Depends(get_store)
) -> list[dict[str, Any]]:
    _require_inspection(store, inspection_id)
    return store.events(inspection_id)


# --- capture -------------------------------------------------------------


@router.post("/inspections/{inspection_id}/clips", status_code=201)
def upload_clip(
    inspection_id: str,
    component: str = Form(...),
    file: UploadFile = File(...),
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
    data_dir: Path = Depends(get_data_dir),
) -> dict[str, Any]:
    _require_inspection(store, inspection_id)
    if component not in COMPONENTS:
        raise HTTPException(
            status_code=422,
            detail=f"component must be one of {list(COMPONENTS)}",
        )

    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type in IMAGE_TYPES:
        media_kind, suffix = "image", IMAGE_TYPES[content_type]
    elif content_type in VIDEO_TYPES:
        media_kind, suffix = "video", VIDEO_TYPES[content_type]
    else:
        raise HTTPException(
            status_code=415,
            detail=(
                f"unsupported upload type {content_type or '<missing>'}; expected one of "
                f"{sorted(IMAGE_TYPES) + sorted(VIDEO_TYPES)}"
            ),
        )

    data = file.file.read(max_upload_bytes() + 1)
    if len(data) > max_upload_bytes():
        raise HTTPException(
            status_code=413,
            detail={
                "code": "too_large",
                "message": f"file is larger than {max_upload_bytes() // (1024 * 1024)} MB",
            },
        )
    if not data:
        raise HTTPException(status_code=422, detail="uploaded file is empty")
    sha256 = hashlib.sha256(data).hexdigest()

    component_dir = data_dir / "media" / inspection_id / component
    component_dir.mkdir(parents=True, exist_ok=True)
    active = store.active_clips(inspection_id, component)
    retired: list[dict[str, Any]] = []

    if media_kind == "video":
        stored = component_dir / f"clip-{sha256[:12]}{suffix}"
        stored.write_bytes(data)
        retired = store.retire_clips([clip["id"] for clip in active])
        store.delete_retired_frames(inspection_id, component)
        frames = extract_frames(stored, component_dir, inspection_id, component)
        probed = probe_clip(stored)
        clip_id = store.add_clip(
            inspection_id=inspection_id,
            component=component,
            path=str(stored),
            sha256=sha256,
            metadata={
                "media_kind": "video",
                "frames": len(frames),
                "original_filename": file.filename,
                "duration_s": probed.duration_s,
                "creation_time": probed.creation_time,
            },
            media_kind="video",
        )
        for frame in frames:
            store.add_frame(
                frame_id=frame.frame_id,
                clip_id=clip_id,
                t_ms=frame.t_ms,
                path=frame.path,
                sha256=frame.sha256,
                phash=frame.phash,
            )
        action = "clip_replaced" if retired else "clip_uploaded"
        _event(
            store,
            inspection_id,
            reviewer,
            action,
            target=f"component:{component}",
            before=[{"id": clip["id"], "sha256": clip["sha256"]} for clip in retired] or None,
            after={
                "clip_id": clip_id,
                "component": component,
                "media_kind": "video",
                "sha256": sha256,
                "frames": len(frames),
            },
        )
        _set_status_if(store, inspection_id, ("draft",), "captured")
        refresh_integrity(store, inspection_id)
        return {
            "inspection_id": inspection_id,
            "component": component,
            "media_kind": "video",
            "clip_id": clip_id,
            "sha256": sha256,
            "frames": [frame.frame_id for frame in frames],
        }

    # Photos accumulate per component, unlike a video which replaces the previous clip.
    images = [clip for clip in active if clip["media_kind"] == "image"]
    if len(images) >= MAX_IMAGES_PER_COMPONENT:
        raise HTTPException(
            status_code=409,
            detail=(
                f"component {component!r} already has {MAX_IMAGES_PER_COMPONENT} photos; "
                "delete is not supported, upload a video to replace the component"
            ),
        )
    if len(images) != len(active):
        # A video was stored for this component; photos replace it.
        retired = store.retire_clips([clip["id"] for clip in active])
        store.delete_retired_frames(inspection_id, component)

    photos_dir = component_dir / "photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    idx = len(store.frames_for_component(inspection_id, component))
    stored = photos_dir / f"{idx:04d}-{sha256[:12]}{suffix}"
    stored.write_bytes(data)
    frame_id = f"{inspection_id}-{component}-{idx:04d}"
    with Image.open(stored) as image_handle:
        phash = str(imagehash.phash(image_handle))
    clip_id = store.add_clip(
        inspection_id=inspection_id,
        component=component,
        path=str(stored),
        sha256=sha256,
        metadata={
            "media_kind": "image",
            "idx": idx,
            "original_filename": file.filename,
            "capture_time": image_capture_time(stored),
        },
        media_kind="image",
    )
    store.add_frame(
        frame_id=frame_id,
        clip_id=clip_id,
        t_ms=0,
        path=str(stored),
        sha256=file_sha256(stored),
        phash=phash,
    )
    _event(
        store,
        inspection_id,
        reviewer,
        "image_added",
        target=f"frame:{frame_id}",
        before=[{"id": clip["id"], "sha256": clip["sha256"]} for clip in retired] or None,
        after={
            "clip_id": clip_id,
            "component": component,
            "media_kind": "image",
            "frame_id": frame_id,
            "sha256": sha256,
        },
    )
    _set_status_if(store, inspection_id, ("draft",), "captured")
    refresh_integrity(store, inspection_id)
    return {
        "inspection_id": inspection_id,
        "component": component,
        "media_kind": "image",
        "clip_id": clip_id,
        "sha256": sha256,
        "frames": [frame_id],
    }


def _failed_attempts(client: LLMClient) -> int:
    """Failed attempts in the client's last call (FallbackClient only; 0 otherwise)."""
    return len(getattr(client, "last_attempts", None) or [])


def _model_error_detail(exc: LLMError) -> dict[str, Any]:
    attempts = [
        {"model": a.model, "attempt": a.attempt, "error": a.error}
        for a in getattr(exc, "attempts", ())
    ]
    return {
        "code": "models_busy" if isinstance(exc, ModelChainError) else "model_error",
        "message": str(exc).splitlines()[0][:300],
        "attempts": attempts,
    }


@router.post("/inspections/{inspection_id}/components/{component}/extract")
def extract_component(
    inspection_id: str,
    component: str,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
    client: LLMClient = Depends(get_llm_client),
    data_dir: Path = Depends(get_data_dir),
) -> dict[str, Any]:
    _require_inspection(store, inspection_id)
    if component not in COMPONENTS:
        raise HTTPException(status_code=422, detail=f"component must be one of {list(COMPONENTS)}")
    rows = _require_frames(store, inspection_id, component)
    frames = _frames(rows)
    frames_by_id = {frame.frame_id: frame for frame in frames}

    chains = load_model_chains()
    extraction_chain = chains["extraction"]
    recheck_chain = chains["recheck"]
    # SPEC-009: the latest note is context for the model, never evidence.
    note_text = _note_text(store.latest_note(inspection_id, component))
    prompt_file = DEFAULT_EXTRACT_PROMPT
    prompt_text = render_extract_prompt(prompt_file, note_text)
    tracer = Tracer(
        inspection_id,
        directory=data_dir / "traces",
        prompt_file=prompt_file,
        prompt_text=prompt_text,
    )

    retries = 0
    try:
        run = run_extraction(
            frames,
            component,
            client,
            extraction_chain,
            tracer=tracer,
            prompt_file=prompt_file,
            note=note_text,
        )
    except LLMError as exc:
        raise HTTPException(status_code=503, detail=_model_error_detail(exc)) from exc
    retries += _failed_attempts(client)

    # SPEC-011: supersede only after a successful extraction, so a model outage
    # never leaves a component with its earlier pending findings hidden.
    superseded = store.pending_model_observations(inspection_id, component)
    superseded_ids = [row["id"] for row in superseded]
    store.supersede_observations(superseded_ids)

    models_used: list[str] = [run.model]
    stored: list[dict[str, Any]] = []
    for observation in run.observations:
        try:
            result = recheck(observation, frames_by_id, client, recheck_chain, tracer=tracer)
            # SPEC-010: store the model that actually answered, not the configured one.
            used = tracer.last_model or str(recheck_chain)
        except LLMError as exc:
            # SPEC-011: a failed re-check never drops the finding; it stays unverified.
            result = RecheckResult(
                supported="unclear", reason=f"re-check unavailable: {type(exc).__name__}"
            )
            used = run.model
        retries += _failed_attempts(client)
        if used not in models_used:
            models_used.append(used)
        status = "proposed" if result.supported == "yes" else "unverified"
        observation_id = store.add_observation(
            inspection_id=inspection_id,
            component=component,
            payload=observation.model_dump(mode="json"),
            source="model",
            review_status=status,
            recheck=result.model_dump(mode="json"),
            model=used,
            prompt_sha256=run.prompt_sha256,
        )
        stored.append({"id": observation_id, "review_status": status})

    for rejected in run.rejected:
        store.add_rejected(
            inspection_id=inspection_id,
            component=component,
            payload=rejected.observation.model_dump(mode="json"),
            reason=rejected.reason,
        )

    store.set_status(inspection_id, "extracted")
    refresh_integrity(store, inspection_id)
    _event(
        store,
        inspection_id,
        reviewer,
        "extraction_run",
        target=f"component:{component}",
        before={"superseded_observation_ids": superseded_ids},
        after={
            "component": component,
            "model": run.model,
            "models_used": models_used,
            "prompt_file": run.prompt_file,
            "prompt_sha256": run.prompt_sha256,
            "sent_frame_ids": run.sent_frame_ids,
            "stored": stored,
            "rejected": len(run.rejected),
            "officer_note_used": bool(note_text),
        },
    )
    return {
        "inspection_id": inspection_id,
        "component": component,
        "model": run.model,
        "models_used": models_used,
        "prompt_file": run.prompt_file,
        "prompt_sha256": run.prompt_sha256,
        "officer_note_used": bool(note_text),
        "sent_frame_ids": run.sent_frame_ids,
        "stored": stored,
        "rejected": [
            {"reason": row.reason, "observation": row.observation.model_dump(mode="json")}
            for row in run.rejected
        ],
        "superseded_observation_ids": superseded_ids,
        "not_observable": run.not_observable,
        "retries": retries,
    }


@router.get("/frames/{frame_id}")
def get_frame(
    frame_id: str,
    thumb: bool = Query(
        default=False,
        description="Downscaled JPEG (longest side 320 px); does not count as a view",
    ),
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
    data_dir: Path = Depends(get_data_dir),
) -> Response:
    """D9: thumbnails never log `frame_viewed`; only the full-size view does."""
    frame = store.frame(frame_id)
    if frame is None:
        raise HTTPException(status_code=404, detail=f"frame not found: {frame_id}")
    path = Path(frame["path"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"frame file missing: {frame_id}")
    if thumb:
        return Response(
            content=_thumbnail(data_dir, str(frame["sha256"]), path), media_type="image/jpeg"
        )
    inspection_id = store.clip_inspection_id(int(frame["clip_id"])) or ""
    _event(
        store,
        inspection_id,
        reviewer,
        "frame_viewed",
        target=frame_id,
        after={"frame_id": frame_id, "t_ms": frame["t_ms"]},
    )
    media_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return FileResponse(path, media_type=media_type)


# --- officer review ------------------------------------------------------


# --- officer notes (SPEC-009) ---------------------------------------------


@router.post("/inspections/{inspection_id}/components/{component}/notes", status_code=201)
def add_note(
    inspection_id: str,
    component: str,
    kind: Literal["typed", "voice"] = Form(...),
    text: str | None = Form(default=None),
    lang: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
    client: LLMClient | None = Depends(get_optional_llm_client),
    data_dir: Path = Depends(get_data_dir),
) -> dict[str, Any]:
    """A typed note, or a recorded (<= 60 s) voice note summarised by Gemini.

    A note is context, never evidence: extraction still requires cited frames.
    Every save inserts a row, so edits keep the earlier note in the audit trail.
    """
    _require_inspection(store, inspection_id)
    if component not in COMPONENTS:
        raise HTTPException(status_code=422, detail=f"component must be one of {list(COMPONENTS)}")

    if kind == "typed":
        cleaned = (text or "").strip()
        if not cleaned:
            raise HTTPException(status_code=422, detail="a typed note needs text")
        if len(cleaned) > 2000:
            raise HTTPException(status_code=422, detail="a typed note is limited to 2000 characters")
        note_id = store.add_note(
            inspection_id=inspection_id,
            component=component,
            kind="typed",
            text=cleaned,
            lang=(lang or None),
            created_by=reviewer,
        )
        _event(
            store,
            inspection_id,
            reviewer,
            "note_added",
            target=f"note:{note_id}",
            after={"note_id": note_id, "component": component, "kind": "typed"},
        )
        return {"note": _note_view(store.note(note_id)), "processed": True}

    if file is None:
        raise HTTPException(status_code=422, detail="a voice note needs an audio file")
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in AUDIO_TYPES:
        raise HTTPException(
            status_code=415,
            detail=(
                f"unsupported audio type {content_type or '<missing>'}; "
                f"expected one of {sorted(AUDIO_TYPES)}"
            ),
        )
    data = file.file.read()
    if not data:
        raise HTTPException(status_code=422, detail="uploaded audio is empty")
    sha256 = hashlib.sha256(data).hexdigest()

    audio_dir = data_dir / "media" / inspection_id / component / "notes"
    audio_dir.mkdir(parents=True, exist_ok=True)
    stored = audio_dir / f"{sha256[:12]}{AUDIO_TYPES[content_type]}"
    stored.write_bytes(data)

    try:
        duration = probe_clip(stored).duration_s
    except Exception as exc:  # noqa: BLE001 - a bad audio file is a 422, not a 500
        stored.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"the audio could not be read: {exc}") from exc
    if duration is None:
        stored.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="the audio duration could not be read")
    if float(duration) > MAX_NOTE_SECONDS:
        stored.unlink(missing_ok=True)
        raise HTTPException(
            status_code=422,
            detail=(
                f"voice notes are limited to {MAX_NOTE_SECONDS} seconds "
                f"(this one is {float(duration):.0f} s)"
            ),
        )

    summary: dict[str, Any]
    processed = False
    if client is None:
        summary = {
            "intelligible": False,
            "english_summary": "",
            "key_terms": [],
            "error": "no model client is configured",
        }
    else:
        model = load_model_chains()["voice"]
        prompt_text = load_prompt("voice_v2.md")
        tracer = Tracer(
            inspection_id,
            directory=data_dir / "traces",
            prompt_file=VOICE_PROMPT_FILE,
            prompt_text=prompt_text,
        )
        try:
            result = tracer.call(
                client,
                [TextPart(prompt_text), FilePart(data, content_type)],
                VoiceNoteResult,
                model,
                input_file_sha256=sha256,
            )
            summary = result.model_dump(mode="json")  # type: ignore[attr-defined]
            processed = bool(summary.get("intelligible"))
        except Exception as exc:  # noqa: BLE001 - a failed note must never block
            summary = {
                "intelligible": False,
                "english_summary": "",
                "key_terms": [],
                "error": f"{type(exc).__name__}: {exc}",
            }

    note_id = store.add_note(
        inspection_id=inspection_id,
        component=component,
        kind="voice",
        lang=(lang or None),
        audio_path=str(stored),
        audio_sha256=sha256,
        summary=summary,
        created_by=reviewer,
    )
    _event(
        store,
        inspection_id,
        reviewer,
        "note_added",
        target=f"note:{note_id}",
        after={
            "note_id": note_id,
            "component": component,
            "kind": "voice",
            "audio_sha256": sha256,
            "duration_s": round(float(duration), 1),
            "intelligible": bool(summary.get("intelligible")),
        },
    )
    return {"note": _note_view(store.note(note_id)), "processed": processed}


@router.get("/notes/{note_id}/audio")
def note_audio(
    note_id: int,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
) -> FileResponse:
    """The recorded audio for a voice note; never included in the report."""
    row = store.note(note_id)
    if row is None or not row["audio_path"]:
        raise HTTPException(status_code=404, detail=f"no audio for note {note_id}")
    path = Path(str(row["audio_path"]))
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"audio file missing for note {note_id}")
    return FileResponse(path)


@router.patch("/observations/{observation_id}")
def review_observation(
    observation_id: int,
    body: ReviewAction,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
) -> dict[str, Any]:
    row = store.observation(observation_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"observation not found: {observation_id}")
    if row["review_status"] == "rejected":
        raise HTTPException(
            status_code=409,
            detail="this observation was rejected; rejected observations are never changed or deleted",
        )

    inspection_id = row["inspection_id"]
    component = row["component"]
    payload = _payload(row)
    before = {"review_status": row["review_status"], "observation": payload}

    if body.action == "accept":
        _check_views(store, inspection_id, reviewer, payload["frame_ids"])
        new_status = "accepted"
    elif body.action == "edit":
        reason = (body.reason or "").strip()
        if not reason:
            raise HTTPException(status_code=422, detail="reason is required for an edit")
        if not body.edits:
            raise HTTPException(status_code=422, detail="edits are required for an edit")
        merged = {**payload, **body.edits}
        try:
            observation = Observation.model_validate(merged)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=json.loads(exc.json())) from exc
        if observation.component != component:
            raise HTTPException(
                status_code=422,
                detail="an edit cannot move an observation to another component",
            )
        _, rejected = validate_frame_ids(
            [observation], _component_frames(store, inspection_id, component)
        )
        if rejected:
            raise HTTPException(status_code=422, detail=rejected[0].reason)
        _check_views(store, inspection_id, reviewer, observation.frame_ids)
        payload = observation.model_dump(mode="json")
        new_status = "edited"
    else:
        reason = (body.reason or "").strip()
        if not reason:
            raise HTTPException(status_code=422, detail="reason is required for a reject")
        new_status = "rejected"

    store.update_observation(
        observation_id,
        payload=payload,
        review_status=new_status,
        reason=(body.reason or "").strip() or None,
        reviewer=reviewer,
    )
    _set_status_if(store, inspection_id, ("draft", "captured", "extracted"), "in_review")
    event_action = {
        "accept": "observation_accepted",
        "edit": "observation_edited",
        "reject": "observation_rejected",
    }[body.action]
    _event(
        store,
        inspection_id,
        reviewer,
        event_action,
        target=f"observation:{observation_id}",
        before=before,
        after={
            "review_status": new_status,
            "observation": payload,
            "reason": (body.reason or "").strip() or None,
        },
    )
    updated = store.observation(observation_id)
    return _observation_view(updated)  # type: ignore[arg-type]


@router.post("/inspections/{inspection_id}/observations", status_code=201)
def add_officer_observation(
    inspection_id: str,
    body: Observation,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
) -> dict[str, Any]:
    _require_inspection(store, inspection_id)
    sent_ids = _component_frames(store, inspection_id, body.component)
    valid, rejected = validate_frame_ids([body], sent_ids)
    if rejected or not valid:
        detail = rejected[0].reason if rejected else "frame_ids do not belong to this component"
        raise HTTPException(status_code=422, detail=detail)

    payload = body.model_dump(mode="json")
    observation_id = store.add_observation(
        inspection_id=inspection_id,
        component=body.component,
        payload=payload,
        source="officer",
        review_status="officer_added",
        reviewer=reviewer,
    )
    _set_status_if(store, inspection_id, ("draft", "captured", "extracted"), "in_review")
    _event(
        store,
        inspection_id,
        reviewer,
        "observation_added",
        target=f"observation:{observation_id}",
        after={"review_status": "officer_added", "observation": payload},
    )
    updated = store.observation(observation_id)
    return _observation_view(updated)  # type: ignore[arg-type]


# --- evidence report -------------------------------------------------------


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lang: Literal["si", "en", "ta"]


@router.post("/inspections/{inspection_id}/reports", status_code=201)
def create_report(
    inspection_id: str,
    body: ReportCreate,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
    client: LLMClient | None = Depends(get_optional_llm_client),
    data_dir: Path = Depends(get_data_dir),
) -> dict[str, Any]:
    """Render and store one immutable report version; 409 until the review is done."""
    _require_inspection(store, inspection_id)
    observations = store.observations(inspection_id)
    pending = [
        {"id": row["id"], "review_status": row["review_status"]}
        for row in observations
        if row["review_status"] in PENDING_REVIEW_STATUSES
    ]
    if pending:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "every observation must be reviewed before a report",
                "pending": pending,
            },
        )
    assessment = store.latest_assessment(inspection_id)
    if assessment is None:
        raise HTTPException(
            status_code=409,
            detail="no assessment snapshot yet; run POST /inspections/{id}/assess first",
        )

    ruleset = load_ruleset()
    frames: dict[str, dict[str, Any]] = {}
    for row in observations:
        if row["review_status"] not in FINDING_STATUSES:
            continue
        for frame_id in _payload(row).get("frame_ids", []):
            if frame_id in frames:
                continue
            frame = store.frame(frame_id)
            if frame is not None:
                frames[frame_id] = frame

    translator = None
    target = target_for(body.lang)
    if target is not None and client is not None:
        model = load_model_chains()["translation"]
        tracer = Tracer(
            inspection_id,
            directory=data_dir / "traces",
            prompt_file=target[0],
        )

        def translator(descriptions: list[str]) -> tuple[dict[str, str] | None, str | None]:
            return translate_descriptions(
                descriptions,
                client=client,
                model=model,
                tracer=tracer,
                lang=body.lang,
            )

    version = store.next_report_version(inspection_id)
    report_ref = f"{inspection_id}-R{version:02d}"
    canonical = build_report(
        report_ref=report_ref,
        version=version,
        lang=body.lang,
        generated_at=datetime.now(COLOMBO),
        inspection=store.get_inspection(inspection_id),  # type: ignore[arg-type]
        observations=observations,
        rejected=store.rejected(inspection_id),
        assessment=assessment,
        assessment_input=store.get_assessment_input(inspection_id),
        frames=frames,
        ruleset=ruleset,
        translator=translator,
        integrity_flags=store.integrity_flags(inspection_id),
        notes=store.latest_notes(inspection_id),
    )
    html, html_sha256 = finalize_html(canonical)
    report_id = store.add_report(
        inspection_id=inspection_id,
        report_ref=report_ref,
        version=version,
        lang=body.lang,
        assessment_id=int(assessment["id"]),
        html=html,
        html_sha256=html_sha256,
        created_by=reviewer,
    )
    stored = store.report(report_id)
    _event(
        store,
        inspection_id,
        reviewer,
        "report_generated",
        target=f"report:{report_id}",
        after={
            "report_id": report_id,
            "report_ref": report_ref,
            "version": version,
            "lang": body.lang,
            "assessment_id": int(assessment["id"]),
            "html_sha256": html_sha256,
        },
    )
    assert stored is not None
    return {
        "id": report_id,
        "report_ref": report_ref,
        "version": version,
        "lang": body.lang,
        "assessment_id": int(assessment["id"]),
        "html_sha256": html_sha256,
        "created_by": reviewer,
        "created_at": stored["created_at"],
    }


@router.get("/inspections/{inspection_id}/reports")
def list_reports(
    inspection_id: str, store: Store = Depends(get_store)
) -> list[dict[str, Any]]:
    _require_inspection(store, inspection_id)
    return store.reports(inspection_id)


@router.get("/reports/{report_id}")
def report_html(report_id: int, store: Store = Depends(get_store)) -> HTMLResponse:
    """The stored HTML, exactly as stored; no reviewer header (a printable link)."""
    report = store.report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"report not found: {report_id}")
    return HTMLResponse(content=str(report["html"]), media_type="text/html; charset=utf-8")


# --- assessment ----------------------------------------------------------


@router.put("/inspections/{inspection_id}/assessment-input")
def put_assessment_input(
    inspection_id: str,
    body: AssessmentInput,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
) -> dict[str, Any]:
    inspection = _require_inspection(store, inspection_id)
    if body.building_type != inspection["building_type"]:
        raise HTTPException(
            status_code=422,
            detail=(
                f"building_type {body.building_type!r} does not match the inspection's "
                f"{inspection['building_type']!r}"
            ),
        )
    before = store.get_assessment_input(inspection_id)
    payload = body.model_dump(mode="json")
    store.set_assessment_input(inspection_id, payload, reviewer)
    _event(
        store,
        inspection_id,
        reviewer,
        "assessment_input_updated",
        target=f"inspection:{inspection_id}",
        before=before["payload"] if before else None,
        after=payload,
    )
    return {"inspection_id": inspection_id, "payload": payload}


@router.post("/inspections/{inspection_id}/assess")
def assess(
    inspection_id: str,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
) -> dict[str, Any]:
    _require_inspection(store, inspection_id)
    observations = store.observations(inspection_id)
    pending = [
        {"id": row["id"], "review_status": row["review_status"]}
        for row in observations
        if row["review_status"] in PENDING_REVIEW_STATUSES
    ]
    if pending:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "every observation must be reviewed before assessing",
                "pending": pending,
            },
        )

    stored_input = store.get_assessment_input(inspection_id)
    if stored_input is None:
        raise HTTPException(
            status_code=409,
            detail="no assessment input stored; PUT /inspections/{id}/assessment-input first",
        )

    ruleset = load_ruleset()
    result = evaluate(ruleset, AssessmentInput.model_validate(stored_input["payload"]))
    result_json = result.model_dump(mode="json")
    assessment_id = store.add_assessment(
        inspection_id=inspection_id,
        result=result_json,
        ruleset_id=ruleset.ruleset_id,
        created_by=reviewer,
    )
    store.set_status(inspection_id, "assessed")
    _event(
        store,
        inspection_id,
        reviewer,
        "assessment_created",
        target=f"assessment:{assessment_id}",
        after={
            "assessment_id": assessment_id,
            "ruleset_id": ruleset.ruleset_id,
            "status": result_json["status"],
        },
    )
    return {"assessment_id": assessment_id, "result": result_json}


# --- integrity checks -----------------------------------------------------


class FlagAcknowledgement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("reason is required to acknowledge an integrity flag")
        return cleaned


@router.get("/inspections/{inspection_id}/integrity")
def inspection_integrity(
    inspection_id: str, store: Store = Depends(get_store)
) -> dict[str, Any]:
    """Stored flags for an inspection; the UI and report read these."""
    _require_inspection(store, inspection_id)
    return {
        "inspection_id": inspection_id,
        "flags": [_flag_view(row) for row in store.integrity_flags(inspection_id)],
    }


@router.post("/inspections/{inspection_id}/integrity")
def rerun_integrity(
    inspection_id: str,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
) -> dict[str, Any]:
    """Re-run every check: open flags are replaced, acknowledged ones are kept."""
    _require_inspection(store, inspection_id)
    rows = refresh_integrity(store, inspection_id)
    _event(
        store,
        inspection_id,
        reviewer,
        "integrity_checks_run",
        target=f"inspection:{inspection_id}",
        after={"flags": len(rows)},
    )
    return {"inspection_id": inspection_id, "flags": [_flag_view(row) for row in rows]}


@router.patch("/integrity-flags/{flag_id}")
def acknowledge_integrity_flag(
    flag_id: int,
    body: FlagAcknowledgement,
    reviewer: str = Depends(require_reviewer),
    store: Store = Depends(get_store),
) -> dict[str, Any]:
    """Acknowledge a flag with a reason. This never changes any other state."""
    row = store.integrity_flag(flag_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"integrity flag not found: {flag_id}")
    if row["status"] == "acknowledged":
        raise HTTPException(status_code=409, detail="integrity flag already acknowledged")
    reason = body.reason.strip()
    store.acknowledge_integrity_flag(flag_id, reviewer=reviewer, reason=reason)
    _event(
        store,
        row["inspection_id"],
        reviewer,
        "integrity_flag_acknowledged",
        target=f"integrity_flag:{flag_id}",
        before={"status": row["status"]},
        after={"status": "acknowledged", "ack_by": reviewer, "ack_reason": reason},
    )
    updated = store.integrity_flag(flag_id)
    return _flag_view(updated)  # type: ignore[arg-type]
