# FinStatement Analyzer

A multi-stage financial statement analysis platform for chartered accountants.

```
1 Ingestion -> 2 Extraction -> 3 Validation -> 4 Ratio & scoring engine -> 5 AI analysis -> 6 Reviewer -> 7 Report
```

| Phase | Scope | Status |
|---|---|---|
| 1 | Schema, validation, ratio and scoring engine, tests | **done** |
| 2 | Ingestion (PDF/OCR/XLSX/CSV/Tally), Gemini extraction, masking, audit, human review | **done** |
| 3 | Evidence pack, analyst / risk / reviewer agents, deterministic claim checks | **done** |
| 4 | Local knowledge base (Ind AS, Schedule III, CARO 2020, SAs), regulatory agent | **done** |
| 5 | FastAPI, Streamlit UI, DOCX/PDF reports, Docker, 10-case evaluation set | **done** |

## Running the app

Locally, in two terminals (from `D:\FS`):

```powershell
.\.venv\Scripts\python -m uvicorn finstat.app.api:app --port 8000
```
```powershell
$env:PYTHONPATH = "D:\FS"; .\.venv\Scripts\python -m streamlit run ui/app.py
```

Open http://localhost:8501 (the UI) or http://localhost:8000/docs (the API). With Docker:

```powershell
docker compose up --build
```

The workflow is: **1 · Upload** (a PDF, XLSX or CSV of the statements, or a Tally trial balance) →
**2 · Review & approve** (correct amounts; every correction is audited; critical errors block approval) →
**3 · Analyse** (ratios and scores, the optional AI review with red flags and regulatory references,
optional industry benchmarks) → **4 · Results & reports** (DOCX and PDF). The **Companies** tab compares
approved filings across years and companies; the **Audit trail** tab shows every event and verifies the
hash chain.

| Endpoint | Purpose |
|---|---|
| `POST /runs` | upload and extract (`source=tally` for a trial balance) |
| `GET /runs/{id}` | draft table, validation findings, page grounding |
| `POST /runs/{id}/edits` | `set_amount` / `remap` / `add_line` / `remove_line` (audited) |
| `POST /runs/{id}/approve` | approve; critical findings block, high ones need `acknowledge` |
| `POST /runs/{id}/analyse` | engine, plus the AI review if `ai` is true; benchmarks optional |
| `GET /runs/{id}/report.docx`, `.pdf` | the report |
| `GET /runs/{id}/audit` | audit events and chain verification |
| `GET /companies`, `POST /compare` | multi-year and multi-company comparison of approved filings |

The acting user comes from the `X-User` header. There is no login: this is a single-user local tool,
so put an authenticating proxy in front of it before sharing it.

**Storage.** Uploads stay in memory only. They are discarded once the analysis has used them, or after
4 hours, and the audit trail records the discard. `data/` (the `FINSTAT_DATA_DIR` setting) holds the
audit trail (`audit.db`), approved statements and AI results (`finstat.db`, used for comparisons), and
the knowledge index (`knowledge.db`).

**Docker.** The image installs Tesseract (OCR) and DejaVu fonts (the ₹ sign in PDF reports), runs as a
non-root user and reads the key from `.env` at run time. The Dockerfile was written without Docker
available on the development machine, so `docker compose up --build` has not yet been run.

## Reports

`finstat/report/` builds one list of content blocks, and both the DOCX writer (python-docx) and the PDF
writer (reportlab) render it. Sections:
- a cover with provenance (document hash, pages, approver, models and prompt versions, knowledge-base
  versions);
- a summary and charts (revenue/profit/CFO, margins, working-capital days);
- validation, ratio tables by category (Schedule III ratios marked), DuPont and scoring models, and
  significant movements;
- the red-flag register, the AI analysis with compact references, regulatory references with verbatim
  quotes, and points for discussion with management;
- coverage and limitations, a disclaimer, and an appendix with the approved statements;
- statements the reviewer rejected, which are excluded from the body and listed in Appendix B.

Amounts use lakh/crore digit grouping. Charts use the validated categorical palette in fixed order, one
axis per chart, with a legend and value labels.

## Evaluation (10 known-answer cases)

```powershell
.\.venv\Scripts\python scripts\run_eval.py --oracle      # no API calls; must score 100%
.\.venv\Scripts\python scripts\run_eval.py               # live, with the configured model
```

`finstat/evaluation/dataset.py` generates ten internally consistent filings: the balance sheet
balances, the P&L adds up and the cash flow ties to the balance sheet. Each is rendered as a PDF the way
a company prints it, and the generating statements are the answer key. The cases cover:
- units from rupees to crores, 0 and 2 decimals, and lakh/crore digit grouping;
- Division I (AS) captions;
- a cash flow starting from PAT;
- exceptional gain and loss, and a loss-making company;
- a first-year filing, and an unmapped caption.

The run reports:
- **extraction accuracy**: cells matching the key;
- **ratio accuracy**: every ratio recomputed from the extracted figures, agreeing with the key within 0.5%;
- source-page accuracy, unit detection, page grounding and validation blocks per case.

Results are saved to `data/eval/`. The oracle (perfect transcription) scores 100% and is a test, so any
shortfall in a live run is the model's.

Live result on 30 November 2026 (`gemini-3.6-flash`):

| Measure | Result |
|---|---|
| Extraction accuracy | **992/992 cells (100%)** |
| Ratio accuracy | **532/532 ratios (100%)** |
| Source pages | 100% correct |
| Unit detection | 10/10 |
| Validation | no case blocked |

Cases took 27 s to 370 s each while the model was under heavy load. C10 first failed on a reset
connection; dropped connections now fall back to the next model, and the re-run of C10 scored 106/106.

These cases are synthetic: clean layouts with one statement per page. Real reports are harder, so keep
adding real filings with verified answer keys to the evaluation set.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest
```

For scanned PDFs, install the [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) binary and
put it on PATH. Without it, pages with no text layer are flagged rather than read.

The Gemini API key is read from the environment only: `GEMINI_API_KEY`, or `GOOGLE_API_KEY`, which
takes precedence if both are set. Create a key in Google AI Studio. Optional settings:

| Variable | Default | Meaning |
|---|---|---|
| `FINSTAT_MODEL` | `gemini-3.6-flash` | Any Gemini model id, e.g. a Pro or Gemini 4 model |
| `FINSTAT_TEMPERATURE` | `0` | Set it to an empty value to use the model's default |
| `FINSTAT_SEED` | `7` | Fixed seed, for repeatable output |
| `FINSTAT_THINKING_LEVEL` | model default | `minimal` / `low` / `medium` / `high` |
| `FINSTAT_MAX_OUTPUT_TOKENS` | `32768` | Cap on output tokens |
| `FINSTAT_TIMEOUT_S` | `240` | Per-request timeout |
| `FINSTAT_ATTEMPTS` | `3` | Attempts per model, including the first |
| `FINSTAT_FALLBACK_MODELS` | `gemini-3.5-flash-lite` | Comma-separated models to try when the main one is overloaded, timed out or out of quota (503/504/429) |

The easiest way to set the key, or any of these, is the git-ignored `.env` file in the project root
(`GEMINI_API_KEY=...`). Values already set in the environment take precedence over the file.

Live check on 30 November 2026 (`gemini-3.6-flash`, synthetic known-answer PDF): 112/112 cells
(100%), 100% source pages correct, 0 validation findings, about 24 s, about 10K tokens.
`gemini-3.8-flash` was overloaded that day, and Gemini 4 models returned quota errors on a standard key.

Real-report check, same day (Bharat Dynamics Ltd annual report FY2025-26, 168 pages, `gemini-3.6-flash`):
- The page finder sent only pages 110–114.
- 75 line items came back in about 42 s and about 21K tokens.
- All 141 extracted amounts appear on the page they cite, and the validation pass is clean.
- The first run exposed a schema gap. A printed "Total liabilities" subtotal was double-counted and
  blocked by validation; it is fixed by the `total_liabilities` head (prompt 2.1.0).

## Package layout

```
finstat/
  schema/      canonical Schedule III heads, identities, Pydantic models, unit parsing, period views
  validation/  rule-based checks with severities; CRITICAL blocks analysis
  engine/      ratios, DuPont, common-size/trend, Altman/Piotroski/Beneish, anomalies, benchmarking
  ingestion/   PDF (text + OCR), XLSX, CSV, Tally Prime trial balance (XML / Excel / CSV), in memory
  extraction/  page selection, prompt, Gemini client, normalisation, human review and approval
  security/    reversible PAN / GSTIN / CIN / e-mail / name masking
  audit.py     append-only, hash-chained SQLite audit trail
tests/         pytest suite (no network: the model is faked)
```

## Extraction flow (Phase 2)

```
bytes -> ingest() -> Document (pages, OCR flags, sha256)
      -> select_statement_pages()        primary statements of the requested basis only
      -> Masker.mask()                   optional; placeholders such as [PAN_1], reversed locally
      -> Gemini (JSON schema output)     amounts copied exactly as printed, mapped to heads
      -> normalise()                     brackets, lakhs/crores, sign reconciliation, issues
      -> validate()                      -> ExtractionDraft
      -> ReviewSession                   edits audited; approve() blocked by CRITICAL, HIGH needs acknowledgement
      -> analyse_approved()              refuses statements changed after approval
```

* **Structured outputs.** A JSON schema (`extraction/schema.py`) is sent as `response_json_schema`
  with `response_mime_type="application/json"`. The reply is validated again with Pydantic. The model
  only transcribes; parsing, unit scaling and sign handling are deterministic Python.
* **Temperature 0** with a fixed seed, both configurable. They are in addition to the schema, a fixed
  versioned prompt (`PROMPT_VERSION`) and the deterministic stages around the model.
* **Prompt caching.** Gemini caches implicitly once a request's shared prefix passes the model's
  minimum, about 4,096 tokens on current models. The system instruction (rules plus the head catalogue)
  contains no per-run text, so it stays a stable prefix. The audit trail records
  `usage.cached_input_tokens`.
* **Grounding check** (`extraction/grounding.py`), deterministic and offline. Every extracted
  amount is looked up among the numbers printed on the page it cites; Indian or Western grouping
  and brackets are ignored.
  - An amount printed nowhere (a misread, or a figure the model computed) and a missing page are
    HIGH issues. Approval needs them acknowledged unless the reviewer corrects the value.
  - A wrong citation is fixed automatically when exactly one page sent to the model prints all of
    the line's amounts. Otherwise it is reported as LOW.
  - Values the reviewer types are marked `user_edited`. Counts go into the audit trail.
* **Blocked or truncated output** (safety and other blocking finish reasons, or `MAX_TOKENS`) raises
  an error rather than returning partial data.
* **Audit trail.** Each run records the input hash, page selection, masking counts (never the values),
  prompt id, version and hash, model, raw output, usage, every review edit (old and new value, actor,
  reason) and the approval. Rows are hash-chained and SQLite triggers block updates and deletes.
* **No permanent storage.** Uploads are processed from memory, and only their SHA-256 is kept.
* **Tally Prime.** `read_trial_balance()` + `tally_to_statements()` map reserved groups and ledger
  keywords to Schedule III heads with no model involved. They compute the change in inventories and
  the profit for the period, and report every assumption (for example, current maturities of loans) for
  the reviewer. Ledgers in user-defined groups are listed as unmapped until `group_map` covers them.

## AI analysis (Phase 3, `finstat/ai/`)

```
ApprovedStatements + AnalysisResult (+ Document in memory)
  -> build_evidence_pack()   numbered items: line items [E..] with period and page, ratios with their input
                             line items, DuPont and score models, YoY changes, anomaly flags, validation
                             findings, benchmarks; excerpts [T..] of the auditor's report and notes
  -> analyst agent           claims by section, each citing evidence ids
  -> risk agent              red-flag register (severity), points for discussion, coverage notes
  -> check_claim()           deterministic: cited ids exist; every figure matches the cited evidence
                             (rounding, %, lakh/crore/million); no regulatory reference unless the cited
                             excerpt contains it
  -> reviewer agent          independent pass: supported / partially_supported / unsupported / incorrect
  -> AIAnalysis              each claim: references (line item, period, page), check flags, verdict,
                             status verified / needs_review / rejected
```

- **Grounding.** The agents see only the pack and must cite it. They may not compute new figures,
  use outside knowledge, or cite standards from memory (RAG comes in Phase 4).
- **Masking.** The company name and identifiers are masked in the pack and unmasked in the output.
- **Audit.** Every request and response is recorded with its prompt id, version and hash, the model
  and token usage.
- **Caching layout.** All three calls send the same system instruction followed by the evidence
  pack. Only the `<task>` after the pack differs, so the long prefix is identical across calls.
  Gemini's implicit caching is best-effort; no cache hits were reported in the runs on 30 November 2026.
- **Note excerpts** are found by keyword and ranked toward numbered note headings, e.g. `38(6)
  Contingent liabilities`. Cross-references and boilerplate are ranked down. Two-column pages can
  interleave text.

Live check on 30 November 2026 (BDL FY2025-26, `gemini-3.6-flash`, three calls, about 130 s):
- 32 statements: 30 verified, 2 sent for review, 0 rejected.
- The reviewer flagged the two genuine overstatements.
- The risk register picked up the auditor's emphasis of matter on long-unmoved inventory and the
  contingent liabilities in Note 38(6).

## Knowledge base (Phase 4, `finstat/knowledge/`)

The knowledge base is local and offline: SQLite FTS5 full-text search (BM25 ranking, Porter stemming)
in `data/knowledge.db`. There are no embeddings and no API calls, and the reference texts never leave
the machine.

1. Save official PDFs in `D:\FS\knowledge\`, named so the source is recognisable: `Ind AS 37.pdf`,
   `SA 706.pdf`, `CARO 2020.pdf`, `Schedule III.pdf`, `Companies Act 2013.pdf`. An optional
   `knowledge/manifest.json` adds the version, source URL and retrieval date.
2. Build the index, and optionally try a search:
   ```powershell
   .\.venv\Scripts\python scripts\build_knowledge.py --search "contingent liability disclosure"
   ```

- **Passages follow the document's own numbering.** Ind AS and SA paragraphs, Companies Act sections
  and CARO paragraph-3 clauses each become a passage, so citations are precise: "Ind AS 37, para 86",
  "CARO 2020, clause 3(vii)".
- **Retrieval.** Each red flag or discussion point is mapped to topics (going concern, contingent
  liabilities, related parties, inventory, auditor's report, and others). Every topic has fixed
  queries aimed at the right family of documents, and the finding's own words are searched too.
- **The regulatory agent** sees the retrieved passages as `[K..]` items and links findings to provisions.
  Each link gives the locator, a quote and how the provision applies.
- **Deterministic checks.** The quote must appear word for word in the cited passage; whitespace,
  quote marks and dashes are normalised, and `...` may join fragments in order. The provision's
  citation and paragraph number must belong to that passage. The findings it names must exist.
  The reviewer agent checks these references as well.
- **Without a knowledge base** the review says so in its coverage notes and adds no regulatory
  references.

```python
from finstat.knowledge import KnowledgeStore
out = AIAnalyst().run(approved, result, document=doc, knowledge=KnowledgeStore("data/knowledge.db"))
```

Real-document handling, learned from the ICAI and Gazette PDFs:
- Tables of contents are skipped; their "Appendix" entries would otherwise relabel the whole standard.
- Numbered amendment footnotes ("9 Paragraphs 40F-40G inserted vide …") are dropped.
- Appendix paragraphs get their own locator ("Ind AS 37, Appendix A, para 10").
- A compiled Companies Act is split into its sections (from "BE it enacted") and Schedule III.
  Schedule III's numbering restarts per division and part, so its locators carry both: "Schedule III,
  Division II, General Instructions (Balance Sheet), item 6".
- Retrieval keeps only the Schedule III division that applies to the company: Division I for AS,
  Division II for Ind AS, Division III for Ind AS NBFCs.

Index as of 30 November 2026: about 1,650 passages from Ind AS 1, 2, 24 and 37 (ICAI compilation);
SA 570, 701 and 706; CARO 2020 (Gazette S.O. 849(E)); and the Companies Act 2013 with Schedule III
(as amended up to 1 April 2021). 15 known provisions were spot-checked and all are correctly located.

Live BDL run with the knowledge base (`gemini-3.6-flash`, four calls, about 170 s):
- 51 statements: 50 verified, 0 rejected.
- 10 regulatory references, each with a verbatim quote. For example: SA 706 for the emphasis of
  matter; Ind AS 2 para 33 and CARO 3(ii) for inventory; Ind AS 37 paras 14 and 28, CARO 3(vii) and
  Schedule III Division II item 6 for contingent liabilities and disputed dues.
- The one flag was a checker false positive, now fixed.

## Data contract (stage 2 -> 3 -> 4)

`FinancialStatements` holds `LineItem`s keyed by a canonical head (`finstat/schema/heads.py`), with
current-year and previous-year amounts **in absolute rupees** and the source page. Captions that do
not map to a head are stored as `unmapped` with `rolls_up_to` naming the total they belong to, so
subtotal checks still work. `FinancialStatements.from_reported(...)` scales amounts reported in
lakhs/crores (per-share figures are left unscaled). `parse_amount` handles `(1,234.50)` brackets,
Indian digit grouping, `-`/`Nil`, and currency symbols.

Sign conventions: expenses are positive; `changes_in_inventories` is signed as reported;
`exceptional_items` is + for a gain and - for a loss; cash-flow lines are + for inflows.

## Validation rules

| Rule | Check | Severity |
|---|---|---|
| `BS-BALANCE` | Total assets = total equity and liabilities | critical |
| `ID-PL-CONT`, `ID-PL-PAT` | PAT = PBT - tax; PAT = continuing + discontinued | critical |
| `ID-BS-TA`, `ID-BS-TEL`, `ID-PL-PBEIT`, `ID-PL-PBT`, `ID-CF-*` | Main totals | high, critical if > 5 % |
| `ID-BS-*`, `ID-PL-TI/TE/TAX/TCI` | Sub-totals equal the sum of their line items | medium, high if > 1 % |
| `CF-CASH-TIE` | Cash-flow closing cash = balance-sheet cash | high (low if the gap equals other bank balances) |
| `CF-START` / `CF-START-BASIS` | Cash-flow starting profit = PBT (or PAT, if configured) | high / medium |
| `CF-OPENING` | Opening cash = prior-year closing cash | medium |
| `SIGN` | Negative amount on a head that cannot be negative (bracket-parsing check) | medium |
| `DERIVED` / `MISSING` | A key total was not extracted | low / high |

Tolerance allows half a unit of the last printed digit for each figure involved (for example,
Rs 1,000 per figure in "Rs lakhs, 2 dp"). Materiality thresholds and per-rule severities can be set
in `ValidationConfig`.

## Engine

Each figure is a `Metric` carrying its formula, every input (head, period, value, source page, and
whether it was derived), any notes on proxies used, and a reason when it cannot be computed.

* **Ratios**: liquidity, leverage, DSCR, margins, ROE/ROA/ROCE, turnover, DIO/DSO/DPO/CCC,
  CFO/PAT, accruals ratio and free cash flow. Ten of the 11 Schedule III disclosure ratios are
  flagged; return on investment is omitted because it needs treasury detail.
* **DuPont**: the 3-step and 5-step decompositions are checked against each other.
* **Common-size** (vertical) and **trend** (horizontal and indexed) analysis over any number of years.
* **Altman Z / Z' / Z''**: picked by sector, listing and whether a market value is available.
  **Piotroski F** (9 criteria). **Beneish M** (8-variable model, -1.78 threshold).
* **Anomalies**: material YoY swings, sign flips, items appearing or disappearing, a round-number
  test, and Benford's first-digit law (chi-square and Nigrini MAD) on ledger-level amounts.
* **Benchmarking** against user-supplied industry ratios, taking into account whether higher or
  lower is better for each ratio.

Proxies, also attached to the outputs as notes: COGS = materials + purchases + change in
inventories; purchases = materials + purchases of stock-in-trade; SG&A = employee + other expenses;
debt includes lease liabilities; capital employed = tangible net worth + debt + DTL (ICAI guidance).
Average balances are used when the opening balance is available; otherwise the closing balance is
used and noted.

```python
from finstat.engine import analyse, AnalysisOptions
result = analyse([fy26_filing, fy25_filing], AnalysisOptions(industry_benchmarks={"current_ratio": 1.3}))
result.latest.ratio("roce").value
```
