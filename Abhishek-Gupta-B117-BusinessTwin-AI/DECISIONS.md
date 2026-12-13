# Modelling and technical decisions

- All amounts are INR and the forecast advances by calendar month. Working capital uses a 30-day convention with revenue or material cost as the applicable proxy.
- Forecast growth is annual and compounded monthly. Price and volume are independent. Historical baselines use up to 12 populated months.
- Price changes apply to existing sales without increasing unit material costs. Incremental branch revenue uses the base material margin and starts in the same selected month as the branch staffing and incremental overhead.
- Cash is a signed analytical balance. Negative cash shows an unfunded requirement. New debt is funded once in month one, with interest on opening principal plus the draw, and principal instalments capped by outstanding debt.
- Taxes are modelled on positive pre-tax profit and paid in the same month. GST, loss carryforwards, dividends and deferred taxes are outside the model.
- Straight-line depreciation applies a monthly rate to gross carrying cost and is capped by available net book value. Capex and loan repayments are cash flows.
- DSCR uses EBITDA less cash tax over principal plus interest. Operating losses use EBIT. A zero denominator gives an unavailable ratio.
- Missing inputs remain missing at import. A forecast from actuals requires a complete linked ledger. Supplementary datasets remain available for review and export.
- Simulation uses path-level correlated truncated normals and configured assumptions. Stress searches a bounded grid before refining the first crossing. Optimiser results are checked against the deterministic model.
- Cloud AI requests need explicit consent. Provider responses are schema-validated, and CFO responses select from model evidence and actions. Deterministic options are available without credentials.
- Google Search grounding is used for discovery and citation review. Only independently verified, user-entered evidence and assumptions are saved. Historical observations and outlooks retain their period and evidence type. The base forecast stays separate from the benchmark scenario.
