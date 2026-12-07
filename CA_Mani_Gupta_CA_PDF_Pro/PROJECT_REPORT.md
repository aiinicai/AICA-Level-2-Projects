# CA PDF Pro — Capstone Project Report

## 1. Executive summary

CA PDF Pro is a Windows desktop document utility designed for accounting and compliance workflows. It addresses the repetitive effort involved in reading, searching, reorganizing, transforming and extracting data from PDF files.

## 2. Business problem

Financial professionals work with PDFs sourced from clients, accounting systems, government portals and scanned records. Data often must be checked, extracted, rearranged or converted for further work. Using disconnected tools makes these processes less consistent and can increase manual effort.

## 3. Proposed solution

A unified, primarily offline application with reusable modules for PDF manipulation, extraction and conversion. Its purpose is to support a professional's document workflow, **not** to replace verification of accounting figures, statutory filings or confidentiality safeguards.

## 4. Functional modules (reported in project development)

| Module | Intended function | Submission verification |
| --- | --- | --- |
| Viewer and search | Navigate and search PDF pages | Not independently re-tested |
| Merge / split | Combine or divide PDF documents | Not independently re-tested |
| Redaction | Remove confidential areas/text using a redaction workflow | Not independently re-tested |
| PDF to Excel / CSV | Extract and review tabular data | Not independently re-tested |
| PDF to Word / Text | Convert PDF content to editable or plain-text formats | Not independently re-tested |
| PDF to JPG / PNG | Export PDF pages as image files | Not independently re-tested |
| Images to PDF | Assemble image files into PDFs | Not independently re-tested |
| Office to PDF | Convert supported Word, Excel and PowerPoint inputs | Not independently re-tested |
| Batch conversions | Process multiple documents in one workflow | Not independently re-tested |

## 5. Technology notes

The available Windows package includes two executable files and an `_internal` runtime directory, consistent with a bundled Python desktop application. Third-party libraries visible in the runtime include PDF-oriented packages, but that **does not prove exactly how each feature is implemented**.

The editable first-party source code, dependency manifest and development/build scripts have not yet been supplied. Their content should not be inferred from packaged libraries.

## 6. Suggested demonstration scenario

Use only fabricated sample documents to demonstrate:

1. Import a multi-page PDF, navigate and search for a term.
2. Split pages and merge two safe sample PDFs.
3. Extract a synthetic accounting table to Excel; compare totals to the source.
4. Convert a sample PDF to Word and images.
5. Apply redaction to fabricated confidential text and verify that the underlying content is removed.
6. Perform a batch conversion and verify original input files remain untouched.

These are proposed acceptance tests, **not recorded execution results**.

## 7. Expected benefits

- Fewer manual steps when handling recurring office documents.
- Ability to use a consistent workflow across different document tasks.
- Easier review of extracted numeric data before importing elsewhere.
- Potential improvement in local document handling and confidentiality, subject to verification.

## 8. Open items for a final submission

- Add actual project source code and build instructions.
- Perform a credentials/PII scan of every first-party source file and sample.
- Capture genuine screenshots and an operating-system-specific installation test.
- Document test outcomes, known limitations and supported formats.
- Confirm licences for any third-party resources to be redistributed.

## 9. Conclusion

The capstone's aim is to translate repetitive CA office document procedures into a focused desktop tool. The current GitHub branch is an **interim documentation stage** until source and validation evidence are added.
