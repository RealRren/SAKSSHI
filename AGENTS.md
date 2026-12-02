# AGENTS.md: rules for any coding agent working in this repo

Applies to Claude Code, Freebuff and any other assistant. Read `claude-handoff/PROJECT_STATE.md` first, every session.

## Non-negotiables

1. **No invented observations.** Gemini output is a *proposal*. Each observation must cite `frame_ids` that exist in the frame index. Code rejects anything else; prompting alone is not enough.
2. **No LLM for deterministic work.** Rules, thresholds, percentages, validation, hashing, integrity checks and report assembly are ordinary code with unit tests.
3. **No automated decisions.** Never output "eligible", "not eligible", a compensation amount, or "structurally safe/unsafe". Allowed: `criterion_met`, `criterion_not_met`, `needs_measurement`, `needs_nbro_certificate`, `refer_to_divisional_valuation_committee`.
4. **Rules come from `config/rules/*.yaml` only.** Every rule carries `source`, `section`, and `effective_from`. Do not hard-code thresholds elsewhere. Do not add a rule without a citation.
5. **Privacy.** Never commit raw video, audio, faces, names, NIC numbers or GPS. Use pseudonymous `household_ref`. See `data/README.md`.
6. **Honest results.** Never fake AI output, never present manually prepared results as automated, never hide failing tests. Label data `staged` or `real`.
7. **Do not start a new module without a spec** in `docs/03_MVP_SPEC.md` or an ADR in `docs/decisions/`.

## Engineering conventions (proposed, confirm with lead before first code)

- Python 3.11+ backend; typed schemas with Pydantic v2; pytest (+ Hypothesis for rule properties).
- React frontend (mobile-browser capture plus officer review UI).
- Gemini via the official `google-genai` SDK; model name in config, never inline.
- Every Gemini call logged as a JSON-lines trace: model, prompt hash, input frame IDs, raw response, parsed result, latency.
- Small focused modules; minimal dependencies (ffmpeg, imagehash, pydantic, google-genai).

## Workflow (Freebuff)

- Claude writes specs in `freebuff-tasks/SPEC-NNN-<slug>.md` and reviews PRs. Freebuff writes all code.
- One spec = one branch `task/NNN-<slug>` = one PR into `main`. Never commit to `main` directly.
- Do only what the spec asks. Anything unclear or out of scope: note it in the report, don't guess.
- Finish with `freebuff-tasks/reports/NNN-report.md` (use `freebuff-tasks/REPORT_TEMPLATE.md`), all tests passing, then push and open the PR.
- Do not edit `claude-handoff/`; Claude owns it.
