# PDF Toolkit for Chartered Accountants: Project Report

**AICA Level 2 Certificate Course: Project**

| | |
|---|---|
| **Submitted by** | CA Rajesh Arya |
| **Membership No.** | *581614* |
| **Batch** | *B118* |
| **Repository** | *https://github.com/aiinicai/AICA-Level-2-Projects/tree/main/CA-Rajesh-Arya-PDF-Toolkit* |

> *If your batch requires the standard AICA declaration, insert it here.*

---

## 1. Introduction

PDF is the working format of a CA practice: bank statements, KYC documents, financial statements, audit and forensic working papers, notices, replies and reports. Practitioners use a patchwork of tools to handle them: online converters, trial versions and manual retyping. These tools are often unsafe for confidential client data.

This project builds **PDF Toolkit**, a single desktop application for macOS. It covers the PDF tasks of a practice end-to-end and runs **entirely on the user's own computer**. It was built with the help of an AI coding assistant, which shows the course's theme: moving *from using AI to building with AI*.

## 2. Problem statement

1. **Confidentiality risk.** Free online PDF services require uploading client documents. This conflicts with the professional duty of confidentiality and with data-minimisation expectations under the Digital Personal Data Protection Act, 2023.
2. **Ineffective redaction.** Drawing black boxes over text does not remove it. Even proper tools may leave names in bookmarks, document properties, accessibility tags or earlier versions saved inside the file.
3. **Manual, repetitive work.** Several jobs eat into professional time:
   - splitting files to meet portal upload limits
   - numbering annexures and adding Bates numbers to evidence
   - unlocking password-protected bank statements
   - compressing scans
   - re-typing statement tables into Excel

## 3. Objectives

- One app for all routine PDF work, so other tools are no longer needed.
- **Verifiable** redaction: the content is removed, and the result is checked automatically.
- Features shaped by audit, forensic and tax practice: Indian identifier detection, annexure numbering, amounts converted in Indian number format, portal size limits.
- A modern, simple interface for non-technical users.
- Automated tests to prove each function works.

## 4. Solution overview

```mermaid
flowchart LR
    UI["Desktop app<br/>pdf_toolkit_app.py"] --> ENG["PDF engine<br/>pdf_engine.py"]
    CLI["Command line<br/>pdf_cli.py"] --> ENG
    ENG --> MU["PyMuPDF / MuPDF<br/>read · edit · render"]
    ENG --> XL["openpyxl<br/>Excel output"]
    ENG -. optional .-> OCR["Tesseract OCR<br/>(neural network)"]
```

The **engine** has no user interface, so the same code serves the desktop app, the command line and the tests. The **desktop app** is packaged as a single `PDF Toolkit.app` with its own icon, for both Apple Silicon and Intel Macs.

| Module | Key capabilities |
|---|---|
| Merge | PDFs and images in any order, bookmark per file, password-protected inputs |
| Split | By page, range, every N pages, selection, maximum MB, bookmarks |
| Pages | Thumbnail editor: rotate, delete, reorder, insert; export pages as images |
| Redact | Words, Indian identifier patterns, hand-drawn boxes, OCR for scans; removal of boxed text wherever else it appears; bookmark/tag/metadata cleaning; whole-file verification |
| Protect | AES-256 encryption with permissions; batch unlock with known passwords; pre-send check and clean copy |
| Stamp | Page numbers, headers/footers, watermarks, annexure/Bates numbers, images, with full design control and live preview |
| Compress | Four levels, batch processing |
| PDF → Excel | Ruled and borderless tables; Indian-format amounts converted to numbers; summary sheet |

## 5. Methodology

The project followed an iterative build–test–review cycle:

1. **Requirements** set by the author from day-to-day practice: transaction audits, forensic audits and bank engagements.
2. **AI-assisted development.** The AI assistant proposed the design and wrote the code. It also generated realistic but fictitious test documents.
3. **Testing on practice-like documents** by the author, with feedback to the AI.
4. **Refinement.** Interface redesign, Mac app packaging, a custom logo, and new modules (Pages, Protect, Stamp).

### Case study: a redaction leak found and fixed

An early version deleted the redacted text from every page correctly. However, when the author gave a "redacted" portfolio statement to an independent AI tool, it **recovered the client's name and account code**. The tool read them from the PDF's **bookmarks**, which the bank's report generator had filled with client details. The file name also contained the client's name.

The fix went beyond the immediate issue:

- bookmarks, page labels and accessibility tags are removed by default, and cleaned if kept;
- text inside a hand-drawn box is automatically removed wherever else it appears;
- hidden "replacement text" (ActualText) is stripped;
- verification now scans **every string stored in the file**, not only the visible text;
- the app warns when a file name contains a redacted word;
- a regression test reproduces the leak and checks that the raw file bytes no longer contain the name.

A second issue was found during testing. Newer versions of the PDF library shifted the words that follow a redaction out of position. The library is now pinned to a tested version, and the app runs a self-test at start-up.

These incidents show why AI-built tools must be **tested adversarially by a domain expert**. They also show that AI can help both to build the safeguard and to find its weaknesses.

## 6. Use of artificial intelligence

| Where | How |
|---|---|
| Development | An AI coding assistant (Claude, by Anthropic) designed and wrote the code, test suite, icon and documentation, working from the author's instructions and reviews |
| Verification | An independent AI tool was used as an "attacker" to try to recover redacted content. This exposed the bookmark leak |
| In the product | Optional OCR uses Tesseract's LSTM neural network to read scanned pages for redaction and Excel export |
| By design, not AI | Identifier detection uses deterministic patterns, so results are explainable and repeatable. This matters for audit evidence |

## 7. Testing and validation

The repository includes **51 automated tests** (`pytest`). They generate fictitious sample documents and check:

- every tool: merge, split (all six methods), page editing, image export, compression, Excel extraction;
- redaction:
  - names and identifiers are removed while neighbouring lines stay intact
  - rotated pages are handled
  - scanned-image pixels are overwritten
  - hyphenated names are caught across line breaks
  - the bookmark leak cannot recur (raw-byte scan of the output)
  - the file-name warning appears;
- protection: encryption, permissions, unlocking, pre-send check and cleaning;
- stamping: numbering skips the cover page and follows page rotation; Bates sequences; watermark angle; missing-glyph warnings (e.g. ₹ in fonts that lack it); signature images.

The tests run automatically on GitHub for every change.

## 8. Benefits to the practice

- **Confidentiality:** client documents never leave the computer.
- **Defensible redaction:** removal is verified, and leaks through hidden parts of the file are caught before sending.
- **Time saved** on recurring tasks: annexure numbering, portal size limits, unlocking statements, Excel conversion.
- **Consistency:** standard stamps and watermarks are remembered and reused.
- **No licence costs** for commercial PDF software for these tasks.

## 9. Risks, ethics and limitations

- OCR can misread text. OCR-based redactions must be reviewed visually; the app says so.
- Scanned pages without OCR can only be redacted with boxes. The app lists such pages.
- Unlocking requires the known password and is intended only for documents the user is entitled to open.
- The Mac app is not signed with a paid Apple certificate, so macOS asks for confirmation on first launch.
- PyMuPDF is AGPL-licensed, so the project is published under AGPL-3.0.

## 10. Future scope

- Combining many bank statements into one Excel workbook, with source file and page references
- Searching a folder of PDFs for a name, PAN or account number (forensic evidence review)
- Digital signing with a DSC USB token
- Comparing two versions of a document
- A Windows version

## 11. Conclusion

PDF Toolkit replaces several online and commercial tools with one private, offline application built around the needs of a CA practice. The project shows that a practitioner, working with AI, can build dependable software for their own workflows. It also shows that domain expertise is what keeps such software safe: careful testing, adversarial checking and professional judgement.
