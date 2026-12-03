# PayGuard: Invoice-to-Payment Compliance Copilot

ICAI AI Level 2 capstone project for **Chartered Accountants in Industry**.
Author: \[your name CA Anandarup Chakraborty 059522]  |  Submitted: December 2026

> All vendors, GSTINs, invoices and amounts in this repository are \*\*fictional\*\*. No real company data or secrets are included.

## The problem

In a company accounts-payable team, every vendor invoice must be checked before payment for GST (ITC), TDS, MSME payment deadlines, purchase-order and goods-receipt match, and duplicates. Doing this by hand is slow and errors cost money (lost ITC, TDS interest, MSME disallowance).

## What PayGuard does

1. An invoice PDF arrives in Gmail (label `PayGuard`).
2. n8n extracts the PDF text and an AI model turns it into structured fields.
3. A Supabase database function books the invoice and runs **seven compliance checks**.
4. The invoice gets a **Green, Amber or Red** verdict and a plain-language reason for every failure.
5. A verdict email is sent; a finance head approves, holds or rejects in a web / mobile app (PWA, Android APK).
6. A daily MSME alert and a weekly MIS email run on a schedule.

Human approval is always required before any payment.

## The seven checks

|Rule|Question|Fail / warn when|
|-|-|-|
|R01|GSTIN genuine?|Wrong format or checksum, or differs from vendor master (fail)|
|R02|In GSTR-2B?|Not found, ITC at risk (fail); taxable value differs (warn)|
|R03|Duplicate?|Same vendor and invoice number already booked (fail)|
|R04|PO match?|Above PO by more than 2% (fail); PO required but missing (warn)|
|R05|Goods received?|No GRN, or billed more than received (fail)|
|R06|MSME deadline|Unpaid and overdue (fail); due within 7 days or paid late (warn)|
|R07|TDS correct?|Not deducted (fail); wrong section or rate (warn)|

Any fail gives **Red**; otherwise any warning gives **Amber**; otherwise **Green**.

## Tools used

Supabase (database, auth, row-level security), n8n Cloud (automation, scheduling), Gmail connector, Anthropic API (invoice reading), Lovable (dashboard), PWA and Android APK (PWABuilder), GitHub, Claude (connectors, skill, MCP).

## Repository layout

|Folder|Contents|
|-|-|
|`database/`|SQL files 01 to 10 (schema, dummy data, checks, ingest function, security, MIS, grants)|
|`workflows/`|n8n workflows: invoice intake, and daily MSME alert + weekly MIS|
|`samples/`|Sample invoice PDFs for testing (green, red and amber cases)|
|`data/`|CSV copies of the dummy data and the answer key|
|`docs/`|Step-by-step guide and project documents|

## Setup (about 30 minutes)

1. **Supabase:** create a project. In the SQL Editor run, each as a new query and in this order: `01\_schema.sql`, `02\_seed\_data.sql`, `03\_check\_engine.sql`, `04\_score\_checks.sql`, `05\_ingest\_function.sql`, `06\_test\_fixtures.sql`, `07\_security\_hardening.sql`, `08\_weekly\_mis.sql`, `10\_grants\_fix.sql`. (`09\_fixture\_dummy\_invoice.sql` is optional; it supports the dummy invoice.) Re-run `07` after any re-run of `04`.
2. **Keys:** create an Anthropic API key and a Supabase secret key. Store them **only** as n8n credentials, never in code.
3. **n8n:** import both workflow files, attach credentials, replace `YOUR\_PROJECT\_REF` with your Supabase project reference, set the Gmail trigger to download attachments (Simplify off), then publish.
4. **Dashboard:** build in Lovable, connected to the same Supabase project using the public key only; create a user and give it the `finance\_head` role in the `profiles` table.
5. **Test:** email the sample PDFs (label `PayGuard`) and compare with the expected results below.

## Test results

* The seven checks were scored against 100 dummy invoices with planted errors: **100 of 100** classified correctly (`04\_score\_checks.sql`).
* Sample invoices:

|Sample|Expected verdict|
|-|-|
|T1\_clean\_green|Green|
|T2\_wrong\_gstin\_red|Red: R01|
|T3\_duplicate\_red|Red: R03|
|T4\_msme\_overdue\_red|Red: R06|
|T5\_above\_po\_red|Red: R04|
|T6\_unknown\_vendor|Not booked: vendor not in master|
|T7\_no\_po\_amber|Amber: R04|

## Controls

Human approval for every payment; role-based access (clerk, finance head, auditor, admin) enforced by row-level security; internal functions callable only by the service role; approval records cannot be edited; no secrets in the repository.

## Assumptions and limitations

* The MSME 45-day period is counted from the **invoice date** for simplicity. The legal position runs from acceptance or deemed acceptance, and is 15 days where there is no written agreement.
* TDS sections use the familiar Income-tax Act 1961 numbers. The Income-tax Act 2025 applies from 1 April 2026 and renumbers sections; verify sections and rates before real use.
* Tolerances are design choices: 2% on PO and GRN, one rupee on GSTR-2B and TDS, 7 days for the MSME warning.
* TDS is applied from the vendor default and then checked; thresholds are not modelled.
* PDF reading works on text PDFs. Scanned images would need OCR.
* The 100 of 100 score is on planted errors in dummy data. It shows the rules behave as designed, not that they catch every real-world case.
* Production use would need a data-privacy review, fuller audit logging, backups and access management.

