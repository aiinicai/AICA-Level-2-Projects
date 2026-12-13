# BusinessTwin AI

**Simulate Before You Decide.** An offline-first financial digital twin for Indian SMEs and Chartered Accountants, developed as an ICAI AICA Level 2 capstone.

## Install and launch on Windows

From PowerShell in this folder, using Python 3.11 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

For a fresh Windows installation, extract the folder and double-click `install.bat` once. It installs the dependencies and creates a **BusinessTwin AI** shortcut in the extracted folder. Double-click the shortcut to start the app in the background and open [BusinessTwin AI](http://127.0.0.1:8502). Dependency installation requires package access or a local wheelhouse. The core workflows run offline after installation. Run tests with `.\.venv\Scripts\python.exe -m pytest -q`.

## Five-minute demo

1. On **Home**, choose **Try the guided sample** with the Manufacturing business selected. Review the fictional financial history.
2. Continue to **Review assumptions**. Check the figures calculated from history and confirm the editable forecast assumptions.
3. In **Compare a decision**, use **Delayed customer payments**, a 12-month horizon and a 30-day collection improvement. Select **Calculate and review decision**.
4. In **Review and export**, identify the first cash reserve breach and compare the three cash paths. Review the suggested actions and edit the owners or timing before exporting.
5. Download the director brief as PDF, editable Word or Excel with model workings. Use **Analysis tools** for the linked statements, benchmarks, risk simulation and the CFO module.

## Work with live figures

On **Home**, choose **Use my business data**. Create or select a profile, enter the cash reserve you want to maintain, then upload or enter a linked monthly ledger. Label its provenance and source units. BusinessTwin checks the ledger before you confirm forecast assumptions. For separate statements or supplementary schedules, use **Financial Data Import** under **Analysis tools**. Saved analysis, scenarios and datasets are isolated by profile. The sample workspace holds edits during the browser session.

The director brief and comparison use one scenario, opening balance sheet and projection horizon. **Reports** can reopen the latest guided analysis or build a brief for another case. Simulations and reverse stress tests are included when their opening balances, assumptions and horizon match the report scenario.

For optional AI, copy `.env.example` to `.env`. Set `OLLAMA_MODEL` for an installed local Ollama model, or `GEMINI_API_KEY` and `GEMINI_MODEL` for an available Gemini model. Select a provider in the UI. The Gemini checkbox authorises sending the specified text or evidence for that action. Offline rules work with no credentials. Provider output is validated. Numerical conclusions come from the deterministic model.

## Industry and competitor benchmarks

1. For web research, create a [Gemini API key](https://aistudio.google.com/apikey). If `.env` is absent, copy `.env.example` to `.env`. Set `GEMINI_API_KEY` and keep or update `GEMINI_RESEARCH_MODEL` to a model with Google Search access in your project. Restart the app. Search grounding may use paid quota. [Gemini pricing](https://aistudio.google.com/docs/pricing)
2. Open **Industry & Competitor Benchmarks**. Enter the public subsector, geography and optional competitor names. Authorise the request and search. The app sends only the public search fields you enter. Gemini displays its research and source links for your review. [Google Search grounding](https://aistudio.google.com/docs/google-search)
3. Open the original sources and check the definition, period and relevance. Record an independently verified value or range, the source URL and a comparability note. The offline form supports sales volume growth, gross margin, receivable days, payable days, inventory days and annual borrowing rates.
4. Select one benchmark per assumption, choose the values to model and explain their fit. Save a named scenario and compare projected revenue, profit and cash versus base. Use the saved scenario in Monte Carlo, stress testing or the CFO module. In **Reports**, select it to include the comparison and reviewed sources.

The app keeps independently entered evidence and scenario assumptions with the business profile. Gemini's grounded answer is displayed for the search submission and is not stored or used as forecast input. Google's separate processing terms apply to grounded requests. [Gemini API terms](https://aistudio.google.com/docs/terms#grounding-with-google-search)

## Project structure

- `app.py` and `business_twin/workflow.py` implement Home and the four-step workflow. `business_twin/pages.py` implements the thirteen analysis modules.
- `business_twin/model.py`, `health.py` and `scenarios.py` implement accounting, ratios and scenarios.
- `business_twin/risk.py` implements simulation, sensitivity, reverse stress and optimisation.
- `business_twin/ai.py` implements extraction, optional providers and CFO recommendations.
- `business_twin/benchmark.py` implements grounded web research and verified benchmark scenarios.
- `business_twin/data.py` and `report.py` implement validation, SQLite and export.
- `business_twin/decision_review.py` uses one projection basis for the screen and exports. `business_twin/board_report.py` formats the PDF and Word briefs. Inter is bundled under the included Open Font License.
- `sample_data/` contains three fictional 24-month ledgers. `generate_samples.py` regenerates the ledgers and logo.
- `tests/` holds financial and Streamlit workflow checks.
- `capstone_submission/` holds the submission material.
- `SPEC.md`, `PLAN.md`, `STATUS.md` and `DECISIONS.md` record scope, milestones and assumptions.

## Limitations

The accounting model covers simplified monthly SME ledgers. It uses a common effective tax rate, material cost as a proxy for credit purchases, aggregated debt and a single principal payment schedule. Customer default approximates lost future sales and slower collections. Record a write-off externally if an actual historical receivable becomes irrecoverable. Imported monetary fields share a declared source unit. Reconciliation detects many mixed-unit errors, and consistent mislabelling or mixed units in standalone schedules may still pass validation. The Excel statement formulas recalculate accounting totals from exported workings. Scenario drivers require rerunning the application.

Cash risk percentages depend on inputs and selected distributions. The stress search samples a configured range and may miss a short-lived crossing between grid points. Optimisation uses local constrained search, and a feasible result can still have commercial dependencies. Offline text extraction supports common numeric phrasings, with manual confirmation and entry available for other wording.

This is a local capstone application. SQLite is unencrypted, profile access uses the operating system boundary, and deleting a profile does not securely erase filesystem copies or backups. Keep the default loopback binding. Optional AI services have their own operating and retention policies. The application has not undergone independent security or financial model validation.
