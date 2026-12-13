# BusinessTwin AI

## Synopsis

BusinessTwin AI gives an Indian SME a monthly, linked financial simulation for testing decisions before committing resources. A deterministic model produces profit and loss, balance sheet and cash flow projections. A scenario layer changes operational inputs, simulation estimates conditional financial risk, and reverse stress finds the point where a chosen financial condition fails.

The guided Home flow takes users through financial data, assumption review, scenario comparison and export. The director brief presents the decision, cash impact and recommended actions before the supporting analysis. The screen, chart and exports share the same opening balances, scenarios and horizon.

## Problem statement and objectives

A profitable SME can face a cash crisis while collections slow. Historical earnings may reveal little about the timing of a funding gap. The project links earnings to cash, estimates the month of a reserve breach, measures the gap and compares feasible responses under stated constraints.

## Innovation and differentiation

The workflow combines a confirmed natural-language decision, three linked statements, Monte Carlo risk, reverse stress and a constrained plan in a single local application. CFO recommendations report the quantitative impact of rerunning a scenario after each action. The optional language model extracts assumptions or orders evidence. Accounting and numerical findings come from the deterministic engine.

Optional Gemini research finds public industry and competitor sources. Users check the original reports and record comparable data before using a benchmark in a separate scenario. The manufacturing demo shows a ₹21.76 lakh reserve gap in month one despite unchanged projected annual profit of ₹68.52 lakh. A 30-day collection improvement raises projected minimum cash to ₹38.98 lakh.

## Technology stack and architecture

Python, Streamlit, Pandas, NumPy, SciPy, Plotly, SQLite, Pydantic, openpyxl, ReportLab, python-docx and pytest. Ollama and Gemini are optional.

```mermaid
flowchart LR
  A[Historical ledgers and profile] --> B[Validate and label data]
  B --> C[(Local SQLite)]
  C --> D[Calibrate base assumptions]
  E[Decision text or manual changes] --> F[Validate and confirm assumptions]
  F --> G[Monthly accounting engine]
  D --> G
  G --> H[Projected statements]
  G --> I[Monte Carlo, sensitivity and stress]
  G --> J[Constrained optimiser]
  H --> K[Dashboard and CFO evidence]
  I --> K
  J --> K
  K --> L[PDF, Word and Excel reports]
```

## Methodology

Revenue combines volume growth, price, losses and branch sales. Variable costs follow revenue. Closing receivables, inventories and payables use days-based assumptions. Operating cash reconciles profit through depreciation and movements in operating working capital. Investing cash reflects capex. Funding inflows and scheduled principal changes reconcile to debt. See [DECISIONS.md](../DECISIONS.md) for accounting conventions.

Monte Carlo varies six correlated, bounded drivers using seeded random sampling. Reverse stress scans an explicit shock range and refines the detected breach numerically. The optimiser compares constrained allocations using SLSQP and checks each candidate’s minimum cash and DSCR before displaying it.

## AI implementation and prompt library

See the [runtime prompts and examples](06_Prompt_Library.md) for decision extraction, CFO evidence selection and public market research.

- **Decision extraction.** Extract only explicit amounts, convert lakh and crore to INR and use null for missing fields. Produce the Pydantic Decision schema. Require a reviewed, selected set of values before calculation.
- **CFO evidence selection.** Given validated evidence keys and indexed candidate actions, return ordered keys and action indexes. Render validated engine values directly. The same portfolio of actions is available through deterministic rules.
- **Demo question.** “How can I improve cash flow when a customer is paying late?”
- **Demo decision.** “Open a branch with investment of Rs. 30 lakh, hire five employees at Rs. 40,000 per month each and expect additional monthly sales of Rs. 10 lakh after three months.”
- **Expected extraction.** Capex 3,000,000 INR, five hires, 40,000 INR per hire per month, 1,000,000 INR incremental sales per month, starting in month four. Funding, capex timing and additional operating costs require review.

## Limitations and roadmap

See [README.md](../README.md) for modelling, simulation, import and security limitations. Future releases could add loan-by-loan amortisation, GST and tax schedules, debtor-level probabilities of default, automated statement mapping, independent financial model validation and access controls.
