# Phase 3 self-test report (done before handing over)

| What | How | Result |
|---|---|---|
| Scoring, grades, limits, flags | 49 tests with figures worked out by hand (e.g. base company financial score 88.33; limits 45,000 / 62,000) | Pass |
| Assessment lifecycle on the database | 13 tests: create, edit draft, finalise, blockers, approval rules, locking of Final records by direct SQL | Pass |
| All earlier phases | 157 existing tests | Pass |
| Screens | 12 screen tests (open every page, assessment dialog full flow, bad input, navigation) run against a **stand-in for the Qt library** because the real one cannot be installed in my environment | Pass, but see limit below |
| Sample companies end to end | `tools/scenario_selftest.py`: loads 4 companies, runs assessments, checks 11 expected outcomes | Pass |

**Sample outcomes** (all as expected): Al Noor B -> C after 3 High flags (overdue overdraft, 60.7% overdue receivables, 33.3% overdue payables), limit 33,000 vs 120,000 requested; Gulf Steel A, limit 156,000 (Draft; Draft 2024 statements correctly ignored); Sunrise E, Critical flag (negative net worth), limit 0, declined.

**Limit:** the stand-in checks the logic and wiring of the screens, not how they look (spacing, colours, truncation). Your visual review is the only real test of that, which is why the checklist is short and visual.

**Not covered yet:** currency conversion, assessment history/comparison and reports (Phase 4), editable policy (Phase 5).
