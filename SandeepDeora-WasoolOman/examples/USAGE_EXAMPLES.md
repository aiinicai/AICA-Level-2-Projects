# Wasool Oman - Usage Examples

These walkthroughs show how to try the application. Open the live app at https://wasool-oman.ai.studio (or run it locally as described in the main README). The sign-in screen has a Demo Sandbox Accounts panel that lists every demo account and the demo password, so no credentials are stored in this repository.

## Example 1 - Sign in as different roles (RBAC check)
1. On the sign-in screen, choose a demo account from the Demo Sandbox Accounts panel.
2. Roles available for the business Al Maha Trading and Building Materials LLC: Owner (owner@almaha.om), Admin (admin@almaha.om), Accountant (accounts@almaha.om), Collector (collector@almaha.om) and Read-only Viewer (viewer@almaha.om).
3. Expected result: the Owner can manage subscription and team; the Accountant can record payments and import CSV files; the Collector can log follow-ups and send reminders; the Viewer can read data but any write action is rejected by the server with a 403 response.

## Example 2 - Tenant isolation check
1. Sign in as owner@dhofarmep.om (Dhofar Cooling and MEP Services LLC, Salalah).
2. Expected result: none of the customers or invoices of Al Maha Trading are visible. Each business only sees its own records.

## Example 3 - Review overdue receivables on the dashboard
1. Sign in as the Owner or Admin and open the Dashboard.
2. Click the Outstanding, Overdue, Collected This Month and Due Today / Next 7 Days cards.
3. Open the overdue ageing chart and select a bucket (1-30, 31-60, 61-90 or 90+ days).
4. Expected result: the invoice list is filtered to that bucket; amounts are shown in OMR with three decimals, for example OMR 1,250.500.

## Example 4 - Switch language
1. Use the language button at the top of the sign-in screen or in the app header.
2. Expected result: the whole interface switches between English and Arabic and the layout flips between left-to-right and right-to-left.

## Example 5 - Send a WhatsApp payment reminder (Simulation Mode)
1. Sign in as the Collector and open a customer with an overdue invoice.
2. Choose a bilingual reminder template and open the pre-send eligibility screen.
3. Expected result: customers that are paid, disputed, paused, opted-out, inside quiet hours or over the frequency cap are blocked with a clear reason. For eligible customers the message is recorded as simulated, because no live WhatsApp credentials are connected.

## Example 6 - Import invoices from CSV
1. Sign in as the Accountant and open the CSV Import Wizard.
2. Download the template, fill in invoices and upload the file.
3. Map the columns, review the validation results and duplicate warnings, then confirm the import.
4. Expected result: valid rows are created as invoices and invalid or duplicate rows are reported before anything is saved.

## Example 7 - Customer self-service portal
1. On the sign-in screen, click Open Badr Contracting Customer Portal (Demo Token).
2. In the portal, try uploading a payment receipt, proposing a promise to pay, submitting a dispute or requesting a callback.
3. Expected result: a receipt upload is shown to staff as Payment reported - verification pending; a dispute automatically pauses reminders for that customer.

## Example 8 - Ask the AI assistant
1. Sign in and open the AI Assistant.
2. Ask a question such as: Which customers have invoices more than 60 days overdue?
3. Expected result: the answer uses only the signed-in business data and cites the invoices it relied on. The assistant can also draft a polite English or Arabic reminder and prepare a pre-call brief for a customer.
