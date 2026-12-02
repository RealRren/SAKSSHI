# MVP specification (DRAFT: agree before coding)

## 1. One-sentence scope
A GN records one short clip per checklist component; Gemini proposes indicator-linked observations citing frame IDs; the officer confirms or corrects them; code applies Guideline 10/2026 s5 checks; a Sinhala/English evidence report addressed to the Divisional Valuation Committee is generated.

## 2. Pipeline
1. **Create inspection**: `household_ref` (pseudonymous), GN division, building_type (`load_bearing` | `concrete`), language (`si` | `ta` | `en`).
2. **Guided capture** (mobile browser): one clip per component: `roof, walls, foundation, floor, doors_windows, electrical, water_marks, surroundings_slope`. Prompt: hold still 3 s on any damage. Optional voice note per component.
3. **Ingest**: ffmpeg frames at 2 fps -> `frame_id = {inspection}-{component}-{idx:04d}`, `t_ms`, `sha256`, `phash`. Store clip metadata (container creation_time if present, duration, upload time).
4. **Extract** (Gemini, typed schema): see section 3.
5. **Ground**: (a) code rejects unknown or out-of-clip frame IDs; (b) second Gemini call per observation, given ONLY cited frames, answers `supported: yes/no/unclear`. Not `yes` -> `review_status = unverified`.
6. **Officer review**: list -> open frame -> accept / edit / reject / add missed; enter measurements; enter component damaged fractions (0-100%) for s5.V; record materials for s5.VI. All actions audit-logged.
7. **Rules engine**: evaluate `config/rules/ndrsc_drs_10_2026.yaml` on **officer-confirmed** data only. Produces a per-criterion trace.
8. **Integrity**: cross-inspection near-duplicate frames (pHash Hamming <= threshold set by benchmark), missing components, clip < 3 s, metadata creation_time absent/implausible, same clip hash reused.
9. **Report** (PDF/HTML): fixed template in si + en (ta stretch); thumbnails of cited frames; indicator table with status; rule trace; review log; integrity flags; methodology citation; "Decision rests with the Divisional Valuation Committee".

## 3. Observation schema (Gemini output, validated by Pydantic)
```
Observation:
  component: roof|walls|foundation|floor|doors_windows|electrical|water_marks|surroundings_slope
  indicator_code: one of config visible_only_signals | material codes | "other"
  description_en: str (<= 200 chars)
  frame_ids: list[str] (>= 1, must exist in this component's frame index)
  visibility: visible | needs_measurement
  confidence: low | medium | high   (model self-report; NOT used by rules)
  voice_note_excerpt: str | null
Response: { observations: [Observation], not_observable: [str], notes: str }
```
Stored extra fields (code-set): `id, model, prompt_hash, grounding_check, review_status (proposed|unverified|accepted|edited|rejected|officer_added), reviewer, reviewed_at`.

## 4. Out of MVP
Partial-damage costing; measurement from video; native/offline app; live streaming; SSO/RBAC beyond a simple role flag; integration with the NDRSC Compensation Management System; satellite imagery; full dashboard (list + status filter only).

## 5. Go/pivot gate (end of 4 Dec)
Run 5 staged damage clips + 1 undamaged clip.
- **GO (video)** if >= 70% of extracted claims are grounded by human check AND the undamaged clip yields <= 1 false positive AND median latency per component clip < 60 s.
- **PIVOT (photos)** otherwise: capture 3-5 still photos per component instead of a clip; the rest of the pipeline is unchanged.
- **Voice**: keep Sinhala/Tamil voice notes only if a native speaker rates average adequacy >= 3/5 on the 10+10 test notes; else typed notes.
These thresholds are our own working targets, not official or published benchmarks.
