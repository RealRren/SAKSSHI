# Evaluation results

**This file is generated; do not edit numbers by hand.**

**FAKE RUN — canned model output, not real results. Do not cite these numbers.**

- Generated: 2026-12-03T13:22:29+00:00
- Git commit: `1942df9`
- Model: `gemini-3.8-flash` (client `CannedClient`)
- Runs: 1
- Tolerance: ±1 frame
- Frames per second (from labels): 2
- Clips: staged 2, undamaged 1
- Prompt SHA-256: extract `3c7048514e8f46ad9293621f13ab637b3f105b5cbc73718c5dfb3e039c650b0a`, re-check `130187208773dffabfd7c569b68cc08fc716e8df33849d4a5450e73f6fcb9a98`

## Per-source summary

| Source | Clips (runs pooled) | TP | FP | FN | Precision | Recall | F1 | Macro F1 | Grounding | Invalid IDs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| staged | 2 | 1 | 1 | 1 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 2 |
| undamaged | 1 | 0 | 1 | 0 | 0.000 | — | 0.000 | — | 0.000 | 1 |
| **all** | 3 | 1 | 2 | 1 | 0.333 | 0.500 | 0.400 | 0.400 | 0.333 | 3 |

## Per indicator

| Source | Indicator | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| staged | `wall_cracking_or_spalling` | 1 | 1 | 1 | 0.500 | 0.500 | 0.500 |
| undamaged | `wall_cracking_or_spalling` | 0 | 1 | 0 | 0.000 | — | — |

## Grounding, evidence checks and agreement

- Grounding rate: **0.333** (1 of 3 valid predictions)
- Invalid-ID rejections: **3** (rate 0.500)
- False positives per undamaged clip: **1.000**
- Visibility accuracy on matched items: **1.000** (1 of 1 matched items)

### Re-check agreement (re-check = yes vs. the prediction being a TP)

| | TP | not TP |
| --- | --- | --- |
| re-check = yes | 1 | 2 |
| re-check = no or unclear | 0 | 0 |

### Latency per clip

| Source | Clips | Median (s) | p90 (s) |
| --- | --- | --- | --- |
| staged | 2 | 0.231 | 0.364 |
| undamaged | 1 | 0.095 | 0.095 |
| **all** | 3 | 0.097 | 0.364 |

## Caveats

- The sample is small.
- Staged clips are not real disaster evidence.
- The model and the system are measured separately.
- Integrity results come from `INTEGRITY_RESULTS.md`.
