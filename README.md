# Saakshi

An evidence pack for disaster-damaged house assessments in Sri Lanka. A Grama
Niladhari records one short clip per building component; Gemini proposes
observations that must cite real frames; the officer confirms or corrects them;
deterministic code applies NDRSC Guideline 10/2026 section 5 and produces a
Sinhala/Tamil/English report for the Divisional Valuation Committee.

AI Kasthiram 2026 (DevFest Sri Lanka), Track 1: Government Digitalisation.

## The problem

After Cyclone Ditwah (Nov 2025) and the floods and landslides that followed, compensation depends on a technical
assessment that a severely understaffed Grama Niladhari service produces by hand:
about 11,500 officers cover 14,022 divisions, and committees are already working
through tens of thousands of second-instalment cases
([GN shortage and backlog](docs/research/SOURCES.md)). Guideline 10/2026's
criteria mix what a camera can show with what only an instrument or a document
can establish, so an assessment must separate visible evidence from measurements
and referrals ([methodology](docs/02_OFFICIAL_METHODOLOGY.md)). Today the same
damage can be recorded differently in two divisions, and a household has little to
show for why a decision was made
([methodology](docs/02_OFFICIAL_METHODOLOGY.md)).

## What Saakshi does / does not do

**Does:** structure the capture, extract proposals with Gemini, reject any claim
that cites a frame the code did not send, require an officer to open every cited
frame before accepting it, apply the published rules as versioned data, flag
possible media reuse, and assemble a reproducible evidence report.

**Does not:** decide eligibility, compensation or safety, or output an amount. It
never says "eligible" or "approved". The only statuses are `criterion_met`,
`criterion_not_met`, `needs_measurement`, `needs_nbro_certificate`,
`refer_to_divisional_valuation_committee` and `insufficient_evidence` (the last is
allowed by the rules file but is not in the five-status list; the team has not yet
decided whether to keep it); the decision text is "Final decision
rests with the Divisional Valuation Committee". It does not measure crack width,
tilt or foundation length from video; those stay officer measurements.

## What works today

| Feature | Status | Evidence |
| --- | --- | --- |
| Frame index: ffmpeg frames, IDs, hashes, timestamps | Works | `tests/test_frames.py` |
| Frame-ID grounding: unknown/unsent IDs rejected, second call re-checks each claim | Works | `tests/test_grounding.py`, `tests/api/test_inspection_flow.py` |
| Gemini extraction of typed observations | Implemented; **one live Gemini run only** (one photo, answered by Gemini 3.5 Flash-Lite, result mislabelled as structural; prompt v3 fix **not yet re-run live**). Most tests use a canned client | `tests/test_extract.py`, `tests/test_llm.py` |
| Guided phone capture: one clip per component, upload, analyse | Works | `web/src/__tests__/`, `tests/api/` |
| Officer review: accept / edit / reject / add, mandatory frame views, audit log | Works | `tests/api/test_inspection_flow.py`, `web/src/__tests__/review.test.tsx` |
| Rules engine: Guideline 10/2026 s5, per-criterion trace, boundaries | Works | `tests/rules/` (96 tests), `config/rules/ndrsc_drs_10_2026.yaml` |
| Integrity checks: reuse, near-duplicate, capture time, short clip, missing component | Works | `tests/test_integrity.py`, `tests/api/test_integrity_api.py`, `evaluation/INTEGRITY_RESULTS.md` |
| Evidence report: immutable HTML versions, en/si/ta, cited thumbnails, print to PDF | Works | `tests/api/test_reports.py`, `docs/screenshots/07*,08*,11*` |
| Sinhala and Tamil translation of finding descriptions | Implemented; canned client and failure path tested, **real translation quality unverified** | `tests/api/test_reports.py`, `tests/api/test_notes.py`, `tests/test_llm.py` |
| Officer notes per component (typed and 60 s voice) | Works offline; audio summarised by the canned client, **real voice API and real speakers unverified** | `tests/api/test_notes.py`, `web/src/__tests__/notes.test.tsx`, `docs/screenshots/09*,10*` |
| Evaluation runner: matching, P/R/F1, grounding, invalid IDs, latency, stability, κ | Works offline; **real-model numbers pending** | `tests/test_eval_*.py`, `evaluation/RESULTS.example.md` |
| Tamil UI and Tamil report | Implemented; machine-drafted, **needs native-speaker review** | `web/src/i18n/ta.json`, `src/saakshi/report/i18n/ta.json`, `tests/test_i18n_parity.py` |

`python -m pytest` currently reports **281 passed** (CI); the web app has 33 Vitest
tests and a clean build. Most model tests use a canned client, so they prove the
code paths, not Gemini's accuracy.

## How Google AI is used

Model names live only in [`config/models.yaml`](config/models.yaml); no model
string is inlined in code.

| Where | Model key | What it does |
| --- | --- | --- |
| Extraction | `extraction` | Frames + prompt -> typed observations citing frame IDs |
| Re-check | `extraction` | Second call per observation, given only its cited frames, answers supported / not supported / unclear |
| Voice notes | `voice` | Sinhala/Tamil voice note -> English summary + key terms (app and CLI) |
| Translation | `translation` | One batched call that renders finding descriptions in Sinhala or Tamil |
| Comparison (spike) | `comparison` | Optional model comparison experiment |

Deliberately **not** Gemini: rules and thresholds (pure Python + YAML), integrity
checks (pHash and ffprobe), frame indexing, validation, matching, metric
arithmetic, and report assembly. Those are deterministic and unit-tested, and the
model never receives authority over a status.

## Quick start

Prerequisites: **Python 3.11+**, **Node 20+**, **ffmpeg and ffprobe on PATH**.
No admin rights and no system Python packages are needed.

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$env:GEMINI_API_KEY = "..."             # never commit it
.venv\Scripts\python.exe -m saakshi.serve --port 8000
```

Linux / macOS / Git Bash on Windows:

```bash
bash scripts/setup.sh
export GEMINI_API_KEY=...               # never commit it
.venv/bin/python -m saakshi.serve --port 8000     # .venv/Scripts/python.exe on Windows
```

Before a demo, run `python -m saakshi.doctor`: it checks ffmpeg, the web build,
fonts, the key and test mode, and makes one tiny live call per model chain to
show which model answers now (`--offline` skips the live calls). For a phone,
`python -m saakshi.serve --lan` prints the phone URL (and a QR code if you
`pip install -e ".[lan]"`).

Both setup scripts create `.venv` if needed, `pip install -e ".[dev]"`, `npm ci`
and `npm run build` in `web/`, check ffmpeg, and are safe to re-run.

Open <http://127.0.0.1:8000>. To use a phone as the camera, start it with
`--host 0.0.0.0 --port 8000` (allow the port when the firewall asks) and open
`http://<laptop-LAN-IP>:8000` on the phone, same Wi-Fi; uploads are processed on
the laptop, so keep the server there.

Without `GEMINI_API_KEY` the model calls fail. `SAAKSHI_FAKE_LLM=1` returns canned
output with a red TEST MODE banner; it is for development only, never a demo.

## Testing

```bash
python -m pytest                              # 281 offline tests
cd web && npm test                            # 33 Vitest tests
cd web && npm run build                       # tsc --noEmit + vite build
SAAKSHI_FAKE_LLM=1 python scripts/e2e_smoke.py   # one inspection, fake mode, ffmpeg
python scripts/repo_hygiene.py                # scans all git history
```

`src/saakshi/eval/` scores labelled clips through the same pipeline and writes
`metrics.json` plus a per-clip CSV: per-indicator and micro/macro precision,
recall and F1, grounding rate, invalid-ID rejections, false positives per
undamaged clip, re-check agreement, visibility accuracy, latency, token usage,
run-to-run stability and Cohen's κ. Label format and commands:
[SPEC-007 report](freebuff-tasks/reports/007-report.md). `docs/05_TEST_PLAN.md`
lists the four measurement layers.

## Results

**Real-model evaluation pending.** No real Gemini run has been recorded in this
repository, so no model accuracy number is claimed here.

- [`evaluation/RESULTS.example.md`](evaluation/RESULTS.example.md) is a generated,
  clearly marked **FAKE** run on three synthetic clips: output format only, its
  numbers mean nothing.
- [`evaluation/INTEGRITY_RESULTS.md`](evaluation/INTEGRITY_RESULTS.md) is a real
  synthetic benchmark of the pHash duplicate detector (detection rates and false
  alarms by threshold, with the chosen threshold justified).
- When the labelled clips exist, `python -m saakshi.eval run ...` writes
  `evaluation/RESULTS.md`; every number in it is generated, never typed.

## Privacy and responsible AI

- **No raw media in the repository.** Video, audio, frames and traces are
  gitignored; `scripts/repo_hygiene.py` scans the whole history for media,
  keys, `.env` files and NIC-like strings, and CI runs it.
- **Pseudonymous households.** The API stores `household_ref`; a value that looks
  like a Sri Lankan NIC is rejected at creation.
- **No model authority.** Gemini output is a proposal. Code rejects ungrounded
  frame IDs, an officer must open every cited frame before accepting it (D9), and
  the rules engine reads only officer-confirmed data and officer measurements.
- **Auditable.** Every review action, frame view, report version and integrity
  acknowledgement is logged; reports are stored immutably with a SHA-256.
- **Honest status.** Missing inputs produce `needs_measurement` or
  `needs_nbro_certificate`; nothing is silently defaulted, and unresolved policy
  questions are printed in the report's caveats.
- **Prototype identity only.** `X-Reviewer` is a name, not authentication; there
  is no login or role enforcement. Run it on a trusted machine.

## Limitations

- One live Gemini run is recorded: one photo, answered by Gemini 3.5 Flash-Lite, and
  mislabelled as structural (see SPEC-010). The prompt fix is not yet re-run live.
  Extraction and translation quality on real clips are unmeasured until the evaluation runs.
- The rules file `config/rules/ndrsc_drs_10_2026.yaml` is marked DRAFT and has not been
  verified line by line against the guideline PDF (`verified_by: null`).
- The re-check uses the same model family as extraction, so it is a second call, not an
  independent model.
- The reviewer name in the `X-Reviewer` header is not authenticated, so the audit log
  records a claimed name, not a verified identity. The eval set is not
  filmed yet (20–30 clips planned), and staged clips are not real disaster
  evidence.
- Frame-ID grounding proves the citation exists, not that the claim is true; a
  human check and the re-check call are the guards.
- Measurements (crack width, tilt, foundation length) are officer-entered; video
  cannot establish them.
- Guideline 5.I's "65% of the entire structure" is treated as the 5.V weighted
  percentage and flagged as advisory/unresolved; 5.IV uses 0.0067 exactly as
  printed while 1/150 = 0.00667.
- pHash integrity detection mostly misses 25% crops and re-filmed copies.
- Sinhala and Tamil UI and report strings are machine-drafted and need
  native-speaker review; no native speaker has checked them yet.
- Voice-note summaries and translations have only run against the canned client;
  their quality with real speakers and the real Gemini API is unmeasured.
- Single machine, SQLite, no authentication; not a deployed service.

## AI tools used

- **Gemini API** (`google-genai`) — the product's extraction, re-check, voice and
  translation calls.
- **Claude** — specifications, architecture review and PR review.
- **Freebuff** — implementation, tests and reports.
- _(Add any other tool the team uses here before submitting.)_

## Repository layout

```
claude-handoff/  project state + PR review log (architect-owned)
freebuff-tasks/  SPEC-NNN task specs and reports
docs/            competition, methodology, MVP spec, test plan, architecture, ADRs
config/rules/    official criteria as versioned YAML with citations
config/*.yaml    model names, integrity thresholds, evaluation tolerance
src/saakshi/     pipeline, rules engine, API, report, integrity, evaluation
web/             React + TypeScript + Vite app (capture, review, assess)
scripts/         setup, fake-mode end-to-end smoke, repo hygiene
evaluation/      generated results and benchmarks
data/            evaluation data protocol (raw footage is never committed)
```

Architecture, components and decisions: [`docs/04_ARCHITECTURE.md`](docs/04_ARCHITECTURE.md).
Contributor rules: [`AGENTS.md`](AGENTS.md). Licence: [MIT](LICENSE).
