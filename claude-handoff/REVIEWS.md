# PR review log

| Date | Spec | PR | Verdict | Notes |
| --- | --- | --- | --- | --- |
| 2026-12-02 | SPEC-001 spike harness | #1 | **PASS** | 39/39 tests pass (re-run independently). Grounding rejects empty/unknown/unsent/wrong-component IDs. Deviations 1-8 accepted. Nits moved to SPEC-002: error message mentions `.env` but nothing loads it; add `.gitattributes`. Real-key smoke run = Day-1 spike (lead). |
| 2026-12-03 | SPEC-002 rules engine | #2 | **PASS** | 136/136 tests pass (re-run independently). YAML untouched. 5 fixtures produce the expected statuses. Deviations 1-7 accepted. Decision: an unset `nbro_*` input keeps 5.III pending (honest); the UI must offer an explicit "no NBRO recommendation" option. Merge #1 then #2. |
| 2026-12-03 | SPEC-003 inspection backend | #3 | **PASS** | 146/146 tests pass (re-run independently). D9 enforced and tested. Deviations 1-12 accepted except #4: re-extract deletes pending model claims. Fix in SPEC-004: mark them `superseded`, never delete. Silent video/photo switch OK (it's logged). PRs #1 and #2 merged by Claude (#2 conflict resolved by merging main into the branch). |
