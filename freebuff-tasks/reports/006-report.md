# Report 006: integrity checks (flags, benchmark, report section)

- Branch: `task/006-integrity-checks`
- PR: https://github.com/RealRren/SAKSSHI/pull/6 (into `main`; merge after PR #5)
- Base: `main` (stacked on `task/005-evidence-report`, see deviation 1)
- Status: done

## What I built (files)

**Checks and config**

- `config/integrity.yaml`: version, pHash distance threshold, capture-time grace
  and age limits, minimum clip duration, required components, and the severity
  of each check. No threshold is hard-coded in Python.
- `src/saakshi/integrity/checks.py`: pure, deterministic functions — reuse,
  near-duplicate, cross-component reuse, capture-time (missing/late/stale),
  short clip, missing component — plus `hamming` and `parse_time`.
- `src/saakshi/integrity/service.py`: gathers stored clips/frames, runs the
  checks and persists flags; `refresh_integrity` deletes open flags and
  re-inserts them while keeping acknowledged ones (matched on code + evidence).
- `src/saakshi/integrity/metadata.py`: EXIF `DateTimeOriginal` at upload.
- `src/saakshi/integrity/__init__.py`: public surface.

**Store and API**

- `src/saakshi/store.py`: `integrity_flags` table (+ unique index on
  inspection/code/evidence), add/list/get/delete-open/acknowledge methods,
  `all_active_clips`, `all_frames`; `counts()` gains `integrity_warnings`
  (open warnings only); `SCHEMA_VERSION` 2 -> 3.
- `src/saakshi/api/routes.py`: checks re-run after every upload and after
  extraction; `GET /inspections/{id}/integrity`; `POST /inspections/{id}/integrity`
  (logs `integrity_checks_run`); `PATCH /integrity-flags/{id}` with `X-Reviewer`
  and a required reason (logs `integrity_flag_acknowledged`). Video uploads now
  store `duration_s` and `creation_time`; photos store `capture_time`.

**Report (section 9)**

- `src/saakshi/report/__init__.py`: `integrity_flags` parameter and
  `_integrity_flags` rows (label, severity, component, explanation, status,
  acknowledged by/reason).
- `src/saakshi/report/template.html.j2`: section 9 now lists the flags in a
  table, with the fixed note under it.
- `src/saakshi/report/i18n/en.json`, `si.json`: integrity keys and code/severity/
  status labels; `integrity.not_run` removed.

**Web**

- `web/src/components/IntegrityPanel.tsx`: flag list with severity,
  explanation, thumbnails of the frame and its match (`thumb=1`), pHash
  distance, and an Acknowledge form with a required reason.
- `web/src/screens/ReviewScreen.tsx`, `CaptureScreen.tsx`: the panel.
- `web/src/screens/DashboardScreen.tsx`: integrity-warning badge; counts line
  now labels `flagged` as "Rejected by evidence check".
- `web/src/api.ts`, `types.ts`: `listIntegrity`, `rerunIntegrity`,
  `acknowledgeIntegrityFlag`, `IntegrityFlag`, `integrity_warnings`.
- `web/src/i18n/{en,si}.json`: new strings, including "Possible reuse — check"
  wording in the flag explanations returned by the API.

**Benchmark**

- `evaluation/integrity_bench.py` (synthetic sources by default, `--images`
  for non-private photo folders) and `evaluation/INTEGRITY_RESULTS.md`.

## How to run

```
python evaluation/integrity_bench.py            # ~1 s, synthetic
python evaluation/integrity_bench.py --images <folder>
python -m uvicorn saakshi.api.main:app --port 8000
```

Integrity flags appear after any upload; `POST /inspections/{id}/integrity`
re-runs them, `GET` lists them.

## Tests

```
python -m pytest              -> 181 passed in 18.10s
cd web && npm test            -> 14 passed (5 files)
cd web && npm run build       -> tsc --noEmit clean, vite build ok
```

New: `tests/test_integrity.py` (17 unit tests, one per check and boundary:
exact duplicate, resized near-duplicate, unrelated pair, missing EXIF, future
and stale capture times, short clip, missing components, config loading) and
`tests/api/test_integrity_api.py` (8 API tests: flags after upload, reuse across
inspections, acknowledged flags surviving a re-run, 422 without/blank reason,
401 without reviewer, 404 unknown flag, 409 double acknowledge, flags not
blocking assessment or the report, report listing flags + fixed note,
`integrity_warnings` counting, unknown inspection). `tests/api/test_reports.py`
now forbids "fraud" and "fake" and asserts the new section 9 note;
`tests/api/test_inspection_flow.py` expects the new count; the web forbidden
word test covers "fraud" and "fake" in both dictionaries.

### Benchmark table (synthetic, 30 sources, 435 negative pairs, 0.7 s)

| T | exact | resize_50 | crop_10 | crop_25 | jpeg_50 | bright_20 | refilm | false alarms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 100% | 87% | 0% | 0% | 83% | 23% | 0% | 0.0% |
| 2 | 100% | 100% | 0% | 0% | 100% | 57% | 0% | 0.0% |
| 6 | 100% | 100% | 0% | 0% | 100% | 97% | 0% | 0.0% |
| **10** | **100%** | **100%** | **10%** | **0%** | **100%** | **100%** | **0%** | **0.0%** |
| 14 | 100% | 100% | 20% | 0% | 100% | 100% | 0% | 0.0% |
| 16 | 100% | 100% | 37% | 0% | 100% | 100% | 7% | 0.0% |
| 18 | 100% | 100% | 57% | 0% | 100% | 100% | 10% | 0.7% |
| 20 | 100% | 100% | 80% | 3% | 100% | 100% | 10% | 1.6% |

Full 0–20 table and medians in `evaluation/INTEGRITY_RESULTS.md`.

## Acceptance criteria

| Requirement | Status | Evidence |
| --- | --- | --- |
| Checks are pure functions in `src/saakshi/integrity/`, thresholds in `config/integrity.yaml` | met | `checks.py`, `config/integrity.yaml`, `test_config_thresholds_are_loaded_from_yaml` |
| `clip_reused_elsewhere` (same sha256, other inspection) | met | `test_same_file_in_another_inspection_is_flagged`, API reuse test |
| `frame_near_duplicate_elsewhere` (best match, distance, both frame IDs) | met | `test_exact_duplicate_frame...`, `test_resized_near_duplicate_is_flagged`; evidence carries both IDs and distance |
| `media_reused_across_components` (same file or near-duplicate, same inspection) | met | `test_same_file_under_two_components_is_flagged`, `test_near_duplicate_under_two_components_is_flagged` |
| `capture_time_missing` / `after_upload` / `too_old` | met | three unit tests + boundary (4 min grace) test |
| `clip_too_short` (under 3 s, info) | met | `test_short_clip_is_flagged_and_photos_are_not` |
| `component_missing` (config list) | met | `test_missing_required_components_are_flagged`, API test |
| Brute-force note with scaling limit | met | `INTEGRITY_RESULTS.md` "Scaling limit" |
| `integrity_flags` table with all listed columns | met | `store.py` schema |
| Re-run after upload, after extraction and on POST; replaces open, keeps acknowledged | met | hooks in `routes.py`; `test_acknowledged_flag_survives_a_rerun` |
| `GET /inspections/{id}/integrity` | met | routes + tests |
| `PATCH /integrity-flags/{id}` needs reviewer + reason, logs an event | met | `test_acknowledging_requires_a_reason_and_a_reviewer`, event assertion |
| Dashboard `integrity_warnings`; `flagged` relabelled | met | `store.counts()`, `DashboardScreen.tsx`, API test asserts the two counts differ |
| Benchmark script + `INTEGRITY_RESULTS.md`, synthetic mode < 60 s | met | 0.7 s; table above |
| UI panel with severity, explanation, side-by-side thumbnails, distance, acknowledge | met (not viewed in a browser) | `IntegrityPanel.tsx`; thumbnails use `thumb=1` |
| "Possible reuse — check", no "fraud"/"fake" | met | `REUSE_WORDING`; report and web forbidden-word tests |
| Report section 9 lists flags with the fixed note | met | template, `test_integrity_flags_never_block_review_assessment_or_the_report` |
| Flags never block `/assess` or report generation | met | same API test |
| Threshold picking justified | met | `INTEGRITY_RESULTS.md` "Chosen threshold" (T = 10) |

## Deviations from spec and why

1. **Branch stacked on SPEC-005.** The spec bases this work on `main` after PR #5
   is merged, but #5 is still open (reviewed PASS). `main` has no report template,
   so section 9 could not be implemented there. `task/006-integrity-checks` was
   created from `main` and then merged `task/005-evidence-report` in; PR #6 into
   `main` will show the SPEC-005 commits until #5 merges, after which it shows
   only SPEC-006.
2. **Identical frames get two flags.** A byte-identical reused photo raises both
   `clip_reused_elsewhere` and `frame_near_duplicate_elsewhere` (distance 0). The
   spec defines the near-duplicate check without excluding identical files; both
   are kept because they answer different questions (file reuse vs visual match).
3. **One flag per component pair for cross-component reuse.** Rather than one
   flag per matching frame, the best-matching pair per unordered component pair is
   reported, so a repeated clip does not produce dozens of identical warnings.
4. **Explanations are stored in English.** Flag labels, severities and statuses
   are translated in the Sinhala report; the explanation sentence stays English
   (it is a stored, deterministic string). Translating it would need another
   model call, which the spec only asks for on observation descriptions.
5. **Acknowledged flags persist even if the media is replaced.** The spec says
   re-running keeps acknowledged ones; a later clip replacement can therefore
   leave an acknowledged flag whose frame no longer exists (its thumbnail would
   not load). Not deleted, to keep the audit trail honest — flagged as an open
   question.
6. **EXIF timestamps have no timezone and are treated as UTC.** Video
   `creation_time` from ffprobe is UTC. A camera set to local time (UTC+5:30)
   can therefore look up to 5.5 hours late and trip the 5-minute rule. Documented
   in `checks.parse_time` and here.
7. **`capture_time_missing` fires for almost every browser photo**, because
   browsers strip EXIF. That is the honest result the spec asks for, but expect
   it as permanent info-level noise on photo captures.
8. **Clips uploaded before this change have no stored duration/creation_time**,
   so they report `capture_time_missing` and skip `clip_too_short` rather than
   guessing. New uploads store both.
9. **Schema change is additive.** `SCHEMA_VERSION` 2 -> 3, table created with
   `CREATE TABLE IF NOT EXISTS`; existing databases gain the table on start.
10. **The panel is on the Review and Capture screens** (with the dashboard
    badge). The assessment and result screens were left alone to keep the change
    small.
11. **Benchmark numbers are synthetic.** The lead's staged frames can be passed
    with `--images`; flat synthetic shapes are easier for pHash than real
    footage, so detection on real frames may be lower.
12. **Threshold T = 10** is a working value from the benchmark, not an official
    or forensic threshold; it lives in `config/integrity.yaml` and the justification
    is in `evaluation/INTEGRITY_RESULTS.md`.

## Open questions / risks

- **PR #5 must merge before/with #6**; otherwise #6 carries SPEC-005's diff.
- **Stale acknowledged flags** (deviation 5): should an acknowledged flag be
  retired when its media is replaced? The spec only says to keep acknowledged
  ones.
- **Crop 25% and re-filmed copies are effectively undetected** (0% at T = 10).
  If the committee needs those, the next step is a different descriptor (e.g.
  ORB/keypoint matching) or a lower-resolution grid — pHash alone will not do it.
- **Sinhala labels for the new integrity keys** need native-speaker review, as do
  the other `si.json` strings.
- **UI not viewed**: the panel compiles and the API is tested, but nobody has
  opened it in a browser yet.
- **Performance**: full cross-inspection comparison after every upload will not
  scale past a few hundred inspections (see `INTEGRITY_RESULTS.md`).
