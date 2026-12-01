# Prompt 06 - Testing and QA

```text
Write an automated test-suite (unittest, runs anywhere) and execute it, then run a clean-environment test.

UNIT / DATA
- generated TB balances (opening, closing + P&L); generator is deterministic; other seeds also balance
- validation rejects: unbalanced TB, unmapped GL, unknown profit centre, missing sheet, bad period, negative
  amounts, missing file
ENGINE
- revenue equals TB credits on income GLs; PAT equals net of all P&L postings; subtotal identities for Actual,
  Budget and PY; profit centres sum to company; monthly sums to YTD; cash flow reconciles to TB cash;
  balance-sheet net equals PAT; no real company names present in the data
OUTPUTS
- files exist; PPT has 11 slides, 7 native charts, speaker notes; PPT figure equals engine figure; workbooks hold
  > 1,500 formulas and 4 dashboard charts; AI prompt contains verified numbers; CLI exit codes 0 / 2
EXCEL RECALCULATION (needs LibreOffice, otherwise skipped)
- recalculate both workbooks; no #REF!/#NAME?/#VALUE!/#DIV/0!; both Checks sheets show ALL CHECKS PASSED;
  every YTD line (Actual/Budget/PY) on PnL_Summary equals the Python engine; PC matrix, FS statements and BS KPIs
  equal the engine; changing the reporting month on Cover to 6 recalculates to Jan-Jun values

CLEAN ENVIRONMENT
- new virtual environment with no libraries -> run launcher -> libraries install automatically -> outputs created
  -> run the test-suite inside that environment
VISUAL QA: render every slide and workbook page to images and inspect for overflow, overlap, unreadable labels.
Fix and re-test until the suite passes.
```
