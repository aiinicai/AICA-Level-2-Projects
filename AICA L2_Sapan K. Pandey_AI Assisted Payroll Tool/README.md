# Payroll Tool (India) – Phase 1

Reads a monthly salary Excel sheet (`.xls` / `.xlsx`) plus an employee master file, and produces
seven CSV files: payroll register, bank transfer, EPF, ESIC, TDS statement, exception report
and run summary. All calculations are deterministic (Python `Decimal`); no AI is involved in
any number. Built from the BRD "AI-Assisted Payroll Processing Tool (India)".

## Easiest way (window)

Double-click `Start_Payroll.bat` (or `Payroll.pyw`). Pick the salary file, employee master and output
folder, click **Process Payroll**, review, then **Approve**. To make a single `PayrollTool.exe` for your
Desktop, double-click `build_exe.bat` once.

**Payslips:** after you approve a month, click **Generate Payslips** to create one PDF per employee plus one
combined PDF (company name and address are typed in the window).

**Window options:** Output format (Excel .xlsx or CSV); a tick box for the 50%-of-gross PF wage rule
(off by default, so EPF follows basic pay); and TDS is taken from a `TDS` column in the salary file when
there is one (otherwise it is calculated).

## Install (command line)

    pip install -r requirements.txt        # openpyxl, xlrd
    python -m unittest discover -s tests   # 32 tests

## Workflow

    # 1. Suggest the column mapping, then open mapping.json, check it, set "confirmed": true
    python -m payroll_tool suggest-mapping --input examples/sample_input.xlsx --out mapping.json

    # 2. Maker prepares a DRAFT run
    python -m payroll_tool run --root ./runs --client ACME --month 2026-11 \
        --input examples/sample_input.xlsx --master examples/sample_master.csv \
        --mapping mapping.json --user maker1

    # 3. Review runs/ACME/2026-11/v1/*.csv, especially the exception report.
    #    A different person approves (maker-checker)
    python -m payroll_tool approve --root ./runs --client ACME --month 2026-11 \
        --user checker1 --acknowledge-warnings

    # Other commands
    python -m payroll_tool rates-confirm --root ./runs --item V1 --user checker1
    python -m payroll_tool verify-audit  --root ./runs --client ACME

`python examples/make_sample.py` regenerates the sample files.

## Master file columns (CSV or Excel)

`employee_code` (required), `name`, `pan`, `doj`, `dol`, `regime` (NEW/OLD, default NEW),
`uan`, `pf_applicable` (Y default), `pf_option` (CEILING default / ACTUAL), `eps_member` (Y),
`esic_ip`, `disability` (N), `bank_account`, `ifsc`, `account_holder`, `prev_income`, `prev_tds`,
`ytd_gross`, `ytd_tds` (opening balances before the first month processed in this tool; do not
update them later – the ledger adds approved months), `ded_80c`, `ded_other` (old regime).

## How it behaves

* **Blocked runs**: any error (E-xx) stops the run; only an exception report is written to
  `<month>/_blocked/`. Warnings (W-xx) do not stop it but must be acknowledged at approval.
* **Versions**: each run is `<root>/<client>/<YYYY-MM>/v<n>/`. A new approval supersedes
  the earlier approved version. Files are named `{Client}_{YYYYMM}_{filetype}_v{n}.csv`
  (UTF-8 with BOM, CRLF, 2-decimal money).
* **YTD for TDS** comes from the master opening balances plus the ledger of approved months
  (re-approving a month overwrites that month, so it is idempotent).
* **Audit log**: `<client>/_state/audit.jsonl`, hash-chained; `verify-audit` detects edits.
* **Rate table**: `payroll_tool/rates_2026_27.json`, effective-dated. Items marked VERIFY must
  be checked against the official source and recorded with `rates-confirm`; after 30 days an
  unchecked item blocks approval (W-11).
* **Config** (`--config file.json`): `proration` (`calendar`|`fixed30`), `pf_wage_mode`
  (`labour_code`|`basic_da`), `pf_heads`, `tds_rounding` (`rupee`|`paise`), `variance_threshold`.

## Rules implemented

* EPF: PF wage = max(PF heads, 50% of gross); EPF/EPS on wage capped at the ceiling (₹25,000 from
  17-Sep-2026, ₹15,000 before) unless the employee's option is ACTUAL; EPS 8.33%; employer EPF =
  12% − EPS; EDLI and admin 0.5% each. Half-up rounding.
* ESIC: eligibility on full-month contractual gross vs ₹21,000 (₹25,000 disability); cover locked
  for the Apr–Sep / Oct–Mar period; employee 0.75% and employer 3.25%, rounded **up** to the next
  rupee; employee share exempt when daily average wage ≤ ₹176.
* TDS (s.392): annual projection (YTD + this month + remaining months at full-month gross), standard
  deduction, old-regime 80C/other deductions, slabs, rebate with marginal relief (new regime),
  surcharge, 4% cess; monthly TDS = balance tax ÷ months remaining, never below zero.

## Not in Phase 1 (decide before relying on it)

Overtime pay, HRA exemption / home-loan interest in old regime,
surcharge marginal relief, s.206AA higher TDS rate for missing PAN, the exact EPFO ECR and ESIC portal
upload layouts (the CSVs here are working files), an LLM-assisted mapping call (mapping is fuzzy
matching only), arrears and full-and-final settlement.

## Check before first use

* The rate table is entered from research as of 29-Nov-2026 and is flagged VERIFY: EPF ceiling
  change, 50% PF-wage rule, ESIC position after 20-Nov-2026, and the FY 2026-27 tax slabs.
* The CSV column layouts and the E-/W- code numbers are this tool's own; align them with the BRD tables.
* Run a month in parallel with your existing payroll before going live.


## Working with many clients (new)

1. Open the app (double-click `Payroll.pyw`). Click **New Client**: enter a short code (e.g. APFT), company name, address and the folder where this client's output should be saved.
2. On tab **1. Employees**, click **Upload Employee Master** and choose your file (Employee ID, Name, PAN, Date of Joining, UAN, Bank, IFSC, Basic, HRA, Special Pay ...). The app shows how it read your columns; confirm once. Do this only when employees or salaries change. **Download Master Template** gives a blank sheet.
3. Each month, on tab **2. Monthly Payroll**: choose the month, click **Download Attendance Template** (pre-filled with the client's employees), fill in Days Worked (and TDS / advances / incentives if any), save, then **Process Payroll**.
4. Review, **Approve**, then **Generate Payslips**.

Employee records are kept in `PayrollData` in your home folder (set the `PAYROLL_DATA` environment variable to change it). For a client you already processed earlier, set the same output folder in Edit Client so the tax history continues.
