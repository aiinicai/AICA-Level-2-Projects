# Paridhi: Scope and Fee Guard for Statutory Audit

**ICAI AICA Level 2 Capstone Project**
**Submitted by:** CA Ramasubramaniam Srinivasan
**Batch:** 124, Chengalpattu Branch

## The problem

An audit fee is agreed on the basis of a defined scope and stated assumptions. During fieldwork the work often grows: an extra trial balance revision, a new warehouse to visit, an additional certificate. Much of this is noticed late or never billed. Some requests also move into services that an auditor is not permitted to provide under Section 144 of the Companies Act, 2013.

## What Paridhi does

Paridhi checks each timesheet entry against the clauses of the signed engagement letter and places it in one of five outcomes.

| Outcome | Meaning |
|---|---|
| In scope | Covered by the engagement letter |
| Assumption broken | A condition behind the fee was not met |
| Out of scope, permitted | Allowed work that needs a separate addendum and fee |
| Not permitted | Barred non-audit service under Section 144 |
| Unclear | Needs partner judgement or more information |

Each flag shows the clause it relies on, quoted from the engagement letter, so the reviewer can verify it. Paridhi suggests; the partner decides.

## Main features

- **Week overview:** logged hours, unbilled or at-risk value, pending reviews, gross margin and budget burn.
- **Attendance reconciliation:** compares timesheet hours with attendance records (Monday to Saturday).
- **Import:** upload staff rates, engagements, engagement letters, timesheets and attendance. Duplicate timesheet rows are excluded automatically.
- **Review queue:** approve, seek information, escalate or reclassify each entry, with reviewer notes.
- **Letter drafting:** client scope amendment (with optional 18% GST), staff Section 144 stop-work letter, and request for more details.
- **Engagements:** fees, cost, gross margin and effective hourly rate for each client, with the engagement letter.
- **Partner report:** filter by partner and financial year, then print or copy a weekly partner brief.

Gross margin = (Fees - Cost) / Fees

## Demo results (sample data, week of 16 to 21 March 2026)

| Measure | Value |
|---|---|
| Engagements / timesheet entries | 6 / 28 |
| Hours logged this week | 144.5 |
| Unbilled or at-risk value | Rs 2.48 lakh |
| Of which recoverable through addenda | Rs 1.97 lakh |
| Barred non-audit work flagged | Rs 25,700 |
| Gross margin across the portfolio | 45.1% |

These figures come from synthetic data and illustrate the tool. They are not measured business results.

## How to use

1. Open the app. The demo portfolio loads by default.
2. Go to **Import**. Load the demo files, or upload your own files in the same format.
3. Click **Run Paridhi**, review the classification, then click **Commit to dashboard**.
4. Open **Review queue** to act on each flag and draft letters.
5. Open **Partner report** for the weekly summary.
6. Click **Reset demo data** to start again.

## Run it on your computer

You need Node.js installed.

```
npm install
npm run dev
```

Then open the address shown in the terminal.

## Built with

Google AI Studio (Gemini), as a browser-based web application.

## Data and confidentiality

All firms, clients, staff, engagement letters and figures are fictitious and created only for demonstration. No real client data is included. Do not upload confidential client information without your firm's approval.

## Current limitations

- Engagement letters are uploaded as text or Markdown files. Scanned PDF and Word letters are not yet supported.
- Scope drift that is heavily paraphrased may be missed.
- Data is imported through files. There is no live link to practice or attendance software.
- Outcomes and draft letters need professional review before use.

## Planned next

- Reading signed PDF and Word engagement letters.
- Daily sync with accounting, HR and biometric systems.
