# CLAUDE.md - Portfolio Analytics Suite

## What this is
Single-file Windows desktop app: `portfolio_app.py` (CustomTkinter GUI, SQLite, Pandas/NumPy, Matplotlib, OpenPyXL, ReportLab). The final deliverable must stay **one .py file** that PyInstaller can package.

## Working method
`portfolio_app.py` was assembled from numbered part files (p1_core ... p8_tests) kept in the Claude session scratchpad, which is **not** in this folder. From now on **edit `portfolio_app.py` directly** (sections are marked `# 1.` ... `# 8.` in comments).

## Commands
- Run: `python portfolio_app.py`
- Tests (must pass before finishing any change): `python portfolio_app.py --test`  (writes `test_results.txt`)
- Samples/templates: `python portfolio_app.py --make-samples samples`
- EXE: see README_INSTRUCTIONS.md

## Technical decisions (do not silently change)
- Valuation at date t = closing value AFTER flows dated t. Flows <= investment date are ignored (initial value is the opening contribution).
- Returns: Modified Dietz sub-periods between all valuation dates of the group, geometrically linked (TWR). Group return = sum(gain)/sum(denominator). Contributions use Carino smoothing and must reconcile exactly.
- Between valuations an investment is carried at last valuation + net flows (no market move invented) and flagged stale beyond the settings thresholds.
- Never fabricate data: missing FX excludes the investment (warning); missing benchmark data gives None/n-a and a note; short history gives n/a, never a shortened period.
- Reporting currency conversion is done per date through USD (`fx_rates.usd_per_unit`).
- Data layer: generic audited CRUD in `Database` (audit_log). Bulk imports log one summary entry. Hand-entered records pass `validate_record`; renaming an asset class cascades to investments.
- Month-end dates stay month-end when stepping back years (`years_back`).
- A period longer than the history gives n/a returns/gain (`GroupResult.valid=False`) but still reports current values and weights.
- A benchmark price is carried past the end of its series for one publication interval only (`BenchSeries.carry_days`), then n/a.
- Holdings bought after the valuation date are excluded. Stale FX is carried and warned.
- Table display formats come from `col_formats`/`cell_fmt` (column name, `df.attrs['fmt']`, or the row's `Kind`). A new percentage column whose name does not say so MUST set `attrs['fmt']`, or it prints as a rounded whole number.
- Reports: Excel via OpenPyXL (live formulas for excess/totals, conditional formatting, charts); PDF via ReportLab with Matplotlib (Agg) charts. Both are driven by `build_analysis()` + `section_tables()`.
- Sample data is SYNTHETIC and labelled `[SAMPLE DATA]` / `SAMPLE-SYNTHETIC`. Never present it as market data.
- Scipy/statsmodels/yfinance/xlsxwriter are intentionally not used (NumPy + urllib + OpenPyXL cover it; fewer EXE dependencies).
- Theme change rebuilds the whole UI (`App.build_ui`).
- PowerShell 5.1 note: `Set-Content -Encoding utf8` adds a BOM - do not use it on Python sources.

## Testing rules
Tests use independent hand-calculated expectations. Add a test for every new calculation. Do not claim success unless `--test` shows 0 failures.

## Start checklist
`portfolio_app.py` is the single source of truth; edit it in place (sections marked `# 1.` to `# 8.`). Baseline: 87/87 tests. Never delete working code; never fabricate market data.
After changing report writers, open an export in Microsoft Excel and render the PDF: the unit tests did not catch the formatting and circular-formula defects found in Session 2.
