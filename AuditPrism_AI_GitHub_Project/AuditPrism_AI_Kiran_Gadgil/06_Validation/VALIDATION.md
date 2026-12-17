# Validation of AuditPrism AI (SIA 240 para 4.2: validation of tools)

Done before release on synthetic test data. Build 1.6 (final build), run 15-Dec-2026. All data is fictitious.

**These are not results of any engagement.** They show that the tool finds what is known to be in the test data.

**Full data set** (Shreeyash Engineering Pvt Ltd, FY 2025-26 (Set A, 21 files and an actuarial report)): **38 of 38** planted anomalies found. Other red flags raised: 17. Of these, 16 are explainable: expected items listed in the answer key, side effects of a planted anomaly, or effects of the automated run (for example, the expert evaluation left blank); the other 1 is a statistical flag (Benford's Law deviations in individual accounts) that an auditor would review and close.

**Small demo data set**: **38 of 38** found; other red flags 19 (17 explainable as above; the other 2 are statistical flags).

**Alternate formats (Set B)**: 21 of 39 tests performed on 5 alternate-format files, no errors.

**Prior-report follow-up** (5 earlier reports: two internal audit reports, a statutory auditor's report with CARO annexure, a cost audit report and an Excel Action Taken Report): 17 of 17 earlier points read from 5 reports; 0 of 3 clean CARO clauses picked up; 11 of 11 expected repeats linked; 0 false repeats. Small set: 17 of 17 earlier points read from 5 reports; 0 of 3 clean CARO clauses picked up; 11 of 11 expected repeats linked; 0 false repeats.

**Final build checks** (`test_final_checks.py`): 41 of 41 passed. They include: no network request during a complete run; the standards claims shown in the app and printed in the reports; prior reports, repeat observations, auditor's observations and notes in the reports; the reminder for blank milestone dates; the unsaved-work warning; and a saved session restoring everything.

| ID | Planted anomaly | Test | SIA ref. | Result in validation (full set) | Red flag no. (validation run) | Result (demo set) |
|---|---|---|---|---|---|---|
| A01 | Invoice splitting just below approval limit | A-SPL | SIA 280, SIA 230 | Found | A02.1 | Found |
| A02 | Duplicate vendor invoices (3 cases) | A-DUP | SIA 280, SIA 230 | Found | A01.1, A01.2, A01.3 | Found |
| A03 | Round-sum manual journals by one user | A-RND | SIA 280, SIA 230 | Found | A13.2 | Found |
| A04 | Postings on Sundays and national holidays | A-WKD | SIA 280, SIA 230 | Found | A14.1, A14.2, A14.3 | Found |
| A05 | Ghost vendor: vendor bank account and address same as an employee | A-VEN | SIA 280, SIA 230 | Found | A03.1 | Found |
| A06 | Two vendors share one bank account | A-VEN | SIA 280, SIA 230 | Found | A03.2 | Found |
| A07 | Undisclosed related-party vendor | A-RPT | SIA 280, SIA 160 | Found | A04.1 | Found |
| A08 | Round-tripping of funds | A-RTP | SIA 280 | Found | A10.1 | Found |
| A09 | Material invoices without GRN | A-GRN | SIA 280, SIA 230 | Found | A05.1, A05.2, A05.3 | Found |
| A10 | Benford's Law deviation in Repairs & Maintenance | A-BEN | SIA 280, SIA 230 | Found | A12.2 | Found |
| A11 | Negative stock: issue recorded before receipt | A-NEG | SIA 230 | Found | A08.1 | Found |
| A12 | Large stock write-off just before physical verification | A-WOF | SIA 280, SIA 230 | Found | A09.1 | Found |
| A13 | Near-duplicate vendor in the master | A-NDV | SIA 280, SIA 230 | Found | A06.1 | Found |
| A14 | Purchase at a rate far above the usual rate | A-PRC | SIA 280, SIA 230 | Found | A07.1 | Found |
| A15 | Same vendor paid twice | A-DPY | SIA 280, SIA 230 | Found | A11.1, A11.2 | Found |
| A16 | Cheque numbers missing from the series | A-GAP | SIA 280, SIA 230 | Found | A16.2 | Found |
| A17 | Sales invoice number missing from the series | A-GAP | SIA 280, SIA 230 | Found | A16.1 | Found |
| A18 | Journals with risky narrations | A-KEY | SIA 280 | Found | A17.2, A17.3, A17.4 | Found |
| A19 | Total typed in instead of a formula, understating expenses | A-TOT | SIA 280, SIA 230 | Found | A15.1 | Found |
| B01 | MIS revenue overstated vs books (unexplained Rs 32 lakh) | B-CHN | SIA 230 | Found | B01.2 | Found |
| B02 | Year-end cut-off: March sales reversed in April | B-CUT | SIA 280, SIA 230 | Found | B02.1 | Found |
| B03 | Post-closing manual entries back-dated to 31 March | B-PCE | SIA 280, SIA 230 | Found | B03.1, B03.2, B03.3 | Found |
| B04 | Vendor invoice booked in GL but missing from purchase register | B-REG | SIA 230 | Found | B04.1 | Found |
| B05 | Unexplained balance in suspense account at year end | B-SUS | SIA 230 | Found | B05.1 | Found |
| B06 | Creditor with old debit balance | B-SGN | SIA 230 | Found | B06.1 | Found |
| B07 | Debtor with old credit balance | B-SGN | SIA 230 | Found | B06.2 | Found |
| B08 | Stock ledger does not agree with trial balance | B-STK | SIA 230 | Found | B07.1 | Found |
| B09 | Bank debit not in books, disguised in BRS as bank charges | B-BRS | SIA 280, SIA 230 | Found | B08.2, B08.3 | Found |
| B10 | Stale cheque in BRS | B-BRS | SIA 230 | Found | B08.1 | Found |
| B11 | Balance confirmation differences and non-responders | B-CNF | SIA 230 | Found | B10.1, B10.2, B10.3 | Found |
| B12 | Fixed deposit in bank certificate not in books | B-CRT | SIA 230 | Found | B09.1 | Found |
| B13 | Invalid GSTINs in the vendor master | B-GST | SIA 160 | Found | B11.1, B11.2 | Found |
| B14 | Gratuity provision differs from the actuarial valuation; valuation misses employees | B-EXP | SIA 230, SIA 270 | Found | B14.1, B14.2 | Found |
| B15 | MSME suppliers paid after 45 days | B-MSM | SIA 160 | Found | B13.1, B13.2 | Found |
| B16 | Wrong GST type: CGST+SGST on an inter-state purchase and IGST on an intra-state purchase | B-GST | SIA 160 | Found | B11.3, B11.4 | Found |
| B17 | Input tax credit in the books not available in GSTR-2B | B-2B | SIA 160 | Found | B12.1, B12.2 | Found |
| C01 | Slow / non-moving inventory | C-SLO | SIA 230 | Found | C05.1 | Found |
| C02 | Physical verification shortage of 10% or more in Components | C-PV | SIA 230 | Found | C06.1 | Found |

Red flag no. A02.1 = Report A, test 2, red flag 1: AuditPrism's own reference, not a paragraph of a standard.
