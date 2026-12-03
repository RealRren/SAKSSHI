# Integrity checks: pHash threshold benchmark

Run 3 Dec 2026. `python evaluation/integrity_bench.py` (synthetic mode, seeded).

- 30 synthetic sources (256×256 shapes and textures), no private imagery.
- Positives: 7 variants per source (210 pairs). Negatives: every pair of
  different sources (435 pairs).
- Hash: `imagehash.phash`, 8×8, 64 bits; distance = Hamming.
- Runtime: 0.7 s (limit was 60 s). Thresholds T = 0…20.

## Results

| T | exact | resize_50 | crop_10 | crop_25 | jpeg_50 | bright_20 | refilm | false alarms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 100% | 87% | 0% | 0% | 83% | 23% | 0% | 0.0% |
| 1 | 100% | 87% | 0% | 0% | 83% | 23% | 0% | 0.0% |
| 2 | 100% | 100% | 0% | 0% | 100% | 57% | 0% | 0.0% |
| 3 | 100% | 100% | 0% | 0% | 100% | 57% | 0% | 0.0% |
| 4 | 100% | 100% | 0% | 0% | 100% | 90% | 0% | 0.0% |
| 5 | 100% | 100% | 0% | 0% | 100% | 90% | 0% | 0.0% |
| 6 | 100% | 100% | 0% | 0% | 100% | 97% | 0% | 0.0% |
| 7 | 100% | 100% | 0% | 0% | 100% | 97% | 0% | 0.0% |
| 8 | 100% | 100% | 3% | 0% | 100% | 100% | 0% | 0.0% |
| 9 | 100% | 100% | 3% | 0% | 100% | 100% | 0% | 0.0% |
| **10** | **100%** | **100%** | **10%** | **0%** | **100%** | **100%** | **0%** | **0.0%** |
| 11 | 100% | 100% | 10% | 0% | 100% | 100% | 0% | 0.0% |
| 12 | 100% | 100% | 13% | 0% | 100% | 100% | 0% | 0.0% |
| 13 | 100% | 100% | 13% | 0% | 100% | 100% | 0% | 0.0% |
| 14 | 100% | 100% | 20% | 0% | 100% | 100% | 0% | 0.0% |
| 15 | 100% | 100% | 20% | 0% | 100% | 100% | 0% | 0.0% |
| 16 | 100% | 100% | 37% | 0% | 100% | 100% | 7% | 0.0% |
| 17 | 100% | 100% | 37% | 0% | 100% | 100% | 7% | 0.0% |
| 18 | 100% | 100% | 57% | 0% | 100% | 100% | 10% | 0.7% |
| 19 | 100% | 100% | 57% | 0% | 100% | 100% | 10% | 0.7% |
| 20 | 100% | 100% | 80% | 3% | 100% | 100% | 10% | 1.6% |

Median distances: exact 0, resize_50 0, jpeg_50 0, bright_20 2, crop_10 18,
refilm 26, crop_25 32.

## Chosen threshold

`config/integrity.yaml`: `phash_distance_threshold: 10`.

T = 10 is the lowest threshold where every non-destructive transformation
(exact copy, 50% resize, JPEG q=50, +20% brightness) is caught at 100% with a
0.0% false-alarm rate on 435 unrelated pairs. Going higher buys very little:
T = 20 still catches only 3% of 25% crops and 10% of re-filmed copies, while
false alarms start (1.6%).

## Where it fails (not tuned away)

- **25% crop: 0% detected at T = 10.** Cropping a quarter of each edge removes
  most of the low-frequency structure pHash keeps. It is not detected until
  T = 20, and even then only 3% — at a false-alarm cost.
- **Re-filmed copies: 0% at T = 10.** A 5° perspective warp plus blur changes
  the global gradient pattern. Detection reaches 10% only at T = 18–20.
- **10% crop: 10% at T = 10.** Weak; expect most of these to be missed.
- Synthetic sources are easier than real footage: flat colour blocks give
  stable hashes. Real frames have more texture and lighting variation, so these
  numbers should be treated as an upper bound until the lead runs the benchmark
  on staged frames (`--images <folder>`; nothing from that folder is
  committed). This is a similarity heuristic, not forensic analysis.

## Scaling limit

The prototype compares every frame with every frame of every other inspection
(brute force, O(n²)). Measured throughput is roughly 1,000 comparisons/s in
pure Python. 100 inspections × 48 frames = 4,800 frames → ~11.5 M pairs → about
3 hours per full re-run, and it re-runs after every upload. At real GN-office
volume this needs an index (e.g. BK-tree over the 64-bit hashes, or a
locality-sensitive-hash bucket) and incremental comparison of only the new
clip's frames. That is out of scope for the prototype and noted here.
