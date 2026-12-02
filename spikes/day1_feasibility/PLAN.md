# Day-1 feasibility spike (3-4 Dec)

Goal: answer the two highest-risk questions with real numbers before building anything else.
Throwaway code is OK here; it is not the product.

## Inputs (film on 3 Dec morning)
- 5 staged damage clips, 20-40 s each, one component each: wall crack, roof damage, water line on wall, jammed/damaged door, temporary-material wall or roof.
- 1 undamaged clip (control for false positives).
- 4 voice notes per language (Sinhala, Tamil), 15-30 s, describing a damage item naturally (code-mixing allowed). Write the intended meaning down first (ground truth).

## Experiments
| # | Question | Method | Record |
| --- | --- | --- | --- |
| E1 | Can Gemini 3.8 Flash extract the right observations? | Frames at 2 fps, labelled IDs, schema from `docs/03_MVP_SPEC.md` | per-claim: correct / wrong / hallucinated; missed items |
| E2 | Are cited frames correct? | Human opens each cited frame | grounded-claim rate |
| E3 | Does the re-check call catch bad claims? | Second call with cited frames only | agreement with E2 |
| E4 | Native video timestamps (comparison only) | Same clip as video, ask for MM:SS | abs error vs true time |
| E5 | Sinhala/Tamil voice understanding | Send audio to 3.8 Flash; ask for English summary + key terms | native-speaker adequacy 1-5 |
| E6 | Model comparison | Repeat E1 on Gemini 4 Argon for 2 clips | quality vs latency |
| E7 | Latency | Wall clock per component clip | seconds |

## Output
`evaluation/spike_results.md` with raw numbers, the gate decision and anything surprising. Keep traces in `traces/` (private ones in `traces/private/`).
