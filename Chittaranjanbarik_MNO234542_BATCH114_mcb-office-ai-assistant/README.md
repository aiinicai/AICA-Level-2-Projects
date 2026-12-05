# MCB Office AI Assistant

**Connecting an AI assistant (Claude) to a Chartered Accountant firm's practice management software, safely.**

Capstone project – AICA Level 2 (ICAI)

---

## 1. The problem

A CA firm runs its practice on office software: client master, documents, tasks, compliance due dates, fee bills and collections. Answering everyday questions takes many clicks and screens:

- "Send me Sharma's ITR acknowledgement for AY 2026-27."
- "Which clients owe fees for more than 90 days?"
- "What GST returns are due this week, and who is handling them?"
- "Raise the tax audit fee bill for client X and email it."
- "Remind client Y to send November GST documents."

General AI chat tools cannot help with these because they cannot see the firm's own data. Copying client data into a chat window manually is slow and unsafe.

## 2. The solution

An extension module for **MCB Office** (the firm's Flask/SQLite practice management web app) that exposes the office data to Claude through the open **Model Context Protocol (MCP)**. The Partner adds MCB Office as a *custom connector* in Claude, signs in once, and can then ask in plain English (or Odia / Hindi).

```mermaid
flowchart LR
    P[Partner asks in Claude] --> C[Claude AI]
    C -- MCP over HTTPS, OAuth sign-in --> M[MCB Office connector /mcp]
    M --> R{Partner settings}
    R -- read --> D[(Clients, documents, tasks, compliance, bills, receipts)]
    R -- write, only if switched on --> W[Create bill / record receipt / create task / send email]
    W --> PV[Preview shown to user]
    PV -- user says yes --> S[Saved / sent + Audit log]
```

## 3. What Claude can do through the connector

| Area | Tools | Example question |
|---|---|---|
| Documents | `find_clients`, `list_documents`, `get_document` | "Open the FY 2025-26 Form 16 of Ramesh" – reads PDF / Excel / Word text, scanned pages as images, gives a 15-minute download link |
| Client master | `client_profile` | "Contact details of ABC Traders" |
| Fees | `list_bills`, `outstanding` | "Clients with fees due over 90 days" – with ageing 0-30 / 31-60 / 61-90 / 90+ |
| Work | `list_tasks`, `list_compliance`, `list_users` | "Overdue tasks of Rina", "GST returns due in 7 days" |
| Any report | `list_tables`, `query_mcb` | "Month-wise fees billed this year" – read-only SQL |
| Billing | `create_bill`, `send_invoice_email` | Creates a GST / non-GST tax invoice using the firm's own number series; CGST+SGST or IGST chosen from the client's GSTIN |
| Collection | `record_receipt`, `send_payment_reminder` | Records fee receipts (adjusted against oldest bills first); emails a reminder listing pending bills and bank details |
| Communication | `send_client_email` | "Ask client X to send November GST documents" |
| Tasks | `create_task`, `update_task` | Assigns a job to staff with due date; staff get the usual MCB notification |

## 4. Safety and professional responsibility

Client data is confidential (Code of Ethics, DPDP Act 2023). The design follows "least access, human in control":

1. **Partner-only access** – only an active Partner can connect Claude (OAuth 2.1 with PKCE, or a revocable key). Keys are stored only as SHA-256 hashes.
2. **Switches** – reading office data, running reports, making changes and sending emails are four separate switches. Changes and emails are **off by default**.
3. **Preview before action** – every bill, receipt, email and task is first returned as a *preview*. It is saved / sent only when called again with `confirm=true` after the user agrees. Repeats within 15 minutes are ignored (no duplicate bills or emails).
4. **Nothing can be deleted** through the AI.
5. **Protected data never leaves** – password, key, client-vault, OTP and chat tables are refused even in read-only SQL (SQLite authorizer); SQL runs on a read-only connection with a 10-second limit.
6. **Blocked clients and document categories** chosen by the Partner are invisible to the AI everywhere (also inside SQL, through filtered views).
7. **Full audit trail** – every search, open, preview and action is written to the connector access log and the firm's Audit Log ("by Claude connector").
8. **Same business rules as the screens** – bills use the app's own invoice and numbering functions; receipts cannot exceed the balance; future-dated receipts are refused.

## 5. Technology

- Python 3, Flask, SQLite (MCB Office)
- Model Context Protocol – Streamable HTTP, JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`)
- OAuth 2.1 authorization server with Dynamic Client Registration and PKCE (S256)
- pypdf (PDF text), openpyxl (Excel), Pillow (images), itsdangerous (expiring download links)
- Deployed on a Linux cloud server behind HTTPS (gunicorn + systemd)

## 6. Files

```
src/mcb_claude_connector.py      the connector (one Flask extension module)
installer/install_claude_connector.py   adds the module to MCB Office (with backup)
installer/INSTALL_CLAUDE_CONNECTOR.sh   one-command install + service restart + self-check
docs/USER_GUIDE.md               how the Partner connects and uses it
```

## 7. How to install (on an MCB Office server)

```bash
sudo bash installer/INSTALL_CLAUDE_CONNECTOR.sh /opt/mcb_office
```

Then in MCB: **Claude Connector** page → tick the permissions → Save.
In Claude: **Settings → Connectors → Add custom connector** → URL `https://<your-office-domain>/mcp` → Connect → sign in as Partner → Allow.

## 8. Results

- Document retrieval: from about 2 minutes of searching to one sentence.
- Outstanding follow-up: client-wise ageing and reminder emails in a single conversation.
- Fewer errors: bills and receipts use the same validation as the screens, with a preview first.
- Partner stays in control: every action is visible, approved and logged.

## 9. Limitations and next steps

- Works only for the firm's own MCB Office installation.
- Emails use one firm mailbox; attachments other than invoice PDF are not yet supported.
- Planned: WhatsApp reminders, GST portal status checks, and an automatic monthly "documents pending" reminder.

---

*Note: all screenshots and the demo use dummy client data. No real client information is included in this repository.*
