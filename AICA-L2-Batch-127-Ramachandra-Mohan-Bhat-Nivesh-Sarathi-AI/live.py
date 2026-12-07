"""
Live NSE data from Yahoo Finance (yfinance) - no CSV needed.

For each stock it downloads company info + annual income statement, balance sheet
and cash flow (Yahoo gives about 4 years), then CALCULATES the engine's columns:
ROE, ROCE, growth, cash conversion, Piotroski F-Score, Altman Z-Score and
Beneish M-Score.

Data Yahoo does NOT provide (left neutral, flagged in the app):
  promoter pledge, auditor resignations/qualifications, 1-year promoter change.
"""
import math
import time

import numpy as np
import pandas as pd

# Large-cap NSE universe (editable in the app). Yahoo symbol = ticker + ".NS"
NSE_LARGE_CAPS = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "BHARTIARTL", "ITC", "SBIN",
    "LT", "HINDUNILVR", "BAJFINANCE", "KOTAKBANK", "AXISBANK", "MARUTI", "SUNPHARMA",
    "HCLTECH", "TITAN", "ULTRACEMCO", "NTPC", "ASIANPAINT", "M&M", "POWERGRID",
    "ONGC", "NESTLEIND", "WIPRO", "TECHM", "TATASTEEL", "JSWSTEEL", "COALINDIA",
    "ADANIPORTS", "BAJAJ-AUTO", "GRASIM", "HINDALCO", "CIPLA", "DRREDDY", "EICHERMOT",
    "BRITANNIA", "APOLLOHOSP", "DIVISLAB", "TATACONSUM", "BEL", "TRENT", "PIDILITIND",
    "HAVELLS", "DABUR",
]
INDEX_SYMBOL = "^NSEI"

SECTOR_MAP = {      # Yahoo sector -> app sector
    "Financial Services": "Banking & Finance", "Technology": "IT Services",
    "Consumer Defensive": "FMCG", "Healthcare": "Pharma & Health",
    "Consumer Cyclical": "Auto & Consumer", "Industrials": "Capital Goods",
    "Basic Materials": "Metals & Materials", "Energy": "Energy",
    "Communication Services": "Telecom", "Utilities": "Utilities",
    "Real Estate": "Realty",
}


# ---------------------------------------------------------------- helpers
def _row(df, *names):
    """First matching row of a Yahoo statement, oldest -> newest, as floats."""
    if df is None or df.empty:
        return None
    for n in names:
        if n in df.index:
            s = pd.to_numeric(df.loc[n], errors="coerce")
            s = s.sort_index()                       # columns are dates
            return s if s.notna().any() else None
    return None


def _last(s, k=-1):
    try:
        v = float(s.dropna().iloc[k])
        return v if math.isfinite(v) else np.nan
    except Exception:
        return np.nan


def _div(a, b):
    try:
        return a / b if b not in (0, None) and np.isfinite(a) and np.isfinite(b) else np.nan
    except Exception:
        return np.nan


def _cagr(s):
    s = s.dropna() if s is not None else None
    if s is None or len(s) < 2 or s.iloc[0] <= 0 or s.iloc[-1] <= 0:
        return np.nan
    return ((s.iloc[-1] / s.iloc[0]) ** (1 / (len(s) - 1)) - 1) * 100


def _yoy_min(s):
    s = s.dropna() if s is not None else None
    if s is None or len(s) < 2:
        return np.nan
    return float((s.pct_change().dropna() * 100).min())


# ---------------------------------------------------------------- core calculation
def compute_fundamentals(ticker, info, fin, bs, cf, price_hist=None):
    """Turn Yahoo info + statements into one engine row. Pure function (testable offline)."""
    price = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
    mcap = info.get("marketCap") or np.nan
    rev = _row(fin, "Total Revenue", "Operating Revenue")
    ni = _row(fin, "Net Income", "Net Income Common Stockholders")
    ebit = _row(fin, "EBIT", "Operating Income")
    gp = _row(fin, "Gross Profit")
    interest = _row(fin, "Interest Expense", "Interest Expense Non Operating")
    eps_s = _row(fin, "Diluted EPS", "Basic EPS")
    sga = _row(fin, "Selling General And Administration")
    ta = _row(bs, "Total Assets")
    eq = _row(bs, "Stockholders Equity", "Common Stock Equity")
    ca = _row(bs, "Current Assets")
    cl = _row(bs, "Current Liabilities")
    tl = _row(bs, "Total Liabilities Net Minority Interest")
    re_ = _row(bs, "Retained Earnings")
    ltd = _row(bs, "Long Term Debt")
    debt = _row(bs, "Total Debt")
    recv = _row(bs, "Accounts Receivable", "Receivables")
    ppe = _row(bs, "Net PPE")
    inv_cap = _row(bs, "Invested Capital")
    shares = _row(bs, "Ordinary Shares Number", "Share Issued")
    cfo = _row(cf, "Operating Cash Flow")
    fcf = _row(cf, "Free Cash Flow")
    dep = _row(cf, "Depreciation And Amortization", "Depreciation Amortization Depletion")
    divs = _row(cf, "Cash Dividends Paid", "Common Stock Dividend Paid")

    def series_ratio(a, b):
        if a is None or b is None:
            return None
        return (a / b.reindex(a.index)).replace([np.inf, -np.inf], np.nan).dropna()

    roe = series_ratio(ni, eq)
    roce = series_ratio(ebit, ta - cl) if (ta is not None and cl is not None) else None
    opm = series_ratio(ebit, rev)
    n_years = len(ni.dropna()) if ni is not None else 0
    scale10 = 10 / n_years if n_years else 0

    eps = info.get("trailingEps") or _last(eps_s)
    pe = info.get("trailingPE") or _div(price, eps)
    # Historical P/E from fiscal-year-end prices and that year's EPS
    pe_hist = []
    if price_hist is not None and eps_s is not None:
        ph = price_hist.dropna()
        for d, e in eps_s.dropna().items():
            if e > 0 and len(ph) and ph.index[0] <= pd.Timestamp(d):
                pe_hist.append(float(ph.asof(pd.Timestamp(d))) / e)
    pe_avg = float(np.mean(pe_hist)) if pe_hist else pe

    div_rate = info.get("dividendRate") or info.get("trailingAnnualDividendRate") or 0
    ev = info.get("enterpriseValue") or np.nan

    # --- Piotroski F-Score (last two fiscal years)
    def up(s):
        return s is not None and len(s.dropna()) >= 2 and s.dropna().iloc[-1] > s.dropna().iloc[-2]

    def down(s):
        return s is not None and len(s.dropna()) >= 2 and s.dropna().iloc[-1] < s.dropna().iloc[-2]

    f = 0
    f += _last(ni) > 0
    f += _last(cfo) > 0
    f += up(series_ratio(ni, ta))
    f += _last(cfo) > _last(ni)
    f += down(series_ratio(ltd, ta)) or (ltd is None)
    f += up(series_ratio(ca, cl))
    f += not up(shares)
    f += up(series_ratio(gp, rev))
    f += up(series_ratio(rev, ta))

    # --- Altman Z-Score (latest year)
    TA = _last(ta)
    z = (1.2 * _div(_last(ca) - _last(cl), TA) + 1.4 * _div(_last(re_), TA)
         + 3.3 * _div(_last(ebit), TA) + 0.6 * _div(mcap, _last(tl)) + 1.0 * _div(_last(rev), TA))

    # --- Beneish M-Score (latest vs prior year; missing pieces set neutral = 1)
    def idx_ratio(cur, prev):
        v = _div(cur, prev)
        return v if np.isfinite(v) else 1.0

    def two(s):
        return (_last(s), _last(s, -2)) if s is not None and len(s.dropna()) >= 2 else (np.nan, np.nan)

    (r1, r0), (rv1, rv0), (g1, g0) = two(recv), two(rev), two(gp)
    (a1, a0), (c1, c0), (p1, p0) = two(ta), two(ca), two(ppe)
    (d1, d0), (s1, s0), (l1, l0) = two(dep), two(sga), two(cl)
    (lt1, lt0) = two(ltd)
    dsri = idx_ratio(_div(r1, rv1), _div(r0, rv0))
    gmi = idx_ratio(_div(g0, rv0), _div(g1, rv1))
    aqi = idx_ratio(1 - _div(c1 + p1, a1), 1 - _div(c0 + p0, a0))
    sgi = idx_ratio(rv1, rv0)
    depi = idx_ratio(_div(d0, d0 + p0), _div(d1, d1 + p1))
    sgai = idx_ratio(_div(s1, rv1), _div(s0, rv0))
    lvgi = idx_ratio(_div(l1 + np.nan_to_num(lt1), a1), _div(l0 + np.nan_to_num(lt0), a0))
    tata = _div(_last(ni) - _last(cfo), TA)
    tata = tata if np.isfinite(tata) else 0.0
    m = (-4.84 + 0.920 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi
         - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi)

    vol = info.get("averageVolume") or info.get("averageDailyVolume10Day") or 0
    eq_last, debt_last = _last(eq), _last(debt)
    sector_raw = info.get("sector") or "Other"
    return {
        "ticker": ticker,
        "name": info.get("longName") or info.get("shortName") or ticker,
        "sector": SECTOR_MAP.get(sector_raw, sector_raw),
        "mcap_cr": _div(mcap, 1e7),
        "price": price,
        "eps": eps,
        "bvps": info.get("bookValue", np.nan),
        "dividend_yield": _div(div_rate, price) * 100 if price else 0.0,
        "pe": pe,
        "pe_5y_avg": pe_avg,
        "pb": info.get("priceToBook", np.nan),
        "roe_avg10": float(roe.mean() * 100) if roe is not None and len(roe) else np.nan,
        "roe_min10": float(roe.min() * 100) if roe is not None and len(roe) else np.nan,
        "roce_avg10": float(roce.mean() * 100) if roce is not None and len(roce) else np.nan,
        "roce_min10": float(roce.min() * 100) if roce is not None and len(roce) else np.nan,
        "rev_cagr10": _cagr(rev),
        "rev_growth_min10": _yoy_min(rev),
        "eps_cagr5": _cagr(ni),
        "opm": _last(opm) * 100 if opm is not None else np.nan,
        "opm_change3": (_last(opm) - _last(opm, 0)) * 100 if opm is not None and len(opm) > 1 else 0.0,
        "debt_equity": _div(debt_last, eq_last) if np.isfinite(debt_last) else 0.0,
        "interest_cover": _div(_last(ebit), abs(_last(interest))) if interest is not None else 99.0,
        "current_ratio": info.get("currentRatio") or _div(_last(ca), _last(cl)),
        "cfo_pat": _div(cfo.sum(), ni.sum()) if cfo is not None and ni is not None else np.nan,
        "fcf_positive_years10": round((fcf.dropna() > 0).sum() * scale10) if fcf is not None else 0,
        "profit_years10": round((ni.dropna() > 0).sum() * scale10) if ni is not None else 0,
        "dividend_years10": (round((divs.dropna().abs() > 0).sum() * scale10) if divs is not None
                             else (10 if div_rate else 0)),
        "ev_ebit": _div(ev, _last(ebit)),
        "roc_greenblatt": (_div(_last(ebit), _last(inv_cap)) * 100 if inv_cap is not None
                           else (float(roce.iloc[-1]) * 100 if roce is not None and len(roce) else np.nan)),
        "promoter_holding": (info.get("heldPercentInsiders") or 0) * 100,
        "promoter_holding_change1y": 0.0,          # not available from Yahoo
        "promoter_pledge": 0.0,                    # not available from Yahoo
        "auditor_flag": 0,                         # not available from Yahoo
        "altman_z": z if np.isfinite(z) else 3.0,
        "beneish_m": m,
        "piotroski": int(f),
        "avg_daily_value_cr": _div(vol * (price or 0), 1e7),
        "years_of_data": n_years,
    }


# ---------------------------------------------------------------- network fetch
def fetch_prices(tickers, years=10):
    import yfinance as yf
    syms = [f"{t}.NS" for t in tickers] + [INDEX_SYMBOL]
    raw = yf.download(syms, period=f"{years}y", auto_adjust=True, progress=False,
                      threads=True)["Close"]
    raw.columns = [str(c).replace(".NS", "") for c in raw.columns]
    raw = raw.rename(columns={INDEX_SYMBOL: "NIFTY50"})
    return raw.dropna(how="all").ffill()


def fetch_live(tickers, progress=None, pause=0.3):
    """Download everything. Returns (fundamentals, prices, index_col, failed_tickers)."""
    import yfinance as yf
    prices = fetch_prices(tickers)
    rows, failed = [], []
    for i, t in enumerate(tickers):
        if progress:
            progress(i / len(tickers), f"Reading {t} ({i + 1}/{len(tickers)})")
        try:
            tk = yf.Ticker(f"{t}.NS")
            info = tk.info or {}
            row = compute_fundamentals(t, info, tk.financials, tk.balance_sheet, tk.cashflow,
                                       prices[t] if t in prices.columns else None)
            if row["price"] and np.isfinite(row["mcap_cr"]) and row["years_of_data"] >= 2:
                rows.append(row)
            else:
                failed.append(t)
        except Exception:
            failed.append(t)
        time.sleep(pause)                      # be polite to Yahoo's servers
    if progress:
        progress(1.0, "Done")
    fund = pd.DataFrame(rows)
    # Fill gaps with neutral values so a missing statement doesn't crash the scoring
    neutral = {"roe_avg10": 12, "roe_min10": 8, "roce_avg10": 12, "roce_min10": 8, "rev_cagr10": 8,
               "rev_growth_min10": 0, "eps_cagr5": 8, "opm": 15, "pe": 25, "pe_5y_avg": 25,
               "pb": 3, "current_ratio": 1.2, "cfo_pat": 1, "ev_ebit": 20, "roc_greenblatt": 15,
               "interest_cover": 10, "eps": 0, "bvps": 0, "avg_daily_value_cr": 10}
    for c, v in neutral.items():
        if c in fund:
            fund[c] = pd.to_numeric(fund[c], errors="coerce").fillna(v)
    return fund, prices, "NIFTY50", failed


def market_pe(fund):
    """Market-cap-weighted P/E of the universe (total market cap / total earnings)."""
    f = fund[(fund["pe"] > 0) & (fund["pe"] < 300)]
    earnings = (f["mcap_cr"] / f["pe"]).sum()
    return float(f["mcap_cr"].sum() / earnings) if earnings else np.nan
