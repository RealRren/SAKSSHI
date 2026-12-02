# SPEC-003: Inspection backend (store + API + review audit)

Branch: `task/003-inspection-backend` | Report: `freebuff-tasks/reports/003-report.md` | PR into `main`
Base: `main` after PRs #1 and #2 are merged.
Read first: `AGENTS.md`, `docs/03_MVP_SPEC.md` (pipeline steps 1-7), `claude-handoff/PROJECT_STATE.md` (decisions D1-D9).

## Goal
A local FastAPI service that runs one inspection end to end:
create → upload a clip per component → extract + recheck (SPEC-001 code) → officer review with an audit trail → officer-entered assessment input → rules engine (SPEC-002 code).
No UI (that's SPEC-004). It must work the same if we pivot from video clips to still photos (see the last section).

## Stack
FastAPI + uvicorn + stdlib `sqlite3` (no ORM). Add dependencies `fastapi`, `uvicorn`, `python-multipart`; dev: `httpx` for TestClient.
Data directory: env `SAAKSHI_DATA_DIR` (default `./data/raw`, already gitignored). SQLite file and uploaded media go there.
Prototype identity: header `X-Reviewer` (a non-empty string) is required on all write and frame-view requests. Note in the README that this is not real authentication.

## Data (tables)
- `inspections`: id, household_ref (pseudonymous; reject anything that looks like a Sri Lankan NIC: 9 digits+V/X or 12 digits), gn_division, building_type, language (si|ta|en), status (`draft|captured|extracted|in_review|assessed`), created_at
- `clips`: id, inspection_id, component, path, sha256, metadata_json, uploaded_at (one active clip per component; re-upload replaces it and logs an event)
- `frames`: frame_id, clip_id, t_ms, path, sha256, phash
- `observations`: id, inspection_id, component, payload_json (Observation), source (`model|officer`), recheck_json, review_status (`proposed|unverified|accepted|edited|rejected|officer_added`), model, prompt_sha256
- `rejected_observations`: id, inspection_id, payload_json, reason (from grounding validation)
- `assessment_inputs`: inspection_id, payload_json (`AssessmentInput`), updated_by, updated_at
- `assessments`: id, inspection_id, result_json (`AssessmentResult`), ruleset_id, created_by, created_at (append-only snapshots)
- `events`: id, inspection_id, actor, action, target, before_json, after_json, at (append-only audit log)

## API
| Method | Path | Behaviour |
| --- | --- | --- |
| POST | /inspections | create |
| GET | /inspections?status= | list for the dashboard (id, household_ref, status, counts of proposed/unverified/flagged) |
| GET | /inspections/{id} | full detail: clips, observations, latest assessment |
| POST | /inspections/{id}/clips | multipart `component` + `file`; stores the file, extracts frames, saves the frame index |
| POST | /inspections/{id}/components/{c}/extract | runs extraction + validation + recheck synchronously; stores valid observations (`proposed`, or `unverified` if recheck ≠ yes) and rejected ones |
| GET | /frames/{frame_id} | returns the JPEG; **records a `frame_viewed` event for X-Reviewer** |
| PATCH | /observations/{id} | `{action: accept|edit|reject, edits?, reason?}`; reason is required for edit and reject |
| POST | /inspections/{id}/observations | officer adds a missed item; must cite existing frame IDs of that component (reuse `validate_frame_ids`); status `officer_added` |
| PUT | /inspections/{id}/assessment-input | officer measurements, materials, component %; validated by `AssessmentInput` |
| POST | /inspections/{id}/assess | runs the rules engine on the stored input; stores a snapshot; returns the result |
| GET | /inspections/{id}/events | audit log |

## Rules the API enforces
1. **D9:** accepting or editing an observation returns 409 unless this reviewer has a `frame_viewed` event for **every** cited frame.
2. Every write creates an `events` row with before/after JSON.
3. The AI never writes `assessment_inputs`. Only the PUT endpoint does, and it requires X-Reviewer.
4. `/assess` returns 409 if any observation is still `proposed` or `unverified`. Everything must be reviewed first.
5. A rejected observation is never deleted.
6. The LLM client is injected through a FastAPI dependency so tests use `FakeClient`. The real client is used only when `GEMINI_API_KEY` is set.

## Tests (offline, FakeClient, tmp data dir)
- Full flow: create → upload the ffmpeg test clip → extract (a fake returns 2 valid and 1 hallucinated observation) → the hallucinated one lands in rejected → view frames → accept one, reject one with a reason → PUT input → assess → result status correct → events contain every step in order.
- Accept without viewing the frame → 409. View only some of the cited frames → 409.
- Assess with pending observations → 409.
- Missing X-Reviewer → 401. NIC-like household_ref → 422.
- An officer-added observation citing a frame from another component → 422.
- Re-uploading a component clip replaces it and logs an event.

## Photo pivot compatibility
Also accept image uploads (`image/jpeg`, `image/png`) on `/clips`. Images **accumulate** per component, up to 10 (unlike a video, which replaces the previous clip). Each image becomes one frame, using the same ID format with idx in upload order and `t_ms = 0`. The rest of the flow must not change. Include one test.

## Out of scope
UI, integrity checks, report generation, real auth, background job queue.
