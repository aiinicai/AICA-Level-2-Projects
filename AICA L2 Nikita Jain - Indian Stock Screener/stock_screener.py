"""
Indian Stock Screener (Nifty 500)
=================================
A single-file desktop stock screener for Indian stocks.

    Tech : PyQt6 (UI), pyqtgraph (charts), yfinance (data), pandas, sqlite3
    Run  : python stock_screener.py

Sections in this file
    1. CONFIG      - paths, colours, presets, constants
    2. DATA        - Nifty 500 list, price / fundamentals download, cache
    3. INDICATORS  - RSI, moving averages, returns
    4. SCORING     - 0-100 score, strengths and red flags in plain English
    5. STORAGE     - SQLite watchlist and portfolio
    6. UI          - dark theme, widgets, tabs, main window

Note: data comes from Yahoo Finance and is for education / research only.
It is not investment advice.
"""

# =============================================================================
# 1. CONFIG
# =============================================================================
import json
import logging
import math
import sqlite3
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, date
from pathlib import Path

import numpy as np
import pandas as pd
import pyqtgraph as pg
import yfinance as yf
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QPointF, QRectF, QDate
from PyQt6.QtGui import QColor, QPalette, QPainter, QPicture, QFont
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFormLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QLineEdit, QComboBox,
    QGroupBox, QProgressBar, QFileDialog, QMessageBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QDateEdit, QFrame, QSplitter,
    QCompleter, QScrollArea, QSizePolicy,
)

APP_TITLE = "Indian Stock Screener — Nifty 500"
BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "cache"
UNIVERSE_FILE = CACHE_DIR / "nifty500.csv"
PRICES_FILE = CACHE_DIR / "prices.pkl"
FUND_FILE = CACHE_DIR / "fundamentals.csv"
INDICES_FILE = CACHE_DIR / "indices.pkl"
META_FILE = CACHE_DIR / "meta.json"
DB_FILE = CACHE_DIR / "portfolio.db"
LOG_FILE = CACHE_DIR / "app.log"

# When started with pythonw (no console) stdout/stderr are None; send them to a log file.
CACHE_DIR.mkdir(exist_ok=True)
if sys.stdout is None or sys.stderr is None:
    _log = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

# yfinance prints "No data found, symbol may be delisted" for newly listed / placeholder
# symbols. These are harmless, so keep them out of the console.
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

NIFTY500_URL = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

# How old cached data may get before it is downloaded again automatically
PRICES_MAX_AGE_H = 12          # prices + indices
FUND_MAX_AGE_H = 24 * 7        # fundamentals (slow to download, change rarely)
UNIVERSE_MAX_AGE_H = 24 * 30   # Nifty 500 constituents

PRICE_PERIOD = "2y"
PRICE_BATCH = 50               # tickers per yfinance batch download
FUND_WORKERS = 8               # parallel fundamentals requests

INDICES = {                    # display name -> Yahoo ticker
    "Nifty 50": "^NSEI",
    "Sensex": "^BSESN",
    "Bank Nifty": "^NSEBANK",
}

# Colours (dark theme)
C_BG = "#14161b"
C_PANEL = "#1b1e25"
C_BORDER = "#2a2e37"
C_TEXT = "#d6d9e0"
C_MUTED = "#8a909c"
C_ACCENT = "#5b9cf5"
C_UP = "#26a69a"
C_DOWN = "#ef5350"
C_MA50 = "#f5b041"
C_MA200 = "#af7ac5"

# Screener filters: key -> (label, unit tooltip)
FILTERS = {
    "pe": ("P/E", "Price / earnings (x)"),
    "roe": ("ROE %", "Return on equity, %"),
    "de": ("Debt / Equity", "Total debt / shareholder equity (x)"),
    "sales_g": ("Sales growth %", "Revenue growth, latest quarter YoY, %"),
    "div_y": ("Dividend yield %", "Trailing dividend yield, %"),
    "mcap_cr": ("Market cap ₹Cr", "Market capitalisation in ₹ crore"),
    "rsi": ("RSI (14)", "Relative strength index, 0-100"),
    "ret_1y": ("1Y return %", "Price return over the last 12 months, %"),
}

# Presets: key -> (min, max); None = no limit
PRESETS = {
    "Value": {"pe": (0, 18), "de": (None, 1.0), "div_y": (1.0, None), "roe": (10, None)},
    "Quality": {"roe": (18, None), "de": (None, 0.5), "sales_g": (5, None), "mcap_cr": (5000, None)},
    "Growth": {"sales_g": (15, None), "roe": (12, None), "ret_1y": (0, None)},
    "Momentum": {"ret_1y": (25, None), "rsi": (55, 75)},
}

# Columns in the screener / dashboard tables: (key, header, format)
SCREEN_COLS = [
    ("symbol", "Symbol", None), ("name", "Company", None), ("sector", "Sector", None),
    ("price", "Price ₹", "{:,.2f}"), ("chg", "Day %", "{:+.2f}"),
    ("pe", "P/E", "{:.1f}"), ("roe", "ROE %", "{:.1f}"), ("de", "D/E", "{:.2f}"),
    ("sales_g", "Sales gr %", "{:.1f}"), ("div_y", "Div %", "{:.2f}"),
    ("mcap_cr", "MCap ₹Cr", "{:,.0f}"), ("rsi", "RSI", "{:.0f}"),
    ("ret_1y", "1Y %", "{:+.1f}"), ("score", "Score", "{:.0f}"),
]
COLOURED_COLS = {"chg", "ret_1y"}


# =============================================================================
# 2. DATA
# =============================================================================
class Cancelled(Exception):
    """Raised inside the worker when the user closes the window mid-download."""


def _strip_tz(df):
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df = df.copy()
    df.index = idx.normalize()
    return df


def _num(v, scale=1.0):
    """Convert a yfinance value to float (or NaN)."""
    try:
        if v is None:
            return np.nan
        f = float(v)
        return f * scale if math.isfinite(f) else np.nan
    except (TypeError, ValueError):
        return np.nan


def fetch_fundamentals_one(symbol):
    """Download key fundamentals for one NSE symbol. Returns dict or None."""
    try:
        info = yf.Ticker(symbol + ".NS").info or {}
    except Exception:
        return None
    if not info or len(info) < 5:
        return None
    return {
        "symbol": symbol,
        "long_name": info.get("longName") or info.get("shortName") or "",
        "pe": _num(info.get("trailingPE")),
        "fwd_pe": _num(info.get("forwardPE")),
        "pb": _num(info.get("priceToBook")),
        "roe": _num(info.get("returnOnEquity"), 100),
        "de": _num(info.get("debtToEquity"), 0.01),          # Yahoo gives %
        "sales_g": _num(info.get("revenueGrowth"), 100),
        "earn_g": _num(info.get("earningsGrowth"), 100),
        "div_y": _num(info.get("dividendYield")),              # already in %
        "mcap_cr": _num(info.get("marketCap"), 1e-7),          # ₹ -> ₹ crore
        "margin": _num(info.get("profitMargins"), 100),
        "current_ratio": _num(info.get("currentRatio")),
        "eps": _num(info.get("trailingEps")),
        "book_value": _num(info.get("bookValue")),
        "beta": _num(info.get("beta")),
        "high_52w": _num(info.get("fiftyTwoWeekHigh")),
        "low_52w": _num(info.get("fiftyTwoWeekLow")),
        "fetched": time.time(),
    }


def clean_universe(uni):
    """Drop NSE placeholder rows such as 'DUMMYHEG' (temporary index entries)."""
    sym = uni["symbol"].astype(str).str.upper()
    return uni[~sym.str.startswith("DUMMY")].reset_index(drop=True)


def download_prices(tickers, period=PRICE_PERIOD, progress=None):
    """Batch-download daily OHLCV. Returns {ticker: DataFrame}."""
    out = {}
    batches = [tickers[i:i + PRICE_BATCH] for i in range(0, len(tickers), PRICE_BATCH)]
    for bi, batch in enumerate(batches):
        try:
            data = yf.download(batch, period=period, interval="1d", group_by="ticker",
                               auto_adjust=True, progress=False, threads=True)
        except Exception:
            data = pd.DataFrame()
        for t in batch:
            try:
                df = data[t] if isinstance(data.columns, pd.MultiIndex) else data
                df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
            except Exception:
                continue
            if len(df) >= 20:
                out[t] = _strip_tz(df)
        if progress:
            progress(bi + 1, len(batches))
    return out


class DataStore:
    """Holds all market data in memory and mirrors it to the cache folder."""

    def __init__(self):
        CACHE_DIR.mkdir(exist_ok=True)
        self.universe = pd.DataFrame(columns=["symbol", "name", "sector"])
        self.prices = {}          # symbol -> OHLCV DataFrame
        self.fund = pd.DataFrame()  # indexed by symbol
        self.indices = {}         # display name -> Close series
        self.metrics = pd.DataFrame()
        self.meta = {}
        self.stop_requested = False

    # ---- cache -------------------------------------------------------------
    def load_cache(self):
        try:
            if META_FILE.exists():
                self.meta = json.loads(META_FILE.read_text())
            if UNIVERSE_FILE.exists():
                self.universe = clean_universe(pd.read_csv(UNIVERSE_FILE))
            if PRICES_FILE.exists():
                self.prices = pd.read_pickle(PRICES_FILE)
            if FUND_FILE.exists():
                self.fund = pd.read_csv(FUND_FILE).set_index("symbol")
            if INDICES_FILE.exists():
                self.indices = pd.read_pickle(INDICES_FILE)
        except Exception:
            traceback.print_exc()
        self.build_metrics()

    def _save_meta(self):
        META_FILE.write_text(json.dumps(self.meta, indent=2))

    def age_hours(self, key):
        ts = self.meta.get(key)
        return 1e9 if ts is None else (time.time() - ts) / 3600

    def needs_refresh(self):
        return (self.universe.empty or not self.prices
                or self.age_hours("prices_ts") > PRICES_MAX_AGE_H
                or self.age_hours("fund_ts") > FUND_MAX_AGE_H)

    def last_updated_text(self):
        ts = self.meta.get("prices_ts")
        if not ts:
            return "No data yet"
        return "Prices updated " + datetime.fromtimestamp(ts).strftime("%d %b %Y, %H:%M")

    # ---- download (runs in a background QThread) --------------------------
    def _check_stop(self):
        if self.stop_requested:
            raise Cancelled()

    def refresh(self, progress, force_prices=False, on_prices=None):
        """progress(pct:int, msg:str). on_prices() is called once prices are in."""
        # 1) Nifty 500 list --------------------------------------------------
        progress(1, "Downloading Nifty 500 list from NSE…")
        if self.universe.empty or self.age_hours("universe_ts") > UNIVERSE_MAX_AGE_H:
            try:
                raw = pd.read_csv(NIFTY500_URL, storage_options=HTTP_HEADERS)
                uni = clean_universe(pd.DataFrame({
                    "symbol": raw["Symbol"].astype(str).str.strip(),
                    "name": raw["Company Name"].astype(str).str.strip(),
                    "sector": raw["Industry"].astype(str).str.strip(),
                }))
                uni.to_csv(UNIVERSE_FILE, index=False)
                self.universe = uni
                self.meta["universe_ts"] = time.time()
                self._save_meta()
            except Exception as e:
                if self.universe.empty:
                    raise RuntimeError(f"Could not download the Nifty 500 list from NSE:\n{e}")
        symbols = self.universe["symbol"].tolist()
        self._check_stop()

        # 2) Prices ---------------------------------------------------------
        if force_prices or not self.prices or self.age_hours("prices_ts") > PRICES_MAX_AGE_H:
            def p_cb(done, total):
                self._check_stop()
                progress(5 + int(40 * done / total), f"Downloading prices… batch {done}/{total}")
            got = download_prices([s + ".NS" for s in symbols], progress=p_cb)
            prices = {t[:-3]: df for t, df in got.items()}
            if prices:
                pd.to_pickle(prices, PRICES_FILE)
                self.prices = prices

            # Indices
            progress(46, "Downloading Nifty 50, Sensex, Bank Nifty…")
            idx = download_prices(list(INDICES.values()), period="6mo")
            indices = {name: idx[t]["Close"] for name, t in INDICES.items() if t in idx}
            if indices:
                pd.to_pickle(indices, INDICES_FILE)
                self.indices = indices
            self.meta["prices_ts"] = time.time()
            self._save_meta()
        if on_prices:
            on_prices()
        self._check_stop()

        # 3) Fundamentals ---------------------------------------------------
        stale = self.age_hours("fund_ts") > FUND_MAX_AGE_H
        have = set(self.fund.index) if not self.fund.empty else set()
        todo = symbols if stale else [s for s in symbols if s not in have]
        if todo:
            rows = {}
            done = 0
            with ThreadPoolExecutor(max_workers=FUND_WORKERS) as ex:
                futs = {ex.submit(fetch_fundamentals_one, s): s for s in todo}
                try:
                    for fut in as_completed(futs):
                        done += 1
                        r = fut.result()
                        if r:
                            rows[r["symbol"]] = r
                        if done % 5 == 0 or done == len(todo):
                            progress(50 + int(50 * done / len(todo)),
                                     f"Downloading fundamentals… {done}/{len(todo)}")
                        self._check_stop()
                except Cancelled:
                    for f in futs:
                        f.cancel()
                    raise
            if rows:
                new = pd.DataFrame(rows.values()).set_index("symbol")
                fund = self.fund.copy() if not self.fund.empty else pd.DataFrame()
                if not fund.empty:
                    fund = fund.drop(index=[s for s in new.index if s in fund.index])
                fund = pd.concat([fund, new]) if not fund.empty else new
                fund.reset_index().to_csv(FUND_FILE, index=False)
                self.fund = fund
            if stale or not self.meta.get("fund_ts"):
                self.meta["fund_ts"] = time.time()
                self._save_meta()
        progress(100, "Done")

    # ---- single stock (for symbols missing from the bulk download) -------
    def fetch_single(self, symbol):
        got = download_prices([symbol + ".NS"])
        if symbol + ".NS" in got:
            self.prices = {**self.prices, symbol: got[symbol + ".NS"]}
        f = fetch_fundamentals_one(symbol)
        if f:
            new = pd.DataFrame([f]).set_index("symbol")
            fund = self.fund.drop(index=[symbol], errors="ignore") if not self.fund.empty else self.fund
            self.fund = pd.concat([fund, new]) if not fund.empty else new

    # ---- derived table used by every tab ----------------------------------
    def build_metrics(self):
        rows = []
        uni = self.universe.set_index("symbol") if not self.universe.empty else pd.DataFrame()
        for sym, df in self.prices.items():
            close = df["Close"].dropna()
            if len(close) < 2:
                continue
            row = {"symbol": sym}
            row.update(price_metrics(close))
            if sym in uni.index:
                row["name"] = uni.at[sym, "name"]
                row["sector"] = uni.at[sym, "sector"]
            if not self.fund.empty and sym in self.fund.index:
                for k, v in self.fund.loc[sym].items():
                    if k not in ("fetched",):
                        row[k] = v
            if not row.get("name"):
                row["name"] = row.get("long_name") or sym
            row["sector"] = row.get("sector") or "Unknown"
            row["score"], _, _ = score_stock(row)
            rows.append(row)
        m = pd.DataFrame(rows)
        if not m.empty:
            m = m.set_index("symbol", drop=False)
            for k in FILTERS:
                if k not in m.columns:
                    m[k] = np.nan
        self.metrics = m
        return m

    def row(self, symbol):
        if not self.metrics.empty and symbol in self.metrics.index:
            return self.metrics.loc[symbol].to_dict()
        return None


# =============================================================================
# 3. INDICATORS
# =============================================================================
def rsi(close, period=14):
    """Wilder's RSI."""
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0)


def sma(close, n):
    return close.rolling(n).mean()


def price_metrics(close):
    """Technical numbers for one stock from its close series."""
    last = float(close.iloc[-1])
    prev = float(close.iloc[-2])
    r = rsi(close)
    one_year_ago = close.index[-1] - pd.Timedelta(days=365)
    past = close[close.index <= one_year_ago]
    ma50 = sma(close, 50).iloc[-1]
    ma200 = sma(close, 200).iloc[-1]
    return {
        "price": last,
        "chg": (last / prev - 1) * 100 if prev else np.nan,
        "rsi": float(r.iloc[-1]) if len(r.dropna()) else np.nan,
        "ret_1y": (last / float(past.iloc[-1]) - 1) * 100 if len(past) else np.nan,
        "sma50": float(ma50) if pd.notna(ma50) else np.nan,
        "sma200": float(ma200) if pd.notna(ma200) else np.nan,
        "date": close.index[-1],
    }


# =============================================================================
# 4. SCORING
# =============================================================================
def _ok(v):
    return v is not None and isinstance(v, (int, float, np.floating)) and math.isfinite(v)


def score_stock(r):
    """Return (score 0-100, strengths[list[str]], red_flags[list[str]]).

    Points:  valuation 20, profitability 20, debt 15, growth 15,
             1-year momentum 15, trend 10, RSI 5.
    """
    g = lambda k: r.get(k) if _ok(r.get(k)) else None
    pe, roe, de, sg = g("pe"), g("roe"), g("de"), g("sales_g")
    dy, ret, rs = g("div_y"), g("ret_1y"), g("rsi")
    price, m50, m200 = g("price"), g("sma50"), g("sma200")
    margin, cr, eps = g("margin"), g("current_ratio"), g("eps")
    pts, good, bad = 0, [], []

    # Valuation (20)
    if pe is None:
        pts += 0 if (eps is not None and eps < 0) else 6
    elif pe < 0:
        pass
    elif pe < 15:
        pts += 20
    elif pe < 25:
        pts += 14
    elif pe < 40:
        pts += 8
    else:
        pts += 2
    if pe is not None and 0 < pe < 15:
        good.append(f"Looks cheap: P/E of {pe:.1f} — you pay ₹{pe:.0f} for every ₹1 of yearly profit.")
    if pe is not None and pe > 60:
        bad.append(f"Very expensive: P/E of {pe:.0f}. A lot of future growth is already priced in.")
    if (pe is not None and pe < 0) or (eps is not None and eps < 0):
        bad.append("The company is currently loss-making (negative earnings).")

    # Profitability (20)
    if roe is not None:
        pts += 20 if roe >= 20 else 15 if roe >= 15 else 9 if roe >= 10 else 4 if roe > 0 else 0
        if roe >= 20:
            good.append(f"Excellent profitability: ROE of {roe:.0f}% — it earns well on shareholders' money.")
        elif roe < 8:
            bad.append(f"Weak return on equity ({roe:.1f}%): the business earns little on shareholders' money.")
    else:
        pts += 8
    if margin is not None and margin >= 20:
        good.append(f"High profit margin: keeps ₹{margin:.0f} as profit from every ₹100 of sales.")

    # Debt (15)  — banks / NBFCs often have no D/E on Yahoo, scored neutral
    if de is not None:
        pts += 15 if de < 0.3 else 10 if de < 1 else 5 if de < 2 else 0
        if de < 0.3:
            good.append(f"Low debt: borrows only ₹{de:.2f} for every ₹1 of shareholder money.")
        elif de > 2:
            bad.append(f"High debt: borrows ₹{de:.1f} for every ₹1 of shareholder money.")
    else:
        pts += 8
    if cr is not None and cr < 1:
        bad.append(f"Current ratio {cr:.2f}: short-term bills exceed short-term assets.")

    # Growth (15)
    if sg is not None:
        pts += 15 if sg >= 20 else 11 if sg >= 10 else 6 if sg >= 5 else 3 if sg > 0 else 0
        if sg >= 15:
            good.append(f"Strong sales growth of {sg:.0f}% year on year.")
        elif sg < 0:
            bad.append(f"Sales are shrinking ({sg:.0f}% year on year).")
    else:
        pts += 6

    # Momentum (15)
    if ret is not None:
        pts += 15 if ret >= 30 else 11 if ret >= 10 else 6 if ret >= 0 else 2
        if ret >= 25:
            good.append(f"Strong momentum: up {ret:.0f}% over the past year.")
        elif ret <= -20:
            bad.append(f"The stock has fallen {abs(ret):.0f}% over the past year.")
    else:
        pts += 6

    # Trend (10)
    if price is not None and m200 is not None:
        if price > m200:
            pts += 5
        else:
            bad.append("Trading below its 200-day average — the long-term trend is down.")
        if m50 is not None and m50 > m200:
            pts += 5
            if price > m200:
                good.append("In a long-term uptrend (price and 50-day average above the 200-day average).")
    else:
        pts += 5

    # RSI (5)
    if rs is not None:
        pts += 5 if 40 <= rs <= 70 else 2 if 30 <= rs <= 80 else 0
        if rs > 75:
            bad.append(f"RSI {rs:.0f}: looks overbought in the short term and could cool off.")
        elif rs < 25:
            bad.append(f"RSI {rs:.0f}: heavily sold off recently.")

    # Dividend (bonus text only)
    if dy is not None and dy >= 2:
        good.append(f"Pays a healthy dividend yield of {dy:.1f}%.")

    return int(max(0, min(100, round(pts)))), good, bad


def score_colour(s):
    if s is None or not _ok(s):
        return C_MUTED
    return C_UP if s >= 65 else "#f5b041" if s >= 45 else C_DOWN


# =============================================================================
# 5. STORAGE (SQLite watchlist + portfolio)
# =============================================================================
class PortfolioDB:
    def __init__(self, path=DB_FILE):
        CACHE_DIR.mkdir(exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS watchlist (
                symbol TEXT PRIMARY KEY, added TEXT);
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
                qty REAL NOT NULL, price REAL NOT NULL, trade_date TEXT NOT NULL);
        """)
        self.conn.commit()

    def watchlist(self):
        return [r[0] for r in self.conn.execute("SELECT symbol FROM watchlist ORDER BY symbol")]

    def add_watch(self, symbol):
        self.conn.execute("INSERT OR IGNORE INTO watchlist VALUES (?, ?)",
                          (symbol, date.today().isoformat()))
        self.conn.commit()

    def remove_watch(self, symbol):
        self.conn.execute("DELETE FROM watchlist WHERE symbol=?", (symbol,))
        self.conn.commit()

    def add_trade(self, symbol, qty, price, trade_date):
        self.conn.execute("INSERT INTO trades (symbol, qty, price, trade_date) VALUES (?,?,?,?)",
                          (symbol, qty, price, trade_date))
        self.conn.commit()

    def delete_trade(self, trade_id):
        self.conn.execute("DELETE FROM trades WHERE id=?", (trade_id,))
        self.conn.commit()

    def trades(self):
        return pd.read_sql_query("SELECT * FROM trades ORDER BY trade_date, id", self.conn)


# =============================================================================
# 6. UI
# =============================================================================
DARK_QSS = f"""
QWidget {{ background: {C_BG}; color: {C_TEXT}; font-size: 10pt; }}
QTabWidget::pane {{ border: 1px solid {C_BORDER}; top: -1px; }}
QTabBar::tab {{ background: {C_PANEL}; color: {C_MUTED}; padding: 8px 20px;
    border: 1px solid {C_BORDER}; border-bottom: none; margin-right: 2px; }}
QTabBar::tab:selected {{ background: #232731; color: white; border-top: 2px solid {C_ACCENT}; }}
QTableWidget {{ background: #171a20; alternate-background-color: #1c1f26;
    gridline-color: {C_BORDER}; border: 1px solid {C_BORDER};
    selection-background-color: #2f4a6d; selection-color: white; }}
QHeaderView::section {{ background: #22262e; color: {C_TEXT}; padding: 5px;
    border: none; border-right: 1px solid {C_BORDER}; border-bottom: 1px solid {C_BORDER}; }}
QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit {{ background: #1f232b;
    border: 1px solid #343a46; border-radius: 4px; padding: 4px 6px; }}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {C_ACCENT}; }}
QComboBox QAbstractItemView {{ background: #1f232b; selection-background-color: #2f4a6d; }}
QPushButton {{ background: #2a303b; border: 1px solid #3a4150; border-radius: 4px;
    padding: 6px 14px; }}
QPushButton:hover {{ background: #343b48; }}
QPushButton:pressed {{ background: #232731; }}
QPushButton#primary {{ background: #2d5fa8; border-color: #3b70bd; color: white; }}
QPushButton#primary:hover {{ background: #3670c2; }}
QGroupBox {{ border: 1px solid {C_BORDER}; border-radius: 6px; margin-top: 14px;
    padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {C_ACCENT}; }}
QProgressBar {{ background: #1f232b; border: 1px solid #343a46; border-radius: 4px;
    text-align: center; height: 16px; }}
QProgressBar::chunk {{ background: {C_ACCENT}; border-radius: 3px; }}
QStatusBar {{ background: {C_PANEL}; border-top: 1px solid {C_BORDER}; }}
QFrame#card {{ background: {C_PANEL}; border: 1px solid {C_BORDER}; border-radius: 8px; }}
QScrollArea {{ border: none; }}
QSplitter::handle {{ background: {C_BORDER}; }}
"""


def apply_dark_theme(app):
    app.setStyle("Fusion")
    pal = QPalette()
    for role, col in [
        (QPalette.ColorRole.Window, C_BG), (QPalette.ColorRole.WindowText, C_TEXT),
        (QPalette.ColorRole.Base, "#171a20"), (QPalette.ColorRole.AlternateBase, "#1c1f26"),
        (QPalette.ColorRole.Text, C_TEXT), (QPalette.ColorRole.Button, "#2a303b"),
        (QPalette.ColorRole.ButtonText, C_TEXT), (QPalette.ColorRole.Highlight, "#2f4a6d"),
        (QPalette.ColorRole.HighlightedText, "#ffffff"), (QPalette.ColorRole.ToolTipBase, C_PANEL),
        (QPalette.ColorRole.ToolTipText, C_TEXT), (QPalette.ColorRole.PlaceholderText, C_MUTED),
    ]:
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(DARK_QSS)
    pg.setConfigOptions(background=C_BG, foreground=C_MUTED, antialias=True)


# ---- small helpers ----------------------------------------------------------
def fmt(v, f="{:,.2f}", dash="—"):
    return f.format(v) if _ok(v) else dash


class NumItem(QTableWidgetItem):
    """Table cell that sorts numerically and right-aligns."""

    def __init__(self, value, f="{:,.2f}", coloured=False):
        valid = _ok(value)
        super().__init__(f.format(value) if valid else "—")
        self.sort_value = float(value) if valid else -math.inf
        self.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if coloured and valid and value != 0:
            self.setForeground(QColor(C_UP if value > 0 else C_DOWN))

    def __lt__(self, other):
        if isinstance(other, NumItem):
            return self.sort_value < other.sort_value
        return super().__lt__(other)


def make_table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setAlternatingRowColors(True)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(26)
    t.horizontalHeader().setHighlightSections(False)
    t.setShowGrid(False)
    return t


def fill_table(table, df, cols, sort_key=None, descending=True):
    """Fill a QTableWidget from a DataFrame using SCREEN_COLS-style specs.

    Re-enabling sorting makes Qt re-sort by the current header, so we always
    sort explicitly afterwards (by sort_key, or column 0)."""
    table.setSortingEnabled(False)
    table.setRowCount(len(df))
    for r, (_, row) in enumerate(df.iterrows()):
        for c, (key, _, f) in enumerate(cols):
            v = row.get(key)
            if key == "score" and _ok(v):
                it = NumItem(v, f)
                it.setForeground(QColor(score_colour(v)))
            elif f is None:
                it = QTableWidgetItem("" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v))
            else:
                it = NumItem(v, f, coloured=key in COLOURED_COLS)
            table.setItem(r, c, it)
    table.setSortingEnabled(True)
    keys = [k for k, _, _ in cols]
    if sort_key in keys:
        order = Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder
        table.sortItems(keys.index(sort_key), order)


def symbol_at(table, row):
    it = table.item(row, 0)
    return it.text() if it else None


# ---- background workers -----------------------------------------------------
class DataWorker(QThread):
    progress = pyqtSignal(int, str)
    prices_ready = pyqtSignal()
    done = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, store, force_prices=False):
        super().__init__()
        self.store = store
        self.force_prices = force_prices

    def run(self):
        self.store.stop_requested = False
        try:
            self.store.refresh(lambda p, m: self.progress.emit(p, m),
                               force_prices=self.force_prices,
                               on_prices=self.prices_ready.emit)
            self.done.emit()
        except Cancelled:
            pass
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(str(e))


class SingleStockWorker(QThread):
    done = pyqtSignal(str)

    def __init__(self, store, symbol):
        super().__init__()
        self.store, self.symbol = store, symbol

    def run(self):
        try:
            self.store.fetch_single(self.symbol)
        except Exception:
            traceback.print_exc()
        self.done.emit(self.symbol)


# ---- chart pieces -----------------------------------------------------------
class CandlestickItem(pg.GraphicsObject):
    """Candles drawn at x = 0..n-1 (trading-day index, no weekend gaps)."""

    def __init__(self, o, h, l, c):
        super().__init__()
        self.picture = QPicture()
        p = QPainter(self.picture)
        w = 0.35
        up_pen, dn_pen = pg.mkPen(C_UP), pg.mkPen(C_DOWN)
        up_br, dn_br = pg.mkBrush(C_UP), pg.mkBrush(C_DOWN)
        for i in range(len(c)):
            up = c[i] >= o[i]
            p.setPen(up_pen if up else dn_pen)
            p.drawLine(QPointF(i, l[i]), QPointF(i, h[i]))
            p.setBrush(up_br if up else dn_br)
            p.drawRect(QRectF(i - w, o[i], 2 * w, c[i] - o[i]))
        p.end()
        self._rect = QRectF(-1, float(np.nanmin(l)), len(c) + 1,
                            float(np.nanmax(h) - np.nanmin(l)))

    def paint(self, p, *args):
        p.drawPicture(0, 0, self.picture)

    def boundingRect(self):
        return self._rect


class DateAxis(pg.AxisItem):
    """X axis that maps trading-day index -> date label."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.dates = []

    def tickStrings(self, values, scale, spacing):
        out = []
        for v in values:
            i = int(round(v))
            out.append(self.dates[i].strftime("%d %b %y") if 0 <= i < len(self.dates) else "")
        return out


# ---- Tab 1: Dashboard -------------------------------------------------------
class IndexCard(QFrame):
    def __init__(self, name):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        self.name = QLabel(name)
        self.name.setStyleSheet(f"color:{C_MUTED}; font-size:10pt; background:transparent;")
        self.value = QLabel("—")
        self.value.setStyleSheet("font-size:20pt; font-weight:600; background:transparent;")
        self.change = QLabel("")
        self.change.setStyleSheet("background:transparent;")
        self.spark = pg.PlotWidget()
        self.spark.setFixedHeight(60)
        self.spark.hideAxis("left")
        self.spark.hideAxis("bottom")
        self.spark.setMouseEnabled(False, False)
        self.spark.setMenuEnabled(False)
        self.spark.setBackground(C_PANEL)
        for w in (self.name, self.value, self.change, self.spark):
            lay.addWidget(w)

    def set_series(self, s):
        s = s.dropna()
        if len(s) < 2:
            return
        last, prev = float(s.iloc[-1]), float(s.iloc[-2])
        ch = last - prev
        pct = ch / prev * 100
        col = C_UP if ch >= 0 else C_DOWN
        self.value.setText(f"{last:,.2f}")
        arrow = "▲" if ch >= 0 else "▼"
        self.change.setText(f"<span style='color:{col}; font-size:12pt'>{arrow} {ch:+,.2f} "
                            f"({pct:+.2f}%)</span>  <span style='color:{C_MUTED}'>"
                            f"{s.index[-1].strftime('%d %b %Y')}</span>")
        self.spark.clear()
        tail = s.iloc[-90:]
        self.spark.plot(np.arange(len(tail)), tail.values, pen=pg.mkPen(col, width=2))


class DashboardTab(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        cards = QHBoxLayout()
        self.cards = {}
        for name in INDICES:
            card = IndexCard(name)
            self.cards[name] = card
            cards.addWidget(card)
        lay.addLayout(cards)

        self.asof = QLabel("")
        self.asof.setStyleSheet(f"color:{C_MUTED};")
        lay.addWidget(self.asof)

        cols = [("symbol", "Symbol", None), ("name", "Company", None),
                ("price", "Price ₹", "{:,.2f}"), ("chg", "Change %", "{:+.2f}"),
                ("score", "Score", "{:.0f}")]
        self.cols = cols
        tables = QHBoxLayout()
        self.gainers = make_table([c[1] for c in cols])
        self.losers = make_table([c[1] for c in cols])
        for title, t in (("Top 10 gainers (Nifty 500)", self.gainers),
                         ("Top 10 losers (Nifty 500)", self.losers)):
            box = QGroupBox(title)
            bl = QVBoxLayout(box)
            t.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            t.cellDoubleClicked.connect(lambda r, c, t=t: self.main.open_stock(symbol_at(t, r)))
            bl.addWidget(t)
            tables.addWidget(box)
        lay.addLayout(tables, 1)
        hint = QLabel("Tip: double-click any stock to open its chart.")
        hint.setStyleSheet(f"color:{C_MUTED};")
        lay.addWidget(hint)

    def refresh(self):
        store = self.main.store
        for name, card in self.cards.items():
            if name in store.indices:
                card.set_series(store.indices[name])
        m = store.metrics
        if m.empty:
            self.asof.setText(
                f"<span style='color:{C_ACCENT}; font-size:12pt'>First launch: downloading prices "
                "for 500 stocks. This takes about 5 minutes and happens only once — progress is "
                "shown at the bottom of the window.</span>")
            return
        self.asof.setStyleSheet(f"color:{C_MUTED};")
        latest = m["date"].max()
        today = m[m["date"] == latest]   # only stocks that traded on the latest day
        self.asof.setText(f"Gainers & losers for {pd.Timestamp(latest).strftime('%d %b %Y')} "
                          f"· {len(today)} stocks · {store.last_updated_text()}")
        fill_table(self.gainers, today.nlargest(10, "chg"), self.cols, "chg", True)
        fill_table(self.losers, today.nsmallest(10, "chg"), self.cols, "chg", False)


# ---- Tab 2: Screener --------------------------------------------------------
class ScreenerTab(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.result = pd.DataFrame()
        lay = QHBoxLayout(self)

        # Left: filters
        left = QWidget()
        left.setFixedWidth(330)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)

        pbox = QGroupBox("Presets")
        pl = QGridLayout(pbox)
        for i, name in enumerate(PRESETS):
            b = QPushButton(name)
            b.setToolTip(self._preset_tip(name))
            b.clicked.connect(lambda _, n=name: self.apply_preset(n))
            pl.addWidget(b, i // 2, i % 2)
        ll.addWidget(pbox)

        fbox = QGroupBox("Filters (leave blank = any)")
        grid = QGridLayout(fbox)
        grid.addWidget(QLabel("Sector"), 0, 0)
        self.sector = QComboBox()
        self.sector.addItem("All sectors")
        grid.addWidget(self.sector, 0, 1, 1, 2)
        hdr_min, hdr_max = QLabel("Min"), QLabel("Max")
        for h in (hdr_min, hdr_max):
            h.setStyleSheet(f"color:{C_MUTED};")
        grid.addWidget(hdr_min, 1, 1)
        grid.addWidget(hdr_max, 1, 2)
        self.inputs = {}
        for r, (key, (label, tip)) in enumerate(FILTERS.items(), start=2):
            lab = QLabel(label)
            lab.setToolTip(tip)
            lo, hi = QLineEdit(), QLineEdit()
            for e in (lo, hi):
                e.setPlaceholderText("any")
                e.setToolTip(tip)
                e.returnPressed.connect(self.run_screen)
            grid.addWidget(lab, r, 0)
            grid.addWidget(lo, r, 1)
            grid.addWidget(hi, r, 2)
            self.inputs[key] = (lo, hi)
        ll.addWidget(fbox)

        run = QPushButton("Run screen")
        run.setObjectName("primary")
        run.clicked.connect(self.run_screen)
        clear = QPushButton("Clear filters")
        clear.clicked.connect(self.clear_filters)
        export = QPushButton("Export CSV…")
        export.clicked.connect(self.export_csv)
        ll.addWidget(run)
        row = QHBoxLayout()
        row.addWidget(clear)
        row.addWidget(export)
        ll.addLayout(row)
        ll.addStretch(1)
        lay.addWidget(left)

        # Right: results
        right = QVBoxLayout()
        self.count = QLabel("")
        self.count.setStyleSheet(f"color:{C_MUTED};")
        right.addWidget(self.count)
        self.table = make_table([c[1] for c in SCREEN_COLS])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(2, 150)
        self.table.cellDoubleClicked.connect(lambda r, c: self.main.open_stock(symbol_at(self.table, r)))
        right.addWidget(self.table, 1)
        lay.addLayout(right, 1)

    @staticmethod
    def _preset_tip(name):
        parts = []
        for k, (lo, hi) in PRESETS[name].items():
            lab = FILTERS[k][0]
            if lo is not None and hi is not None:
                parts.append(f"{lab} {lo}–{hi}")
            elif lo is not None:
                parts.append(f"{lab} ≥ {lo}")
            else:
                parts.append(f"{lab} ≤ {hi}")
        return ", ".join(parts)

    def refresh(self):
        m = self.main.store.metrics
        cur = self.sector.currentText()
        self.sector.blockSignals(True)
        self.sector.clear()
        self.sector.addItem("All sectors")
        if not m.empty:
            self.sector.addItems(sorted(m["sector"].dropna().unique()))
        i = self.sector.findText(cur)
        self.sector.setCurrentIndex(max(0, i))
        self.sector.blockSignals(False)
        self.run_screen()

    def clear_filters(self):
        for lo, hi in self.inputs.values():
            lo.clear()
            hi.clear()
        self.sector.setCurrentIndex(0)
        self.run_screen()

    def apply_preset(self, name):
        for lo, hi in self.inputs.values():
            lo.clear()
            hi.clear()
        for k, (mn, mx) in PRESETS[name].items():
            lo, hi = self.inputs[k]
            lo.setText("" if mn is None else str(mn))
            hi.setText("" if mx is None else str(mx))
        self.run_screen()
        self.count.setText(f"Preset “{name}”: " + self.count.text())

    @staticmethod
    def _parse(text):
        t = text.strip().replace(",", "")
        if not t:
            return None
        try:
            return float(t)
        except ValueError:
            return None

    def run_screen(self):
        m = self.main.store.metrics
        if m.empty:
            self.table.setRowCount(0)
            self.count.setText("No data yet — waiting for download…")
            return
        df = m
        if self.sector.currentIndex() > 0:
            df = df[df["sector"] == self.sector.currentText()]
        active = 0
        for key, (lo_e, hi_e) in self.inputs.items():
            lo, hi = self._parse(lo_e.text()), self._parse(hi_e.text())
            if lo is not None:
                df = df[df[key] >= lo]
                active += 1
            if hi is not None:
                df = df[df[key] <= hi]
                active += 1
        df = df.sort_values("score", ascending=False)
        self.result = df
        fill_table(self.table, df, SCREEN_COLS, "score", True)
        self.count.setText(f"{len(df)} of {len(m)} stocks match · {active} filter(s) · "
                           "click a header to sort · double-click to open")

    def export_csv(self):
        if self.result.empty:
            QMessageBox.information(self, "Export", "Nothing to export.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export results", str(BASE_DIR / f"screener_{date.today():%Y%m%d}.csv"),
            "CSV files (*.csv)")
        if path:
            keys = [k for k, _, _ in SCREEN_COLS]
            out = self.result[keys].rename(columns={k: h for k, h, _ in SCREEN_COLS})
            out.to_csv(path, index=False)
            self.main.statusBar().showMessage(f"Exported {len(out)} rows to {path}", 5000)


# ---- Tab 3: Stock -----------------------------------------------------------
class StockTab(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.symbol = None
        self.df = None
        self.worker = None
        lay = QVBoxLayout(self)

        # Top bar
        top = QHBoxLayout()
        self.picker = QComboBox()
        self.picker.setEditable(True)
        self.picker.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.picker.setMinimumWidth(380)
        self.picker.lineEdit().setPlaceholderText("Type a symbol or company name…")
        comp = self.picker.completer()
        comp.setFilterMode(Qt.MatchFlag.MatchContains)
        comp.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.picker.activated.connect(lambda _: self._go())
        self.picker.lineEdit().returnPressed.connect(self._go)
        go = QPushButton("Open")
        go.setObjectName("primary")
        go.clicked.connect(self._go)
        self.watch_btn = QPushButton("☆ Add to watchlist")
        self.watch_btn.clicked.connect(self._toggle_watch)
        trade_btn = QPushButton("+ Add buy trade")
        trade_btn.clicked.connect(lambda: self.main.portfolio_tab.add_trade(self.symbol))
        for w in (self.picker, go, self.watch_btn, trade_btn):
            top.addWidget(w)
        top.addStretch(1)
        lay.addLayout(top)

        split = QSplitter(Qt.Orientation.Horizontal)

        # Chart area
        chart_w = QWidget()
        cl = QVBoxLayout(chart_w)
        cl.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel("Select a stock")
        self.title.setStyleSheet("font-size:15pt; font-weight:600;")
        self.hover = QLabel("")
        self.hover.setStyleSheet(f"color:{C_MUTED}; font-family:Consolas, monospace;")
        cl.addWidget(self.title)
        cl.addWidget(self.hover)
        self.glw = pg.GraphicsLayoutWidget()
        self.axis = DateAxis(orientation="bottom")
        self.axis_rsi = DateAxis(orientation="bottom")
        self.price_plot = self.glw.addPlot(row=0, col=0, axisItems={"bottom": self.axis})
        self.rsi_plot = self.glw.addPlot(row=1, col=0, axisItems={"bottom": self.axis_rsi})
        self.glw.ci.layout.setRowStretchFactor(0, 3)
        self.glw.ci.layout.setRowStretchFactor(1, 1)
        self.price_plot.showGrid(x=True, y=True, alpha=0.12)
        self.rsi_plot.showGrid(x=True, y=True, alpha=0.12)
        self.price_plot.setMouseEnabled(x=True, y=False)
        self.rsi_plot.setMouseEnabled(x=True, y=False)
        self.rsi_plot.setXLink(self.price_plot)
        self.rsi_plot.setYRange(0, 100, padding=0)
        self.rsi_plot.setLabel("left", "RSI 14")
        self.price_plot.hideAxis("bottom")
        self.price_plot.getAxis("left").setWidth(60)
        self.rsi_plot.getAxis("left").setWidth(60)
        self.legend = self.price_plot.addLegend(offset=(10, 10), brush=pg.mkBrush(20, 22, 27, 210),
                                                pen=pg.mkPen(C_BORDER))
        self.price_plot.getViewBox().sigXRangeChanged.connect(self._fit_y)
        self.price_plot.scene().sigMouseMoved.connect(self._mouse_moved)
        cl.addWidget(self.glw, 1)
        split.addWidget(chart_w)

        # Info panel
        info = QWidget()
        il = QVBoxLayout(info)
        il.setContentsMargins(6, 0, 0, 0)
        self.score_lbl = QLabel("—")
        self.score_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.score_lbl.setStyleSheet("font-size:30pt; font-weight:700;")
        self.score_txt = QLabel("Score out of 100")
        self.score_txt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.score_txt.setStyleSheet(f"color:{C_MUTED};")
        sbox = QGroupBox("Overall score")
        sl = QVBoxLayout(sbox)
        sl.addWidget(self.score_lbl)
        sl.addWidget(self.score_txt)
        il.addWidget(sbox)

        fbox = QGroupBox("Key fundamentals")
        self.form = QFormLayout(fbox)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.fields = {}
        for key, label in [
            ("price", "Price ₹"), ("chg", "Day change"), ("mcap_cr", "Market cap ₹Cr"),
            ("pe", "P/E"), ("fwd_pe", "Forward P/E"), ("pb", "Price / book"),
            ("eps", "EPS ₹"), ("roe", "ROE"), ("margin", "Profit margin"),
            ("de", "Debt / equity"), ("current_ratio", "Current ratio"),
            ("sales_g", "Sales growth (YoY)"), ("earn_g", "Earnings growth (YoY)"),
            ("div_y", "Dividend yield"), ("beta", "Beta"), ("rsi", "RSI (14)"),
            ("ret_1y", "1-year return"), ("range", "52-week range"),
        ]:
            v = QLabel("—")
            v.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.form.addRow(QLabel(label), v)
            self.fields[key] = v
        il.addWidget(fbox)

        gbox = QGroupBox("Strengths")
        gl = QVBoxLayout(gbox)
        self.good_lbl = QLabel("")
        self.good_lbl.setWordWrap(True)
        gl.addWidget(self.good_lbl)
        il.addWidget(gbox)
        bbox = QGroupBox("Red flags")
        bl = QVBoxLayout(bbox)
        self.bad_lbl = QLabel("")
        self.bad_lbl.setWordWrap(True)
        bl.addWidget(self.bad_lbl)
        il.addWidget(bbox)
        il.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(info)
        scroll.setMinimumWidth(340)
        split.addWidget(scroll)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)

    # -- picker -------------------------------------------------------------
    def refresh_picker(self):
        m = self.main.store.metrics
        cur = self.picker.currentText()
        self.picker.blockSignals(True)
        self.picker.clear()
        if not m.empty:
            for sym, name in sorted(zip(m["symbol"], m["name"])):
                self.picker.addItem(f"{sym}  ·  {name}")
        self.picker.setEditText(cur)
        self.picker.blockSignals(False)

    def _go(self):
        text = self.picker.currentText().strip()
        if text:
            self.load(text.split("·")[0].strip().upper().replace(".NS", ""))

    def _toggle_watch(self):
        if not self.symbol:
            return
        db = self.main.db
        if self.symbol in db.watchlist():
            db.remove_watch(self.symbol)
        else:
            db.add_watch(self.symbol)
        self._update_watch_btn()
        self.main.portfolio_tab.refresh()

    def _update_watch_btn(self):
        on = self.symbol in self.main.db.watchlist() if self.symbol else False
        self.watch_btn.setText("★ In watchlist (remove)" if on else "☆ Add to watchlist")

    # -- loading ------------------------------------------------------------
    def load(self, symbol):
        store = self.main.store
        if symbol not in store.prices:
            if self.worker and self.worker.isRunning():
                return
            self.title.setText(f"{symbol} — downloading…")
            self.worker = SingleStockWorker(store, symbol)
            self.worker.done.connect(self._single_done)
            self.worker.start()
            return
        self.show_stock(symbol)

    def _single_done(self, symbol):
        store = self.main.store
        if symbol in store.prices:
            store.build_metrics()
            self.show_stock(symbol)
        else:
            self.title.setText(f"{symbol} — no data found on Yahoo Finance")

    def show_stock(self, symbol):
        store = self.main.store
        self.symbol = symbol
        df = store.prices[symbol].dropna(subset=["Open", "High", "Low", "Close"])
        self.df = df
        row = store.row(symbol) or {"symbol": symbol, **price_metrics(df["Close"])}
        name = row.get("name") or symbol
        self.title.setText(f"{name}  <span style='color:{C_MUTED}; font-size:11pt'>"
                           f"NSE: {symbol} · {row.get('sector', '')}</span>")
        self.picker.setEditText(f"{symbol}  ·  {name}")
        self._update_watch_btn()
        self._draw_chart(df)
        self._fill_info(row)

    def _draw_chart(self, df):
        n = len(df)
        x = np.arange(n)
        o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
        self._low, self._high = l, h
        self.axis.dates = self.axis_rsi.dates = list(df.index)
        self.price_plot.clear()
        self.rsi_plot.clear()
        self.legend.clear()
        self.price_plot.addItem(CandlestickItem(o, h, l, c))
        close = df["Close"]
        for period, col in ((50, C_MA50), (200, C_MA200)):
            ma = sma(close, period).to_numpy(float)
            ok = ~np.isnan(ma)
            if ok.any():
                self.price_plot.plot(x[ok], ma[ok], pen=pg.mkPen(col, width=1.6), name=f"{period}-day MA")
        r = rsi(close).to_numpy(float)
        ok = ~np.isnan(r)
        self.rsi_plot.plot(x[ok], r[ok], pen=pg.mkPen(C_ACCENT, width=1.4))
        for lvl, col in ((70, C_DOWN), (30, C_UP)):
            self.rsi_plot.addItem(pg.InfiniteLine(lvl, angle=0, pen=pg.mkPen(col, style=Qt.PenStyle.DashLine)))
        self.vline = pg.InfiniteLine(angle=90, pen=pg.mkPen("#555b66"))
        self.price_plot.addItem(self.vline, ignoreBounds=True)
        start = max(0, n - 250)                       # show the last ~1 year
        self.price_plot.setXRange(start, n + 2, padding=0)
        self._fit_y()

    def _fit_y(self, *args):
        if self.df is None or not len(self._low):
            return
        x0, x1 = self.price_plot.getViewBox().viewRange()[0]
        i0, i1 = max(0, int(x0)), min(len(self._low) - 1, int(x1) + 1)
        if i1 <= i0:
            return
        lo, hi = np.nanmin(self._low[i0:i1 + 1]), np.nanmax(self._high[i0:i1 + 1])
        pad = (hi - lo) * 0.06 or 1
        self.price_plot.setYRange(lo - pad, hi + pad, padding=0)

    def _mouse_moved(self, pos):
        if self.df is None or not self.price_plot.sceneBoundingRect().contains(pos):
            return
        x = self.price_plot.getViewBox().mapSceneToView(pos).x()
        i = int(round(x))
        if 0 <= i < len(self.df):
            r = self.df.iloc[i]
            self.vline.setPos(i)
            chg = ""
            if i > 0:
                p = self.df["Close"].iloc[i - 1]
                chg = f"  {(r['Close'] / p - 1) * 100:+.2f}%"
            self.hover.setText(f"{self.df.index[i]:%d %b %Y}   O {r['Open']:,.2f}   H {r['High']:,.2f}"
                               f"   L {r['Low']:,.2f}   C {r['Close']:,.2f}{chg}"
                               f"   Vol {r['Volume']:,.0f}")

    def _fill_info(self, row):
        score, good, bad = score_stock(row)
        col = score_colour(score)
        self.score_lbl.setText(str(score))
        self.score_lbl.setStyleSheet(f"font-size:30pt; font-weight:700; color:{col};")
        verdict = ("Strong" if score >= 65 else "Average" if score >= 45 else "Weak")
        self.score_txt.setText(f"{verdict} · out of 100")
        pct = lambda k: fmt(row.get(k), "{:.1f}%")
        vals = {
            "price": fmt(row.get("price")),
            "chg": fmt(row.get("chg"), "{:+.2f}%"),
            "mcap_cr": fmt(row.get("mcap_cr"), "{:,.0f}"),
            "pe": fmt(row.get("pe"), "{:.1f}"), "fwd_pe": fmt(row.get("fwd_pe"), "{:.1f}"),
            "pb": fmt(row.get("pb"), "{:.2f}"), "eps": fmt(row.get("eps"), "{:.2f}"),
            "roe": pct("roe"), "margin": pct("margin"), "de": fmt(row.get("de"), "{:.2f}"),
            "current_ratio": fmt(row.get("current_ratio"), "{:.2f}"),
            "sales_g": pct("sales_g"), "earn_g": pct("earn_g"),
            "div_y": fmt(row.get("div_y"), "{:.2f}%"), "beta": fmt(row.get("beta"), "{:.2f}"),
            "rsi": fmt(row.get("rsi"), "{:.0f}"), "ret_1y": fmt(row.get("ret_1y"), "{:+.1f}%"),
            "range": (f"{fmt(row.get('low_52w'), '{:,.0f}')} – {fmt(row.get('high_52w'), '{:,.0f}')}"),
        }
        for k, lbl in self.fields.items():
            lbl.setText(vals[k])
            if k in ("chg", "ret_1y") and _ok(row.get(k)):
                lbl.setStyleSheet(f"color:{C_UP if row[k] >= 0 else C_DOWN};")
            else:
                lbl.setStyleSheet("")
        self.good_lbl.setText("<br>".join(f"<span style='color:{C_UP}'>✔</span> {g}" for g in good)
                              or f"<span style='color:{C_MUTED}'>No notable strengths.</span>")
        self.bad_lbl.setText("<br>".join(f"<span style='color:{C_DOWN}'>✖</span> {b}" for b in bad)
                             or f"<span style='color:{C_MUTED}'>No red flags found.</span>")


# ---- Tab 4: Watchlist & Portfolio -------------------------------------------
class TradeDialog(QDialog):
    def __init__(self, parent, store, symbol=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("Add buy trade")
        form = QFormLayout(self)
        self.sym = QComboBox()
        self.sym.setEditable(True)
        self.sym.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.sym.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.sym.addItems(sorted(store.prices.keys()))
        self.qty = QDoubleSpinBox()
        self.qty.setDecimals(0)
        self.qty.setRange(1, 10_000_000)
        self.price = QDoubleSpinBox()
        self.price.setDecimals(2)
        self.price.setRange(0.01, 10_000_000)
        self.price.setPrefix("₹ ")
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd MMM yyyy")
        form.addRow("Symbol", self.sym)
        form.addRow("Quantity", self.qty)
        form.addRow("Buy price", self.price)
        form.addRow("Date", self.date)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        form.addRow(btns)
        self.sym.currentTextChanged.connect(self._prefill)
        if symbol:
            self.sym.setCurrentText(symbol)
        self._prefill(self.sym.currentText())

    def _prefill(self, text):
        s = text.strip().upper()
        if s in self.store.prices:
            self.price.setValue(float(self.store.prices[s]["Close"].iloc[-1]))

    def values(self):
        return (self.sym.currentText().strip().upper().replace(".NS", ""),
                self.qty.value(), self.price.value(),
                self.date.date().toString("yyyy-MM-dd"))


class PortfolioTab(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        split = QSplitter(Qt.Orientation.Vertical)

        # Watchlist
        wbox = QGroupBox("Watchlist")
        wl = QVBoxLayout(wbox)
        self.w_cols = [("symbol", "Symbol", None), ("name", "Company", None),
                       ("price", "Price ₹", "{:,.2f}"), ("chg", "Day %", "{:+.2f}"),
                       ("ret_1y", "1Y %", "{:+.1f}"), ("rsi", "RSI", "{:.0f}"),
                       ("pe", "P/E", "{:.1f}"), ("score", "Score", "{:.0f}")]
        self.wtable = make_table([c[1] for c in self.w_cols])
        self.wtable.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.wtable.cellDoubleClicked.connect(lambda r, c: self.main.open_stock(symbol_at(self.wtable, r)))
        wl.addWidget(self.wtable)
        wrow = QHBoxLayout()
        self.add_sym = QLineEdit()
        self.add_sym.setPlaceholderText("Symbol, e.g. INFY")
        self.add_sym.setMaximumWidth(200)
        self.add_sym.returnPressed.connect(self._add_watch)
        b_add = QPushButton("Add")
        b_add.clicked.connect(self._add_watch)
        b_rm = QPushButton("Remove selected")
        b_rm.clicked.connect(self._remove_watch)
        for w in (self.add_sym, b_add, b_rm):
            wrow.addWidget(w)
        wrow.addStretch(1)
        wl.addLayout(wrow)
        split.addWidget(wbox)

        # Holdings
        hbox = QGroupBox("Portfolio holdings")
        hl = QVBoxLayout(hbox)
        self.summary = QLabel("")
        self.summary.setStyleSheet("font-size:12pt;")
        hl.addWidget(self.summary)
        self.h_headers = ["Symbol", "Qty", "Avg cost ₹", "LTP ₹", "Invested ₹",
                          "Current ₹", "P&L ₹", "P&L %", "Day P&L ₹"]
        self.htable = make_table(self.h_headers)
        self.htable.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.htable.cellDoubleClicked.connect(lambda r, c: self.main.open_stock(symbol_at(self.htable, r)))
        hl.addWidget(self.htable)
        split.addWidget(hbox)

        # Trades
        tbox = QGroupBox("Buy trades")
        tl = QVBoxLayout(tbox)
        self.ttable = make_table(["ID", "Date", "Symbol", "Qty", "Price ₹", "Value ₹"])
        self.ttable.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        tl.addWidget(self.ttable)
        trow = QHBoxLayout()
        b_trade = QPushButton("+ Add buy trade")
        b_trade.setObjectName("primary")
        b_trade.clicked.connect(lambda: self.add_trade())
        b_del = QPushButton("Delete selected trade")
        b_del.clicked.connect(self._delete_trade)
        trow.addWidget(b_trade)
        trow.addWidget(b_del)
        trow.addStretch(1)
        tl.addLayout(trow)
        split.addWidget(tbox)
        lay.addWidget(split)

    # -- watchlist ----------------------------------------------------------
    def _add_watch(self):
        s = self.add_sym.text().strip().upper().replace(".NS", "")
        if s:
            self.main.db.add_watch(s)
            self.add_sym.clear()
            self.refresh()

    def _remove_watch(self):
        rows = {i.row() for i in self.wtable.selectedItems()}
        for r in rows:
            self.main.db.remove_watch(symbol_at(self.wtable, r))
        self.refresh()
        self.main.stock_tab._update_watch_btn()

    # -- trades -------------------------------------------------------------
    def add_trade(self, symbol=None):
        dlg = TradeDialog(self, self.main.store, symbol)
        if dlg.exec():
            sym, qty, price, d = dlg.values()
            if not sym:
                return
            self.main.db.add_trade(sym, qty, price, d)
            self.refresh()
            self.main.tabs.setCurrentWidget(self)

    def _delete_trade(self):
        rows = {i.row() for i in self.ttable.selectedItems()}
        if not rows:
            return
        if QMessageBox.question(self, "Delete trade", f"Delete {len(rows)} trade(s)?") \
                != QMessageBox.StandardButton.Yes:
            return
        for r in rows:
            self.main.db.delete_trade(int(self.ttable.item(r, 0).text()))
        self.refresh()

    # -- refresh ------------------------------------------------------------
    def refresh(self):
        store, db = self.main.store, self.main.db
        m = store.metrics

        # Watchlist
        syms = db.watchlist()
        rows = []
        for s in syms:
            r = store.row(s) or {"symbol": s, "name": "(no data — refresh or check symbol)"}
            rows.append(r)
        if rows:
            fill_table(self.wtable, pd.DataFrame(rows), self.w_cols, "symbol", False)
        else:
            self.wtable.setRowCount(0)

        # Trades
        tr = db.trades()
        self.ttable.setSortingEnabled(False)
        self.ttable.setRowCount(len(tr))
        for i, t in tr.iterrows():
            cells = [NumItem(t["id"], "{:.0f}"), QTableWidgetItem(t["trade_date"]),
                     QTableWidgetItem(t["symbol"]), NumItem(t["qty"], "{:,.0f}"),
                     NumItem(t["price"], "{:,.2f}"), NumItem(t["qty"] * t["price"], "{:,.2f}")]
            for c, it in enumerate(cells):
                self.ttable.setItem(i, c, it)
        self.ttable.setSortingEnabled(True)

        # Holdings
        self.htable.setSortingEnabled(False)
        if tr.empty:
            self.htable.setRowCount(0)
            self.summary.setText("<span style='color:%s'>No trades yet. Add a buy trade to track P&amp;L."
                                 "</span>" % C_MUTED)
            return
        tr["cost"] = tr["qty"] * tr["price"]
        g = tr.groupby("symbol").agg(qty=("qty", "sum"), cost=("cost", "sum")).reset_index()
        self.htable.setRowCount(len(g))
        tot_inv = tot_cur = tot_day = 0.0
        missing = 0
        for i, h in g.iterrows():
            r = store.row(h["symbol"]) or {}
            ltp = r.get("price")
            avg = h["cost"] / h["qty"]
            cur = ltp * h["qty"] if _ok(ltp) else np.nan
            pnl = cur - h["cost"] if _ok(cur) else np.nan
            pnl_pct = pnl / h["cost"] * 100 if _ok(pnl) else np.nan
            day = np.nan
            if _ok(ltp) and _ok(r.get("chg")):
                prev = ltp / (1 + r["chg"] / 100)
                day = (ltp - prev) * h["qty"]
            tot_inv += h["cost"]
            if _ok(cur):
                tot_cur += cur
                tot_day += day if _ok(day) else 0
            else:
                missing += 1
                tot_cur += h["cost"]
            cells = [QTableWidgetItem(h["symbol"]), NumItem(h["qty"], "{:,.0f}"),
                     NumItem(avg, "{:,.2f}"), NumItem(ltp, "{:,.2f}"),
                     NumItem(h["cost"], "{:,.0f}"), NumItem(cur, "{:,.0f}"),
                     NumItem(pnl, "{:+,.0f}", True), NumItem(pnl_pct, "{:+.2f}", True),
                     NumItem(day, "{:+,.0f}", True)]
            for c, it in enumerate(cells):
                self.htable.setItem(i, c, it)
        self.htable.setSortingEnabled(True)
        pnl = tot_cur - tot_inv
        col = C_UP if pnl >= 0 else C_DOWN
        dcol = C_UP if tot_day >= 0 else C_DOWN
        rs = lambda v: f"{'+' if v >= 0 else '-'}₹{abs(v):,.0f}"
        note = f"  <span style='color:{C_MUTED}'>({missing} holding(s) without price, valued at cost)</span>" \
            if missing else ""
        self.summary.setText(
            f"Invested <b>₹{tot_inv:,.0f}</b> &nbsp;·&nbsp; Current <b>₹{tot_cur:,.0f}</b> &nbsp;·&nbsp; "
            f"P&amp;L <b style='color:{col}'>{rs(pnl)} ({pnl / tot_inv * 100:+.2f}%)</b> &nbsp;·&nbsp; "
            f"Today <b style='color:{dcol}'>{rs(tot_day)}</b>{note}")


# ---- Main window ------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1400, 860)
        self.store = DataStore()
        self.db = PortfolioDB()
        self.worker = None

        central = QWidget()
        lay = QVBoxLayout(central)
        header = QHBoxLayout()
        title = QLabel("📈  Indian Stock Screener")
        title.setStyleSheet("font-size:16pt; font-weight:600;")
        self.updated = QLabel("")
        self.updated.setStyleSheet(f"color:{C_MUTED};")
        self.refresh_btn = QPushButton("⟳ Refresh data")
        self.refresh_btn.setToolTip("Download fresh prices and indices. Fundamentals are "
                                    f"refreshed automatically every {FUND_MAX_AGE_H // 24} days.")
        self.refresh_btn.clicked.connect(lambda: self.start_refresh(force=True))
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.updated)
        header.addWidget(self.refresh_btn)
        lay.addLayout(header)

        self.tabs = QTabWidget()
        self.dashboard_tab = DashboardTab(self)
        self.screener_tab = ScreenerTab(self)
        self.stock_tab = StockTab(self)
        self.portfolio_tab = PortfolioTab(self)
        self.tabs.addTab(self.dashboard_tab, "Dashboard")
        self.tabs.addTab(self.screener_tab, "Screener")
        self.tabs.addTab(self.stock_tab, "Stock")
        self.tabs.addTab(self.portfolio_tab, "Watchlist && Portfolio")
        lay.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

        self.progress = QProgressBar()
        self.progress.setMaximumWidth(320)
        self.progress.setRange(0, 100)
        self.progress.hide()
        self.status_msg = QLabel("")
        self.statusBar().addWidget(self.status_msg, 1)
        self.statusBar().addPermanentWidget(self.progress)
        disclaimer = QLabel("Data: Yahoo Finance & NSE · for research only, not investment advice")
        disclaimer.setStyleSheet(f"color:{C_MUTED};")
        self.statusBar().addPermanentWidget(disclaimer)

        # Instant start from cache, then refresh in the background if stale
        self.store.load_cache()
        self.refresh_views()
        if self.store.needs_refresh():
            self.start_refresh(force=False)
        else:
            self.status_msg.setText("Loaded from cache.")

    # -- data refresh -------------------------------------------------------
    def start_refresh(self, force=False):
        if self.worker and self.worker.isRunning():
            return
        self.refresh_btn.setEnabled(False)
        self.progress.setValue(0)
        self.progress.show()
        self.worker = DataWorker(self.store, force_prices=force)
        self.worker.progress.connect(self._on_progress)
        self.worker.prices_ready.connect(self.refresh_views)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_progress(self, pct, msg):
        self.progress.setValue(pct)
        self.status_msg.setText(msg)

    def _on_done(self):
        self.refresh_views()
        self.progress.hide()
        self.refresh_btn.setEnabled(True)
        self.status_msg.setText(f"Data ready · {len(self.store.metrics)} stocks.")

    def _on_failed(self, msg):
        self.progress.hide()
        self.refresh_btn.setEnabled(True)
        self.status_msg.setText("Download failed.")
        QMessageBox.warning(self, "Download failed", msg)

    def refresh_views(self):
        self.store.build_metrics()
        self.updated.setText(self.store.last_updated_text())
        self.dashboard_tab.refresh()
        self.screener_tab.refresh()
        self.stock_tab.refresh_picker()
        self.portfolio_tab.refresh()
        if self.stock_tab.symbol and self.stock_tab.symbol in self.store.prices:
            self.stock_tab.show_stock(self.stock_tab.symbol)
        elif self.stock_tab.symbol is None and not self.store.metrics.empty:
            first = "RELIANCE" if "RELIANCE" in self.store.prices else self.store.metrics.index[0]
            self.stock_tab.show_stock(first)

    def open_stock(self, symbol):
        if symbol:
            self.tabs.setCurrentWidget(self.stock_tab)
            self.stock_tab.load(symbol)

    def closeEvent(self, ev):
        if self.worker and self.worker.isRunning():
            self.store.stop_requested = True
            self.status_msg.setText("Stopping download…")
            self.worker.wait(15000)
        ev.accept()


# =============================================================================
# ENTRY POINT
# =============================================================================
def _excepthook(exc_type, exc, tb):
    """Log unexpected errors and show them, since there may be no console window."""
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}")
    except OSError:
        pass
    if QApplication.instance():
        QMessageBox.critical(None, "Unexpected error",
                             f"{exc}\n\nDetails were saved to:\n{LOG_FILE}")


def main():
    sys.excepthook = _excepthook
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    apply_dark_theme(app)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
