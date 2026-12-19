# Sample Input and Output

All sample data is **synthetic**. The client names, identifiers (PANs and TANs beginning `ZZZ`), amounts and
addresses are fictional, and every generated document carries the watermark **SAMPLE – EDUCATIONAL PURPOSE ONLY**.
No real client or government-issued document is included.

The dataset is produced by `src/docvault/core/demo.py`. The same data is created inside the application by
**Dashboard → Demonstration Mode → Generate sample data**, which writes only into the application's sample sandbox,
and in the repository by `scripts/generate_samples.py`.

> **Expected versus actual.** Sections marked **Expected** describe the design intent. Sections marked **Actual**
> are copied from real runs of the application code on 18 Dec 2026: `scripts/generate_samples.py` (output in
> `samples/example_outputs/`) and `scripts/capture_screenshots.py` (output in `docs/screenshots/`). Timestamps and
> numeric suffixes in generated file names differ between runs.

## 1. Example input folder (`samples/DemoRepository`)

35 files and 12 sub-folders, 2 of them empty. Four fictional clients:

| Client (fictional) | Type | Folder |
|---|---|---|
| Aarav Textiles Private Limited | Company | `Aarav/` |
| Meera Kulkarni | Individual | `Meera/` |
| Sahyadri Agro Traders LLP | LLP | `Sahyadri/` |
| Nimbus Software Solutions Private Limited | Company | `Nimbus/` |

```
DemoRepository/
├─ Aarav/ Accounts, Bank, GST, Legal, Notices, Purchase, Sales, Archive 2019 (empty)
├─ Meera/ Bank, ITR, Notices, TDS, PAN_details_sheet.txt
├─ Nimbus/ Financials_FY2023-24.xlsx, Independent_Auditors_Report_FY2023-24.pdf, MOA_Nimbus.docx
├─ Sahyadri/ Bank, GST, Letters, Scans/scan0001.png (image, OCR)
├─ Downloads/ INV-2023-24-0147 - Copy.pdf (duplicate), ITR copy.pdf (duplicate), statement (1).csv (duplicate)
├─ Inbox/ corrupt_statement.pdf, protected_invoice.pdf (password), notes_empty.txt (0 bytes),
│         legacy_ledger.tally (unsupported), misc document final (1).docx, Invoice_conflicting_dates.pdf
└─ Old Scans/ (empty)
```

## 2. Example documents

| File | Format | Purpose in the demonstration |
|---|---|---|
| `Aarav/Sales/INV-2023-24-0147.pdf` | PDF | Tax invoice with GSTIN, invoice number and date |
| `Aarav/GST/GSTR3B_Mar2024.pdf` | PDF | GST return with return period and ARN |
| `Aarav/Notices/ASMT10_notice.pdf` | PDF | GST notice with reference number |
| `Meera/TDS/Form16_FY2023-24.pdf` | PDF | TDS certificate with a TAN |
| `Meera/ITR/ITR-V_AY2024-25.pdf` | PDF | ITR acknowledgement; FY derived from AY |
| `Aarav/Bank/Aarav_BankStatement_FY2023-24.xlsx` | XLSX | Spreadsheet extraction |
| `Meera/Bank/Meera_statement_Q4.csv` | CSV | CSV extraction; modified during the monitoring demo |
| `Sahyadri/Scans/scan0001.png` | PNG | Image read with local OCR |
| `Inbox/protected_invoice.pdf` | PDF | Password-protected; reported, not opened |
| `Inbox/corrupt_statement.pdf` | PDF | Corrupt file; reported, audit continues |

## 3. Classifications

**Expected:** each document falls into its natural category; corrupt, empty and unsupported files stay
Unclassified; documents with no extractable content go to review.

**Actual** (from `samples/example_outputs/run_summary.json`; a score is an uncalibrated model score):

| File | Category | Method | Score | Client | FY |
|---|---|---|---|---|---|
| Financials FY23-24 final.pdf | Financial statements | rule+ml | 0.98 | Aarav Textiles Private Limited | 2023-24 |
| TaxAudit_3CA_3CD_FY2023-24.pdf | Audit report | rule+ml | 0.91 | Aarav Textiles Private Limited | 2023-24 |
| gstr1 feb.pdf | GST return | rule+ml | 0.95 | Aarav Textiles Private Limited | 2023-24 |
| RegistrationCertificate.pdf | GST registration certificate | rule+ml | 0.97 | Aarav Textiles Private Limited | 2017-18 |
| ASMT10_notice.pdf | GST notice | rule+ml | 0.90 | Aarav Textiles Private Limited | 2022-23 |
| credit note 12.pdf | Credit note | ml | 0.96 | Aarav Textiles Private Limited | 2023-24 |
| ITR-V_AY2024-25.pdf | ITR acknowledgement | rule+ml | 0.96 | Meera Kulkarni | 2023-24 |
| Intimation_143(1).pdf | Income Tax notice | rule+ml | 0.72 | Meera Kulkarni | 2023-24 |
| Form16_FY2023-24.pdf | TDS certificate | rule+ml | 0.97 | Meera Kulkarni | 2023-24 |
| scan0001.png (OCR) | Tax invoice | rule+ml | 0.92 | Sahyadri Agro Traders LLP | 2024-25 |
| MOA_Nimbus.docx | Incorporation document | rule+ml | 0.94 | Nimbus Software Solutions Private Limited | *(none – not invented)* |
| misc document final (1).docx | Other documents | ml | 0.64 | *(none)* | *(none)* |
| protected_invoice.pdf | Tax invoice (from file name only) | ml | 0.79 | – | – (review pending) |
| corrupt_statement.pdf, notes_empty.txt, legacy_ledger.tally | Unclassified | – | – | – | – |

Audit totals (actual): 35 files, 274,077 bytes, 32 classified, 3 unclassified, 1 awaiting review, 3 duplicates,
28 findings. Findings by type: inconsistent naming 11, missing metadata 4, duplicate 3, empty folder 2, and one each
of unsupported format, password protected, missing expected document, low confidence, empty file, corrupt file,
conflicting dates and ambiguous period.

## 4. Duplicate detection example

Duplicates are matched by SHA-256 of content, not by name (test T-AUD-03).

| Original | Duplicate | Basis |
|---|---|---|
| `Aarav/Sales/INV-2023-24-0147.pdf` | `Downloads/INV-2023-24-0147 - Copy.pdf` | identical SHA-256 |
| `Meera/ITR/ITR-V_AY2024-25.pdf` | `Downloads/ITR copy.pdf` | identical SHA-256 |
| `Meera/Bank/Meera_statement_Q4.csv` | `Downloads/statement (1).csv` | identical SHA-256 |

Actual output: `samples/example_outputs/DocVault_duplicates_*.csv`. With the default "leave duplicates" policy, the
organisation plan marks one copy of each group `skip` and never deletes it.

## 5. Organisation output structure

**Expected:** hierarchy option A, *Client / Financial Year / Document Type*, with naming template
`{client}_{category}_{fy}_{date}_{ref}`, Copy Mode, and placeholders where metadata is missing.

**Actual** (preview rows from `samples/example_outputs/DocVault_suggested_plan_*.csv`):

```
DemoOrganised/
├─ Aarav Textiles Private Limited/
│  ├─ FY 2023-24/Financial statements/Aarav-Textiles-Private-Limited_FinancialStatements_FY2023-24_2024-03-31.pdf
│  ├─ FY 2023-24/GST return/Aarav-Textiles-Private-Limited_GST-Return_FY2023-24_2024-04-18_AA2704240012345.pdf
│  └─ FY 2022-23/GST notice/Aarav-Textiles-Private-Limited_GST-Notice_FY2022-23_2024-06-14_ZD2706240011223.pdf
├─ Meera Kulkarni/FY 2023-24/TDS certificate/…
├─ Nimbus Software Solutions Private Limited/REVIEW_REQUIRED/Incorporation document/
│     Nimbus-Software-Solutions-Private-Limited_Incorporation_REVIEW_REQUIRED.docx
├─ Sahyadri Agro Traders LLP/REVIEW_REQUIRED/GST return/Sahyadri-Agro-Traders-LLP_GST-Return_REVIEW_REQUIRED.pdf
└─ UNKNOWN_CLIENT/REVIEW_REQUIRED/UNCLASSIFIED/UNKNOWN_CLIENT_UNCLASSIFIED_REVIEW_REQUIRED.pdf
```

In the GUI run (`docs/screenshots/04_organise_executed.png`), 32 files were copied and hash-verified, and the
originals were unchanged. Undo was verified separately in the core smoke test: 32 undone, no conflicts.

## 6. Monitoring event example

**Actual**, from `scripts/generate_samples.py`. The demo folder was registered, then a baseline reconciliation ran,
then **Simulate changes** ran, then a second reconciliation:

| Event | File | Detail |
|---|---|---|
| Modified | `Meera/Bank/Meera_statement_Q4.csv` | content hash changed; previous hash kept as a version; alert raised |
| New file | `Inbox/New_TaxInvoice_<time>.pdf` | hashed, classified as Tax invoice (FY 2024-25), registered |
| Renamed | `letter to bank.docx` → `Sahyadri_BankLetter_2024-11-18.docx` | same hash, document identity preserved |

Reconciliation summary (actual): new 1, modified 1, renamed 1, moved 0, deleted 0, reappeared 0, unchanged 33.
The same three events were detected live by the watchdog observer in the GUI run
(`docs/screenshots/05_monitor_activity.png`). Wording in the application is deliberately neutral: "Modified file",
not "unauthorised change".

## 7. Exception report example

**Actual**, from `samples/example_outputs/DocVault_integrity_exceptions_*.csv` (hashes shortened, paths relative):

| Detected | Source | Type | Path | Previous SHA-256 | Current SHA-256 | Details |
|---|---|---|---|---|---|---|
| 15:23:09 | monitor | Renamed file | `Sahyadri/Letters/Sahyadri_BankLetter_2024-11-18.docx` | | b41386682ee2a67d | Document identity preserved by SHA-256 match. |
| 15:23:09 | monitor | Modified file | `Meera/Bank/Meera_statement_Q4.csv` | 380831aebefd8c35 | 0bad1aac4420c2b6 | Content hash changed relative to the recorded baseline (previous hash preserved in version history). |
| 15:23:08 | audit #1 | Corrupt or unparseable file | `Inbox/corrupt_statement.pdf` | | | PDF could not be parsed: PdfStreamError |

The audit summary report (`DocVault_audit_summary_*.pdf/.xlsx`) lists every finding with its severity class
(`exception`, `review` or `info`). For example, password-protected, empty-file and conflicting-dates findings are
classed `review`, and the unsupported `.tally` file is classed `info`. `DocVault_missing_expected_*.csv` shows the
example checklist item that was not found.
## 8. Learning-from-correction example

**Actual**, from the GUI run (`docs/screenshots/10_learning_centre.png`):

1. `misc document final (1).docx` was classified **Other documents** (ml, 0.64).
2. The user corrected it to **Correspondence**. The correction was stored in `classification_corrections`, and a
   labelled sample was added to `training_samples` (721 samples: 720 synthetic, 1 user).
3. **Train Candidate Model** created model **v2** with status *candidate*, evaluated on a 145-sample held-out split:
   accuracy 1.000, macro F1 1.000, against the active v1 on the same split at 1.000.
4. v2 stays inactive until the user clicks **Activate Selected Candidate…** and confirms. Rollback to v1 remains
   available.

Because the data is synthetic and dominated by generated samples, these perfect scores show that the workflow runs.
They are not evidence of real-world accuracy.
