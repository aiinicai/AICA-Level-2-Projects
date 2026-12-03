# PEERLENS ASSURANCE 1.3.7 — Single Reviewer Edition
**Created by:** CA Siddhi Parekh  
*Precision in Selection. Privacy in Processing.*

---

## 1. Quick Start & Direct Dashboard Startup
* **Launch:** Run `run_application.bat`. The blank dashboard opens automatically without login, administrator setup, or account passwords.
* **Audit Attribution:** `Local Reviewer` acts as a fixed audit attribution label, not a verified identity.
* **Isolation:** No new account files are created, and previous firm accounts remain untouched.
* **Security:** Operate strictly on your own protected Windows desktop, and lock Windows (`Win+L`) whenever unattended.
* **Testing Notice:** Independent validation remains pending; use fabricated inputs for testing.

---

## 2. New Assignment & Data Import

### Step 1: Assignment Setup
1. Navigate to **Security & Privacy > New assignment**.
2. Configure the **Practice Unit**, actual review **start/end dates** (initial dates are defaults only), **branch**, and all **applicable partners**.
3. Under **Financial Information**, enter annual revenue from assurance service clients in full INR rupees (e.g., `4,00,00,000`).

### Step 2: System Capacity & Safety Ceilings
There is no fixed 5-partner or 1,500-UDIN application cap. Large data loads depend on available system memory—use separate files or batches when needed without omitting records.

| Parameter | System Ceiling |
| :--- | :--- |
| **Source File Size** | 30 MB |
| **Expanded Workbook Size** | 150 MB |
| **Sheet Dimensions** | 100,000 rows × 250 columns per sheet |
| **Encrypted Snapshot** | 100 MB |

### Step 3: UDIN Excel Import
1. Confirm confidentiality in **Security & Privacy**.
2. Go to **UDIN Excel Import > Select files / Select folder**. Combined multi-year files are accepted; select **All review years**.
3. **Column Mapping:** The exact 10 columns in `UDIN SAMPLE FORMAT.xlsx` map automatically (partner, branch, signing date, engagement type, and financial columns).
   * Select partner/office defaults *only* for blank or absent values; names must match master records.
   * **PAN** and **status** are optional under *Advanced mapping*.
   * Financial amounts marked in **lakhs** convert internally to **crores** for comparison. Borrowing and net worth are retained for reference only.
4. Click **Confirm & Import**, then review all exceptions and completeness.
   * *Note:* No Form 1 upload is required. Syntax validation does not authenticate UDINs—verify unavailable ICAI facts externally.

### Step 4: Sampling & Reporting
1. Open **Automated Sampling**, enter the requested count (`0` = ordinary minimum, or a larger number), and click **Generate samples**.
2. In **Final Sample Selection**, add, remove, or replace items with documented justification, then click **Finalise provisional selection**. *(Decision-support tool only; does not constitute ICAI approval.)*
3. Export Excel/PDF reports via **Reports** after confirming export permissions. Empty or stale selections are blocked. **Reports are plaintext—store them securely.**

---

## 3. Backup & Peer Review Board Queries

### Creating Backups
* After finalising and before submission, go to **Security & Privacy > Create backup**.
* Enter the **stage/reason**, a **non-confidential assignment code**, a **private local folder** (defaults to your local backup directory), and a **project passphrase**.
* Each backup generates a new timestamped, encrypted `.peer` file. **Keep the passphrase safe—there is no recovery option.**
* Back up again before any material revision, and maintain an authorized offline second copy on protected storage.

### Responding to Board Queries
1. Go to **Security & Privacy > Retrieve older backup**, select the target `.peer` file by assignment code/date, and enter its original passphrase.
2. The original file remains untouched; the restored project opens as an unsaved working copy. *(Opening a timestamped backup via **Open Existing Project** also treats it as a working copy.)*
3. Review the preserved selection, then replace/add/remove samples or rerun with a documented reason.
4. Revalidate, finalise if appropriate, export the revised selection, and use **Save Project As** with a new filename.
5. Create a fresh backup noting the revision reason, and retain earlier snapshots per applicable retention obligations.

> **Version & Access Notes:** Previous firm-account projects with a different reviewer ID remain in the earlier version; this edition does not transfer ownership. Windows access controls protect the active session—never share passphrases.

---

## 4. Installation, Build & Validation

### Installation & Local Build
* **Setup:** Run `install_dependencies.bat`, followed by `run_application.bat`.
* **Runtime Path:** Installed at `%LOCALAPPDATA%\PL12R1\v` to avoid Windows long-path limits, with zero runtime internet dependency.
* **Executable Build:** Run `build_exe.bat` to build locally, and `open_exe_folder.bat` to locate the output. Keep the entire one-folder distribution intact and do not disable Windows security.
* **Compatibility:** New Local Reviewer `.peer` files reopen with their original passphrases. Retain **V1.3.0** for earlier account-owned assignments.

### Validation & Compliance Disclaimer
* Windows GUI, EXE, and native network checks remain pending. Independently verify actual UDIN formats, security, ICAI rules, and unassessed cases before processing live data.
* Use fabricated test data only until independent validation is complete. There is no ICAI endorsement or legal compliance certification. See `SECURITY.md` and `RELEASE_CHECKLIST.md`.

---

## 5. Release History & Feature Updates

### V1.3.3 — Fixed Row-1 UDIN Mapping
* Uses the actual first row of each worksheet as the header; keep row 1 as headers and row 2 onward as data.
* Any worksheet without **exactly one** recognized UDIN heading in row 1 is skipped and flagged in the import summary (do not map financial summaries headed *Particulars / years*).
* Every valid worksheet is confirmed once, and the source file remains untouched. Select **All review years** for combined files.

### V1.3.4 — Import First, Validate Afterwards
* **Non-Destructive Reading:** Imports available mapped values even when individual records are incomplete. XLSX formulas are never executed; the reader extracts the last saved cached result. Formula cells without usable cached results and Excel error cells remain blank with import notes. *(Review potentially stale cached values before reliance. CSV formula text without saved results is left blank; legacy XLS cached values are read via `xlrd`.)*
* **Row-Level Exceptions:** Only the UDIN heading is mandatory for mapping. Missing/invalid UDINs, signing dates, identities, services, partners, or offices trigger row-level exceptions rather than whole-sheet rejections. Blank financial amounts, borrowing, net worth, PAN, and status do not reject usable rows.
* **Handling Incomplete Data:** Existing sampling rules evaluate eligible rows only. Incomplete rows are retained for correction, encrypted backup, and provisional reports, though unresolved critical records block finalisation. Fully blank and serial-only rows are ignored.
* **Correction Workflow:** Use the **Validation & Exceptions** page to view all imported rows, import notes, and exact source locations (file/sheet/row), and click **Review / correct selected row** for critical exceptions. Missing financial figures are never replaced by zero.

### V1.3.5 — Account for Every Imported Row
* **Comprehensive Totals:** Import Status totals now account for unmatched partners, missing signing dates, and out-of-scope partner/year groups.
* **Bulk Reconciliation:** In **Import Status**, scroll to *Source worksheet reconciliation / bulk correction*, select a group, and click **Confirm partner / office for selected source group**. Assign verified master entries with a documented reason (confirm the actual signing office rather than defaulting to head office).
* **Date Scope Fixes:** If a file was mistakenly restricted to a single year, check **Use actual signing dates / all review years**. Actual signing dates are never altered.
* **Service & Exception Resolution:** Check the *reasons-not-eligible* column for remaining issues. Verify identical nonblank unrecognized service descriptions in bulk via the lower table, and use **Validation & Exceptions** for individual missing dates, UDINs, blank descriptions, or conflicting records.
* **Project Continuity:** Reopen saved V1.3.4 single-reviewer assignments via passphrase without reimporting, verify totals, and regenerate samples after corrections. Never mark missing years `NIL` unless independently confirmed. *(Tested on fabricated workbooks matching 46 + 36 + 128 + 107 row counts.)*

### V1.3.6 — ICAI Ten-Criterion Selection Revision
* Refer to `RULE_IMPLEMENTATION.md` for supplied PDF/Excel rule mapping, evidence entry, and workflow details.
* **ICAI Selection Criteria** now supports optional selection-only evidence and firm-age exception confirmation.
* Preserves both statutory maximum and supplementary statutory/tax maximum limits, covers all verified service types, and reinstates identified advisory clients.
* Mandatory selections execute prior to proportion-aware fill. Historical saved selections from earlier rule versions must be regenerated before exporting (existing backups remain intact).

### V1.3.7 — Targeted Intake Revisions
Follow this workflow to update specific partners, years, or worksheets without rebuilding an entire assignment:

1. **Backup First:** In **Security & Privacy**, create an encrypted backup of the current assignment before modifying the imported population.
2. **Open Revision Panel:** Navigate to **UDIN Excel Import > Revise previously imported UDIN data > Remove data by partner / financial year**.
3. **Remove Targeted Scope:** Select the signing partner and target signing financial year (or *All financial years* / *Missing / invalid signing date*), enter a revision reason, and verify the exact row count before confirming. Other partners and years remain untouched.
4. **Scoped Re-Import:** Click **Import revised data for partner / financial year**, select the identical scope you just removed, and choose only the revised file(s). The importer pulls only matching partner/year records—even from multi-partner or multi-year workbooks—while logging non-matching or already-retained rows in the import summary. Reconcile source names and dates before relying on results (unknown signing dates are never assigned a year by assumption).
5. **Worksheet-Level Replacement:** To replace an entire worksheet or clear unassigned partner records, select it under **Remove a specific source worksheet**, click **Remove selected source worksheet**, and re-import the corrected sheet via **Select files** *(use scoped import instead if it spans a partially retained partner/year)*.
6. **Revalidate & Export:** Review **Import Status** and **Validation & Exceptions**, reconfirm applicable ICAI criterion evidence, regenerate samples, and export fresh Excel/PDF reports.

> **Impact of Revisions:** Only the active assignment is modified; existing backups and original source files remain untouched. Any removal or re-import invalidates prior selections/approvals and blocks exports of stale selections. Treat previously exported files on disk as historical. Adjust requested sample counts if needed for the updated population (the selection algorithm remains unchanged from V1.3.6, and old V1.3.6 `.peer` projects remain compatible).
