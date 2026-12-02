# Weekly cashflow update - 2026-W49  (30-Nov-2026 14:21)

**Status: OK - cashflow updated**

- Open payables from Tally feeding the cashflow: **OMR 92,822.500**  (+8,025.000 vs previous sync), 18 items
- New since the previous sync: 2 items, OMR 11,175.000
- Settled since previous sync: 2 items
- Overdue and pulled into the current month: 3 items, OMR 11,910.000
- Exceptions: **1 High**, 11 Medium

## Open payables by unit and due month (OMR)

| Unit | Dec-26 | Jan-27 | Jan-28 | Total |
|---|---:|---:|---:|---:|
| Unit A | 42,149.500 | 21,000.000 | 0.000 | 63,149.500 |
| Unit B | 3,273.000 | 0.000 | 7,350.000 | 10,623.000 |
| Unit C | 9,075.000 | 9,975.000 | 0.000 | 19,050.000 |

## High exceptions - action needed

- Unit B PUR/B/0160 (Vendor 311): Due month Jan-28 is outside the cashflow model (Jan-26 to Dec-27); amount 7,350.000 is NOT in any column.

## Medium exceptions (first 8)

- Unit A JV/A/0091 (Freelancer 023): Vendor also appears in 'Unit A (detailed)' row 38; the same payable may be counted twice.
- Unit A JV/A/0093 (Al Noor Contracting): No rule matched; booked under Trade Payables by default (ledger/narration not recognised).
- Unit A PUR/A/0407 (Vendor 204): Overdue by 23 days (due 14-Nov-2026); shown in Dec-26.
- Unit A PUR/A/0412 (Vendor 087): Overdue by 4 days (due 03-Dec-2026); shown in Dec-26.
- Unit A PUR/A/0412 (Vendor 087): Vendor also appears in 'Unit A (detailed)' row 98; the same payable may be counted twice.
- Unit A PUR/A/0414 (Vendor 201): Same party, amount and date as another voucher.
- Unit B JV/B/0044 (Freelancer 002): Vendor also appears in 'Unit B (detailed)' row 48; the same payable may be counted twice.
- Unit B PUR/B/0150 (Vendor 001): Overdue by 2 days (due 05-Dec-2026); shown in Dec-26.
- ... and 3 more in the Tally_Exceptions tab

_Source: Tally_Feed, Tally_Exceptions and Tally_Sync_Log tabs of the cashflow workbook. Figures are open payables only; the full cashflow is in the workbook._