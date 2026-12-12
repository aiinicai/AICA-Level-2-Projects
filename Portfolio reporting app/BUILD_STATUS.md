# BUILD STATUS  (Session 2, 2026-12-12)

Deliverable: `portfolio_app.py` (single file). EXE: `dist\PortfolioAnalytics.exe`.

## Test results (final code)
| Check | Result |
|---|---|
| `python portfolio_app.py --test` | **87 passed, 0 failed, 0 skipped** (`test_results.txt`) |
| Same suite run inside the built EXE | **87 passed, 0 failed** (`exe_test_results.txt`) |
| Independent recalculation from raw database rows (separate code), sample portfolio | 1,135 comparisons, 0 discrepancies, in USD and INR (EUR also checked mid-session) |
| XIRR against Microsoft Excel's XIRR (ITD, YTD, 1Y) | agrees within 1e-8 |
| Excel exports (YTD and 5Y) recalculated in Microsoft Excel | 237 formulas each, no errors, no circular references |
| GUI functional script (imports, exports, backup/restore, settings, live Yahoo download, forms) | 16 / 16 |

The independent recalculation, Excel check and functional script were session tools and are not part of the project folder.

## Demo pack and portability
- `dist\PortfolioAnalytics_Demo.zip`: EXE, demo portfolio (`.db` and `.xlsx`), import template, `README_FIRST.txt`.
- The EXE was run with Python removed from PATH: no modules loaded from the Python installation. It has **not** been run on a second, clean computer.
- Demo portfolio (real prices/FX, hypothetical holdings, fictitious private assets): 1,328 independent comparisons, 0 discrepancies in USD and INR; XIRR agrees with Excel; report workbooks recalculate without errors.
- The demo generator is a session script, not part of the application.
- PDF: the note under "Portfolio returns by period" now sits above the table (it could spill alone onto a blank page).

## Defects found and fixed in Session 2
Calculations
- A period longer than the history (e.g. 5 Years) showed portfolio value 0 and empty allocations.
- A benchmark whose data had stopped was carried forward indefinitely, i.e. counted as a 0% return.
- 1/2/3/5-year and prior-year periods from a February month-end started a day early.
- Rebalancing and Brinson ignored targets for asset classes with nothing invested.
- Asset classes started mid-period showed blank gain and net flows.
- Holdings bought after the valuation date were counted; stale FX raised no warning.

Reports and screens
- Printed as rounded whole numbers: year-on-year percentages, Excel monthly returns, Brinson weights, correlation matrix, HHI, FX rates.
- Excel attribution sheet had a circular formula.
- PDF history table could omit the valuation date; values wrapped; Excel charts had no axis labels; window was larger than a small screen.

Data entry and storage
- Invalid custom period left the app raising a calculation error.
- Hand entry accepted negative amounts and unknown flow types.
- Renaming an asset class orphaned its investments.
- FX rate window did not refresh after add / delete.
- Export all data dropped asset-class and region benchmark assignments.

Added: calendar-year and quarterly return tables; `requirements.txt`.

## Limitations
- Sample data is synthetic. No result here says anything about real market performance.
- Financial checks were made on the sample portfolio and hand-built cases, not on real client data. Reconcile one real period against custodian statements before relying on reports.
- Market-data download was tried for one index (^GSPC) and one FX pair (USDINR=X); other Yahoo symbols may fail. Alpha Vantage was not exercised (needs a key). Licensed indices are manual-import only.
- Tested on one machine (Windows 11, Python 3.15.2). The EXE has not been run on a PC without Python.
- "Export all data" does not include settings, custom country-region mapping or edited commentary. Use **Backup database** for a complete copy.
- Realised gains are distributions only; realised capital gains on partial sales are not tracked.
- Brinson attribution is single-period arithmetic against target weights; its total differs from the headline excess return.
- Region benchmark is per region, not per asset class and region.
- XIRR is annualised even for periods under a year.
- Monthly returns skip incomplete first/last months; calendar tables show the current period "to date".
- Some PDF charts sit on their own page; wide tables use small fonts.
- No AI-assisted commentary; charts are Matplotlib, not Plotly.

## Possible next work
1. Reconcile with a real portfolio.
2. Realised-gain tracking for partial sales.
3. Multi-period linked Brinson; asset class x region benchmarks.
