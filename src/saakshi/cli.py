"""Command line entry point: python -m saakshi.cli <command> ..."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from . import SaakshiError, load_prompt
from .extract import EXTRACT_PROMPT_FILE, ExtractionRun, run_extraction
from .frames import Frame, extract_frames, file_sha256
from .grounding import RECHECK_PROMPT_FILE, recheck
from .llm import (
    FallbackClient,
    FilePart,
    GeminiClient,
    TextPart,
    load_model_chains,
    mime_for,
    resolve_model_chain,
)
from .rules import AssessmentInput, evaluate, load_ruleset
from .schemas import COMPONENTS, VoiceResult, VideoTimestampsResponse
from .trace import Tracer

RUNS_DIR = Path("runs")
TRACES_DIR = Path("traces")
MAX_INLINE_VIDEO_BYTES = 15 * 1024 * 1024


def _write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _component_dir(inspection_id: str, component: str) -> Path:
    return RUNS_DIR / inspection_id / component


def _client() -> FallbackClient:
    """The real client with the config's retry/fallback chains (SPEC-010)."""
    return FallbackClient(GeminiClient(), load_model_chains())


def _read_json(path: Path) -> Any:
    if not path.is_file():
        raise SaakshiError(f"missing {path}; run the earlier command first")
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_frames(args: argparse.Namespace) -> int:
    out_dir = _component_dir(args.inspection, args.component)
    frames = extract_frames(args.clip, out_dir, args.inspection, args.component, args.fps)
    index = out_dir / "frames_index.json"
    print(f"{len(frames)} frames -> {index}")
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    client = _client()
    model = resolve_model_chain(args.model, "extraction", client.chains)
    out_dir = _component_dir(args.inspection, args.component)
    frames = extract_frames(args.clip, out_dir, args.inspection, args.component, args.fps)
    run = run_extraction(frames, args.component, client, model)
    path = _write_json(out_dir / "extraction.json", run.model_dump(mode="json"))
    print(
        f"{len(run.observations)} grounded / {len(run.rejected)} rejected observations, "
        f"{len(run.sent_frame_ids)} of {len(frames)} frames sent, "
        f"model={run.model} (requested {model}) -> {path}"
    )
    return 0


def cmd_recheck(args: argparse.Namespace) -> int:
    out_dir = _component_dir(args.inspection, args.component)
    run = ExtractionRun.model_validate(_read_json(out_dir / "extraction.json"))
    index = _read_json(out_dir / "frames_index.json")
    frames = [Frame(**item) for item in index["frames"]]
    frames_by_id = {frame.frame_id: frame for frame in frames}

    client = _client()
    model = resolve_model_chain(args.model, "recheck", client.chains)
    tracer = Tracer(args.inspection, TRACES_DIR, RECHECK_PROMPT_FILE)
    results: list[dict[str, Any]] = []
    models_used: list[str] = []
    for observation in run.observations:
        result = recheck(observation, frames_by_id, client, model, tracer=tracer)
        used = tracer.last_model or str(model)
        if used not in models_used:
            models_used.append(used)
        results.append(
            {
                "observation": observation.model_dump(mode="json"),
                "recheck": result.model_dump(mode="json"),
                "model": used,
            }
        )
    path = _write_json(
        out_dir / "recheck.json",
        {
            "inspection_id": args.inspection,
            "component": args.component,
            "model": str(model),
            "models_used": models_used,
            "results": results,
        },
    )
    counts = {"yes": 0, "no": 0, "unclear": 0}
    for item in results:
        counts[item["recheck"]["supported"]] += 1
    print(
        f"rechecked {len(results)} observations: yes={counts['yes']} "
        f"no={counts['no']} unclear={counts['unclear']} -> {path}"
    )
    return 0


def cmd_voice(args: argparse.Namespace) -> int:
    audio = Path(args.audio)
    if not audio.is_file():
        raise SaakshiError(f"audio not found: {audio}")
    prompt_text = load_prompt("voice_v1.md") + (
        f"\n\nExpected language: {args.lang} (si = Sinhala, ta = Tamil)."
    )
    tracer = Tracer(args.inspection, TRACES_DIR, "prompts/voice_v1.md", prompt_text)
    client = _client()
    parts = [TextPart(prompt_text), FilePart(audio.read_bytes(), mime_for(audio))]
    result = tracer.call(
        client,
        parts,
        VoiceResult,
        resolve_model_chain(None, "voice", client.chains),
        input_file_sha256=file_sha256(audio),
    )
    path = _write_json(RUNS_DIR / args.inspection / "voice.json", result.model_dump(mode="json"))
    print(
        f"language={result.language_detected} intelligible={result.intelligible} "  # type: ignore[attr-defined]
        f"terms={len(result.key_terms)} -> {path}"  # type: ignore[attr-defined]
    )
    print(f"summary: {result.english_summary}")  # type: ignore[attr-defined]
    return 0


def cmd_video_timestamps(args: argparse.Namespace) -> int:
    clip = Path(args.clip)
    if not clip.is_file():
        raise SaakshiError(f"clip not found: {clip}")
    size = clip.stat().st_size
    if size > MAX_INLINE_VIDEO_BYTES:
        raise SaakshiError(
            f"clip is {size / 1024 / 1024:.1f} MB; inline video is limited to "
            f"{MAX_INLINE_VIDEO_BYTES // 1024 // 1024} MB. Use a shorter clip."
        )
    prompt_text = load_prompt("video_timestamps_v1.md")
    tracer = Tracer(args.inspection, TRACES_DIR, "prompts/video_timestamps_v1.md", prompt_text)
    client = _client()
    parts = [TextPart(prompt_text), FilePart(clip.read_bytes(), mime_for(clip))]
    result = tracer.call(
        client,
        parts,
        VideoTimestampsResponse,
        resolve_model_chain(None, "extraction", client.chains),
        input_file_sha256=file_sha256(clip),
    )
    path = _write_json(
        RUNS_DIR / args.inspection / "video_timestamps.json",
        result.model_dump(mode="json"),
    )
    print(f"{len(result.items)} timestamped items -> {path}")  # type: ignore[attr-defined]
    return 0


def cmd_rules(args: argparse.Namespace) -> int:
    ruleset = load_ruleset(args.ruleset)
    rules_input = Path(args.input)
    if not rules_input.is_file():
        raise SaakshiError(f"assessment input not found: {rules_input}")
    payload = json.loads(rules_input.read_text(encoding="utf-8"))
    assessment = AssessmentInput.model_validate(payload)
    result = evaluate(ruleset, assessment)
    text = json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False)
    try:  # explanations use "→"; a cp1252 console cannot print that
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    print(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="saakshi",
        description="Spike harness: ffmpeg frames -> Gemini -> frame-ID grounded observations.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    frames = sub.add_parser("frames", help="extract frames and write frames_index.json")
    frames.add_argument("--clip", required=True, help="path to the component clip")
    frames.add_argument("--inspection", required=True, help="inspection ID (pseudonymous)")
    frames.add_argument("--component", required=True, choices=COMPONENTS)
    frames.add_argument("--fps", type=float, default=2.0)
    frames.set_defaults(func=cmd_frames)

    extract = sub.add_parser("extract", help="frames + extraction + frame-ID validation")
    extract.add_argument("--clip", required=True)
    extract.add_argument("--inspection", required=True)
    extract.add_argument("--component", required=True, choices=COMPONENTS)
    extract.add_argument("--fps", type=float, default=2.0)
    extract.add_argument("--model", default=None, help="override config/models.yaml extraction")
    extract.set_defaults(func=cmd_extract)

    recheck_cmd = sub.add_parser("recheck", help="re-check every grounded observation")
    recheck_cmd.add_argument("--inspection", required=True)
    recheck_cmd.add_argument("--component", required=True, choices=COMPONENTS)
    recheck_cmd.add_argument(
        "--model",
        default=None,
        help="config role (recheck, extraction, ...) or a model name; default: recheck",
    )
    recheck_cmd.set_defaults(func=cmd_recheck)

    voice = sub.add_parser("voice", help="voice note -> English summary + key terms (E5)")
    voice.add_argument("--audio", required=True)
    voice.add_argument("--lang", required=True, choices=("si", "ta"))
    voice.add_argument("--inspection", required=True)
    voice.set_defaults(func=cmd_voice)

    video = sub.add_parser(
        "video-timestamps",
        help="native video input: ask for MM:SS per damage item (E4 comparison only)",
    )
    video.add_argument("--clip", required=True)
    video.add_argument("--inspection", required=True)
    video.set_defaults(func=cmd_video_timestamps)

    rules = sub.add_parser(
        "rules",
        help="evaluate an officer-confirmed assessment against the rules YAML (no LLM)",
    )
    rules.add_argument("--input", required=True, help="assessment JSON (AssessmentInput)")
    rules.add_argument(
        "--ruleset",
        default=None,
        help="ruleset YAML (default: config/rules/ndrsc_drs_10_2026.yaml)",
    )
    rules.set_defaults(func=cmd_rules)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (SaakshiError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
