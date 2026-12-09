# Changelog

## Phase 1: core pipeline for text PDFs
- ingest (pypdfium2 + pdfplumber), per-page text/scan classification, layout rebuild (lines, cells, section headers, wrapped names, tier lines).
- patient identification and cross-report matching (rapidfuzz, thresholds 90 / 75), report-date priority, Indian day-first dates.
- parameter dictionary (318 parameters, glossary, units, conversions), range parsing (single, one-sided, tiers, sex/age specific), validation and confidence scoring.
- command-line runner `python -m core.cli`, runtime socket guard, privacy-filtered logging, settings.
- Unit tests for names, dates, ranges, units, dictionary, patient matching, socket guard.

## Phase 2: OCR path for scans
- RapidOCR engine behind an `OcrEngine` interface (lazy, loaded once), 300 DPI render, deskew, denoise, CLAHE.
- Orientation handling by geometry and header/footer position (RapidOCR reads rotated text with high confidence, so confidence is not a usable signal).
- OCR unit repair: noisy units are fuzzy-matched; unreadable units are assumed from the dictionary and always flagged for review.
- Password-protected PDFs (password used once, never stored), corrupt/empty/non-PDF handling, synthetic scan fixtures (skew, noise, 90 and 180 degree pages).

## Phase 3: analysis engine
- Single-report summary (counts, outside-range grouped by panel, deviation %, severity from settings, critical alerts with placeholder thresholds, glossary lines).
- Multi-report comparison earliest to latest, same-date columns, own-report ranges, range-change marker, trend labels (every row of the specification table), movement lists, trend selection.

## Phase 4: PySide6 user interface
- `app/main.py` entry (`multiprocessing.freeze_support()`, socket guard first, `--selftest`, `--cli`), `app/bootstrap.py` (source runs only: dialog offers to pip-install missing packages).
- Load screen: drag-and-drop of files and folders (non-PDFs rejected with a message, duplicates ignored), per-file status table, background reading on a worker thread with progress bar and Cancel, password prompt (3 tries, never stored).
- Patient grouping: `core/grouping.py` + identity dialog (same person / compare anyway / keep separate); date prompt for reports without a date.
- Review screen: editable table (name, value, unit, range), low-confidence rows first and amber, page preview with a box around the value, report date override, "Remember my name corrections", per-group confirmation.
- Export is **disabled until "Confirm data"** and is withdrawn by any later edit; Excel and/or PDF in a worker thread, trend-chart picker, Open file / Show in folder after saving.
- Settings dialog (cache toggle off by default, thresholds) and "Clear all local data" (`core/privacy.py`); "Start over". The disclaimer is shown on every screen and dialog.
- Password-protected files keep a low-resolution preview in the per-session temp folder so the review screen can still show the page.
- `--selftest`: reads a bundled text report, a bundled scan (OCR) and a 3-report series, writes Excel and PDF, opens the main window offscreen, asserts the network guard is active and blocking; exit code 0/1 plus a log file (a windowed exe has no console).
- Tests (`tests/test_ui.py`, pytest-qt): drop one file / several files / a folder, non-PDF rejection, single-file flow to export, default file name, multi-file ordering, wrong-patient questions (never merged silently), Export disabled until Confirm and after an edit, low-confidence rows first, Cancel during OCR, corrupt/empty PDF among good ones, password flow, disclaimer on every screen, clear-all-local-data.

## Phase 5: exports (built before the UI so the UI can call them)
- `export/model.py`: ONE `ExportModel` (already formatted strings, numbers, flags) that feeds both exporters, so Excel and PDF cannot disagree.
- `export/excel.py` (XlsxWriter): sheets Summary, Comparison, Trends, Abnormal Only, Extracted Data, Needs Review, Disclaimer.
  Comparison has a frozen header and first column, Change and % change as live formulas (cached values supplied), conditional formatting that colours each value by its own report's flag, range-change comments, autofilter.
  Trends uses native Excel charts (value line over a stacked-area reference band). Disclaimer in a top banner and the print footer of every sheet.
- `export/pdf.py` (reportlab + matplotlib): cover, executive summary with the four movement lists, abnormal findings, landscape comparison (split into blocks of 8 dates), trend charts, narrative impressions, disclaimer page; disclaimer and "Page X of Y" on every page; DejaVu fonts embedded.
- `export/files.py`: sanitised default name `{Patient}_Report_Summary_{YYYYMMDD}`, never overwrite (adds " (2)"), Open file / Show in folder helpers.
- Tests (`tests/test_export.py`): sheet names, frozen panes, formulas and cached values, blanks not zero, native charts, PDF page count/text/fonts/landscape/split, Excel-vs-PDF value equality, filename sanitising.

## Phase 6: build and packaging
- `requirements.txt` (RapidOCR package name verified: `rapidocr`), `requirements-lock.txt` (written by the build from the real environment), `run_dev.bat`, `build_exe.bat` (7 steps, readable failures, no parenthesis blocks around paths because OneDrive paths contain brackets), `medcompare.spec`, `installer.iss`, `version_info.txt`, generated icon.
- PyInstaller: one-folder, windowed, no UPX, tkinter and unused Qt modules excluded, Agg-only Matplotlib, RapidOCR models and DejaVu fonts bundled.
- README.md (user and developer guide, SmartScreen and code-signing note), LICENSES.md (LGPL/GPL items flagged), ASSUMPTIONS.md, ACCURACY.md.

## Phase 4b: themes and readability fix
- Fixed: on Windows dark mode the buttons had light backgrounds with inherited white text (unreadable). Every colour is now explicit: `app/ui/theme.py` sets the palette and stylesheet together (Fusion style) for **Light** and **Dark**, plus **System** (follows Windows).
- Theme selector in the main window header; the choice is saved in settings and applied to dialogs too. Review-table highlight rows keep dark text in both themes.
- `tests/test_theme.py`: WCAG contrast >= 4.5 for every text/background pair in both themes (this caught a 4.06 ratio on the dark primary button, now fixed), stylesheet/palette checks, switching and persistence.
