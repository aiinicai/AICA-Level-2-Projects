"""Step 2 - Data loading.

Two sources:
  * sample  : the synthetic CSVs in /data (works offline, for development/demo backup)
  * live    : prices from Yahoo Finance via yfinance (NSE tickers end in .NS, Nifty 50 = ^NSEI)
              + fundamentals from a CSV you export from Screener.in and map to FUNDAMENTAL_COLUMNS
"""
from pathlib import Path
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent   # CSV files sit next to the code

# Columns the engine expects in the fundamentals file (one row per company).
FUNDAMENTAL_COLUMNS = {
    "ticker": "NSE symbol (e.g. TCS)",
    "name": "Company name",
    "sector": "Sector",
    "mcap_cr": "Market cap, Rs crore",
    "price": "Current share price, Rs",
    "eps": "EPS (TTM), Rs",
    "bvps": "Book value per share, Rs",
    "dividend_yield": "Dividend yield, %",
    "pe": "Current P/E",
    "pe_5y_avg": "5-year average P/E",
    "pb": "Price to book",
    "roe_avg10": "Average ROE, last 10 years, %",
    "roe_min10": "Lowest ROE in last 10 years, %",
    "roce_avg10": "Average ROCE, last 10 years, %",
    "roce_min10": "Lowest ROCE in last 10 years, %",
    "rev_cagr10": "Revenue CAGR, 10 years, %",
    "rev_growth_min10": "Lowest yearly revenue growth in last 10 years, %",
    "eps_cagr5": "EPS CAGR, 5 years, %",
    "opm": "Operating profit margin, %",
    "opm_change3": "Change in OPM over 3 years, percentage points",
    "debt_equity": "Debt to equity",
    "interest_cover": "Interest coverage, times",
    "current_ratio": "Current ratio",
    "cfo_pat": "Cash from operations / PAT, 5-year average",
    "fcf_positive_years10": "Years with positive free cash flow (of last 10)",
    "profit_years10": "Profitable years (of last 10)",
    "dividend_years10": "Years with dividend paid (of last 10)",
    "ev_ebit": "EV / EBIT",
    "roc_greenblatt": "Return on capital (EBIT / (net working capital + net fixed assets)), %",
    "promoter_holding": "Promoter holding, %",
    "promoter_holding_change1y": "Change in promoter holding over 1 year, percentage points",
    "promoter_pledge": "Promoter shares pledged, % of promoter holding",
    "auditor_flag": "1 if auditor resigned or qualified the accounts in last 3 years, else 0",
    "altman_z": "Altman Z-Score",
    "beneish_m": "Beneish M-Score",
    "piotroski": "Piotroski F-Score (0-9)",
    "avg_daily_value_cr": "Average daily traded value, Rs crore",
}


def load_sample():
    fund = pd.read_csv(DATA_DIR / "fundamentals_sample.csv")
    prices = pd.read_csv(DATA_DIR / "prices_sample.csv", index_col="date", parse_dates=True)
    return fund, prices, "NIFTY_SAMPLE"


def load_live(fundamentals_csv, years=10):
    """Real data path. Needs internet and `pip install yfinance`."""
    import yfinance as yf

    fund = pd.read_csv(fundamentals_csv)
    missing = [c for c in FUNDAMENTAL_COLUMNS if c not in fund.columns]
    if missing:
        raise ValueError(f"Fundamentals file is missing columns: {missing}")
    symbols = [f"{t}.NS" for t in fund["ticker"]] + ["^NSEI"]
    raw = yf.download(symbols, period=f"{years}y", auto_adjust=True, progress=False)["Close"]
    raw.columns = [c.replace(".NS", "") for c in raw.columns]
    raw = raw.rename(columns={"^NSEI": "NIFTY50"}).dropna(how="all").ffill()
    return fund, raw, "NIFTY50"


def write_template(path):
    """Blank fundamentals template with a description row - fill it from Screener.in exports."""
    pd.DataFrame([FUNDAMENTAL_COLUMNS]).to_csv(path, index=False)
