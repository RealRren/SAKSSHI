# Report 005: evidence report

- Branch / PR: `task/005-evidence-report` / https://github.com/RealRren/SAKSSHI/pull/5
- Status: done

## What I built (files)

Thumbnail fix (D9):

- `src/saakshi/api/routes.py` — `GET /frames/{id}?thumb=1` returns a downscaled
  JPEG (longest side 320 px) from a content-addressed cache in
  `SAAKSHI_DATA_DIR/thumbs/` and **does not** write a `frame_viewed` event. Only
  the full-size view does.
- `web/src/api.ts`, `web/src/components/FrameImage.tsx` — `frameUrl`/`fetchFrameBlob`
  take `thumb`; `FrameImage` defaults to the thumbnail.
- `web/src/components/Lightbox.tsx` (new) — full-size frame viewer with
  previous/next; only this load marks a frame viewed.
- `web/src/screens/ReviewScreen.tsx` — cards show thumbnails that open the
  lightbox; Accept stays disabled until every cited frame was opened full-size.

Report generation (backend):

- `src/saakshi/store.py` — new `reports` table (id, inspection_id, report_ref,
  version, lang, assessment_id, html_sha256, html, created_by, created_at,
  unique on inspection+version), `next_report_version`, `add_report`, `report`,
  `reports`; `SCHEMA_VERSION = 2`.
- `src/saakshi/report/__init__.py` (new) — deterministic builder: case block,
  referral box, methodology, findings (accepted/edited/officer_added only),
  "not used as findings" counts, criteria table with the advisory s5.I
  percentage, measurements/documents table, integrity placeholder, Q5/Q7 notes,
  sign-off block; 320 px data-URI thumbnails; embedded fonts; hash finalisation.
- `src/saakshi/report/template.html.j2` (new) — Jinja2 template, autoescaped,
  A4 print CSS, repeating footer with report id, version and HTML SHA-256,
  `break-inside` rules so findings and the sign-off table stay whole.
- `src/saakshi/report/translate.py` (new) — one batched, traced Gemini call for
  Sinhala descriptions; returns `(None, note)` on any failure.
- `src/saakshi/report/i18n/{en,si}.json` (new) — every report label, including
  components, fields and statuses; `si.json` carries `_review_status`.
- `prompts/translate_si_v1.md` (new), `config/models.yaml` (`translation` role),
  `src/saakshi/llm.py` (`CannedClient` answers the translation schema in fake
  mode), `src/saakshi/schemas.py` (`TranslationItem`, `TranslationResponse`),
  `src/saakshi/api/deps.py` (`get_optional_llm_client`: report never blocks on
  the model), `src/saakshi/api/routes.py` (`POST /inspections/{id}/reports`,
  `GET /inspections/{id}/reports`, `GET /reports/{id}`, `report_generated`
  event).
- `pyproject.toml` — `jinja2`.
- `web/public/fonts/` — Noto Sans Sinhala and Noto Sans Tamil woff2 subsets,
  both `OFL.txt` files, and `fonts.json` (family, subset, weight,
  unicode-range). Inlined into `si` reports as data URIs.

Web:

- `web/src/screens/ResultScreen.tsx` — report language choice, Generate report,
  version list with Open links to `/api/reports/{id}`; hidden until an
  assessment exists.
- `web/src/api.ts`, `web/src/types.ts` — `listReports`, `createReport`,
  `reportUrl`, `ReportVersion`.
- `web/src/i18n/{en,si}.json`, `web/src/styles.css` — new strings, lightbox and
  report styles.

Tests, docs:

- `tests/api/test_reports.py` (new, 8 tests), `tests/api/conftest.py` (also
  overrides the optional model client), `tests/test_llm.py` (translation role).
- `web/src/__tests__/review.test.tsx` (lightbox flow, thumbnail-only case),
  `web/src/__tests__/result.test.tsx` (new), `web/src/test/fixtures.ts`
  (`assessedDetail`).
- `docs/screenshots/07-report-en*.png|.pdf`, `08-report-si*.png|.pdf` —
  page images and the printed PDFs, from synthetic data in fake mode.
- `README.md` — "Evidence report" section.

## How to run

```bash
pip install -e .                       # adds jinja2
cd web && npm install && npm run build && cd ..
python -m saakshi.serve --port 8000    # app + API on one port
```

Fake mode for a demo without an API key: `SAAKSHI_FAKE_LLM=1 python -m saakshi.serve`
(canned translations too). Generate a report on the Result screen, or:

```bash
curl -X POST http://127.0.0.1:8000/api/inspections/<id>/reports \
  -H "X-Reviewer: officer-a" -H "Content-Type: application/json" -d '{"lang":"si"}'
curl http://127.0.0.1:8000/api/reports/<report_id> -o report.html   # open, print to PDF
```

## Tests (command + pass/fail counts, paste summary)

```
$ .venv/Scripts/python -m pytest
158 passed in 16.29s

$ cd web && npm test
Test Files  5 passed (5)
     Tests  14 passed (14)

$ cd web && npm run build
✓ built in 329ms        (tsc --noEmit clean)
```

Report tests cover: 409 before assessment and while anything is pending; every
accepted/edited/officer-added observation with its frame IDs in Findings;
rejected and superseded observations absent from Findings; stored hash equals
sha256 of the stored HTML in its hashed form; regeneration gives version 2 and
leaves version 1 byte-identical; `si` labels with English originals beneath;
translation failure still produces a report; no `eligible`/`approved`/`safe`/
`compensation amount` (word-boundary match); `report_generated` logged; listing,
unknown report 404, invalid language 422; thumbnails never satisfy D9; label
files have identical key sets.

Vitest covers: thumbnails of every cited frame leave Accept disabled, the
lightbox flow enables it, and the report section is absent until an assessment
exists (then lists versions, opens `/api/reports/{id}`, and generates in the
inspection's language).

## Acceptance criteria (each: met / not met + evidence)

- §1 Thumbnails don't count as views; 409/disabled Accept remain — **met**.
  `GET /frames/{id}?thumb=1` skips the `frame_viewed` write; pytest
  `test_thumbnails_never_count_as_views`, Vitest "does not enable Accept when
  only thumbnails were loaded".
- §1 Full view in a modal — **met**. `Lightbox.tsx`; thumbnails in grids/cards.
- §2 `POST /inspections/{id}/reports` with `{lang}`; 409 rules; Jinja2; immutable
  `reports` row; `report_generated`; new version per regeneration — **met**.
- §2 `GET /reports/{id}` returns stored HTML exactly; list endpoint — **met**.
- §2 320 px data-URI images — **met** (`image_data_uri`, inlined in the HTML).
- §3 Contents 1–11 in order — **met**; verified in the committed page images.
- §4 Template labels from `src/saakshi/report/i18n/{en,si}.json` — **met**;
  Sinhala printed with the English original and the machine-translation notice;
  canned translations in fake mode; failure prints English with a note — **met**.
- §4 Fonts bundled with OFL under `web/public/fonts/`, inlined for offline HTML
  — **met** (Sinhala/Tamil woff2 + `OFL.txt` + `fonts.json`).
- §5 Result screen: Generate report with si/en, version list, Open link — **met**.
- §5 Print CSS: A4, 11 pt body, no chrome, page breaks — **met**
  (`@page size: A4`, `font: 11pt`, repeating footer, `break-inside` rules).
- Tests as listed — **met** (see above), except where noted under deviations.
- Screenshots of both reports plus a PDF with a page image — **met** (PDF page
  renders; see deviation 9).

## Deviations from spec and why

1. **The HTML hash.** A document cannot contain its own SHA-256. The template
   prints a placeholder token, the digest covers the HTML with that token in
   place, and the token is then replaced by the digest (`finalize_html`). The
   stored digest therefore equals sha256 of the stored HTML with the digest
   swapped back to the placeholder (`canonical_html`), and the footer shows the
   digest. The test asserts exactly this and the rule is documented in
   `src/saakshi/report/__init__.py`.
2. **Findings section lists components that have findings**, then one muted line
   naming the components with none. Listing every empty component as its own
   heading made a four-page report into mostly whitespace; every component is
   still accounted for.
3. **`translation` added as a model role** in `config/models.yaml` and
   `MODEL_KEYS` (model names must come from config). One translation call per
   report generation; no translation cache.
4. **Report reference.** Besides the API's integer report id, each report has a
   display reference `{inspection_id}-R{version:02d}` shown in the title and
   footer.
5. **Booleans and materials** show "Not established" when unset; numeric
   measurements show "Not measured". Both labels are in the report dictionaries.
6. **Fonts.** Google Fonts woff2 subsets (latin, latin-ext, sinhala, tamil) are
   used rather than full TTFs (1.18 MB for Sinhala alone), with the unicode
   ranges recorded in `web/public/fonts/fonts.json`. They are inlined only for
   `si` reports (English reports use system fonts); the Tamil subset is inlined
   in `si` reports too, for Tamil place names and terms.
7. **`ta` is not a report language.** The request validates `si|en`; Tamil fonts
   are bundled but there is no Tamil template, per the spec's stretch note.
8. **`GET /reports/{id}` has no `X-Reviewer` requirement**, so the Open link can
   be printed from a new tab. This matches the local prototype identity model;
   it is not authentication either way.
9. **Report "screenshots" are PDF page renders.** Chrome headless printed the
   stored HTML and `pypdfium2` rendered each page to PNG, which is the artifact
   the committee will actually see; both PDFs are committed alongside. The
   page-render step is not part of the repo (server-side PDF stays out of scope).
10. **Thumbnail cache key.** Cached by frame file sha256, not frame ID, because
    replacing a clip reuses the same frame IDs with new pixels.

## Open questions / risks

- **Sinhala quality.** Report labels and the translation prompt are
  machine-drafted (`_review_status` in `si.json`). The real Gemini translation
  path was only exercised through the canned client and a forced-failure test —
  no API key was used in this session, so translation quality on real
  descriptions is unverified.
- **Report length.** A single-finding inspection prints four A4 pages (sign-off
  keeps its own page). If the committee prefers a two-page pack, the
  measurements table could be filtered to entered fields only.
- **Evidence for the model trace.** The report stores the HTML and its hash; the
  translation prompt hash lives only in the JSONL trace. If the pack should carry
  the prompt hash too, that is a one-line addition to the methodology block.
- **D9 wording.** The previous open question ("do thumbnail loads count as
  views?") is now settled by this spec: they do not, and the API enforces it.
- **Superseded retention** (carried from SPEC-004) is unchanged: superseded rows
  are counted in "Not used as findings" and never deleted.
