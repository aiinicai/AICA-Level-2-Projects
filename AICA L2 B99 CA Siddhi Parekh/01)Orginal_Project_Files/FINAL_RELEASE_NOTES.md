# PeerLens Assurance 1.3.7 — Single Reviewer Edition
Created by: CA SIDDHI PAREKH

Based on V1.3.1. Direct dashboard, masters, sample-selection rule logic, reports, encrypted backups and short-path runtime retained. Financial Information now accepts actual INR rupees and optional paise, displayed in Indian format; storage remains integer paise and legacy project amounts are unchanged. Exact ten-column UDIN sample template detected on row 1. Partner and branch mapped from row values; fallback only for blank values. Source lakh amounts normalized to crore; borrowing and networth retained for reference (no new ICAI rules). Blank and serial-only rows ignored. PAN and status optional under Advanced mapping; name-only identity and unknown UDIN status remain unverified. The supplied template contains headers only; populated fictional workbooks used for execution tests. Windows GUI and independent professional validation remain pending.

V1.3.3 update on V1.3.2: physical Excel row 1 fixed in the single-reviewer import dialog. Worksheets without a recognised unique UDIN heading on row 1 are skipped with explicit summary; no guessing from later rows. Existing legacy engine detection remains unchanged. No dependencies, financial calculations, selection, reporting or backup changes.

### V1.3.4: import first, validate afterwards
The single-reviewer edition now imports available mapped values even when individual records are incomplete. XLSX formulas are never executed: the reader takes the workbook's last saved cached result, where available. Formula cells without a saved usable result and Excel error cells remain blank and receive import notes. The source workbook is never modified. Saved results can be stale; review them before reliance. In CSV, formula text without a saved result is not executed and is left blank. Legacy XLS cached values are read via xlrd (formula provenance may be unavailable).

Only the UDIN heading is mandatory for mapping; row 1 remains fixed. A missing or invalid UDIN, signing date, identity, service, signing partner or office is a row-level exception, not a whole-sheet rejection. Blank financial amounts, borrowing, networth, PAN and status do not reject an otherwise usable row. The existing sampling rules use eligible rows only. Incomplete rows are retained for correction, encrypted backup and provisional reports; unresolved critical records prevent finalisation. Fully blank and serial-only rows are ignored. The Validation & Exceptions page shows all imported rows, import notes and source file/sheet/row. Use Review / correct selected row for critical exceptions. No missing financial figure is replaced by zero. File safety limits, non-UDIN worksheet skips, duplicate checks and the blank/stale export guard remain.

### V1.3.5 — account for every imported row
- Import Status totals now include unmatched partners, missing signing dates and out-of-scope partner/year groups. This fixes the previous display omission, not the underlying evidence.
- In Import Status, scroll to Source worksheet reconciliation / bulk correction. Select the group and click Confirm partner / office for selected source group. Choose the verified master entries, enter the reason and save. Confirm the actual signing office; do not blindly assign the head office. If a file was wrongly restricted to a single year, tick Use actual signing dates / all review years. Actual signing dates are never changed.
- The reasons-not-eligible column identifies remaining problems. For identical nonblank unrecognised service descriptions, select the description in the lower table, verify the type, and confirm it in bulk. Use Validation & Exceptions for individual missing dates, UDINs, blank descriptions or conflicting information.
- Reopen a saved V1.3.4 single-reviewer assignment using its project passphrase; no need to reimport if a backup was saved. Verify the totals and regenerate the sample after corrections. Do not mark missing years NIL unless independently confirmed.
- Testing used fabricated workbooks matching the reported 46 + 36 + 128 + 107 row counts; actual files were not supplied. Unavailable mandatory facts remain unassessed. No login or dependency change.


### V1.3.6 — ICAI ten-criterion selection revision
See RULE_IMPLEMENTATION.md for the supplied PDF/Excel rule mapping, evidence entry and workflow. ICAI Selection Criteria now includes optional selection-only evidence and firm-age exception confirmation. Preserve both statutory maximum and supplementary statutory/tax maximum, cover all verified service types and reinstate identified advisory clients. Mandatory selections precede proportion-aware fill. Historical saved selections from earlier rule versions must be regenerated before exporting; the backup remains intact. No Form 1 upload or application login. GUI and independent professional validation remain pending.

### V1.3.7 — partner/year and source worksheet revision
- Targeted removal with explicit counts, reviewer reason, and confirmation; no clearing of unrelated rows or masters.
- Scope-filtered reimport of combined workbooks, including an identical previously imported workbook after partial removal; matching sheet row IDs are not reinserted.
- Mapping history counts and source hash bookkeeping update after removal; encrypted snapshots retain metadata, with legacy mapping reconstruction.
- Old samples, approval and completeness confirmations invalidated after intake change. Other partner-year NIL confirmations retained unless affected.
- Six new regression tests; 114 passed. Core rules unchanged. Windows GUI execution and EXE build not performed in this environment.
