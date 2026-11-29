# Architecture

Principle: **Python calculates, AI explains.** Every number comes from a deterministic engine; language models only narrate, route and synthesise, and always fall back to an offline rule-based analyst.

```
Uploads / sample data (TB, budget, sub-ledgers, payment history, PDFs/PNGs, policies)
        |
  data_loader + mapping  ->  engine (signed TB, YTD->monthly, P&L, BS, indirect cash flow)
        |                     ratios (21) | variance | aging | bu.py (BU P&L, allocation, ROA)
        |                     predict.py (payment-delay ML, 13-week cash, scenarios, Monte Carlo)
        |
  World (agents/world.py)  <-  rag/ (BM25 policy KB, parsed THRESHOLD lines)  <-  ocr/ (text layer -> RapidOCR -> Tesseract, invoice & bank parsers)
        |
  Five agents (own prompt, own tools, own LLM call, own report)  --Bus (message log)-->  Supervisor
        |                                                                                  routing, parallel phase 1,
        |                                                                                  Risk & Compliance cross-checks in phase 2,
        |                                                                                  priorities table, synthesis
  Streamlit UI (views/*, ui/theme.py)   |   board_deck.py (14-slide PPTX)   |   report_docx.py   |   Excel workbook
```

## Modules
| Module | Responsibility |
|---|---|
| `cfo_system/engine.py, ratios.py, variance.py, aging.py` | Financial statements, 21 ratios, budget variance (positive = favourable), AR/AP/inventory ageing |
| `cfo_system/bu.py` | Business-unit P&L, shared-cost allocation by revenue, BU budget variance, segment assets, return on assets, DSO by BU |
| `cfo_system/predict.py` | Payment-delay model (LogReg + Ridge, time-split validation), 13-week direct cash forecast, Base/Upside/Downside/Stress, vectorised Monte Carlo, revenue backtest |
| `cfo_system/rag/` | Heading-chunked BM25 index, citations such as `[POL-03 - 2. Bank covenants]`, machine-readable thresholds used by agent tests |
| `cfo_system/ocr/` | Text extraction, invoice parser, 8 validation checks (vendor master, VAT, footing, duplicate, delegation of authority, dates, IBAN), bank statement reconciliation |
| `cfo_system/agents/` | Agent base class, five agents, Supervisor |
| `views/`, `ui/` | Ten Streamlit pages, navy/white theme |

## Data privacy
Only aggregated figures and policy excerpts are sent to a language model; ledger lines, bank details and invoice images stay local. The company name is shared only if enabled.
