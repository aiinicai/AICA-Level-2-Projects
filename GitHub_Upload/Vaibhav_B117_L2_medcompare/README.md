# MedCompare

Offline Windows desktop app that reads medical-report PDFs (typed, scanned or mixed), summarises one report, or compares several
reports of the same person from earliest to latest, and exports the result as Excel and/or PDF.

> **Automated summary for convenience only. Verify against the original report and consult a qualified doctor.**
> MedCompare never diagnoses. It only restates values against the reference range printed on each report.

* 100 % offline: no network, no telemetry, no downloads. A runtime guard blocks sockets and the self-test proves it.
* Nothing is guessed silently: doubtful values are highlighted and must be confirmed by you before anything can be exported.
* Your data stays on your computer. Temporary page images are wiped on exit; there is a "Clear all local data" button.

---

## Part 1. User guide

### Install and start
* **Zip:** unzip `MedCompare-1.0.0-win64.zip` anywhere (for example `C:\Apps`) and double-click `MedCompare\MedCompare.exe`.
  Keep the whole folder together; do not move `MedCompare.exe` out of it.
* **Installer** (only if the builder had Inno Setup): run `MedCompare-Setup-1.0.0.exe`. It installs for the current user, no administrator rights.
* **Windows SmartScreen** may say *"Windows protected your PC"* the first time, because the program is **not code-signed**
  (a signing certificate costs money and identifies a publisher). If you got the file from a source you trust, choose **More info -> Run anyway**.
  Companies can sign the exe with `signtool sign /fd SHA256 /tr <timestamp-url> /a MedCompare.exe` (see "Code signing" below).

### Use it in four steps
1. **Add reports.** Drag PDF files (or a whole folder) onto the box, or use *Add PDF files...* / *Add folder...*.
   Only PDFs are accepted; other files are listed and skipped. Reading runs in the background with a progress bar and a **Cancel** button.
   Password-protected files ask for the password once (it is never saved). Damaged or empty files are reported and skipped; good files carry on.
2. **Review extracted data.** Click *Review extracted data*.
   * If the reports seem to belong to different people you are asked what to do. Names that match well (and agree on age/sex) are combined
     automatically; borderline or different names always ask you: *same person*, *compare anyway*, or *keep separate*.
   * If a report has no readable date you can enter it (it decides the order).
   * Every value is in the table. **Amber rows** (needs checking) are first. Click a row to see the page with a red box around the value.
     Double-click the name, value, unit or range to correct it. *Remember my name corrections* teaches the app your lab's wording.
3. **Confirm data.** The **Export** button stays disabled until you press *Confirm data*. Any later edit withdraws the confirmation.
4. **Export.** Tick Excel and/or PDF, optionally choose which parameters get trend charts (*Trend charts...*), press *Export*,
   confirm the file name (default `{PatientName}_Report_Summary_{YYYYMMDD}`). Then use **Open file** or **Show in folder**.

### What you get
* **Excel**: Summary (movement lists first), Comparison (frozen header and first column, colour by each report's own flag, Change and
  % change as live formulas), Trends (native Excel charts with the reference band), Abnormal Only, Extracted Data (every value with file, page,
  confidence), Needs Review, Disclaimer.
* **PDF**: cover, executive summary, abnormal findings, landscape comparison (split every 8 dates), trend charts, narrative impressions,
  disclaimer; "Page X of Y" and the disclaimer in every footer.
* The four **movement lists** (New abnormal, Worsening, Improving, Normalised) are at the top of both.

### Themes
Use the **Theme** box at the top right: *System* (follows the Windows light/dark setting), *Light* or *Dark*. Your choice is remembered.

### Settings and privacy
*Settings and privacy* lets you turn the local result cache on (off by default), change the review threshold and severity wording, and
**Clear all local data** (cache, logs, learned name corrections, saved settings, temporary images). *Start over* forgets the loaded reports.

### Troubleshooting
| Problem | What to do |
|---|---|
| "Failed: not a PDF / damaged" | The file is corrupt or not really a PDF. Re-download or re-export it. |
| Many amber rows on a scan | The scan is blurry or tilted. Re-scan at 300 dpi, or correct the values by hand in the table. |
| A test name shows "(not matched)" | Type the standard name (or any known synonym) in *Matched to*; tick *Remember my name corrections* so it is matched next time. |
| Excel numbers look odd in an old viewer | Change/% columns are formulas; Excel, LibreOffice and Google Sheets recalculate them. |
| Logs | `%APPDATA%\MedCompare\logs` (contains no names, dates or values). |

Limits: English reports only; synthetic-data accuracy is reported in `ACCURACY.md`; real reports may be laid out differently.

---

## Part 2. Developer guide

### Requirements
Windows 10/11 x64, **Python 3.11 or 3.12** (`py -3.12`). 3.13+ is not used: some OCR/Qt wheels were missing when this was built.
Install Python yourself (`winget install Python.Python.3.12`); the scripts never install it silently.

### Run from source
```bat
run_dev.bat                      rem uses .venv (or MEDCOMPARE_VENV), offers a pip-install dialog if packages are missing
python -m app.main --selftest    rem smoke test (exit code 0 = OK)
python -m app.main --cli a.pdf b.pdf   rem plain-text extraction without the window
```

### Tests
```bat
python -m pytest -q              rem 184 unit/UI/export tests (about 3 minutes); needs openpyxl + pypdf + pytest-qt (all in requirements.txt)
python -m tests.run_eval         rem accuracy evaluation on the generated reports -> prints the numbers used in ACCURACY.md
python -m tests.make_fixtures out_dir   rem write the synthetic PDFs (text, scans, series, locked, corrupt) used by the tests
```
UI tests run with the Qt `offscreen` platform (set automatically in `tests/conftest.py`).

### Build the exe
```bat
build_exe.bat
```
Steps (each stops with a readable message on the first failure): 1 find Python 3.12/3.11 through `py`; 2 create `.venv`, install
`requirements.txt`, write `requirements-lock.txt`; 3 run the whole test suite; 4 PyInstaller from `medcompare.spec`
(one-folder, windowed, no UPX, Agg-only Matplotlib, no tkinter, trimmed Qt, RapidOCR models bundled); 5 run the built exe with `--selftest`;
6 zip (and Inno Setup installer if `ISCC.exe` is found); 7 print paths and folder size.

If the project sits in OneDrive/Dropbox, keep the venv and output outside it:
```bat
set MEDCOMPARE_VENV=C:\mc\venv
set MEDCOMPARE_OUT=C:\mc\out
build_exe.bat
```
Result: `%MEDCOMPARE_OUT%\dist\MedCompare\MedCompare.exe` and `...\dist\MedCompare-1.0.0-win64.zip`.

### Layout
```
app/        main.py (entry, --selftest, --cli), bootstrap.py (pip dialog), selftest.py, ui/ (PySide6 windows, dialogs, worker threads)
core/       models, ingest (pdfium+pdfplumber), ocr (RapidOCR+OpenCV), layout, extract, ranges, units, parameters, patient, dates,
            validate, analyse (summary + comparison + trends), pipeline, grouping, privacy, netguard, logutil, settings, paths
export/     model.py (ONE ExportModel), excel.py (XlsxWriter), pdf.py (reportlab), charts.py (matplotlib Agg), files.py
data/       parameters.json (318 parameters), glossary.json, units.json, critical_values.json (placeholder), settings.default.json
tests/      synthetic report generator, evaluation, unit/UI/export tests
tools/      gen_data.py / gen_units.py (regenerate data/*.json), make_icon.py
```
Pipeline: ingest -> per-page text/scan decision -> words (text layer or OCR) -> layout (lines, cells, sections) -> parameters (name, value,
unit, range, flag, page, bbox, confidence) -> validation -> patient grouping -> review -> `ExportModel` -> Excel / PDF.

### Adding a test name or unit
Edit `tools/gen_data.py` (names, synonyms, plausibility limits) or `tools/gen_units.py` (aliases, conversions) and re-run it
(`python -I tools/gen_units.py`); both write into `data/`. Run the tests afterwards.

### Code signing (optional)
1. Buy/obtain a code-signing certificate (OV or EV). EV certificates remove the SmartScreen warning immediately; OV builds reputation over time.
2. After step 4 of the build: `signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /a dist\MedCompare\MedCompare.exe`
   (and sign the installer too). Signing needs network access for the timestamp; the app itself still never does.
3. Re-run `MedCompare.exe --selftest` afterwards.

### Licences
See `LICENSES.md` (PySide6/Qt is LGPL-3.0, linked dynamically; no AGPL code). Assumptions and decisions: `ASSUMPTIONS.md`. Measured accuracy: `ACCURACY.md`.

