# Key prompts used to build the TDB Application Assistant

The application was built in a conversation with Claude, one request at a time. These are the main prompts, in order, with what each produced. Claude asked clarifying questions where the request was open; my answers are shown in brackets.

| # | Prompt (my words) | Result |
|---|---|---|
| 1 | "I would like to design an app for assistance to applicants of the Technology Development Board. How will you help me?" | Claude read TDB's website, funding guidelines and FAQ, and proposed screens and a clickable mock-up |
| 2 | "It is Technology Development Board of India, tdb.gov.in" · "businesses applying to TDB with auditor/CA review" | Scope fixed: applicant prepares, CA firm reviews |
| 3 | "Presently it should be a desktop app for my office and later on, after full testing, it can be made available to my clients." | Version 1: offline Windows desktop app in Python/PyQt6 with eligibility, funding and TDB repayment schedule, projections (DSCR, IRR, payback), document checklist, CA review and PDF report |
| 4 | "Please do the vetting of the TDB app developed. Please add client version features like user login, audit trail etc." | Version 2: review of v1 with fixes; sign-in with roles, workflow, encrypted storage, hash-chained audit trail, encrypted case packages, DPDP features |
| 5 | "Have you added the sensitivity analysis functionality? If not, please add sensitivity analysis under different conditions." | 12 stress scenarios plus the user's own scenario, break-even and cash break-even |
| 6 | "Please give steps for installing and starting the app" · "No need for API key?" · "Please give me a test case for testing the app." | Installation guide (no API key: fully offline), a worked test case with expected results |
| 7 | "There is no navigation possible in the application… No column in the app for fixed cost." · "If I change the values in the sensitivity tab… the changes are not reflected." | Versions 2.2 and 2.3: scrolling for small screens, fixed-cost column, clearer sensitivity screen with Recalculate button and highlighted own scenario |
| 8 | "I don't find any tab to upload the balance sheet and P&L and make analysis, and also provide projections for the period of the loan. Can it be done?" [Excel template plus manual entry; driver-based assumptions; 8 years] | Version 2.4: Financials tab – Excel import, ratio analysis with flags, driver-based projected P&L, balance sheet and cash flow with a balance check, linked to the Projections and Sensitivity tabs |
| 9 | (to a second model) "Please review the app and flag any lacunae, then generate the prompt for building a very comprehensive app for corporate use through Claude Code, and check which Python libraries are needed on my laptop and install them." | Independent review listing 16 gaps; a phased build brief for Claude Code; Python environment checked and installed on the laptop through computer use |
| 10 | "Please confirm the figures." (tax rules) · "Yes please do it." (analysis thresholds) | Tax rules file under the Income-tax Act, 2025 and RBI/Altman thresholds file, each figure marked VERIFIED with its official source or TODO-CONFIRM |
| 11 | "Please give me masked copies of the documents for uploading." | A real CMA anonymised (names, places, lender, metadata) with every figure unchanged, used as the first "golden case" for the commercial edition |

## Prompting practices that worked

1. **State the user and the setting first** ("desktop app for my office, later for clients") – it decided the architecture.
2. **Ask for a review of the AI's own work** ("please do the vetting") – each review found real defects.
3. **Describe the symptom, not the fix** ("changes are not reflected in the chart") – Claude found the actual cause.
4. **Insist on sources** – every rule and rate is traceable, or marked "to confirm".
5. **Keep a human gate** – AI proposes, the CA decides and signs off.
