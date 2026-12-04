# Architecture

![Saakshi architecture](architecture.png)

The diagram source is the Mermaid block at the end of this page. `architecture.png`
is that block rendered with `mermaid-cli`; regenerate it after changing the
diagram:

```bash
# save the block at the end of this file as architecture.mmd, then:
npx -y @mermaid-js/mermaid-cli -i architecture.mmd -o docs/architecture.png -b white -s 2
```

## Data flow

1. **Capture (phone browser).** The React app (`web/`) asks `/ruleset` for the
   component checklist, then uploads one clip per component to the FastAPI
   service. Every write carries an `X-Reviewer` name, which the prototype treats
   as the reviewer identity (not authentication).
2. **Frame index (code only).** `src/saakshi/frames.py` extracts frames with
   ffmpeg and assigns `{inspection}-{component}-{idx:04d}` with a timestamp,
   SHA-256 and pHash. Frames are the only citable evidence.
3. **Extraction (Gemini).** `src/saakshi/extract.py` sends the numbered frames
   with `prompts/extract_v1.md` and the configured `extraction` model, and parses
   a typed schema (`src/saakshi/schemas.py`).
4. **Grounding (code + Gemini).** `src/saakshi/grounding.py` rejects unknown,
   unsent or wrong-component frame IDs before anything is stored. Each surviving
   observation gets an independent re-check call (`prompts/recheck_v1.md`) shown
   only its cited frames; anything not clearly supported stays `unverified` and
   cannot be accepted until the officer opens those frames. Both calls are traced
   as JSONL (model, prompt hash, frame IDs, raw + parsed response, latency).
5. **Officer review.** `web/src/screens/ReviewScreen.tsx` shows thumbnails, opens
   full frames in a lightbox, and enables Accept only after every cited frame was
   opened (`frame_viewed` events). The officer can edit, reject with a reason, or
   add a missed item; everything is audit-logged in SQLite (`src/saakshi/store.py`).
6. **Assessment input.** The officer enters measurements, yes/no/unset answers,
   materials and the 5.V component percentages. Nothing is inferred from video.
7. **Rules engine (code only).** `src/saakshi/rules/` evaluates
   `config/rules/ndrsc_drs_10_2026.yaml` on confirmed data and returns one result
   per criterion with its section, inputs, operator, threshold and explanation,
   plus a fixed referral to the Divisional Valuation Committee.
8. **Integrity checks (code only).** `src/saakshi/integrity/` compares pHashes
   across inspections and components and checks capture metadata, clip length and
   required components. Flags are warnings to the officer, never a decision, and
   never block the assessment or the report.
9. **Evidence report.** `src/saakshi/report/` renders an A4 HTML pack from stored
   rows only: case block, methodology, accepted findings with cited thumbnails,
   criteria table, measurements, integrity flags, caveats and sign-off. Versions
   are immutable and carry a SHA-256; the browser's "Save as PDF" is the PDF path.
   Sinhala labels come from `src/saakshi/report/i18n/si.json`; finding descriptions
   are translated in one batched, traced call, and a failed translation still
   produces the report.
10. **Committee.** The report is addressed to the Divisional Valuation Committee,
    which makes the decision. The system never outputs eligibility, an amount or a
    safety verdict.

## Components

| Module | Responsibility | LLM? |
| --- | --- | --- |
| `src/saakshi/api/` | FastAPI routes, upload handling, reviewer-scoped access, audit events | no |
| `src/saakshi/store.py` | SQLite schema and queries (inspections, clips, frames, observations, flags, reports, events) | no |
| `src/saakshi/frames.py` | ffmpeg frame extraction, frame IDs, timestamps, hashes | no |
| `src/saakshi/extract.py` | builds the extraction request, parses and validates the response | yes (calls Gemini) |
| `src/saakshi/grounding.py` | frame-ID validation and the independent re-check call | yes (re-check only) |
| `src/saakshi/schemas.py` | Pydantic schemas for observations, re-check, translation | no |
| `src/saakshi/integrity/` | pHash reuse/duplicate detection, metadata checks, flag storage | no |
| `src/saakshi/rules/` | ruleset loader and pure-Python evaluation of Guideline 10/2026 s5 | no |
| `src/saakshi/report/` | deterministic HTML report, i18n labels, report translation | yes (translation only) |
| `src/saakshi/eval/` | labelled-clip scoring, metrics, agreement, results rendering | no (uses the pipeline's clients) |
| `src/saakshi/llm.py` | Gemini client, canned client for tests, model config, traces | yes |
| `src/saakshi/trace.py` | JSONL traces: model, prompt hash, inputs, raw/parsed output, latency, usage | no |
| `web/src/` | mobile-first capture, review, assessment and result screens | no |

## Trust boundaries

- The model output is untrusted input: it is schema-validated, frame-ID validated
  and re-checked before it can influence anything.
- Only officer-confirmed observations and officer-entered measurements reach the
  rules engine; the model's confidence field is ignored by the rules.
- Thresholds and statuses come from YAML (`config/rules/`, `config/integrity.yaml`,
  `config/eval.yaml`); no threshold is hard-coded in Python or in the UI.
- `X-Reviewer` is a name, not authentication: there is no login, no RBAC and no
  hosting in this prototype. Data stays on the local machine.

## Key decisions

The numbered decisions live in
[`claude-handoff/PROJECT_STATE.md`](../claude-handoff/PROJECT_STATE.md) section 2;
this table says where each one shows up in the code.

| # | Decision | Where it is visible |
| --- | --- | --- |
| D1 | Position Saakshi as an evidence pack for the Divisional Valuation Committee, built on Guideline 10/2026 | report referral text, `docs/02_OFFICIAL_METHODOLOGY.md` |
| D2 | Frame-ID grounding with an independent re-check | `src/saakshi/grounding.py`, [`ADR-001`](decisions/ADR-001-frame-id-grounding.md), `tests/test_grounding.py` |
| D3 | One clip per checklist component | `src/saakshi/schemas.py` `COMPONENTS`, capture screen, `config/rules/` |
| D4 | Rules are pure Python over versioned YAML with citations | `src/saakshi/rules/`, `config/rules/ndrsc_drs_10_2026.yaml` |
| D5 | Never output eligibility, an amount or safe/unsafe | status schema in `src/saakshi/rules/models.py`, fixed referral, forbidden-word tests |
| D6 | Partial-damage costing is out of the MVP | no costing module; methodology doc |
| D7 | Raw household footage never enters the repo | `.gitignore`, `data/README.md`, `scripts/repo_hygiene.py` |
| D8 | An unset `nbro_*` input keeps 5.III pending; officers record "no NBRO recommendation" explicitly | `src/saakshi/rules/engine.py`, rules tests |
| D9 | An observation cannot be accepted until its cited frames were opened | `src/saakshi/store.py` + `api/routes.py` guard, review screen, API tests |
| D10 | HTML reports with print CSS and bundled Sinhala/Tamil fonts; PDF via the browser | `src/saakshi/report/`, `web/public/fonts/` |

Integrity flags are an addition in the same spirit as D5: they warn the officer
and appear in the report's section 9, but they never change a status, block an
assessment or block a report.

## Diagram source

```mermaid
flowchart TD
    Phone["Phone browser<br/>web/ (React + TypeScript)"]
    API["FastAPI service<br/>src/saakshi/api"]
    Store[("SQLite + uploaded media<br/>SAAKSHI_DATA_DIR")]
    Frames["ffmpeg frame index<br/>src/saakshi/frames.py"]
    Extract["Gemini extraction<br/>typed observations"]
    Validate{"Frame-ID validation<br/>src/saakshi/grounding.py"}
    Reject["Rejected claim<br/>never stored as valid"]
    Recheck["Gemini re-check<br/>cited frames only"]
    Review["Officer review<br/>opens every cited frame (D9)"]
    Input["Officer measurements<br/>and component percentages"]
    Integrity["Integrity checks<br/>pHash + ffprobe metadata"]
    Rules["Rules engine<br/>config/rules/*.yaml"]
    Report["Evidence report si/en<br/>src/saakshi/report"]
    Committee["Divisional Valuation Committee<br/>final decision"]
    Traces[("JSONL model traces<br/>model, prompt hash, frames, latency")]

    Phone -->|"clips, review actions<br/>X-Reviewer header"| API
    API --> Store
    API --> Frames
    Frames --> Extract
    Extract --> Validate
    Validate -->|"unknown or unsent frame ID"| Reject
    Validate -->|"grounded"| Recheck
    Recheck --> Store
    Extract -.-> Traces
    Recheck -.-> Traces
    Store --> Review
    Review --> Input
    Input --> Rules
    Store --> Integrity
    Integrity --> Store
    Rules --> Report
    Store --> Report
    Review --> Report
    Report --> Committee
```

## Landscape overview (submission diagram)

![Saakshi architecture, landscape](architecture-landscape.png)

```mermaid
flowchart LR
  P["📱 GN's phone browser<br/>si / ta / en"] --> B["Backend<br/>FastAPI + ffmpeg<br/>frame index"]
  B --> G["Gemini extracts findings<br/>each citing frame IDs"]
  G --> V{"Code checks<br/>cited frames exist"}
  V -- "no" --> X["Rejected<br/>never a finding"]
  V -- "yes" --> K["Gemini re-checks<br/>only the cited frames"]
  K --> O["Officer review<br/>must open evidence<br/>+ measurements"]
  O --> R["Rules engine<br/>NDRSC Guideline 10/2026<br/>plain code, no AI"]
  R --> E["Evidence report<br/>si / ta / en, hashed"]
  E --> C["Divisional Valuation<br/>Committee decides"]
  I["Integrity checks<br/>reused photos,<br/>capture times"] -.-> E
  B -.-> I
  classDef ai fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px;
  classDef human fill:#e6f4ea,stroke:#188038,stroke-width:2px;
  class G,K ai
  class O,C human
```
