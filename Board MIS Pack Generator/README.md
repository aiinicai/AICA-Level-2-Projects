# Board MIS Pack Generator

Turns monthly trial balances (Actual, Budget, Prior Year) into a board-ready **Excel workbook** with statements, ratios, 7 native Excel charts, variance commentary and a watch-list.

**Core principle:** Python does every calculation. The AI only explains figures Python has already computed. Where the data cannot explain a variance, the commentary says *"Management input required on the driver."*

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py          # opens the web app
python app.py --selftest      # headless checks (no API key needed)
```

Google Colab: `!pip install -r requirements.txt`, then `!streamlit run app.py & npx localtunnel --port 8501`.

## Using the app

1. **Sidebar:** company name, units (Rupees / Lakhs / Crores), materiality thresholds, AI provider (Claude / OpenAI / Gemini / None), model name, API key (masked box). "Test connection" checks the key.
2. **Data:** use the built-in dummy data (default) or upload your own workbook. Download buttons give you the dummy data and a blank template.
3. **Preview** the mapped P&L, balance sheet, ratios and flagged variances.
4. **Generate Board Pack**, then download the Excel file.

## Input workbook (4 sheets)

| Sheet | Columns |
|---|---|
| Mapping | Ledger Name, Ledger Group, Reporting Head, Statement, Sub-category |
| Actual_TB | Month, Ledger Name, Debit, Credit |
| Budget | Month, Reporting Head, Budget Amount (monthly, P&L heads only) |
| PriorYear_TB | Month, Ledger Name, Debit, Credit |

Rules: months run April to March; P&L ledgers carry **cumulative YTD** balances; balance-sheet ledgers carry closing balances; the Reserves ledger is the **opening** balance of the year; every month's debits equal credits. Allowed Reporting Heads are listed on the Instructions sheet of the template.

## Output workbook

Cover, Executive Summary (KPI tiles, highlights), P&L (month and YTD, with live variance formulas), Balance Sheet, Ratios (with monthly trend), Variance Commentary (with a column for management's own comment), Charts, Watch-list, Notes, Mapping Used, Chart Data.

Charts: revenue vs budget vs prior year, EBITDA by month, operating expenses vs budget, EBITDA bridge (waterfall), cash and net debt, margins, working-capital days.

## Safeguards

- **API key** is held in session memory only. Never saved, logged or written to the workbook (only provider and model names are recorded).
- **Only computed figures** go to the AI, not ledger data.
- **Figure check:** every number in the commentary is matched against the supplied data; anything unmatched is marked ⚠ in the workbook.
- **Fallback:** if the key is missing or the call fails, rule-based commentary is used and the app says why.
- **Validation:** missing sheets or columns, unknown heads, unmapped ledgers, trial balance not tallying, non-consecutive months.

## Dummy data (generic company, about ₹60 crore revenue)

Planted talking points so the commentary has something to say: weak H1 and strong Q3 revenue; a one-off professional fee in September; power cost well over budget in H2; plant overhaul repairs in January; gross-margin squeeze in February and March; debtor days rising from about 55 to about 70, funded by the working-capital loan. Change the seed or months in the app.

## How to extend

- **New KPI / ratio:** add a row to `RATIO_META` and a line in `ratio_frame()`. It flows to the Ratios sheet, the payload and the preview.
- **New P&L line or head:** add to `PL_HEADS` / `PL_LINES` and `compute_lines()`.
- **New AI provider:** write `_call_xyz(model, key, system, user, max_tokens)` returning the reply text, register it in `_ADAPTERS`, and add an entry to `PROVIDERS`.
- **Different tone or format:** edit `SYSTEM_PROMPT` and `USER_PROMPT`.

## Known limitations

- Cost variances are against the original budget, not flexed for volume.
- Budget covers the P&L only; the balance sheet is compared with the prior year-end.
- Term loan is shown as non-current in full (no current-portion split), so the current ratio is slightly generous.
- The EBITDA bridge assumes EBITDA stays positive.
- Numbers use standard thousand separators, not Indian lakh grouping (amounts are in lakhs or crores by default).
- AI adapters were written to each provider's current SDK. Model names change often, so edit the Model box if a call is rejected.
- Commentary must be reviewed by a CA before circulation. This is a draft aid, not an audit or assurance report.

## Test checklist

1. `python app.py --selftest` prints "All self-checks passed."
2. Run the app on dummy data, generate with "None", open the Excel: charts render, no errors.
3. Pick a different reporting month: YTD and charts change.
4. Choose Claude with a wrong key: a clear warning appears and the pack still generates.
5. Upload the template as it is: validation stops you with a clear message.
