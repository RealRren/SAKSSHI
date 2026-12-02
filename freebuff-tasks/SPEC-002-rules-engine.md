# SPEC-002: Rules engine (Guideline 10/2026 s5, deterministic)

Branch: `task/002-rules-engine` | Report: `freebuff-tasks/reports/002-report.md` | PR into `main`
Base: `main` after PR #1 is merged.
Read first: `AGENTS.md`, `docs/02_OFFICIAL_METHODOLOGY.md`, `config/rules/ndrsc_drs_10_2026.yaml`.

## Goal
Pure-Python evaluation of `config/rules/ndrsc_drs_10_2026.yaml` against **officer-confirmed** inputs. It returns a per-criterion trace that a GN or committee member can read. No LLM, no network.

## Hard rules
- Thresholds, weights, codes and sections come **only** from the YAML. Do **not** edit the YAML values. If its structure blocks you, say so in the report.
- Output statuses come only from the YAML's `allowed_outputs`. Never output "eligible", an amount, "safe" or "unsafe".
- Use the YAML values exactly as written (for example 0.0067, even though 1/150 = 0.00667). This is a known policy note (PROJECT_STATE Q7).

## Deliverables
```
src/saakshi/rules/__init__.py
src/saakshi/rules/models.py     # Pydantic: AssessmentInput, IndicatorResult, CriterionResult, AssessmentResult
src/saakshi/rules/loader.py     # load + structurally validate a ruleset YAML (fail loudly on missing section/source/operator)
src/saakshi/rules/engine.py     # evaluate(ruleset, input) -> AssessmentResult
tests/rules/                    # table-driven + Hypothesis
tests/fixtures/assessments/*.json   # 4+ example inputs (met via 5.I, met via 5.VI, needs_measurement, not_met)
cli: `python -m saakshi.cli rules --input <assessment.json> [--ruleset <yaml>]`  -> prints result JSON
```

## Input (AssessmentInput)
- `building_type`: `load_bearing_wall_building` | `concrete_building` (these must match the `weights_s5_V` keys)
- `component_damage_percent`: dict mapping the weight keys for that building type to a number from 0 to 100, set by the officer. Unknown keys or values outside 0–100 are a validation error.
- Measurements (each optional, `None` = not measured): `foundation_affected_percent_of_length`, `wall_tilt_mm`, `load_capacity_reduction_percent`, `out_of_plumb_ratio`, `rcc_crack_width_mm`, `level_or_settlement_ratio`.
- Booleans (optional): `structural_connection_failure`, `continuous_cracking_observed`, `nbro_landslide_recommendation`, `nbro_unsuitable_certificate`, `permanent_foundation_min_450mm`.
- `wall_material`, `roof_material`: optional, each must be a code from the YAML lists or `"permanent"`.
- Any other input name used in the YAML must exist here. Write a test that checks every YAML `input` maps to a field.

## Semantics
- Generic operators: `>=`, `>`, `==`, `in`. An unknown operator raises an error at load time.
- Leaf: input `None` → `needs_measurement`, or `needs_nbro_certificate` when the input name starts with `nbro_`. Otherwise `criterion_met` or `criterion_not_met`.
- **5.I**: weighted % = Σ(weight × component %) / 100, using `weights_s5_V` for the building type. If any component % is missing, the result is `needs_measurement`, and the trace lists which components are missing. Record `advisory: true` and the note "interpretation unresolved" in the trace.
- **5.III / 5.VI (any_of)**: any child met → `criterion_met`. Else any child pending → that pending status. Else `criterion_not_met`. Include every child result.
- **Overall**: any criterion met → `criterion_met`. Else any pending → `needs_measurement` (or `needs_nbro_certificate` if that is the only pending kind). Else `criterion_not_met`.
- `referral` is always the fixed text: "Final decision rests with the Divisional Valuation Committee (Guideline 10/2026 s5.VIII)".
- Each result carries `section`, `inputs_used`, `threshold`, `operator`, and a one-line plain-English `explanation`, for example "wall_tilt_mm 30 > 25 → met (s5.III)".
- `visible_only_signals` never satisfy any criterion. Test this.

## Tests (must pass, offline)
- Boundaries: 5.I at 64.9 / 65.0 / 65.1; tilt at 25 / 25.01; crack at 0.3 / 0.31; foundation at 40 / 40.1; load capacity at 35 / 35.1; out-of-plumb at 0.0067 / 0.00671.
- 5.VI: each temporary wall and roof code → met; `"permanent"` and foundation True → not_met; all None → needs_measurement.
- Missing component %, an unknown component key, value -1 or 101, and an unknown material code each give the right error or status.
- Hypothesis: weights sum to 100 per building type; the weighted % increases (never decreases) as any component % rises; every status is in `allowed_outputs`.
- Loader rejects a ruleset with a missing `section`, an unknown operator, or a missing `source_url`.
- CLI `rules` runs on each fixture with exit 0 and valid JSON.

## Housekeeping (from the PR #1 review)
- Nothing loads `.env`, so change the GEMINI_API_KEY error message to say "set the GEMINI_API_KEY environment variable". Do not add a dependency.
- Add `.gitattributes` containing `* text=auto eol=lf`.

## Out of scope
UI, report generation, the AI pipeline, and partial-damage costing.
