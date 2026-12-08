"""Build the extraction request, call the model, validate the claimed frame IDs."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from pydantic import BaseModel, Field

from . import SaakshiError, load_prompt
from .frames import Frame, format_timestamp
from .grounding import FRAME_ID_NOT_SENT, parse_frame_id, validate_frame_ids
from .llm import FilePart, LLMClient, Part, TextPart
from .schemas import (
    COMPONENTS,
    ExtractionResponse,
    Observation,
    RejectedObservation,
)
from .trace import Tracer, sha256_text

EXTRACT_PROMPT_FILE = "prompts/extract_v1.md"
EXTRACT_PROMPT_V2 = "prompts/extract_v2.md"
EXTRACT_PROMPT_V3 = "prompts/extract_v3.md"
EXTRACT_PROMPT_V4 = "prompts/extract_v4.md"
# Prompt versions the API/eval can ask for (SPEC-010: v3 separates structural
# damage from finish, damp and other non-indicator damage).
EXTRACT_PROMPTS: dict[str, str] = {
    "extract_v1": EXTRACT_PROMPT_FILE,
    "extract_v2": EXTRACT_PROMPT_V2,
    "extract_v3": EXTRACT_PROMPT_V3,
    "extract_v4": EXTRACT_PROMPT_V4,
}
# Which version the app (and the eval, unless --prompt says otherwise) uses.
PROMPT_CONFIG_PATH = "config/eval.yaml"
PROMPT_CONFIG_KEY = "prompt"
NOTE_PROMPTS: tuple[str, ...] = (EXTRACT_PROMPT_V2, EXTRACT_PROMPT_V3, EXTRACT_PROMPT_V4)
DEFAULT_MAX_FRAMES = 60
OFFICER_NOTE_DELIMITER_START = "<<< OFFICER NOTE (context, not evidence)"
OFFICER_NOTE_DELIMITER_END = "END OFFICER NOTE >>>"


class ExtractionRun(BaseModel):
    """Everything the spike needs to score one component clip."""

    inspection_id: str
    component: str
    model: str
    prompt_file: str = EXTRACT_PROMPT_FILE
    prompt_sha256: str
    sent_frame_ids: list[str]
    observations: list[Observation] = Field(default_factory=list)
    rejected: list[RejectedObservation] = Field(default_factory=list)
    not_observable: list[str] = Field(default_factory=list)
    notes: str = ""


def select_frames(frames: Sequence[Frame], max_frames: int = DEFAULT_MAX_FRAMES) -> list[Frame]:
    """Uniformly subsample, always keeping the first and last frame."""
    if max_frames < 1:
        raise SaakshiError(f"max_frames must be >= 1, got {max_frames}")
    if len(frames) <= max_frames:
        return list(frames)
    if max_frames == 1:
        return [frames[0]]
    step = (len(frames) - 1) / (max_frames - 1)
    indices = [round(i * step) for i in range(max_frames)]
    ordered = list(dict.fromkeys(indices))
    ordered[0] = 0
    ordered[-1] = len(frames) - 1
    return [frames[index] for index in ordered]


def inspection_id_from_frames(frames: Sequence[Frame], component: str) -> str:
    """Recover the inspection ID from a frame ID of this component."""
    suffix = f"-{component}-"
    for frame in frames:
        if suffix in frame.frame_id and parse_frame_id(frame.frame_id) is not None:
            return frame.frame_id.rsplit(suffix, 1)[0]
    return "unknown-inspection"


def prompt_file_for(name: str) -> str:
    """Resolve `extract_v1`/`extract_v2`/`extract_v3` (or a prompt path) to a file."""
    if name in EXTRACT_PROMPTS:
        return EXTRACT_PROMPTS[name]
    if name.startswith("prompts/") and name.endswith(".md"):
        return name
    raise SaakshiError(
        f"unknown extraction prompt {name!r}; choose one of {sorted(EXTRACT_PROMPTS)}"
    )


def default_extract_prompt() -> str:
    """The configured default prompt file (config/eval.yaml `prompt`)."""
    from . import load_yaml

    data = load_yaml(PROMPT_CONFIG_PATH)
    value = data.get(PROMPT_CONFIG_KEY)
    if not isinstance(value, str) or not value.strip():
        raise SaakshiError(
            f"{PROMPT_CONFIG_PATH} is missing the extraction prompt ({PROMPT_CONFIG_KEY})"
        )
    return prompt_file_for(value.strip())


DEFAULT_EXTRACT_PROMPT = default_extract_prompt()


def officer_note_block(note: str | None) -> str:
    """A clearly delimited context block; empty when there is no note."""
    text = (note or "").strip()
    if not text:
        return ""
    return (
        f"\n\n{OFFICER_NOTE_DELIMITER_START}\n{text}\n{OFFICER_NOTE_DELIMITER_END}"
    )


def render_extract_prompt(
    prompt_file: str | None = None, note: str | None = None
) -> str:
    """Prompt text plus every allowed code, taken from the two config YAMLs."""
    from .schemas import allowed_indicator_codes, non_indicator_codes

    codes = "\n".join(f"- {code}" for code in allowed_indicator_codes())
    extra = "\n".join(f"- {code}" for code in non_indicator_codes())
    text = load_prompt(Path(prompt_file or DEFAULT_EXTRACT_PROMPT).name)
    return (
        f"{text}{officer_note_block(note)}\n\n"
        f"Allowed indicator codes:\n{codes}\n\n"
        f"Non-indicator codes (recorded as evidence, not NBRO indicators):\n{extra}"
    )


def build_parts(frames: Sequence[Frame], prompt_text: str) -> list[Part]:
    """Each frame: text label with its ID, then the image. Prompt last."""
    parts: list[Part] = []
    for frame in frames:
        parts.append(TextPart(f"FRAME {frame.frame_id} t={format_timestamp(frame.t_ms)}"))
        with open(frame.path, "rb") as handle:
            parts.append(FilePart(data=handle.read(), mime_type="image/jpeg"))
    parts.append(TextPart(prompt_text))
    return parts


def run_extraction(
    frames: Sequence[Frame],
    component: str,
    client: LLMClient,
    model: str,
    max_frames: int = DEFAULT_MAX_FRAMES,
    tracer: Tracer | None = None,
    trace_dir: str | Path = Path("traces"),
    prompt_file: str | None = None,
    note: str | None = None,
) -> ExtractionRun:
    """Extract observations, reject ungrounded ones, record what was sent."""
    prompt_file = prompt_file or DEFAULT_EXTRACT_PROMPT
    if component not in COMPONENTS:
        raise SaakshiError(f"invalid component {component!r}")
    if not frames:
        raise SaakshiError("no frames to send")

    selected = select_frames(frames, max_frames)
    sent_ids = [frame.frame_id for frame in selected]
    prompt_text = render_extract_prompt(prompt_file, note)

    if tracer is None:
        tracer = Tracer(
            inspection_id=inspection_id_from_frames(selected, component),
            directory=trace_dir,
            prompt_file=prompt_file,
            prompt_text=prompt_text,
        )

    parsed = tracer.call(
        client,
        build_parts(selected, prompt_text),
        ExtractionResponse,
        model,
        input_frame_ids=sent_ids,
    )

    valid, rejected = validate_frame_ids(parsed.observations, sent_ids)  # type: ignore[attr-defined]
    kept: list[Observation] = []
    for observation in valid:
        if observation.component != component:
            rejected.append(
                RejectedObservation(
                    observation=observation,
                    reason=f"component_mismatch: claim is {observation.component}, clip is {component}",
                )
            )
        else:
            kept.append(observation)

    return ExtractionRun(
        inspection_id=tracer.inspection_id,
        component=component,
        # SPEC-010: the model that actually answered, after any fallback.
        model=tracer.last_model or str(model),
        prompt_file=prompt_file,
        prompt_sha256=sha256_text(prompt_text),
        sent_frame_ids=sent_ids,
        observations=kept,
        rejected=rejected,
        not_observable=parsed.not_observable,  # type: ignore[attr-defined]
        notes=parsed.notes,  # type: ignore[attr-defined]
    )
