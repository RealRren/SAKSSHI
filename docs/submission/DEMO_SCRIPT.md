# Demo video script: 3:00 max (target 2:45)

Rules:
- Real software and real Gemini output only.
- Record with a real key (fake mode shows a red TEST MODE banner, which must not appear).
- Use a recorded clip, so the demo is repeatable.
- No faces, house numbers or IDs on screen.
- Record the screen at phone width (Chrome DevTools device mode, or a real phone mirrored).
- Voice-over in English, with Sinhala/Tamil shown on screen.

| Time | Screen | Voice-over (about 130 words per minute) |
| --- | --- | --- |
| 0:00–0:20 | Title card, then news headlines / stats (GN shortage, committee backlog) | "After Cyclone Ditwah, Grama Niladharis must document tens of thousands of damaged houses. There are too few of them, there's no consistent method on the ground, and photos aren't tied to findings. Officers told us they don't want to carry these decisions alone." |
| 0:20–0:35 | Dashboard → New inspection (pseudonymous ref, GN division, load-bearing, Sinhala) | "Saakshi gives the GN a guided inspection on any phone browser, in Sinhala, Tamil or English." |
| 0:35–0:55 | Capture: upload the walls clip and a roof photo, add a short voice note, press Analyse | "The officer records one short clip per part of the house. Gemini analyses the frames." |
| 0:55–1:30 | Review: an observation card → tap → full frame opens → Accept enables. Show one rejected "evidence check" claim and one non-structural (damp) finding | "Every finding must cite the exact frames it came from. Our code rejects any claim that points to a frame that doesn't exist, and a second Gemini call re-checks each claim. The officer can't accept a finding without opening its evidence. Paint and damp are recorded, but they never count as structural damage." |
| 1:30–1:50 | Assessment input: component %, a crack measurement, NBRO set to Unknown | "Thresholds like 25 millimetre tilt can't be measured from video, so Saakshi asks the officer for measurements instead of guessing." |
| 1:50–2:10 | Result: criteria table with "Needs measurement" / "Criterion met", referral box | "The official NDRSC Guideline 10/2026 is applied by plain code, criterion by criterion. Saakshi never decides eligibility or money. The committee does." |
| 2:10–2:25 | Integrity panel: a reused-photo warning with side-by-side thumbnails | "If the same photo appears in another house's file, it's flagged for a human to check." |
| 2:25–2:45 | Sinhala report: scroll the findings with thumbnails, then the hash footer | "The result is a versioned, tamper-evident evidence report in Sinhala, Tamil or English, ready for the Divisional Valuation Committee." |
| 2:45–2:55 | Results slide with [RESULTS] numbers from RESULTS.md, plus the repo URL | "On our test set, … [only numbers from RESULTS.md]. Saakshi: consistent evidence, human decisions." |

Before recording:
- [ ] Use a real key in the event project (paid tier).
- [ ] Do a dry run of the exact clips 2–3 times, then record on the run that matches the script. Don't edit model output.
- [ ] Prepare one integrity example: upload the same photo to two different inspections.
- [ ] Check the Sinhala report renders, and that the browser zoom is readable.
- [ ] Export at 1080p and check the length is 3:00 or less.
