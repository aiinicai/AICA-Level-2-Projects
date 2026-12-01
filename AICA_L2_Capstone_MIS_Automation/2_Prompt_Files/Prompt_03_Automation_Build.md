# Prompt 03 - Automation engine

```text
Build a Python package `mis_automation` with these modules and behaviours.

bootstrap.py   ensure_packages(): check Python >= 3.9; import-test pandas, openpyxl, python-pptx; if missing,
               pip-install them (try normal, then --user, then --break-system-packages); fail with a clear message.
loader.py      load_inputs(path): read every sheet, check required columns, parse Period (YYYY-MM), coerce numbers.
               HARD errors (stop): unmapped GL, unknown profit centre, negative Debit/Credit, bad period,
               missing sheet/column, duplicate mapping, invalid Balance Type.
               CONTROL checks (reported + gate the run): opening Dr=Cr; closing + YTD P&L Dr=Cr; no balance-sheet
               account posted as a movement; no P&L account in balance rows; income accounts credit-only;
               reporting month has actuals; months continuous from January; every P&L GL has a MIS line;
               every balance-sheet GL has an FS caption.
engine.py      Model: tidy P&L (Scenario Actual/Budget/PY, Month, PC, GL, MIS line) and balance sheet (Dr+/Cr-).
               pnl_table(): evaluate the MIS structure (Revenue, direct costs, GP, overheads, EBITDA, depreciation,
               EBIT, finance, PBT, tax, PAT, margins) WITHOUT eval().
               compute_metrics(): DSO, DIO, DPO, cash cycle, current/quick ratio, net debt, gearing, interest cover,
               and an indirect cash flow that must reconcile to TB cash.
commentary.py  Rule-based headlines, top adverse/favourable drivers (profit centre x line), recommended actions,
               and export of an AI prompt file containing only verified numbers.
pipeline.py    run(input, outdir): validate -> model -> MIS.xlsx -> FS.xlsx -> PPTX -> AI prompt; stop with a clear error
               if validation fails or cash flow does not reconcile.
main.py        CLI: --input, --output, --generate-sample, --seed, --no-ppt, --skip-install; exit code 0 / 2.
Launchers      START_DASHBOARD_Windows.bat (CRLF) and START_DASHBOARD_Mac_Linux.command: detect Python 3.9+, refuse to run
               from inside a zip, create a private .venv, run app.py (dashboard); RUN_BATCH_* run main.py; CHECK_SETUP_* and
               RUN_TESTS_* for diagnostics.

QUALITY RULES: type-hinted, no hard-coded totals, no eval(), compatible with Python 3.9+, clear messages for a
non-technical finance user.
```
