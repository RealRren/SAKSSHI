# Saakshi

Evidence packs for disaster-damaged house assessments in Sri Lanka.
AI Kasthiram 2026 (DevFest Sri Lanka), Track 1: Government Digitalisation.

> We don't replace the Grama Niladhari. We give them a consistent methodology and evidence that supports their assessment.

## Status (2 Dec 2026)

- Phase: **Research complete -> feasibility spike next.** No application code yet (by design).
- Submission deadline: **Thu 10 Dec 2026, 23:59** (Sri Lanka time).
- Full report: [Feasibility and Competition Validation Report](https://claude.ai/artifact/U3dwJAaD4xesRyPu16JoX6). Markdown copies of its key sections are in `docs/`.

## Start here

| If you are... | Read |
| --- | --- |
| Any agent or teammate picking up work | `claude-handoff/PROJECT_STATE.md` |
| A coding agent (Claude Code, Freebuff, other) | `AGENTS.md` |
| Building the rules engine | `docs/02_OFFICIAL_METHODOLOGY.md`, `config/rules/ndrsc_drs_10_2026.yaml` |
| Building the AI pipeline | `docs/03_MVP_SPEC.md`, `docs/decisions/ADR-001-frame-id-grounding.md` |
| Testing / filming data | `docs/05_TEST_PLAN.md`, `data/README.md` |
| Running the Day-1 spike | `spikes/day1_feasibility/PLAN.md` |

## Spike harness

The Day-1 spike (`spikes/day1_feasibility/PLAN.md`) runs on `src/saakshi/`.
It extracts frames with ffmpeg, sends them to Gemini with frame-ID labels, and
rejects any observation that cites a frame the code did not send.

Requirements: Python 3.11+, `ffmpeg`/`ffprobe` on PATH, `GEMINI_API_KEY` in the
environment (never committed).

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows;  source .venv/bin/activate elsewhere
pip install -e ".[dev]"
pytest                          # offline, no API key needed
```

Commands (all write to `runs/<inspection_id>/`, all trace to `traces/<inspection_id>.jsonl`):

```bash
python -m saakshi.cli frames --clip C.mp4 --inspection INS-001 --component walls [--fps 2]
python -m saakshi.cli extract --clip C.mp4 --inspection INS-001 --component walls [--model M]
python -m saakshi.cli recheck --inspection INS-001 --component walls
python -m saakshi.cli voice --audio note.m4a --lang si --inspection INS-001
python -m saakshi.cli video-timestamps --clip C.mp4 --inspection INS-001   # E4 only
```

- Frame IDs: `{inspection}-{component}-{idx:04d}`, `t_ms = round(idx*1000/fps)`.
- Model names live only in `config/models.yaml`; indicator codes only in `config/rules/`.
- `runs/`, `traces/` and all media are gitignored: never commit them.

## Inspection backend

`src/saakshi/api/` is a local FastAPI service that runs one inspection end to end:
create -> upload a clip (or photos) per component -> extract + recheck -> officer
review with an audit trail -> officer-entered assessment input -> rules engine.
The web app in `web/` drives the same flow.

```bash
uvicorn saakshi.api.main:app --host 127.0.0.1 --port 8000
```

- `SAAKSHI_DATA_DIR` (default `./data/raw`, gitignored) holds `saakshi.db` (plain
  `sqlite3`), `media/` (uploads and extracted frames) and `traces/` (one JSONL
  model trace per inspection).
- Every write and every frame view needs an `X-Reviewer` header. **This is a
  prototype identity, not authentication**: anyone can send any name.
- Stored statuses are the ruleset's own (`criterion_met`, `criterion_not_met`,
  `needs_measurement`, `needs_nbro_certificate`); the decision text is
  "Final decision rests with the Divisional Valuation Committee".
- Reviews require a `frame_viewed` event for every cited frame, and `/assess`
  refuses while any observation is still `proposed` or `unverified`.
- A re-extract marks earlier pending model observations `superseded` instead of
  deleting them; superseded rows stay in the detail and the audit trail, and do
  not block `/assess`.
- `GET /ruleset` exposes the weights, material codes, measurement fields and
  statuses from the YAML, which is how the UI avoids hard-coding any of them.

## Web app

`web/` is a mobile-first React + TypeScript + Vite app for the whole flow
(start -> dashboard -> capture -> review -> assessment input -> result). All UI
strings are in `web/src/i18n/en.json` and `si.json`; the Sinhala file is
machine-drafted and carries `_review_status: needs native speaker review`.

Development, two processes (Vite proxies `/api` to the API):

```bash
uvicorn saakshi.api.main:app --host 127.0.0.1 --port 8000
cd web && npm install && npm run dev      # http://127.0.0.1:5173
```

Demo, one command (build once, then serve app and API together):

```bash
cd web && npm install && npm run build && cd ..
python -m saakshi.serve --port 8000        # http://127.0.0.1:8000
```

Test mode (canned model output, no API key, **not for the demo**):

```bash
SAAKSHI_FAKE_LLM=1 python -m saakshi.serve
```

While it is on, `/health` reports `fake_llm: true` and the app shows a red
banner. Tests: `cd web && npm test`. Screenshots of every screen at phone width
are in `docs/screenshots/`. `scripts/e2e_smoke.py` runs one inspection end to
end against fake mode.

### Evidence report

The Result screen generates the committee evidence pack. `POST
/inspections/{id}/reports` with `{"lang": "si"|"en"}` renders a deterministic
A4 HTML report from stored data (Jinja2 template in `src/saakshi/report/`) and
stores it immutably in the `reports` table; regenerating creates the next
version. `GET /reports/{id}` returns the stored HTML exactly as stored, and the
browser's "Save as PDF" is the PDF route. Report labels live in
`src/saakshi/report/i18n/{en,si}.json`, and every cited frame is inlined as a
320 px data URI so the file is self-contained. For `si`, observation
descriptions are translated in one traced, batched Gemini call and printed above
the English original; a failed translation never blocks the report. Noto Sans
Sinhala and Noto Sans Tamil (OFL) are bundled in `web/public/fonts/` and inlined
into Sinhala reports, so they render offline.

## Repo layout

```
claude-handoff/       PROJECT_STATE.md (state, decisions) + REVIEWS.md (PR review log), Claude-owned
freebuff-tasks/       SPEC-NNN task specs for Freebuff + reports/
AGENTS.md             rules every coding agent must follow
docs/                 brief, competition rules, methodology, spec, tests, schedule
docs/decisions/       architecture decision records (ADRs)
docs/research/        sources and research notes
config/rules/         official assessment rules as versioned data (no code)
web/                  React + TypeScript + Vite app (capture, review, assess)
scripts/              small operational scripts (fake-mode end-to-end smoke)
docs/screenshots/     phone-width screenshots of every screen (synthetic data)
spikes/               throwaway feasibility experiments
data/                 evaluation data protocol (raw footage NEVER committed)
evaluation/           benchmark results (real numbers only)
```
