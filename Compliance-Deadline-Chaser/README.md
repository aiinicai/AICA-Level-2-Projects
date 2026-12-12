# Compliance Deadline Chaser
### AI-assisted statutory deadline reminders for a CA practice, built with n8n, Google Sheets, Gemini and Gmail

**AICA Level 2 Capstone Project | Batch B96**
**Participant:** CA VINOD AGRAWAL (M. No. 401916)
**Firm:** VB Agrawal & Associates, Chartered Accountants

---

## Declaration

I, the undersigned participant of the AICA Level 2 Certificate Course, declare that this capstone project is my original work, prepared on the basis of the learning in the course. All client names, email addresses, phone numbers and GSTINs in the sample data are fictitious and used only for demonstration.

---

## 1. Introduction

A CA firm handles many recurring statutory deadlines for every client: GSTR-1, GSTR-3B, QRMP payments, GSTR-9, TDS deposits and returns, and advance tax instalments. Most delays are not caused by the filing itself but by **documents reaching the office late**. Staff spend a large part of each month calling and messaging clients for sales registers, purchase data and TDS details, and partners have no single view of what is pending.

This project automates that follow-up. An n8n workflow runs every morning, checks every client against a compliance calendar, and sends each client a reminder drafted by AI in the tone that fits the urgency. The partner gets a daily digest of everything overdue or due soon.

## 2. Problem Statement

- Reminders are manual and depend on individual staff, so they are inconsistent and sometimes missed.
- The same compliance applies differently to each client (monthly vs QRMP filers, TDS deductors, advance tax payers), which makes a single bulk message unsuitable.
- Late filing leads to late fees, interest and client dissatisfaction.
- Partners lack a daily, consolidated view of overdue and upcoming compliances across clients and staff.
- There is no audit trail showing that the client was reminded, and when.

## 3. Objectives

1. Identify every open compliance for every active client automatically each day.
2. Remind clients at fixed intervals (7, 3 and 1 day before, on the due date, and while overdue) with escalating urgency.
3. Use generative AI to write a personalised, professional reminder listing the exact documents needed.
4. Chase only clients whose documents are still pending; items already received or filed are not chased.
5. Escalate overdue items by copying the partner.
6. Send the partner a daily digest grouped into overdue, due today and upcoming.
7. Keep a complete log of every reminder sent.
8. Allow safe testing (test mode) and replay of any date (demo date) without disturbing real clients.

## 4. Technology Used

| Component | Tool | Role |
|---|---|---|
| Workflow automation | **n8n** (AICA L2 Module 9) | Scheduling, logic, integrations |
| Data store | **Google Sheets** | Client master, compliance calendar, status tracker, reminder log |
| AI model | **Google Gemini** via Google AI Studio API key (Module 3) | Drafting personalised reminder emails |
| Email | **Gmail** | Client reminders and partner digest |
| Logic | JavaScript (n8n Code nodes) | Due-date engine, email formatting, digest |

## 5. Methodology / Workflow Design

![Workflow](docs/workflow_diagram.png)

**Step 1: Trigger.** The workflow runs daily at 9:00 AM IST (Schedule Trigger). A manual trigger is included for demonstration.

**Step 2: Config.** One node holds all settings: Google Sheet URL, firm name, partner email, test mode, demo date and reminder rules.

**Step 3: Read data.** Three sheets are read from one Google Sheet:

| Sheet | Contents |
|---|---|
| `Clients` | Client, contact, email, GST scheme (Monthly / QRMP / Not Registered), GSTR-9 applicability, TDS deductor, advance tax, assigned staff, active flag |
| `Compliance_Calendar` | Compliance, applicability tag, period, due date, documents required |
| `Status_Tracker` | Status per client per compliance: Pending / Docs Received / Filed |

**Step 4: Rule engine (Find Due Items).** Each active client is matched with each compliance that applies to it (for example, GST_QRMP items only for QRMP filers). For each match the engine:

- skips the item if it is **Filed**;
- calculates days left from the run date;
- assigns a stage: *Friendly reminder* (4–7 days), *Reminder* (2–3), *Urgent* (1), *Due today* (0), *Overdue* (< 0);
- marks it for a client reminder only if the status is **Pending** and the day is a reminder day (7, 3, 1, 0; when overdue, on day 1 and then every 3 days for up to 30 days).

**Step 5: AI drafting.** For each item to be chased, Gemini receives the client, contact person, compliance, period, due date, stage and documents required, and writes a short email in the matching tone. The prompt forbids inventing amounts, rates or section numbers. If the AI call fails, a fixed template is used so no reminder is lost.

**Step 6: Send.** Gmail sends the reminder to the client, with the assigned staff member in CC and the partner in CC when overdue. In **test mode** every email goes to the tester's own address with a banner showing who would have received it.

**Step 7: Log.** Each email sent is appended to `Reminder_Log` with timestamp, stage, recipients, mode, whether AI or the template drafted it, and the Gmail message ID.

**Step 8: Partner digest.** One email summarises all open items, including those with documents already received (so staff file them on time), grouped as overdue, due today and upcoming.

## 6. How to Run

1. **Google Sheet.** Upload `sample-data/Compliance_Tracker.xlsx` to Google Drive and open it with Google Sheets (File > Save as Google Sheets). Copy its URL.
2. **Import workflow.** In n8n: *Workflows > Import from File* > `workflow/Compliance_Deadline_Chaser.json`.
3. **Credentials.** Connect:
   - Google Sheets OAuth2 (the three read nodes and *Append to Reminder_Log*),
   - Gmail OAuth2 (both Gmail nodes),
   - Google Gemini (PaLM) API with a free key from Google AI Studio (*Google Gemini Model* node). Choose any current Flash model from the list if the default is not shown.
4. **Config node.** Paste the sheet URL, set `partner_email` and `test_email` to your own address, keep `test_mode = true`.
5. **Demo date (optional).** Set `demo_date` to `2026-12-13` to reproduce the demo: one overdue TDS item, several GSTR-3B reminders at 7 days and advance tax at 2 days. Leave blank to use today's date.
6. Click **Execute workflow**. Check your inbox for the reminders and digest, and the `Reminder_Log` sheet for new rows.
7. To go live: set `test_mode = false`, replace the sample data with real clients, and **activate** the workflow.

**Maintaining the calendar:** due dates in `Compliance_Calendar` are editable data, not code. Update them when CBIC/CBDT notify extensions, and add new rows for future periods. Mark items **Filed** in `Status_Tracker` as returns are filed.

## 7. Sample Output (demo date 13-Dec-2026)

| Days | Client | Compliance | Status | Client chased? |
|---|---|---|---|---|
| 6 late | Green Valley Infrastructure | TDS deposit, Nov 2026 | Pending | Yes, overdue, partner in CC |
| 2 late | Om Shanti Iron & Steel | GSTR-1, Nov 2026 | Pending | No (overdue cycle: day 1, then every 3 days) |
| 2 late | Sai Kripa Developers LLP | GSTR-1, Nov 2026 | Docs Received | No (shown to partner only) |
| 2 | 7 clients | Advance tax, 3rd instalment | Pending / Docs Received | No (2 is not a reminder day) |
| 7 | 4 clients | GSTR-3B, Nov 2026 | Pending | Yes, friendly reminder |
| 7 | Chhattisgarh Alloys Pvt Ltd | GSTR-3B, Nov 2026 | Docs Received | No |

Result: **5 client reminders** sent and **1 partner digest** listing 15 open items.

## 8. Expected Outcomes and Benefits

- **Time saved:** staff no longer spend hours each month calling clients for routine documents.
- **Fewer late filings:** every client is reminded on schedule, so fewer late fees and less interest.
- **Personal touch at scale:** AI writes each message for the specific client, compliance and urgency.
- **Partner visibility:** a single morning email shows the firm's compliance position.
- **Audit trail:** the reminder log is evidence that the client was informed, which is useful in fee and liability discussions.
- **Low cost:** n8n (self-hosted or cloud), Google Sheets, Gmail and Gemini's free tier.

## 9. Data Privacy and Responsible AI

- Only the minimum data (client name, contact person, compliance, due date, document list) is sent to the AI model; no PAN, GSTIN, financial figures or bank data.
- Test mode prevents accidental emails to clients during setup.
- The AI is instructed not to state penalty amounts or legal sections, which avoids incorrect advice. Statutory content stays in the sheet, maintained by the firm.
- A human remains in control: the calendar, statuses and go-live switch are managed by the firm.

## 10. Limitations and Future Scope

- WhatsApp reminders through the WhatsApp Business Cloud API, since many clients respond faster there.
- Read GST return filing status from GSTN data (via GSP/ASP) to mark items **Filed** automatically.
- Let clients upload documents through a form that updates the status to **Docs Received**.
- Add income tax return, ROC and PF/ESI deadlines.
- Add an AI agent that answers client replies ("I'll send it tomorrow") and updates the tracker.

## 11. Conclusion

The Compliance Deadline Chaser shows how a CA firm can combine no-code workflow automation with generative AI to solve a daily practice problem. Deterministic rules decide *who* to remind and *when*; AI decides *how* to say it. The result is consistent, timely and personal client communication, a clear daily view for the partner, and a documented trail, built entirely with tools covered in the AICA Level 2 course.

---

### Repository contents

```
Compliance-Deadline-Chaser/
├── README.md                         this report
├── workflow/
│   └── Compliance_Deadline_Chaser.json   n8n workflow (import this)
├── sample-data/
│   ├── Compliance_Tracker.xlsx       Google Sheet template with dummy data (4 tabs)
│   ├── Clients.csv
│   ├── Compliance_Calendar.csv
│   ├── Status_Tracker.csv
│   └── Reminder_Log.csv
└── docs/
    ├── workflow_diagram.png
    ├── sample_partner_digest.html          actual digest output for demo date 13-Dec-2026
    └── sample_reminder_email_template.html reminder in fallback-template form (AI drafts vary per run)
```
