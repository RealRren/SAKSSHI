# SPEC-008: Submission readiness (README, architecture, setup, repo hygiene)

Branch: `task/008-submission-readiness` | Report: `freebuff-tasks/reports/008-report.md` | PR into `main`
Base: `main` after PRs #5–#7 are merged.
Read first: `AGENTS.md`, `docs/01_COMPETITION.md` (template fields), every `freebuff-tasks/reports/*.md`.

## Goal
Make the public repo something a judge can understand in 2 minutes and run in 10. Only describe what exists. Every claim must point to code or a test.

## Deliverables
1. **`README.md` rewrite** (keep it under about 200 lines):
   - one-line pitch, and the problem in 3 sentences, each citing `docs/02_OFFICIAL_METHODOLOGY.md` / `docs/research/SOURCES.md`
   - a "What Saakshi does / does not do" box: the "does not decide eligibility, compensation or safety" wording
   - "What works today": a table of feature → status → evidence (test file or command). Mark honestly anything only tested in fake mode.
   - Google AI usage: models from `config/models.yaml`; where Gemini is used (extraction, recheck, voice, translation) and where it is deliberately not used (rules, integrity, report assembly)
   - quick start on Windows and Linux: prerequisites (Python 3.11+, Node 20+, ffmpeg), install, `GEMINI_API_KEY`, build web, `python -m saakshi.serve`, open on a phone on the same Wi-Fi
   - testing: the pytest, Vitest and e2e commands, and how to run the evaluation (link to the SPEC-007 docs)
   - results: link `evaluation/RESULTS.md` if it exists, otherwise state "Real-model evaluation pending". **Never quote a number that isn't in a generated file.**
   - privacy and responsible AI (data minimisation, no raw media in the repo, D9 viewing rule, audit log, human decision), a limitations list, and an AI-tools-used list (Gemini, Claude, Freebuff). Leave a placeholder line for any others the lead adds.
2. **`docs/04_ARCHITECTURE.md`** with a **Mermaid** diagram covering:
   - phone browser → FastAPI
   - ffmpeg frame index
   - Gemini extraction → frame-ID validation → Gemini recheck
   - officer review (D9) → assessment input → rules engine (YAML)
   - integrity checks → evidence report (si/en) → committee
   Add a component table (module path, responsibility, LLM yes/no) and the key decisions D1–D10 with links.
   Also export the diagram as `docs/architecture.png`, rendered with mermaid-cli if available. Otherwise note that it's missing; the lead can render it.
3. **`LICENSE`** (MIT, holder "Saakshi team, 2026"). Check that every bundled asset licence (fonts OFL) sits beside its asset.
4. **`scripts/setup.ps1` and `scripts/setup.sh`**: create the venv, install the Python package with dev extras, `npm ci` and build in `web/`, check that ffmpeg is on PATH, and print the next command. Make them idempotent, with no admin rights needed.
5. **`scripts/repo_hygiene.py`**: scans the **entire git history** (`git log --all` objects) for:
   - media files (mp4/mov/m4a/wav/3gp, and jpg/png outside `docs/screenshots` and `web/public`)
   - files over 5 MB
   - API-key patterns (`AIza[0-9A-Za-z_-]{35}`), `.env` files, `service-account*.json`
   - strings matching a Sri Lankan NIC pattern
   It prints the findings and exits non-zero if any exist. Run it and paste the output in the report.
6. **`.github/workflows/ci.yml`**: pytest (with ffmpeg via apt), Vitest, tsc and repo_hygiene on every push and PR. No secrets needed, because tests are offline.

## Acceptance
- [ ] CI is green on the PR (link it).
- [ ] `repo_hygiene.py` is clean on the full history, or every finding is listed with a proposed fix.
- [ ] README quick start followed on a fresh clone by you; note any step that failed.
- [ ] No new features, and no code changes beyond scripts/CI unless a quick-start step is broken (report it).

## Out of scope
Demo video, submission template text (the lead and Claude will do those), new features.
