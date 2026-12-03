# PayGuard: Invoice-to-Payment Compliance Copilot

ICAI AI Level 2 capstone project for **Chartered Accountants in Industry**.
Author: [your name]  |  Submitted: December 2026

> All vendors, GSTINs, invoices and amounts in this repository are **fictional**. No real company data or secrets are included.

**Live app (web and installable mobile app):** https://msme-payment-beacon.lovable.app (update this line if you renamed the address)

## The problem
In a company accounts-payable team, every vendor invoice must be checked before payment for GST (ITC), TDS, MSME payment deadlines, purchase-order and goods-receipt match, and duplicates. Doing this by hand is slow and errors cost money (lost ITC, TDS interest, MSME disallowance).

## What PayGuard does
1. An invoice PDF arrives in Gmail (label `PayGuard`).
2. n8n extracts the PDF text and an AI model turns it into structured fields.
3. A Supabase database function books the invoice and runs **seven compliance checks**.
4. The invoice gets a **Green, Amber or Red** verdict and a plain-language reason for every failure.
5. A verdict email is sent. The finance head reviews the invoice and approves, holds or rejects it in the **PayGuard dashboard**, which works in a browser and installs on a phone as a mobile app (PWA).
6. A daily MSME alert and a weekly MIS email run on a schedule.

Human approval is always required before any payment.

## The seven checks
| Rule | Question | Fail / warn when |
|---|---|---|
| R01 | GSTIN genuine? | Wrong format or checksum, or differs from vendor master (fail) |
| R02 | In GSTR-2B? | Not found, ITC at risk (fail); taxable value differs (warn) |
| R03 | Duplicate? | Same vendor and invoice number already booked (fail) |
| R04 | PO match? | Above PO by more than 2% (fail); PO required but missing (warn) |
| R05 | Goods received? | No GRN, or billed more than received (fail) |
| R06 | MSME deadline | Unpaid and overdue (fail); due within 7 days or paid late (warn) |
| R07 | TDS correct? | Not deducted (fail); wrong section or rate (warn) |

Any fail gives **Red**; otherwise any warning gives **Amber**; otherwise **Green**.

## PayGuard dashboard (built with Lovable)
The approval dashboard was built in **Lovable** and connected to the same Supabase project. It uses only the public (publishable) key and the signed-in user's login. Row-level security in the database decides who may read or change what, so no secret key is ever in the app.

| Page | What it shows |
|---|---|
| Dashboard | Invoices by risk band (Green, Amber, Red) and MSME payments overdue or due within 7 days |
| Invoices | Inbox of all invoices with risk band, status, filters and search |
| Invoice detail | The invoice, the result of each of the seven checks with the reason, and Approve / Hold / Reject with remarks |
| MSME aging | Unpaid MSME invoices sorted by days to due date; overdue in red, due soon in amber |

Approve, Hold and Reject write a row to the `approvals` table with the signed-in user's id. Only a user with the `finance_head` role is allowed to do this; other roles are refused by the database.

## Mobile app (PWA)
The mobile app is delivered as a **Progressive Web App (PWA)**: the same dashboard, installable on a phone with no app store.
- **Android (Chrome):** open the live app address, open the browser menu, choose **Install app** or **Add to Home screen**.
- **iPhone (Safari):** open the live app address, tap **Share**, then **Add to Home Screen**.

Once installed, PayGuard opens full screen from its own home-screen icon, like a native app.

## Tools used
Supabase (database, authentication, row-level security), n8n Cloud (automation and scheduling), Gmail connector, Anthropic API (invoice reading), Lovable (dashboard and PWA), GitHub, Claude (connectors, skill, MCP).

## Repository layout
| Folder | Contents |
|---|---|
| `Database/` | SQL files 01 to 10 (schema, dummy data, checks, ingest function, security, MIS, grants) |
| `Workflows/` | n8n workflows: invoice intake, and daily MSME alert + weekly MIS |
| `Samples/` | Sample invoice PDFs for testing (green, red and amber cases) |
| `Docs/` | Step-by-step guide and project documents |

## Setup (about 30 minutes)
1. **Supabase:** create a project. In the SQL Editor run, each as a new query and in this order: `01_schema.sql`, `02_seed_data.sql`, `03_check_engine.sql`, `04_score_checks.sql`, `05_ingest_function.sql`, `06_test_fixtures.sql`, `07_security_hardening.sql`, `08_weekly_mis.sql`, `10_grants_fix.sql`. (`09_fixture_dummy_invoice.sql` is optional; it supports the dummy invoice.) Re-run `07` after any re-run of `04`.
2. **Keys:** create an Anthropic API key and a Supabase secret key. Store them **only** as n8n credentials, never in code.
3. **n8n:** import both workflow files, attach credentials, replace `YOUR_PROJECT_REF` with your Supabase project reference, set the Gmail trigger to download attachments (Simplify off), then publish.
4. **Dashboard:** in Lovable, connect to the same Supabase project (public key only), build the four pages above, then publish. Create a user in Supabase Authentication and give it the `finance_head` role in the `profiles` table.
5. **Mobile app:** ask Lovable to make the app an installable PWA (manifest, icons, service worker), publish, then install it on a phone as described above.
6. **Test:** email the sample PDFs (label `PayGuard`) and compare with the expected results below.

## Test results
- The seven checks were scored against 100 dummy invoices with planted errors: **100 of 100** classified correctly (`04_score_checks.sql`).
- End-to-end: invoice booked through n8n, Supabase checks run, verdict email received, and an approval recorded from the dashboard by a signed-in user.
- Sample invoices:

| Sample | Expected verdict |
|---|---|
| T1_clean_green | Green |
| T2_wrong_gstin_red | Red: R01 |
| T3_duplicate_red | Red: R03 |
| T4_msme_overdue_red | Red: R06 |
| T5_above_po_red | Red: R04 |
| T6_unknown_vendor | Not booked: vendor not in master |
| T7_no_po_amber | Amber: R04 |

## Controls
Human approval for every payment; role-based access (clerk, finance head, auditor, admin) enforced by row-level security; internal functions callable only by the service role; approval records cannot be edited; the mobile app and dashboard hold no secret keys; no secrets in the repository.

## Assumptions and limitations
- The MSME 45-day period is counted from the **invoice date** for simplicity. The legal position runs from acceptance or deemed acceptance, and is 15 days where there is no written agreement.
- TDS sections use the familiar Income-tax Act 1961 numbers. The Income-tax Act 2025 applies from 1 April 2026 and renumbers sections; verify sections and rates before real use.
- Tolerances are design choices: 2% on PO and GRN, one rupee on GSTR-2B and TDS, 7 days for the MSME warning.
- TDS is applied from the vendor default and then checked; thresholds are not modelled.
- PDF reading works on text PDFs. Scanned images would need OCR.
- The mobile app is a PWA. A packaged Android APK was not built within the project time; the PWA gives the same app on a phone through the browser.
- The 100 of 100 score is on planted errors in dummy data. It shows the rules behave as designed, not that they catch every real-world case.
- Production use would need a data-privacy review, fuller audit logging, backups and access management.
