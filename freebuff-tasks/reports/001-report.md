# Report 001: spike-harness

- Branch / PR: `task/001-spike-harness` / https://github.com/RealRren/SAKSSHI/pull/1 (PR #1)
- Status: done with one open acceptance item (real-key smoke run; see below)

## What I built (files)

```
pyproject.toml                  deps (google-genai, pydantic>=2, pillow, imagehash, pyyaml; dev: pytest, hypothesis)
config/models.yaml              extraction: gemini-3.8-flash; comparison: gemini-4-argon; voice: gemini-3.8-flash
prompts/extract_v1.md           role, visible-only, cite-given-IDs, no measurements, no eligibility
prompts/recheck_v1.md           cited frames only -> supported yes/no/unclear + one-line reason
prompts/voice_v1.md             English summary + key terms + detected language, say if unintelligible
prompts/video_timestamps_v1.md  MM:SS per damage item (E4 comparison only)
src/saakshi/__init__.py         PROJECT_ROOT, load_yaml, load_prompt, SaakshiError
src/saakshi/frames.py           ffmpeg extraction, ffprobe metadata, frames_index.json, Frame/ClipMetadata
src/saakshi/schemas.py          Observation, ExtractionResponse, RecheckResult (+ voice/video results)
src/saakshi/llm.py              LLMClient protocol, GeminiClient, FakeClient, load_models, mime_for
src/saakshi/extract.py          prompt rendering, parts, uniform subsampling, run_extraction, ExtractionRun
src/saakshi/grounding.py        validate_frame_ids (pure), parse_frame_id, recheck
src/saakshi/trace.py            Tracer: one JSON line per model call
src/saakshi/cli.py              frames | extract | recheck | voice | video-timestamps
tests/                          7 files, offline only (FakeClient, synthetic ffmpeg clip)
README.md                       new "Spike harness" section (install + commands)
.gitignore                      added *.egg-info/
```

## How to run

```bash
python -m venv .venv
.venv/Scripts/activate
pip install -e ".[dev]"
pytest
export GEMINI_API_KEY=...          # never committed; .env is gitignored
python -m saakshi.cli extract --clip data/samples/public/wall_crack.mp4 --inspection INS-001 --component walls
python -m saakshi.cli recheck --inspection INS-001 --component walls
```

`ffmpeg` and `ffprobe` must be on PATH; both the code and the tests fail/skip with a clear
message otherwise. On this Windows machine nothing was on PATH, so I installed ffmpeg with
`winget install Gyan.FFmpeg` (v9.1, aliases in `%LOCALAPPDATA%\Microsoft\WinGet\Links`).
The PATH change only affects newly opened shells.

Outputs are local only and gitignored:
- `runs/<inspection>/<component>/frames_index.json`, `extraction.json`, `recheck.json`
- `runs/<inspection>/voice.json`, `runs/<inspection>/video_timestamps.json`
- `traces/<inspection>.jsonl` (one line per model call)

## Tests (command + pass/fail counts, paste summary)

```
$ .venv/Scripts/python -m pytest
.......................................                                  [100%]
39 passed in 6.88s
```

Offline: no network, no API key, no real footage. The only ffmpeg-generated file is a
3 s `testsrc` clip in a pytest tmp dir. The fixture clip at 2 fps produced exactly 6
frames, so the `±1` tolerance documented in the spec test was not needed.

Covered: 6-frame extraction with correct IDs/timestamps/hashes, byte-stable re-runs,
invalid component and fps, ffprobe metadata, indicator-code loading from the rules YAML,
unknown code / bad enum / empty frame_ids / over-long description rejection, all four
grounding rejection reasons, subsampling keeps first+last, hallucinated ID lands in
`rejected`, trace line with `prompt_sha256` and sent frame IDs, missing `GEMINI_API_KEY`
message, all five CLI `--help` screens, CLI exit codes for missing key and missing
extraction.

## Acceptance criteria (each: met / not met + evidence)

- [x] `pytest` passes offline: **met** — 39 passed, summary above.
- [x] All CLI commands exist with `--help`: **met** — `frames`, `extract`, `recheck`, `voice`, `video-timestamps`; `test_cli.py` asserts each returns 0.
- [ ] One manual smoke run of `extract` on a real clip with a real key: **not met** — this machine has no `GEMINI_API_KEY` and no `.env`, and there is no staged clip in the repo to run against. I did not fake a run. The lead can run the first real `extract` on 3 Dec; the trace file will be the proof.
- [x] No media, keys, `runs/` or `traces/` committed: **met** — `.gitignore` covers `*.mp4/mov/m4a/wav/3gp`, `.env*`, `*.key`, `runs/`, `traces/`; staged file list checked before commit.
- [x] Model names only in `config/models.yaml`: **met** — the string `gemini` appears in `src/` nowhere; `load_models()` reads the YAML and fails if a key is missing.
- [x] Indicator codes only in the rules YAML: **met** — `allowed_indicator_codes()` reads `s5.III.visible_only_signals` plus the `wall_material`/`roof_material` value lists from `s5.VI` and appends `other`.

## Deviations from spec and why

1. **Extra schemas** `VoiceResult`, `TimestampItem`, `VideoTimestampsResponse`, `RejectedObservation`. The `voice` and `video-timestamps` commands need a typed response, and the spec fixes only the three section-3 models. Shapes are minimal (language, summary, key terms, intelligible; description + `MM:SS`) — please confirm them before scoring E4/E5.
2. **`recheck` uses the extraction model.** The spec gives no model for re-check and I did not add a fourth key to `models.yaml`. The re-check is a same-model second opinion; the `comparison` model stays reserved for E6.
3. **Output layout** is per component: `runs/<inspection>/<component>/…`, with inspection-level files for voice and video. The spec said `runs/<inspection_id>/` only; several components per inspection would otherwise collide.
4. **`frames_index.json` is written by `extract_frames`**, and `probe_clip` is exposed separately for the clip metadata (duration, `creation_time`, codec, width/height, file sha256), so callers do not need private state.
5. **`run_extraction` derives the inspection ID** from the sent frame IDs for its default tracer, so `traces/<inspection>.jsonl` works without extra arguments.
6. **`video-timestamps` refuses clips over 15 MB** with a clear error (inline video only; the Files API upload path is out of scope).
7. `.gitignore` gained `*.egg-info/` because an editable install left build metadata in `src/`.
8. The repository already existed with a remote (`RealRren/SAKSSHI`, `main` at `2f2e9e5`); I branched from it and committed nothing to `main`.

## Open questions / risks

- **Real-key smoke run and E1-E7 are still unrun.** No key was available here; every model path is exercised only through `FakeClient`. The first real call is the point where `GeminiClient`'s SDK usage (structured output with a Pydantic schema, inline `Part.from_bytes` images/audio/video) meets the live API for the first time.
- **Voice and video schemas are my design, not the spec's.** If E4 needs a timestamp per model-reported item with confidence or a raw transcript, the schema should be extended before the results are scored.
- **Phone clips are likely > 15 MB.** E4 may need the Files API path; that is a deliberate omission, not a bug.
- **Re-check cost.** One call per grounded observation; E3 will tell whether it earns that cost.
- **Line endings.** The repo has no `.gitattributes`; Git warns that LF will become CRLF in the working copy on this Windows machine. Committed content is LF, so nothing is lost, but a `.gitattributes` (`* text=auto`) may be worth adding later.
- **Repo visibility.** Q0 is answered — `RealRren/SAKSSHI` exists — but it is currently **private**; the competition requires a public repo by the deadline.
- I did not touch `claude-handoff/` or `config/rules/`.
