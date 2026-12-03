"""`python -m saakshi.eval run|agreement|report`."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .. import SaakshiError
from ..extract import DEFAULT_EXTRACT_PROMPT, EXTRACT_PROMPTS
from ..llm import (
    CannedClient,
    FallbackClient,
    GeminiClient,
    LLMClient,
    load_model_chains,
)
from .agreement import agreement_metrics
from .matching import format_ratio
from .report import write_results
from .runner import EvalError, resolve_model, run_evaluation

DEFAULT_OUT_ROOT = Path("evaluation/runs")
DEFAULT_RESULTS = Path("evaluation/RESULTS.md")
FAKE_ENV = "SAAKSHI_FAKE_LLM"


def _client() -> LLMClient:
    """The configured client, always wrapped with retry/fallback (SPEC-010)."""
    if os.environ.get(FAKE_ENV, "").strip().lower() in ("1", "true", "yes", "on"):
        inner: LLMClient = CannedClient()
    else:
        inner = GeminiClient()
    return FallbackClient(inner, load_model_chains())


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def cmd_run(args: argparse.Namespace) -> int:
    model = resolve_model(args.model)
    out_dir = Path(args.out) if args.out else DEFAULT_OUT_ROOT / _timestamp()
    metrics = run_evaluation(
        clips_dir=args.clips,
        labels_dir=args.labels,
        client=_client(),
        model=model,
        runs=args.runs,
        out_dir=out_dir,
        reuse_cache=args.reuse_cache,
        prompt=args.prompt or DEFAULT_EXTRACT_PROMPT,
    )
    overall = metrics["overall"]
    print(
        f"{len(metrics['clips'])} clips, model={model}, "
        f"TP={overall['true_positives']} FP={overall['false_positives']} "
        f"FN={overall['false_negatives']}, "
        f"P={format_ratio(overall['precision'])} R={format_ratio(overall['recall'])} "
        f"F1={format_ratio(overall['f1'])} -> {out_dir}"
    )
    if metrics["fake"]:
        print("FAKE MODE: canned model output; these are not real results.")
    return 0


def cmd_agreement(args: argparse.Namespace) -> int:
    agreement = agreement_metrics(args.a, args.b)
    text = json.dumps(agreement, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"agreement -> {target}")
    print(
        f"P={format_ratio(agreement['precision'])} "
        f"R={format_ratio(agreement['recall'])} "
        f"F1={format_ratio(agreement['f1'])} "
        f"kappa={format_ratio(agreement['kappa'])}"
    )
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    target = write_results(args.run, args.out, args.agreement)
    print(f"wrote {target}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m saakshi.eval",
        description="Evaluation runner: labelled clips -> reproducible metrics.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="extract, ground, re-check and score every labelled clip")
    run.add_argument("--clips", required=True, help="directory of clips named <clip_id>.<ext>")
    run.add_argument("--labels", required=True, help="directory of label YAML files")
    run.add_argument("--model", default=None, help="config key (extraction) or model name")
    run.add_argument("--runs", type=int, default=1, help="repeat every clip N times")
    run.add_argument(
        "--out", default=None, help="output directory (default evaluation/runs/<UTC timestamp>)"
    )
    run.add_argument("--reuse-cache", action="store_true", help="replay stored responses only")
    run.add_argument(
        "--prompt",
        choices=tuple(sorted(EXTRACT_PROMPTS)),
        default=None,
        help=(
            "extraction prompt version (default: config/eval.yaml prompt); "
            "v2/v3 include the label's officer note, if any"
        ),
    )
    run.set_defaults(func=cmd_run)

    agreement = sub.add_parser(
        "agreement", help="score annotator B's labels against annotator A's"
    )
    agreement.add_argument("--a", required=True, help="labels directory A (truth)")
    agreement.add_argument("--b", required=True, help="labels directory B (predictions)")
    agreement.add_argument("--out", default=None, help="write the agreement JSON here")
    agreement.set_defaults(func=cmd_agreement)

    report = sub.add_parser("report", help="write evaluation/RESULTS.md from a run")
    report.add_argument("--run", required=True, help="run directory with metrics.json")
    report.add_argument("--out", default=str(DEFAULT_RESULTS))
    report.add_argument("--agreement", default=None, help="optional agreement JSON")
    report.set_defaults(func=cmd_report)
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
