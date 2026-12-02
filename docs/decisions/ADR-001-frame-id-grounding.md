# ADR-001: Frame-ID grounding for evidence references
Status: Proposed (2 Dec 2026)

## Context
Every observation must reference supporting evidence. Gemini video input samples at 1 FPS by default and accepts MM:SS references, but Google publishes no timestamp-accuracy figure; a developer forum report says granularity is about one second (Gemini 2.5 Pro). Evidence that depends on an unmeasured property is not defensible to a committee.

## Decision
Code owns the evidence index. ffmpeg extracts frames at a fixed rate; each gets an ID, timestamp and hash. Gemini receives the labelled frames (or the clip plus the frame index) and must cite IDs from that index via structured output. Code rejects unknown IDs. An independent second call verifies each claim against only its cited frames.

## Consequences
+ Evidence references are exact by construction; what we measure is whether cited frames show the claim.
+ Testable with pytest (invalid-ID rejection) and a human grounding check.
- More tokens (two calls); acceptable at < $0.10 per inspection (est.).
- Frames sent as images lose some motion context; mitigated by per-component clips and 2 fps.

## Alternatives
- Native video + model timestamps: simplest, but its accuracy is unknown. Keep as a benchmark comparison, not the evidence path.
- Agentic video mode: designed for long videos (> 5-10 min); unnecessary for short clips.
