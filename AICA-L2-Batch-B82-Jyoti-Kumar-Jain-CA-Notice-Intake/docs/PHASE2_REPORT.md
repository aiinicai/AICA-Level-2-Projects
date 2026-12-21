# Phase 2 report: vault, folder intake, extraction, Verification Inbox

Built 18-12-2026 on top of the v4 code (case import, quick-edit tables). 117 tests pass on
PostgreSQL 16 with synthetic documents only (28 new in `tests/test_intake.py`).

## What a notice goes through

1. **Incoming Notices folder** (Admin > Notice intake settings). The worker checks it every 2 minutes.
   Temp files (`~$…`, `.tmp`, `.crdownload`, `.part`) are skipped. A file is taken only when its size and
   time are unchanged across two checks, so half-copied files are not read.
2. **Copy and verify.** The file is copied (read-only) into staging and its SHA-256 checked. The original is
   never moved, renamed or deleted. **Add notice** uploads go straight to staging.
3. **Validate.** Allowed types: PDF, JPG, PNG, TIFF, DOCX, XLSX, ZIP; the content must match the extension.
   ZIPs are listed, never extracted.
4. **Duplicate check.** Same SHA-256 as an earlier file = "Duplicate", no second proposal.
5. **Read.** PyMuPDF text, pdfplumber as fallback, Tesseract OCR (English) for scanned pages
   (long scans: first 5 and last 2 pages). Password PDFs wait for a verifier to type the password; it is
   used once and never stored.
6. **Notice or not.** Files that look like panchnamas, inventories, statements on oath, ledgers or working
   papers are stopped and their text and previews deleted. A verifier can override with "It is a notice".
7. **Rules (no AI)** find PAN, DIN, section, Act, AY / tax year / block period, notice date, stated deadline,
   hearing date, authority, ward, demand and penalty amounts, and the addressee, each with its page and the
   text around it.
8. **Suggestions:** assessee (PAN first, then name or business alias), proceeding (from the new
   "Section Hints" column on Proceeding types), open case, vault folder, and related notices (same DIN, or
   same assessee + section + AY). An unknown PAN goes to **Unclassified**; an assessee is never created
   automatically.

## Verification Inbox (partners and named seniors)

Page preview on the left; editable details on the right with what the rules found and where. Warnings
show PAN not in master, PAN/name mismatch, other PANs, same DIN on record, unread pages, "may not be a
notice". Actions: **Approve and file**, Defer (till a date), Send to Unclassified, **Not a notice**
(deletes the text), Reject (reason needed). Approval, in one step:

- uses the chosen case or creates a new one (Case ID as usual, e.g. `RA01 101`);
- files a verified copy in the vault as `Group / Name PAN / AY 2023-24 / RA-01 / Notices / 20261205_Notice_us148_<DIN>.pdf`
  (never overwrites; a second copy becomes `_v2`);
- creates the Notice, links it to an earlier notice if chosen (revised, corrigendum, adjournment),
  and creates suggested tasks from templates;
- keeps both the machine values and what the verifier approved, and writes the audit log.

## Vault

**Documents** menu: search by PAN, name, DIN, section, AY, Case ID, file name, or words in the notice text
(notices only). Browse folders. View or download is logged (Access log for the admin and the case's
partner). Users only see documents of cases they can see; restricted cases stay hidden.

## Section Hints filled in for your codes

Only where blank: SR-04 158BC/158BD, SR-05 153A, SR-06 153C, RA-01 148A, RA-02 148, RA-03 147/144B,
SC-02 143(2)/142(1)/143(3)/144, PN-01 270A/274, PN-02 270AA, PN-03 271 family, AP-01 246A/250,
AP-02 253/254, RC-01 154, DM-01 156, DM-02 220(6), DM-03 244A. SC-01 (CASS) is left blank because CASS
and other scrutiny notices both come under 143(2); the verifier picks. Edit them in Masters > Proceeding types.

## Not in this phase

Gmail download (Phase 3), AI suggestions (Phase 4), reminders (Phase 5), Windows service and HTTPS (Phase 6).
The worker runs in its own window for now.

## Checks run

Identical vs revised notice, same DIN again, password PDF (wrong and right password, password never
stored), scanned PDF via OCR, unknown PAN, PAN/name mismatch, panchnama stopped with no text kept,
bad file content, ZIP not extracted, No-Read Zone file never opened (spied), Incoming folder vs zone
rules, interrupted job resumes with no duplicates, stale job re-queued, vault no-overwrite, logs never
contain document text, approve via the screen, new case on approval, reject / reclassify / defer,
junior cannot verify but can upload, restricted documents hidden, admin settings validation, worker run.
