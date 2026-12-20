# Development snapshot 0.1 — synthetic use only
Run `python app.py` with Python 3.11 and requirements installed locally. No network calls in application. Use only synthetic fixtures. Select files, explicitly approve safe fields, add confidential literals, choose mode, and select a local output folder. Inspect review folder manually; never upload automatically. Mapping is memory-only and not recoverable after exit. No persistent key or restoration in this scope. Install PyInstaller from approved offline wheels for Windows build; build script not executed here. Add Claude's plugins/pdf_engine.py and its dependencies before integrated build. PDF password GUI and financial PDF mapping not implemented. Actual 26AS/AIS/TIS schemas not validated: current adapters accept only header-based caret TXT and explicitly named JSON fields; unknown fields block. CSV formatting may normalize quoting/newlines. XLSX rebuild loses formatting and formulas are blocked. Financial multiplier is integer only; does not independently reconcile source totals or prevent inference. Review reports are basic, no approval workflow yet. GUI not exercised on Windows. No production use. Residual scanning is limited and may miss free text, names or unknown identifiers; manual review essential. No claim of anonymity.

## 0.2
Integrated unmodified Claude PDF plugin, added three end-to-end tests and password forwarding. 64 passed, 3 skipped. Synthetic only.

## v0.3
Added encrypted identity vault, local text restoration, hash-bound review, safer token alphabet, source hash before parsing and Decimal precision guard. PDF plugin unchanged.

## v0.4
Added bounded side-by-side text preview, explicit reconciliation helper, manual exact amount reversal, duplicate JSON key rejection, and Python 3.11 syntax fix. Official schema adapters and automatic reconciliation remain pending.

## v0.5
See README and V05_TEST_RESULTS.txt.

## v0.7
- Separate standalone image masking and local OCR preview; tests added.

## v0.9
Office batch integration; case-insensitive identifier detection; Windows preflight; three regression tests.
