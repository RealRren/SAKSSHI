"""Runner end to end on synthetic clips, plus the response cache (SPEC-007)."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from saakshi.eval.runner import run_evaluation
from saakshi.llm import FakeClient
from saakshi.schemas import ExtractionResponse, Observation, RecheckResult

CODE = "wall_cracking_or_spalling"
COMPONENT = "walls"


def observation(frame_id: str, code: str = CODE) -> Observation:
    return Observation(
        component=COMPONENT,
        indicator_code=code,
        description_en="Crack visible near the cited frame.",
        frame_ids=[frame_id],
        visibility="visible",
        confidence="high",
    )


def label_text(clip_id: str, source: str, items: str) -> str:
    return (
        f"clip_id: {clip_id}\n"
        f"source: {source}\n"
        f"component: {COMPONENT}\n"
        "building_type: load_bearing_wall_building\n"
        "annotator: A\n"
        "fps: 2\n"
        f"items:\n{items}"
    )


def make_set(tmp_path: Path, test_clip: Path) -> tuple[Path, Path]:
    clips = tmp_path / "clips"
    labels = tmp_path / "labels"
    clips.mkdir()
    labels.mkdir()
    for clip_id in ("c1", "c2", "c3"):
        shutil.copyfile(test_clip, clips / f"{clip_id}.mp4")
    item = (
        f"  - indicator_code: {CODE}\n"
        "    frame_start: 4\n"
        "    frame_end: 5\n"
        "    visibility: visible\n"
    )
    (labels / "c1.yaml").write_text(label_text("c1", "staged", item), encoding="utf-8")
    (labels / "c2.yaml").write_text(label_text("c2", "undamaged", "  []\n"), encoding="utf-8")
    (labels / "c3.yaml").write_text(label_text("c3", "staged", item), encoding="utf-8")
    return clips, labels


def responses(cited: str) -> list[object]:
    return [
        ExtractionResponse(observations=[observation(cited)]),
        RecheckResult(supported="yes", reason="Visible."),
        ExtractionResponse(observations=[]),
        ExtractionResponse(observations=[]),
    ]


def test_run_writes_metrics_and_per_clip_csv(tmp_path: Path, test_clip: Path) -> None:
    clips, labels = make_set(tmp_path, test_clip)
    client = FakeClient(responses("c1-walls-0005"))
    metrics = run_evaluation(
        clips_dir=clips,
        labels_dir=labels,
        client=client,
        model="test-model",
        out_dir=tmp_path / "run",
        cache_dir=tmp_path / "cache",
    )

    assert metrics["model"] == "test-model"
    assert metrics["client"] == "FakeClient"
    assert metrics["fake"] is True
    assert metrics["tolerance"] == 1
    assert metrics["overall"]["true_positives"] == 1
    assert metrics["overall"]["false_positives"] == 0
    assert metrics["overall"]["false_negatives"] == 1
    assert metrics["overall"]["precision"] == 1.0
    assert metrics["overall"]["recall"] == 0.5
    assert metrics["sources"]["staged"]["clips"] == 2
    assert metrics["sources"]["undamaged"]["clips"] == 1
    assert metrics["false_positives_per_undamaged_clip"] == 0.0
    assert metrics["latency"]["overall"]["clips"] == 3
    assert metrics["prompts"]["extract"]
    assert len(metrics["clips"]) == 3
    assert metrics["clips"][0]["latency_s"] > 0
    assert metrics["clips"][0]["tokens"] is None  # FakeClient reports no usage

    written = json.loads((tmp_path / "run" / "metrics.json").read_text(encoding="utf-8"))
    assert written["overall"]["true_positives"] == 1

    rows = list(
        csv.DictReader((tmp_path / "run" / "predictions.csv").open(encoding="utf-8"))
    )
    outcomes = {(row["clip_id"], row["outcome"]) for row in rows}
    assert ("c1", "TP") in outcomes
    assert ("c3", "FN") in outcomes


def test_reuse_cache_makes_zero_client_calls(tmp_path: Path, test_clip: Path) -> None:
    clips, labels = make_set(tmp_path, test_clip)
    first = FakeClient(responses("c1-walls-0005"))
    run_evaluation(
        clips_dir=clips,
        labels_dir=labels,
        client=first,
        model="test-model",
        out_dir=tmp_path / "run1",
        cache_dir=tmp_path / "cache",
    )
    assert first.calls

    second = FakeClient()  # any call would raise LLMError
    metrics = run_evaluation(
        clips_dir=clips,
        labels_dir=labels,
        client=second,
        model="test-model",
        out_dir=tmp_path / "run2",
        cache_dir=tmp_path / "cache",
        reuse_cache=True,
    )
    assert second.calls == []
    assert metrics["cache"]["hits"] == len(first.calls)
    assert metrics["cache"]["misses"] == 0
    assert metrics["overall"]["true_positives"] == 1


def test_multiple_runs_add_a_stability_block(tmp_path: Path, test_clip: Path) -> None:
    clips, labels = make_set(tmp_path, test_clip)
    one_run = responses("c1-walls-0005")
    # Clip outer, run inner: c1 x2, c2 x2, c3 x2.
    queued = [one_run[0], one_run[1], one_run[0], one_run[1]] + one_run[2:4] * 2
    metrics = run_evaluation(
        clips_dir=clips,
        labels_dir=labels,
        client=FakeClient(queued),
        model="test-model",
        runs=2,
        out_dir=tmp_path / "run",
        cache_dir=tmp_path / "cache",
    )
    assert metrics["stability"]["runs"] == 2
    # Identical canned output every run: every Jaccard is 1.
    assert metrics["stability"]["mean_jaccard"] == 1.0
    assert set(metrics["stability"]["by_clip"]) == {"c1", "c2", "c3"}
    # Counts pool both runs.
    assert metrics["overall"]["true_positives"] == 2


def test_reuse_cache_reports_a_miss_without_calling(tmp_path: Path, test_clip: Path) -> None:
    clips, labels = make_set(tmp_path, test_clip)
    client = FakeClient()
    try:
        run_evaluation(
            clips_dir=clips,
            labels_dir=labels,
            client=client,
            model="test-model",
            out_dir=tmp_path / "run",
            cache_dir=tmp_path / "cache",
            reuse_cache=True,
        )
    except Exception as exc:  # CacheMiss extends SaakshiError
        assert "no cached response" in str(exc)
    else:  # pragma: no cover - the call above must fail
        raise AssertionError("expected a cache miss")
    assert client.calls == []


def test_prompt_v2_passes_the_label_note_and_v1_ignores_it(
    tmp_path: Path, test_clip: Path
) -> None:
    clips, labels = make_set(tmp_path, test_clip)
    note = "Crack above the door frame."
    labeled = label_text(
        "c1",
        "staged",
        "  - indicator_code: wall_cracking_or_spalling\n"
        "    frame_start: 4\n"
        "    frame_end: 5\n"
        "    visibility: visible\n",
    ) + f"note: \"{note}\"\n"
    (labels / "c1.yaml").write_text(labeled, encoding="utf-8")

    v2 = FakeClient(responses("c1-walls-0005"))
    metrics = run_evaluation(
        clips_dir=clips,
        labels_dir=labels,
        client=v2,
        model="test-model",
        out_dir=tmp_path / "run-v2",
        cache_dir=tmp_path / "cache-v2",
        prompt="extract_v2",
    )
    v2_prompts = [
        part.text
        for call in v2.calls
        for part in call["parts"]
        if hasattr(part, "text")
    ]
    assert any("OFFICER NOTE (context, not evidence)" in text for text in v2_prompts)
    assert any(note in text for text in v2_prompts)
    assert metrics["extract_prompt"] == "prompts/extract_v2.md"
    assert metrics["clips"][0]["officer_note"] is True

    v1 = FakeClient(responses("c1-walls-0005"))
    v1_metrics = run_evaluation(
        clips_dir=clips,
        labels_dir=labels,
        client=v1,
        model="test-model",
        out_dir=tmp_path / "run-v1",
        cache_dir=tmp_path / "cache-v1",
        prompt="extract_v1",
    )
    v1_prompts = [
        part.text
        for call in v1.calls
        for part in call["parts"]
        if hasattr(part, "text")
    ]
    assert not any(note in text for text in v1_prompts)
    assert v1_metrics["extract_prompt"] == "prompts/extract_v1.md"
    assert v1_metrics["clips"][0]["officer_note"] is False
