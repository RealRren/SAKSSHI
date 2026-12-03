"""RESULTS.md generation: header, tables, caveats (SPEC-007)."""

from __future__ import annotations

import json

from saakshi.eval.report import CAVEATS, FAKE_NOTE, GENERATED_NOTE, render_results, write_results


def metrics(fake: bool = False) -> dict:
    summary = {
        "clips": 2,
        "true_positives": 3,
        "false_positives": 1,
        "false_negatives": 2,
        "precision": 0.75,
        "recall": 0.6,
        "f1": 0.6666666,
        "macro_precision": 0.5,
        "macro_recall": 0.5,
        "macro_f1": 0.5,
        "per_indicator": {
            "wall_cracking_or_spalling": {"tp": 3, "fp": 1, "fn": 2},
        },
        "valid_predictions": 4,
        "grounded_predictions": 3,
        "grounding_rate": 0.75,
        "recheck": {"yes_tp": 3, "yes_not_tp": 0, "other_tp": 0, "other_not_tp": 1},
        "visibility_correct": 2,
        "visibility_checked": 3,
        "visibility_accuracy": 2 / 3,
        "invalid_ids": 1,
        "invalid_id_rate": 0.2,
    }
    return {
        "schema": "saakshi-eval-1",
        "generated_at_utc": "2026-12-03T12:00:00+00:00",
        "git_commit": "abc1234",
        "model": "gemini-3.8-flash",
        "client": "GeminiClient",
        "fake": fake,
        "runs": 1,
        "tolerance": 1,
        "prompts": {"extract": "e" * 64, "recheck": "r" * 64},
        "fps": [2.0],
        "overall": summary,
        "sources": {"staged": summary, "undamaged": {**summary, "clips": 1}},
        "false_positives_per_undamaged_clip": 1.0,
        "latency": {
            "overall": {"clips": 2, "median_s": 4.5, "p90_s": 6.0},
            "by_source": {"staged": {"clips": 2, "median_s": 4.5, "p90_s": 6.0}},
        },
        "stability": None,
        "clips": [],
    }


def test_report_has_a_generated_header_and_the_caveats() -> None:
    text = render_results(metrics())
    assert GENERATED_NOTE in text
    assert text.startswith("# Evaluation results")
    assert "2026-12-03T12:00:00+00:00" in text
    assert "abc1234" in text
    assert "gemini-3.8-flash" in text
    assert "e" * 64 in text
    assert "±1 frame\n" in text
    assert "staged 2" in text
    for caveat in CAVEATS:
        assert caveat in text
    assert FAKE_NOTE not in text


def test_report_contains_the_tables() -> None:
    text = render_results(metrics())
    assert "## Per-source summary" in text
    assert "| staged | 2 | 3 | 1 | 2 |" in text
    assert "## Per indicator" in text
    assert "`wall_cracking_or_spalling`" in text
    assert "## Re-check agreement" in text
    assert "| re-check = yes | 3 | 0 |" in text
    assert "Grounding rate: **0.750**" in text
    assert "Invalid-ID rejections: **1**" in text


def test_fake_runs_are_marked() -> None:
    assert FAKE_NOTE in render_results(metrics(fake=True))


def test_stability_and_agreement_sections_render() -> None:
    data = metrics()
    data["stability"] = {"runs": 2, "mean_jaccard": 0.5, "by_clip": {"c1": 0.5}}
    agreement = {
        "tolerance": 1,
        "clips": 1,
        "decisions": 3,
        "precision": 1.0,
        "recall": 1.0,
        "f1": 1.0,
        "kappa": 0.5,
        "kappa_by_code": {"wall_cracking_or_spalling": 0.5},
    }
    text = render_results(data, agreement)
    assert "## Stability" in text
    assert "Mean Jaccard" in text
    assert "## Inter-annotator agreement" in text
    assert "| 1.000 | 1.000 | 1.000 | 0.500 |" in text


def test_write_results_reads_the_run_directory(tmp_path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    (run / "metrics.json").write_text(json.dumps(metrics()), encoding="utf-8")
    target = write_results(run, tmp_path / "RESULTS.md")
    assert target.is_file()
    assert GENERATED_NOTE in target.read_text(encoding="utf-8")
