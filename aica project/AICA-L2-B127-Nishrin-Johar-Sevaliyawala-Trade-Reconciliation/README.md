# Automated Multi-Market Trade Reconciliation for a GCC Asset Manager

**AICA Level 2 Capstone Project**
Participant: Nishrin Johar Sevaliyawala | Batch: AICA L2 B127 | Membership no.: 140060

An AI-built Python tool that reconciles trades, settlements, positions and cash for an asset manager trading on seven GCC exchanges (MSX, ADX, DFM, Tadawul, Boursa Kuwait, QSE, Bahrain Bourse).

> **All data in this repository is synthetic.** The firm, securities, brokers and custodian are fictional. No real client or trade information is used.

---

## What it does

The tool compares what the firm's books say with what the brokers and the custodian say, every day, and reports every difference (a "break") with a type, USD value, age, severity, owner, SLA and suggested action.

| # | Reconciliation | What it checks |
|---|---|---|
| 1 | Trades vs Broker confirmations | Security, side, account, quantity, price, fees, value date. Handles split fills, duplicates, missing and unbooked trades. |
| 2 | Trades vs Custodian settlements | Quantity, cash amount, FX rate, status (settled / pending / failed), late and overdue settlement, unexpected settlements. |
| 3 | Positions, books vs custodian | Raises a break only for differences that no trade explains (e.g. unbooked corporate actions). |
| 4 | Cash, books vs custodian | Same logic per account and currency (e.g. unbooked dividends, custody fees). |

Key features: market-specific weekends and holidays (UAE Sat-Sun, others Fri-Sat), six currencies with FX tolerance, 22 break types, severity from type and value, ageing buckets, owner and SLA, and an Excel exceptions workbook plus a one-page dashboard.

## Results on the demo data

640 trades, 707 broker confirmations, 623 custodian records.

| Measure | Result |
|---|---|
| Broker match rate, first pass | 86.1% |
| Settled cleanly (469 due trades) | 88.5% |
| Breaks found | 189 (45 High, 36 Medium, 108 Low) |
| Gross value in break | about USD 7.5 million |
| Injected errors found / false alarms | **189 of 189 / 0** |

![Dashboard](output/dashboard.png)

---

## Quick start

Requires Python 3.10 or newer.

```bash
pip install -r requirements.txt

# 1. (optional) regenerate the synthetic data
python src/generate_data.py

# 2. run the reconciliation
python src/run_recon.py

# 3. run the automated tests
python -m pytest -q
```

Outputs are written to `output/`:

| File | Content |
|---|---|
| `dashboard.html` | **Interactive dashboard.** Double-click to open in any browser: filters by market, severity, team, reconciliation and break type; click bars to drill down; sortable break table with detail and suggested action; CSV download. Works offline. |
| `reconciliation_report.xlsx` | Dashboard (KPI tiles and native Excel charts), Summary, Breaks, By_Market, Aging, By_Owner, Trade_vs_Broker, Trade_vs_Custodian, Positions, Cash, Config_Used |
| `dashboard.png` | One-page static dashboard image |
| `breaks.csv` | All breaks, one row each |
| `trade_vs_broker_detail.csv`, `trade_vs_custodian_detail.csv` | Status of every trade |
| `summary.json` | Headline KPIs |

Useful options:

```bash
python src/run_recon.py --generate                    # regenerate data, then run
python src/run_recon.py --input my_files/ --output results/
python src/run_recon.py --config config/config.json
```

### Five separate daily sample folders

`data/daily_samples/` holds five more complete end-of-day datasets (1 to 5 Nov 2026), one folder per day, each with its own
trades, error level and as-of date: a normal day, a quiet day, a bad day, a normal day and a busy day. Run one day:

```bash
python src/run_recon.py --input data/daily_samples/day3_2026-11-03 --config data/daily_samples/day3_2026-11-03/config.json --output output/daily/day3_2026-11-03
```

or rebuild and reconcile all five and compare them in `output/daily/daily_summary.csv`:

```bash
python src/generate_daily_samples.py
```

See `data/daily_samples/README.md` for the table of days.

## Folder structure

```
AICA-L2-B127-Nishrin-Johar-Sevaliyawala-Trade-Reconciliation/
├── README.md
├── AI_BUILD_LOG.md                  how AI was used and how it was checked
├── requirements.txt
├── config/config.json               tolerances, calendars, severity, owners, SLAs
├── src/
│   ├── common.py                    config, calendars, fees, FX helpers
│   ├── generate_data.py             synthetic data + injected errors + answer key
│   ├── generate_daily_samples.py    builds and checks the five daily sample folders
│   ├── recon_engine.py              the four reconciliations and break classification
│   ├── report.py                    Excel workbook, dashboards, CSV/JSON
│   ├── dashboard_template.html      template for the interactive dashboard
│   ├── run_recon.py                 command-line entry point
│   └── make_diagrams.py             draws the process-flow diagrams
├── data/
│   ├── input/                       the 8 daily input files (+ security master)
│   ├── daily_samples/               five separate daily folders (day1 to day5), each with its own answer key
│   └── ground_truth_injected_breaks.csv   answer key used by the tests
├── output/                          sample results (output/daily/ holds the five daily runs)
├── tests/test_recon.py              18 automated tests
├── docs/
│   ├── Project_Report.docx
│   ├── Process_Flow_and_SOP.docx
│   └── img/                         process-flow and lifecycle diagrams
├── presentation/Trade_Reconciliation_Capstone.pptx
└── guides/
    ├── Video_and_Presentation_Guide.md
    ├── Form_Submission_Text.md
    └── GitHub_Upload_Guide.md
```

## Input files (data/input)

| File | One row per | Key columns |
|---|---|---|
| `internal_trades.csv` | trade in the books | trade_id, trade_date, market, account_code, isin, side, quantity, price, commission, net_amount, settle_date |
| `broker_confirmations.csv` | broker confirmation (fill) | broker_ref, client_ref (our trade_id, may be blank), fill_no, isin, side, quantity, price, commission, net_amount, settle_date |
| `custodian_settlements.csv` | custodian instruction | instruction_ref, custodian_account, status, actual_settle_date, settle_ccy, settle_amount, custodian_fx_rate |
| `positions_books.csv`, `positions_custodian.csv` | account and ISIN | quantity (settled basis at the as-of date) |
| `cash_books.csv`, `cash_custodian.csv` | account and currency | closing_balance |
| `fx_rates.csv` | currency | units_per_usd |
| `security_master.csv` | security | market, ticker, isin, currency |

To use your own files, keep these column names, put the files in a folder, and pass it with `--input`. Set the as-of date and any new holidays in `config/config.json`.

## How matching works

1. **Reference match:** the broker quotes our trade ID.
2. **Key match:** when it does not, match on trade date, market, ISIN, side and account. If several trades share a key, the closest quantity and price are paired.
3. **Leftovers:** trades with no confirmation are "missing at broker". Confirmations with no trade are "unbooked broker trade".

Split fills are summed and checked at VWAP. Duplicates are the same reference and fill number received twice. Differences are tested in a fixed order (security, side, account, quantity, price, fee, then value date) so one root cause is reported once.

## How it is tested

`data/ground_truth_injected_breaks.csv` lists the 189 errors the generator injected. `tests/test_recon.py` checks that the tool finds every one, raises none that were not injected, treats split fills and rounding noise as matches, treats not-yet-due pending trades as timing (not breaks), uses each market's own calendar, and rejects malformed input. Each of the five daily folders is also reconciled and compared with its own answer key.

## Limitations

Synthetic data only. Single-day run (no persistent break register). Corporate actions are flagged, not processed. Real broker files will need a small mapping layer. See `docs/Project_Report.docx` section 10.

## Declaration

This is the original work of the participant, built with AI assistance as described in `AI_BUILD_LOG.md`. It is submitted for the AICA Level 2 Capstone.
