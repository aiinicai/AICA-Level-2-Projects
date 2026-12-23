# Expiro — AI-Built Document Expiry Vault

**AICA Level 2 — Capstone Project**
**Live app:** https://expiro-vault.web.app

Expiro is an installable Progressive Web App (PWA) that stores important documents — passport, IDs, visa, driving licence, trade licence, commercial registration, tax card, insurance, contracts — together with their **expiry dates**, and **reminds the right person automatically** before anything lapses. It works for a **family** and, with the same features, for a **company department** such as Accounts or HR.

The entire application was built **through AI prompting — no hand-written code.** The author acted as the architect and tester: describing the goal, testing each version, finding gaps, and refining the prompts until the app was solid.

---

## Key features

| Feature | Description |
|---|---|
| Document vault | Store any expiring document with holder, number, issue/expiry dates and file attachments. |
| Folder tree | Organise documents in nested folders with breadcrumbs, move and drag. |
| Expiry dashboard | Colour tiles (Expired / ≤30 days / ≤90 days / Valid) that filter the list instantly. |
| Reminders & tasks | Assign renewals to a person with due dates, repeats and completion tracking. |
| Chat | One-to-one and group messaging between members. |
| Renewal history | Renew a document while keeping the old copy as searchable history (admin review queue). |
| Roles & access | Admins manage everything; Members contribute (add documents/folders, renew their own) but cannot delete, archive or edit others' — enforced on the server. |
| Automation | Daily email reminders (catch-up, no duplicates) and weekly/monthly auto-backup. |
| Audit log | A record of who changed what and when. |
| Installable PWA | Installs on any phone from the browser; attach a document by taking a photo. |

## From home to business

The same app serves a company department with no code changes — only the content differs (document types, folders and branding are editable by the admin):

- **Accounts / Finance** — trade licences, CRs, tax cards, insurance and contract renewals; PDC and renewal follow-ups; audit log for compliance.
- **HR / PRO** — staff passports, QIDs and visa expiries, with reminders to the responsible officer.
- **Admin / Operations** — vehicle registrations, AMCs, warranties and certificates, with alerts before anything lapses.

## Technology stack (all free tiers)

- **Front end:** single-file Progressive Web App (HTML / CSS / JavaScript)
- **Backend:** Google Apps Script (login, data, reminder emails)
- **Database & files:** Google Sheets (metadata) + Google Drive (documents)
- **Hosting:** Firebase Hosting — https://expiro-vault.web.app
- **Security:** server-side login, passwords hashed on the server, Admin/Member roles

## Files in this folder

| File | Purpose |
|---|---|
| `index.html` | The complete front-end app (single-file PWA). |
| `Code.gs` | The Google Apps Script backend. |
| `Complete_Prompt.md` | The consolidated master prompt and prompting method used to build it. |


## How to run it yourself

1. Create a Google Apps Script project, paste `Code.gs`, run `setup()`, and deploy it as a Web App.
2. Paste the Web App `/exec` URL into the `CONFIG.WEBAPP_URL` line near the top of `index.html`.
3. Host `index.html` (e.g. Firebase Hosting) and open it — sign in as the admin created by `setup()`.

## Author

227231 CA Mohammed Faisal PH Built as an AICA Level 2 B131 Batch Capstone Project.
