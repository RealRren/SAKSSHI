# SPEC-006: Integrity checks (flags, benchmark, report section)

Branch: `task/006-integrity-checks` | Report: `freebuff-tasks/reports/006-report.md` | PR into `main`
Base: `main` after PR #5 is merged.
Read first: `AGENTS.md`, `docs/05_TEST_PLAN.md` (Integrity row), `docs/03_MVP_SPEC.md` step 8.

## Goal
Flag reused or suspicious evidence for the officer and the committee. Flags are **information, not verdicts**: they never block a step, and they never say "fraud". Be explicit everywhere that this is **not forensic-grade**.

## Checks (pure functions in `src/saakshi/integrity/`; thresholds in `config/integrity.yaml`)
| Code | Check | Severity |
| --- | --- | --- |
| `clip_reused_elsewhere` | same clip/photo file sha256 in another inspection | warning |
| `frame_near_duplicate_elsewhere` | a frame within pHash Hamming ≤ T of a frame in **another** inspection (report the best match, distance, both frame IDs) | warning |
| `media_reused_across_components` | the same file sha256, or a near-duplicate frame, under two components of the **same** inspection | warning |
| `capture_time_missing` | video `creation_time` / image EXIF `DateTimeOriginal` absent | info |
| `capture_time_after_upload` | capture time later than upload time + 5 min | warning |
| `capture_time_too_old` | capture time more than N days (config, default 3) before the inspection was created | warning |
| `clip_too_short` | video under 3 s | info |
| `component_missing` | a required component (config list, default: roof, walls, foundation, floor) has no media | info |

- Brute-force pHash comparison is fine for the prototype. Note the scaling limit in the report.
- Flags are stored in a new table `integrity_flags` (id, inspection_id, code, severity, component, evidence_json, explanation, status `open|acknowledged`, ack_by, ack_reason, created_at).
- Checks re-run after every upload and after extraction, plus on `POST /inspections/{id}/integrity`. Re-running replaces open flags and **keeps acknowledged ones** (match on code + evidence).
- `GET /inspections/{id}/integrity`.
- `PATCH /integrity-flags/{id} {reason}` acknowledges a flag. It requires `X-Reviewer` and a reason, and logs an event.
- Dashboard: add a separate `integrity_warnings` count (open warnings). The existing `flagged` (rejected claims) keeps its meaning but gets the UI label "Rejected by evidence check".

## Benchmark (`evaluation/integrity_bench.py` → `evaluation/INTEGRITY_RESULTS.md`)
- Input: `--images <folder>` holding any non-private source images. The lead will use frames from the staged clips; nothing from that folder is committed. Without the argument, the script generates 30 synthetic images (seeded random shapes and textures).
- For each source, make these variants: exact copy, resize 50%, crop 10%, crop 25%, JPEG q=50, brightness +20%, and a **re-filmed simulation**: perspective warp of 5° plus mild blur.
- Negatives: every pair of *different* sources.
- For thresholds T = 0…20, report the detection rate per variant type and the false-alarm rate on negatives. Pick the default T in `config/integrity.yaml` and justify it in the results file.
- **Report honestly** where pHash fails. Crop 25% and re-filmed copies are expected to be weak; say so. Don't tune to hide it.

## UI
- Inspection screens get an "Integrity" panel: flag list with severity, explanation, and evidence thumbnails (thumb=1) side by side with the matched frame and the distance. Each flag has an Acknowledge action with a reason.
- The dashboard shows the new count as a badge.
- Wording: "Possible reuse — check", never "fraud" or "fake". Add both terms to the forbidden-word test.

## Report
Replace section 9's placeholder with the list of flags: code label, severity, explanation, status, and acknowledgement reason/by. Add the fixed note "Automated similarity checks; not forensic analysis. Flags require human judgement."

## Tests
- Unit tests, one per check, including an exact duplicate, a resized near-duplicate and an unrelated pair.
- Missing EXIF gives `capture_time_missing`. Future and old capture times give the right flags.
- Re-running checks keeps acknowledged flags.
- PATCH without a reason → 422.
- The report lists the flags.
- Flags never block `/assess` or report generation.
- The forbidden-word test covers "fraud" and "fake".
- Benchmark runs in synthetic mode in under 60 s; paste its table into the report.

## Out of scope
Deepfake/manipulation forensics, GPS checks (browsers strip location; revisit later), cross-device fingerprinting.
