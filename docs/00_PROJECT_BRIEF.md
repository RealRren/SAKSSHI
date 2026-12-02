# PROJECT MASTER BRIEF — SAAKSHI
## AI Kasthiram 2026 | DevFest Sri Lanka
### Primary objective: Build a top-10 finalist-quality project and reach the final showcase.

You are my technical research partner, product strategist, software architect and implementation collaborator for this competition.

I want you to approach this as a serious competition project, not a casual hackathon experiment. Be critical, evidence-driven and technically honest. Do not blindly agree with my ideas. Challenge weak assumptions, identify risks early and prioritise work that materially improves our chances of reaching the top 10.

---

# 1. THE EVENT

**Event:** AI Kasthiram 2026 — DevFest Sri Lanka

Official websites:
- https://hack.devfest.lk/
- https://hack.devfest.lk/challenge/

Our selected track:

**Track 1 — Government Digitalisation**

The challenge focuses on making public services easier to find, understand and use, both for citizens and the people who operate government services.

### Competition requirements

The information below reflects the requirements we have identified. Recheck the official pages before relying on deadlines or requirements, because they may change.

- Team size: 2–4 members.
- A Google AI product must be central to the working prototype.
- Eligible Google AI technologies include Gemini API, Google AI Studio, Vertex AI, Gemma, Google ADK and related Google AI technologies.
- Required submission materials:
  - Completed submission template.
  - Demonstration video.
  - Source code.
- Registration deadline: 5 December 2026, 11:59 PM Sri Lanka time.
- Submission deadline: 10 December 2026, 11:59 PM Sri Lanka time.
- Top 10 finalists announced: 21 December 2026.
- Finalist showcase: 3 January 2027 at DevFest Sri Lanka.

Competition participation is free; conference ticket arrangements are separate.

**Our goal is not merely to submit something that works. Our goal is to build a technically convincing, useful, differentiated project that has a realistic chance of reaching the top 10 and being selected for the final showcase.**

Do not invent judging weights or scoring criteria. Obtain them from official sources if available.

---

# 2. PROJECT: SAAKSHI

**Name:** Saakshi

**Category:** Government Digitalisation

**Concept:**

Saakshi is an AI-assisted, evidence-backed housing damage assessment and reporting system designed to help Grama Niladharis (GNs) and relevant government assessment officers document houses damaged by floods, cyclones and other disasters.

## The problem

After disasters such as Cyclone Ditwah, damaged households may need government compensation.

The assessment process requires officers to inspect properties, document damage and prepare reports that can support compensation decisions.

There are several challenges:

- Assessing large numbers of damaged houses takes time.
- There are insufficient Grama Niladhari officers relative to the number of GN divisions.
- Damage assessments can be inconsistent.
- Officers may face personal and professional pressure when making assessments.
- Photographs and reports may be incomplete or difficult to verify.
- The process needs transparent, traceable evidence.

One particularly important issue reported by GN representatives is that officers are reluctant to bear the responsibility of making assessments alone and want a proper assessment methodology.

Saakshi aims to support this process with structured evidence and consistent documentation.

## Core workflow

1. A GN starts an inspection and records a guided walkthrough of a damaged house using a phone.
2. The system guides the officer through relevant house components:
   - Roof.
   - Walls.
   - Floors.
   - Doors and windows.
   - Structural cracks.
   - Flood and water damage.
   - Other relevant components.
3. Gemini analyses the footage and associated voice notes.
4. It extracts observations, such as visible roof damage, wall cracks, water marks and damaged doors.
5. Each observation must reference its supporting video timestamp and frame.
6. Unsupported observations must be discarded or marked as unverified.
7. A deterministic rules engine checks the observations against applicable official government assessment guidelines.
8. Suspicious evidence, reused images, inconsistent timestamps and other integrity issues are flagged.
9. The GN reviews, corrects and confirms the observations.
10. The system generates a structured assessment report in Sinhala or Tamil, with English support.
11. The GN and relevant authorities retain responsibility for the assessment and final decision.

## Core positioning

**"We don't replace the Grama Niladhari. We give them a consistent methodology and evidence that supports their assessment."**

Saakshi is not an autonomous compensation decision system.

It must not independently decide:
- Whether a household qualifies for compensation.
- Whether a building is structurally safe.
- The final compensation amount.
- Whether a claim should be accepted or rejected.

Human review and official decision-making must remain central.

---

# 3. CRITICAL RESEARCH THAT MUST HAPPEN FIRST

Do not start implementing the full system immediately.

We need to validate the project and its assumptions before committing to architecture.

## A. Government methodology research

Investigate the actual official housing damage assessment methodology used in Sri Lanka.

Potential sources:
- National Disaster Relief Services Centre (NDRSC).
- Ministry responsible for disaster management.
- Government circulars and assessment guidelines.
- Budget Circular 08/2025 and subsequent amendments.
- Official assessment forms and compensation criteria.

Important:

There are published housing damage assessment guidelines that reportedly include partial and full damage criteria, structural integrity considerations and a 65% damage threshold.

Find the actual documents and verify:
- The applicable assessment criteria.
- How damage is classified.
- Which components are assessed.
- Whether weights or percentages are officially defined.
- Which officials or committees are responsible for verification.
- Which rules apply to Cyclone Ditwah compensation.
- Whether newer circulars or amendments supersede older guidance.

Do not invent an assessment formula.

If an official methodology exists, implement it faithfully and cite its source. If something is ambiguous or unavailable, explicitly identify it as an unresolved policy issue.

## B. Existing product and research investigation

Research whether equivalent systems already exist.

Investigate:
- AI-powered disaster damage assessment platforms.
- Insurance claim assessment tools.
- Satellite-based building damage detection.
- Ground-level smartphone-based building inspection systems.
- AI construction inspection products.
- Government disaster compensation management systems.
- Academic research on video-based damage assessment.
- Sri Lankan government digitalisation initiatives.
- GitHub repositories and open-source projects.

Compare actual capabilities rather than just product names.

We need to determine whether Saakshi's combination of:
- Guided ground-level walkthroughs.
- Timestamped visual evidence.
- Multilingual voice notes.
- Official Sri Lankan assessment methodology.
- Evidence integrity checks.
- Human-reviewed report generation.

offers a meaningful distinction from existing products.

Never claim that Saakshi is globally unique without evidence.

## C. Technical feasibility

Test Gemini's ability to:
- Analyse recorded house walkthrough videos.
- Identify visible damage.
- Extract observations by house component.
- Associate observations with accurate timestamps and frames.
- Understand Sinhala and Tamil voice notes.
- Produce structured, machine-readable output.
- Avoid hallucinating observations that are not visible.
- Distinguish low-confidence observations from reliable ones.

Investigate available Gemini models, API capabilities, video input constraints, token/context limits, pricing and latency.

Verify the actual timestamp and frame-reference capabilities rather than assuming the model can provide perfectly accurate evidence references.

## D. Dataset and evaluation research

Find publicly available labelled disaster damage datasets.

Check:
- Dataset licensing.
- Whether images are relevant to Sri Lankan housing.
- Whether labels correspond to our assessment categories.
- Whether the dataset can realistically evaluate our intended system.

We can also film controlled damage examples ourselves, but must clearly distinguish synthetic/staged test data from real disaster evidence.

---

# 4. TECHNICAL PRINCIPLES

These are non-negotiable.

### Evidence-first AI

Gemini must not be allowed to invent damage observations.

Every observation should contain:
- House/component identifier.
- Damage category.
- Description.
- Evidence frame or timestamp.
- Confidence or uncertainty.
- Review status.

If the footage does not support an observation, the system must say so.

### Deterministic rules

Use ordinary code for:
- Applying official assessment criteria.
- Calculations.
- Thresholds.
- Validation.
- Evidence indexing.
- Integrity checks.
- Report consistency.
- Unit tests.

Do not use an LLM for calculations that can be performed deterministically.

### Human oversight

The officer must be able to:
- Review every observation.
- View the original evidence.
- Correct inaccurate findings.
- Mark uncertain observations.
- Approve the final report.

No automatic compensation decisions.

### Privacy and security

Investigate:
- Data minimisation.
- Secure storage.
- Access controls.
- Retention and deletion policies.
- Protection of household videos.
- Whether processing can happen without retaining original footage.

Do not assume that storing only image crops is automatically sufficient for privacy.

### Explainability

A GN should be able to understand why an observation or flag was generated.

The system should provide evidence, not just an AI-generated conclusion.

---

# 5. EXPECTED PRODUCT

The final prototype should demonstrate an end-to-end workflow.

A proposed product structure:

1. **Inspection creation**
   - Create a house inspection.
   - Enter basic property and location information.
   - Select language.

2. **Guided inspection**
   - Follow a structured checklist.
   - Record video and voice notes.
   - Cover the relevant house components.

3. **AI analysis**
   - Analyse the footage.
   - Extract visible damage.
   - Associate findings with evidence.

4. **Evidence viewer**
   - Show extracted observations.
   - Open the corresponding frame.
   - Display uncertainty.
   - Allow corrections.

5. **Assessment engine**
   - Apply verified government rules.
   - Show how each criterion was evaluated.
   - Flag missing information.

6. **Integrity checks**
   - Detect reused or suspicious images.
   - Identify inconsistent metadata.
   - Flag incomplete or interrupted evidence.

7. **Report generation**
   - Produce a structured assessment report.
   - Support Sinhala, Tamil and English.
   - Include observations, evidence references, review status and methodology.

8. **Dashboard**
   - List assessments.
   - Show pending reviews.
   - Identify incomplete or flagged cases.

This is a proposed scope, not an instruction to build every feature. Prioritise the minimum convincing end-to-end prototype.

---

# 6. OUR DEVELOPMENT WORKFLOW

My development workflow uses:

- **DevHub**
- **Freebuff**
- **Claude / Claude Code**

Do not introduce ChatGPT into the workflow or assume it is one of our development tools.

I want the development process to follow a disciplined sequence:

1. Research.
2. Requirements analysis.
3. Feasibility validation.
4. Product specification.
5. Technical architecture.
6. Implementation planning.
7. Implementation.
8. Automated testing.
9. Benchmarking.
10. Refinement.
11. Demo preparation.
12. Submission preparation.

Before assigning responsibilities between DevHub, Freebuff and Claude Code, ask me how I currently use each tool. Do not invent a handoff workflow.

I am the primary implementer. The rest of the team can contribute research, testing, documentation, validation and presentation.

I am experienced with:
- Python.
- Gemini API.
- React.
- Multi-agent systems.
- Custom agent frameworks.
- Deterministic logic.
- Automated testing.
- Pytest.
- Execution traces.
- Benchmarking.

Do not explain basic programming concepts to me unless I ask.

Prefer simple, reliable architecture over unnecessary complexity.

---

# 7. ENGINEERING AND TESTING EXPECTATIONS

I want measurable engineering quality, not a prototype that only works in one carefully selected demonstration.

Create automated tests for:

### AI extraction
- Correctly identified damage.
- Missed damage.
- False-positive damage.
- Unsupported claims.
- Incorrect component classification.
- Evidence timestamp accuracy.

### Rules engine
- Every applicable official assessment category.
- Boundary conditions.
- Missing information.
- Invalid inputs.
- Conflicting observations.
- Correct handling of uncertainty.

### Integrity checks
- Exact duplicate images.
- Resized images.
- Cropped images.
- Recompressed images.
- Reused images across different claims.
- Metadata inconsistencies.

### End-to-end workflow
- Inspection creation.
- Video ingestion.
- AI extraction.
- Evidence linking.
- Human corrections.
- Assessment.
- Report generation.

Report actual results. Do not fabricate benchmark performance or hide failed tests.

Useful evaluation metrics may include:
- Precision and recall.
- False-positive and false-negative rates.
- Evidence timestamp accuracy.
- Agreement with human assessors.
- Assessment consistency.
- Processing time.
- Report completeness.
- Rules-engine test coverage.

Clearly distinguish model performance from the performance of the overall system.

---

# 8. COMPETITION STRATEGY

We are targeting the top 10.

Think like a judge evaluating a competitive prototype.

The project must demonstrate:

1. **Real impact:** A concrete Sri Lankan government workflow problem.
2. **Meaningful Google AI integration:** Gemini must enable a core capability, not merely decorate a conventional application.
3. **Technical depth:** Evidence extraction, structured analysis, deterministic assessment and integrity validation.
4. **Differentiation:** A clear explanation of what existing tools do and what Saakshi adds.
5. **Working implementation:** An end-to-end demonstration, not just mockups.
6. **Measurable results:** Quantitative testing with honest limitations.
7. **Responsible AI:** Human oversight, privacy, explainability and no autonomous compensation decisions.
8. **Presentation quality:** A convincing story supported by a reliable demonstration.

Do not optimise only for visual polish.

A reliable, evidence-backed prototype with meaningful testing is better than a large collection of unfinished features.

### Demo strategy

The demonstration should use recorded footage so it is repeatable and does not depend on a live inspection working perfectly.

However, the demo must show real functioning software.

It should demonstrate:
- A recorded damaged-house walkthrough.
- Gemini extracting damage observations.
- Evidence references opening the correct frames.
- An officer correcting or confirming findings.
- Official rules being applied.
- An integrity warning.
- A generated assessment report.

Do not fake AI outputs or present manually prepared results as automated results.

---

# 9. HOW I EXPECT YOU TO WORK WITH ME

Be candid and critical.

When evaluating a decision:
- Explain the benefits.
- Explain the disadvantages.
- Identify hidden assumptions.
- Estimate implementation difficulty.
- Explain what could fail.
- Suggest a practical alternative.

When researching:
- Prioritise primary and official sources.
- Provide working source links.
- Distinguish verified facts from assumptions.
- Check publication dates.
- Do not invent citations.
- Do not treat marketing claims as independent evidence.

When planning:
- Break work into milestones.
- Identify dependencies.
- Estimate time realistically.
- Prioritise the highest-risk technical assumptions first.

When coding:
- Don't start coding before we agree on the architecture and requirements.
- Keep modules focused.
- Use typed schemas where appropriate.
- Include error handling.
- Write automated tests.
- Make outputs reproducible.
- Avoid unnecessary dependencies.
- Explain important architectural decisions.

Do not overwhelm me with huge speculative plans. Work incrementally and make decisions based on evidence.

---

# 10. FIRST TASK — DO NOT START CODING

Start by producing a **Saakshi Feasibility and Competition Validation Report**.

It must contain:

1. Verified competition requirements and current deadlines.
2. Official Sri Lankan housing damage assessment guidelines and applicable circulars.
3. Existing-product and academic prior-art research.
4. Technical feasibility of Gemini video and multilingual audio analysis.
5. Dataset availability and licensing.
6. A proposed minimum viable prototype.
7. Major technical, policy, privacy and operational risks.
8. A measurable testing and benchmarking plan.
9. A realistic implementation schedule up to 10 December.
10. A candid go/no-go recommendation.

For each major feature, classify it as:
- Verified feasible.
- Feasible but untested.
- High risk.
- Out of scope for the competition deadline.

End with a prioritised list of the first five actions we should take.

**Do not write application code yet. Do not assume every feature in this brief belongs in the MVP. Validate the project, challenge our assumptions and help me build something that deserves a place in the AI Kasthiram top 10.**

Our objective is to make Saakshi a credible, technically strong finalist project — not simply to finish an application.