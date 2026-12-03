# Report 009: Tamil UI/report + officer notes (typed and voice)

- Branch / PR: `task/009-tamil-and-notes` / https://github.com/RealRren/SAKSSHI/pull/9
- Status: done

## What I built (files)

### Tamil

- `web/src/i18n/ta.json`, `src/saakshi/report/i18n/ta.json` — full key parity
  with `en`, each carrying `"_review_status": "needs native speaker review"`.
- `web/src/i18n/index.ts`, `StartScreen.tsx`, `DashboardScreen.tsx`,
  `ResultScreen.tsx` — `ta` in `LANGUAGES`, the UI toggle, component/building-type
  labels and the report language option.
- `src/saakshi/report/translate.py` — language-aware targets:
  `si -> prompts/translate_si_v1.md`, `ta -> prompts/translate_ta_v1.md`;
  `TranslationItem.text` now carries either script (renamed from `sinhala`).
- `prompts/translate_ta_v1.md` — Tamil translation prompt (one Tamil line per
  numbered input line, no added facts).
- `src/saakshi/api/routes.py` — `POST /inspections/{id}/reports` accepts `ta` and
  translates descriptions through the Tamil prompt; the Tamil font subset is
  already inlined by the report font code (`ta` now selects it).
- **PR #5 review fix:** `building_type.*` keys (with `field.*` fallback) in the
  report and web dictionaries, so every report language translates the building
  type instead of printing the code (`load_bearing_wall_building`).

### Officer notes (typed and voice)

- `src/saakshi/store.py` — `notes` table (id, inspection_id, component, kind,
  text, lang, audio_path, audio_sha256, summary_json, created_by, created_at),
  index on (inspection_id, component), `SCHEMA_VERSION = 4`, and
  `add_note / notes / note / latest_note / latest_notes`. Edits append; the
  latest row counts and every earlier row remains for the audit.
- `src/saakshi/api/routes.py`
  - `POST /inspections/{id}/components/{c}/notes` (multipart, `X-Reviewer`):
    typed notes validate non-empty text; voice notes accept the audio types,
    enforce the **60 s limit from the ffprobe duration**, store the file like
    media at `data_dir/media/{inspection}/{component}/notes/{sha12}.{ext}`, call
    Gemini with `prompts/voice_v2.md` structured output, and trace the call.
    Any model failure or `intelligible=false` still stores the note with
    `intelligible: false` (plus `error` when the call failed) — it never blocks.
  - `GET /notes/{id}/audio` — the audio, same reviewer header as other private
    endpoints (the UI fetches a blob because an `<audio src>` cannot send it).
  - `GET /inspections/{id}` now includes `notes`.
- `prompts/voice_v2.md` — structured voice-note prompt (v1 kept).
- `src/saakshi/llm.py` — canned voice summary and `CANNED SI/TA` translation
  prefix for fake mode; `src/saakshi/schemas.py` — `VoiceNoteResult`.
- `src/saakshi/extract.py`, `prompts/extract_v2.md` — latest note
  (typed text or voice `english_summary`) is passed as a delimited
  `<<< OFFICER NOTE (context, not evidence)` block; v2 states that every
  observation still needs cited frames. `extract_v1.md` is kept; frame-ID
  validation is unchanged.
- `src/saakshi/report/__init__.py`, `template.html.j2` — per-component "Officer
  notes" table (component, note or machine summary + label, recorded by, recorded
  at; unrecognised audio shown as unprocessed). No audio is embedded.
- `web/src/components/VoiceNoteRecorder.tsx` — `MediaRecorder`, 60 s cap, stop,
  upload, mic-denied and upload-error states.
- `web/src/screens/CaptureScreen.tsx` — per-component notes section: latest note,
  machine-summary label, authenticated audio player, typed textarea, recorder.
- `web/src/api.ts`, `types.ts`, `web/src/styles.css`, `web/src/test/fixtures.ts`.

### Eval hook

- `python -m saakshi.eval run --prompt extract_v1|extract_v2` (default v2);
  `--prompt` is recorded in `metrics.json` (`extract_prompt`) and the prompt hash
  per clip; label YAML accepts an optional `note`.
- Only v2 receives label notes, so v1 remains the no-notes baseline; every clip
  records `officer_note` for whether a note was actually used.

### Docs and screenshots

- `README.md` — status table and limitations now state Tamil and the in-app notes
  honestly; test counts updated.
- `docs/screenshots/09-capture-typed-note.png` (typed note + textarea),
  `10-capture-voice-note.png` (voice summary label + audio player),
  `11-report-ta.png` (Tamil report page 1).

## How to run

```bash
# backend
pip install -e ".[dev]"
python -m pytest -q
python -m saakshi.serve --port 8000          # add SAAKSHI_FAKE_LLM=1 for canned output

# frontend
cd web && npm test && npm run build

# evaluation with the note-aware prompt
python -m saakshi.eval run --clips data/clips --labels data/labels --prompt extract_v2
```

Notes: the schema migration to v4 is automatic on an existing `saakshi.db`;
voice audio stays under the local data directory (`data/` is not committed).

## Tests (command + pass/fail counts, paste summary)

```
$ .venv/Scripts/python -m pytest -q
243 passed

$ cd web && npm test
Test Files  6 passed (6)
     Tests  22 passed (22)

$ cd web && npm run build   # tsc --noEmit && vite build
✓ built in 458ms
```

New tests:

- `tests/test_i18n_parity.py` — en/si/ta parity for web and report dictionaries
  (missing **or extra** keys fail), `_review_status`, forbidden-word scan over all
  three languages (whole words, so "not structural safety" is allowed), building
  type keys.
- `tests/api/test_notes.py` — typed note edit keeps both rows and logs
  `note_added` twice; voice intelligible (summary + audio served, 401 without the
  header); unintelligible (kept, `processed: false`); call failure (kept with
  `error`, 201, never blocks); 61 s audio rejected with 422 and no note row;
  note-is-not-evidence (a claim with no cited frames is rejected with
  `empty_frame_ids`, nothing stored, the note text appears in the delimited
  prompt block); report shows typed and voice notes, machine summary label and no
  audio; `ta` report renders Tamil labels, machine-translation notice, English
  original, inlined `Noto Sans Tamil` and translated building type.
- `tests/test_eval_runner.py` — v2 sends the label note, v1 ignores it;
  `extract_prompt`/`officer_note` recorded.
- `web/src/__tests__/strings.test.ts` — parity + review flag for `si` and `ta`,
  forbidden words including `ta`.
- `web/src/__tests__/notes.test.tsx` — recorder record → stop → upload, mic
  denial, upload error, with `MediaRecorder`/`getUserMedia` mocked.

`scripts/repo_hygiene.py` passes (no media/secrets/NIC-like strings in history;
synthetic audio used by tests lives only in temp directories).

## Acceptance criteria (each: met / not met + evidence)

| Criterion | Result | Evidence |
| --- | --- | --- |
| `ta` dictionaries with full parity, marked for native review | **met** | `tests/test_i18n_parity.py`, `web/src/__tests__/strings.test.ts` (extra keys fail too) |
| `ta` in UI toggle and report language; translated text with English original, labelled machine translation | **met** | `ta` in `LANGUAGES`, test report HTML contains Tamil text, `Second A`, `இயந்திர மொழிபெயர்ப்பு`, `Noto Sans Tamil` |
| Tamil font subset inlined for `ta` reports | **met** | `tests/api/test_notes.py::test_ta_report_uses_tamil_labels_original_and_fonts` asserts the subset is in the HTML |
| Building type translated in every report language (PR #5 nit) | **met** | `building_type.*` keys in en/si/ta; test asserts no `load_bearing_wall_building` in the ta HTML |
| Typed note per component, edits append, latest counts | **met** | `notes` table + audit test |
| Voice note via `MediaRecorder`, 60 s max, multipart upload stored like media | **met** | Recorder component + Vitest state tests; server 422 for 61 s |
| Gemini `voice_v2.md` structured output, traced; fake-mode canned summary | **met** (canned path only) | Fake client voice tests; tracer call with prompt hash; **real API not run** |
| UI labels machine summary + audio player; unprocessed/error never blocks | **met** | Voice tests; CaptureScreen renders `capture.notes.unprocessed` and an audio element |
| Latest note passed to extraction as context, not evidence; v1 kept; frame validation unchanged | **met** | `prompts/extract_v2.md`, note-is-not-evidence test |
| Per-component report notes line, no audio | **met** | Report test; `data:audio` absent |
| Eval `--prompt` + optional `note` label | **met** | Runner test |
| CI green on the PR | **met** | [run 47136285912](https://github.com/RealRren/SAKSSHI/actions/runs/47136285912): pytest, Vitest and build, repo hygiene all pass |
| Screenshots (Capture typed + voice notes, `ta` report, synthetic data) | **met** | `docs/screenshots/09*`, `10*`, `11*` (synthetic photos, canned model output) |
| Report states Tamil/Sinhala strings and voice processing are unverified with real speakers/API | **met** | This section and README limitations |
| All existing tests still pass | **met** | 243 pytest, 22 Vitest |

## Deviations from spec and why

1. **Stacked on `task/008-submission-readiness`.** Spec says base is `main` after
   PRs #5–#8 merge, but those PRs are still open. `task/009` is based on `main`
   and merges `origin/task/008-submission-readiness`, so it contains #5–#8; the PR
   into `main` will show only this spec's diff plus the earlier PRs.
2. **`TranslationItem.sinhala` renamed to `text`.** One field has to carry either
   Sinhala or Tamil; keeping the Sinhala-specific name would have been misleading.
3. **`voice_v2.md` rather than changing v1.** v1 remains the recorded spike
   prompt; v2 adds the 60 s/Sri Lankan language framing the app needs.
4. **Only v2 receives label notes in eval.** Sending a note block to v1 (which
   has no instruction for it) would make the baseline unfair and meaningless;
   `officer_note` in `metrics.json` records actual use, not just label content.
5. **Audio is served through an authenticated endpoint, not `<audio src>`.** The
   app's reviewer header cannot be attached to a media element, so the UI fetches
   the blob and plays an object URL. The endpoint is private like the rest.
6. **The report prints one row per component (the latest note).** The spec says
   "a per-component Officer notes line"; earlier notes remain in the database and
   in the `notes` list in the inspection detail, not in the immutable report.
7. **Screenshot generation.** Capture screenshots were taken with headless Chrome
   against the fake-mode server (synthetic photos, synthetic voice note). The
   Tamil report screenshot was generated through the app's TestClient with a
   scripted Tamil translation response, because no live Gemini key was used; the
   HTML is the real report code path and the data is marked `HH-SYNTH`.
8. **README and test counts updated** (243 pytest, 22 Vitest), including removing
   the old "there is no Tamil interface or report" limitation.

## Open questions / risks

- **Unverified with real people and the real API.** All Tamil and Sinhala strings
  are machine-drafted and flagged `needs native speaker review`; no native
  speaker has checked them. Voice summarisation and Tamil translation ran only
  against the canned client. Real Gemini behaviour, accuracy, latency and cost
  for `voice_v2.md`/`translate_ta_v1.md` are unmeasured, and the eval set still
  has no labelled clips with notes.
- **No evidence that notes help extraction.** The hook exists (`--prompt`,
  `note` labels) but there is no real labelled data yet, so v2's benefit is
  unknown; the report should not claim it.
- **Recorder compatibility.** `MediaRecorder`/Opus availability varies by browser
  (Safari records MP4/AAC); the server accepts the configured audio types and the
  UI labels errors, but only Chrome was exercised.
- **60 s limit** is enforced twice (client stops, server probes duration). ffprobe
  must be installed wherever the API runs, as it already is for media.
- Inspector name `officer-a` and note authors remain prototype identity, not
  authentication; audio is local-only and never committed.
