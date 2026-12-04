# Submission draft: AI Kasthiram 2026 (Track 1)

> Draft by Claude, 4 Dec. Paste each section into the portal field of the same name.
> **[FILL]** = needs the lead or the team. **[RESULTS]** = replace with numbers from the generated `evaluation/RESULTS.md` only. Never type a number that isn't in that file.
> Order and weights follow https://hack.devfest.lk/challenge/ (checked 4 Dec).

---

## Overview (Presentation and clarity, 10%)

**Project name:** Saakshi

**One-line pitch:** Saakshi helps Grama Niladharis build a consistent, evidence-backed record of disaster-damaged houses. Gemini points to the exact video frame behind every finding, the officer confirms each one, and code checks it against the official NDRSC guideline.

**Track:** Track 1, Government Digitalisation

---

## Problem and impact (Impact and fit to the theme, 25%)

**The problem and who it affects**

After Cyclone Ditwah (Nov 2025), the government began paying damaged households through village and divisional committees. The Grama Niladhari documents each house. Three problems slow this down and make it hard to trust:

1. **Too few officers.** There are about 11,500 GNs for 14,022 GN divisions (Sunday Times, 11 Jan 2026).
2. **No consistent assessment method on the ground.** Technical officers halted Ditwah relief work in Feb 2026 over the absence of a proper assessment circular (The Morning). The GN union publicly objected to payouts made without assessment and said officers don't want to carry that responsibility alone (Sunday Times, 25 Jan 2026).
3. **Evidence that is hard to check.** Budget Circular 08/2025(i) asks for GN certification and photographs, but photos aren't tied to findings. Thousands of cases are waiting at committees: 23,034 partially and 7,536 fully damaged houses, as reported in Parliament (Sunday Times, 25 Oct 2026).

It affects households waiting for relief, GNs who carry the responsibility, and the Divisional Valuation Committees who must decide.

**Impact in your track**

- **For the GN:**
  - a guided, component-by-component checklist on an ordinary phone browser, in Sinhala, Tamil or English
  - AI-proposed findings that each cite the exact frames, which the officer confirms or corrects
  - a ready report instead of a handwritten one
- **For the committee:**
  - one evidence pack per house: every finding shown with its photo frame and who confirmed it
  - each official criterion from **NDRSC Guideline 10/2026, s5** shown as met / not met / needs measurement / needs NBRO certificate
  - integrity flags for reused photos
- **For citizens:** more consistent decisions, and a record they and an appeal committee can understand.
- **Adoptable by a public office:** it works in a browser with no app install, runs on one laptop or server, uses the government's own published rules as editable data, and fits the existing GN → committee process instead of replacing it.
- **Personal data handled carefully:** pseudonymous household reference (NIC-like values are rejected); raw video stays on the office machine; never in the public repo; audit log of every action.

**[RESULTS]** Time per house and agreement with officers, if measured. Otherwise say "not yet measured".

---

## Solution and Google AI (Google AI and technical depth, 25%)

**What you built**

A working web app plus backend that runs the whole inspection:

1. Create an inspection.
2. Capture one short video or photos per house component (roof, walls, foundation, floor, doors/windows, electrical, water marks, slope), with an optional typed or voice note.
3. **Gemini** proposes damage observations. Each one must cite frame IDs from a frame index that our code builds with ffmpeg.
4. Code rejects any claim citing a frame that doesn't exist. A **second, independent Gemini call** sees only the cited frames and re-checks the claim.
5. The officer reviews. The system won't let them accept a finding until they have opened its frames full-size, and every action is audit-logged.
6. The officer enters measurements (crack mm, tilt mm, % of foundation).
7. A deterministic **rules engine** applies NDRSC Guideline 10/2026 s5 from a versioned YAML file.
8. **Integrity checks** flag reused or near-duplicate images across houses and suspicious capture times.
9. An **evidence report** in Sinhala, Tamil or English, versioned and SHA-256 hashed, printable to PDF.

**Google AI products used:** Gemini API via Google AI Studio (`google-genai` SDK). Models: Gemini 3.8 Flash is the configured primary model, with automatic fallback to Gemini 3.5 Flash-Lite (`config/models.yaml`). In the only live run so far, Flash-Lite was the model that answered (3.8 Flash returned 503).

**How you use Google AI**

- **Visual damage extraction:** Gemini reads labelled frames and returns typed JSON (structured output): component, indicator code, description, cited frame IDs, visible vs needs-measurement, confidence.
- **Independent grounding check:** a second Gemini call, given only the cited frames, answers yes/no/unclear.
- **Sinhala/Tamil voice notes:** Gemini summarises an officer's spoken note into English key terms. This is context for the extraction, never evidence.
- **Report translation:** Gemini translates finding descriptions into Sinhala or Tamil, printed beside the English original and labelled as machine translation.
- **Where we deliberately don't use AI:** rules, thresholds, calculations, integrity checks and report assembly are ordinary tested code. An LLM never decides eligibility, safety or money.

**Architecture:** phone browser (React) → FastAPI → ffmpeg frame index → Gemini extraction → frame-ID validation → Gemini re-check → SQLite + audit log → officer review → rules engine (YAML) → integrity checks → evidence report → Divisional Valuation Committee. See `docs/04_ARCHITECTURE.md`.

**Other tools and services:** Python, FastAPI, SQLite, ffmpeg, Pillow/imagehash, Pydantic, Jinja2, React + TypeScript + Vite, pytest, Hypothesis, Vitest, GitHub Actions CI. Fonts: Noto Sans Sinhala/Tamil (OFL).

**Architecture diagram:** upload `docs/architecture.png` (**[FILL]**: or the simplified landscape version, if made).

---

## What's new (Innovation and originality, 20%)

**What makes it different**

Gemini analysing an inspection video is not new on its own. Insurers and earlier hackathon projects already do it, and we say so. What we found no existing equivalent for is this combination:

1. **Built on Sri Lanka's actual rule-set.** Findings map to the NBRO indicators in NDRSC Guideline 10/2026, which are encoded as cited, versioned data, not a generic "minor/major" scale.
2. **Evidence by construction.** Our code, not the model, owns the frame index. A claim that cites a non-existent frame is rejected automatically, and a second Gemini call re-checks every claim against only its cited frames.
3. **Honest about measurement.** Most official thresholds (25 mm tilt, 0.3 mm cracks, 1/150 out-of-plumb) can't be measured from a phone video. Saakshi marks them "needs measurement" instead of guessing.
4. **Built to protect the officer.** It answers the GN union's concern about carrying responsibility alone. The GN becomes a reviewer with a documented record, and the system enforces that they looked at the evidence before accepting it.
5. **Separate from the government's Compensation Management System (UNICEF/NDRSC, May 2026).** That system handles claims; Saakshi creates the evidence pack that could feed it.

---

## Working prototype (15%)

- **Demo video:** **[FILL]** link (3 minutes or less)
- **Code repository:** https://github.com/RealRren/SAKSSHI (**make it public before submitting**; run `scripts/repo_hygiene.py` first)
- **Live link:** **[FILL]** or "Not hosted; runs locally with one command (`python -m saakshi.serve`)."
- **What works today:**
  - End to end: capture → Gemini extraction → frame validation → Gemini re-check → officer review with enforced frame viewing → measurements → rules engine → integrity flags → si/ta/en report.
  - One live Gemini run on one real photo: it was answered by Flash-Lite and mislabelled peeling paint as structural cracking. The prompt fix is not yet re-run live. **[RESULTS]**: precision, recall, grounding rate and false positives on undamaged images, from `evaluation/RESULTS.md`, with sample size and the staged/real split.
  - Automated tests: **[FILL from CI]** pytest + Vitest, plus a repo hygiene check, running in GitHub Actions.
  - Integrity benchmark (`evaluation/INTEGRITY_RESULTS.md`): catches exact, resized, recompressed and brightened copies; does **not** catch 25% crops or re-filmed copies, and we report that.
  - Not yet: native-speaker review of the Sinhala/Tamil text; real GN field trial.

---

## Responsible AI and what's next (5%)

**Risks and safeguards**

- *AI invents damage* → frame-cited structured output; code rejects unknown frames; an independent re-check; the officer must open every cited frame before accepting.
- *Overclaiming structural damage* → non-structural codes (paint, damp, roof covering) never count toward official criteria; measurable thresholds stay "needs measurement".
- *Automation bias* → no pre-ticked accepts; enforced frame viewing; reasons required for edits and rejections; full audit log.
- *AI making decisions* → the system never outputs eligibility, an amount or "safe/unsafe". The fixed referral reads: "Final decision rests with the Divisional Valuation Committee".
- *Privacy* → pseudonymous IDs; NIC-like values rejected; raw media kept off the public repo (CI hygiene scan of full git history); no faces or ID documents in test data; written consent for real clips.
- *Gaming* → reuse and near-duplicate checks across houses, clearly labelled as not forensic-grade.
- *Policy ambiguity* → we flag it openly: the meaning of "65% of the entire structure" (s5.I vs s5.V weights) and the 1/150 vs 0.0067 discrepancy.
- *Unverified rule-set* → `config/rules/ndrsc_drs_10_2026.yaml` is marked DRAFT. It has not yet been checked line by line against the guideline PDF by a second person (`verified_by: null`). Verification is pending; no committee should rely on it before that.

**What's next**

1. A field trial with one Divisional Secretariat: GN time per house, and agreement with technical officers.
2. Native-speaker review of the Sinhala and Tamil text.
3. Partial-damage costing, using the NBRO rate structure with measured quantities.
4. Connecting to the NDRSC Compensation Management System.
5. On-premise or Vertex AI deployment for government data residency.

---

## Bonus points
- **Gemini credits claimed:** Yes. Attach the screenshot of "You're all set!" for project gdp-event-mkxtvf, taken 3 Dec.
- **Google Antigravity:** **[FILL]**. Answer yes only if part of the project was really built in Antigravity, and attach a screenshot.

## How you built it: AI tools used
- Gemini API (in the product)
- Claude (research, specifications, architecture and PR review)
- Freebuff (coding agent; wrote the code from the specs)
- **[FILL]**: any other tool a team member used (e.g. Antigravity, Copilot)
