# Phase 5 self-test report (done before handing over)

| What | How | Result |
|---|---|---|
| Editable credit policy | 30 tests: every rule is enforced with a plain-language message; a saved change is applied, versioned, audited and survives a restart; an unusable stored policy falls back to standard; limits, grades, red-flag rules and financial scores really change with the new numbers | Pass |
| Policy and old assessments | Final assessments keep the policy stamp, grade bands, weights, rounding and ceiling they were scored under; reports of old Final assessments do not change after a policy change | Pass |
| Users | Add, rename, change role, reset password, deactivate / activate; last-administrator and own-account protections; every action audited | Pass |
| Backup and restore | One zip with database, documents and checksums; restore refuses damaged, wrong, tampered or newer-version files; safety copy made first and itself restorable; policy settings and documents come back; automatic backup keeps only the newest N and never deletes manual backups | Pass |
| Audit Trail | Filters (user, action, local dates, text), invalid-date message, Export to Excel | Pass |
| Bug found by testing | Two backups made in the same second could share a name and a restore could overwrite its own source; fixed with unique names and a test | Fixed |
| Demonstration data | Loads only into an empty database; refuses otherwise | Pass |
| Self-check (`--selftest`) | Creates a database, loads demo data, makes Word / PDF / Excel / PowerPoint reports and a backup in a temporary folder | Pass |
| Forgot password (v0.5.3) | Recovery key is shown once, stored only as a hash, works once, is case / dash tolerant, replaced by a new key, refused for analysts and deactivated administrators; every use audited; sign-in screen and Users tab wiring | Pass |
| Review mode (v0.5.3) | Own folder, fresh each start, demonstration account and data, repeatable; demo password meets the password rules | Pass |
| Whole suite | 400 automated tests (with the screen stand-in) / 347 without it; scenario self-test and built-in self-check | Pass |

**Limit:** the screen stand-in checks logic and wiring, not appearance, and a Windows EXE cannot be built in the working
environment. Both are confirmed on the user's laptop (screens by use, the EXE by `build_exe.bat`, which ends with the self-check).
| Limit use, ageing and reviews (v0.5.4) | 26 new tests and the extended scenario self-test: ageing boxes replace outstanding / overdue, over-90 flag, unutilised / over-limit / near-limit figures, % of total limits, review period by grade and exposure (edge cases at exactly 100,000 and 30 / 90 days), policy editing and validation, older stored policies still load, sample data shows every review stage with dates relative to today, dashboard tiles, tables, drill-downs and centring | Pass |
| Approved vs recommended, ageing, Dashboard (v0.5.5) | 22 new tests: reason required to finalise when approved differs from recommended (and not otherwise); ageing required to finalise (zeros allowed, drafts partial); outstanding / overdue always from the five boxes; every sample assessment has ageing; overdue tile equals the sum of the overdue buckets and the reconciliation names older finals; review mode and administrator demo load give identical figures; plain traffic-light labels and rules; filters and search on lists, the overview and the Exceptions page; menu count; removed tiles and charts; both tiles open the same table | Pass |
