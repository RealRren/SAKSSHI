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

## Repo layout

```
claude-handoff/       PROJECT_STATE.md (state, decisions) + REVIEWS.md (PR review log), Claude-owned
freebuff-tasks/       SPEC-NNN task specs for Freebuff + reports/
AGENTS.md             rules every coding agent must follow
docs/                 brief, competition rules, methodology, spec, tests, schedule
docs/decisions/       architecture decision records (ADRs)
docs/research/        sources and research notes
config/rules/         official assessment rules as versioned data (no code)
spikes/               throwaway feasibility experiments
data/                 evaluation data protocol (raw footage NEVER committed)
evaluation/           benchmark results (real numbers only)
```
