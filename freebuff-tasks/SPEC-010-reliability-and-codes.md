# SPEC-010: Model reliability + non-structural observation codes (first live-run fixes)

Branch: `task/010-reliability-and-codes` | Report: `freebuff-tasks/reports/010-report.md` | PR into `main`
Base: `main` after PRs #5–#9 are merged.
Read first: `AGENTS.md`, `claude-handoff/REVIEWS.md` (live run, 3 Dec), `prompts/extract_v2.md`.

## Evidence from the first live run (3 Dec, free-tier key)
- `gemini-3.8-flash` and `gemini-3.6-flash` both returned **503 UNAVAILABLE** (high demand) on every attempt. `gemini-3.5-flash-lite` worked.
- `gemini-4-argon` returned **404**: "no longer available to new users; use `gemini-4-carbon`".
- `recheck` has no `--model` option, so it always used the overloaded default.
- **Mislabel:** a photo of peeling paint and damp marks came back as `wall_cracking_or_spalling` (an NBRO structural signal), confidence high. The code list has no non-structural option, so the model chose the nearest structural code.

## 1. Reliability
- In `GeminiClient`, retry on 429, 500, 503 and network errors: 3 attempts with exponential backoff and jitter (1 s, 2 s, 4 s, ±25%). Never retry on 400, 401, 403 or 404.
- Fallback chain in `config/models.yaml`:
  ```yaml
  extraction: gemini-3.8-flash
  extraction_fallbacks: [gemini-3.5-flash-lite]
  recheck: gemini-3.8-flash
  recheck_fallbacks: [gemini-3.5-flash-lite]
  comparison: gemini-4-carbon
  ```
  Do the same for `voice` and `translation`.
  - Once a model's retries are exhausted on a retryable error, try the next model.
  - Record the **actual model used** in the result, the trace and the DB (the observation's `model` field already exists). The UI's review card and the report show it.
- The CLI `recheck` gets `--model`. The API `/extract` uses the chains.
- A clear final error lists every model tried and its last error.
- Tests (fake client):
  - 503 twice then success → 3 calls, success
  - 503 throughout → falls back and records the fallback model
  - 404 → no retry, goes straight to the fallback
  - 400 → no retry, no fallback, error raised
  - backoff sleeps are injectable, so tests don't sleep

## 2. Non-structural observation codes
- New `config/observation_codes.yaml`, separate from the rules YAML because these are **not** guideline indicators:
  ```yaml
  non_indicator_codes:   # recorded as evidence; never used by the rules engine
    - surface_finish_damage        # peeling paint, flaking or loose plaster finish, no crack in masonry/concrete visible
    - damp_or_water_staining       # damp patches, mould, tide/water lines
    - flood_debris_or_silt
    - roof_covering_damage         # missing/broken sheets or tiles, without structural frame damage visible
    - door_or_window_damage        # broken leaf, glass, frame damage (not jamming)
    - electrical_fixture_damage
  ```
  Each entry gets a label in en/si/ta.
- Allowed `indicator_code` values = rules `visible_only_signals` + material codes + these + `other`. Load them from both YAMLs; still no duplication in code.
- The rules engine ignores them. Add a test that no non-indicator code can affect any criterion.
- `prompts/extract_v3.md` (keep v1/v2):
  - Use a structural code only when a **crack, break or spall in masonry, concrete or structural members** is visible. Paint, plaster finish, stains and damp are **not** cracking or spalling.
  - When unsure between structural and non-structural, choose the non-structural code, set `confidence: low`, and say why in the description.
  - Prefer `other` to a wrong code.
  - Make v3 the default in config; eval can select v1, v2 or v3.
- Report and UI: show non-indicator observations in a separate group, "Other recorded damage (not an NBRO indicator)". Add the i18n keys in en/si/ta with parity.
- Fixture test: replay a canned response like the live one (peeling paint labelled `wall_cracking_or_spalling`) to prove the report still shows it correctly under its code. **The prompt fix itself can only be judged on real data.** Add the live photo's case to `evaluation/labels/` as a label-only entry (`clip_id: live-walls-01`, `source: real`, item `surface_finish_damage` + `damp_or_water_staining`). Do not commit the photo.

## Acceptance
- [ ] CI green.
- [ ] The report lists the files changed in `config/` and the new prompt hash.
- [ ] No model name appears outside `config/models.yaml` (grep check in a test).

## Out of scope
New features, UI redesign, changes to the rules YAML.
