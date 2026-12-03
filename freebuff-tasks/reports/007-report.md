# Report 007: evaluation runner (model + grounding metrics) + EXIF timezone fix

- Branch: `task/007-evaluation-runner`
- PR: https://github.com/RealRren/SAKSSHI/pull/7 (into `main`; merge after PRs #5 and #6)
- Base: `main` (stacked on `task/005-evidence-report` and `task/006-integrity-checks`, see deviation 1)
- Status: done

## What I built (files)

**Runner package `src/saakshi/eval/`**

- `labels.py`: Pydantic label schema (`clip_id`, `source`, `component`,
  `building_type`, `annotator`, `fps`, `items`), validated against the indicator
  codes in `config/rules/*.yaml`; rejects `frame_start > frame_end`, unknown
  codes/components, an `undamaged` clip with items, a damage clip with no items,
  and duplicate `clip_id`s in a directory. `load_tolerance()` reads
  `config/eval.yaml`.
- `matching.py`: greedy best-overlap matching with the configured tolerance
  (each label item matches once), grounding, per-indicator TP/FP/FN, micro and
  macro P/R/F1, the re-check 2×2, visibility accuracy.
- `runner.py`: for every labelled clip, extracts frames at the label's fps with
  the existing `extract_frames`, runs the existing `run_extraction`
  (request + frame-ID validation) and `recheck`, then scores the result. Writes
  `metrics.json` and `predictions.csv` (TP/FP rows per prediction, FN rows per
  missed label), plus traces and the response cache.
- `cache.py`: request-keyed response cache. `--reuse-cache` replays stored
  responses only; a missing key is an error, never a silent API call.
- `agreement.py`: scores annotator B's labels against annotator A with the same
  matching, plus Cohen's κ overall and per indicator.
- `report.py`: renders `RESULTS.md` (header, tables, fixed caveats) from
  `metrics.json`; it never does arithmetic by hand.
- `__main__.py`: `python -m saakshi.eval run|agreement|report`.

**Supporting changes**

- `config/eval.yaml`: match tolerance (1 frame).
- `config/integrity.yaml`: `local_timezone: Asia/Colombo` (SPEC-007 section 5).
- `src/saakshi/integrity/checks.py`: EXIF `DateTimeOriginal` without a zone is
  read in `local_timezone` and converted to UTC; ffprobe `creation_time` stays
  UTC. Adds `local_zone()` with a fixed-offset fallback.
- `src/saakshi/integrity/service.py`: passes the configured zone through.
- `src/saakshi/llm.py`, `src/saakshi/trace.py`: token usage from the SDK
  (`usage_metadata`) is recorded in the model trace as an additive `usage` field.
- `README.md`: "Evaluation (model + grounding metrics)" section — how the lead
  runs the real evaluation, labels, agreement, cache and the fake-mode demo.
- `.gitignore`: `evaluation/runs/`.
- `evaluation/RESULTS.example.md`: the fake-mode example (see acceptance).

## How to run

```bash
# Real run (needs GEMINI_API_KEY); clips named <clip_id>.mp4 in --clips
python -m saakshi.eval run --clips data/private/clips --labels data/private/labels \
    --runs 3 --out evaluation/runs/2026-12-06
python -m saakshi.eval report --run evaluation/runs/2026-12-06

# Inter-annotator agreement, included in the results file
python -m saakshi.eval agreement --a labels/A --b labels/B --out evaluation/runs/2026-12-06/agreement.json
python -m saakshi.eval report --run evaluation/runs/2026-12-06 --agreement evaluation/runs/2026-12-06/agreement.json

# Re-score from stored responses, no API calls
python -m saakshi.eval run --clips ... --labels ... --reuse-cache

# Offline demo (canned model output, marked FAKE)
SAAKSHI_FAKE_LLM=1 python -m saakshi.eval run --clips <dir> --labels <dir> --out /tmp/demo-run
python -m saakshi.eval report --run /tmp/demo-run --out evaluation/RESULTS.example.md
```

## Tests

```
python -m pytest   -> 219 passed in 22.15s
```

(No web changes in this spec; `cd web && npm test` is unchanged at 14 passed and
`npm run build` unchanged, both still green.)

New tests:

- `tests/test_eval_matching.py` (13): exact range; ±tol boundary in and out;
  zero tolerance; wrong code; two predictions for one label → 1 TP + 1 FP; empty
  labels → all FP; greedy best overlap; grounding inside a range of the same
  code; visibility accuracy; re-check 2×2; hand-computed TP=2/FP=1/FN=1 →
  P=R=F1=2/3 and grounding 2/3; micro vs macro (micro 1/3, macro 0.5); empty
  summary has undefined ratios.
- `tests/test_eval_labels.py` (9): valid file; unknown indicator code; reversed
  range; undamaged with items; undamaged empty items; damage clip without items;
  unknown component; duplicate `clip_id`; tolerance from config.
- `tests/test_eval_agreement.py` (6): κ hand-computed 0.5 and 0.0; undefined κ on
  constant answers; B-vs-A P/R/F1 and κ on four clips; mismatched clip sets;
  loading two label directories.
- `tests/test_eval_runner.py` (4): end-to-end on three synthetic clips (TP/FP/FN,
  sources, grounding, latency, tokens, `metrics.json`, `predictions.csv`);
  `--reuse-cache` makes zero client calls and reports cache hits; a cache miss
  is an error with no calls; `--runs 2` adds stability (Jaccard 1.0) and pools
  counts.
- `tests/test_eval_report.py` (5): generated header (date, commit, model, prompt
  hashes, fps, tolerance), tables, caveats, FAKE banner, stability + agreement
  sections, writing from a run directory.
- `tests/test_integrity.py`: updated `parse_time` expectations and a new
  regression test that a naive EXIF time equal to the local upload time does not
  raise `capture_time_after_upload` (and that reading it as UTC would).

## Acceptance criteria

| Requirement | Status | Evidence |
| --- | --- | --- |
| Label format in Pydantic, indicator codes checked against the rules YAML | met | `labels.py`, `tests/test_eval_labels.py` |
| `run` extracts at the label fps and uses the existing extraction/validation/re-checks | met | `runner.py`; traces written per clip |
| Matching: same code + a frame within `[start − tol, end + tol]`, one match per label, greedy best overlap | met | `matching.py`, matching tests |
| TP/FP/FN per indicator, micro + macro P/R/F1 | met | `summarize`, hand-computed test |
| FP per undamaged clip | met | `false_positives_per_undamaged_clip` in metrics and report |
| Grounding rate | met | `grounded_predictions`, tested |
| Invalid-ID rejections: count and rate | met | `invalid_ids`, `invalid_id_rate` |
| Re-check agreement 2×2 | met | `recheck` block, report table |
| Visibility accuracy on matched items | met | `visibility_accuracy` |
| Latency median and p90 per clip | met | report table (`latency` block) |
| Token usage where the SDK reports it | met (none in fake mode) | `usage` in traces, `tokens` per clip |
| `--runs N` stability (mean Jaccard) | met | stability block + test |
| Split every table by source | met | staged / real / undamaged rows |
| `metrics.json` + per-clip prediction CSV | met | written by `run` |
| `--reuse-cache` zero new calls | met | runner test with an empty FakeClient |
| `agreement` P/R/F1 + Cohen's κ | met | `agreement.py`, tests |
| `report` header/tables/fixed caveats + generated-file line | met | `report.py`, tests |
| EXIF local timezone fix | met | checks/service change + regression test |
| All tests pass | met | 219 passed |
| Fake end-to-end on 3 synthetic clips, shown marked FAKE, example committed, no fake `RESULTS.md` | met | below; `evaluation/RESULTS.example.md` |
| README section for the real evaluation | met | README "Evaluation (model + grounding metrics)" |

### Fake end-to-end run (FAKE — canned model output, not real results)

Three synthetic clips (ffmpeg `testsrc`, `smptebars`, `color`), labels written
in a temp directory, `SAAKSHI_FAKE_LLM=1`, 4 s each at 2 fps. The complete
generated file is committed as `evaluation/RESULTS.example.md`; the tables:

**FAKE RUN — canned model output, not real results. Do not cite these numbers.**

| Source | Clips (runs pooled) | TP | FP | FN | Precision | Recall | F1 | Macro F1 | Grounding | Invalid IDs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| staged | 2 | 1 | 1 | 1 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 2 |
| undamaged | 1 | 0 | 1 | 0 | 0.000 | — | 0.000 | — | 0.000 | 1 |
| **all** | 3 | 1 | 2 | 1 | 0.333 | 0.500 | 0.400 | 0.400 | 0.333 | 3 |

- Grounding rate: **0.333** (1 of 3 valid predictions)
- Invalid-ID rejections: **3** (rate 0.500) — the canned client deliberately
  cites one frame that was never sent in every clip, so the rejection path is
  exercised.
- False positives per undamaged clip: **1.000**
- Latency (fake, sub-second per clip): staged median 0.222 s, undamaged 0.084 s.

The committed example carries `This file is generated; do not edit numbers by
hand.` and the FAKE banner in its header, and the fixed caveats at the end.

## Deviations from spec and why

1. **Branch stacked on SPEC-005 and SPEC-006.** Both PRs (#5, #6) are open
   (reviewed PASS), and SPEC-007 section 5 edits `src/saakshi/integrity/` from
   #6, which is not on `main`. `task/007-evaluation-runner` starts at `main` and
   merges `task/006-integrity-checks` in; PR #7 shows their commits until they
   merge, then only SPEC-007.
2. **Clips only.** Labels are for video; a photo label fails with a clear
   "photos are out of scope" error. The spec says "labelled clips".
3. **Clip lookup by name.** The label's `clip_id` must match
   `<clips>/<clip_id>.mp4|mov|webm|mkv`; the label format has no filename field.
4. **Cache key is the whole request** (model, schema, prompt text and frame
   bytes), which includes the spec's `(clip sha256, prompt sha256, model)`. The
   cache lives in `evaluation/runs/.cache/` (gitignored) so `--reuse-cache` can
   find an earlier timestamped run. Each run index has its own slot, so
   `--runs N` stays meaningful with the cache. A miss with `--reuse-cache` is an
   error, never a hidden call.
5. **`--runs N > 1` pools the runs in the tables** (the header says so) and adds
   the stability block. The spec only defined stability, not how to aggregate
   counts across runs.
6. **Grounding uses the matching tolerance.** The spec says "inside some
   labelled range"; the tolerance is applied for consistency with matching.
7. **Latency is wall-clock per clip** (frames + model calls), as in the Day-1
   plan; model-only latency is stored per clip as `model_latency_s` but not
   tabulated.
8. **Token usage depends on the SDK.** Only `GeminiClient` sets `last_usage`;
   the canned/fake clients report none, so the example shows no tokens. Traces
   gained an additive `usage` field.
9. **Timezone availability.** `zoneinfo` needs the tz database; this Windows
   environment has no `tzdata` package, so `local_zone()` falls back to built-in
   offsets for `Asia/Colombo` and `UTC` and raises a clear error for any other
   configured zone. Installing `tzdata` makes any zone work; no new dependency
   was added.
10. **CLI surface.** The spec's flags are implemented as written; `agreement`
    prints its JSON and also accepts an optional `--out` (needed so `report
    --agreement` has a file to read). `report --out` defaults to
    `evaluation/RESULTS.md`.
11. **`evaluation/RESULTS.md` is not committed.** Only the clearly marked
    `RESULTS.example.md` is; `evaluation/runs/` is gitignored.

## Open questions / risks

- **No real run was made.** There is no `GEMINI_API_KEY`/credit budget available
  to me here, and the eval set is not filmed yet, so every number shown is
  fake-mode. The lead must run the real evaluation before submission; the runner
  is ready and tested offline.
- **PRs #5 and #6 must merge before/with #7**, otherwise #7 carries their diff.
- **Frame indices depend on the label's `fps`**, which is recorded per clip; the
  header lists the fps values, and re-labelling at a different fps invalidates
  ranges.
- **Pooled multi-run metrics** make counts scale with `--runs`; read them
  together with the stability block (or use separate single-run outputs).
- **The runner re-extracts frames for every run**, so `--runs 3` costs three
  ffmpeg passes per clip; fine at the planned 20–30 clips.
- The sample will be small (20–30 clips) and staged clips are not real disaster
  evidence; both are stated in the generated Caveats, not hidden.
