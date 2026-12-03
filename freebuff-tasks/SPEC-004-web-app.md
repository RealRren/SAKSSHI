# SPEC-004: Web app (capture, review, assess) + backend fixes

Branch: `task/004-web-app` | Report: `freebuff-tasks/reports/004-report.md` | PR into `main`
Base: `main` after PR #3 is merged (rebase if needed; no 001-003 files in this diff).
Read first: `AGENTS.md`, `docs/03_MVP_SPEC.md`, the SPEC-003 API (`src/saakshi/api/`), decisions D1-D9 in `claude-handoff/PROJECT_STATE.md`.

## Goal
A mobile-first web app that a GN can use on a phone browser to run the whole SPEC-003 flow. It's what the demo video will show. Plain and clear beats fancy.

## Stack
React + TypeScript + Vite in `web/`. Use no UI kit, or one small one at most; plain CSS is fine. Tests use Vitest + Testing Library.
In development, the Vite proxy forwards to the API. For the demo, `python -m saakshi.serve` serves the built `web/dist` and the API on one port, so one command runs everything.

## Screens
1. **Start**: the reviewer types their name once. Store it in localStorage and send it as `X-Reviewer` on every request. Language toggle: en / si (Tamil is a stretch).
2. **Dashboard**: inspection list from `GET /inspections` with a status filter and the counts. Includes a "New inspection" form (household_ref, GN division, building type, language). Show an inline error when the API rejects a NIC-like ref.
3. **Capture**: a checklist of the 8 components. For each, add a file input with `accept="video/*,image/*" capture="environment"`, show upload state and thumbnails, and an **Analyse** button that calls `/extract` with a progress state and a sensible timeout message. Show the guidance text "Hold still 3 seconds on any damage".
4. **Review** (per component):
   - Observation cards: indicator, description, visibility, status chip, recheck result and reason.
   - Tapping a card opens its cited frames (via `GET /frames/{id}`, which logs the view).
   - **Accept is disabled until every cited frame has been opened in this session.** Mirror D9 in the UI; the server still enforces it.
   - Edit and Reject require a reason.
   - "Add missed item": pick frames from this component's thumbnail grid, then fill in indicator, description and visibility.
   - Show rejected (ungrounded) claims in a collapsed "Rejected by evidence check" section with the reason.
5. **Assessment input**: the building type is shown read-only.
   - One 0–100 input per component-% weight key, with labels from the ruleset.
   - Measurement fields with units, each with a "Not measured" option (sends `null`).
   - Every `nbro_*` boolean is a **3-way choice: Unknown / Yes / No** (D8).
   - Wall and roof materials come from the ruleset codes plus "permanent".
6. **Result**: the per-criterion table (section, status, explanation), the overall status, and the **referral text shown prominently**.
   - Status labels are "Criterion met / Not met / Needs measurement / Needs NBRO certificate". Never "eligible", "approved", "safe", or an amount.
   - Show the s5.I result with an "advisory: interpretation unresolved" note.

## Backend additions
- `GET /ruleset`: from the YAML, return the weight keys per building type, material codes, measurement fields with units and sections, the nbro fields, `allowed_outputs`, and the ruleset id and effective date. The UI must not hard-code any of these.
- **Fix from the PR #3 review:** a re-extract marks the earlier pending model observations `review_status = superseded` instead of deleting them. Add `superseded` to the enum. Superseded rows appear in detail and the audit, are hidden in the UI's default view, and don't block `/assess`. Update the tests.
- `SAAKSHI_FAKE_LLM=1` makes the server use `FakeClient`, **for tests and UI development only**. While it's on, `GET /health` reports `fake_llm: true` and the UI shows a red banner "TEST MODE — model output is canned, not real". Never use this mode in the demo.

## i18n
- Put all UI strings in `web/src/i18n/en.json` and `si.json`.
- Sinhala strings may be machine-drafted, but `si.json` must carry `"_review_status": "needs native speaker review"`.
- Codes such as indicator codes stay as codes, each with a translated label.

## Tests
- Vitest:
  - the Accept button stays disabled until all cited frames are viewed
  - the reviewer header is attached to every request
  - nbro Unknown sends `null`
  - no UI string contains "eligible", "approved" or "safe" (scan both JSON files)
- pytest: `/ruleset` shape; the superseded behaviour; fake-mode health flag.
- One scripted end-to-end smoke check (a Python or Playwright script is fine) against fake mode: create → upload the test clip → analyse → view frames → accept → input → assess. Document the command in the report.

## Acceptance
- [ ] All pytest and Vitest tests pass; paste the summaries.
- [ ] `python -m saakshi.serve` runs the app on one port; screenshots of every screen at phone width are in the report (store them under `docs/screenshots/`, synthetic data only).
- [ ] No hard-coded thresholds, codes or weights in `web/`.

## Out of scope
Report/PDF generation (SPEC-005), integrity checks (SPEC-006), real auth, offline mode.
