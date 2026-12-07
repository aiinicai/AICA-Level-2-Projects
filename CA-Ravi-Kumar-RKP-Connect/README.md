# RKP Connect: Client App and Office Desk for a CA Firm

**AICA Level 2 Capstone Project**
**Submitted by:** CA Ravi Kumar, FCA, R K Poddar & Associates, Bhagalpur (Bihar)

**Demo video:** _(add YouTube / Google Drive link here)_

## The problem
A small CA firm gets client work from WhatsApp, phone calls and walk-ins. Documents get lost in chats,
nobody knows which request is pending with whom, and clients keep calling to ask "mera kaam kahan tak pahuncha?".
Clients also ask the same simple questions again and again: tax payable, GST rate, HSN code, due dates, TDS rates.

## The solution
Two apps on one Firebase backend, built with the help of AI coding assistants:

| Part | Folder | Who uses it | What it does |
|---|---|---|---|
| **RKP Connect** (Android), v1.0.25 | `rkp_connect/` | Clients | Services catalogue, free tax tools, OTP login, send requests with documents, track own tasks and documents ("My Work") |
| **RKP Desk** (Web + Android), v1.0.44 | `rkp_office/` | Office staff | Request inbox, assign to staff, admin approval of replies, auto email / WhatsApp to client, client records, tasks, documents, practice management |
| **Office email script** | `rkp_connect/firebase/office_email/` | Runs on Google Apps Script | Emails the office on every new request and saves attachments into the client's Google Drive folder |

### Client app highlights
- English / Hindi switch; Hindi in simple everyday language
- Free tools: Income-tax calculator (Income-tax Act 2025 and 1961), GST calculator, HSN/SAC finder that understands Hindi/Hinglish names (e.g. "jeera", "cold drink"), TDS rate finder (new 2025 sections with old sections in brackets), interest and late fee, EMI, due date calendar and latest updates that come live from a Google Sheet
- Mobile number + SMS OTP login (Firebase Phone Auth), optional Google login
- Request Assistance with file upload, with daily/monthly limits checked on the server
- "My Work" portal: once the office links the client, the client sees task status and downloads documents

### Office Desk highlights
- Home dashboard with KPI cards and 48-hour overdue flag
- Roles: Admin, Manager, Staff, Articled Assistant; staff see only work assigned to them
- Staff reply goes to Admin for approval; on approval the client gets an email (or one-tap WhatsApp)
- Client records, services, recurring services by financial year, tasks, task documents, renewals, notes
- Excel/CSV import of existing client and service data from the old practice software

### Existing-client login (temporary)
The client app still has a link to the firm's current practice software (Practive) for existing clients.
It will be switched off as soon as the RKP Desk PMS is complete.

## Future scope
1. **Complete Drive folder sync:** sync the full folder list, including empty folders, to the client app (today the client sees only folders built from shared document paths).
2. **Folder browsing polish:** breadcrumbs, back navigation and search inside a folder in client Documents.
3. **Scan to upload/send:** in Desk, pick client and folder after a scan and upload; in the client app, send a scanned file to the office, with a review queue for unlinked users.
4. **PDF tools:** Word/Excel/image to PDF, merge, compress, split/extract. DSC and image signature will be separate features; a secure DSC design is still to be done.
5. **Hindi-English chat and voice assistant:** ask the FY or GST period, then find task status and client-visible files, and reply by voice.
6. **Finance module:** invoices, receipts, expenses, credit notes, quotations, client ledger and outstanding, multiple billing accounts, Tally XML export.
7. **Client forms and full staff PMS:** forms such as board resolutions, and a complete PMS for the team.

## How AI was used
- Requirements written in plain English and Hinglish; an AI coding assistant turned them into Flutter code, Firestore security rules and Apps Script
- AI used to test every screen automatically at a 360 dp phone width, to build the HSN Hindi-name mapping and to write the Hindi text
- Every tax rate, section number and due date was checked by me as a CA before use

## Technology
Flutter (Dart), Firebase Authentication (Phone OTP, Google), Cloud Firestore, Firebase Storage, Firebase Hosting, Google Apps Script, Google Drive, Google Sheets.

## How to run
Each app has its own README (`rkp_connect/README.md`, `rkp_office/README.md`). RKP Desk reuses the client app's tools as a path package (`../rkp_connect`), so keep both folders side by side.
```bash
cd rkp_connect        # or: cd rkp_office
flutter pub get
flutter run
flutter test
```
To connect to Firebase, add your own `android/app/google-services.json` and fill the placeholders in
`rkp_office/lib/firebase_options.dart` (or run `flutterfire configure`). The BankGothic font file is not included (licensed font): put
`bankgothic.ttf` in `assets/fonts/`, or remove the BankGothic block from `pubspec.yaml`.

## What is NOT in this repository (on purpose)
Signing keys, `key.properties`, `google-services.json`, Firebase API keys, Google Drive / Sheet IDs with client data,
and any real client data. Test files use dummy names, PANs and mobile numbers.
