<p align="left">
  <img src="public/icon.svg" alt="Paridhi logo — closed teal perimeter frame with a centered P" width="76" height="76" />
</p>

# Paridhi: Scope and Fee Guard for Statutory Audit

**ICAI AICA Level 2 Capstone Project**  
**Submitted by:** CA Ramasubramaniam Srinivasan  
**Batch:** 124, Chengalpattu Branch

---

## The problem

An audit fee is agreed on the basis of a defined scope and stated assumptions. During fieldwork the work often grows: an extra trial balance revision, a new warehouse to visit, an additional certificate. Much of this is noticed late or never billed. Some requests also move into services that an auditor is not permitted to provide under **Section 144 of the Companies Act, 2013**.

## What Paridhi does

Paridhi is a browser-based, offline-capable **Progressive Web App (PWA)** for Indian Chartered Accountant firms. It checks each timesheet entry against the numbered clauses of the signed engagement letter and classifies it into one of five outcomes:

| Outcome | Meaning |
|---|---|
| **In scope** | Covered by the agreed statutory audit engagement letter |
| **Assumption broken** | A condition behind the fee (such as PBC readiness or trial balance count) was not met |
| **Out of scope, permitted** | Allowed work that requires a separate addendum and additional fee |
| **Not permitted** | Prohibited non-audit service under Section 144 of the Companies Act, 2013 |
| **Unclear** | Needs partner judgement or additional supporting details |

Every flagged entry displays the exact **clause number**, a **verbatim quote** from the engagement letter, and the **reason** for classification so the reviewer can verify it directly. **Paridhi suggests; the partner decides.**

---

## Main features

- **Week overview:** headline KPIs for logged hours, unbilled or at-risk value, pending reviews, and portfolio **Gross margin %**, plus a stacked outcome breakdown bar and engagement budget burn cards.
- **Attendance reconciliation:** compares Monday–Saturday logged timesheet hours against recorded attendance (`Present`, `Client Site`, `Remote`, `Half Day`, `Leave`) and flags variances of `1.5h` or more.
- **Import:** load the built-in 25-file synthetic dataset, download it as a ZIP (`public/demo-kit/paridhi-demo-dataset.zip`), or upload your own CSV files (`staff_rates.csv`, `engagements.csv`, `timesheets_week12.csv`, `attendance_week12.csv`) and `.txt`/`.md` engagement letters. Duplicate timesheet rows are flagged and excluded automatically. Also includes 3 selectable sample batches for quick previews.
- **Review queue:** filter by status, outcome, engagement, or keyword; edit reviewer notes; reclassify outcomes; approve, request info, escalate, or use **Approve All** on filtered entries.
- **Next Best Action letterhead drafter:** generates ready-to-use letters on the firm's letterhead (**Kulkarni, Nair & Co.**) directly from each Review queue entry:
  - **Approved entries:** client scope amendment & fee recovery letter (with an optional **18% GST** breakdown table).
  - **Not permitted entries:** immediate stop-work notice & Section 144 independence advisory addressed to the staff member.
  - **Unclear entries:** internal clarification request asking for supporting details.
  - Supports editing the partner note, switching templates, copying text, downloading `.txt`, printing/saving as PDF, and marking letters as sent.
- **Engagements:** portfolio cards showing **Fees**, **Cost**, **Gross margin %**, a stacked effort breakdown bar, effective hourly rate vs. planned rate, a **Signed fee only / With addenda recovered** preview toggle, and a slide-over engagement letter viewer that highlights referenced clauses.
- **Partner report:** filter by Partner and Financial Year (`FY 2022-23` to `FY 2026-27`), inspect a client-by-client fees vs. cost chart and summary table, print the report, or copy a weekly **Partner Brief**.
- **Coming soon:** tracks upcoming roadmap capabilities (*AI Engagement Letter & PDF Scanner* and *Live Practice Software & Biometric Sync*).
- **Installable offline PWA & brand identity:** includes a web app manifest, offline-capable service worker, and the custom **Paridhi** logo — a closed teal perimeter frame with a dashed inner guard border, four marigold anchor nodes, and a bold centered white **P** — across the app chrome, firm letterhead, `public/icon.svg`, and all four PWA PNG icons (`pwa-192x192.png`, `pwa-512x512.png`, `pwa-maskable-512x512.png`, `apple-touch-icon.png`).

> **Gross Margin (%) = (Fees − Cost) ÷ Fees × 100**  
> *(Where **Cost** = prior-weeks hours × blended team rate + this week's logged hours × individual staff hourly rate. Margin pills show **Healthy margin** at ≥ 15%, **Thin margin** at 0%–14.9%, and **Negative margin / Loss** below 0%.)*

---

## Demo results (pre-loaded sample portfolio, week of 16–21 March 2026)

| Measure | Value |
|---|---|
| Staff roster / partners | 11 staff (4 partners, across 5 FYs: `FY 2022-23` – `FY 2026-27`) |
| Engagements / timesheet entries | 6 / 28 (11 pending review) |
| Attendance records (Mon–Sat) | 66 rows |
| Hours logged this week | 144.5 hrs (₹3.63 lakh weekly cost) |
| Total agreed fees | ₹88.10 lakh |
| Projected total cost (incl. prior hours) | ₹48.34 lakh *(blended prior rate: ₹2,258/hr)* |
| Unbilled or at-risk value | ₹2.48 lakh *(₹2,48,025)* |
| — Recoverable through addenda | ₹1.97 lakh *(₹1,96,775)* |
| — Barred non-audit work (`Not permitted`) | ₹25,700 |
| — Pending clarification (`Unclear`) | ₹25,550 |
| Portfolio gross margin | **45.1%** |

*All figures above come from synthetic demonstration data and illustrate how Paridhi works. They are not measured client or business results.*

### Included GitHub-ready demo dataset (`public/demo-kit/`)

A richer standalone synthetic dataset is bundled inside `public/demo-kit/` (and packaged as `public/demo-kit/paridhi-demo-dataset.zip`, 25 files) so evaluators can test full file uploads:

- `staff_rates.csv` — 24 staff members (including 5 partners)
- `engagements.csv` — 20 engagements evenly distributed across 5 FYs and 5 partners
- `engagement_letters/` — 20 signed `.txt` engagement letters
- `timesheets_week12.csv` — 63 raw unclassified timesheet rows (including 3 intentional duplicates)
- `attendance_week12.csv` — 144 Mon–Sat attendance rows
- `README.md` — dataset schema and upload guide

---

## How to use

1. Open the app. The pre-loaded demo portfolio appears automatically on **Week overview**.
2. Go to **Import** to either:
   - Load the bundled 25-file demo dataset or download `paridhi-demo-dataset.zip`,
   - Upload your own `.csv` files and `.txt`/`.md` engagement letters, or
   - Preview and import one of the 3 sample batches.
3. Click **Run Paridhi**, review the rule-based classifications and duplicate flags, then click **Commit to dashboard**.
4. Open **Review queue** to filter, add notes, reclassify, approve (individually or via **Approve All**), escalate, and click **Next Best Action** to generate letters on firm letterhead.
5. Open **Engagements** to inspect formatted engagement letters and toggle **Signed fee only / With addenda recovered** to preview gross margin impact.
6. Open **Partner report** to filter by Partner/FY, print, or copy the weekly Partner Brief.
7. Click **Reset demo data** in the sidebar at any time to restore the initial portfolio.

---

## Run it on your computer

**Prerequisites:** Node.js (v18+ recommended) and npm.

```bash
npm install
npm run dev
```

Open **`http://localhost:3000`** in your browser.

Additional useful scripts:

```bash
npm run lint     # Type-check with TypeScript (tsc --noEmit)
npm run build    # Build production bundle and PWA assets to dist/
npm run preview  # Serve the production build locally
```

### Environment variables & API keys

**No API key is required to run Paridhi.** All matching, calculations, attendance checks, and letterhead drafting run completely client-side in your browser using sample or uploaded files.

*(The repository includes a `.env.example` template with `GEMINI_API_KEY` and `APP_URL` placeholders from the default Google AI Studio scaffold, and `@google/genai` is listed in `package.json` but unused by the current frontend. You do not need to create a `.env` file or add any key—and if you later integrate Gemini API calls, never commit real API keys to GitHub.)*

---

## Built with — and how much is AI

> **"Built with AI in Google AI Studio; the current matching is rule based; AI reading of letters is next."**

- **Development:** Built using Google AI Studio (Gemini) as a React 19 + TypeScript + Vite + Tailwind CSS v4 Progressive Web App.
- **Current matching engine (`src/utils/csv.ts`):** **Deterministic, rule-based and keyword-based matching** against numbered engagement letter clauses. No external LLM or Gemini API call is made when classifying timesheets or drafting letters today.
- **Why this matters:** Every outcome is reproducible, fast, works offline, and quotes verbatim text from the uploaded engagement letter—with human partner review built in.
- **Data storage:** Reactive in-memory client state only. There is no user login, database, or trial/license expiry gate.

---

## Data and confidentiality

All firm names (**Kulkarni, Nair & Co.**), client entities, CINs, staff names, engagement letters, attendance records, and financial figures are **fictitious** and created solely for demonstration. No real client data is included. Do not upload confidential client information without your firm's approval.

---

## Current limitations

- Engagement letters must be uploaded as plain text (`.txt`) or Markdown (`.md`) files; scanned PDFs and Word (`.docx`) documents are not yet supported.
- Because current matching is rule-based, heavily paraphrased scope drift may be missed or placed in **Unclear**.
- Data is imported via CSV/text files; there is no live connector to practice management, accounting, HR, or biometric systems.
- State resets when the page is refreshed (in-memory demo mode, no backend database).
- All outcomes and drafted letters require professional CA partner review before sending or billing.

## Planned next

1. **AI Engagement Letter & PDF Scanner** — extract numbered clauses, assumptions, fee caps, and Section 144 exclusions from signed PDF/DOCX letters and detect paraphrased scope drift semantically.
2. **Live Practice Software & Biometric Sync** — scheduled ingestion from accounting, HR, and biometric punch systems with instant Section 144 independence alerts.
