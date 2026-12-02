# Verification report - Tally link

Run: 30-Nov-2026 14:10

Original: `Anonymised_Consolidated_Cashflow.xlsx`  |  Linked: `Cashflow_LIVE.xlsx`

| # | Test | Result | Detail |
|---|---|---|---|
| 1 | LibreOffice recalculation of the original reproduces Excel's stored values | PASS | 4558 numeric cells compared on the four cashflow tabs; 0 differences |
| 2 | Unit tabs: every Tally-driven cell (category rows, Total Outflows, opening/closing balances, Total columns) differs from the original by exactly the Tally_Feed amount | PASS | no differences |
| 3 | Unit tabs: no other number changed (no leakage; FY2027 'same as prior month' cells do not carry Tally one-offs) | PASS | none |
| 4 | Consolidated tab changes equal the sum of the three unit changes (cell by cell, incl. the tab's own closing-balance check row) | PASS | no differences |
| 5 | Total added to the Consolidated cashflow equals open Tally payables inside the model months | PASS | added to cashflow OMR 85,472.500; Tally_Feed open payables in model 85,472.500; all open payables 92,822.500 |
| 6 | Tally_Summary reconciliation cell reports the same amount that falls outside the model (control works) | PASS | outside model = 7,350.000; Summary difference = (7350.0, 'CHECK - see Tally_Exceptions') |
| 7 | No new formula errors (#REF!, #NAME?, #VALUE! ...) on the four cashflow tabs | PASS | 0 new errors |

**Overall: ALL TESTS PASSED**