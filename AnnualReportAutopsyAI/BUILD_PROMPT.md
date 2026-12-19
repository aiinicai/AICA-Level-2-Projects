# Prompt to build Annual Report Autopsy AI

Build **Annual Report Autopsy AI**, a Windows desktop application in Python that ships as source and as a single .exe.

**Branding.** Show "Conceptualised and Developed by CA Randal Rodrigues" in the window and every report.

**Input.** A company name, NSE symbol, ISIN or 21-character CIN of an NSE-listed company.

**Lookup.** Match names and symbols against NSE's EQUITY_L.csv and SME list. For a CIN, get the legal name from the free GLEIF API (`filter[entity.registeredAs]`), then match it to NSE. Ask the user to choose when more than one company matches. Explain that CINs beginning with U are unlisted.

**Data (nseindia.in, falling back to nseindia.com).** Warm up cookies on the HTML pages, rate-limit requests, and download only from NSE HTTPS domains.
- `/api/corporates-financial-results` (year-end XBRL up to FY2024)
- `/api/integrated-filing-results` (year-end XBRL from FY2025)
- `/api/annual-reports` (PDF or zip)

Never mix consolidated and standalone figures. If NSE refuses the request, say so and offer manual file import.

Honour the number of years the user selects, and say why if fewer exist. Before FY2025, take each column's period from DateOfStart/EndOfReportingPeriod, not the context dates.

**Share price.** A separate tab with NSE daily closes (70 rows per request, so fetch in 90-day windows), adjusted for splits and bonuses.

**Signal.** Valuation (P/E, P/B, EV/EBITDA, yields, own P/E history, growth implied by the price), DuPont and growth rates, then a rule-based BUY/HOLD/SELL with reasons for and against, guard rails for audit warnings, NO SIGNAL when data is missing, and a SEBI caveat. The AI may explain the signal but not invent its own.

**Technical analysis.** A tab with candlesticks (1/5/15 minute, daily, weekly) from NSE, split and bonus adjusted, SMA/EMA/Bollinger/volume/RSI/MACD, candlestick and chart pattern detection, support, resistance and trendlines, zoom, pan, crosshair, a 30-second live refresh while the market is open, and a TradingView link. Keep the technical lean separate from the fundamental signal and say patterns often fail.

**Charts.** Trends for revenue, profit, cash flow, margins, returns, leverage, liquidity, coverage, working capital and cost mix, in the app and in reports.

**Analysis (deterministic).** Growth, margins, ROE, ROCE, leverage, interest cover, liquidity, working-capital days, cash conversion, free cash flow, accruals, Piotroski F-score, Altman Z'', and red flags with severity and the numbers behind each. Scan the annual report for qualified, adverse or disclaimed opinions, going-concern doubt, emphasis of matter, fraud reporting and defaults, giving page numbers and ignoring standard auditor boilerplate. Critical findings cap the score. State that the score is a heuristic.

**AI.** Offline narrative and Q&A by default. With an optional API key, use the Claude API, treat filing text as untrusted data, cite page numbers, and give no investment advice.

**Output.** Desktop window with analysis, flags, financial table, charts, report text and Q&A. Export HTML, PDF, Word and Excel.

**Data for testing.** Sample datasets built from real NSE filings, a script to download the originals, and a clearly fictional annual report PDF.

**Quality.** Tests for parsing, lookup, retrieval (with a fake NSE), analysis, PDF checks, reports, CLI and GUI; accounting-identity checks on the sample data; a Windows build script that runs the tests and then checks the built .exe.
