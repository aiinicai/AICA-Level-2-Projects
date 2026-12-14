ComplianceRadar
Indian Business Applicability Checker — Problem, Solution & User Guide
Prepared for Practising Chartered Accountants, Tax Consultants, and Advisory Teams | Version 1.0
______________________________________________________________________________
1. The Problem We Are Facing
In India, determining which statutory laws, registrations, and recurring filings apply to a business is complex, time-consuming, and error-prone. When onboarding a new client or conducting an annual compliance review, a Chartered Accountant (CA) must manually cross-check dozens of independent statutes and notifications:
•	Fragmented Legislation: Applicability depends on different metrics across different Acts — turnover (GST, Tax Audit, e-Invoicing, MSME), paid-up capital & net worth (Companies Act KMP, CSR, Ind AS, Small Company), headcount & wage brackets (EPF, ESIC, Gratuity, Bonus, POSH, Contract Labour), and payment categories (TDS/TCS sections).
•	Frequent Threshold & Law Changes: Thresholds are regularly amended (e.g., revised MSME classification limits effective 01-04-2025, TDS threshold revisions, and the transition from the Income-tax Act, 1961 to the Income-tax Act, 2025 from 01-04-2026). Static spreadsheets quickly become outdated.
•	Risk of Missed Registrations & Penalties: Clients often operate without knowing they crossed a trigger (e.g., inter-state GST u/s 24, EPF at 20 employees, ESIC at 10 employees, or MSME-1 for >45-day overdue supplier dues), leading to heavy interest, late fees, and disallowances such as s.43B(h).
•	Borderline & Incomplete Data Blind Spots: Manual checklists often give a binary Yes/No even when a client's figures are missing or sit within 10% of a statutory threshold, creating advisory risk.
•	Time-Consuming Client Reporting: Preparing a clean, client-ready applicability memo with document checklists and a compliance calendar from scratch takes hours for each engagement.
2. The Solution: ComplianceRadar
ComplianceRadar is a dedicated Windows desktop application (with standalone .exe packaging) built specifically for Practising Indian CAs. A CA enters a client's business profile once, and the application automatically evaluates applicability across 8 major statutory modules, highlights registration gaps, generates document checklists, builds a recurring compliance calendar, and exports a branded client-ready PDF report.
Challenge Faced	How ComplianceRadar Solves It
Checking 8+ Acts manually	Evaluates Companies Act 2013/LLP, MSMED/Udyam, Income Tax (1961 & 2025), TDS/TCS, GST, EPF, ESIC, and Other Labour/State Laws in one click (F5).
Outdated spreadsheets & hard-coded logic	Rules are stored as FY-versioned JSON files and managed in the built-in Rules Manager with a 6-month staleness warning banner.
Binary Yes/No on risky cases	Automatically flags missing inputs or figures within 10% of a threshold as 'Review / Borderline' with a plain-English explanation.
Tracking missing registrations & documents	Compares triggered registrations against existing ones (Tab 5) to show only the GAPS, complete with constitution-wise document checklists.
Time spent formatting client reports	Exports a multi-page, branded A4 PDF (with cover page, Matplotlib chart, colour-coded tables, checklists, calendar, and disclaimer) plus Excel & JSON.
Re-entering client data every year	Saves and reloads client assessments and document collection progress in a local SQLite database.

3. How ComplianceRadar Works (Step-by-Step)
Step 1: Configure CA Firm Branding (One-Time)
Click 'Firm Settings' on the top toolbar to enter your CA Firm Name, FRN / Membership Number, contact details, and optional firm logo (PNG/JPG). These appear on the PDF cover page and page footers.
Step 2: Enter Client Profile Across 5 Guided Tabs
•	Tab 1 – Entity Profile: Client name, PAN (validated), Constitution (Proprietorship, Partnership, LLP, Private Ltd, Public Ltd, Listed, OPC, Section 8, Trust/Society, HUF, AOP), Financial Year assessed, Incorporation date, State(s) of operation (including GST Special Category State flag), Nature of business, Listing & FDI status.
•	Tab 2 – Financials: Current & previous FY turnover, GST aggregate turnover, export turnover, net profit, net worth, paid-up capital, reserves, borrowings, public deposits, investment in plant & machinery, cash receipts/payments %, book profit, total assets, transfer pricing transactions, and MSME overdue dues (>45 days).
•	Tab 3 – People: Total employees, wage brackets (<= INR 15,000 for EPF; <= INR 21,000 for ESIC; > INR 21,000), contract labour count, female employees, directors/partners, women & independent directors, KMP status, and branch count.
•	Tab 4 – Payments & Transactions: Annual outflows for salary, contractors, professional fees, rent, commission, interest, purchase of goods, property purchase, non-resident payments, plus inter-state, RCM, and import/export flags.
•	Tab 5 – Existing Registrations: Checkboxes for PAN, TAN, GSTIN, Udyam, EPF, ESIC, PT, Shops & Establishment, IEC, MCA/ROC, and LLP, plus a toggle for the optional 'Other Labour & State Laws' module.
Step 3: Run Compliance Check (F5)
Press F5 or click 'Run Check'. The safe expression engine (powered by simpleeval — no unsafe eval/exec) evaluates every enabled rule for the selected Financial Year and displays the results across three sub-tabs:
•	Applicability & Details: 4 summary cards (Mandatory, Review/Borderline, Voluntary, Not Applicable), filters by Act/Status/Registration, and a detail pane showing the plain-English reason, triggered input values, old (1961) & new (2025) IT Act sections, action required, due dates, and penalty notes.
•	Registration Gaps & Checklists: Displays only the registrations that apply to the client but are not yet held, along with portal name, form number, timeline, government fee note, and interactive checkboxes to tick off collected documents.
•	Compliance Calendar: Lists all recurring Monthly, Quarterly, Half-Yearly, Annual, and Event-based obligations sorted chronologically by frequency.
Step 4: Keep Laws Updated via Rules Manager
Open the 'Rules Manager' tab to switch Financial Years (2024-25, 2025-26, 2026-27), view or edit rule thresholds, add custom rules, enable/disable rules, and mark rules as reviewed. Any rule not reviewed for more than 6 months triggers an amber warning banner.
Step 5: Save & Export Client-Ready Reports
•	Save (Ctrl+S): Stores the client inputs, assessment results, and ticked document checklist progress in SQLite for future reloading.
•	Export PDF (Ctrl+P): Generates a branded A4 PDF with cover page, executive summary chart, inputs summary, act-wise colour-coded tables, registration gaps & checklists, compliance calendar, and statutory disclaimer.
•	Export Excel / JSON: Exports structured workbooks (.xlsx) or raw JSON for further analysis or archival.
4. Technical Architecture & Deployment
Component	Technology / Purpose
Desktop GUI	Python 3.11+ & PyQt6 (Fusion theme, keyboard shortcuts Ctrl+S, Ctrl+P, F5)
Validation	Pydantic v2 models for strict input & rule schema validation
Rule Engine	simpleeval safe expression evaluator + AST variable extraction + 10% borderline detector
Storage	Local SQLite3 database (assessments, client profiles, checklist progress, firm settings)
Reporting	ReportLab (A4 PDF) + Matplotlib (summary chart) + OpenPyXL (Excel)
Packaging	Standalone Windows executable: dist/ComplianceRadar.exe (built via PyInstaller)

