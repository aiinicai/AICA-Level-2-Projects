# Test results

All 27 automated tests passed in 67.03 seconds on 11 December 2026, using a freshly extracted Windows copy with Python 3.12 and Streamlit 1.68.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

| Coverage | Verification |
| --- | --- |
| Accounting arithmetic | Independently calculated month-one cash, EBITDA, profit, depreciation, working capital, debt and balance sheet totals match. |
| Reconciliation | Assets equal liabilities plus equity over 12, 24 and 36 months. Monthly cash movement reconciles and prior closing cash carries forward. |
| Historical data and ratios | All three 24-month ledgers pass. Gross margin and closing leverage agree with independent calculations. Invalid periods, values, units detected by reconciliation, and duplicate records are rejected. |
| Scenarios and risk | Delayed collections cause a month-one reserve breach in the fictional profitable manufacturer. Seeded simulations reproduce exactly. A zero-volatility distribution agrees with deterministic closing cash. |
| Breaking point and optimisation | A hand-calculated debtor-day threshold matches the numerical result. Optimisation meets the cash and DSCR constraints, and impossible limits return no plan. |
| AI and data isolation | Natural-language values pass the validated decision schema. Unknown fields and unconsented Gemini requests are rejected. SQLite records remain profile-scoped and deletion cascades. |
| Reporting and workflow | The PDF and Word files are generated, linked Excel formulas are present, and formula-like profile text remains text. Streamlit AppTest exercises all thirteen modules and the main offline demo path. |
| Market benchmarks | A mocked Gemini response verifies authorisation, search grounding and links. Streamlit AppTest records a source, saves the reviewed scenario, verifies the forecast input and includes the scenario in reports. |
| Guided director brief | The sample completes all four steps and exports in three formats. A new business gets the upload screen. A 36-month comparison from the simulator cannot carry into a 12-month decision brief. |
| Windows installation and launcher | An independent virtual environment was created in a fresh Windows extraction. Dependencies installed from a local wheel folder and passed `pip check`. The installer generated the shortcut for the extracted folder. The launcher started Streamlit quietly, handed off the ready URL, and reused the running server. |

Streamlit returned HTTP 200 on loopback. The live session rendered Home and
served the bundled Inter font. All three sample PDF pages were rendered and
visually reviewed. The bundled Word renderer was unavailable for pagination
review. Live Gemini and Ollama connections were outside the offline test run.

The [workflow verification](evidence/Guided_Workflow_Verification.md) records the actual application headings, case settings, figures and export options returned by Streamlit AppTest. The [PDF preview](evidence/Director_Brief_Page_1.png) was rendered from the sample brief.
