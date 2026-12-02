"""Frame-ID grounding: pure validation plus the independent re-check call."""

from __future__ import annotations

import re
from typing import Iterable, Mapping, Sequence

from . import load_prompt
from .frames import format_timestamp
from .llm import FilePart, LLMClient, Part, TextPart
from .schemas import COMPONENTS, Observation, RecheckResult, RejectedObservation
from .trace import Tracer

FRAME_ID_RE = re.compile(
    r"^(?P<inspection>.+)-(?P<component>" + "|".join(COMPONENTS) + r")-(?P<idx>\d{4})$"
)

# Validation reasons (stable strings; tests and reports quote them).
EMPTY_FRAME_IDS = "empty_frame_ids"
UNKNOWN_FRAME_ID = "unknown_frame_id"
FRAME_ID_NOT_SENT = "frame_id_not_sent"
COMPONENT_MISMATCH = "component_mismatch"

RECHECK_PROMPT_FILE = "prompts/recheck_v1.md"


def parse_frame_id(frame_id: str) -> tuple[str, str, int] | None:
    """Return (inspection, component, idx) or None if the ID is not a frame ID."""
    match = FRAME_ID_RE.match(frame_id)
    if match is None:
        return None
    return match["inspection"], match["component"], int(match["idx"])


def _reject_reason(observation: Observation, sent_ids: set[str]) -> str | None:
    if not observation.frame_ids:
        return EMPTY_FRAME_IDS
    for frame_id in observation.frame_ids:
        parsed = parse_frame_id(frame_id)
        if parsed is None:
            return f"{UNKNOWN_FRAME_ID}: {frame_id}"
        if frame_id not in sent_ids:
            return f"{FRAME_ID_NOT_SENT}: {frame_id}"
        if parsed[1] != observation.component:
            return f"{COMPONENT_MISMATCH}: {frame_id} is {parsed[1]}, claim is {observation.component}"
    return None


def validate_frame_ids(
    observations: Iterable[Observation], sent_ids: Sequence[str]
) -> tuple[list[Observation], list[RejectedObservation]]:
    """Split observations into grounded and rejected; rejected ones are never valid.

    Rejects: no frame_ids, IDs that are not frame IDs, IDs outside the sent set,
    and IDs whose component disagrees with the observation's component.
    """
    sent = set(sent_ids)
    valid: list[Observation] = []
    rejected: list[RejectedObservation] = []
    for observation in observations:
        reason = _reject_reason(observation, sent)
        if reason is None:
            valid.append(observation)
        else:
            rejected.append(RejectedObservation(observation=observation, reason=reason))
    return valid, rejected


def recheck(
    observation: Observation,
    frames_by_id: Mapping[str, object],
    client: LLMClient,
    model: str,
    *,
    tracer: Tracer | None = None,
) -> RecheckResult:
    """Ask a second, independent call whether the cited frames support the claim.

    Only the cited frames are sent. A missing cited frame is an error: the claim
    must never be re-checked against different evidence.
    """
    missing = [frame_id for frame_id in observation.frame_ids if frame_id not in frames_by_id]
    if missing:
        raise ValueError(f"cited frames not available for re-check: {', '.join(missing)}")

    prompt_text = load_prompt("recheck_v1.md")
    claim = (
        f"component={observation.component}\n"
        f"indicator_code={observation.indicator_code}\n"
        f"description_en={observation.description_en}\n"
        f"visibility={observation.visibility}"
    )
    parts: list[Part] = []
    for frame_id in observation.frame_ids:
        frame = frames_by_id[frame_id]
        frame_path = getattr(frame, "path", None)
        t_ms = int(getattr(frame, "t_ms", 0))
        parts.append(TextPart(f"FRAME {frame_id} t={format_timestamp(t_ms)}"))
        with open(frame_path, "rb") as handle:
            parts.append(FilePart(data=handle.read(), mime_type="image/jpeg"))
    parts.append(TextPart(f"{prompt_text}\n\n{claim}"))

    if tracer is None:
        tracer = Tracer(
            inspection_id="recheck",
            prompt_file=RECHECK_PROMPT_FILE,
            prompt_text=f"{prompt_text}\n\n{claim}",
        )
    parsed = tracer.call(
        client,
        parts,
        RecheckResult,
        model,
        input_frame_ids=list(observation.frame_ids),
        prompt_text=f"{prompt_text}\n\n{claim}",
    )
    return parsed  # type: ignore[return-value]
