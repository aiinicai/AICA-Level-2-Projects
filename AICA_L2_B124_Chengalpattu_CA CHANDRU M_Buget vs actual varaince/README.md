# FinLens: Variance, Re-forecast and FY+1 Budget (CFO workbench)

Web app (FastAPI server with a hand-built browser interface) for Budget vs Actual variance analysis, in-year re-forecasting and next-year budget preparation.
Every number on screen is traceable to an uploaded file or to a stated formula. All computation lives in pure functions
under `src/`; `server.py` only routes requests, `src/views.py` shapes results as JSON and the browser interface in `web/` only displays them.

## Setup and run (one command)

```
Linux / macOS :  ./setup.sh            Windows :  setup.bat            Anywhere :  python setup.py
source .venv/bin/activate              .venv\Scripts\activate
python app.py
```
`setup` checks the OS and Python (fails fast below 3.11), creates `.venv`, upgrades pip and installs the pinned
`requirements.txt`. Add `--dev` for pytest. Press **Load sample data** on the start screen to try the app immediately. Windows: double-click `start.bat`. On first launch it automatically runs setup and installs the required packages into `.venv`; alternatively, run `setup.bat` first.
Rebrand (name, logo letters, company line, accent colour) by editing `web/brand.js`. Free-form questions: set the `ANTHROPIC_API_KEY` environment variable.
Docker alternative (everything baked in): `docker build -t fva . && docker run -p 8501:8501 fva`.

Tests: `pytest` (98 tests; includes a golden-file test on a small fixture and an end-to-end test on the sample data).

### Saved data (SQLite)
Your uploaded files, column mappings, forecast overrides and FY+1 scenarios are saved in one small file on this computer,
`storage/workspace.db`, and come back when you reopen the app. There is no database server and nothing leaves the machine.
Browser settings (period, filters, unit) are kept by the browser itself. Chat history is not saved.
* Forget everything: **Manage data, Clear all data** in the app, or `python app.py --reset`.
* Another location: set `BVA_DB` to a file path; `BVA_DB=off` turns saving off. Docker: mount a volume at `/app/storage`.
* If the file cannot be written the app keeps working in memory and shows that saving is off.

### First-run component check (`src/bootstrap.py`)
On first launch the app verifies required packages and minimum versions and offers optional components:
`kaleido` (static chart export), the Chromium runtime kaleido needs on Linux, a Noto Sans font for Indian-format output, `xlrd` (.xls), `anthropic` (free-form questions).
* Installs only into the active virtualenv. Never global, never as root, never system packages (it refuses and says why).
* Downloads go to the project-local `.cache/` and every one is logged with source URL and version in `.cache/bootstrap.log`. Nothing is fetched silently.
* If a step fails only the dependent feature is disabled (for example static chart/PDF export) and the app keeps working. Data Quality shows library versions.

| Component | Source | Where it goes |
|---|---|---|
| kaleido, anthropic, xlrd | PyPI (`https://pypi.org/simple`) | active venv |
| Chromium for kaleido (Linux) | via `kaleido.get_chrome_sync` (Chrome for Testing) | `.cache/chrome` |
| NotoSans-Regular.ttf | `https://github.com/notofonts/notofonts.github.io/...` | `.cache/fonts` |

**Optional connectors (future ODBC / Tally):** `pip install -e .[connectors]` (pyodbc, requests). pyodbc may need OS packages;
`python setup.py --connectors-hint` prints the exact command for your OS. It is never run for you. No database driver is needed for the file-based version.

## Inputs
Sidebar uploads (.xlsx, .xls, .csv; multi-sheet workbooks offer a sheet picker): **1** Budget (CY), **2** Actuals (YTD), **3** Last-year actuals (optional but recommended), **4** Headcount plan (optional), **5** Volume/units (optional).

Canonical ledger schema for 1 to 3: `period` (YYYY-MM, a date, or text like `Apr-26`), `entity` (optional), `cost_centre`, `gl_code`, `gl_name`, `account_group` (Revenue | COGS | OpEx | Other), `amount`.
Headers are matched case/space-insensitively and fuzzily; you confirm each field in the **Column mapping** selectboxes (kept in session state).
Validation (Pydantic): amount numeric, period parseable, no empty keys. Text amounts such as `1,25,000` or `(300)` are cleaned. The **Data Quality** tab shows rows accepted, rows rejected with a reason per row, a downloadable error CSV, and a warning wherever duplicate keys were aggregated. No row is dropped silently.
If `account_group` is not mapped it is inferred from GL-name keywords and you are warned. Category words such as Sales, Direct Cost, Overheads are normalised.

* Headcount file: `cost_centre, period, opening, additions, attrition` (closing = opening + additions - attrition).
* Volume file: `period, units`.

## Sign convention
Amounts are stored as **positive magnitudes** plus an `account_group`. `variance_abs = actual - budget`, always.
* Revenue: actual above budget is **Favourable**. COGS / OpEx / Other: actual above budget is **Adverse** ("Other" is treated as a cost, e.g. interest).
* A variance is never labelled by sign alone. The rule is in the sidebar and metric tooltips. The same rule drives year-on-year direction and Budget-vs-LY direction.
* Within the tolerance band (default 0.5% of the base) the direction is **On-target**.
* `variance_pct = variance_abs / |budget|`. If budget is zero it is `None` (blank cell, shown as **n/m**), never inf and never 100%.
* Internally every variance is also expressed as `fav_impact` (positive = favourable to profit) so rollups across groups are consistent.
* **Mixed rollups** (a cost centre, entity or total spanning Revenue and costs) are shown on a **net result basis**: Revenue less costs. There `variance_abs` is exactly the profit impact. Single-group rows are plain magnitudes.

## Variance calculations
For every line and rollup (cost centre, account group, entity, total) in MTD (selected period) and YTD (fiscal-year start to selected period): budget, actual, LY, variance abs/%, YoY abs/%, direction.
* **Materiality**: adverse AND (|variance| >= abs threshold OR |variance %| >= pct threshold). Defaults 100,000 and 10%, set in the sidebar. A zero-budget line has no %, so only the absolute test applies.
* **Persistence**: the same direction for 3+ consecutive months (trailing run length is shown; `persistent_adverse` is the overspend flag).
* **Pareto**: adverse lines ranked, cumulative share of total adverse variance.
* **YoY is like-for-like**: only months/lines that have last-year data enter `actual_lfl`, so a brand-new line cannot inflate group growth.
* Comparison modes: Actual vs Budget, Actual vs LY, Budget vs LY, All three (grouped chart).

## Seasonality index
Per (cost centre, GL): `index[m] = LY[m] / (LY_full_year / 12)`, smoothed with a 3-month centred rolling mean (ends use the available neighbours), then re-normalised so it averages exactly 1.0.
It is flat 1.0 and flagged **"no seasonality basis"** (Data Quality tab) when LY is missing, incomplete (fewer than 12 months) or sums to zero.

## Forecast methods (all are ESTIMATES and are labelled with the method used)
Guard: forecasts are suppressed with an on-screen message when fewer than 2 actual months exist.
1. **Run-rate**: mean of the last N actual months (N selectable) for each remaining month.
2. **Seasonal**: the remaining-month budget total reshaped across the remaining months by the LY seasonality index. Note: this preserves the remaining-budget total, so its full-year number equals Budget-remaining; it differs in monthly phasing (and therefore in the back-test, which scores individual months).
3. **LY-growth**: LY actual of each remaining month x (1 + YTD YoY growth). Lines without a usable LY basis fall back to run-rate and say so in `method_used`.
4. **Budget-remaining**: budget as-is for remaining months.
5. **Blended**: user-weighted average of 1 to 4; weights must sum to 100%.

Outputs per line and rolled up: YTD actual, remaining forecast, FYE, FYE vs budget (abs, %), direction, Budget Achievement % = FYE / full-year budget.
**Manual override**: type an FYE for any line in the editor. Overridden lines are excluded from the automatic method, marked, counted, kept in session state and exported on their own tab.
**Back-test** (mandatory): each method is fitted on the first n-3 actual months and scored (MAPE, line level and account-group level) on the 3 held-out months. Suppressed with a message if there are fewer than 5 actual months.

## FY+1 budget builder
**Base for every line is the CY full-year estimate (FYE), not the CY budget**, because next year should be built off the latest expected landing. The Forecast-tab method and any manual overrides therefore flow straight into FY+1.

| Driver | Annual figure | Rate derived from actuals |
|---|---|---|
| FIXED_ESCALATION | base x (1 + escalation%). Default escalation: revenue growth for Revenue lines, salary increment for payroll-type lines, otherwise inflation | shown: CY YoY growth of non-payroll costs, payroll, revenue |
| REVENUE_LINKED | `base_pct_of_revenue` x projected FY+1 revenue | CY YTD cost / CY YTD revenue |
| VOLUME_LINKED | `cost_per_unit` x (1 + inflation) x projected units, where projected units = CY full-year units x (1 + volume growth) | CY YTD cost / CY YTD units |
| HEADCOUNT_LINKED | `cost_per_head` x (1 + salary increment) x planned average headcount | CY YTD cost / CY YTD average headcount of the cost centre, annualised x 12/months |
| STEP_FIXED | base/12 per month; from the chosen month the monthly run-rate changes by the step % | none |
| MANUAL | the annual number you type | none |
| ZERO_BASED | excluded from the auto-build; blank until entered (guardrail warns) | none |

Unavailable driver types are disabled when their input file is missing (no headcount file: no HEADCOUNT_LINKED; no volume file: no VOLUME_LINKED). FX-exposed lines are multiplied by FX(FY+1) / FX(CY). Full-year CY units are the sum of the volume file's 12 CY months if present, otherwise YTD units annualised.
**Phasing**: annual figure across 12 months using the line's seasonality index (STEP_FIXED uses its step profile). Computed in integer cents; rounding residue goes to the largest month and the identity "months re-sum exactly to the annual figure" is asserted in code and exported as a check column.
**Review**: LY | CY Budget | CY FYE | FY+1 with growth % at line, cost centre, account group and total. **Guardrails** (warn, never block): any line moving more than 25% vs FYE, OpEx growth above revenue growth, negative budgets, ZERO_BASED lines left blank. **Scenarios** Base / Optimistic / Conservative are named assumption sets, saved to and reloaded from JSON (with the driver grid) and compared side by side.
**Export**: Summary, Monthly Phasing, Driver Assumptions, Assumptions, Line-level Build (with a text column holding the exact formula for every line), Scenario Comparison.

## What the AI layer can and cannot do
* **Layer 1: curated questions (22)** are deterministic pandas functions returning (text, table, optional chart). They work offline with no API key and are labelled **computed**.
* **Layer 2: free-form questions** go to a language model only if `ANTHROPIC_API_KEY` is set in `.streamlit/secrets.toml` (see `secrets.toml.example`). It is the only network use in the app besides the logged bootstrap downloads. The model receives aggregates and the top-25 lines under your active filters (amounts rounded to the nearest 1,000, never the raw ledger), plus the forecast table, FY+1 summary, assumptions and schema description, and the instruction to answer only from that data.
* **Numeric guard (mandatory)**: every numeric token in the model's answer (including 4.2 Lacs / 1.5 Cr style units) must exist in the supplied context within the declared rounding tolerance. If any cannot be matched, the answer is not shown; you get "I could not verify that answer against the data" plus the relevant table. Period labels and years are exempt; whole counts must match exactly. This guard checks that numbers are grounded; it cannot prove that the wording is a correct interpretation, so treat **AI-assisted** answers as a reading aid and use the table beside it.
* It cannot explain causes (the data has none), predict beyond the forecast methods, or answer from data you have not uploaded. If the key is missing the free-form box shows a non-blocking notice.
* Every answer carries its table, an **Add to report** button and the filter context it was computed under. History persists in the session and exports to Excel.
* **Executive Summary commentary** is separate, template-driven and states only magnitude, %, cost centre, persistence (one-off vs sustained) and share of total adverse variance.

## Sample data (`data/`, regenerate with `python scripts/make_sample_data.py`)
FY Apr-26 to Mar-27, budget 12 months, actuals Apr to Nov-26, LY 12 months; 6 cost centres, 40 budgeted GL lines (+1 unbudgeted). Deliberate cases:
* zero-budget line: IT / 6504 IT Consultancy
* GL in actuals but not budget: IT / 6599 Cyber Insurance (from Jun-26)
* sustained 3-month overspend: Plant-A / 5002 Freight & Logistics (Sep, Oct, Nov)
* no LY history: Sales & Marketing / 4101 Service Revenue
* strongly seasonal: Plant-A / 4002 Export Sales and Sales & Marketing / 6202 Advertising
* the actuals file is deliberately messy (different headers, category words, text amounts, one split duplicate row that is aggregated and warned, one stray row with an empty cost centre that is rejected with a reason).

## Display
Dense but calm: no gradients, no emoji, numbers right-aligned. Number format toggle (Indian Lacs/Crores, thousands, plain). Red = adverse, green = favourable, grey = on-target, with an amber/blue colourblind-safe toggle. Every table has **Download as Excel** (frozen header, number formats, conditional colour on variance columns driven by the direction column).

## Module map
`app.py` UI only. `src/`: `bootstrap, loaders, mapping, validate, variance, seasonality, forecast, budget_build, drivers, scenarios, qa_curated, qa_llm, commentary, format, export` as specified, plus two small helpers: `pipeline.py` (assembles a Model from validated ledgers and settings, data-quality tables) and `charts.py` (Plotly figure builders). No global mutable state; heavy work is cached with `@st.cache_data` keyed on file content hashes.

## Known limits
* "Other" account group is treated as a cost. If you book other income there, map it to Revenue.
* Negative amounts are converted to positive magnitudes with a warning (credit notes and reversals lose their sign; review them).
* Single currency. FX is a single multiplier on flagged lines.
* Run-rate forecasts do not know about one-offs; use manual overrides for those.


## Audit and board pack

* **Audit tab**: about 40 independent checks recompute budget, actual, variance, bridge, materiality, forecast (including Run-rate line by line) and FY+1 totals directly from the accepted ledger rows with separate code, then compare with what the app shows. Amounts must agree within Rs 0.50. Input files are fingerprinted (SHA-256). "Download audit workbook" saves the checks, settings, fingerprints and activity log.
* **Activity log**: append-only record (in `storage/workspace.db`) of uploads, mapping changes, overrides, FY+1 edits, analyst questions and downloads. It is kept when you press "Clear all data"; `python app.py --reset` removes it with the rest.
* **Board pack (PPT)**: the header button builds a 19-slide PowerPoint (decisions for the board, monthly trend, heat map, Pareto, watch-list, forecast range, FY+1 shape and scenarios, each chart with a one-line "so what") with editable charts from the current filters and unit. It needs `python-pptx` (in requirements.txt): run `pip install -r requirements.txt` inside `.venv` once.

## Ask the analyst

The analyst answers in three layers. (1) The 22 curated questions. (2) A built-in question engine that needs no API key: it reads the cost centres, GL lines, account groups, months, quarters and "last N months" in your question and answers look-ups, rankings, comparisons, trends, "why" breakdowns, forecast, FY+1, headcount and volume, audit, data quality and "how is X calculated". (3) If an API key is set, anything else goes to the language model, with every number verified against the data. Examples: "What is IT's actual vs budget in September?", "Top 3 cost lines by overspend", "Compare Plant-A and Plant-B", "Trend of Raw Materials by month", "Is the audit clean?".

Rebrand by editing `web/brand.js` (name, optional letters instead of the logo, company, colour).
