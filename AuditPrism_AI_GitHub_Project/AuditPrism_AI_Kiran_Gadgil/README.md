# AuditPrism AI – Internal audit analytics

**AICA Level 2 Capstone Project · CA Kiran Ganesh Gadgil**

AuditPrism AI is an offline internal audit analytics tool in **one HTML file**. The internal auditor selects the client's data folder. The tool recognises each document, prepares the data, runs 39 analytics tests over the full populations, and produces red flags, a risk-ranked register and Board and management reports. It works without the internet, installs nothing, and **client data never leaves the computer**.

## The problem

Internal audit teams receive data in every format: SAP dumps, Excel, CSV, PDF registers, PowerPoint MIS. They usually test samples. Data analytics software is expensive. Online AI tools cannot be used with confidential client data. Small and mid-sized firms need something they can trust, explain and run on an ordinary laptop.

## What the tool does

1. **Engagement set-up (SIA 120):** reads the engagement letter (PDF, Word or text), fills in the entity, period, reference and scope, and records independence (SIA 110).
2. **Files received:** fingerprints each file with SHA-256, recognises 23 document types and checks them against a scope-based document checklist.
3. **Data preparation:** finds headers, maps columns, cleans Indian number and date formats, and checks control totals. The reviewer confirms every mapping.
4. **39 tests in four reports:**
   - **Report A – Irregularities & fraud risk indicators**, by business cycle: duplicate invoices, split purchases, vendor–employee matches, related parties, round-tripping, missing goods receipts, Benford's Law, round-sum journals, weekend postings, number gaps, risky narrations and more. They are worded as red flags, never as conclusions (SIA 280).
   - **Report B – Reporting integrity:** ledger → trial balance → financial statements → MIS, cut-off, back-dated entries, registers vs ledger, suspense, stock, bank reconciliation re-performed, bank certificate, confirmations, GST and GSTR-2B, MSME payments, and the actuary's gratuity report (SIA 270 / SIA 230).
   - **Report C – Analytics:** stratification, Pareto, ageing, trends, slow-moving stock, physical verification, sampling, and an **unsupervised machine-learning anomaly score** (isolation forest) for unusual journals.
   - **Report D – Risk ranking & executive summary:** an explainable score for every red flag, linked findings, area ratings, a distribution matrix and escalation of restricted matters to the Audit Committee.
5. **Review and reporting:** each red flag needs the auditor's decision and reason. Management responses are recorded with root cause, owner and date. Sign-off checks (a named reviewer, confirmed mappings, no open high-priority items, the signing partner and the conformance statement) must pass before reports can be issued as FINAL; self-review is shown as such. The consolidated Internal Audit Report follows SIA 310.
6. **Prior audit reports and follow-up:**
   - Earlier reports of any type (internal, statutory auditor's report with CARO, cost, secretarial, GST or tax audit) are read offline as PDF, Word, text or an Excel Action Taken Report.
   - AuditPrism suggests their points, area, agreed action, owner, target date and status, and **learns** from what the auditor keeps, rejects or corrects (a learning file that stays on the computer).
   - When this year's red flag is the same type of issue as an earlier point, it is marked as a **repeat observation**: +10 on the risk score and a comment quoting the earlier report.
   - The report includes the status of prior observations (SIA 290 para A5(e), SIA 310 para A2).
7. **The team's own work:** observations found outside the data (walkthroughs, inspection, interviews, plant visits) join the risk register and the reports, labelled "Auditor's observation". Notes can be added on any red flag, with a choice to print them. "Other matters" and "Limitations encountered" are written into the report.
8. **Team mode:** encrypted work packs (AES-256) for team members, merged back with integrity checks, including their observations and notes.
9. **Progress:** a milestone strip with planned and actual dates, and a hash-chained, tamper-evident run log.

## Standards on Internal Audit

The tool helps the internal auditor apply **specific requirements of 13 of the 18 SIAs and QSIA 1** (ICAI Compendium, February 2026). Each claim names the paragraphs concerned. The tool **does not address** QSIA 2, SIA 140 (Internal Controls), SIA 150 (Risk Management), SIA 220 (Internal Audit Planning), SIA 320 or SIA 330, and says so openly. It analyses transactions; it does **not** evaluate the design or operating effectiveness of internal controls, and gives no opinion on them. See [07_Docs/Standards_Claims_Register.md](07_Docs/Standards_Claims_Register.md) and [07_Docs/Scope_and_Limitations.md](07_Docs/Scope_and_Limitations.md).

Every claim was checked against the text of the compendium, including by an independent AI reviewer, and a build check stops the build if any test cites a standard that is not addressed.

## Validation

Before release, the tool was validated on synthetic data with **38 planted anomalies and an answer key**: **38 of 38 found** on both the full and the small data set. The same data in alternate formats ran without errors. For the follow-up, five earlier reports were read: **17 of 17 earlier points found, 11 of 11 expected repeat observations linked, no false repeats, and no clean CARO clause picked up**. A final browser test (41 checks) confirms, among other things, that **no network request** is made during a complete run. See [06_Validation](06_Validation).

## How to run

Double-click `01_App/AuditPrism_AI.html`. It opens in Chrome or Edge and works offline. To install it as an app (PWA), see [07_Docs/How_to_Run.md](07_Docs/How_to_Run.md). The demo data is in `05_Data`.

## Folder contents

| Folder | Contents |
|---|---|
| `01_App` | The application (`AuditPrism_AI.html`) and the installable PWA version |
| `02_Examples` | Example outputs from the demo engagement: consolidated Board and management reports, Use of Tools Memorandum, Reports A and D, department action report, Excel findings and risk register |
| `03_Prompts` | The prompt file: how the tool was specified and built with AI |
| `04_Source` | Source code (JavaScript, HTML, CSS, JSON configuration) and the build script |
| `05_Data` | Synthetic test data: small demo set and full set, each with the engagement letter, actuarial report, five earlier audit reports and the answer key |
| `06_Validation` | Python validation scripts, results, scorecard, Colab notebook and the data generator |
| `07_Docs` | Standards claims register, scope and limitations, how to run, course module mapping |

## Technology

HTML, CSS and JavaScript in a single file, with JSON configuration for document types, field mappings and thresholds. Bundled open-source libraries: SheetJS, JSZip, pdf.js, jsPDF and jsPDF-AutoTable. Python (Playwright, pandas, scikit-learn) is used only for testing and validation. Built with Claude (Anthropic) through structured prompting; see `03_Prompts`.

## Limits and future scope

Reading earlier reports uses their structure, keyword lists and what the auditor teaches the tool. There is no language model, so every suggestion is confirmed by the auditor, and scanned reports (pictures without text) cannot be read. A future version could use an offline language model, for example one run with LM Studio as covered in Module 5, for deeper reading, still without any data leaving the computer.

Other items considered but kept out of this version, to stay within the internal-audit scope and the single-file offline design:
- More automated statutory tests, for example TDS threshold checks (sections 194C/194J/194Q) and the section 40A(3) cash-payment limit, alongside the existing MSME (s.43B(h)) and GST checks.
- Charts inside Report C and the PDF export (for example a Benford's-Law first-digit chart, monthly expense trend, or vendor concentration curve) alongside the existing tables.
- An automatic in-browser backup of an engagement in progress (in addition to the manual "Save session" file), so a closed tab is easier to recover from.

## Data and privacy

All data in this repository is **fictitious** (company, people, GSTINs, PANs, bank accounts). No client data, passwords or keys are included. In use, the tool processes data only inside the browser on the auditor's computer.

## Disclaimer

AuditPrism AI is a tool that assists the internal auditor. It does not replace professional judgement, and using it does not by itself make an engagement compliant with any standard. Red flags must be verified with documents and explanations before they are reported.
