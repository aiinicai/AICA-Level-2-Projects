# NSE Market Analysis

A dashboard that shows technical and fundamental analysis of NSE indices and companies, built in Python with Streamlit from NSE's free daily files.

![Companies page](docs/images/companies.png)

**For education only.** The dashboard shows analysis. It gives no investment advice and no recommendations.

## What it shows

| Page | What you see |
|---|---|
| All indices | Every index NSE reports for the day, as tiles or a list |
| Sector rotation | How each index is moving against the NIFTY 50 |
| Breadth and strength | How many companies took part in a move, and which were ahead of the index |
| Companies | Price, volume, delivery and technical readings for each company in an index |
| Technical chart | Candles with averages, MACD, RSI, support, resistance and more |
| Fundamentals | P/E, P/B, dividend yield, implied earnings, dividends and board meetings |
| Scorecard | Factual conditions that are met or not met for each company |
| Backtest | What following a fixed rule would have done in the past |

## Quick start

**Windows app, no Python needed:** download it from the [Releases page](https://github.com/cabalamurugan/nse-market-analysis/releases/latest) and double-click it.

**From the source code:** you need Windows and Python (built and tested with Python 3.13 on Windows 11). In PowerShell:

```powershell
git clone https://github.com/cabalamurugan/nse-market-analysis.git
cd nse-market-analysis
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open http://localhost:8501 in your browser. On first use, the app asks where to keep its data and can download the last month from NSE. **No market data files are stored with the source code.** The Windows app comes with sessions from 1 October to 31 December 2026.

To make a Windows app that runs without Python, see [Building the Windows app](docs/USER_GUIDE.md#14-building-the-windows-app).

## Guide

The [User guide](docs/USER_GUIDE.md) covers every page, every figure and how it is worked out, downloading data, and fixing common problems.

## Data

Figures come from public daily files on `archives.nseindia.com`. The app waits at least 1.5 seconds between requests, downloads at most 31 days at a time, and stops for an hour if NSE refuses a request. Check NSE's terms before sharing the data itself.
