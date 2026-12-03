"""Generate `evaluation/RESULTS.md` from a run directory. No typed numbers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import SaakshiError
from .matching import format_ratio

GENERATED_NOTE = "This file is generated; do not edit numbers by hand."
FAKE_NOTE = (
    "**FAKE RUN — canned model output, not real results. Do not cite these numbers.**"
)

CAVEATS = [
    "The sample is small.",
    "Staged clips are not real disaster evidence.",
    "The model and the system are measured separately.",
    "Integrity results come from `INTEGRITY_RESULTS.md`.",
]

SOURCE_ORDER = ("staged", "real", "undamaged")


def _int(value: Any) -> str:
    return "—" if value is None else str(value)


def _source_rows(metrics: dict[str, Any]) -> list[str]:
    lines = [
        "| Source | Clips (runs pooled) | TP | FP | FN | Precision | Recall | F1 | Macro F1 | Grounding | Invalid IDs |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for source in SOURCE_ORDER:
        summary = metrics.get("sources", {}).get(source)
        if summary is None:
            continue
        lines.append(
            "| "
            + " | ".join(
                [
                    source,
                    str(summary["clips"]),
                    str(summary["true_positives"]),
                    str(summary["false_positives"]),
                    str(summary["false_negatives"]),
                    format_ratio(summary["precision"]),
                    format_ratio(summary["recall"]),
                    format_ratio(summary["f1"]),
                    format_ratio(summary["macro_f1"]),
                    format_ratio(summary["grounding_rate"]),
                    str(summary["invalid_ids"]),
                ]
            )
            + " |"
        )
    overall = metrics.get("overall", {})
    lines.append(
        "| **all** | "
        + " | ".join(
            [
                str(overall.get("clips", "—")),
                str(overall.get("true_positives", "—")),
                str(overall.get("false_positives", "—")),
                str(overall.get("false_negatives", "—")),
                format_ratio(overall.get("precision")),
                format_ratio(overall.get("recall")),
                format_ratio(overall.get("f1")),
                format_ratio(overall.get("macro_f1")),
                format_ratio(overall.get("grounding_rate")),
                str(overall.get("invalid_ids", "—")),
            ]
        )
        + " |"
    )
    return lines


def _indicator_rows(metrics: dict[str, Any]) -> list[str]:
    lines = [
        "| Source | Indicator | TP | FP | FN | Precision | Recall | F1 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    any_row = False
    for source in SOURCE_ORDER:
        summary = metrics.get("sources", {}).get(source)
        if summary is None:
            continue
        for code, counts in sorted(summary.get("per_indicator", {}).items()):
            any_row = True
            tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
            p = None if tp + fp == 0 else tp / (tp + fp)
            r = None if tp + fn == 0 else tp / (tp + fn)
            f1 = None if (p is None or r is None or p + r == 0) else 2 * p * r / (p + r)
            lines.append(
                f"| {source} | `{code}` | {tp} | {fp} | {fn} | "
                f"{format_ratio(p)} | {format_ratio(r)} | {format_ratio(f1)} |"
            )
    if not any_row:
        lines.append("| — | _no labels or predictions_ | — | — | — | — | — | — |")
    return lines


def _secondary(metrics: dict[str, Any]) -> list[str]:
    overall = metrics.get("overall", {})
    recheck = overall.get("recheck", {})
    fp_per_undamaged = metrics.get("false_positives_per_undamaged_clip")
    lines = [
        "## Grounding, evidence checks and agreement",
        "",
        f"- Grounding rate: **{format_ratio(overall.get('grounding_rate'))}** "
        f"({overall.get('grounded_predictions', 0)} of "
        f"{overall.get('valid_predictions', 0)} valid predictions)",
        f"- Invalid-ID rejections: **{overall.get('invalid_ids', 0)}** "
        f"(rate {format_ratio(overall.get('invalid_id_rate'))})",
        f"- False positives per undamaged clip: **{format_ratio(fp_per_undamaged)}**",
        f"- Visibility accuracy on matched items: "
        f"**{format_ratio(overall.get('visibility_accuracy'))}** "
        f"({overall.get('visibility_correct', 0)} of "
        f"{overall.get('visibility_checked', 0)} matched items)",
        "",
        "### Re-check agreement (re-check = yes vs. the prediction being a TP)",
        "",
        "| | TP | not TP |",
        "| --- | --- | --- |",
        f"| re-check = yes | {recheck.get('yes_tp', 0)} | {recheck.get('yes_not_tp', 0)} |",
        f"| re-check = no or unclear | {recheck.get('other_tp', 0)} | {recheck.get('other_not_tp', 0)} |",
        "",
        "### Latency per clip",
        "",
        "| Source | Clips | Median (s) | p90 (s) |",
        "| --- | --- | --- | --- |",
    ]
    latency = metrics.get("latency", {})
    for source, block in sorted(latency.get("by_source", {}).items()):
        lines.append(
            f"| {source} | {block['clips']} | "
            f"{format_ratio(block['median_s'])} | {format_ratio(block['p90_s'])} |"
        )
    overall_latency = latency.get("overall", {})
    lines.append(
        f"| **all** | {overall_latency.get('clips', 0)} | "
        f"{format_ratio(overall_latency.get('median_s'))} | "
        f"{format_ratio(overall_latency.get('p90_s'))} |"
    )
    lines.append("")
    return lines


def _stability(metrics: dict[str, Any]) -> list[str]:
    stability = metrics.get("stability")
    if not stability:
        return []
    return [
        "## Stability",
        "",
        f"Mean Jaccard of the matched (indicator, label item) sets across "
        f"{stability.get('runs')} runs: **{format_ratio(stability.get('mean_jaccard'))}**",
        "",
    ]


def _agreement_section(agreement: dict[str, Any] | None) -> list[str]:
    if not agreement:
        return []
    lines = [
        "## Inter-annotator agreement",
        "",
        f"Annotator B is scored against annotator A with the same matching "
        f"(tolerance ±{agreement.get('tolerance')} frames, "
        f"{agreement.get('clips')} clips, {agreement.get('decisions')} yes/no decisions).",
        "",
        "| Precision | Recall | F1 | Cohen's κ |",
        "| --- | --- | --- | --- |",
        f"| {format_ratio(agreement.get('precision'))} | "
        f"{format_ratio(agreement.get('recall'))} | "
        f"{format_ratio(agreement.get('f1'))} | "
        f"{format_ratio(agreement.get('kappa'))} |",
        "",
        "### κ per indicator",
        "",
        "| Indicator | κ |",
        "| --- | --- |",
    ]
    for code, kappa in sorted((agreement.get("kappa_by_code") or {}).items()):
        lines.append(f"| `{code}` | {format_ratio(kappa)} |")
    lines.append("")
    return lines


def render_results(
    metrics: dict[str, Any], agreement: dict[str, Any] | None = None
) -> str:
    """Markdown for one run: header, tables, then the fixed caveats."""
    sources = metrics.get("sources", {})
    counts = ", ".join(
        f"{source} {sources[source]['clips']}" for source in SOURCE_ORDER if source in sources
    )
    fps = ", ".join(f"{value:g}" for value in metrics.get("fps", [])) or "—"
    prompts = metrics.get("prompts", {})
    lines = [
        "# Evaluation results",
        "",
        f"**{GENERATED_NOTE}**",
        "",
    ]
    if metrics.get("fake"):
        lines.extend([FAKE_NOTE, ""])
    lines.extend(
        [
            f"- Generated: {metrics.get('generated_at_utc', '—')}",
            f"- Git commit: `{metrics.get('git_commit', 'unknown')}`",
            f"- Model: `{metrics.get('model', '—')}` (client `{metrics.get('client', '—')}`)",
            f"- Runs: {metrics.get('runs', 1)}"
            + (" (metrics pool every run)" if int(metrics.get("runs", 1)) > 1 else ""),
            f"- Tolerance: ±{metrics.get('tolerance', '—')} "
            f"frame{'' if metrics.get('tolerance') == 1 else 's'}",
            f"- Frames per second (from labels): {fps}",
            f"- Clips: {counts or '—'}",
            f"- Prompt SHA-256: extract `{prompts.get('extract', '—')}`, "
            f"re-check `{prompts.get('recheck', '—')}`",
            "",
            "## Per-source summary",
            "",
            *_source_rows(metrics),
            "",
            "## Per indicator",
            "",
            *_indicator_rows(metrics),
            "",
            *_secondary(metrics),
            *_stability(metrics),
            *_agreement_section(agreement),
            "## Caveats",
            "",
            *[f"- {caveat}" for caveat in CAVEATS],
            "",
        ]
    )
    return "\n".join(lines)


def write_results(
    run_dir: str | Path,
    out_path: str | Path,
    agreement_path: str | Path | None = None,
) -> Path:
    """Read `metrics.json` (and optional agreement JSON) and write the Markdown."""
    folder = Path(run_dir)
    metrics_path = folder / "metrics.json"
    if not metrics_path.is_file():
        raise SaakshiError(f"missing {metrics_path}; run `python -m saakshi.eval run` first")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    agreement = None
    if agreement_path is not None:
        path = Path(agreement_path)
        if not path.is_file():
            raise SaakshiError(f"agreement file not found: {path}")
        agreement = json.loads(path.read_text(encoding="utf-8"))
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_results(metrics, agreement), encoding="utf-8")
    return target
