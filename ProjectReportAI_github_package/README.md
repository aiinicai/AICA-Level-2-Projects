# ProjectReport.AI

AI-assisted project report and projected financials for term-loan applications. Capstone project, AICA Level 2 (ICAI).

The user describes the project in up to 100 words, sets the term loan terms, and uploads the previous year's financial statements, the current year's GST returns and any existing loan statements. The app produces:
- an Excel financial model with live formulas, integrity checks, DSCR and sensitivity cases, and
- a Word project report with yellow `[[...]]` items that a CA must confirm.

It is a draft for CA review. It is not financial, audit or legal advice.

## Run it
```
pip install -r requirements.txt
streamlit run ProjectReportAI.py
```
A Windows .exe can be built as described in `BUILD_EXE.md`.

## AI use
- **No API key:** the app writes prompts you paste into any chat assistant, then you paste the reply back.
- **Anthropic API key:** the app calls the API itself (research, narrative, reading unusual documents). It asks for consent first. The key is never stored.
- Statements in ordinary layouts, GSTR-3B PDFs and text loan statements are read by rules, with no AI.

## What the model does
- Previous-year actuals feed the projections. Last year's cash accruals reduce the fresh capital needed.
- Term loan terms are parameters: instalments, frequency, method, moratorium, principal-only or principal-and-interest moratorium, capitalisation.
- If cash would turn negative, owners bring funds in: capital for proprietorships, partnerships and LLPs; interest-free unsecured loans from directors for companies.
- Year-end cash is kept within the term loan balance (subject to a minimum working cash and lien-marked deposits). Surplus goes out as repayment of director loans, capital return in later years, and drawings or dividends.
- **Feasibility screen:** the app refuses to build when the inputs are extreme, for example a very large loan against a small business, turnover jumping several times over, or a DSCR below 1. Limits are in `LIMITS` in the source.

## Guardrails
Historical figures, GST numbers and loan terms are never invented; the app reads them or asks. Formulas are shown in the Excel file. The report never says "guaranteed" or "assured". Amounts are in Rs lakh.

## Samples
`sample_cases/` holds two fictional case studies with PDF financial statements, GSTR-3B returns and loan statements. See `CASE_STUDIES.md`.

## Reading PDFs
The app tries several ways of taking text out of a PDF (pypdf plain and layout modes, and pdfplumber, PyMuPDF or `pdftotext` when installed) and uses the first that yields a balance sheet and profit and loss. If none does, a panel titled "Why was it not read?" shows what text was found. Scanned PDFs need the API route or the Excel template.

## Limits
The API route was tested only with a mock. GST reading was tested on the sample layout; real GSTR-3B downloads may differ, in which case type the monthly figures. Not tested on Windows.
