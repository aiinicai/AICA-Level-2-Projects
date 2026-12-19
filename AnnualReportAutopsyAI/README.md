# Annual Report Autopsy AI

**Conceptualised and Developed by CA Randal Rodrigues**

Desktop app that pulls an NSE-listed company's filings and examines them: ratios, red flags, audit-report warnings, charts, Q&A and exportable reports.

## Get the Windows .exe
1. Install 64-bit Python 3.11 or newer from python.org and tick **Add python.exe to PATH**.
2. Unzip this folder and double-click **build_exe.bat**. It installs the libraries, runs the tests, builds and checks the program.
3. Run `dist\AnnualReportAutopsyAI.exe`.

No Python on your PC? Push this folder to a GitHub repository; the included workflow builds the .exe on a Windows runner and attaches it to the run.

## Run from source
    pip install -r requirements.txt
    python main.py                       # desktop app
    python main.py TCS                   # command line, live NSE
    python main.py --sample RELIANCE     # offline sample
    python main.py --files results.xml annual_report.pdf

## Using it
- Type a company name, NSE symbol, ISIN or CIN and press **Run autopsy**.
- **Number of years** (2-10) applies to live runs, samples and imports. NSE's XBRL filings give profit and cash flow from about FY2018, but a full balance sheet only from FY2023, so balance-sheet ratios show n/a before that.
- **Verdict** gives a BUY / HOLD / SELL signal from five weighted scores: quality 25, growth 20, financial strength 20, valuation 25, momentum 10. 68 or more is BUY, 48-67 HOLD, below 48 SELL. A qualified audit opinion or going-concern warning forces SELL; a high-severity flag or an expensive price blocks BUY. It shows NO SIGNAL for banks or when price, corporate-action or balance-sheet data is missing. The thresholds are in `ar_autopsy/valuation.py`; they are design choices, not back-tested.
- **Before you share it:** giving buy/sell calls to others in India may require SEBI Research Analyst registration.
- **Speed:** figures and the signal appear first (marked PROVISIONAL) while the annual report is read in the background. Price history is kept on disk and only the newest week is downloaded again, filings and report text are read once, and up to four NSE requests run at a time. The first run for a company is the slowest. To start clean, delete the `AnnualReportAutopsy\cache` folder in your user folder.
- **Technical** draws candlesticks (1, 5, 15 minute, daily, weekly) with SMA, EMA, Bollinger, volume, RSI and MACD, marks candlestick patterns (hammer, engulfing, stars and others), chart patterns (double top/bottom, head and shoulders, triangles, wedges, channels), support, resistance and trendlines. Press **Load chart** after analysing a company; tick **Live** to refresh every 30 seconds while the market is open. Mouse wheel zooms, drag pans. It needs a connection to NSE, so sample datasets have no offline candles.
- **Live data limits:** NSE gives about one intraday price a minute with no volume, so intraday highs and lows are approximate. This is polled web data, not an exchange tick feed. **Open in TradingView** opens the same symbol on tradingview.com.
- **Charts** holds the ratio graphs; **Share price** shows NSE closes adjusted for splits and bonus issues (rights issues and demergers are not adjusted).
- **Load sample** works with no internet: TCS, Reliance, Tata Steel, Asian Paints (figures filed with NSE, FY2022-26; Reliance from FY2023).
- **Import files** takes XBRL results (.xml) and annual reports (.pdf/.zip) you downloaded yourself. Use it if NSE refuses the app's requests.
- To try the report-text checks, import `sample_data\FICTIONAL_sample_annual_report.pdf` (an invented company).
- An AI key is optional. Pick **Claude** or **Gemini (Google AI Studio)** in the app and paste the key, or set `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` or `GOOGLE_API_KEY`. Figures, flags and matching report pages are then sent to that provider under your key. The app does not save keys.
- Gemini: create the key at https://aistudio.google.com. On Google's unpaid tier, submitted content may be used to improve Google products and read by human reviewers, so do not send confidential files. Models can be changed with `ARA_GEMINI_MODEL` (default `gemini-3.8-flash`) and `ARA_CLAUDE_MODEL`.
- `python tools\download_sample_filings.py` downloads the original filings behind the samples.

Reports and cache are kept in `%USERPROFILE%\AnnualReportAutopsy`.

## What has and has not been verified (13 Dec 2026)
Verified: the automated tests; sample share prices matched a checksum of NSE's month-end closes; sample figures matched against NSE's XBRL files; NSE endpoint and response formats observed in a browser; CINs of the four samples checked on GLEIF.

Not yet verified:
- Version 1.1 live retrieval by the app itself (older filings and price history). NSE may refuse non-browser clients; use Import files if so.
- Text checks on a real annual report (tested on the fictional one only). Treat findings as pointers to a page.
- The Claude and Gemini API calls with real keys (tested with stand-ins).
- The Windows build and .exe (a Linux build from the same recipe works).

## Limits
- NSE has no official free API for these filings; endpoints can change, and NSE's terms of use apply.
- Banks and NBFCs file a different format: no industrial ratios or score for them.
- CIN lookup depends on the company having an LEI record.
- Scanned (image-only) PDFs are not OCR'd.
- Borrowings exclude lease liabilities; returns use year-end balances.
- Screening aid only. Not investment advice.
