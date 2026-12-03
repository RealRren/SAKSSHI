# SPEC-009: Tamil UI/report + officer notes (typed and voice) in the app

Branch: `task/009-tamil-and-notes` | Report: `freebuff-tasks/reports/009-report.md` | PR into `main`
Base: `main` after PRs #5–#8 are merged.
Read first: `AGENTS.md`, `docs/01_COMPETITION.md` (Track 1 criteria), the SPEC-004/005 code, `prompts/voice_v1.md`.

## Why
Track 1 judges look for "works for everyone including Sinhala and Tamil speakers". Today Tamil is missing, and voice notes exist only as a CLI spike.

## 1. Tamil
- Add `web/src/i18n/ta.json` and `src/saakshi/report/i18n/ta.json`, with full key parity with `en`. Machine-drafted is fine, but mark them `"_review_status": "needs native speaker review"`.
- Add `ta` to the UI language toggle and as a report language. Report translation of descriptions works as `si` does: Tamil text with the English original underneath, labelled as machine translation.
- Inline the Tamil font subset for `ta` reports.
- Tests:
  - a key-parity test across en/si/ta for both the web and report dictionaries (missing or extra keys fail)
  - the forbidden-word scan also covers `ta`
  - a `ta` report renders with ta labels
- Fix from the PR #5 review: the building type label is translated in every report language.
- Add a Tamil report screenshot (synthetic data) to `docs/screenshots/`.

## 2. Officer notes per component
- **Typed note:** a textarea per component on the Capture screen. Store it in a new `notes` table: id, inspection_id, component, kind `typed|voice`, text, lang, audio_path, audio_sha256, summary_json, created_by, created_at. Edits create a new row; the latest one counts, and all are kept for the audit.
- **Voice note:**
  - Record button using the browser `MediaRecorder`, 60 s maximum per note. The upload goes to `POST /inspections/{id}/components/{c}/notes` (multipart) and is stored like media. Never commit audio.
  - The server calls Gemini with `prompts/voice_v1.md` (make a `voice_v2.md` if needed) using structured output: `{detected_language, transcript_original | null, english_summary, key_terms[], intelligible: bool}`. Trace the call.
  - The UI shows the summary labelled "Machine summary of voice note — check by listening", with an audio player.
  - If `intelligible=false` or the call fails, show "Could not process; please type the note". Never block.
  - Fake mode: canned summary.
- **Notes as context, never as evidence:**
  - Pass the latest note text (typed text, or a voice note's english_summary) for the component to the extraction prompt as a clearly delimited "Officer note (context, not evidence)" block. Make an `extract_v2.md` and keep v1 for comparison.
  - The prompt must state that an observation still needs cited frames. A note can't create an observation by itself, and the existing frame-ID validation still applies.
  - Test: a note mentioning damage while the fake model returns an observation with no frames → it's rejected exactly as before.
- **Report:** a per-component "Officer notes" line showing the typed text, or the voice summary labelled as machine summary, plus who recorded it and when. No audio goes in the report.

## 3. Eval hook
`python -m saakshi.eval run` gets a `--prompt extract_v1|extract_v2` option, so we can measure whether notes help once real data exists. Without notes in the labels, v2 behaves like v1. Add an optional `note` field to the label YAML.

## Tests
- All existing tests still pass.
- New tests: the key-parity test; the voice endpoint with a fake (intelligible, unintelligible, failure); the notes audit (edit keeps history); the note-is-not-evidence test; the 60 s limit (server rejects longer audio, using the ffprobe duration); `ta` report rendering.
- Add Vitest tests for the recorder state (record, stop, upload, error) with `MediaRecorder` mocked.

## Acceptance
- [ ] CI green on the PR.
- [ ] Screenshots of the Capture screen with typed and voice notes, and the `ta` report (synthetic data).
- [ ] The report states plainly that Tamil and Sinhala strings and voice processing are unverified with real speakers and the real API.

## Out of scope
Live speech streaming, speaker identification, any change to the rules or integrity logic.
