# Report 011: demo-reliability

- Branch / PR: `task/011-demo-reliability`, built by **Claude** (not Freebuff) at the lead's request, 4 Dec.
- Status: done (with deviations below)

## What I built (files)
- `src/saakshi/doctor.py`: `python -m saakshi.doctor [--offline]` checks Python, ffmpeg/ffprobe, `web/dist`, fonts, data dir, test mode (fails loudly), key (last 4 chars only), one live structured "ping" per chain (extraction, recheck, translation) via `FallbackClient` with the answering model, latency and retries, and the LAN URL.
- `src/saakshi/serve.py`: `--lan` binds 0.0.0.0 and prints the phone URL, plus an ASCII QR code with the optional `lan` extra (`qrcode`).
- `src/saakshi/api/routes.py` (`/extract`):
  - model failures now return **503** with `{code: models_busy|model_error, message, attempts[]}` instead of a 500
  - **bug fix:** earlier pending findings are superseded only *after* a successful extraction, so an outage no longer hides them
  - a failed re-check keeps the finding as `unverified` ("re-check unavailable")
  - the response has a `retries` count
- Upload cap: `SAAKSHI_MAX_UPLOAD_MB` (default 200) gives 413 `{code: too_large}`.
- `web/src/errors.ts`: one translated message per failure (network, timeout, 413, 503 busy / model error / unavailable, unknown + code). No raw server text for 5xx.
- `CaptureScreen`:
  - live elapsed seconds while analysing, and a "still working, retrying automatically" hint after 15 s
  - after analysing: the retry count, and a "no visible damage found → Add missed item" hint when nothing is found
- i18n: 10 new keys in en/si/ta (parity test passes; si/ta are machine-drafted like the rest).
- `docs/architecture-landscape.png` (Mermaid `flowchart LR`, rendered with mermaid-cli), with its source appended to `docs/04_ARCHITECTURE.md`.
- README: doctor and `--lan` lines.

## How to run
`python -m saakshi.doctor` before recording; `python -m saakshi.serve --lan` for the phone.

## Tests
- pytest: **281 passed**. New: `tests/api/test_demo_reliability.py` (retries reported; all models busy gives 503 and keeps pending findings; failed re-check gives unverified; 413) and `tests/test_doctor.py` (LAN probe; test-mode failure; key never printed).
- Vitest: **29 passed**. New: `errors.test.ts` (7 cases). `tsc --noEmit` clean.

## Acceptance criteria
- [x] CI: see the PR checks.
- [ ] `doctor` output from the lead's PC and a phone screenshot over LAN: **lead to run** (needs their key and Wi-Fi).

## Deviations from spec and why
1. **No live "retrying (attempt n)" progress.** `/extract` is synchronous, so the UI can't stream attempts. It shows elapsed seconds, a retry hint after 15 s, and the actual retry count when the call returns.
2. **No XHR upload progress bar.** It would mean replacing `fetch` for uploads; the "Uploading…" state plus the 413 message cover the demo. Left for later.
3. **`doctor --offline` is not added to CI.** CI's pytest job doesn't build `web/dist`, so it would fail on that check; the doctor's logic is covered by unit tests instead.
4. **HTTPS / microphone:** browsers allow `MediaRecorder` only on HTTPS or localhost, so **voice recording won't work on a phone over plain LAN HTTP**. Typed notes work, and voice works on the PC at localhost. No self-signed certificate tooling, as the spec asked.

## Open questions / risks
- Live model availability is still the main demo risk. Run `doctor` right before recording.
