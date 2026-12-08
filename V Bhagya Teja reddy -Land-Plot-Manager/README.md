# Land & Plot Manager

**AICA Level 2 – Capstone Project**
**Author:** CA BHAGYA TEJA REDDY

A web dashboard for land plotting ventures run by several partners. You buy a piece of land, convert it into plots and sell the plots. The dashboard keeps track of land cost, plot inventory, sales, buyer receipts, expenses, documents, each partner's share and the settlement between partners, all in one place. It also raises Indian tax-compliance alerts.

It is built entirely on **Google Apps Script + Google Sheets + Google Drive**, so there's no hosting cost and no server to maintain. The data stays in the owner's own Google account.

> 🎥 **Video demo and explanation:** https://www.youtube.com/watch?v=PzCpdzYRv5k
>
> 👀 **Quick look without setting anything up:** download `index.html` and open it in Chrome. It runs in **demo mode** with sample data. Add `#viewer` to the end of the address to see the read-only screen.

---

## 1. The problem

Land plotting ventures among partners are usually tracked in scattered Excel sheets, WhatsApp messages and paper files. This causes several problems:

- Each land has a **different partner share ratio** (e.g. 60:40 in one land, 40:35:25 in another), so working out who has paid what and who owes whom by hand is error-prone.
- Money is paid and received by **different partners** from personal and joint bank accounts.
- It's hard to answer simple questions like *how many plots are still unsold, how much is outstanding from buyers, or what profit is recognised this financial year*.
- **Tax compliance** is easy to miss: TDS on sale of immovable property, cash-receipt limits, and stamp duty value higher than the sale consideration.
- Partners want to **see** the numbers, but only one person should be able to **change** them.

## 2. The solution

A single-page dashboard served as a Google Apps Script web app:

| Area | What it does |
|---|---|
| **Dashboard** | KPIs (cost, plots, sales value, collected, outstanding, profit), land-wise position, charts, partner position, compliance alerts |
| **Lands** | Land details (survey no., khata, extent, unit conversion), partner share % per land with a check that shares total exactly 100% |
| **Plots** | Single or bulk plot creation; status moves automatically through Available → Booked → Registered; colour-coded plot map |
| **Sales** | Buyer details, consideration vs stamp duty value (SDV), expected vs deducted TDS, booking/registration stage |
| **Receipts** | Buyer receipts by bank account and partner; views by plot, FY, month, bank, mode, partner and land |
| **Expenses** | Land-cost (inventory) vs selling/admin categories, who paid, which account |
| **Partners & Settlement** | Each partner's paid / received / entitled amounts per land, and an automatic "who pays whom" settlement |
| **Documents** | Uploads to Google Drive into an organised folder tree (Land → Purchase & Title / Plot / Sale / Expense bills / Approvals / Others) |
| **Reports (FY)** | Profit on plots registered in the FY, partner-wise split, TDS table for AIS/26AS matching, bank-wise flow, closing stock at cost; print/PDF and CSV export |
| **Activity log** | Audit trail of every add, change and delete, with user, time and old → new values |
| **Settings** | Partners (any number), bank accounts, TDS/cash/SDV thresholds, profit-recognition basis, users and access |

### Access control
- **Admin:** full control, including settings and users (the owner is always Admin)
- **Editor:** add / edit / delete entries and upload documents
- **Viewer:** read-only (partners can see everything but cannot change anything)
- Anyone not on the list sees a "No access" page.

Saving the user list also shares the database Sheet and Drive folder with each person at the matching level, so **Google itself blocks viewers from writing**, not just the screen.

### Built-in compliance alerts (India)
- **TDS on transfer of immovable property:** 1% of the higher of consideration or SDV where either is ₹50 lakh or more. Section 194-IA of the Income-tax Act, 1961 applies to payments up to 31-03-2026; from 01-04-2026, the corresponding provision of the Income-tax Act, 2025 applies (s.393(1), Table Sl. 3(i)).
- **Cash receipts of ₹20,000 or more** towards immovable property (s.269SS / 269ST and the corresponding provisions).
- **SDV higher than consideration** beyond the 10% tolerance (s.43CA / s.50C, deemed consideration).
- Missing buyer PAN, balance outstanding after registration, missing sale deed / title documents.

Thresholds and rates can be changed in **Settings**. The alerts are reminders to review; they are not a substitute for professional judgement.

## 3. Tech stack and architecture

```
 Browser (index.html – HTML/CSS/JavaScript, charts in pure SVG)
        │  google.script.run  →  api(JSON)
        ▼
 Google Apps Script (Code.gs) – role check, validation, lock, audit log
        │                              │
        ▼                              ▼
 Google Sheet (database:          Google Drive folder
 one tab per table + Log)         (uploaded documents)
```

- **Frontend:** a single `index.html` with no external libraries. Charts are hand-drawn SVG/CSS.
- **Backend:** `Code.gs` with one `api()` entry point, role-based permissions, `LockService` against simultaneous edits, and field validation.
- **Storage:** Google Sheets (one tab per table) and Google Drive (documents).
- **Deployment:** Apps Script web app with *Execute as: User accessing the web app* and *Who has access: Anyone with Google account*.

## 4. Files

| File | Purpose |
|---|---|
| `Code.gs` | Apps Script backend |
| `index.html` | Dashboard (the Apps Script HTML file must be named `index`) |
| `appsscript.json` | Reference project manifest (time zone, runtime, web-app settings) |
| `SETUP.md` | Step-by-step installation guide |

## 5. Setup (short version)

1. Create a new Apps Script project with a dedicated Gmail account.
2. Paste `Code.gs`, and add an HTML file named **`index`** containing `index.html`.
3. Run **`setup`** once from the editor and allow permissions. This creates the database Sheet and Drive folder.
4. **Deploy → Web app** with *Execute as: User accessing the web app* and *Who has access: Anyone with Google account*.
5. Open the `/exec` URL, set partners and bank accounts in **Settings**, and add users under **Users & access**.

Full steps and troubleshooting: see **[SETUP.md](SETUP.md)**.

## 6. How AI was used

This project was built with an AI assistant (Claude) as a coding partner, applying what I learnt in the AICA Level 2 course:

- **Requirement → design:** I described the real business problem (several lands, different partner ratios, documents, view-only partners) and refined the data model and screens with the AI.
- **Code generation:** the AI generated the Apps Script backend and the HTML dashboard from my specifications.
- **Iteration:** features were added step by step from my testing and feedback, for example going from 2 partners to any number of partners with per-land shares, role-based access, the audit log and FY reports.
- **Domain logic (mine):** cost-per-sq-ft inventory method, profit recognition on registration, partner settlement logic, and the TDS / 269SS / 43CA–50C checks come from my experience as a practising Chartered Accountant. I specified and verified these myself.
- **Testing:** I tested every screen with dummy data, including the viewer and no-access cases, before using it.

## 7. Limitations and future scope

- Google Sheets is suitable for hundreds to a few thousand records per table, not very large volumes.
- Possible next steps: buyer instalment schedules with reminders, partner-wise capital gains / business income computation, WhatsApp/email reminders for dues, and buyer-facing payment statements.

## 8. Privacy note

The code contains **no IDs, emails or real data**. The Sheet and folder IDs are stored in the script's own properties at runtime. All names and figures in the demo mode and the video are **fictitious**.

---
_Submitted as the capstone project for the AICA Level 2 course._
