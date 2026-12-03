# Report 003: inspection backend

- Branch / PR: `task/003-inspection-backend` / https://github.com/RealRren/SAKSSHI/pull/3
- Status: done

## What I built (files)

| File | Contents |
| --- | --- |
| `src/saakshi/store.py` | Stdlib `sqlite3` schema + queries: `inspections`, `clips`, `frames`, `observations`, `rejected_observations`, `assessment_inputs`, `assessments`, `events`. One connection per request; no ORM. |
| `src/saakshi/api/deps.py` | `SAAKSHI_DATA_DIR` resolution (default `./data/raw`), per-request `Store`, `X-Reviewer` dependency (401 when missing), injected `LLMClient` (503 unless `GEMINI_API_KEY` is set). |
| `src/saakshi/api/routes.py` | All endpoints from the spec, plus the review-state transitions, D9 check and audit events. |
| `src/saakshi/api/main.py` | `create_app(data_dir=None)` (creates schema/media/traces dirs) and `app` for `uvicorn saakshi.api.main:app`. |
| `tests/api/conftest.py`, `helpers.py` | tmp data dir + app factory, `FakeClient` dependency override, request builders. The ffmpeg clip comes from the existing session fixture in `tests/conftest.py`. |
| `tests/api/test_inspection_flow.py` | Full flow, D9 refusals (never viewed / partly viewed), reject is final, edit validation, pending-assessment refusal, event order. |
| `tests/api/test_api_validation.py` | Missing `X-Reviewer` -> 401 on every write + frame view, NIC-like `household_ref` -> 422, unknown building type/status -> 422, officer observation citing another component -> 422 and the accepted case. |
| `tests/api/test_api_media.py` | Video re-upload replaces the component clip and logs `clip_replaced`; photos accumulate with upload-order frame IDs and `t_ms = 0`; 11th photo -> 409. |
| `README.md` | "Inspection backend" section: run command, data dir, and that `X-Reviewer` is a **prototype identity, not authentication**. |
| `pyproject.toml` | `fastapi`, `uvicorn`, `python-multipart`; dev `httpx`. |

## How to run

```bash
pip install -e ".[dev]"
uvicorn saakshi.api.main:app --host 127.0.0.1 --port 8000   # interactive docs at /docs
python -m pytest                                           # offline, FakeClient, no API key
```

Data: `SAAKSHI_DATA_DIR` (default `./data/raw`, already gitignored) holds
`saakshi.db`, `media/<inspection>/<component>/…` and `traces/<inspection>.jsonl`
(one JSONL line per model call, as SPEC-001 does). Extraction uses
`config/models.yaml` and the real Gemini client only when `GEMINI_API_KEY` is set.

## Tests (command + pass/fail counts)

`python -m pytest` (project `.venv`, Python 3.14.8, ffmpeg on PATH):

```
146 passed in 10.78s
```

`python -m pytest tests/api` -> `10 passed`.

Without ffmpeg on PATH the run is `136 passed, 10 skipped`: the 5 existing frame
tests plus the 5 API tests that need the generated test clip skip, as designed.
No API test uses the network or an API key (`FakeClient` via
`app.dependency_overrides[get_llm_client]`).

Manual smoke (documented command, temp data dir):

```
uvicorn saakshi.api.main:app --host 127.0.0.1 --port 8123
POST /inspections            -> 201 {"id":"insp-4276e1db7b", ... "status":"draft"}
GET  /inspections?status=draft -> 200, one row with counts
POST /inspections (no header) -> 401
```

## Acceptance criteria (each: met / not met + evidence)

| Spec item | Status | Evidence |
| --- | --- | --- |
| FastAPI + uvicorn + stdlib `sqlite3`, no ORM; deps added | met | `pyproject.toml`, `store.py`, `api/main.py` |
| `SAAKSHI_DATA_DIR` (default `./data/raw`); SQLite + media there | met | `deps.resolve_data_dir`, smoke run |
| `X-Reviewer` required on all writes and frame views | met | `deps.require_reviewer`; `test_missing_reviewer_is_401` covers create, frame view, assessment input, PATCH, assess, officer add |
| All eight tables with the specified columns | met | `store.SCHEMA` (plus a few extra columns, below) |
| `POST /inspections` create | met | flow test |
| `GET /inspections?status=` with proposed/unverified/flagged counts | met | flow test asserts the exact counts dict; unknown status -> 422 |
| `GET /inspections/{id}` full detail incl. latest assessment | met | flow test |
| `POST /inspections/{id}/clips` multipart, extract frames, save index | met | 6 frames for the 3 s test clip; `frames_index.json` written by `extract_frames` |
| `POST …/components/{c}/extract` synchronously runs extract + validation + recheck | met | flow test: 1 hallucinated claim -> `rejected_observations`, 2 valid -> `proposed` (recheck yes) / `unverified` (recheck no) |
| `GET /frames/{id}` returns the JPEG and logs `frame_viewed` | met | flow test checks bytes' media type and the events list |
| `PATCH /observations/{id}` accept/edit/reject, reason required for edit/reject | met | flow + edit test (missing reason -> 422) |
| `POST /inspections/{id}/observations` officer add, cites existing component frames, `officer_added` | met | `test_officer_added_observation_must_cite_this_component` |
| `PUT …/assessment-input` validated by `AssessmentInput`, stores payload | met | flow test; invalid payloads -> 422 (model validation) |
| `POST …/assess` stores a snapshot, returns the result, 409 while pending | met | flow test (result status `criterion_met`), pending refusal test |
| `GET …/events` | met | flow test asserts the exact action sequence |
| D9: accept/edit 409 unless every cited frame viewed by this reviewer | met | flow test: never viewed -> 409, only one of two cited frames -> 409 |
| Every write creates an `events` row with before/after JSON | met | `store.add_event` in every handler; flow test asserts the order |
| AI never writes `assessment_inputs`; only PUT does | met | only `put_assessment_input` calls `set_assessment_input` |
| Rejected observations never deleted | met | no delete path; PATCH on a rejected row -> 409 and the row still appears in detail |
| LLM client injected; real client only with `GEMINI_API_KEY` | met | `deps.get_llm_client` + `get_llm_client` override in `tests/api/conftest.py` |
| Full-flow test (2 valid + 1 hallucinated, review, assess, events in order) | met | `test_inspection_flow.py::test_full_flow` |
| Accept without viewing / partly viewed -> 409 | met | same test |
| Assess with pending -> 409 | met | same test |
| Missing `X-Reviewer` -> 401; NIC `household_ref` -> 422 | met | `test_api_validation.py` |
| Officer observation citing another component's frame -> 422 | met | `test_officer_added_observation_must_cite_this_component` |
| Re-upload replaces the clip and logs an event | met | `test_video_reupload_replaces_clip_and_logs_event` |
| Photo pivot: JPEG/PNG accumulate to 10, one frame each, upload-order idx, `t_ms = 0`, rest unchanged; one test | met | `test_photos_accumulate_with_upload_order_ids` (also extracts from the photos), `test_photo_limit_is_ten_per_component` |
| No UI / integrity / report generation / real auth / job queue | met | none added |

## Deviations from spec and why

1. **Base branch.** PR #1 and PR #2 are still open, so `main` does not contain the
   SPEC-001/002 code. As with SPEC-002, this branch starts at `origin/main` and
   merges `origin/task/002-rules-engine` (commit `8f031cd`), so PR #3's diff
   contains the 001/002 files until those PRs merge. Rebase onto `main` afterwards
   if you want the diff to show SPEC-003 only.
2. **Extra columns** (the spec's tables are all present):
   `clips.media_kind` and `clips.active` (photo accumulation vs one active video,
   replacement without deleting audit rows), `observations.reviewer`,
   `reviewed_at`, `review_reason` (the MVP spec's stored extra fields),
   `rejected_observations.component` and `created_at`.
3. **Photos vs video per component.** Photos accumulate; uploading a video for
   that component replaces all of its clips (including photos) and logs
   `clip_replaced`. Uploading a photo when a video is stored switches the
   component to photos (old clips retired, logged). The spec only defines the
   two cases separately; this defines the mix. The 11th photo -> 409 with a
   message pointing at video replacement.
4. **Re-running extraction supersedes pending model claims.** Before a new run,
   model observations for that component still `proposed`/`unverified` are
   deleted (their ids go into the event's `before`). `accepted`, `edited`,
   `rejected` and `officer_added` rows are never touched. Otherwise repeated
   extract calls would duplicate claims.
5. **`/assess` returns `{assessment_id, result}`** because `AssessmentResult` has
   no id field; the result itself is unchanged and comes straight from the SPEC-002
   engine.
6. **`PUT …/assessment-input` rejects a `building_type`** that differs from the
   inspection's (422). The spec does not say; this stops the rules input
   contradicting the inspection record.
7. **`flagged`** in the list endpoint is the count of rejected observations (the
   spec names the field but not its definition).
8. **Status transitions.** Create -> `draft`; first clip/photo -> `captured`;
   extract -> `extracted`; any review action or officer add -> `in_review`;
   assess -> `assessed`. Not specified beyond the enum.
9. **Accepted upload types**: `image/jpeg`, `image/png`, `video/mp4`,
   `video/quicktime`, `video/webm`; anything else -> 415. The spec only names the
   image types.
10. **Officer-added observations do not require prior frame views** (D9 covers
    accept/edit only, per the spec). Officer additions are still validated
    against the component's frame index.
11. **Recheck uses `config/models.yaml`'s `extraction` model**, as the SPEC-001
    CLI does; no new config key was added. The tracer writes
    `<data_dir>/traces/<inspection>.jsonl`.
12. **`GET /frames/{id}`** would log an event with an empty inspection id only if
    a frame row were orphaned; the FK makes that impossible in practice.

## Open questions / risks

1. Is superseding pending model observations on re-extract acceptable, or should
   the old claims stay in the review list (marked superseded) for the audit?
2. Should switching a component between video and photos require an explicit
   confirmation instead of silent replacement? (Currently only the event records it.)
3. Does D9 also apply to officer-added observations (a reviewer adding a claim
   they did not frame-view), or is that unnecessary because it is their own claim?
4. `insufficient_evidence` and `refer_to_divisional_valuation_committee` remain
   allowed but are never emitted by the engine (unchanged from SPEC-002).
5. `X-Reviewer` is a header string with no authentication or authorisation: any
   caller can claim any reviewer name, and any reviewer can read any inspection.
   Fine for the prototype; must be replaced before any real deployment.
6. SQLite is single-file, single-process friendly. No locking strategy beyond
   SQLite's own; concurrent officers on one instance were not tested.
