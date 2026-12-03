# SPEC-005: Evidence report (si/en) + thumbnail fix

Branch: `task/005-evidence-report` | Report: `freebuff-tasks/reports/005-report.md` | PR into `main`
Base: current `main`.
Read first: `AGENTS.md`, `docs/02_OFFICIAL_METHODOLOGY.md`, `docs/03_MVP_SPEC.md` (step 9), D1-D10 in `claude-handoff/PROJECT_STATE.md`.

## Goal
Produce the committee-ready **evidence pack**, the main output of Saakshi. It's a deterministic report built from stored data, in Sinhala or English, and printable to PDF from the browser (D10).

## 1. Fix first: thumbnails must not count as views (D9)
- `GET /frames/{id}?thumb=1` returns a downscaled JPEG (longest side 320 px) and **does not** log `frame_viewed`.
- Only the full-size view logs a view. Grids and cards use `thumb=1`. The full view opens in a modal or lightbox.
- Tests: fetching thumbnails of every cited frame still leaves Accept → 409 (API) and the Accept button disabled (Vitest).

## 2. Report generation (backend)
- `POST /inspections/{id}/reports {lang: si|en}`:
  - Returns 409 unless an assessment snapshot exists and nothing is `proposed` or `unverified`.
  - Renders HTML from a **Jinja2 template**. This adds the `jinja2` dependency; autoescape on.
  - Stores an immutable row in a new table: `reports` (id, inspection_id, version, lang, assessment_id, html_sha256, html, created_by, created_at).
  - Logs `report_generated`.
  - Regenerating creates the next version; earlier versions are never overwritten.
- `GET /reports/{id}` returns the stored HTML exactly as stored. `GET /inspections/{id}/reports` lists the versions.
- Images are embedded as data URIs (cited frames as thumbnails, 320 px), so the HTML file is self-contained.

## 3. Report contents (in this order)
1. Title "Housing damage evidence report", with report id, version, generated time (Asia/Colombo) and the HTML SHA-256 in the footer of every printed page.
2. Case: household_ref (pseudonymous), GN division, building type, inspection date, reviewer name(s).
3. **Referral box:** the fixed referral text, plus "This report records evidence. It does not decide eligibility, compensation or structural safety."
4. Methodology: ruleset id, effective date, source URL, sections applied (5.I, 5.II, 5.III, 5.IV, 5.VI). Note that 5.V weights are advisory.
5. Findings by component. Include only `accepted`, `edited` and `officer_added` observations. Each one shows:
   - indicator label and code, and the description
   - visibility (visible / needs measurement)
   - cited frame thumbnails, with frame ID, timestamp and short sha256 (first 12 characters)
   - who reviewed it, and the edit reason if it was edited
6. Not used as findings (shown as counts with a short list): rejected by the evidence check (with reason), rejected by the officer (with reason), superseded.
7. Criteria table from the assessment snapshot: section, status label, explanation. Show the s5.I weighted % with "advisory; interpretation unresolved".
8. Measurements and documents entered: field, value or "not measured", unit, who entered them and when.
9. Integrity checks: the placeholder "Not run in this version" (SPEC-006 fills this in).
10. Open policy notes: Q5 (meaning of 65%) and Q7 (1/150 vs 0.0067), each one line.
11. Sign-off block with blank lines: Prepared by (GN) name/signature/date; Technical Officer; Divisional Valuation Committee.

## 4. Language
- Template labels come from `src/saakshi/report/i18n/{en,si}.json`. Tamil (`ta`) is a stretch.
- Observation descriptions are stored in English. For `lang=si`:
  - translate descriptions with Gemini in one batched call, structured output, traced
  - print the Sinhala text **with the English original below it**
  - label it "Machine translation (Gemini) — check against the English"
  - in fake mode, use canned translations
  - if translation fails, print English only with a note. Never block the report.
- Fonts: bundle **Noto Sans Sinhala** and **Noto Sans Tamil** (OFL) under `web/public/fonts/` with their `OFL.txt`, embedded or linked so the stored HTML renders offline.

## 5. Web
- On the Result screen:
  - a "Generate report" button with an si/en choice
  - a list of report versions
  - an "Open" link that opens the stored HTML in a new tab
- Print CSS: A4, readable 11 pt body, no UI chrome, page breaks between components where needed. The browser's "Save as PDF" is the PDF route.

## Tests
- pytest:
  - 409 before assessment and while anything is pending
  - every accepted/edited/officer_added observation appears with its frame IDs
  - rejected and superseded observations never appear in the Findings section
  - the stored hash equals sha256 of the stored HTML
  - regenerating gives version 2 and leaves version 1 unchanged
  - the `si` report uses si labels and shows the English originals
  - translation failure still produces a report
  - the report text contains none of "eligible", "approved", "safe", "compensation amount"
  - `report_generated` event logged
- Vitest: thumbnail fetches don't enable Accept; the report button is hidden until an assessment exists.
- Add a screenshot of both the en and si reports (synthetic data) to `docs/screenshots/`. Also print one to PDF and attach a page image.

## Out of scope
Integrity checks (SPEC-006), server-side PDF, digital signatures.
