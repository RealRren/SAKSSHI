# SPEC-012: Tune the extraction prompt from the first labelled eval run

Branch: `task/012-prompt-tuning` | Report: `freebuff-tasks/reports/012-report.md` | PR into `main`
Read first: `AGENTS.md`, `prompts/extract_v3.md`, `config/observation_codes.yaml`,
`evaluation/RESULTS.md`, `evaluation/runs/run13351/predictions.csv`.

## Goal
The first labelled run (6 clips, 8 Dec) showed three kinds of error:
1. Non-structural damage called structural or missed (`struct-ruin-03`, `struct-ruin-04`:
   `surface_finish_damage` and `damp_or_water_staining` were reported where the label said
   `wall_cracking_or_spalling`).
2. Door and window damage never reported (missed on `struct-ruin-03` and `struct-ruin-04`).
3. Roof covering damage missed on `struct-collapse-01`.

Tune `prompts/extract_v3.md` (make `prompts/extract_v4.md`) so the model reports only what the frames
show, and reports door, window and roof covering damage with the codes in `observation_codes.yaml`.

## Precondition (lead approval required first)
The labels for `struct-ruin-03`, `struct-ruin-04` and `struct-ruin-05` were corrected after the first run,
because the frames did not show wall cracking. The lead must approve the corrected labels before this
spec starts. The report must state that the labels changed after the first run, and must show the scores
both with the original labels and with the corrected labels. Do not change a label to match a model output.

## Changes
- New prompt `prompts/extract_v4.md`. Keep the output schema unchanged. Keep `prompt_sha256` in the trace.
- Add explicit guidance:
  - Report wall cracking only when cracks or spalling in masonry are visible. Peeling paint and render alone
    are `surface_finish_damage`.
  - Report damp only when dark staining or moisture is visible at the base or on the wall surface.
  - Report door or window damage when a frame is broken, empty or missing glass.
  - Report roof covering damage when sheets, tiles or ceiling covering are missing or collapsed.
  - Report nothing for a feature that is not visible in the frames.
- Do not change `config/rules/*.yaml`, the rules engine, or the report.

## Tests
- Prompt file loads and has the same output schema as v3 (existing schema test must still pass).
- `prompt_sha256` for v4 is recorded in the trace.
- Full suite green.

## Acceptance
- [ ] CI green.
- [ ] `python -m saakshi.eval run` on the labelled set, twice: original labels and corrected labels.
- [ ] Report gives precision, recall and F1 per indicator for both runs, next to the 8 Dec run.
- [ ] Report lists which clips improved and which got worse.
- [ ] Report states clearly that the labelled set is six clips, one of them a video, and that no undamaged
      video exists yet.

## Out of scope
Changing labels other than the approved corrections, new codes, photo support in the runner, the rules
engine, the report, the web app, and any change that affects a real household clip's label.
