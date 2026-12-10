# PROJECT_STATE — Saakshi

Last updated: 2026-12-10 22:30 (Asia/Colombo) by Claude
Next update due: after submission (deadline **today, 10 Dec 23:59**)

> Owned by Claude (architect/reviewer). The lead is **Chandima**. Team: Umal, Chamath, Pavindu, Chandima.
> Talk to Chandima directly. Never write "ask Chandima" or "the lead should" to him. Keep messages short and plain.

## 1. Where we are (10 Dec, ~22:30)

- Software is feature-complete. PRs #1–#14 merged. **PR #16 (SPEC-012, prompt v4) is open, NOT to be merged**: v4 did not improve results; app keeps v3.
- **Eval done (8 Dec)** on 6 clips in `F:\Clips\eval` (5 stock footage, free to use; 1 household `real-walls-03`), labels in `F:\Clips\labels`, one annotator, no undamaged video.
  - First run `run13351`, original labels: F1 0.556 (P 0.625, R 0.500).
  - **Re-scored `run17922`, corrected labels: F1 0.632 (P 0.750, R 0.545). Lead chose this for the closing slide**, with the caveat that labels were corrected after the first run (frames did not show the cracking first labelled). Originals kept in `F:\Clips\labels_original_before_0812`.
  - v4 prompt run `runs\v4`: F1 0.556, not adopted.
  - **`F:\SAKSSHI\evaluation\RESULTS.md` currently shows the v4 run (0.556), not run17922.** Use `runs\run17922\metrics.json` for the closing numbers.
  - Models: run17922 used gemini-3.8-flash throughout; run13351 and v4 had some calls on fallback gemini-3.5-flash-lite.
  - Weak spots: roof covering and door/window damage mostly missed.
- **Submission text written** (on the lead's PC, not in git): `F:\Clips\submission\evaluation_section.md` (results table, limits, closing-slide score, model note) and `language_note.md` (si/ta machine-translated, **not reviewed by a native speaker**: final, no native check will happen).
- **Screenshots** in `F:\Clips\screenshots`: 01 dashboard, 03/04 review, 05 result. `02_review_CANNED_do_not_use.jpg` is fake test data: never use.
- **Demo inspection on the lead's PC:** `HH-2026-DEMO01` (`insp-6fbfa6f9f5`), GN-42 (Moratuwa), load-bearing, Sinhala. Walls clip analysed for real; 2 findings accepted by "Demo Reviewer" (wall cracking/spalling, surface finish). No damp finding and no evidence-check rejection on it. Assessment input saved 10 Dec: foundation+walls 40, roof 30, electrical 0, floor 10, RCC crack width 0.5 mm (demo value, not measured), rest Not measured, NBRO Unknown → overall "Criterion met" (5.III via crack), 5.IV/5.VI Needs measurement, 5.II Needs NBRO certificate, 5.I Not met. Integrity: "capture time too old" warning (stock clip file date 2022) plus missing roof/foundation/floor components, not acknowledged.
  - `HH-2026-0117` (`insp-1a67f61409`) is **canned fake-mode data: never show it**.
- **Demo video (in progress tonight):** each of the 4 records one segment on their own laptop from GitHub with their own Gemini key; Chandima shares 2 stock clips by Drive (`struct-collapse-01.mp4` walls, `struct-ruin-05.mp4` roof). Umal joins clips 1→2→3→4, ≤3:00.
  - Split: Umal 0:00–0:55 intro+capture; Chamath 0:55–1:30 review; Pavindu 1:30–2:10 assessment+result (recreates DEMO01 on his laptop with the same values above); Chandima 2:10–2:55 integrity, Sinhala report, closing slide (F1 0.63 + caveat + repo URL).
  - Per-person PDF scripts: `F:\Clips\submission\scripts\` (1_Umal … 4_Chandima, plus 0_How_to_open_the_app.pdf which assumes `saakshi.cmd` and is wrong for teammates). Run sheet: `F:\Clips\submission\DEMO_RUNSHEET_4_PEOPLE.md`.
  - `saakshi.cmd` is local-only, not in git. Teammates start with `scripts\setup.ps1` then `python -m saakshi.serve --port 8000`.
  - Each person's AI findings will differ; nobody edits model output. Chamath should not claim to show a rejected claim or damp finding unless his run actually has one.
  - Opening claim "tens of thousands of damaged houses" + committee backlog has **no source in the repo**: source it on screen or cut.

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

## 3. Open questions

| # | Question | Status |
| --- | --- | --- |
| Q2 | Antigravity +5 bonus screenshot (PR #12 built in Antigravity) | confirm screenshot is in the submission |
| Q3 | Native-speaker check of si/ta | **Will not happen** (lead, 9 Dec). Submission states machine-drafted, unreviewed |
| Q4 | GN/TO review of the report | Did not happen; say so honestly |
| Q5 | "65% of the entire structure" = s5.V weighted %? | Unresolved; flagged in app and submission |
| Q6 | NDRSC/02/04/10 Sinhala PDF | Not read; say so |
| Q7 | Tilt "1/150 (0.0067)" vs 0.00667 | Used as written; flagged |

## 4. Next actions (tonight, before 23:59)

- [ ] Team records 4 segments; Umal joins; check ≤3:00, no TEST MODE banner, no faces/house numbers/IDs, 1080p.
- [ ] Closing slide: F1 0.63 (run17922) + label-correction caveat + repo URL.
- [ ] Paste `evaluation_section.md` and `language_note.md` into the submission; list all AI tools used (Gemini, Claude, Freebuff, Antigravity, Google Translate).
- [ ] Mention overdue/unfinished honestly: Q3, Q4, Q6, no undamaged video, 6 clips one annotator.
- [ ] Lead: run `scripts/repo_hygiene.py`, make repo public, submit.
- [ ] Leave PR #16 open or close it (not merged).
- [ ] **After the competition:** rotate the Gemini key from 3 Dec (it is in chat history) and any keys teammates made tonight if shared.
- Later: finalists 21 Dec; showcase 3 Jan 2027, Colombo.

## Local-only items on the lead's PC (not in git)
- `F:\SAKSSHI\saakshi.cmd` menu (1 update, 2 live test, 3 eval, 4 phone/LAN, 5 PC app, 6 key, 0 exit) and `live.cmd`.
- `F:\Clips\` holds clips, labels, runs copies, submission text, scripts and screenshots. Raw footage never enters the repo.
- The PC terminal is click-only for Claude (no typing). Claude can use the device shell on connected folders and the built-in browser at http://127.0.0.1:8000 when the app is running.

## 5. Key facts (verified 2 Dec 2026)

- Deadline Thu 10 Dec 23:59. Demo video **3 min or less**. Code in a **public repo**. All AI tools used must be listed.
- Finalists announced 21 Dec; showcase 3 Jan 2027 at Monarch Imperial, Colombo (in person).
- Judging: impact 25 / Google AI and depth 25 / innovation 20 / prototype 15 / presentation 10 / responsible AI 5.
- Details: `docs/01_COMPETITION.md`.

## 6. Session log (one line per session, newest first)

- 2026-12-10 — Claude: demo-day support. Saved DEMO01 assessment input; wrote 4-person run sheet and per-person PDF scripts; guided teammates; updated this handoff.
- 2026-12-09 — Claude: lead approved corrected-label score (F1 0.63) for the closing slide; wrote evaluation section and language note; demo review on DEMO01; screenshots.
- 2026-12-08 — Claude+lead: eval runs (run13351, run17922, v4); labels corrected with lead's approval; PR #16 (v4 prompt) opened, not adopted.
- 2026-12-04 — Claude: labelled 4 more photos (7 total); wrote NEXT_CHAT_PROMPT.md.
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
