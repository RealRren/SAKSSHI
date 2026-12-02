# SPEC-001: Spike harness (frames -> Gemini -> grounded observations)

Branch: `task/001-spike-harness` | Report: `freebuff-tasks/reports/001-report.md` | PR into `main`
Read first: `AGENTS.md`, `docs/03_MVP_SPEC.md` (section 3 schema), `docs/decisions/ADR-001-frame-id-grounding.md`, `spikes/day1_feasibility/PLAN.md`.

## Goal
A small, tested Python package + CLI so the lead can run the Day-1 spike (experiments E1-E7) on real clips tomorrow. This code becomes the base of the real pipeline, so keep it clean, but build nothing beyond this spec.

## Environment
Windows 10/11, Python 3.11+, ffmpeg/ffprobe on PATH (fail with a clear message if missing). Use `pathlib` everywhere. Gemini key from env `GEMINI_API_KEY` (never committed; `.env` already gitignored).

## Deliverables
```
pyproject.toml                 # deps: google-genai, pydantic>=2, pillow, imagehash, pyyaml; dev: pytest, hypothesis
config/models.yaml             # extraction: gemini-3.8-flash; comparison: gemini-4-argon; voice: gemini-3.8-flash
prompts/extract_v1.md          # versioned prompt text (see Prompts)
prompts/recheck_v1.md
prompts/voice_v1.md
prompts/video_timestamps_v1.md
src/saakshi/__init__.py
src/saakshi/frames.py          # ffmpeg extraction + metadata
src/saakshi/schemas.py         # Pydantic models
src/saakshi/llm.py             # LLMClient protocol + GeminiClient + FakeClient (tests)
src/saakshi/extract.py         # build request, call, parse
src/saakshi/grounding.py       # validate_frame_ids (pure) + recheck
src/saakshi/trace.py           # JSONL trace writer
src/saakshi/cli.py             # `python -m saakshi.cli ...`
tests/                         # offline only (FakeClient); no network, no API key needed
README.md                      # add a short "Spike harness" section: install + commands
```

## Behaviour
1. **frames.extract_frames(clip, out_dir, inspection_id, component, fps=2.0) -> list[Frame]**
   - `Frame`: `frame_id`, `t_ms`, `path`, `sha256`, `phash` (hex str).
   - `frame_id = f"{inspection_id}-{component}-{idx:04d}"`, idx from 0, `t_ms = round(idx * 1000 / fps)`. Deterministic: same input gives the same IDs and hashes.
   - Also return clip metadata via ffprobe: duration_s, container `creation_time` (None if absent), codec, width, height, sha256 of the file. Write `frames_index.json` in out_dir.
   - `component` must be one of: roof, walls, foundation, floor, doors_windows, electrical, water_marks, surroundings_slope.
2. **schemas.py**: `Observation`, `ExtractionResponse`, `RecheckResult` exactly per MVP spec section 3. `indicator_code` allowed values = `visible_only_signals` + material codes (`wall_material` / `roof_material` values) from `config/rules/ndrsc_drs_10_2026.yaml`, plus `"other"`; load from the YAML, don't duplicate the list. `RecheckResult`: `supported: yes|no|unclear`, `reason: str`.
3. **llm.py**: `LLMClient.generate_structured(parts, schema, model) -> (raw_text, parsed)`. `GeminiClient` uses the official `google-genai` SDK with structured output (response schema = the Pydantic model). Check current SDK docs for image/audio/video parts; don't guess the API. `FakeClient` returns canned responses.
4. **extract.run_extraction(frames, component, client, model, max_frames=60)**
   - If len(frames) > max_frames, subsample uniformly; record which IDs were sent.
   - Parts: for each frame, a text label `FRAME <frame_id> t=<mm:ss.s>` followed by the image. Prompt last.
   - After parsing, call `grounding.validate_frame_ids`. Invalid observations go to `rejected` with a reason and are never returned as valid.
5. **grounding.validate_frame_ids(observations, sent_ids) -> (valid, rejected)**: reject empty `frame_ids`, unknown IDs, IDs not in the sent set, or a component mismatch.
6. **grounding.recheck(observation, frames_by_id, client, model) -> RecheckResult**: sends ONLY the cited frames plus the claim; asks yes/no/unclear.
7. **trace.py**: append one JSON line per model call to `traces/<inspection_id>.jsonl` with: utc timestamp, model, prompt_file, prompt_sha256, input frame IDs (or audio/video file sha256), raw_text, parsed (or null), latency_ms, error (or null).
8. **cli.py** commands (each writes JSON results to `runs/<inspection_id>/`):
   - `frames --clip P --inspection ID --component C [--fps 2]`
   - `extract --clip P --inspection ID --component C [--fps 2] [--model M]` (frames + extraction + validation)
   - `recheck --inspection ID --component C` (rechecks every valid observation in the last extraction result)
   - `voice --audio P --lang si|ta --inspection ID` (English summary + key terms + detected language; E5)
   - `video-timestamps --clip P --inspection ID` (native video input; ask for MM:SS of each damage item; E4 comparison only)
   - Every command prints a short summary and exits non-zero on error. Missing `GEMINI_API_KEY` gives a clear message.

## Prompts (v1, keep short)
- extract: role = assist a government officer documenting visible house damage. Only describe what is visible. Cite only the given frame IDs. Never estimate measurements (mm, %, tilt), never judge eligibility or safety. If something needs measuring, set `visibility=needs_measurement`. List things you could not assess in `not_observable`. Use only the allowed indicator codes.
- recheck: given these frames only, is this claim visibly supported? Answer yes/no/unclear + one-line reason.
- voice: transcribe or summarise in English, list damage-related key terms, state the language detected. Say if unintelligible.

## Tests (offline, must pass)
- Generate a ~3 s test clip in a fixture (`ffmpeg -f lavfi -i testsrc=duration=3:size=320x240:rate=25`). Extract at 2 fps: 6 frames (±1 is acceptable only if documented), correct IDs, stable hashes on a re-run.
- Invalid component raises an error.
- validate_frame_ids: valid passes; empty / unknown / unsent / wrong-component each rejected with the right reason.
- Schema rejects an unknown indicator_code and a bad enum.
- Subsampling respects max_frames and keeps the first and last frame.
- run_extraction with FakeClient: a hallucinated frame ID ends up in `rejected`; a trace line is written with prompt_sha256.
- Missing API key gives a clear error (GeminiClient construction).

## Acceptance criteria
- [ ] `pytest` passes offline; paste the summary in the report.
- [ ] All CLI commands exist with `--help`.
- [ ] One manual smoke run of `extract` on any real phone clip with a real key, with output in the report (redact nothing needed: use a staged clip, or skip and say so).
- [ ] No media, keys, `runs/` or `traces/` committed.
- [ ] Model names only in `config/models.yaml`; indicator codes only in the rules YAML.

## Out of scope
Web UI, rules engine, database, report generation, integrity checks, Tamil/Sinhala report text.
