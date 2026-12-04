# CA PDF Pro — AICA Level 2 Capstone Project

**Submitted by:** CA Mani Gupta  
**Project version:** 0.10.0 (Windows distribution)  
**Application type:** Offline Windows desktop document-processing utility  
## Download and run

[Download CA PDF Pro v0.10.0 for Windows](https://github.com/manigupta1306-afk/AICA-Level-2-Projects/releases/download/v0.10.0/CA_PDF_Pro_0.10.0_Windows.zip)

Extract the entire ZIP and run `CA_PDF_Pro/CA_PDF_Pro.exe`. Keep the `_internal` folder beside the executables.

SHA-256: `7E1B1B2E9810560F6FA41DD50BF5A0BC8AC6ED6D60E44E4E6C48FE128481C40C`.

## Documentation

- [Project report (PDF)](Project_Report.pdf)
- [User manual (PDF)](User_Manual.pdf)
- [Project report (Markdown)](PROJECT_REPORT.md)

## The problem

Chartered accountants frequently receive financial statements, invoices, notices, working papers, and tabular reports in PDF format. Routine tasks such as finding text, extracting tables, combining records and converting documents can require multiple applications. CA PDF Pro aims to consolidate these recurring document workflows into a desktop utility.

## Project scope

The intended modules developed and discussed during the project include:

- PDF viewing, page navigation and text search
- Merge and split
- PDF editing and redaction
- PDF-to-Excel and PDF-to-CSV extraction, including table review
- Document conversions between PDF, Word, text, images and supported office formats
- Batch conversion
- Review of Indian-formatted amounts, negative numbers in brackets and column totals
- Local processing workflows for office documents

**Verification note:** These are reported project features from development history. They have not been independently re-tested as part of this GitHub submission.

## Uploaded evidence reviewed

The supplied archive, `CA_PDF_Pro_0.10.0_Windows.zip`, contains a packaged Windows runtime:

- `CA_PDF_Pro/CA_PDF_Pro.exe`
- `CA_PDF_Pro/PDF_Redaction_Tool.exe`
- `CA_PDF_Pro/_internal/` — compiled/bundled dependency files

The archive contains many third-party Python library files under `_internal`, but **does not contain the application's original editable Python source in an identifiable standalone source folder**. The Windows distribution is intentionally **not committed** here: it is large, and bundling third-party compiled dependencies or redistributing executables is not necessary to review source code.

## Source and reproducibility

**Source code: Pending.** The original project source needs to be added after checking for secrets, client records, certificates, private paths and other sensitive data. Until then, this folder documents the project but is **not a complete reproducible software submission**.

For a complete capstone evaluation, add:

1. First-party Python scripts and UI files.
2. A dependency file derived from imports and tested installation.
3. Setup and usage instructions verified from a clean Windows installation.
4. Screenshots from real application runs (with synthetic documents).
5. Test results with environment and outcome.
6. Optional safe-to-share sample inputs and expected outputs.

## Intended users

Chartered accountants, tax practitioners, audit teams and administrative staff handling PDF-heavy office work.

## Data protection and limitations

- Do not upload real client tax records, GST data, financial statements or identity documents to a public repository.
- Redaction should be validated by searching/extracting text from the saved output; merely covering content visually does not remove it.
- Document conversions can change layout, formulas or table structure and need user review.
- Electronic signature features, where present, require separate verification of certificates and applicable legal requirements.

## Project ownership

Prepared for the AICA Level 2 capstone submission by **CA Mani Gupta**.  
GitHub contributor: [manigupta1306-afk](https://github.com/manigupta1306-afk)

> This README does not assert that the packaged binaries were run or security-audited in the submission environment.
