# Test Results

Run on 2 January 2027 with `npm test`. The tool was also tested offline in Google Chrome: all screens, column matching, staff list, review marks, AI prompt and reply, PDF and Excel reports, and saving and reopening work.

```
DEMO DATA
PASS  bank_change: exactly the planted vendors
PASS  sod_conflict: exactly the planted vendors
PASS  self_approval: exactly the planted vendors
PASS  gstin_mismatch: exactly the planted vendors
PASS  dormant_vendor: exactly the planted vendors
PASS  vendor_created_same_day: exactly the planted vendors
PASS  bank_match: exactly the planted vendors
PASS  duplicate: exactly the planted vendors
PASS  round: exactly the planted vendors
PASS  weekend: exactly the planted vendors
PASS  unusual: exactly the planted vendors
PASS  split: both planted vendors are found
PASS  Six ordinary vendors have no flag
PASS  All 12 checks run
PASS  One person holds all four steps
PASS  The pair who approve each other is found
PASS  People behind payments add up to all payments
PASS  A false positive leaves the totals but stays in the list

IMPORTING REAL-LIFE FILES
PASS  Indian dates and amounts are read
PASS  Demo staff are never used for a real ledger
PASS  Checks without data show as not run
PASS  Every row is tested or listed with a reason
PASS  A file that cannot be read keeps the earlier data
PASS  Maker = checker is flagged, ignoring capitals
PASS  Maker and checker different: nothing flagged
PASS  Same vendor and invoice written differently
PASS  ABC Ltd and ABC LLP stay separate
PASS  Same invoice, slightly different amount
PASS  Same invoice paid in two halves is not flagged
PASS  Same invoice paid again after 60 days
PASS  Equal amounts, no invoice number, far apart: not flagged
PASS  Split over 3 days
PASS  Spread over 4 days or more: not a split
PASS  PAN mismatch with blank status is titled correctly
PASS  Account numbers damaged by Excel are reported
PASS  Headings below title rows are found
PASS  Your own staff list is matched
PASS  An open Critical flag is never shown as low risk
PASS  Company name is picked from the line above the headings
PASS  A new ledger never keeps the previous client's name; the firm name stays

SIZE
PASS  10,040 ordinary payments do not score as high risk
PASS  10,040 payments finish within 10 seconds
PASS  5,000 payments to one vendor finish within 10 seconds

RESULT: 43 passed, 0 failed
```
