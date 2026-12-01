# Indian Stock Screener (Nifty 500)

A desktop stock screener for Indian stocks, written as a single Python file.
It uses a dark theme and downloads free data from NSE and Yahoo Finance.

## Features

- **Dashboard:** Nifty 50, Sensex and Bank Nifty with their daily change, plus the top 10 gainers and losers.
- **Screener:** minimum and maximum filters for P/E, ROE, debt/equity, sales growth, dividend yield,
  market cap, RSI and 1-year return, with a sector filter. Four presets: Value, Quality, Growth
  and Momentum. Click a column header to sort, export results to CSV, and double-click a stock to open it.
- **Stock:** candlestick chart with 50- and 200-day moving averages and RSI, key fundamentals,
  a score from 0 to 100, and strengths and red flags in plain English.
- **Watchlist & Portfolio:** save stocks and record buy trades to see your profit and loss.
  Everything is stored locally in SQLite.
- **Background download:** data downloads with a progress bar while the window stays usable. It is
  cached, so later launches are instant.

## Requirements

- Windows, macOS or Linux
- Python 3.10 or newer

## Quick start (Windows)

1. Download or clone this repository.
2. Double-click **`run_screener.bat`**. The first time, it installs the required libraries
   and then opens the app.

## Manual start (any OS)

```bash
pip install -r requirements.txt
python stock_screener.py
```

The first launch downloads prices for 500 stocks, which takes about 5 minutes. The data is saved
in a `cache` folder next to the script. Prices refresh after 12 hours, or when you click
**Refresh data**. Fundamentals refresh every 7 days.

## Tech

PyQt6 (user interface) · pyqtgraph (charts) · yfinance (data) · pandas · sqlite3

## Disclaimer

This app is for education and research only. It is **not investment advice**. Data comes from
Yahoo Finance and NSE and may be delayed or incomplete.
