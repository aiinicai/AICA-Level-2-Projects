# Audit-to-Budget Planner

**Prepared as on 12-12-2026 IFRS & US GAAP**

A browser app that builds next year's budget from three years of audited financial statements and an estimate for the current year. It shows the budget in both IFRS and US GAAP layouts: the same amounts, presented differently.

Capstone project by AiVi.

**Submitted by:** Vikram Joshi · Membership No. 222179 · AICA Level 2 · Batch 130, Kuwait

### ▶ [Open the app](https://aivikramdata.github.io/audit-to-budget-planner/)
Runs in your browser, with nothing to install.

## Capstone presentation and video
- **Presentation:** [docs/Capstone_Presentation.pptx](docs/Capstone_Presentation.pptx) (12 slides), also as [PDF](docs/Capstone_Presentation.pdf)
- **Video walkthrough (6 min):** [Watch on Google Drive](https://drive.google.com/file/d/1b4J49_nAn980YRaFsYZLp1nep7oPdX5a/view?usp=drive_link)

## Try it
1. Open the app online at the link above, or download `AiVi-Audit-to-Budget.html` and double-click it. It works offline and needs nothing installed.
2. Click **▶ Watch how it works (2 min)** for a narrated tour, with sound on.
3. Or try it yourself: download the four sample files, upload them, and click **Prepare FY2027 budget**.

## What it does
- **Reads** three audited years and one estimate from Excel files. Each file holds the financial statements only, with no notes or schedules.
- **Builds** the next-year budget: profit or loss, financial position and cash flows. A monthly plan, three scenarios and a reliability back-test come with it.
- **Switches** between IFRS and US GAAP layouts.
- **Exports** an Excel budget with live formulas, and a printable PDF report.
- **Checks itself:** the Reliability test marks each budget line ✅ within or ❌ outside ±10%, and says in plain words which lines need human review.
- **Shows how it was tested:** the *Tested on 3 companies* page recalculates live back-tests on three listed Indian companies, with two narrated videos: how the testing was done, and what the app cannot predict.
- **Keeps your data private:** files are read in your browser, and nothing is sent to a server.

## Using your own company's accounts
The app cannot read PDFs. We recommend not uploading audited financial statements to any AI tool. Instead, download the blank Excel template from the app, or use `Sample files/Audited accounts template (blank).xlsx`. Copy in the figures from the signed accounts and upload the file. The template has four sheets: profit or loss, financial position, cash flows and changes in equity.

## How the method was tested
The budget method was back-tested on the public annual figures of three listed Indian companies (Kokuyo Camlin, Vinyl Chemicals (India) and Mayur Uniquoters), source Screener.in. For each, the app was given three audited years plus the next year as an estimate, and its budget for the following year was compared with the reported result: once before COVID (budget FY2019) and once after (budget FY2025).

| Method | Lines within ±10% (revenue, gross profit, operating profit, profit, total assets; 6 cases) |
|---|---|
| Method before testing | 8 of 30 |
| Repeating the estimate year | 13 of 30 |
| **Current method** | **15 of 30** |

The current method weights revenue growth to recent years and caps it at ±5%, and averages cost and working-capital ratios over the audited and estimate years. Revenue and total assets usually land within ±10%; profit often does not when margins are thin. The whole test is automated: `Backtest/backtest.py` maps raw figures into the app's lines, writes the input files, runs the app's engine and reports the errors. To test another company, add its figures to a raw `.json` file and run:
```
cd Backtest
python backtest.py raw_pre_covid.json
```

## Repository contents

| Path | What it is |
|---|---|
| `AiVi-Audit-to-Budget.html` | The app: one self-contained file, with the samples, template and narrated tour built in. |
| `index.html` | Opens the app, so the short link above works. |
| `Sample files/` | Four sample statement files for AiVi Trading Co., a fictional company (FY2023 to FY2025 audited, FY2026 estimate), and the blank template. |
| `Example outputs/` | The Excel budget and PDF report produced from the samples. |
| `Backtest/` | The automated back-test: scripts, raw public figures for the three companies, and the two result workbooks. |
| `python/` | The calculation engine and Excel reader/writer in Python, with tests. The HTML app uses the same calculations. |
| `docs/` | The capstone presentation, as PowerPoint and PDF. |
| `Prompts.md` | The prompts used to build the project, and the tour narration script. |

## Running the Python tests
```
pip install -r requirements.txt
cd python
python test_budget.py
```

## Limits
- IFRS and US GAAP change the presentation only, not the amounts. The app is not a statement of compliance, and leases are not re-measured.
- IFRS changes were checked against the standards in issue at 30 September 2026. US GAAP changes were checked against published summaries.
- The sample company and all its figures are fictional.
- Budgets are projections from historical accounts and cannot foresee unpredictable events such as pandemics, commodity price shocks, regulatory or tax changes, or the loss of a major customer.
- The tour voice is Microsoft Ava (neural), recorded with the edge-tts tool.

## Disclaimer
This app was created as part of a personal learning project and is provided for educational purposes only, "as is", without warranty of any kind. It does not provide financial, investment, tax, accounting or audit advice. The author accepts no responsibility or liability for any decision taken, or any loss incurred, from its use. Company figures used in the back-tests are public data shown for illustration only; no view on any company is expressed.
