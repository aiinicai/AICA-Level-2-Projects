<p align="center"><img src="docs/icon.png" width="120" alt="PDF Toolkit icon"></p>

<h1 align="center">PDF Toolkit for Chartered Accountants</h1>

<p align="center">
<b>One private, offline Mac app for every PDF task in a CA practice:</b><br>
merge · split · page editing · <b>true redaction</b> · password protection · stamping · compression · PDF → Excel
</p>

<p align="center">
<a href="../../releases/latest"><b>⬇ Download for Mac</b></a> ·
<a href="docs/PROJECT_REPORT.md">Project report</a> ·
AICA Level 2 project
</p>

![Redact screen](docs/screenshots/redact.png)

## Why this project

Chartered Accountants handle bank statements, KYC documents, audit working papers, forensic evidence and client reports as PDFs every day. The usual tools create three problems:

1. **Confidentiality:** free online PDF tools require uploading client documents to unknown servers.
2. **False security:** "redaction" by drawing a black box leaves the text underneath. It can be copied out, and names often survive in bookmarks, properties or hidden layers.
3. **Repetitive work:** splitting files to meet portal upload limits, numbering annexures, unlocking bank statements and re-typing tables into Excel take hours of manual effort.

PDF Toolkit does all of this on the user's own Mac. **No file ever leaves the computer.**

## Features

| Tool | What it does |
|---|---|
| **Merge** | Combine PDFs and scanned images (JPG/PNG/TIFF) in any order, with a bookmark for each file |
| **Split** | Split by every page, page ranges, every N pages, selected pages, **maximum file size** (portal limits) or **bookmarks** (one file per annexure) |
| **Pages** | Thumbnail editor: rotate, delete, reorder, insert blank pages or pages from another PDF, export pages as PNG/JPG |
| **Redact** | **True redaction:** text, image pixels and drawings are deleted from the file, not just covered. It finds PAN, Aadhaar, GSTIN, TAN, CIN, IFSC, mobile numbers, e-mail addresses and bank/card numbers automatically. You can draw boxes by hand. Text you box is also removed wherever else it appears. Bookmarks, tags and metadata are cleaned. Finally, the saved file is re-searched |
| **Protect** | AES-256 password protection with print/copy/edit permissions; batch-unlock files with known passwords; **pre-send check** listing everything hidden in a file (properties, bookmarks, comments, attachments, hidden text, earlier versions), with one-click cleaning |
| **Stamp** | Page numbers, headers/footers, watermarks, annexure/Bates numbers ("ANX/PNB/00001"), signature and seal images. Font, size, colour, opacity, angle, position and box design are all adjustable, with a live preview |
| **Compress** | Four levels, from lossless to 72 dpi; batch processing |
| **PDF → Excel** | Ruled and borderless tables (bank statements, ledgers). Amounts like `1,23,456.78` and `(500.00)` become real numbers; account numbers stay text |

Optional **OCR** (Tesseract) reads text inside scanned pages, both for redaction and for Excel export.

## Screenshots

<table>
<tr><td><img src="docs/screenshots/merge.png" alt="Merge"><br><sub>Merge</sub></td>
<td><img src="docs/screenshots/pages.png" alt="Pages"><br><sub>Page editor</sub></td></tr>
<tr><td><img src="docs/screenshots/redact-preview.png" alt="Redaction preview"><br><sub>Redaction preview: red = will be removed</sub></td>
<td><img src="docs/screenshots/protect-check.png" alt="Pre-send check"><br><sub>Pre-send check</sub></td></tr>
<tr><td><img src="docs/screenshots/stamp.png" alt="Stamp"><br><sub>Stamp designer with live preview</sub></td>
<td><img src="docs/screenshots/excel.png" alt="PDF to Excel"><br><sub>PDF → Excel</sub></td></tr>
</table>

## True redaction: before and after

![Before and after redaction](docs/screenshots/redaction-before-after.png)

How each redaction is carried out:

1. **Characters are deleted** from the page content. Thin cuts through the middle of each letter mean neighbouring lines are never touched.
2. **Image pixels are overwritten** under every box, so scanned text is gone as well.
3. **Covered drawings are deleted**, and so are form fields, comments and links on top of the box.
4. **Boxed text is searched elsewhere:** it is removed wherever else it appears, for example a client name repeated in page headers.
5. **Bookmarks, page labels and accessibility tags are removed.** Reports often copy names and account numbers into them.
6. **The file is scrubbed and rewritten:** properties, XMP metadata, attachments, scripts and hidden replacement text are removed, and the file is saved as a new file with no earlier versions inside.
7. **The result is verified:** the saved file is re-opened and every string stored in it is searched again. The app also warns if the file name itself contains a redacted word.

## Installation (Mac)

1. Install **Python 3.12 or 3.13** from [python.org](https://www.python.org/downloads/macos/).
2. Download `PDF-Toolkit-for-Mac.zip` from **[Releases](../../releases/latest)**, unzip it and drag **PDF Toolkit** into *Applications*.
3. On first launch, macOS says it "could not verify" the app, because it is not signed with a paid Apple developer certificate. Click **Done**, then open **System Settings → Privacy & Security → Open Anyway**. This is needed only once.

Optional OCR: `brew install tesseract`

## Run from source

```bash
python3 -m pip install -r requirements.txt
python3 app/pdf_toolkit_app.py          # desktop app
python3 app/pdf_cli.py --help           # command line
```

## Tests

51 automated tests generate their own fictitious sample documents and check every tool. This includes leak tests that search the raw bytes of redacted files for the removed names and numbers.

```bash
python3 -m pip install -r requirements-dev.txt
pytest
```

The tests also run automatically on GitHub for every change (see *Actions*).

## Build the Mac app

```bash
python3 build/build_app.py      # → build/dist/PDF Toolkit.app and PDF-Toolkit-for-Mac.zip
```

## Project structure

```
app/
  pdf_engine.py        all PDF processing (no user interface)
  pdf_toolkit_app.py   desktop interface (CustomTkinter)
  pdf_cli.py           command-line interface
  main.py              start-up file used inside the Mac app
  assets/              logo and icons
build/                 Mac app builder, launcher, icon generators
tests/                 automated tests (pytest)
docs/                  project report and screenshots
```

## Technology

Python 3 · [PyMuPDF](https://pymupdf.readthedocs.io) (MuPDF) · [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) · [openpyxl](https://openpyxl.readthedocs.io) · optional [Tesseract OCR](https://github.com/tesseract-ocr/tesseract)

## Use of AI

- **Building:** the app was developed with an AI coding assistant (Claude, by Anthropic), working from the author's requirements as a practising CA. The author tested each version on real-world documents and directed the fixes. For example, an independent AI tool managed to recover a client name from the bookmarks of a "redacted" file. That led to bookmark/tag removal, whole-file verification and the file-name check. The case is described in the [project report](docs/PROJECT_REPORT.md).
- **In the app:** optional OCR uses Tesseract's neural-network (LSTM) text recogniser to read scanned pages. Identifier detection (PAN, Aadhaar, GSTIN …) uses deterministic patterns, so its results are explainable and repeatable.

## Responsible use and limitations

- All processing is local. No telemetry, accounts or uploads.
- OCR can misread text. Always review OCR-based redactions in the preview.
- Scanned pages without OCR can only be redacted with hand-drawn boxes. The app lists such pages.
- Unlocking is meant for files the user is entitled to open: the password must be known.
- Keep originals. Redaction is permanent in the saved copy.

## Author

**CA Rajesh Arya**

## Licence

[GNU AGPL-3.0](LICENSE). PyMuPDF, which this project uses, is licensed under AGPL-3.0, so the project is published under the same licence.
