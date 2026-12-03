# Report 008: submission readiness (README, architecture, setup, repo hygiene)

- Branch: `task/008-submission-readiness`
- PR: https://github.com/RealRren/SAKSSHI/pull/8 (into `main`; merge after PRs #5, #6 and #7)
- Base: `main` (stacked on `task/007-evaluation-runner`, see deviation 1)
- Status: done

## What I built (files)

**README**

- `README.md` rewritten (202 lines): one-line pitch, the problem in three
  sentences with source links, a "what Saakshi does / does not do" section with
  the exact non-decision wording, a feature → status → evidence table, the
  Gemini model table (from `config/models.yaml`) plus what is deliberately not
  model-driven, Windows/Linux quick start, testing commands, results (real run
  pending; fake example; integrity benchmark), evaluation, privacy/responsible
  AI, limitations, AI tools used (with a placeholder line), repository layout.

**Architecture**

- `docs/04_ARCHITECTURE.md`: data flow from the phone to the committee, a
  component table (module, responsibility, LLM yes/no), trust boundaries, the
  D1–D10 decision table with links, and the Mermaid source.
- `docs/architecture.png`: the same diagram rendered with `mermaid-cli` (local
  Chrome via `PUPPETEER_EXECUTABLE_PATH`, 2× scale, white background).

**Licence and setup**

- `LICENSE`: MIT, "Saakshi team, 2026". The bundled fonts already ship their OFL
  licences beside them (`web/public/fonts/notosanssinhala-OFL.txt`,
  `notosanstamil-OFL.txt`); nothing else is vendored.
- `scripts/setup.sh` and `scripts/setup.ps1`: find Python 3.11+, Node and ffmpeg,
  create `.venv` only if missing, `pip install -e ".[dev]"`, `npm ci` and
  `npm run build` in `web/`, then print the exact next command with the venv
  interpreter. Idempotent, no admin rights, no system packages.

**Hygiene and CI**

- `scripts/repo_hygiene.py`: walks every blob in every ref (`git rev-list
  --objects --all`), checks for committed audio/video, images outside
  `docs/screenshots/` and `web/public/`, blobs over 5 MB, `AIza…` keys, `.env`
  files, `service-account*.json` and Sri Lankan NIC patterns; prints findings and
  exits 1. Standard library only, so CI needs no install.
- `.github/workflows/ci.yml`: three jobs on every push and PR — `pytest` (with
  ffmpeg from apt), Vitest + `tsc`/Vite build, and `repo_hygiene` with
  `fetch-depth: 0`. No secrets: the tests are offline.

No application code was changed (`git diff main -- src web` is empty apart from
the stacked branches' own work).

## How to run

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$env:GEMINI_API_KEY = "..."
.venv\Scripts\python.exe -m saakshi.serve --port 8000
```

```bash
bash scripts/setup.sh
export GEMINI_API_KEY=...
.venv/bin/python -m saakshi.serve --port 8000     # .venv/Scripts/python.exe on Windows
```

Then open <http://127.0.0.1:8000>, or `--host 0.0.0.0` for a phone on the same
Wi-Fi. `SAAKSHI_FAKE_LLM=1` serves canned output for UI work only.

## Tests

```
python -m pytest                                 219 passed in 24.86s
cd web && npm test                               14 passed (5 files)
cd web && npm run build                          tsc --noEmit clean, vite build ok
SAAKSHI_FAKE_LLM=1 python scripts/e2e_smoke.py   PASS: assessed as needs_measurement
python scripts/repo_hygiene.py                   exit 0 (see below)
```

### `repo_hygiene.py` output (full history)

```
repo_hygiene: scanned 254 blobs across all refs
suppressed [nic] 9a926572e7170f60878982ba3064747de52af942 (tests/api/test_api_validation.py: fake NICs used to assert rejection)
suppressed [nic] a4b58bdeaf436abbaaf82be09e3d2c228bfb8afc (web/src/__tests__/api.test.ts: fake NIC used to assert the client error)
OK: no committed media, secrets, large files or NIC-like strings.
```

No audio/video is committed anywhere in the history, the largest blob is a
341 KB screenshot, and no key, `.env` or service-account file appears. The two
NIC matches are deliberately fake, sequential-digit values (old and new format)
that rejection tests feed to the API and the web client. They are exempted by
exact blob SHA with a printed reason, not by path, so an edited or new file (new
SHA) is scanned normally.

### CI

[Run 47123094568](https://github.com/RealRren/SAKSSHI/actions/runs/47123094568) on
this branch: `pytest`, `Vitest and build` and `repo hygiene` all **success**.
The only annotations are GitHub's Node 20 deprecation notices for the action
runtimes themselves (`actions/checkout`, `actions/setup-node`); the project still
targets Node 20 in `setup-node`, as the workflow says.

### README quick start on a fresh clone

Cloned the branch into a temp directory and followed the quick start:

- `bash scripts/setup.sh` → exit 0 (created `.venv`, installed the package,
  `npm ci`, built `web/dist`).
- `powershell -ExecutionPolicy Bypass -File scripts/setup.ps1` → exit 0 on the
  same clone (idempotent; it did not recreate the venv).
- `.venv/Scripts/python.exe -m saakshi.serve --port 8099` with
  `SAAKSHI_FAKE_LLM=1` → `/api/health` returned `{"status":"ok","fake_llm":true}`
  (200) and `/` returned 200.
- `git status` in the clone was clean afterwards: `.venv`, `node_modules`,
  `web/dist` and `data/` are all ignored.

No step failed. The only fix the run produced: the setup scripts now print the
venv interpreter in the next-command hint instead of a bare `python` (which on
Windows can resolve to the Microsoft Store stub).

## Acceptance criteria

| Requirement | Status | Evidence |
| --- | --- | --- |
| CI green on the PR (link it) | met | [run 47123094568](https://github.com/RealRren/SAKSSHI/actions/runs/47123094568): pytest, Vitest+build and repo hygiene all `success` |
| `repo_hygiene.py` clean on the full history, or every finding listed with a proposed fix | met, with two documented synthetic exceptions | output above; exception list in `scripts/repo_hygiene.py` |
| README quick start followed on a fresh clone; any failing step noted | met | fresh-clone run above (both scripts, HTTP checks); no step failed |
| No new features, no code changes beyond scripts/CI unless a quick-start step is broken | met | only `README.md`, `docs/04_ARCHITECTURE.md`, `docs/architecture.png`, `LICENSE`, `scripts/`, `.github/` changed |
| README sections: pitch, problem (3 sentences, cited), does/does not, feature table with evidence, Google AI usage, quick start, testing, results, privacy/responsible AI, limitations, AI tools | met | `README.md` |
| Every quoted number is generated or a test count | met | fake results linked as fake; only test counts and the existing integrity benchmark are quoted |
| `docs/04_ARCHITECTURE.md` with Mermaid diagram, component table, D1–D10 links | met | `docs/04_ARCHITECTURE.md` |
| `docs/architecture.png` rendered, or a note that it is missing | met | `docs/architecture.png`, rendered with mermaid-cli |
| `LICENSE` MIT, holder "Saakshi team, 2026"; font licences beside assets | met | `LICENSE`, `web/public/fonts/*-OFL.txt` |
| `scripts/setup.ps1` and `scripts/setup.sh`, idempotent, no admin | met | both run on a fresh clone; second run of `setup.ps1` reused `.venv` |
| `.github/workflows/ci.yml`: pytest with ffmpeg, Vitest, tsc, repo_hygiene | met | `.github/workflows/ci.yml` |

## Deviations from spec and why

1. **Stacked on PRs #5, #6 and #7.** All three are reviewed PASS but still open,
   and the spec's base is "`main` after PRs #5–#7 are merged". `main` therefore
   lacks the report, integrity and evaluation code the README must describe, so
   this branch starts at `main` and merges `task/007-evaluation-runner` (which
   already contains #5 and #6). Once those merge, PR #8 shows only SPEC-008.
2. **`repo_hygiene.py` NIC exceptions.** A scanner cannot know that a
   sequential-digit value in a rejection test is fake. Rather than weaken the
   check by ignoring `tests/`, two exact blob SHAs are exempt with a printed
   reason; any new or edited file has a different SHA and is still scanned.
   Listed above.
3. **The diagram is rendered with the local Chrome.** `mmdc` was run through
   `npx` with `PUPPETEER_EXECUTABLE_PATH` so it did not download a browser; the
   PNG is committed and the command (save the Mermaid block as
   `architecture.mmd` first) is in the doc.
4. **README is 202 lines.** The spec says "under about 200"; the feature table,
   the honest "pending" rows and the required sections did not fit in fewer
   without dropping evidence.
5. **One image exception.** `docs/architecture.png` is the one committed image
   outside `docs/screenshots/` and `web/public/`, so `repo_hygiene.py` names that
   exact path as allowed (it is a rendered diagram, not a photograph). The rule
   is written next to the list in the script and in its docstring.
6. **CI has three jobs, not one.** Separate `pytest`, web and hygiene jobs give
   faster and clearer failures; all run on every push and PR.

## Open questions / risks

- **CI is green on the push and PR runs**, including the full-history hygiene
  scan; the workflow has not yet been run on a fork or with a cold npm cache
  beyond GitHub's own cache.
- **The README depends on the stacked PRs.** Until #5–#7 merge, the branch's own
  README links describe code that `main` does not have yet.
- **No real model run** is recorded anywhere, and the README says so; the lead's
  real evaluation is still the outstanding number for the submission.
- **`architecture.png` will need re-rendering** if the diagram changes, and it
  needs a browser on the machine doing it.
