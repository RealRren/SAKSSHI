# Report 002: rules-engine

- Branch / PR: `task/002-rules-engine` / https://github.com/RealRren/SAKSSHI/pull/2
- Status: done

## What I built (files)

```
src/saakshi/rules/__init__.py      exports the public surface
src/saakshi/rules/models.py        AssessmentInput, IndicatorResult, CriterionResult, WeightedDamage, AssessmentResult, Status
src/saakshi/rules/loader.py        Ruleset + load_ruleset(): structural validation, RulesetError
src/saakshi/rules/engine.py        evaluate(ruleset, assessment) -> AssessmentResult; REFERRAL_TEXT
tests/rules/test_loader.py         shipped YAML loads; broken YAML rejected loudly
tests/rules/test_engine.py         table-driven: boundaries, any_of/any_indicator, input errors, grounding
tests/rules/test_properties.py     Hypothesis: weights sum, monotonicity, statuses in allowed_outputs
tests/rules/test_rules_cli.py      `rules` CLI on every fixture + bad input
tests/fixtures/assessments/*.json  5 example inputs (see below)
.gitattributes                     `* text=auto eol=lf`
src/saakshi/cli.py                 new `rules` subcommand
src/saakshi/llm.py                 missing-key message now says "Set the GEMINI_API_KEY environment variable"
tests/test_cli.py                  `rules` added to the command list
```

Fixtures: `met_via_5_i_load_bearing.json` (70.5 %), `met_via_5_i_concrete.json` (68.5 %),
`met_via_5_vi.json` (temporary walls + roof), `needs_measurement.json` (partial components),
`not_met.json` (every value exactly at the not-met side of its boundary).

No model, no network call, no YAML edit. `grep` for `65|0.0067|25|40|35|0.3` in `src/saakshi/rules/` returns nothing.

## How to run

```bash
.venv/Scripts/python -m saakshi.cli rules --input tests/fixtures/assessments/not_met.json
.venv/Scripts/python -m saakshi.cli rules --input my_assessment.json --ruleset config/rules/ndrsc_drs_10_2026.yaml
```

Output is the `AssessmentResult` JSON: overall `status`, the fixed `referral`, the `weighted_damage`
breakdown, and one entry per criterion with `section`, `inputs_used`, `operator`, `threshold`, `value`,
a one-line `explanation` (e.g. `wall_tilt_mm 30 > 25 → met (s5.III)`) and, for 5.III/5.VI, every child result.
Exit code 0 on success, 1 with a message on stderr for bad input.

## Tests (command + pass/fail counts, paste summary)

```
$ .venv/Scripts/python -m pytest tests/rules
96 passed in 3.06s

$ .venv/Scripts/python -m pytest
131 passed, 5 skipped in 6.08s
```

The 5 skips are the SPEC-001 frame tests: `ffmpeg` is not on PATH in the shell used for this run
(it is installed via winget, at `%LOCALAPPDATA%\Microsoft\WinGet\Links`, which only new shells see).
Nothing in SPEC-002 is skipped.

## Acceptance criteria (each: met / not met + evidence)

| Criterion | Result | Evidence |
| --- | --- | --- |
| Pure Python, no LLM, no network | met | `src/saakshi/rules/` imports only `pydantic`, `yaml` (via `load_yaml`) and stdlib |
| Rule values only from the YAML, YAML untouched | met | `git diff 056f675 -- config/rules/` is empty (056f675 is this branch's base commit); engine has no numeric threshold; `test_s5_i_threshold_comes_from_the_yaml` |
| Statuses only from `allowed_outputs` | met | `Status` Literal; `_check_status()` rejects anything else; `test_every_status_is_an_allowed_output` (Hypothesis) |
| Never outputs eligible / amount / safe-unsafe | met | not representable in the schema; fixtures asserted against those words |
| 0.0067 used exactly as written | met | taken from YAML; boundary test 0.0067 not met / 0.00671 met |
| Deliverable files as listed | met | see file list above |
| 4+ example inputs | met | 5 fixtures, one per required case plus the concrete-building weights |
| Every YAML `input` exists on the input model | met | `test_every_yaml_input_maps_to_an_input_field`; `weighted_damage_percent` is in `COMPUTED_INPUTS` (see deviations) |
| Generic operators; unknown operator fails at load | met | `Operator` Literal; `test_unknown_operator_is_rejected`, `..._inside_indicator_...` |
| Leaf `None` → needs_measurement / needs_nbro_certificate for `nbro_*` | met | `test_overall_prefers_measurement_over_nbro_when_both_pending`, `test_s5_vi_all_none_is_needs_measurement` |
| 5.I weighted %, missing component → needs_measurement listing them, advisory + "interpretation unresolved" | met | `test_s5_i_missing_component_is_needs_measurement`, `test_s5_i_is_flagged_advisory_with_unresolved_interpretation` |
| 5.III / 5.VI any_of semantics incl. every child | met | `_any_criterion`; `test_s5_vi_*`, `test_s5_iii_boundaries` |
| Overall combination rule | met | `test_any_one_criterion_met_is_enough`, `test_overall_needs_nbro_when_only_that_is_pending` |
| Fixed referral text | met | `test_referral_text_is_fixed` |
| Each result has section/inputs_used/threshold/operator/explanation | met | `test_every_result_carries_citation_and_explanation` |
| visible_only_signals never satisfy a criterion | met | parametrised over all 10 signals: not an input, rejected if supplied, cannot reach `criterion_met` |
| Boundaries: 5.I 64.9/65.0/65.1; tilt 25/25.01; crack 0.3/0.31; foundation 40/40.1; load 35/35.1; out-of-plumb 0.0067/0.00671 | met | `test_s5_i_boundary`, `test_s5_iii_boundaries`, `test_s5_iv_boundary` |
| 5.VI: each temporary wall and roof code → met; permanent + foundation True → not_met; all None → needs_measurement | met | code lists read from the YAML and parametrised, so a changed code list changes the tests |
| Missing component %, unknown component key, -1/101, unknown material code | met | `test_unknown_component_key_is_an_error`, `..._out_of_range...` (pydantic error), `test_unknown_material_code_is_an_error`, `test_s5_i_missing_component_...` |
| Hypothesis: weights sum to 100, weighted % monotone, statuses allowed | met | `test_properties.py` |
| Loader rejects missing section / unknown operator / missing source_url | met | `test_missing_section_is_rejected`, `test_unknown_operator_is_rejected`, `test_missing_source_url_is_rejected` |
| CLI `rules` on each fixture, exit 0, valid JSON | met | `test_rules_cli_prints_valid_json` (all 5), `test_rules_cli_accepts_an_explicit_ruleset` |
| `--help` on the new command, non-zero exit on error | met | `test_cli.py::test_subcommand_help[rules]`, `test_rules_cli_rejects_bad_input` (exit 1) |
| Housekeeping: GEMINI_API_KEY message; `.gitattributes` | met | `llm.py` message changed (no `.env` claim, no new dependency); `test_gitattributes_pins_lf` |

## Deviations from spec and why

1. **Base branch.** The spec says "base: `main` after PR #1 is merged", and PR #1 was still open when
   this started. Branching from `main` alone would have left no `saakshi.cli` to add `rules` to, so I
   branched from `origin/main` and merged `origin/task/001-spike-harness` into it (merge commit
   `056f675`). Until PR #1 merges this PR shows the 001 files too; after it merges, the diff against
   `main` is only SPEC-002. No 001 file was modified except the two housekeeping edits the spec asked for.
2. **`weighted_damage_percent` is computed, not an input field.** The YAML names it as 5.I's `input`, but the
   spec makes it a function of the officer's component percentages. It is therefore in
   `engine.COMPUTED_INPUTS` rather than a settable field, so an officer cannot inject 5.I directly. The
   coverage test requires every YAML `input` to be either a field or a computed input, and the engine
   raises `RuleInputError` if the YAML ever names an input it cannot supply.
3. **The referral sentence is the one string in code.** The spec fixes the text verbatim; the YAML only
   carries `decision_authority`. It is `engine.REFERRAL_TEXT`, tested exactly.
4. **Loader is strict about unknown keys** (`extra="forbid"` on the ruleset, criteria and indicators), so a
   typo such as `critera` fails loudly instead of being ignored. Consequence: adding a brand-new key to
   the YAML (e.g. an uncommented `verification:` block) needs a matching loader field first. Say if you
   would rather it ignore extras.
5. **`allowed_outputs` contains two statuses the engine never emits:** `insufficient_evidence` and
   `refer_to_divisional_valuation_committee`. They stay in the allowed set (they come from the YAML) and
   are accepted by the schema; the engine only produces met / not met / needs measurement / needs NBRO.
   `refer_to_...` is expressed by the separate `referral` field instead.
6. **`in` operator** returns false for a value not in the list rather than erroring; a non-list threshold
   is a load-time error. The two are separated so a `"permanent"` material gives `criterion_not_met`,
   not an exception.
7. **CLI reconfigures stdout to UTF-8** before printing, because explanations use the `→` from the
   spec's example and a cp1252 Windows console cannot encode it (the first run failed on exactly that).
   Output is unchanged JSON otherwise.

## Open questions / risks

1. **5.III can never be `criterion_not_met` while `nbro_landslide_recommendation` is unset**, because that
   indicator is an `nbro_*` input inside the 5.III any-of list: it makes the whole criterion pending. That
   is the spec's leaf rule applied literally and I have not changed it, but it means the officer must
   record `false` explicitly for a "everything measured and below threshold" assessment to read as not met.
   Worth a policy decision: either treat unset `nbro_*` inside 5.III as non-blocking, or accept it.
2. **s5.I advisory status is unresolved policy (PROJECT_STATE Q7 / Q5).** The engine follows the spec and the
   YAML: 65 % over the 5.V weighted percentage, flagged `advisory: true`, note "interpretation unresolved".
   If the lead decides 5.I is not the 5.V weighting, this is a YAML/spec change, not a code change.
3. **`0.0067` vs `1/150 = 0.00667`** is used exactly as written, per the spec. A house at 0.00669 would
   pass 5.IV here although it is nominally below 1/150.
4. **5.V weights are advisory by the guideline's own wording** ("rough percentages may be taken into
   consideration"); the result schema records that, but the UI must not present the number as a finding.
5. The report and trace say "met" for a criterion; the wording shown to a GN/committee member should stay
   "criterion met" and never shorten to "eligible" — that discipline lives in the UI, which is out of scope here.
