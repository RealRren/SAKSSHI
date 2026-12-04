# SPEC-011: Demo reliability (doctor, phone over Wi-Fi, error states, landscape diagram)

Branch: `task/011-demo-reliability` | Report: `freebuff-tasks/reports/011-report.md` | PR into `main`
Base: `main` after PR #10 is merged.
Read first: `AGENTS.md`, `docs/submission/DEMO_SCRIPT.md`.

## Goal
Make the 3-minute demo recording succeed first time, on a real phone, with real Gemini. No new features.

## 1. `python -m saakshi.doctor`
Prints a ✓/✗ checklist and exits non-zero on any ✗:
- Python version; ffmpeg and ffprobe found
- `web/dist` built
- data dir writable
- fonts present
- `GEMINI_API_KEY` set (print only the last 4 characters)
- **one tiny live call per model chain** (extraction, recheck, translation) with a 1-pixel image or the text "ping". Report which model answered and the latency, using the SPEC-010 FallbackClient. `--offline` skips this step.
- `SAAKSHI_FAKE_LLM` is **not** set. If it is set, warn loudly: "TEST MODE — do not record the demo".
- Print the LAN URL to open on the phone (detect the machine's LAN IP).

## 2. Phone over Wi-Fi
- `python -m saakshi.serve --lan` binds to 0.0.0.0 and prints the LAN URL plus a terminal QR code. Use the pure-Python `qrcode` package as an optional extra, falling back to text only.
- Check that phone uploads work end to end:
  - `capture="environment"` opens the camera on Android Chrome
  - large files: set a 200 MB upload limit with a clear error above it
  - uploads show a progress bar (XHR progress events)
- Document any HTTPS or secure-context limits you hit (for example, microphone access needs HTTPS or localhost on many browsers). For voice notes from a phone over LAN, document the fallback: upload an audio file instead of recording. **Do not add self-signed certificate tooling.**

## 3. Error and loading states (UI)
- Analyse shows elapsed seconds, and "the model is busy, retrying (attempt n)" when the backend reports retries. Expose retries in the `/extract` response metadata.
- Clear, translated messages for: network loss, 413 too large, 503 after all fallbacks ("All models are busy — try again in a minute"), and an unknown error with a short code. No raw stack traces in the UI.
- Empty states: no inspections; no observations for a component ("Gemini found no visible damage in these frames" plus an "Add missed item" button).
- en/si/ta parity for all new strings (the parity test must pass).

## 4. Landscape architecture diagram
- `docs/architecture-landscape.png`, at most 1600×900, left to right. Show 5–6 lanes or boxes at most: Phone → Backend + frame index → Gemini (extract + re-check) → Officer review (D9) → Rules engine (Guideline 10/2026) → Evidence report → Committee, with Integrity checks as a side box.
- Use Mermaid `flowchart LR`, keep the source in `docs/04_ARCHITECTURE.md`, and render with mermaid-cli. If it isn't available, say so in the report.

## Tests
- `doctor --offline` passes in CI (no key).
- Unit tests for LAN IP detection with a mock, and for the retry metadata on the `/extract` response.
- Vitest for the error-message mapping (413, 503-exhausted, network) and the empty states.

## Acceptance
- [ ] CI green.
- [ ] Report includes the `doctor` output from your machine (key redacted) and a screenshot of the app on a phone or a phone-sized viewport over the LAN URL.

## Out of scope
New features, changes to prompts or rules.
