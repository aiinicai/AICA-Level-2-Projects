# Security Design

Version 0.1 (draft) · 15-12-2026

The data is highly confidential (search and seizure cases). The design aims for: nothing outside the office sees client data except masked notice text sent to Gemini when a partner allows it; nothing in the office reads seized material or working papers; every action is traceable.

## 1. Threats considered

| Threat | Main controls |
|---|---|
| System reads seized material or working papers | No-Read Zones, notice gate, not-a-notice stop (section 2) |
| Client data leaks to cloud AI | Per-category AI mode, default Local only, masking, notice text only |
| Prompt injection inside a notice | Text treated as data, schema-locked output, AI has no tools or actions |
| Staff sees cases they should not | Role + visibility + restricted flag, single queryset helper |
| Credential theft (App Passwords, API keys) | Fernet encryption, key outside DB, write-only fields, never logged |
| Tampering with history | Append-only audit with hash chain, DB grants |
| Original evidence altered | Copy-and-verify, read-only source access, write-once vault |
| Malicious uploads (zip bombs, path traversal) | Type and size validation, safe names, ZIP inspected without extraction |
| LAN sniffing | HTTPS on LAN, secure cookies |
| Brute-force login | Lockout, login history |
| Data loss | Encrypted nightly backup with verification and restore test (Phase 6) |

## 2. No-Read Zones and the notice gate (core control)

### 2.1 No-Read Zones

- Defined by Admin in **Admin → No-Read Zones**. Two kinds:
  - **Folder**: an absolute path; every path under it is in the zone. Paths are normalised (`os.path.realpath`, case-folded on Windows) before comparison, so `..`, symlinks, junctions and case tricks cannot escape the zone check.
  - **Gmail label**: a label name per email account. Any message carrying that label is in the zone, even if it also has other labels.
- Pipeline behaviour for anything in a zone:
  - The file is **never opened** for reading content. Only directory-listing metadata (name, size, modified time) is recorded.
  - No SHA-256 is computed unless the zone's `allow_hash` toggle is on (default off). If on, the file is streamed through the hash function only; bytes are not stored, parsed or logged.
  - No text extraction, OCR, AI, or preview, regardless of any other setting. The AI client refuses any Document whose Receipt has `gate_result = NO_READ_ZONE` (second, independent check).
  - Receipt is created with `gate_result = NO_READ_ZONE`; it appears in no inbox (optionally in an Admin count only).
  - For Gmail: messages with a No-Read label are skipped at the header-fetch step. The poller fetches `X-GM-LABELS` and envelope only (`BODY.PEEK[HEADER.FIELDS (...)]`), so attachment bytes are never downloaded.
- The Incoming Notices folder must not be inside a No-Read Zone, and a No-Read Zone must not be inside the Incoming Notices folder unless explicitly confirmed; the settings form validates both and blocks overlap that would be ambiguous.

### 2.2 Notice gate

A file proceeds to content processing only if it meets one of:

1. It was placed in a configured **Incoming Notices folder** (and not in a No-Read Zone).
2. It arrived by email from a sender matching the **sender allow-list** (exact address or `@domain`), and the message carries no No-Read label. Sender check uses the envelope `From` address, and DKIM/SPF results from `Authentication-Results` are recorded; a failed DKIM for an allow-listed domain is flagged in the inbox as "sender not verified".
3. It was uploaded through **Add Notice** by a logged-in user with upload rights.

Anything else is stored as a Receipt with `gate_result = NOT_NOTICE_SOURCE`, listed as "Not processed: not a notice source", with name, size, source and (for mail) sender and subject only. No content is read. A Partner can choose "Treat as notice", which is logged and routes the file through the manual Add Notice path.

### 2.3 Not-a-notice stop

After text extraction, rules (and AI if enabled) classify the document. If it is classified as not a notice (for example looks like a panchnama, inventory, statement, ledger, bank statement, or AI returns `is_notice = false`):

- Processing stops immediately.
- Extracted text is deleted from `DOCUMENT_TEXT` and from any temp files; staging copy is removed.
- Only file name, hash, source and flag remain (`gate_result = NOT_A_NOTICE`).
- AI is not called again on it.

### 2.4 Tests that must exist

- Spy on `open()` / file readers and the AI client: a file in a No-Read Zone triggers zero content reads and zero AI calls.
- Path tricks (`..`, case change, junction) into a zone are treated as in-zone.
- Gmail message with a No-Read label: no `BODY.PEEK[]` or attachment fetch issued.
- Sender not on the allow-list: Receipt with NOT_NOTICE_SOURCE, no content read.
- Not-a-notice classification: text row deleted, only metadata left.

## 3. Original files and the vault

- Source folders are opened read-only. Files are copied to staging; SHA-256 computed on source and copy; mismatch aborts.
- Settle check: the poller waits until size and modified time are unchanged across two polls before copying; temp files (`~$*`, `*.tmp`, `*.part`, `.crdownload`) are ignored.
- The app never moves, renames or deletes source files or emails.
- Vault files are write-once: if the target name exists, a new version number is used. The app's service account has no delete permission on the vault (NTFS ACL), only create and read.
- All paths are built from IDs and sanitised names, then checked to resolve inside the configured root (path-traversal guard).
- Allowed types: PDF, JPG, PNG, TIFF, DOCX, XLSX, ZIP (configurable). Size limit default 50 MB per file.
- ZIP: listing read with `zipfile.infolist()` only; entries are not extracted automatically. Ratio and count limits flag zip bombs. A user may choose to pull a specific entry, which is then treated as a new manual upload.
- Password-protected PDFs: not cracked. Flagged "encrypted"; a user can enter the password once in the inbox (common for e-filing PDFs using PAN+DOB), it is used in memory only and not stored.

## 4. Gmail access

- IMAP over TLS with App Password. The account needs 2-Step Verification. Workspace accounts may need the admin to allow App Passwords; OAuth is a later option.
- Mailbox selected with `EXAMINE` (read-only) and all fetches use `BODY.PEEK`, so the `\Seen` flag never changes. No `STORE`, `COPY`, `MOVE`, `EXPUNGE` commands exist in the code; a unit test greps the IMAP wrapper to enforce this.
- Outbound SMTP is used only for the daily and escalation emails to staff addresses in the Staff master. A guard refuses any recipient not in the Staff master.

## 5. Secrets

- App Passwords and API keys are encrypted with Fernet. The key lives in a file outside the database and the code folder, readable only by the service account (`C:\ProgramData\CANotice\secret.key`, path configurable by environment variable).
- Secret fields are write-only in the UI: after saving, the form shows "set on dd-mm-yyyy" and a Replace button, never the value.
- Logging filter redacts known secret patterns; secrets and document text are never passed to log calls. A test asserts no secret appears in captured logs.
- Key rotation command re-encrypts all secrets with a new key.
- Backups of the key are kept separately from database backups.

## 6. AI safety

- Per notice category mode: Off / Local only / Cloud allowed. Default Local only for contested categories (search, reassessment, penalty); unknown category defaults to Off.
- Cloud calls use the paid Gemini API (data not used for training under paid terms; to be confirmed by the firm against current Google terms).
- Masking before cloud: PAN (`[A-Z]{5}[0-9]{4}[A-Z]` → `PAN_1`), bank account numbers (9–18 digit runs near "A/c", "account", IFSC), IFSC codes, Aadhaar-like 12-digit numbers, phone numbers, email addresses, and postal addresses (lines with PIN code and preceding address lines). A reversible map is kept in memory only to restore values in the output.
- Only notice text is sent, never the file, never other documents, never names of other assessees.
- Prompt-injection defence: system prompt states the text is untrusted data; text is passed inside a delimited block; output must match a strict JSON schema (`additionalProperties: false`); any deviation is rejected and logged as SCHEMA_FAIL; the AI has no tools and its output can only fill proposal fields that a human reviews.
- AI never approves, files, submits, closes tasks or computes final limitation.
- Timeouts (default 60 s) and failure fall back to rules only.

## 7. Web application

- HTTPS only on LAN (Caddy with internal CA, or IIS with a domain/self-signed certificate installed on office PCs). HSTS on.
- `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `HttpOnly`, `SameSite=Lax`.
- Django CSRF protection, ORM only (no raw SQL with user input), autoescaping templates.
- Content-Security-Policy: `default-src 'self'`; no CDN.
- `ALLOWED_HOSTS` set to the server's LAN name and IP.
- Password hashing: Argon2.
- Lockout and timeouts as in PERMISSIONS.md.
- File downloads served through a view that checks permissions and logs access, never from a public static path.
- PDF previews rendered server-side to images (PyMuPDF), so no client-side PDF scripts run.

## 8. Audit

- Append-only `AUDIT_LOG`. The application DB user has `INSERT, SELECT` only on that table (no `UPDATE, DELETE`, revoked in migration).
- Each row stores `prev_hash` and `row_hash` (SHA-256 of row content + prev_hash). A nightly job verifies the chain and alerts on a break.
- Logged: creates, edits (field diff), approvals, rejections, assignments, status changes, uploads, downloads, restricted-case views, logins, logouts, failed logins, settings changes, secret replacement (event only, not value).

## 9. Database and server

- PostgreSQL listens on localhost only. Separate DB roles: owner (migrations), app (runtime), backup (read).
- Windows: services run under a dedicated low-privilege local account. Vault and staging folders ACL'd to that account and to designated partners.
- BitLocker on the data drive is recommended (decision for the firm).
- Windows Update and antivirus remain on; vault folders are not excluded from scanning.

## 10. Backups (Phase 6)

- Nightly `pg_dump` + vault incremental copy, encrypted (AES via `cryptography` or 7-Zip AES-256) to a second disk or NAS.
- Verification: restore of the dump into a scratch database and hash check of a sample of vault files, logged.
- Documented quarterly restore test.
- No cloud backup unless the firm decides otherwise.

## 11. Things the system will not do

- Read, OCR, hash (unless allowed) or analyse seized material or working papers.
- Delete, move, mark or label originals or emails.
- Send anything to clients.
- File anything on the income-tax portal.
- Decide limitation or extend deadlines.
