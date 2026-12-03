# Report 004: web app

- Branch / PR: `task/004-web-app` / https://github.com/RealRren/SAKSSHI/pull/4
- Status: done

## What I built (files)

### Backend additions

- `src/saakshi/api/routes.py`: `GET /health` (`{status, fake_llm}`), `GET /ruleset`,
  `clips[].frame_ids` in the inspection detail, and a re-extract now supersedes
  earlier pending model observations instead of deleting them.
- `src/saakshi/api/ruleset_view.py`: builds the `/ruleset` view from
  `config/rules/ndrsc_drs_10_2026.yaml` (weights per building type, material
  codes plus `permanent`, measurement fields with unit and section, boolean and
  `nbro_*` fields, indicator codes, components, `allowed_outputs`, ruleset id and
  effective date). Nothing is duplicated in Python or in the UI.
- `src/saakshi/store.py`: `superseded` in the review statuses, `supersede_observations()`
  (deletes nothing), `frame_ids_for_clip()`, `superseded` in the dashboard counts.
- `src/saakshi/llm.py`: `CannedClient`, the canned model output used by fake mode.
- `src/saakshi/api/deps.py`: `SAAKSHI_FAKE_LLM=1` -> `CannedClient`; otherwise the
  real Gemini client when `GEMINI_API_KEY` is set.
- `src/saakshi/serve.py`: `python -m saakshi.serve` serves the built `web/dist`
  and the API on one port; a small ASGI middleware strips the `/api` prefix the
  app uses (the Vite dev proxy does the same rewrite).

### Web app (`web/`)

React + TypeScript + Vite, plain CSS, no UI kit. Screens: start (reviewer name +
language), dashboard (filter, counts, new inspection with inline NIC error),
capture (8-component checklist from `/ruleset`, `capture="environment"` file
input, thumbnails, Analyse with progress and a 2-minute timeout message, "Hold
still 3 seconds on any damage"), review (observation cards, cited frames via
`GET /frames/{id}`, Accept disabled until every cited frame has been opened in
this session, edit/reject with a required reason, "Add missed item" from the
component thumbnails, collapsed "Rejected by evidence check"), assessment input
(read-only building type, weights from `/ruleset`, measurements with units and a
"Not measured" option, 3-way Unknown/Yes/No for every boolean, materials from
the ruleset codes plus `permanent`), and result (per-criterion table, overall
status, referral text, s5.I advisory note).

- `web/src/api.ts`: one fetch wrapper that sends `X-Reviewer` on every request,
  FormData uploads without a JSON content type, a 120 s timeout for `/extract`,
  and FastAPI `detail` errors turned into readable messages.
- `web/src/i18n/{en,si}.json`: every UI string; `si.json` carries
  `"_review_status": "needs native speaker review"`.
- `web/src/components/FrameImage.tsx`: frames are fetched with the reviewer
  header and shown from a blob URL (a plain `<img src>` would be a 401).
- `web/vite.config.ts`: dev proxy for `/api` -> `http://127.0.0.1:8000`.

### Tests and scripts

- `tests/api/test_api_service.py`: `/ruleset` shape, health flag, fake mode
  extracting through the canned client, superseded-on-re-extract behaviour.
- `web/src/__tests__/`: Accept disabled until frames viewed, reviewer header on
  every request, unknown `nbro_*` sends `null`, no forbidden words in either
  JSON.
- `scripts/e2e_smoke.py`: one scripted fake-mode run of the whole flow.

## How to run

```bash
# development: API + Vite dev server (proxy)
uvicorn saakshi.api.main:app --host 127.0.0.1 --port 8000
cd web && npm install && npm run dev            # http://127.0.0.1:5173

# one port (what the demo uses)
cd web && npm install && npm run build && cd ..
python -m saakshi.serve --port 8000             # http://127.0.0.1:8000

# test mode: canned model output, no API key, never for the demo
SAAKSHI_FAKE_LLM=1 python -m saakshi.serve --port 8123

# end-to-end smoke (needs ffmpeg on PATH)
SAAKSHI_FAKE_LLM=1 .venv/Scripts/python scripts/e2e_smoke.py
```

## Tests (command + pass/fail counts, paste summary)

`python -m pytest` (with ffmpeg on PATH, Windows venv):

```
........................................................................ [ 48%]
........................................................................ [ 96%]
......                                                                   [100%]
150 passed in 11.47s
```

New in this PR: `tests/api/test_api_service.py` (4 tests). Without ffmpeg the
frame-dependent tests skip; the API suite itself still runs
(`pytest tests/api` -> 14 passed).

`cd web && npm test`:

```
 ✓ src/__tests__/api.test.ts (3 tests) 4ms
 ✓ src/__tests__/strings.test.ts (4 tests) 2ms
 ✓ src/__tests__/assessment.test.tsx (2 tests) 423ms
 ✓ src/__tests__/review.test.tsx (2 tests) 725ms

 Test Files  4 passed (4)
      Tests  11 passed (11)
```

`cd web && npm run build` -> `tsc --noEmit` clean, `vite build` wrote
`dist/index.html`, one CSS and one JS bundle.

`SAAKSHI_FAKE_LLM=1 .venv/Scripts/python scripts/e2e_smoke.py` (ffmpeg on PATH):

```
ok  health reports fake_llm=true
ok  inspection created (201)
ok  clip uploaded (201)
ok  6 frames extracted
ok  analyse ran (200)
ok  1 grounded observation(s) stored
ok  1 ungrounded claim(s) rejected
ok  frame insp-34f7915c1b-walls-0000 opened
ok  frame served as an image
ok  observation accepted (200)
ok  assessment input stored (200)
ok  assessment ran (200)
ok  overall status is a ruleset status: needs_measurement

PASS: insp-34f7915c1b assessed as needs_measurement
```

## Acceptance criteria (each: met / not met + evidence)

| Criterion | Result | Evidence |
| --- | --- | --- |
| All pytest and Vitest tests pass; summaries pasted | met | 150 passed (pytest), 11 passed (Vitest), summaries above |
| `python -m saakshi.serve` runs app + API on one port | met | Served `web/dist` on 127.0.0.1:8123 with `SAAKSHI_FAKE_LLM=1`; `/api/health` -> `{"status":"ok","fake_llm":true}`, `/` -> 200 |
| Screenshots of every screen at phone width in the report | met | `docs/screenshots/01-start.png` .. `06-result.png`, 390x844 viewport, synthetic data seeded through the API |
| No hard-coded thresholds, codes or weights in `web/` | met | Building types, weight keys and percentages, material codes, indicator codes, measurement fields/units/sections, boolean fields and statuses all come from `GET /ruleset`; the JSON files only hold labels |

The screenshots were taken in the local browser against the demo server. The
review screen was exercised by hand (opening cited frames enabled Accept), and
the result screen shows the s5.I advisory note. Everything else on the screens
was read, not clicked through one interaction at a time.

Screens: start, dashboard, capture (roof thumbnails + Analyse), review (walls
observation with its cited frame and Accept enabled), assessment input (weights
with the advisory note), result ("Needs measurement", referral, per-criterion
table).

## Deviations from spec and why

1. **Base branch.** The spec says "base `main` after PR #3 is merged". PR #3 is
   still open (reviewed PASS), so this branch starts at `origin/main` and merges
   `origin/task/003-inspection-backend`. The PR diff therefore still contains the
   SPEC-003 files; after #3 merges, rebasing this branch onto `main` leaves only
   the SPEC-004 changes.
2. **`clips[].frame_ids` in the inspection detail.** The capture and "add missed
   item" screens need frame IDs for thumbnails, and the detail response only had
   per-clip frame counts. Adding the IDs to the existing response was smaller
   than a new endpoint; no existing field changed.
3. **`/health` and `/ruleset` need no `X-Reviewer`.** They return no household
   data; requiring a header would break the pre-login start screen.
4. **`superseded` also appears in the dashboard counts** (one extra key), so the
   UI can show how many earlier proposals a re-run replaced.
5. **The canned client emits one deliberately ungrounded claim** so the
   "Rejected by evidence check" section is visible in test mode. It never
   satisfies a criterion; fake mode must not be used for the demo.
6. **Language choices.** The dashboard's capture-language select offers `si`,
   `ta` and `en` (the API accepts all three), but only `en` and `si` UI
   dictionaries exist; Tamil UI strings were the stretch item and are not done.
7. **Sinhala is machine-drafted** and flagged in `si.json`; a native speaker has
   not reviewed it.
8. **`web/dist` is gitignored.** `python -m saakshi.serve` tells you to run
   `npm run build` if the build is missing; it never serves source.
9. **The result screen also shows the weighted damage percent** with the
   ruleset's advisory note, because the engine already returns it and it is the
   number the s5.I criterion reads.
10. **Codes without a translation are humanised** (`wall_cracking_or_spalling`
    -> "Wall Cracking Or Spalling") rather than dropped; the component, field and
    criterion statuses do have translations.
11. **The review screen opens on the first component that has observations**
    (previously the first component with media), so the reviewer is not shown an
    empty list when another component has work waiting.
12. **Dev proxy target is fixed** to `http://127.0.0.1:8000` (no env override) to
    keep the config typecheckable without Node type definitions.
13. **Superseded rows are hidden behind a checkbox** in the review screen instead
    of being removed from the payload; `/assess` ignores them.

## Open questions / risks

- `GET /frames/{id}` logs a view, and thumbnails are frames, so loading the
  capture or "add missed item" grid already counts as viewing those frames for
  D9. That follows the spec (thumbnails on both screens), but it does soften D9
  slightly: an officer could accept after seeing only thumbnails. Should frame
  views from thumbnails be logged as a separate event, or thumbnails be served
  without logging?
- Should superseded observations be deletable/hidden entirely after a while?
  They are kept for the audit trail and counted in the dashboard.
- `insufficient_evidence` is still never emitted by the engine (carried over from
  the SPEC-003 questions), so the UI has a label for it that never appears.
- 5.I's interpretation is still unresolved; both the assessment and result
  screens show "advisory: interpretation unresolved" rather than hiding it.
- The screenshots use a canned fake-mode server; the red TEST MODE banner is
  visible in all of them, so they cannot be mistaken for real model output.
