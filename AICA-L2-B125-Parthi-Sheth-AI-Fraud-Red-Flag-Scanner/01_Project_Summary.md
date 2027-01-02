# Project Summary

**Objective:** test all payments for signs of fraud, and show whether separate warnings lead back to the same people.

**Users:** internal auditors, forensic teams, statutory auditors and finance heads.

## Approach

1. Load a payment ledger in Excel or CSV and, if available, a staff list.
2. Twelve fixed checks run on every readable payment.
3. Connect the Dots compares four steps for each vendor: who created it, who entered the payment, who approved it, and who owns the bank account paid.
4. The auditor reviews each flag, adds a note, or marks it as a false positive.
5. The results go into a PDF report and an Excel working.

## Results on the demo data

| Item | Result |
|---|---|
| Payments tested | 183, worth ₹1,32,60,405 |
| Red flags | 30, on 49 payments |
| Ordinary vendors with no flag | 6 of 25 |
| Strongest finding | One person holds all four steps for one vendor, across 6 payments worth ₹5,09,026 |

The demo was built to contain these patterns. Real ledgers will give more ordinary explanations and need the auditor's judgement.

## Risk score

- Up to 60 for the variety of checks that failed
- Up to 40 for the share of payment value under Critical or High flags
- Any Critical flag keeps the score at 25 or more

The weights are the author's judgement, not a statistical model. A long ledger does not score higher just because it is long.

## Limitations

- A red flag is a reason to look further. It is not proof of fraud.
- It sees only what is in the files. Cash and unrecorded transactions are not visible.
- Shared user IDs hide the real person, and leave cover can look unusual.
- An employee's relative's bank account will not match the staff list.
- GSTIN status comes from the file and must be checked on the GST portal.
- Credit notes are listed but not matched with payments.
- Equal monthly payments such as rent can appear as possible duplicates.
- Festival holidays that change date each year are not included.

## Future scope

Direct reading from accounting software, family and address matching, and the same four-step test for payroll and expense claims.
