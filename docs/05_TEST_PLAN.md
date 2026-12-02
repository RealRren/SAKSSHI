# Test and benchmark plan

Report four layers separately: **model**, **grounding**, **rules engine**, **system**. Publish failures.

| Layer | Test | Metric |
| --- | --- | --- |
| Extraction | Labelled clips vs model JSON (match on component + indicator_code) | Precision, recall, F1 per indicator; false positives per undamaged clip; split staged/real |
| Extraction | Component classification | Confusion matrix |
| Grounding | Cited IDs exist and fall in clip | Invalid IDs accepted = must be 0 |
| Grounding | Human: does cited frame show the claim? | Grounded-claim rate |
| Grounding | Re-check call vs human | Cohen's kappa |
| Stability | Same clip x5 | Jaccard of observation sets |
| Language | 10 Sinhala + 10 Tamil voice notes | Native-speaker adequacy 1-5; key-term recall |
| Rules | Table-driven pytest per criterion | 100% criteria covered; boundaries 64.9/65/65.1 %, 25 mm, 0.3 mm, 1/150, 40 %, 35 % |
| Rules | Missing / invalid / conflicting inputs | Correct needs_measurement / error states |
| Rules | Hypothesis properties | Weights sum to 100; weighted % monotonic in each fraction; output never outside allowed_outputs |
| Integrity | Exact dup, resized, crop 10/25 %, JPEG q50, cross-inspection reuse | Detection + false-alarm rate at chosen pHash threshold |
| End to end | 5 fixed clips through whole flow | Pass/fail; seconds per component clip |
| Agreement | GN/TO reviews 5-10 cases (if available) | Agreement with confirmed observations; minutes vs paper |

All Gemini calls traced (JSONL: model, prompt_hash, inputs, raw, parsed, latency) so every number is reproducible.
