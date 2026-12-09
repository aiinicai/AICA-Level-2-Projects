# AI Stock Breakout Screener (CAR Super Breakout Scanner)

**AICA Level 2 Capstone Project** · CA Ajay Aggarwal (Gurugram)

An AI-assisted, educational screener for NSE stocks. It finds stocks in a confirmed uptrend, explains in plain English why each one qualified, scores news sentiment with AI, and tracks every signal (winners and losers) to measure how well the method actually works. A built-in backtest tests the same rules on 3 to 5 years of past data.

> **Disclaimer:** Educational screener signals only. Not investment advice. The author is not a SEBI-registered Research Analyst. Stock market investments are subject to market risks; past performance does not guarantee future returns.

---

## 1. Problem statement

Retail investors and finance professionals who want to study breakout stocks face three problems:

1. **Too much manual work.** Checking hundreds of stocks every day against moving averages, trend rules, fundamentals and news is slow and error-prone.
2. **Unexplained "tips".** Most screeners and social-media tips give a stock name with no reasoning, so the user learns nothing and cannot judge the risk.
3. **No accountability.** Results are rarely tracked honestly. Losing calls disappear, so nobody knows whether a method really works.

## 2. Solution

A single Python / Streamlit application that:

- **Scans the NSE universe every trading day** after market close (about 330 stocks) using a defined, transparent rule set.
- **Combines three views into one score:** technical trend, company fundamentals and AI-scored news sentiment.
- **Explains every signal** in plain English (why it qualified, key fundamentals, news tone, main risk).
- **Tracks every signal** in a public Target Tracker at 5 / 10 / 20 / 30 / 60 / 90 / 180 trading days, including stop-loss hits.
- **Backtests the rules** on historical data, with no look-ahead, trading costs and a Nifty 50 comparison.

## 3. Where AI is used

| Area | What it does | Technology |
|---|---|---|
| News sentiment | Scores each headline from -5 to +5 with a one-line reason. Understands Indian financial phrasing such as "loss narrows" or "promoter pledge reduced". | Selectable engine: Claude (LLM), FinBERT (finance-trained transformer) or VADER, with automatic fallback and caching |
| Signal explanation | Writes a 2-3 line plain-English note for each signal | Claude (LLM), or a template when no API key is set |
| Score weights | Learns how much weight each technical component of the score deserves, from backtest outcomes, and checks it on a hold-out period before use | Logistic regression on "target hit before stop-loss" (explainable model) |
| AI assistant access | Lets Claude Desktop / Claude Code answer questions like "show today's IT sector breakouts" from the app's data, read-only | MCP server (`car_scanner_mcp.py`) |

## 4. Method (rules)

All thresholds can be changed in **Admin → Signal settings**.

- **CAR line:** a running average of closing prices starting from the stock's 1-year high. It is *positive* when it has risen on each of the last 10 trading days.
- **Positive Breakout:** close above SMA 30, 50 and 200, and CAR positive.
- **Short-term view:** reference level = close; risk level = SMA 50 / % floor, or an ATR-based stop (selectable); reference target = 2 × risk.
- **Long-term view:** above SMA 200, ROE > 15%, debt/equity < 1, 3-year revenue CAGR ≥ 10%, profit growth > 0, P/E below sector median.
- **Penny / micro watch:** low-price or small-cap stocks with strong positive news and volume above 2× the 20-day average (can be switched off).
- **Composite score:** technical 50% · fundamental 30% · news 20%. Inside the technical part, fixed or learned sub-weights can be used.
- **Tracking rules:** Open → Target Achieved / SL Hit / Expired. If target and stop-loss are hit on the same day, stop-loss is assumed first (conservative).

## 5. Features

- Dashboard with market breadth (breakouts, % of stocks above SMA 50/200, top sectors, index levels)
- Scan table with filters, Breakout Levels (one card per stock), Stock Detail charts, Penny / Micro watch
- Target Tracker: every signal, winners and losers; win rate shown only after enough signals have closed
- Backtest page: win rate, average and median return, holding days, max drawdown, equity curve, Nifty comparison
- Data health panel, automatic retry of failed downloads, stale-data warning, data-glitch filter
- Excel export, daily database backup, NSE holiday calendar
- Scheduled daily engine (Windows Task Scheduler) and an MCP server for Claude

## 6. How to run

**Requirements:** Python 3.10 or newer and an internet connection (prices come from Yahoo Finance; news from public RSS feeds).

```bash
pip install -r requirements.txt
streamlit run car_scanner.py
```

On Windows you can instead double-click `Install_and_Run_CAR_Scanner.bat`, which installs the libraries and starts the app.

**First use:**

1. Open the app in the browser (usually http://localhost:8501) and click **Create account**. The **first account becomes Admin**; later accounts get full access.
2. Go to **Admin → Jobs & logs → Full daily engine**. The first run downloads price history, fundamentals and news, and takes about 5-10 minutes.
3. Open **Dashboard**, **Scan**, **Breakout Levels** and **Target Tracker**.
4. To run the backtest: open the **Backtest** page (or run `python car_scanner.py --job backtest`).

**Optional AI settings:** copy `.env.example` to `.env` and add an Anthropic API key to turn on Claude news scoring and signal notes. Without a key, the app uses FinBERT / VADER and template notes, so it works fully offline from paid APIs.

**Command-line jobs:**

```bash
python car_scanner.py --job daily      # full daily run (prices, fundamentals, news, events, signals, tracker)
python car_scanner.py --job news       # news and sentiment only
python car_scanner.py --job backtest   # historical backtest
```

## 7. Project structure

```
car_scanner.py                    Main application (Streamlit UI, daily engine, backtest, AI modules)
car_scanner_mcp.py                Read-only MCP server so Claude can query the scanner's data
Install_and_Run_CAR_Scanner.bat   One-click Windows installer and launcher
requirements.txt                  Python libraries
.env.example                      Optional settings (API key etc.) - copy to .env
```

The database is created automatically on first run (SQLite in `./car_data`, or a OneDrive "CAR Scanner Data" folder if found).

## 8. Data privacy and security

- No API keys, passwords or personal data are included in this repository. Keys are read only from a local `.env` file.
- Passwords are stored as bcrypt hashes. Login has lockout after repeated failed attempts.
- The MCP server is read-only and never exposes user accounts or passwords.
- Only public market data is used (Yahoo Finance, NSE, BSE, SEBI and public news feeds).

## 9. Limitations

- Free data sources can be delayed, incomplete or occasionally wrong (for example, unadjusted splits). The app flags and withholds such stocks.
- The backtest uses today's stock list, so it has survivorship bias. Historical fundamentals and news are not freely available, so long-term and penny backtests use technical rules only.
- Signals are generated from end-of-day data only.
- This is an educational and research tool. It does not consider any individual's financial situation.

## 10. About this capstone edition

This repository contains the capstone edition of the app. The subscription and payment module of the author's private version has been removed, and every signed-up user gets full access so evaluators can see all features.

---

**Author:** CA Ajay Aggarwal · AICA Level 2 · Gurugram
