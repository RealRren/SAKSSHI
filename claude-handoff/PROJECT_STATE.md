# PROJECT_STATE — Saakshi

Last updated: 2026-12-02 22:50 (Asia/Colombo) by Claude (research + planning session)
Next update due: after the Day-1 spike (3 Dec)

> Owned by Claude (architect/reviewer). Updated after every PR review.
> Loop: Claude writes SPEC in `freebuff-tasks/` -> Freebuff builds on `task/NNN-<slug>` + report + PR -> Claude reviews, logs in `REVIEWS.md`, updates this file, issues the next prompt.

## 1. Where we are

- Research and feasibility report: **done** (see README link).
- Verdict: **conditional GO**, with the project reframed (below) and a go/pivot gate at the end of 4 Dec.
- SPEC-001 spike harness: **PASS (PR #1)**, merge it. Not yet run against the live API.
- SPEC-001 to SPEC-004 merged (harness, rules, backend, web app).
- SPEC-005 evidence report: **PASS (PR #5)**, to merge.
- SPEC-001 to 009: **all merged into main** (3 Dec 22:10). #3, #6, #7, #8 closed as included in later PRs.
- **First live Gemini run done (3 Dec, 22:07)**: pipeline works; taxonomy gap found. **SPEC-010 reliability + codes issued.** Still blocked on data: no live Gemini run and no labelled clips yet. Still missing: a real Gemini run on real clips (lead). Day-1 spike (lead) still pending; credit ends 3 Dec 22:13.

## 2. Decisions made (do not reopen without new evidence)

| # | Decision | Why | Source |
| --- | --- | --- | --- |
| D1 | Position Saakshi as **"an evidence pack for the Divisional Valuation Committee, built on NDRSC Guideline 10/2026"** | Official criteria need physical measurements that video can't make; avoid overclaiming | `docs/02_OFFICIAL_METHODOLOGY.md` |
| D2 | **Frame-ID grounding**: code extracts and numbers frames; Gemini may only cite existing frame IDs; second Gemini call re-checks each claim | Gemini timestamp accuracy is unpublished | `docs/decisions/ADR-001-frame-id-grounding.md` |
| D3 | **One clip per checklist component** (roof, walls, ...) instead of one long walkthrough | Makes segmentation deterministic | `docs/03_MVP_SPEC.md` |
| D4 | Rules engine is **pure Python, no LLM**, rules stored as versioned data with citations | Brief's deterministic principle; policy may change | `config/rules/` |
| D5 | System never outputs "eligible", an amount, or "safe/unsafe". Only "criterion X met / needs measurement / refer to committee" | Human decision-making stays central | brief section 2 |
| D6 | Partial-damage costing (NBRO 2020 rate schedule) is **out of MVP** | Needs measured quantities; applicability unverified | report section 2.2 |
| D8 | An unset `nbro_*` input keeps 5.III pending; officers record "no NBRO recommendation" explicitly | Honest status, no silent defaults | REVIEWS #2 |
| D9 | An observation can't be accepted until that reviewer has opened its cited frames (enforced by the API) | Guards against officers rubber-stamping AI output | SPEC-003 |
| D10 | Reports are HTML with print CSS and bundled Noto Sans Sinhala/Tamil; PDF via the browser's Save as PDF. No server-side PDF library | Sinhala needs complex text shaping that ReportLab can't do; WeasyPrint needs GTK on Windows | SPEC-005 |
| D7 | Raw household footage never enters the public repo | Competition requires a public repo | `.gitignore`, `data/README.md` |

## 3. Open questions (owner -> answer by)

| # | Question | Owner | By |
| --- | --- | --- | --- |
| Q7 | 10/2026 writes the tilt limit as "1/150 (0.0067)", but 1/150 = 0.00667. We use 0.0067 as written and flag it | Research | flag in submission |
| Q2 | Build part of the project in Google Antigravity for the +5 bonus? | Lead | 3 Dec |
| Q3 | Who on the team speaks Sinhala and who speaks Tamil (for voice notes and rating report quality)? | Team | 3 Dec |
| Q4 | Can we reach one GN or Divisional Secretariat Technical Officer for a 15-min report review? | Team | 5 Dec |
| Q5 | Does "65% of the entire structure" (10/2026 s5.I) mean the value-weighted % in s5.V? (Unresolved in the text) | Research | flag in submission |
| Q6 | Content of NDRSC/02/04/10 (6 Jan and 14 Jan 2026), Sinhala scanned PDF, not yet read | Sinhala reader | 5 Dec |

## 4. Next actions (in order)

- [x] Gemini credits claimed 3 Dec 10:04 (project `gdp-event-mkxtvf`, credit ends 3 Dec 22:13). Proof screenshot kept outside the repo.
- [ ] Confirm all 2-4 members are on the team **before 5 Dec, 23:59**.
- [ ] **3 Dec:** run the Day-1 spike: `spikes/day1_feasibility/PLAN.md`.
- [ ] **3 Dec (parallel):** a teammate verifies `config/rules/ndrsc_drs_10_2026.yaml` line by line against the guideline PDF.
- [ ] **3-6 Dec:** film and label the eval set: `data/README.md`.
- [ ] **End of 4 Dec:** go/pivot gate (criteria in `docs/03_MVP_SPEC.md` section 5).

## 5. Key facts (verified 2 Dec 2026)

- Deadline Thu 10 Dec 23:59. Demo video **3 min or less**. Code in a **public repo**. All AI tools used must be listed.
- Finalists announced 21 Dec; showcase 3 Jan 2027 at Monarch Imperial, Colombo (in person).
- Judging: impact 25 / Google AI and depth 25 / innovation 20 / prototype 15 / presentation 10 / responsible AI 5.
- Details: `docs/01_COMPETITION.md`.

## 6. Session log (one line per session, newest first)

- 2026-12-03 — Claude: merged #5 and #9 (contains #6-#8).
- 2026-12-03 — Lead+Claude: first live run; Claude wrote SPEC-010.
- 2026-12-03 — Claude: reviewed #9 (PASS).
- 2026-12-03 — Claude: wrote SPEC-009.
- 2026-12-03 — Claude: reviewed #8 (PASS). Paused feature specs pending real data.
- 2026-12-03 — Claude: reviewed #7 (PASS); wrote SPEC-008.
- 2026-12-03 — Claude: reviewed #6 (PASS); wrote SPEC-007.
- 2026-12-03 — Claude: reviewed #5 (PASS); wrote SPEC-006.
- 2026-12-03 — Claude: reviewed + merged #4 (and #3); wrote SPEC-005.
- 2026-12-03 — Claude: merged #1 and #2; reviewed #3 (PASS); wrote SPEC-004.
- 2026-12-03 — Lead: claimed Gemini credits (+5 bonus proof).
- 2026-12-03 — Claude: reviewed PR #2 (PASS); wrote SPEC-003.
- 2026-12-02 — Claude: reviewed PR #1 (PASS); wrote SPEC-002.
- 2026-12-02 — Claude: moved to Freebuff loop; wrote SPEC-001.
- 2026-12-02 — Claude: research, feasibility report, repo scaffold and handoff docs.
