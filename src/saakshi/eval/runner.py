"""Run every labelled clip through the SPEC-001 pipeline and score it."""

from __future__ import annotations

import csv
import json
import statistics
import subprocess
import time
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any, Sequence

from .. import PROJECT_ROOT, SaakshiError, load_prompt
from ..extract import (
    DEFAULT_EXTRACT_PROMPT,
    NOTE_PROMPTS,
    prompt_file_for,
    render_extract_prompt,
    run_extraction,
)
from ..frames import extract_frames, file_sha256
from ..grounding import RECHECK_PROMPT_FILE, parse_frame_id, recheck
from ..llm import LLMClient, client_kind, load_models
from ..trace import Tracer, sha256_text
from .cache import CachingClient
from .labels import ClipLabels, load_labels_dir, load_tolerance
from .matching import LabelRef, Prediction, score_clip, summarize

CLIP_SUFFIXES = (".mp4", ".mov", ".webm", ".mkv")
# Stable cache location so `--reuse-cache` finds a previous run's responses.
DEFAULT_CACHE_ROOT = Path("evaluation/runs/.cache")
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
FAKE_CLIENTS = ("CannedClient", "FakeClient")


class EvalError(SaakshiError):
    """The evaluation set or the requested run is not usable."""


def git_commit() -> str:
    """Short HEAD hash, or `unknown` outside a checkout (the report says so)."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip() or "unknown"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def resolve_model(value: str | None) -> str:
    """`--model` may be a config key (extraction, ...) or a literal model name."""
    models = load_models()
    if value is None:
        return models["extraction"]
    if value in models:
        return models[value]
    if not value.strip():
        raise EvalError("--model must be a config key or a model name")
    return value


def find_clip(folder: str | Path, clip_id: str) -> Path:
    """The clip named `<clip_id>.<ext>` inside the clips directory."""
    directory = Path(folder)
    if not directory.is_dir():
        raise EvalError(f"clips directory not found: {directory}")
    for suffix in CLIP_SUFFIXES:
        candidate = directory / f"{clip_id}{suffix}"
        if candidate.is_file():
            return candidate
    images = [directory / f"{clip_id}{suffix}" for suffix in IMAGE_SUFFIXES]
    if any(path.is_file() for path in images):
        raise EvalError(
            f"{clip_id}: this runner evaluates clips (video); photos are out of scope"
        )
    expected = ", ".join(f"{clip_id}{suffix}" for suffix in CLIP_SUFFIXES)
    raise EvalError(f"clip for {clip_id!r} not found in {directory} (looked for {expected})")


def _percentile(values: Sequence[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return ordered[index]


def _latency_block(values: Sequence[float]) -> dict[str, float | None]:
    return {
        "clips": len(values),
        "median_s": statistics.median(values) if values else None,
        "p90_s": _percentile(values, 0.9),
    }


def _label_refs(labels: ClipLabels) -> list[LabelRef]:
    return [
        LabelRef(
            index=index,
            indicator_code=item.indicator_code,
            frame_start=item.frame_start,
            frame_end=item.frame_end,
            visibility=item.visibility,
        )
        for index, item in enumerate(labels.items)
    ]


def _frame_indices(frame_ids: Sequence[str]) -> tuple[int, ...]:
    indices: list[int] = []
    for frame_id in frame_ids:
        parsed = parse_frame_id(frame_id)
        if parsed is not None:
            indices.append(parsed[2])
    return tuple(indices)


def _trace_totals(path: Path) -> tuple[float, dict[str, int] | None]:
    """Sum model latency and token usage from a clip's trace file."""
    if not path.is_file():
        return 0.0, None
    latency_ms = 0.0
    tokens: dict[str, int] = {}
    any_usage = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        latency_ms += float(record.get("latency_ms") or 0)
        usage = record.get("usage")
        if isinstance(usage, dict):
            any_usage = True
            for key, value in usage.items():
                tokens[key] = tokens.get(key, 0) + int(value)
    return latency_ms / 1000, (tokens if any_usage else None)


def _mean_jaccard(sets: Sequence[set[tuple[str, int]]]) -> float | None:
    if len(sets) < 2:
        return None
    values: list[float] = []
    for left, right in combinations(sets, 2):
        union = left | right
        values.append(1.0 if not union else len(left & right) / len(union))
    return sum(values) / len(values)


def _source_summary(
    scores: Sequence[Any], invalid_ids: int, valid_predictions: int
) -> dict[str, Any]:
    summary = summarize(scores)
    summary["invalid_ids"] = invalid_ids
    summary["invalid_id_rate"] = (
        None
        if invalid_ids + valid_predictions == 0
        else invalid_ids / (invalid_ids + valid_predictions)
    )
    return summary


def run_evaluation(
    *,
    clips_dir: str | Path,
    labels_dir: str | Path,
    client: LLMClient,
    model: str,
    runs: int = 1,
    out_dir: str | Path,
    tolerance: int | None = None,
    cache_dir: str | Path | None = None,
    reuse_cache: bool = False,
    trace_dir: str | Path | None = None,
    prompt: str = DEFAULT_EXTRACT_PROMPT,
) -> dict[str, Any]:
    """Extract, ground and re-check every clip, then score it against the labels."""
    if runs < 1:
        raise EvalError("--runs must be at least 1")
    labels = load_labels_dir(labels_dir)
    tolerance_value = load_tolerance() if tolerance is None else tolerance
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    traces_dir = Path(trace_dir) if trace_dir is not None else out / "traces"
    cache_root = Path(cache_dir) if cache_dir is not None else DEFAULT_CACHE_ROOT

    prompt_file = prompt_file_for(prompt)
    prompt_hashes = {
        # The note is per clip, so this header hash is the prompt without one;
        # each clip record carries the hash actually sent.
        "extract": sha256_text(render_extract_prompt(prompt_file, None)),
        "recheck": sha256_text(load_prompt(Path(RECHECK_PROMPT_FILE).name)),
    }
    # A FallbackClient wrapper must not hide the canned client from the fake check.
    client_name = client_kind(client)
    fake = client_name in FAKE_CLIENTS

    scores_by_source: dict[str, list[Any]] = {}
    invalid_by_source: dict[str, int] = {}
    valid_by_source: dict[str, int] = {}
    latency_by_source: dict[str, list[float]] = {}
    clip_records: list[dict[str, Any]] = []
    csv_rows: list[dict[str, Any]] = []
    stability: dict[str, float] = {}
    cache_hits = 0
    cache_misses = 0

    for label in labels:
        clip_path = find_clip(clips_dir, label.clip_id)
        clip_sha = file_sha256(clip_path)
        refs = _label_refs(label)
        run_latencies: list[float] = []
        run_sets: list[set[tuple[str, int]]] = []
        predictions_out: list[dict[str, Any]] = []
        runs_out: list[dict[str, Any]] = []

        for run_index in range(runs):
            caching = CachingClient(
                client,
                cache_root,
                reuse_only=reuse_cache,
                slot=f"run{run_index + 1}",
            )
            run_dir = out / "work" / f"{label.clip_id}-run{run_index + 1}"
            began = time.perf_counter()
            frames = extract_frames(
                clip_path,
                run_dir,
                inspection_id=label.clip_id,
                component=label.component,
                fps=label.fps,
            )
            frames_by_id = {frame.frame_id: frame for frame in frames}
            # Only v2/v3 know what an officer note is; v1 stays the no-notes baseline.
            note = label.note if prompt_file in NOTE_PROMPTS else None
            tracer = Tracer(label.clip_id, traces_dir, prompt_file)
            extraction = run_extraction(
                frames,
                label.component,
                caching,
                model,
                tracer=tracer,
                prompt_file=prompt_file,
                note=note,
            )

            predictions: list[Prediction] = []
            for observation_index, observation in enumerate(extraction.observations):
                result = recheck(
                    observation, frames_by_id, caching, model, tracer=tracer
                )
                predictions.append(
                    Prediction(
                        indicator_code=observation.indicator_code,
                        frame_indices=_frame_indices(observation.frame_ids),
                        visibility=observation.visibility,
                        recheck=result.supported,
                        observation_index=observation_index,
                    )
                )

            elapsed = time.perf_counter() - began
            run_latencies.append(elapsed)
            cache_hits += caching.hits
            cache_misses += caching.misses
            score = score_clip(refs, predictions, tolerance_value)
            scores_by_source.setdefault(label.source, []).append(score)
            invalid_by_source[label.source] = invalid_by_source.get(
                label.source, 0
            ) + len(extraction.rejected)
            valid_by_source[label.source] = valid_by_source.get(
                label.source, 0
            ) + len(extraction.observations)
            latency_by_source.setdefault(label.source, []).append(elapsed)

            matched = {match.prediction_index: match.label_index for match in score.matches}
            run_sets.append(
                {
                    (predictions[index].indicator_code, label_index)
                    for index, label_index in matched.items()
                }
            )
            for index, prediction in enumerate(predictions):
                label_index = matched.get(index)
                outcome = "TP" if label_index is not None else "FP"
                csv_rows.append(
                    {
                        "clip_id": label.clip_id,
                        "source": label.source,
                        "run": run_index + 1,
                        "outcome": outcome,
                        "indicator_code": prediction.indicator_code,
                        "frame_indices": " ".join(str(value) for value in prediction.frame_indices),
                        "visibility": prediction.visibility,
                        "recheck": prediction.recheck or "",
                        "matched_label_index": "" if label_index is None else label_index,
                    }
                )
            for label_index in score.false_negatives:
                csv_rows.append(
                    {
                        "clip_id": label.clip_id,
                        "source": label.source,
                        "run": run_index + 1,
                        "outcome": "FN",
                        "indicator_code": refs[label_index].indicator_code,
                        "frame_indices": f"{refs[label_index].frame_start}-{refs[label_index].frame_end}",
                        "visibility": refs[label_index].visibility,
                        "recheck": "",
                        "matched_label_index": "",
                    }
                )

            predictions_out.append(
                {
                    "run": run_index + 1,
                    "valid_predictions": len(predictions),
                    "invalid_ids": len(extraction.rejected),
                    "true_positives": score.true_positives,
                    "false_positives": len(score.false_positives),
                    "false_negatives": len(score.false_negatives),
                    "latency_s": round(elapsed, 3),
                    "predictions": [
                        {
                            "indicator_code": prediction.indicator_code,
                            "frame_indices": list(prediction.frame_indices),
                            "visibility": prediction.visibility,
                            "recheck": prediction.recheck,
                            "matched_label_index": matched.get(index),
                        }
                        for index, prediction in enumerate(predictions)
                    ],
                }
            )

        jaccard = _mean_jaccard(run_sets)
        if jaccard is not None:
            stability[label.clip_id] = jaccard
        model_latency, tokens = _trace_totals(traces_dir / f"{label.clip_id}.jsonl")
        clip_records.append(
            {
                "clip_id": label.clip_id,
                "source": label.source,
                "component": label.component,
                "fps": label.fps,
                "clip_sha256": clip_sha,
                "prompt_sha256": extraction.prompt_sha256,
                "officer_note": bool(note),
                "frames": len(frames),
                "latency_s": round(statistics.mean(run_latencies), 3),
                "latencies_s": [round(value, 3) for value in run_latencies],
                "model_latency_s": round(model_latency, 3),
                "tokens": tokens,
                "labels": [
                    {
                        "indicator_code": ref.indicator_code,
                        "frame_start": ref.frame_start,
                        "frame_end": ref.frame_end,
                        "visibility": ref.visibility,
                    }
                    for ref in refs
                ],
                "runs": predictions_out,
            }
        )

    sources = {
        source: _source_summary(
            scores, invalid_by_source.get(source, 0), valid_by_source.get(source, 0)
        )
        for source, scores in scores_by_source.items()
    }
    undamaged_runs = len(scores_by_source.get("undamaged", []))
    undamaged_fp = (
        sum(
            len(score.false_positives) for score in scores_by_source.get("undamaged", [])
        )
        / undamaged_runs
        if undamaged_runs
        else None
    )

    all_scores = [score for scores in scores_by_source.values() for score in scores]
    overall = _source_summary(
        all_scores, sum(invalid_by_source.values()), sum(valid_by_source.values())
    )
    all_latencies = [value for values in latency_by_source.values() for value in values]
    metrics: dict[str, Any] = {
        "schema": "saakshi-eval-1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "model": model,
        "client": client_name,
        "fake": fake,
        "runs": runs,
        "tolerance": tolerance_value,
        "extract_prompt": prompt_file,
        "prompts": prompt_hashes,
        "fps": sorted({label.fps for label in labels}),
        "overall": overall,
        "sources": sources,
        "false_positives_per_undamaged_clip": undamaged_fp,
        "latency": {
            "overall": _latency_block(all_latencies),
            "by_source": {
                source: _latency_block(values)
                for source, values in sorted(latency_by_source.items())
            },
        },
        "stability": (
            {
                "runs": runs,
                "mean_jaccard": statistics.mean(stability.values()) if stability else None,
                "by_clip": stability,
            }
            if runs > 1
            else None
        ),
        "cache": {
            "reuse_cache": reuse_cache,
            "hits": cache_hits,
            "misses": cache_misses,
        },
        "clips": clip_records,
    }

    (out / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with (out / "predictions.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "clip_id",
                "source",
                "run",
                "outcome",
                "indicator_code",
                "frame_indices",
                "visibility",
                "recheck",
                "matched_label_index",
            ],
        )
        writer.writeheader()
        writer.writerows(csv_rows)
    return metrics
