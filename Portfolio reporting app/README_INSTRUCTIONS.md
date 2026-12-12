# Portfolio Analytics Suite - run, test, package

Deliverable: **`portfolio_app.py`** - one self-contained file (GUI, SQLite layer, calculation engine, Excel/PDF writers, importers, sample data and the automated test-suite).

## 1. Install

1. Install Python from python.org (developed and tested on Python 3.15.2, Windows 11; no other version has been tested).
2. Open PowerShell in this folder and install the tested package versions:

```powershell
python -m pip install -r requirements.txt
```

`requirements.txt` includes PyInstaller, which is only needed to build the EXE.
No other packages are needed: risk statistics use NumPy, Excel uses OpenPyXL, market data uses the standard library (`urllib`) against Yahoo Finance's public chart endpoint. SciPy / Statsmodels / yfinance / XlsxWriter are **not** required.

## 2. Run

```powershell
python portfolio_app.py
```

* Data is stored in `%LOCALAPPDATA%\PortfolioAnalytics\portfolio.db` (SQLite).
* On an empty database the app offers to load the **synthetic sample portfolio** (17 investments, 13 benchmarks, 5 FX series, Dec-2022 to Nov-2026).
* Quick tour: Dashboard (KPIs + 9 charts; double-click a chart for zoom/pan/save) → Investments / Valuations / Cash Flows / Asset Classes (add, edit, delete) → Performance → Benchmarks → Analysis → Commentary (editable) → Reports → Data (import/export/backup/audit) → Settings → Tests.
* Header: reporting **period** (Month, Quarter, YTD, Financial YTD, 1/2/3/5 Years, Since Inception, Custom - type the two dates in the header boxes first) and **theme** (Corporate Blue, Professional Light, Modern Dark).

## 3. Data entry and import

* Manual: use the tabs. Excel/CSV: **Data > Download templates** (`import_template.xlsx` or one CSV per sheet), fill in, then **Data > Import**.
* Ready-made files are in `samples\` - `sample_portfolio_data.xlsx` (importable into an empty database) and the templates in `samples\csv_templates\`.
* Import order handled automatically: AssetClasses, Benchmarks, Investments, Valuations, CashFlows, BenchmarkPrices, FX_Rates, RegionBenchmarks. Bad rows are listed with their row number; good rows are still loaded. Duplicates are detected and skipped (or overwritten if Settings > `duplicate_policy` = overwrite).
* Conventions: a valuation is the closing value **after** any cash flow dated the same day; flow amounts are positive and the *Type* gives the direction; FX is *USD per one unit* of the currency.

## 4. Benchmark and FX data

* **Benchmarks > Add from catalogue** or **Investments > Suggest benchmark** create benchmark records (suggestions only - nothing is auto-assigned silently).
* **Fetch prices** downloads from Yahoo Finance (no key needed) for benchmarks whose provider is `Yahoo` and have a symbol. Licensed indices (MSCI, S&P GCC, Bloomberg, Cambridge Associates, HFRI, LBMA...) are marked `Manual`: import their prices with the *BenchmarkPrices* template. Free ETF/futures proxies are labelled "(proxy)".
* **Fetch FX rates** downloads USD crosses for all currencies in use. Alpha Vantage can be selected in Settings with an API key.
* If data is missing the app **shows n/a and a warning** - it never fills gaps.

## 5. Tests

```powershell
python portfolio_app.py --test
```
Runs 87 tests (hand-calculated expectations) including the live GUI, add/edit/delete through the real forms, Excel and PDF exports; prints PASS/FAIL per test and writes `test_results.txt`. The same suite can be run from the **Tests** tab (GUI window creation is excluded there; live-control checks run on the open window instead).

## 6. Build a Windows EXE

```powershell
python -m PyInstaller --noconfirm --onefile --windowed --name PortfolioAnalytics --collect-all customtkinter portfolio_app.py
```
Result: `dist\PortfolioAnalytics.exe`. To check a fresh build, run its built-in tests (the window opens briefly; results go to the file named):

```powershell
.\dist\PortfolioAnalytics.exe --test exe_test_results.txt
```

Notes:
* `--collect-all customtkinter` is required (theme/asset files).
* The EXE creates its database in `%LOCALAPPDATA%\PortfolioAnalytics`, so it can live anywhere.
* Add `--icon your.ico` for a custom icon. Antivirus tools sometimes flag one-file builds; use `--onedir` instead if that happens.

### Running on a computer without Python

The EXE contains Python and every library. The other computer needs 64-bit Windows 10 or 11 and nothing else. Give them `dist\PortfolioAnalytics_Demo.zip`; `README_FIRST.txt` inside explains unzipping, the Windows SmartScreen warning (the EXE is unsigned) and loading the demo.

### Demo portfolio

`demo\demo_portfolio.db` (load with Data > Restore) and `demo\demo_portfolio.xlsx` (load with Data > Import into an empty database): real Yahoo Finance prices, dividends and FX (Oct-2021 to Nov-2026), hypothetical holdings, six fictitious private assets. See `demo\README_FIRST.txt`.

## 7. Method summary (also in the file header)

| Item | Method |
|---|---|
| Holding-period return | Modified Dietz over the period (equals End/Start - 1 without flows) |
| TWR | Sub-periods between **all** valuation dates of the group; Modified Dietz inside a sub-period; geometric linking |
| Asset class / portfolio return | sum(gain) / sum(beginning value + day-weighted flows) per sub-period = beginning-weighted sum of member returns |
| Contributions | gain_i / group denominator per sub-period, Carino-linked => reconcile exactly to the linked return at investment, asset-class and region level |
| XIRR | Actual/365, bisection solver; start value, flows, end value |
| Weighted benchmark | beginning-of-sub-period weights x member benchmark returns, linked; coverage % reported, uncovered holdings excluded and flagged |
| Currency | valuations/flows converted at their own dates (USD triangulation); benchmark converted to reporting currency when *benchmark_fx_adjust* = 1 |
| Gross / net | fee and transaction-cost flows are inside valuations (net) or added back as outflows (gross) |
| Realised / unrealised | realised = distributions received; unrealised = remaining valuation gain |
| Risk | monthly TWR series; shown only when >= `min_months` observations |
| Period dates | a month-end valuation date steps back to a month-end (28 Feb 2025 less 1 year = 29 Feb 2024) |
| Short history | returns, gain and contributions show blank / n/a; current values and allocation are still shown |
| Old benchmark data | the last price is carried for one publication interval (at least `bm_stale_days`, 45; about 92 for quarterly series). After that the benchmark is n/a, not 0% |
| Old FX data | the last rate is carried forward and a data-quality warning is raised |
| Rebalancing / Brinson | every class with a target counts, including classes with nothing invested |
