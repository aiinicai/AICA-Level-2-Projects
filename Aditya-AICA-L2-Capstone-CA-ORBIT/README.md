# CA ORBIT: AI-Powered CA Practice & Compliance Platform

**AICA Level 2 Capstone Project** · Author: **CA Aditya**

CA ORBIT is a working web application for running a Chartered Accountant firm. It keeps clients, statutory deadlines, the compliance work pipeline, tasks, documents, fees and invoice follow-ups in one place. It uses AI where AI genuinely helps: classifying uploaded documents, explaining why work items need priority, and writing review notes on GST and ITR filing status. Every AI output is labelled as AI-generated and marked for CA review.

> All data in this project is fictional demo data. There are no real PANs, GSTINs, CINs or client details.

---

## 1. The problem

A typical CA practice tracks dozens of clients across GST, Income Tax, TDS, ROC, tax audit and statutory audit work. In most small and mid-sized firms this lives in Excel sheets, WhatsApp messages and the partner's memory. That causes:

- **Missed or late filings**, because due dates are tracked by hand and nobody sees the whole picture.
- **No visibility of work status**: is the data received? Is it with staff? Is it waiting for partner review?
- **Fees leakage**: work is completed but not billed, invoices are raised but never followed up.
- **Scattered documents** and no record of who did what.

## 2. The solution

CA ORBIT gives the firm one dashboard and a structured workflow:

| Area | What it does |
|---|---|
| **Dashboard** | Live KPIs (compliance due, overdue, fees outstanding, invoices raised), compliance health, pipeline counts and an **AI-explained priority list** |
| **Clients** | Add, edit and delete clients with entity type, PAN, GSTIN, TAN, CIN, mobile, email and relationship manager. Global search by name, PAN, GSTIN or TAN |
| **Compliance pipeline** | Kanban board with 6 stages: Data Required → Data Received → AI Processing → Staff Review → Partner Review → Completed. Covers GSTR-1, GSTR-3B, Income Tax, TDS, ROC, Tax Audit and Statutory Audit |
| **Statutory due dates** | Calculated by rules, not typed in: GSTR-1 on the 11th, GSTR-3B on the 20th, TDS quarterly, ITR 31 July / 31 October, Tax Audit 30 September, ROC AOC-4 / MGT-7 |
| **Calendar** | Deadlines grouped as today / next 3 / 7 / 30 days, with overdue items in red |
| **GST Filing Review** | Records filed status, filing date and ARN for every GSTR-1 / GSTR-3B. Shows Filed on time / Filed late / Overdue / Not yet due, with an **AI review note** |
| **ITR Filing Review** | Filed / Not filed tracker for every Income Tax item, with an **AI review note** when an item is filed or overdue |
| **Documents** | Upload client documents. **AI classifies** text documents automatically. Files are downloadable only by logged-in users of the same firm |
| **Fees** | Fee entries per client. Tick "received" and the outstanding amount reduces. When a compliance item is marked Completed, the Add Fee form opens straight away so billing is not forgotten |
| **Invoices & reminders** | Invoice Raised (Yes/No + date) per client, plus a reminder log (Mail / Post / Msg) with dates in DD/MM/YYYY |
| **Team & roles** | Partner, Manager, Senior, Staff and Client roles with permission checks on every action. Invite, edit and deactivate team members |
| **Audit trail** | Every change and every AI call is logged |

## 3. How AI is used, and how it is controlled

The design rule is: **rules compute the facts, AI only explains them.** The AI never decides a due date, a status or whether a filing is compliant.

| AI feature | What the AI does | What the AI does NOT do |
|---|---|---|
| Document classification | Reads an uploaded text document and suggests its type | Does not change any compliance status |
| Priority explanations | Writes a short plain-English reason why an item is urgent | The ranking itself is computed by rules |
| GST Filing Review | Comments on timeliness and ARN quality for a recorded filing | Does not judge whether the return was correct |
| ITR Filing Review | Flags overdue-and-unfiled risk, or confirms nothing is pending | Never claims on-time or late (no filing date is recorded) |

**Safeguards built in:**
- Every AI result is shown in an **"AI Generated · CA Review Required"** card, so it is never mistaken for a final professional opinion.
- Every AI call is recorded in an `AIInteraction` log for governance and review.
- **Fail-safe:** if no AI key is configured or the AI call fails, the app falls back to rule-based text and keeps working.
- AI calls use Anthropic's Claude API with a forced structured output (tool use), so responses always come back in a fixed format.

## 4. Technology

- **Next.js 16** (React 19, TypeScript, App Router), **Tailwind CSS 4**
- **PostgreSQL 17** with **Prisma 7** ORM
- **Anthropic Claude API** for the AI layer (`src/lib/ai/`)
- Secure login with signed session cookies, bcrypt-hashed passwords, role-based access control and multi-firm data isolation (every record belongs to a firm)

## 5. How to run it (Windows)

**You need:** [Node.js LTS](https://nodejs.org) and [PostgreSQL](https://www.postgresql.org/download/) installed.

1. In PostgreSQL, create an empty database called `ca_orbit`.
2. Copy `.env.example` to `.env.local` and put in your PostgreSQL password. Adding an `ANTHROPIC_API_KEY` is optional: without it, the AI features show rule-based fallback text.
3. Double-click **`setup-first-time.bat`**. It installs packages, creates the tables and loads the demo data.
4. Double-click **`start-ca-orbit.bat`**. The app opens at `http://localhost:3000`.

Or from a terminal:

```
npm install
npx prisma generate
npx prisma migrate deploy
npx tsx prisma/seed.ts
npm run dev
```

In development mode you are signed in automatically as the demo Partner. To try other roles, go to `/login`:

| Email | Password | Role |
|---|---|---|
| partner@orbitdemo.test | Demo@1234 | Partner |
| manager@orbitdemo.test | Demo@1234 | Manager |
| senior@orbitdemo.test | Demo@1234 | Senior |
| staff1@orbitdemo.test | Demo@1234 | Staff |
| staff2@orbitdemo.test | Demo@1234 | Staff |

The demo firm is "Orbit & Associates (Demo Firm)", with fictional clients, compliance items across all types and stages, tasks, fees and filing records.

## 6. Project structure

```
Aditya-AICA-L2-Capstone-CA-ORBIT/
  README.md               this file
  .env.example            settings template (copy to .env.local)
  setup-first-time.bat    one-click install + database + demo data
  start-ca-orbit.bat      one-click start
  prisma/
    schema.prisma         database design (Firm, User, Client, ComplianceItem, Task,
                          Document, Fee, FeeReminder, AIInteraction, AuditLog ...)
    migrations/           database migrations
    seed.ts               fictional demo data
  src/
    app/(dashboard)/      pages: dashboard, clients, compliance, calendar, tasks,
                          documents, gst-review, itr-review, fees, invoices, settings
    app/actions/          server-side actions (all permission-checked and audit-logged)
    app/api/              document upload/download, search
    components/           user-interface components
    lib/ai/               AI layer (provider interface + Claude implementation)
    lib/complianceRules.ts  statutory due-date rules
    lib/rbac.ts           role permissions
```

## 7. Limitations and roadmap

- Runs locally. It has not been deployed to a public server.
- GST Filing Review tracks filing status and ARN. It does not yet read or reconcile GSTR return data.
- Due-date rules follow the standard statutory calendar. One-off government extensions must be updated manually.
- Shown as "Soon" in the menu and not yet built: Notice Analyzer, Document Analyzer, Team work allocation, Billing module, Knowledge Centre, Reports.
- AI output is advisory only and always needs review by a Chartered Accountant.

## 8. Disclaimer

This is an educational capstone project. It does not give professional, tax or legal advice. All demo data is fictional.
