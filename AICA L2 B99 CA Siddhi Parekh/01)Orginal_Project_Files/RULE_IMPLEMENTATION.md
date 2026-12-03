# PeerLens Assurance 1.3.6 — selection-engine revision
Created by: CA SIDDHI PAREKH

## Basis of this revision
- ICAI_Peer_Review_Sample_Selection_Criteria(1).pdf, page 4 (criteria 1–10); page 3 (Annexure B); page 5 (Annexure C, notes 1–3).
- SAMPLE SELECTION CRITERIA.xlsx, Sheet1, rows 2–11, column C (reviewer interpretation).
- Version 1.3.5 is the application base. Input, row-1 mapping, reconciliation, full rupee entry, direct dashboard, reports and encrypted backup workflow are retained. No dependency or Windows build-script changes.

| Rule | Source and interpretation | Implementation and test |
|---|---|---|
| R01 | PDF p.4 item 1; Excel C2 | Select eligible assurance services only; after mandatory coverage, fill by service-group proportional shortfall and deterministic seed. Representativeness remains reviewer judgement. |
| R02 | PDF p.4 item 2; Excel C3 | Highest statutory audit turnover across all eligible partners/years, plus R02X: highest turnover in combined statutory and tax audit pool. If highest is tax, retain highest statutory audit as well. Known tied client/service groups selected conservatively; no invented values. Verify missing figures and comparability. |
| R03 | PDF p.4 item 3; Excel C4 | Five distinct statutory audit client/service groups collectively from listed, central/state PSUs and central cooperative societies, or all eligible instances if fewer than five groups. Confirm actual entity classification; no name-based inference. |
| R04 | PDF p.4 item 4; Excel C5 | One bank CSA and one insurance CSA where available; SBA substitution when no CSA. Mixed CSA/SBA cases require separate professional confirmation. |
| R05 | PDF p.4 item 5; Excel C6 | Every eligible distinct assurance service; explicitly recognise Trust, RERA, Forensic, VAT and other existing types. Reviewer can confirm a specific additional type from an unclassified description. Known tender assignments are retained; conservative selection of each flagged tender instance. |
| R06 | PDF p.4 item 6; Excel C7 | Every identified client contributing at least 15% of total firm revenue. This is not client turnover. Exact 15% included; unavailable share is not zero. |
| R07 | PDF p.4 item 7; Excel C8 | Every applicable location, plus every identified listed client at each branch. The same selected instance can meet R03 and R07 without counting twice. |
| R08 | PDF p.4 item 8; Excel C9 | Every assurance partner; add an engagement only if not covered already. Unreceived partner/year data are shown, not silently declared NIL. |
| R09 | PDF p.4 item 9; Excel C10 | Cover each review signing year. Retain each selected instance; same client/service across years counts once. Different services count separately. |
| R10 | PDF p.4 item 10; Excel C11 | Reinstate mandatory selection of identified FRRB/regulator-advisory clients. No entire Form 1 entry required. |
| R11 | PDF p.3 Annexure B | 10/15/20/25/30/50 bands, average assurance-client revenue. Below minimum population selects all available eligible records. Optional firm-age confirmation enables the 1–3 FY / fewer than 10 assurance clients full-population exception. Other special-cycle/certificate implications require reviewer verification. |
| R12 | PDF p.5 Annexure C notes 1–3 | Count unique client/service groups, not UDIN rows or selected instances. Repeated years/partner/location details remain visible. Name-only grouping is provisional until verified. |

## Practical steps after importing
1. Backup V1.3.5 work first; keep original file unchanged. Reopen the backup in V1.3.6 using its original passphrase. Older selections remain visible as historical drafts; regenerate before exporting under the new rules. Do not reimport if data are already present.
2. Import Status: reconcile all rows. Validation & Exceptions: resolve critical exceptions. Verify that signing years, partner and branch match. No need to change the standard 10-column workbook format.
3. ICAI Selection Criteria: under Selection-specific client / engagement facts, search/select an applicable record and click Mark selected engagement facts. Mark entity type, tender, concentration, advisory, turnover correction and optional Annexure C category only where verified. Use existing classification screen for bank CSA, insurance CSA and SBA; mark an additional service through Confirm distinct assurance type if needed. Mark one suitable record per qualifying advisory/concentration client, and each applicable branch-listed client/location. A missing value is unknown; do not enter No merely because a column is absent.
4. Confirm selected criterion under Confirm completeness / applicability after marking facts. Applicable confirms reviewer-verified completeness, Not Applicable requires evidence and must not contradict known records. Information Pending remains Not assessed. The optional Annexure B firm-age control is for exceptional cases, not a compulsory scope questionnaire. Facts can be left unassessed for a provisional proposal. Source/evidence edits invalidate previous selections; confirm all facts before sampling.
5. Automated Sampling: choose 0 for ordinary minimum or a larger count, seed 42 by default, click Generate samples. Mandatory requirements can increase the count. Selection Coverage shows individual constraints, observed mix and evidence limits. No automatic claim that every rule is verified. Final Sample Selection: review/add/remove/replace with reasons. Missing mandatory coverage prevents finalisation; unassessed criteria require separate verification even when provisional selection is finalised.
6. Export Complete report (recommended), or Final Sample Selection. The complete report contains Executive Summary, Final Sample Selection, Selection Coverage and Annexure C. Individual outputs retain a limitations notice; consult the coverage report. Save an encrypted backup after reviewing.

## Algorithm design decisions
- The spreadsheet interpretation for R02 is broader than the official statutory-audit wording; R02X supplements R02 rather than replacing it.
- Mandatory selections are processed first, favouring engagements that satisfy multiple unmet constraints. Residual sample count is filled with proportion-aware seeded selection; not an optimisation proof. Review coverage independently.
- An unidentified listed/PSU/CSA/tender/concentration/advisory fact is not inferred from silence. If known flagged records are ineligible, show pending; resolve source issues before finalisation. A reviewer can still export a provisional draft where appropriate. No new risk rule based on borrowing or net worth is invented.
- No application login in this edition. Encrypted project passphrases and offline processing remain. This remains a release candidate; independent regulatory/security validation and actual Windows GUI testing are required before real confidential use.
