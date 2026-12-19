# ExpClaim: design and data model (version 1.2)

## 1. Plan

| Phase | Scope | Status |
|---|---|---|
| A | Schema, money in paise, utilities (Indian number format, amount in words, GSTIN check digit, password hashing) | Done |
| B | File store by SHA-256, backup, 8-year retention flags | Done |
| C | Statement parsers (CSV/XLSX/PDF), deduplication, transfer detection, UPI matching, learned tag suggestions | Done |
| D | GST flags (ITC, s.17(5) block, non-GST, Rule 33), month status, card statement coverage, month lock | Done |
| E | Claims, addenda, claim pack PDF and Excel, Report Engine (client-wise, firm expenses, personal), report log | Done |
| F | Web interface, sample data, tests, README | Done |
| G (next) | Bank-specific PDF templates, encryption, per-diem/mileage rules, Form 26AS/GSTR-2B reconciliation | Proposed |

## 2. Modules

| Module | Responsibility |
|---|---|
| `db.py` | Schema, default categories, settings |
| `util.py` | Money, dates, GSTIN, masking, password hashing |
| `storage.py` | Content-hash file store, backup, retention |
| `importers/parse.py` | File to standard rows (header synonyms, preamble skipping) |
| `importers/service.py` | Classify, dedupe, insert, UPI matching |
| `importers/upi.py` | Optional OCR and parsing of UPI screenshot text |
| `tagging.py` | Suggestions, support status, GST flag |
| `months.py` | Month status, backlog, lock, card statement coverage, late lines |
| `claims.py` | Claim numbering, line locking, report data, exceptions |
| `reports/` | PDF pack (reportlab and pypdf), Excel (openpyxl), report log |
| `web.py` | Flask routes, CSRF, login |

## 3. Data model

All amounts are INTEGER paise. All dates are ISO `YYYY-MM-DD`.

| Table | Key columns | Notes |
|---|---|---|
| settings | key, value | password_hash, claimant, payout account, backup folder |
| bank_accounts | bank, branch, holder, account_no, ifsc, acct_type | Masked on screen; full number on the claim summary only |
| cards | issuer, last4 (CHECK len 4), statement_day, pay_bank_account_id | Drives the missing-statement check |
| upi_ids | vpa, bank_account_id | |
| fastags | issuer, vehicle_no | |
| firm | name, gstin, approver | Single row |
| clients | name, gstin, location | |
| categories | name, scope (Firm/Personal/Both), gst_treatment (normal/blocked_17_5/non_gst), block_note, line_limit, is_fuel, is_toll | Scope enforced when tagging |
| attachments | sha256 (UNIQUE), stored_path, kind (receipt/upi_screenshot/statement) | Files kept unchanged |
| imports | source, file, period_from/to, rows read/added/skipped | Card periods feed coverage |
| transactions | source, txn_date, narration, reference, upi_ref, payee, amount, direction, kind, dedupe_key (UNIQUE), review_status, firm_personal, category, client, rechargeable, purpose, gst_amount, invoice_gstin, pure_agent, late_decision | Central table |
| txn_attachments | txn_id, attachment_id | Many-to-many |
| upi_captures | attachment_id, upi_ref, amount, txn_date, matched_txn_id | Re-matched on every import |
| month_locks | ym, locked_at | Irreversible; no delete path exists in the code |
| claims | claim_no (UNIQUE), ym, parent_claim_id, addendum_no, totals, advance, net | |
| claim_lines | claim_id, txn_id (UNIQUE), serial_no | UNIQUE txn_id locks a line against a second claim at database level |
| report_log | created_at, type, ym, claim_no, total, file_path | |

## 4. Key rules

| Rule | Implementation |
|---|---|
| Duplicate detection | Key = source + date + amount + direction + (reference, else normalised narration) + occurrence number within the file. Equal rows within one file (two tolls) are kept; the same rows in an overlapping file are skipped. |
| Transfers | Bank debit to a card, card "payment received", FASTag recharge on bank/card, FASTag statement credits. |
| UPI screenshot match | Exact UPI reference and amount. One exception: when the reference matches exactly and the OCR amount equals the line amount once one leading digit is dropped (Rupee sign read as a digit), the app corrects the amount and records a note for verification. Accepted by the user on 15 Dec 2026. |
| Reports use reviewed lines only | Every query for a claim or report filters `review_status='reviewed'`. |
| Month status | Derived, except lock: not started, under review, claimed, addendum pending, locked. |
| Card coverage | Statement cycles touching the month: (previous statement date + 1) to the statement date. A cycle counts as received when the imported periods cover it fully. |
| ITC flag | ITC only when: Firm, expense, invoice GSTIN = firm GSTIN (with valid check digit), GST > 0, category normal. Blocked (s.17(5)) and non-GST/toll categories are never ITC. |
| Locked month | No claim or addendum; no line edits. Report Engine reports (client-wise, firm expenses, personal) remain allowed (decision 3, revised). Unclaimed lines are listed for a decision (not to be claimed / personal). |
