# Data protocol

## Never in the repo
Raw video/audio of real households, faces, people's names, NIC numbers, addresses, GPS. `.gitignore` blocks common media types; check `git status` before every commit anyway.

## Folder use (local only unless noted)
- `data/raw/`: original clips (gitignored)
- `data/private/`: labels linked to real households (gitignored)
- `data/samples/public/`: **only** staged clips or consented, face-blurred, GPS-stripped samples (committed)

## Consent (real houses)
One-page form in Sinhala/Tamil/English: what is filmed, purpose (competition prototype, not a compensation claim), who sees it, deletion after 10 Jan 2027, right to withdraw. Signed or recorded verbal consent. Store forms offline, not in the repo.

## Labelling
- Each clip gets `clip_id`, `component`, `source: staged|real|undamaged`, `building_type`.
- Two people label independently: for each damage item, `indicator_code`, frame range (from extracted frame IDs), `visible|needs_measurement`.
- Compute inter-annotator agreement before computing model accuracy. Disagreements are resolved and logged.

## Target set
20-30 clips: staged damage, real damage (consented), undamaged negatives, temporary-material houses.
