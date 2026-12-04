# Report 010: reliability and non-structural observation codes

- Branch / PR: `task/010-reliability-and-codes` / https://github.com/RealRren/SAKSSHI/pull/10 (stacked on #9: #5–#9 are still open, so merge #5 → #9 first)
- Status: done

## What I built (files)

**Reliability (section 1)**

- `config/models.yaml`: each role now has a fallback chain (`extraction`,
  `extraction_fallbacks`, `recheck`, `recheck_fallbacks`, `comparison`, `voice`,
  `voice_fallbacks`, `translation`, `translation_fallbacks`). `comparison` is
  `gemini-4-carbon` (the model that replaced `4-argon`) and has no fallbacks,
  because the spec lists none for it.
- `src/saakshi/llm.py`:
  - `ModelChain(str)`: a role's primary name plus fallbacks; it *is* the primary
    name, so results, traces and the DB store exactly what they stored before.
  - `load_model_chains()` validates the YAML (missing role, non-list fallbacks).
  - `resolve_model_chain(value, role)`: `--model` may be a role key or a literal
    model name; `None` means the role's chain.
  - `FallbackClient`: 3 attempts per model on retryable errors, sleeps 1 s then
    2 s (±25% jitter, injectable `sleeper`/`jitter`), then the next model.
    404 skips retries and goes straight to the next model; 400/401/403 raise
    immediately with no retry and no fallback. Its final `ModelChainError` names
    every model tried and that model's last error. `last_model` records the model
    that actually answered.
  - `error_kind(exc)` / `http_status(exc)`: 429/5xx/network are retryable, 404
    is fallback-only, 400/401/403 are fatal.
  - `client_kind()` looks through wrappers, so the eval still recognises the
    canned client as fake.
- `src/saakshi/trace.py`: every trace line records `model` = the model that
  actually answered and `requested_model` = the configured/requested one;
  `tracer.last_model` is what the result and the DB store.
- `src/saakshi/extract.py`: `ExtractionRun.model` is the model that answered
  (not the configured primary).
- `src/saakshi/cli.py`: `extract`, `recheck`, `voice` and `video-timestamps`
  build the client through `FallbackClient(GeminiClient(), chains)`; `recheck` has
  a new `--model` (role key or model name, default the `recheck` chain), and each
  re-check result records the model that answered.
- `src/saakshi/eval/__main__.py`: the eval client is wrapped the same way.
- `src/saakshi/api/deps.py`: the API client (real and canned) is wrapped.
- `src/saakshi/api/routes.py`: `/extract` uses the `extraction` chain and the
  `recheck` chain; both the response and each stored observation record the
  model that answered (`models_used` lists all of them). Voice notes use the
  `voice` chain, report translation the `translation` chain.
- `src/saakshi/eval/cache.py`: `last_model` passes through the wrapper (a cache
  hit reports the requested model, since no call was made).

**Non-structural codes (section 2)**

- `config/observation_codes.yaml` (new): the six `non_indicator_codes` from the
  spec, each labelled in en/si/ta.
- `src/saakshi/schemas.py`: `allowed_indicator_codes()` = rules codes (s5.III
  visible signals + s5.VI material codes) + non-indicator codes + `other`, and it
  fails if a code appears in both YAMLs. `non_indicator_codes()`,
  `is_non_indicator_code()`, `observation_code_label(code, lang)`.
- `prompts/extract_v3.md` (new, v1/v2 kept): structural codes only for a
  visible crack/break/spall in masonry, concrete or a structural member; paint,
  plaster, stains and damp are `surface_finish_damage` / `damp_or_water_staining`;
  when unsure choose the non-structural code with `confidence: low` and say why;
  prefer `other` to a wrong code.
- `config/eval.yaml`: `prompt: extract_v3` is the default prompt version;
  `extract.default_extract_prompt()` reads it, the eval CLI default is the config
  too, and `--prompt` still selects v1/v2/v3.
- `src/saakshi/report/__init__.py` + `template.html.j2`: non-indicator findings
  are rendered in a separate section, "Other recorded damage (not an NBRO
  indicator)", never inside the indicator groups; labels come from the YAML.
- `src/saakshi/report/i18n/{en,si,ta}.json`: `findings.other_heading`,
  `findings.other_note`, `findings.model`.
- `src/saakshi/api/ruleset_view.py`: `/ruleset` also returns
  `non_indicator_codes`, so the UI knows which codes to group.
- `web/src/screens/ReviewScreen.tsx`: observations are listed with indicators
  first, then a heading "Other recorded damage (not an NBRO indicator)".
  `web/src/types.ts`: optional `non_indicator_codes`. Web i18n (en/si/ta):
  `review.other_heading`, `review.other_hint`, `review.model` (the review card
  now shows the model that answered).
- `evaluation/labels/live-walls-01.yaml`: label-only entry for the live-run photo
  (`surface_finish_damage` + `damp_or_water_staining`). The photo itself is not
  committed, so the runner cannot score this file until a local
  `live-walls-01.jpg` exists.

## How to run

- Python: `python -m pytest` (offline; canned client, no key).
- Web: `cd web && npm test && npm run build`.
- Hygiene: `python scripts/repo_hygiene.py`.
- New prompt hash (rendered, no note):
  `3bef3ca52ddbab0e7e0a77ee8ab5507ac1bcecac6ae039beee9328bf32a249f4`
  for `prompts/extract_v3.md`.

## Tests (command + pass/fail counts, paste summary)

- `python -m pytest` (Windows Git Bash; PATH includes WinGet links so ffmpeg is
  found): **274 passed** (`274 tests collected`; exit 0, no failures). New files:
  `tests/test_reliability.py` (10 checks: 503×2 then success, every retryable
  status, network retry, fallback after exhausted retries, fallback model
  recorded, 404 straight to fallback, 400/401/403 fatal, jittered exponential
  backoff, chain loading, resolve by role/literal, default prompt v3, no model
  name outside `config/models.yaml`, trace records the answering model).
  `tests/test_observation_codes.py` (9 checks: the six codes, labels in en/si/ta,
  allowed codes = rules + new + other, Observation and LabelItem accept them,
  rules YAML/engine untouched, report groups them separately, live mislabel
  fixture still shown under its code, label-only live entry loads, and the other
  group is labelled in en/si/ta). `tests/test_llm.py` and `tests/test_extract.py`
  updated (recheck role, v3 prompt).
- `cd web && npm test`: **22 passed** (6 files). `npm run build` (tsc + vite):
  clean.
- `python scripts/repo_hygiene.py`: **OK**, 312 blobs, no media/secrets/NICs.

## Acceptance criteria (each: met / not met + evidence)

- [x] CI green. Runs pytest, Vitest + build and repo hygiene: all **pass**
      (run 47162904893 on the feature commit: pytest 1m5s, Vitest and build
      33s, repo hygiene 7s; run 47163713714 on the merge commit `f5ea31f` that
      brings main's claude-handoff files: pytest 14m17s — a slow runner queue,
      not a retry — Vitest 31s, hygiene 8s). The merge commit leaves
      `claude-handoff/` identical to `main` (no diff), so this branch does not
      revert the lead's files.
- [x] The report lists the files changed in `config/` and the new prompt hash:
      `config/models.yaml`, `config/eval.yaml`, `config/observation_codes.yaml`,
      hash `3bef3ca5…249f4`.
- [x] No model name appears outside `config/models.yaml`:
      `tests/test_reliability.py::test_no_model_name_appears_outside_config_models_yaml`
      scans `src/`, `web/src/`, `prompts/` and `scripts/`.

Spec test list:

1. 503 twice then success → 3 calls, success:
   `test_retryable_error_twice_then_success`.
2. 503 throughout → falls back and records the fallback model:
   `test_fallback_model_is_used_and_recorded` (also
   `test_exhausted_retries_fall_back_and_record_the_fallback_model`).
3. 404 → no retry, straight to the fallback: `test_404_goes_straight_to_the_fallback`.
4. 400 → no retry, no fallback, error raised:
   `test_auth_and_bad_request_never_retry_or_fall_back` (also 401/403).
5. Backoff sleeps are injectable (tests never sleep):
   `test_backoff_uses_exponential_delay_with_jitter`; every reliability test
   passes `sleeper=sleeps.append`.
6. No non-indicator code affects a criterion:
   `test_non_indicator_codes_never_touch_a_criterion`.
7. Live photo mislabel (peeling paint coded `wall_cracking_or_spalling`) is still
   shown correctly under its code:
   `test_live_mislabel_fixture_still_shows_its_own_code`. The prompt fix itself
   can only be judged on new real data (not run here).
8. Report/UI group them separately: `test_report_puts_non_indicator_findings_in_their_own_group`
   and `test_report_labels_the_other_group_in_every_language`; the UI is a
   typechecked change (not viewed in a browser).
9. Label file `evaluation/labels/live-walls-01.yaml` exists and loads:
   `test_live_run_label_is_a_real_label_only_entry`.

## Deviations from spec and why

1. **Retry/fallback lives in `llm.FallbackClient`, not inside `GeminiClient`.**
   The spec text says "In `GeminiClient`, retry on 429, ..." and asks for tests
   with a fake client. Putting one wrapper around every client (real, canned, fake)
   is what makes those tests possible without an API key, and the CLI, API and eval
   all go through the same code path. `GeminiClient` now raises `ModelCallError`
   with the HTTP status instead of a bare `LLMError`.
2. **Classification:** 429/500/503 and 5xx/network retry; 404 falls back
   immediately; 400/401/403 fail immediately. A 4xx that is not one of those is
   fatal (the spec does not list any, and retrying is pointless).
3. **Backoff waits only between attempts:** 1 s then 2 s (not 1/2/4), because the
   4 s would follow the third and final attempt. The delays keep the ±25% jitter.
4. **`--model` resolution:** a config role key (`recheck`, `extraction`, ...)
   resolves to its chain; any other value is used as a literal model with no
   fallbacks. Config primary names are *not* auto-resolved: extraction, recheck,
   voice and translation share `gemini-3.8-flash`, so a name-to-chain lookup would
   be ambiguous. All internal call sites pass the `ModelChain` itself, so they are
   unambiguous.
5. **Default prompt is configured in `config/eval.yaml`** (`prompt: extract_v3`),
   read by `extract.default_extract_prompt()`; the eval CLI default is the same
   config value. The eval still accepts `--prompt extract_v1|extract_v2|extract_v3`.
6. **Label source:** non-indicator labels live only in
   `config/observation_codes.yaml`. The report uses them in en/si/ta; the web UI
   shows the humanised code name (as it already does for every indicator code) plus
   its own en/si/ta heading strings, so there is still one code registry.
7. **`render_extract_prompt` now appends a "Non-indicator codes" list to every
   version**, including v1 and v2. That changes their rendered text and their
   recorded `prompt_sha256`; v1 stays the "no notes" baseline.
8. **`evaluation/labels/live-walls-01.yaml` is label-only.** The live photo is
   not committed (privacy), so `python -m saakshi.eval run` would report it as a
   missing clip until a local `live-walls-01.jpg` is added. This is deliberate:
   the spec asks for the label entry, not the photo.
9. **Cache hits:** `CachingClient.last_model` reports the cached model (the
   request's model) because no call is made on a hit; the trace and DB stay
   truthful about *what was sent*, not about a call that did not happen.
10. **Report/UI model display:** model-sourced findings now show "Model that
    answered" (new report labels in en/si/ta and a review-card line), because the
    spec says the UI's review card and the report show the model used.
11. **Local uncommitted `config/models.yaml`:** the lead's temporary local edit
    (extraction → `gemini-3.5-flash-lite`) was stashed before branching; it is
    superseded by the fallback chain and can be dropped
    (`git stash drop stash@{0}`).

## Open questions / risks

- **Native-speaker review is still needed** for the new si/ta labels and for the
  Tamil/Sinhala prompt text; the real voice/translation APIs were still not run.
- **The live mislabel fix is not proven on real data.** v3 changes what the model
  is *told*; only a new live run on the same kind of photo can show whether it
  now answers `surface_finish_damage`. Nothing was run against the API here (no
  key, credits exhausted), so the trace/fallback path is tested only with fakes.
- **The UI grouping was typechecked and unit-tested, not visually reviewed.**
- `comparison` has no fallback: if `gemini-4-carbon` is unavailable, comparison
  runs fail. The spec lists no fallback for it.
- The default prompt hash covers the prompt *without* an officer note; each run
  records the hash it actually sent.
