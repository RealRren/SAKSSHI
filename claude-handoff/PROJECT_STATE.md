# PROJECT_STATE — Saakshi

Last updated: 2026-12-06 00:10 (Asia/Colombo) by Claude
Next update due: after the first labelled evaluation run (RESULTS.md)

> Owned by Claude (architect/reviewer). Updated after every PR review.
> Loop: Claude writes SPEC in `freebuff-tasks/` -> Freebuff builds on `task/NNN-<slug>` + report + PR -> Claude reviews, logs in `REVIEWS.md`, updates this file, issues the next prompt.

## 1. Where we are

- **Built and merged (SPEC-001 to 009):**
  - frame harness and frame-ID grounding
  - rules engine (10/2026 s5)
  - FastAPI backend with audit log and D9
  - phone web app (en/si/ta)
  - evidence report (en/si/ta, versioned, hashed)
  - integrity checks with an honest pHash benchmark
  - evaluation runner
  - README, architecture doc, CI, repo hygiene
  - typed and voice officer notes
- CI is green on main. Tests: 281 pytest (CI) and 33 Vitest, all offline with a canned client.
- **First live Gemini run (3 Dec, 22:07, free-tier key), 1 wall photo:**
  - the pipeline works end to end
  - `gemini-3.5-flash-lite`: 1 grounded observation, recheck yes
  - 3.8-flash and 3.6-flash returned 503; 4-argon returned 404 (replaced by 4-carbon)
  - **Mislabel:** peeling paint and damp were coded as structural `wall_cracking_or_spalling`
- SPEC-010 and SPEC-011 merged (SPEC-011 was built by Claude: doctor, --lan, outage handling, landscape diagram). **All PRs #1–#14 merged; no open PRs.**
- Upload progress bar (PR #12) was built in Google Antigravity by the lead, which is the basis of the +5 bonus claim. Screenshots saved in `F:\SAKSSHI\data\private\screenshots` (git-ignored).
- Judge pack (zip of tracked files on main, no `claude-handoff/`, no private media) and `saakshi-judge-prompt.md` are on the lead's Desktop in `SAKSSHI judge pack`. Two outside AI reviews both scored the project 73/100; their gaps are addressed in PR #13 or listed below.
- Freebuff has no open task. Software is feature-complete; remaining work is data, video and submission.
- Lead's local helper `F:\SAKSSHI\saakshi.cmd` (menu: update, live test, eval, serve, key; asks for the key once and saves it with setx).
- Claude drafted `docs/submission/SUBMISSION_DRAFT.md` and `DEMO_SCRIPT.md` (4 Dec). The deadline is still **10 Dec 23:59** (re-checked 4 Dec); **teams lock 5 Dec 23:59**.
- **Blocking:** no labelled real clips yet, so there are no real metrics. The lead is collecting photos and videos from contacts (consent message drafted 3 Dec).
- Go/pivot gate (end of 4 Dec): both video and photos are supported, so the gate now only decides the **default capture mode** for the demo, based on the evaluation numbers.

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
| D11 | Model calls retry on 429/5xx, then fall back through `config/models.yaml` chains; the model actually used is recorded | First live run: 503s on 3.8/3.6 flash | SPEC-010 |
| D12 | Non-NBRO observation codes (surface finish, damp, roof covering, etc.) live in `config/observation_codes.yaml` and never affect rules | Live mislabel of paint/damp as structural | SPEC-010 |
| D13 | Label files must not contain `note:`, because the eval runner sends it to the model (answer leakage). Removed from live-walls-01 | Honest metrics | 4 Dec |
| D7 | Raw household footage never enters the public repo | Competition requires a public repo | `.gitignore`, `data/README.md` |
| D14 | `insufficient_evidence` stays in the rules file's allowed outputs. It is disclosed as outside the five-status list in README and the submission draft | Judge review (5 Dec) | PR #13 |
| D15 | The rules YAML stays DRAFT (`verified_by: null`). It is disclosed in README, the submission draft and this file. Verification by a second person is still needed | Judge review (5 Dec) | PR #13 |
| D16 | The one live run is described as one photo, answered by Flash-Lite, mislabelled. The prompt v3 fix is not yet re-run live | Judge review (5 Dec) | PR #13 |
| D17 | `opentelemetry-api` is pinned to `>=1.45,<1.46`. Version 1.46 changes the `get_logger` signature that FastAPI telemetry calls, and broke every app test in CI | CI failure (5 Dec) | PR #13 |

## 3. Open questions (owner -> answer by)

| # | Question | Owner | By |
| --- | --- | --- | --- |
| Q7 | 10/2026 writes the tilt limit as "1/150 (0.0067)", but 1/150 = 0.00667. We use 0.0067 as written and flag it | Research | flag in submission |
| Q2 | Build part of the project in Google Antigravity for the +5 bonus? | Lead | **Answered: yes** (PR #12, screenshots saved) |
| Q3 | No native-speaker reviewer on the team (lead, 5 Dec). Decision: the submission states that the si/ta text is machine-drafted and unreviewed | Team | **Decided** |
| Q4 | Can we reach one GN or Divisional Secretariat Technical Officer for a 15-min report review? | Team | 5 Dec |
| Q5 | Does "65% of the entire structure" (10/2026 s5.I) mean the value-weighted % in s5.V? (Unresolved in the text) | Research | flag in submission |
| Q6 | Content of NDRSC/02/04/10 (6 Jan and 14 Jan 2026), Sinhala scanned PDF, not yet read | Sinhala reader | 5 Dec |

## 4. Next actions (in order)

- [x] Gemini credits claimed 3 Dec (+5 bonus; proof screenshot kept outside the repo).
- [x] First live Gemini run (1 photo).
- [ ] **Lead, now:** in F:\SAKSSHI run `git checkout config/models.yaml` (undo the temporary flash-lite edit), `git checkout main`, `git pull`, then give Freebuff SPEC-010.
- [x] **Before 5 Dec 23:59:** team registered (lead confirmed 5 Dec).
- [ ] **4 Dec, ~10 AM:** claim the day's credit again and create a key **in the event project** (paid tier; don't send real household footage through the free key).
- [x] Team registered (lead confirmed 4 Dec).
- [x] 7 real items labelled by Claude (4 Dec): `F:\clips\eval\real-walls-01..07` (6 photos + 1 video `real-walls-03.mp4`, 19 frames) with labels in `F:\clips\labels`. Single annotator. **All non-structural** (paint, plaster, rising damp); 05/06 and 02/03 are the same walls. **Still needed:** structural cracks, roof damage, flood lines, doors/windows, and 3+ undamaged negatives.
- [ ] Lead: first eval run only after the labelled clips exist; then say "results ready". Do not run on the current single-photo label set (one file, `live-walls-01.yaml`).
- [x] Google Antigravity used for the upload progress bar (PR #12, merged). Screenshots saved in `data\private\screenshots`.
- [ ] **Overdue, top priority (lead, 5 Dec):** collect 20–30 clips or photos with consent (store in `F:\clips`, never in the repo); include undamaged negatives; two people label them per `data/README.md` and `evaluation/labels/`.
- [ ] A teammate verifies `config/rules/ndrsc_drs_10_2026.yaml` line by line against the guideline PDF. Still DRAFT, `verified_by: null` (D15).
- [ ] After SPEC-010 merges: `python -m saakshi.eval run` on the labelled set → `evaluation/RESULTS.md`; Claude tunes the prompt from the failures.
- [ ] Si/ta strings: no native speaker available (Q3). Submission states they are machine-drafted and unreviewed. Q4 GN/TO review still open if possible.
- [ ] **Feature freeze moved to 9 Dec** (lead's decision, 4 Dec). Demo video recorded 7–8 Dec; submission template last; **10 Dec** run `scripts/repo_hygiene.py`, make the repo public and submit.

## Local-only items on the lead's PC (not in git)
- `F:\SAKSSHI\live.cmd`: one-command live extract + recheck (excluded via `.git/info/exclude`). Needs `setx GEMINI_API_KEY ...` once.
- The free-tier key was pasted in chat on 3 Dec → **rotate it after the competition.**

## 5. Key facts (verified 2 Dec 2026)

- Deadline Thu 10 Dec 23:59. Demo video **3 min or less**. Code in a **public repo**. All AI tools used must be listed.
- Finalists announced 21 Dec; showcase 3 Jan 2027 at Monarch Imperial, Colombo (in person).
- Judging: impact 25 / Google AI and depth 25 / innovation 20 / prototype 15 / presentation 10 / responsible AI 5.
- Details: `docs/01_COMPETITION.md`.

## 6. Session log (one line per session, newest first)

- 2026-12-04 — Claude: labelled 4 more photos (7 total); wrote NEXT_CHAT_PROMPT.md.
- 2026-12-06 — Claude: updated this file for the Dec 5 state; judge reviews (73/100 twice) logged; merged #14 (handoff log for #12 and #13).
- 2026-12-05 — Claude: merged #12 (upload progress, built in Antigravity) and #13 (docs consistency and opentelemetry pin); rebuilt the judge zip.
- 2026-12-04 — Claude: merged #11; labelled 3 real items; removed a leaking note from live-walls-01; freeze moved to 9 Dec.
- 2026-12-04 — Claude: merged #10; built SPEC-011 itself; made saakshi.cmd.
- 2026-12-04 — Claude: reviewed #10 (PASS); drafted the submission and demo script.
- 2026-12-03 — Claude: rewrote PROJECT_STATE (clean status, next actions, D11/D12).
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
