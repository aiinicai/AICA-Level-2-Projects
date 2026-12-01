# Answer key: what was planted in the demo data

Everything is fictional: *Northgate Manufacturing & Trading Ltd*, calendar 2025, USD. The workbook has 24 sheets: 62 employees, 40 vendors, 149 payments, 136 POs, 162 sales orders, 44 stock adjustments, 154 expense claims, 28 system accounts, 1,645 access-log events, 43 data-access records, 9 incidents, 14 data-subject requests, 7 retention datasets.

**Honest scope.** This shows the logic works on data built to contain these patterns. It is **not** an accuracy rate on real books. `python tests_answer_key.py` re-checks everything below (24 checks).

## The connected case: CASE-01 · USD 88,400 · six risks (R01, R02, R03, R07, R08, R11)

| Piece | Detail | Found in cycle |
|---|---|---|
| Six POs just below the USD 10,000 limit | Buyer Marcus Hale (E-044) to Apex Industrial Components (V-031), 22 Jul to 1 Aug: 9,400 · 9,650 · 9,200 · 9,800 · 9,600 · 9,750 = **57,400** (PO-25-0080 to 0091) | 1 (B2) |
| Bank change without call-back | CH-009, 12 Aug, V-031, made by IT administrator Ian Calloway (E-006, a non-Finance user), approved by Dana Whitlock (E-002) | 1 (B1, S1) |
| Payments right after the change | Six payments 13 to 19 Aug (PAY-25-0085 to 0093) to the new account ACC-773162 | 1 (S2) |
| Employees sharing one account | Marcus Hale and Leona Voss (E-052) are both paid into ACC-773162 | 1 (B4) |
| No attendance, still paid | Leona Voss: zero badge days Mar to Dec, no leave, **31,000** paid | 1 (S3), confirmed 2 (D4) |
| Calloway holds conflicting rights | system_admin + vendor_maintain | 1 (B6) |
| **Cyber evidence** | Calloway's privileged account **has no MFA** | 1 (B10) |
| **Cyber evidence** | The same account logged in from a never-used location ("Overseas B") at 02:14 on 12 Aug, the night of the bank change | 1 (S7) |
| **Approver on leave** | Whitlock approved the six POs while Procurement Manager Owen Pryce was on leave (21 Jul to 1 Aug) | **2 (D3)** |
| **Approver on leave** | Whitlock approved the bank change while Finance Manager Elena Marsh was on leave (11 to 22 Aug); no written delegation, no call-back | **2 (D1)** |
| **Vendor's new account is an employee's** | ACC-773162 is Marcus Hale's (and Leona Voss's) salary account | **2 (D2)** |

Exposure = 57,400 (POs/payments, counted once) + 31,000 (ghost salary) = **88,400**.

## Other cases

| Case | Planted item | USD |
|---|---|---|
| Delta Retail Group | Four credit-limit overrides at quarter-ends (SO-0096, 0097, 0121, 0122: 22,400 · 18,800 · 24,100 · 16,900), each fully reversed by a credit note within 10 days (CN-0008 to 0011) | 82,200 |
| Night write-offs | Five write-offs by Noel Prescott (can also receive and issue goods), 11 to 14 Oct, 22:40 to 01:15, before the 15 Oct count (ADJ-034 to 038) | 38,600 |
| Duplicate payment | Cobalt Chemicals paid 6,200 twice, 8 days apart, same PO (PAY-25-0014 and 0017) | 6,200 |
| Control observation | Summit Fasteners bank change CH-002 without call-back | 0 |

## Decoys and near misses (must NOT stay flagged, or must not be flagged)

| Item | Why it looks bad | Why it is fine | Handled |
|---|---|---|---|
| Harbor Packaging (V-017), USD 18,500 | Bank change on 10 Jun during the Finance Manager's leave; payments within 3 days | Written delegation DL-01 to Whitlock; call-back verified | Flagged in cycle 1 (S2); **cleared in cycle 2 by D1** with the reason |
| Hanna Reiss (E-061), USD 16,800 | Zero attendance Apr to Sep, still paid | Approved long-term sick leave LV-004 covers 100% | Flagged in cycle 1 (S3); **cleared in cycle 2 by D4** |
| Theo Garrow (E-009) | Holds vendor_maintain + approve_payment | Documented compensating control CC-14 | **Cleared at the baseline test (B6)** |
| One PO of 9,850 to Pioneer Metals | Just below the limit | A single PO is not a burst | Not flagged |
| Orion Wholesale | Credit-limit override | Only a 1,200 credit note afterwards | Not flagged |
| Fire safety certificate | Expires 20 Mar 2026 | 79 days away, outside the 60-day window | Not flagged; R10 is clean and cools |
| Paul Eskew's 3 large write-offs (18,700) | Above USD 5,000 | Posted by day, by a user with no goods rights | Observation only (not a case) |

## Cybersecurity and data protection (R11, R12)

| Case | Planted item | Found in cycle |
|---|---|---|
| **Contractor VPN account** (vpn.contractor1): 18,400 personal records | No MFA (B10). 14 failed logins 03:10 to 03:23 on 27 Sep, then a success at 03:24 from a new location (B11). At 03:41 it exported **18,400 customer records** with no ticket (B12), although the account is outside the data's business owners (S8). Incident INC-09 was **detected 12 days later** (D9) and notified to the regulator **171 hours** after detection against a 72-hour limit (B15). The export followed an anomalous login (D8) | 1 (B10, B11, B12, S8, B15), 2 (D8, D9) |
| **Login on leave** (Dee Yardley's account): 2,100 records | Dee Yardley was on leave 20 to 31 Oct. Her account logged in to the CRM at 01:50 on 23 Oct from a new location (D7) and exported **2,100 records** at 01:58 with no ticket (B12, D8) | 1 (B12), 2 (D7, D8) |
| **Leavers' accounts** | Two accounts of people who have left are still active (Nadia Alder, left 31 Jul; Mira Fontaine, left 15 Sep) (S6). Nadia Alder's account was used on 14 Oct at 22:30, after she left (D6) | 1 (S6), 2 (D6) |
| **Over-retention** | Former employee HR files (310 records past 7 years) and unsuccessful job applicants (540 records past 1 year) (B14): 850 records | 1 |
| **Data-subject requests** | DSR-09 (41 days), DSR-12 (38 days) and DSR-14 (still open, overdue) missed the 30-day deadline (B13) | 1 |

Personal records involved across cases: 18,400 + 2,100 + 850 = **21,350**.

### Cyber and data-protection decoys and near misses

| Item | Why it looks bad | Why it is fine | Handled |
|---|---|---|---|
| svc.backup service account | Privileged, no MFA | Documented exception EX-07 (IP-restricted, vaulted credential) | Cleared at B10 |
| DSR-10 | Answered 44 days after receipt | Documented extension under policy | Cleared at B13 |
| Records under litigation hold (1,200) | Past retention | Legal hold LH-2025-03 | Cleared at B14 |
| Eli Zeller's ERP login on 8 Oct | He was on leave | Daytime, from his usual place, and not a sensitive export | Not flagged (D7 flags only Dee Yardley) |
| INC-05 misdirected payslip | Personal data breach | Notified after 70 hours, inside the 72-hour limit | Not flagged |
| Marketing export of 5,200 records | Bulk export | Approved ticket CHG-2231 | Not flagged |
| Small CRM exports under 1,000 records without a ticket | No ticket | Below the bulk threshold | Not flagged |
| Piers Fairley (left 31 Oct) | Leaver | His account is already disabled | Not flagged |

## Test types

* **Control signals (11):** B1, B10, B13, B14, B15, B6, B7, B9, S1, S6, S8.
* **Forensic indicators (21):** B2, B3, B4, B5, B8, S2, S3, S4, S5, D1, D2, D3, D4, D5, B11, S7, D6, D7, B12, D8, D9.
* In cycle 1 the flagged findings are 13 control signals and 18 forensic indicators; in cycle 2, 13 and 25. CASE-01 (the fraud case) has 4 control signals and 5 forensic indicators in cycle 1: the **control gap with evidence of misuse** tag. The Harbor Packaging decoy is *forensic indicators only* and is cleared in cycle 2.

## Expected loop

| | Cycle 1 | Cycle 2 |
|---|---|---|
| Tests that ran | 24 of 32 (deep tests held back; D5 ran because R04 starts High) | 32 of 32 |
| Cases / money exposure / personal records | 12 / USD 250,700 / 21,350 | 10 / USD 215,400 / 21,350 |
| Register proposals | Raise R01 12→16, R02 12→16, R03 8→16, R04 16→20, R05 9→15, R07 12→16, R08 10→20, **R11 12→16, R12 10→20**; cool R10 9→6; R06 no change (below thresholds); R09 not covered | Raise R01, R02, R03, R11, R12 to 20 on the new deep evidence; all others "already reflected" |
| Audit programme | A04, A08, A12 to Q1; A01, A02, A03, A05, A07, A11 to Q2; A06, A10 pushed to Q4; four special reviews added | Follows the new ratings |

## Moments to land on camera

1. **The register sets the depth**: 24 of 32 tests run; the deep, leave-based tests are held back.
2. **Proposals with reasons**: a risk moves on the heat map with an arrow, and the approver is recorded.
3. **Cycle 2**: the same case grows, the leave bars appear on the timeline, and two false alarms disappear with their reasons.
4. **Cyber meets fraud**: the admin account with no MFA, used from a new place at 02:14, sits inside the fraud case; and a contractor's 3 a.m. login burst ends in 18,400 records leaving.
