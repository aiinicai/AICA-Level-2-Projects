# The five agents and the Supervisor

Each agent has its own role prompt, its own tool wrapper (every call logged on the Bus), its own analysis code and its own narration step (LLM or offline). They do not share a prompt or a result object.

| Agent | Scope | Example tests |
|---|---|---|
| Performance Agent | P&L, budget variance, BU profitability | EBITDA vs budget, loss-making BUs, margin erosion, allocation impact |
| Liquidity Agent | Working capital, covenants | DSO/DIO/DPO, AR>90 days vs policy, covenant headroom, dead stock |
| Forecast & Scenario Agent | 13-week cash, scenarios, Monte Carlo, ML | Minimum-cash breach week, stress funding gap, probability of breach, late-payment risk by customer |
| Risk & Compliance Agent | Policy compliance, cross-checks | Receives peer reports in phase 2; policy thresholds from POL-01..08; concentration; priority ranking |
| Document Intelligence Agent | OCR, invoice and bank checks | Duplicate, VAT error, over-authority, unapproved vendor, bank vs ledger reconciliation |

**Supervisor**: routes the question by keywords to the relevant agents, runs phase 1 in parallel (ThreadPool), then phase 2 (Risk & Compliance with peers' reports), runs cross-agent checks, retrieves policy passages, builds a ranked priorities table and writes the synthesis (LLM, or offline). Deterministic answers (approval limits, policy thresholds, covenant status, late payers) are computed directly and cited. The **Investigation trace** tab shows every message and tool call.
