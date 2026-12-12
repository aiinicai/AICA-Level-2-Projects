#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Portfolio Analytics Suite  -  Investment Portfolio Reporting & Analytics System
==============================================================================
Single-file desktop application (CustomTkinter + SQLite + Pandas/NumPy +
Matplotlib + OpenPyXL + ReportLab).

Run          :  python portfolio_app.py
Run tests    :  python portfolio_app.py --test
Sample files :  python portfolio_app.py --make-samples <folder>
Build EXE    :  see README_INSTRUCTIONS.md (PyInstaller)

Sections of this file
  1. Core utilities, constants, benchmark catalogue
  2. SQLite database layer (with audit trail, backup/restore)
  3. Calculation engine (HPR, TWR, XIRR, CAGR, contributions, benchmarks, risk)
  4. Analysis builder + rule-based commentary
  5. Data I/O (templates, import/export, market data providers, sample data)
  6. Report writers (Excel via OpenPyXL, PDF via ReportLab) and chart factory
  7. CustomTkinter GUI
  8. Automated test-suite (unittest) and entry point

Conventions (important for accuracy)
  * A valuation dated t is the closing value AFTER all cash flows dated t.
  * Cash flows are stored as positive magnitudes with a type:
      contribution (+ into investment), withdrawal / distribution (- out of
      investment), fee / transaction_cost (embedded in valuations; added back
      as outflows only when return basis = 'gross').
  * Between valuation dates returns use the Modified Dietz method (day weighted
    flows); sub-period returns are geometrically linked => time-weighted return.
  * Group (asset class / region / portfolio) sub-period return is
    sum(gain_i)/sum(denominator_i)  == sum of (beginning weight x return).
  * Contributions are linked with Carino smoothing so that they reconcile
    exactly to the linked TWR at every level.
"""
from __future__ import annotations

import bisect
import calendar
import csv
import datetime as dt
import io
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import threading
import traceback
import unittest
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

APP_NAME = "Portfolio Analytics Suite"
APP_VERSION = "1.0.0"
D = dt.date
EPS = 1e-12

# --------------------------------------------------------------------------
# 1. CORE UTILITIES
# --------------------------------------------------------------------------


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    p = Path(base) / "PortfolioAnalytics"
    p.mkdir(parents=True, exist_ok=True)
    return p


def parse_date(x: Any) -> Optional[D]:
    """Parse many date representations. Day-first for ambiguous d/m/y."""
    if x is None:
        return None
    try:
        if pd.isna(x):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    if isinstance(x, (int, float, np.integer, np.floating)):
        if 20000 < float(x) < 80000:  # Excel serial
            return (dt.datetime(1899, 12, 30) + dt.timedelta(days=float(x))).date()
        return None
    s = str(x).strip()
    if not s or s.lower() in ("nan", "nat", "none", "null"):
        return None
    s = s[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", s) else s
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d-%b-%Y",
                "%d %b %Y", "%d.%m.%Y", "%b %d, %Y", "%d-%b-%y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_float(x: Any) -> Optional[float]:
    if x is None:
        return None
    if isinstance(x, (int, float, np.integer, np.floating)) and not isinstance(x, bool):
        f = float(x)
        return None if math.isnan(f) or math.isinf(f) else f
    s = str(x).strip().replace(",", "").replace(" ", "")
    if not s or s.lower() in ("nan", "none", "null", "-", "n/a", "na"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        f = float(s)
    except ValueError:
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return -f if neg else f


def month_end(d: D) -> D:
    return D(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def is_month_end(d: D) -> bool:
    return d == month_end(d)


def add_months(d: D, n: int) -> D:
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return D(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def add_years(d: D, n: int) -> D:
    return add_months(d, 12 * n)


def years_back(d: D, n: int) -> D:
    """n years earlier; a month-end stays a month-end (28 Feb 2025 -> 29 Feb 2024)."""
    x = add_years(d, -n)
    return month_end(x) if is_month_end(d) else x


def month_ends_between(first: D, last: D) -> List[D]:
    out, cur = [], month_end(first)
    while cur <= last:
        out.append(cur)
        cur = month_end(add_months(cur, 1).replace(day=1))
    return out


def fmt_pct(x: Optional[float], dp: int = 2) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.{dp}f}%"


def fmt_num(x: Optional[float], dp: int = 0) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:,.{dp}f}"


# ---- reporting periods ----------------------------------------------------
PERIODS = ["MTD", "QTD", "YTD", "FYTD", "1Y", "2Y", "3Y", "5Y", "ITD"]
PERIOD_LABELS = {"MTD": "Month", "QTD": "Quarter", "YTD": "Year to Date",
                 "FYTD": "Financial YTD", "1Y": "1 Year", "2Y": "2 Years",
                 "3Y": "3 Years", "5Y": "5 Years", "ITD": "Since Inception",
                 "CUSTOM": "Custom"}


def period_bounds(name: str, as_of: D, fy_start_month: int = 1, first: Optional[D] = None,
                  custom: Optional[Tuple[D, D]] = None) -> Optional[Tuple[D, D]]:
    """Return (start, end) where start is the opening valuation date."""
    n = name.upper()
    if n == "MTD":
        a = as_of.replace(day=1) - dt.timedelta(days=1)
    elif n == "QTD":
        q0 = 3 * ((as_of.month - 1) // 3) + 1
        a = D(as_of.year, q0, 1) - dt.timedelta(days=1)
    elif n == "YTD":
        a = D(as_of.year - 1, 12, 31)
    elif n == "FYTD":
        y = as_of.year if as_of.month >= fy_start_month else as_of.year - 1
        a = D(y, fy_start_month, 1) - dt.timedelta(days=1)
    elif n in ("1Y", "2Y", "3Y", "5Y"):
        a = years_back(as_of, int(n[0]))
    elif n == "ITD":
        if first is None:
            return None
        a = first
    elif n == "CUSTOM":
        if not custom:
            return None
        return custom
    else:
        return None
    return a, as_of


def shift_back_year(a: D, b: D) -> Tuple[D, D]:
    return years_back(a, 1), years_back(b, 1)


# ---- geography ------------------------------------------------------------
REGIONS = ["North America", "Europe", "Asia Pacific", "GCC", "Asia – Other",
           "Latin America", "Africa", "Other / Global"]

DEFAULT_COUNTRY_REGION: Dict[str, str] = {}
for _r, _cs in {
    "North America": ["United States", "USA", "US", "Canada"],
    "Europe": ["United Kingdom", "UK", "Germany", "France", "Italy", "Spain", "Netherlands",
               "Switzerland", "Sweden", "Norway", "Denmark", "Finland", "Ireland", "Belgium",
               "Austria", "Portugal", "Poland", "Greece", "Luxembourg", "Turkey",
               "Czech Republic", "Hungary", "Europe"],
    "Asia Pacific": ["Japan", "Australia", "New Zealand", "Hong Kong", "Singapore",
                     "South Korea", "Taiwan", "Asia Pacific"],
    "GCC": ["United Arab Emirates", "UAE", "Saudi Arabia", "Qatar", "Kuwait", "Bahrain", "Oman", "GCC"],
    "Asia – Other": ["India", "China", "Indonesia", "Malaysia", "Thailand", "Vietnam",
                          "Philippines", "Pakistan", "Bangladesh", "Sri Lanka"],
    "Latin America": ["Brazil", "Mexico", "Argentina", "Chile", "Colombia", "Peru", "Latin America"],
    "Africa": ["South Africa", "Egypt", "Nigeria", "Kenya", "Morocco", "Ghana", "Africa"],
    "Other / Global": ["Global", "International", "World", "Multi-Country", "Other"],
}.items():
    for _c in _cs:
        DEFAULT_COUNTRY_REGION[_c] = _r

DEFAULT_ASSET_CLASSES = [
    "Gold & Precious Metals", "Listed Equities", "Unlisted Equities / Private Equity",
    "Real Estate", "Bonds & Fixed Income", "Mutual Funds & ETFs",
    "Hedge Funds & Private Credit", "Cash & Other Investments"]

CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD", "INR", "AED", "SAR",
              "QAR", "KWD", "BHD", "OMR", "CNY", "HKD", "SGD", "KRW", "BRL", "MXN", "ZAR"]
FLOW_TYPES = ["contribution", "withdrawal", "distribution", "fee", "transaction_cost"]

# ---- benchmark catalogue (SUGGESTIONS ONLY - no price data is bundled) -----
# provider "Manual" = no free API; use the benchmark-price import template.
# provider "Yahoo" = symbol usable with the Yahoo Finance fetcher; "(proxy)" in
# the name means an ETF/future is used as a free stand-in for the licensed index.
_B = lambda name, sym, ccy, prov, cat, countries=(), regions=(), note="": dict(  # noqa: E731
    name=name, symbol=sym, currency=ccy, provider=prov, cat=cat,
    countries=[c.lower() for c in countries], regions=list(regions), note=note)

BENCHMARK_CATALOG: List[Dict[str, Any]] = [
    _B("LBMA Gold Price PM (USD)", "LBMA_GOLD_PM", "USD", "Manual", "gold", note="LBMA / ICE Benchmark Administration - import manually"),
    _B("Gold Futures GC=F (proxy)", "GC=F", "USD", "Yahoo", "gold", note="Free proxy for spot gold"),
    _B("S&P 500", "^GSPC", "USD", "Yahoo", "equity", ["united states", "usa", "us"], ["North America"], "Price index"),
    _B("MSCI ACWI (ACWI ETF proxy)", "ACWI", "USD", "Yahoo", "equity", [], ["Other / Global"], "Global equities"),
    _B("MSCI Europe", "MSCI_EUROPE", "EUR", "Manual", "equity", [], ["Europe"], "Licensed index - import manually"),
    _B("STOXX Europe 600", "^STOXX", "EUR", "Yahoo", "equity", [], ["Europe"]),
    _B("FTSE 100", "^FTSE", "GBP", "Yahoo", "equity", ["united kingdom", "uk"], []),
    _B("MSCI AC Asia Pacific", "MSCI_ACAP", "USD", "Manual", "equity", [], ["Asia Pacific"], "Licensed index - import manually"),
    _B("S&P GCC Composite", "SPGCC", "USD", "Manual", "equity", [], ["GCC"], "S&P Dow Jones Indices - import manually"),
    _B("NIFTY 50", "^NSEI", "INR", "Yahoo", "equity", ["india"], ["Asia – Other"], "Quoted in INR"),
    _B("MSCI India", "MSCI_INDIA", "USD", "Manual", "equity", ["india"], [], "Licensed index - import manually"),
    _B("TOPIX", "^TOPX", "JPY", "Yahoo", "equity", ["japan"], [], "If the free feed fails use manual import"),
    _B("Nikkei 225", "^N225", "JPY", "Yahoo", "equity", ["japan"], []),
    _B("Hang Seng", "^HSI", "HKD", "Yahoo", "equity", ["hong kong"], []),
    _B("CSI 300", "000300.SS", "CNY", "Yahoo", "equity", ["china"], []),
    _B("MSCI Emerging Markets (EEM ETF proxy)", "EEM", "USD", "Yahoo", "equity", [], ["Asia – Other", "Latin America", "Africa"]),
    _B("Bovespa", "^BVSP", "BRL", "Yahoo", "equity", ["brazil"], ["Latin America"]),
    _B("Bloomberg US Aggregate Bond Index", "LBUSTRUU", "USD", "Manual", "bond", ["united states", "usa", "us"], ["North America"], "Bloomberg - import manually"),
    _B("US Aggregate Bond (AGG ETF proxy)", "AGG", "USD", "Yahoo", "bond", ["united states", "usa", "us"], ["North America"]),
    _B("Bloomberg Global Aggregate Index", "LEGATRUU", "USD", "Manual", "bond", [], ["Other / Global", "Europe", "Asia Pacific", "GCC", "Asia – Other"], "Bloomberg - import manually"),
    _B("FTSE EPRA Nareit Developed", "EPRA_DEV", "USD", "Manual", "re", [], ["Other / Global", "Europe", "Asia Pacific", "GCC"], "Licensed index - import manually"),
    _B("Global Real Estate (RWO ETF proxy)", "RWO", "USD", "Yahoo", "re", [], ["Other / Global"]),
    _B("US Real Estate (VNQ ETF proxy)", "VNQ", "USD", "Yahoo", "re", ["united states", "usa", "us"], ["North America"]),
    _B("Cambridge Associates Private Equity Index", "CA_PE", "USD", "Manual", "pe", [], [], "Quarterly, lagged - import manually"),
    _B("HFRI Fund Weighted Composite Index", "HFRI_FWC", "USD", "Manual", "hf", [], [], "HFR - import manually"),
    _B("HFRI Macro (Total) Index", "HFRI_MACRO", "USD", "Manual", "hf", [], [], "HFR - import manually"),
    _B("Cliffwater Direct Lending Index", "CDLI", "USD", "Manual", "credit", [], [], "Import manually"),
    _B("ICE BofA US 3M T-Bill Index", "USD_3M_TBILL", "USD", "Manual", "cash", [], [], "Import manually"),
]


def classify_asset(asset_class: str, sub_class: str = "") -> str:
    for text in ((sub_class or ""), (asset_class or "")):
        t = text.lower()
        if not t:
            continue
        if "private equity" in t or "unlisted" in t or "venture" in t:
            return "pe"
        if "hedge" in t:
            return "hf"
        if "private credit" in t or "direct lending" in t:
            return "credit"
        if "gold" in t or "precious" in t or "silver" in t:
            return "gold"
        if "real estate" in t or "reit" in t or "property" in t:
            return "re"
        if "bond" in t or "fixed income" in t or "treasur" in t:
            return "bond"
        if "cash" in t or "money market" in t:
            return "cash"
        if "equit" in t or "stock" in t or "etf" in t or "fund" in t:
            return "equity"
    return "equity"


def suggest_benchmarks(asset_class: str, sub_class: str, country: str, region: str,
                       currency: str, reporting_ccy: str = "USD", limit: int = 4) -> List[Dict[str, Any]]:
    """Rank catalogue benchmarks for an investment (suggestions only)."""
    cat = classify_asset(asset_class, sub_class)
    c = (country or "").strip().lower()
    scored = []
    for i, e in enumerate(BENCHMARK_CATALOG):
        if e["cat"] != cat:
            continue
        s = 0.5 - i * 1e-4
        if c and c in e["countries"]:
            s += 5
        if region and region in e["regions"]:
            s += 3
        if "Other / Global" in e["regions"] and cat in ("equity", "bond", "re"):
            s += 1
        if cat in ("equity", "bond", "re") and (c or region) and s < 1.5 and e["regions"] and region not in e["regions"]:
            s -= 0.4
        scored.append((s, e))
    scored.sort(key=lambda t: -t[0])
    out = []
    for s, e in scored[:limit]:
        d = dict(e)
        hints = []
        if e["currency"] != reporting_ccy:
            hints.append(f"quoted in {e['currency']} (converted to {reporting_ccy} when FX data exists)")
        if currency and e["currency"] != currency:
            hints.append(f"investment currency {currency}")
        d["hint"] = "; ".join(hints)
        d["score"] = round(s, 2)
        out.append(d)
    return out



# --------------------------------------------------------------------------
# 2. DATABASE LAYER
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS benchmarks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE COLLATE NOCASE NOT NULL,
  symbol TEXT, currency TEXT DEFAULT 'USD', provider TEXT DEFAULT 'Manual', notes TEXT, last_fetch TEXT);
CREATE TABLE IF NOT EXISTS asset_classes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE COLLATE NOCASE NOT NULL,
  target_weight REAL, benchmark_id INTEGER REFERENCES benchmarks(id) ON DELETE SET NULL,
  is_custom INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS investments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE COLLATE NOCASE NOT NULL,
  asset_class TEXT NOT NULL, sub_class TEXT, country TEXT, region TEXT, currency TEXT NOT NULL DEFAULT 'USD',
  sector TEXT, inv_date TEXT NOT NULL, initial_value REAL NOT NULL DEFAULT 0,
  benchmark_id INTEGER REFERENCES benchmarks(id) ON DELETE SET NULL,
  valuation_type TEXT DEFAULT 'market' CHECK(valuation_type IN ('market','manual')),
  status TEXT DEFAULT 'active', notes TEXT);
CREATE TABLE IF NOT EXISTS valuations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, investment_id INTEGER NOT NULL REFERENCES investments(id) ON DELETE CASCADE,
  val_date TEXT NOT NULL, value REAL NOT NULL, source TEXT, UNIQUE(investment_id, val_date));
CREATE TABLE IF NOT EXISTS cashflows(
  id INTEGER PRIMARY KEY AUTOINCREMENT, investment_id INTEGER NOT NULL REFERENCES investments(id) ON DELETE CASCADE,
  flow_date TEXT NOT NULL, flow_type TEXT NOT NULL, amount REAL NOT NULL CHECK(amount > 0), notes TEXT);
CREATE TABLE IF NOT EXISTS bench_prices(
  id INTEGER PRIMARY KEY AUTOINCREMENT, benchmark_id INTEGER NOT NULL REFERENCES benchmarks(id) ON DELETE CASCADE,
  price_date TEXT NOT NULL, value REAL NOT NULL, source TEXT, UNIQUE(benchmark_id, price_date));
CREATE TABLE IF NOT EXISTS fx_rates(
  id INTEGER PRIMARY KEY AUTOINCREMENT, currency TEXT NOT NULL, rate_date TEXT NOT NULL,
  usd_per_unit REAL NOT NULL, source TEXT, UNIQUE(currency, rate_date));
CREATE TABLE IF NOT EXISTS country_region(country TEXT PRIMARY KEY COLLATE NOCASE, region TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS region_benchmarks(region TEXT PRIMARY KEY, benchmark_id INTEGER REFERENCES benchmarks(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS commentary(section TEXT PRIMARY KEY, text TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, action TEXT, table_name TEXT, record_id TEXT,
  old_value TEXT, new_value TEXT, note TEXT);
CREATE INDEX IF NOT EXISTS ix_val ON valuations(investment_id, val_date);
CREATE INDEX IF NOT EXISTS ix_cf ON cashflows(investment_id, flow_date);
CREATE INDEX IF NOT EXISTS ix_bp ON bench_prices(benchmark_id, price_date);
"""

DEFAULT_SETTINGS = {
    "reporting_currency": "USD", "fy_start_month": "4", "return_basis": "net",
    "risk_free_rate": "0.02", "theme": "Corporate Blue", "min_months": "12",
    "stale_days_market": "45", "stale_days_manual": "120", "bm_stale_days": "45",
    "drift_tolerance": "0.05", "deviation_threshold": "0.05", "benchmark_fx_adjust": "1",
    "as_of_date": "", "duplicate_policy": "skip", "api_key": "", "api_provider": "Yahoo",
    "concentration_limit": "0.25", "company": "My Investment Office",
}
SETTING_HELP = {
    "reporting_currency": "ISO code of the currency all reports are expressed in",
    "fy_start_month": "Month number (1-12) in which your financial year starts (India: 4)",
    "return_basis": "net = fees/costs are already inside valuations; gross = fees added back",
    "risk_free_rate": "Annual risk-free rate ASSUMPTION used in Sharpe/Sortino/Alpha",
    "theme": "Corporate Blue | Professional Light | Modern Dark",
    "min_months": "Minimum monthly observations before risk metrics are shown",
    "stale_days_market": "Days after which a market-priced valuation is flagged stale",
    "stale_days_manual": "Days after which a manual valuation is flagged stale",
    "bm_stale_days": "Days after which benchmark data is flagged stale",
    "drift_tolerance": "Allocation drift (absolute weight) that triggers rebalancing flag",
    "deviation_threshold": "Return gap vs benchmark treated as 'significant'",
    "benchmark_fx_adjust": "1 = convert benchmark to reporting currency using FX table",
    "as_of_date": "Valuation date (YYYY-MM-DD). Blank = latest valuation in database",
    "duplicate_policy": "skip | overwrite  (used by imports for duplicate rows)",
    "api_key": "Optional key (needed only for Alpha Vantage; Yahoo needs none)",
    "api_provider": "Yahoo | AlphaVantage",
    "concentration_limit": "Single-holding weight above which a concentration flag is raised",
    "company": "Name printed on report cover pages",
}


def validate_record(table: str, r: Dict[str, Any]) -> None:
    """Rules for hand-entered records (the importer applies the same ones). Raises ValueError."""
    def neg(key):
        return r.get(key) is not None and float(r[key]) < 0

    if table == "investments":
        if not re.fullmatch(r"[A-Z]{3}", str(r.get("currency") or "")):
            raise ValueError("Currency must be a 3-letter ISO code, e.g. USD")
        if neg("initial_value"):
            raise ValueError("Initial value cannot be negative")
        if r.get("valuation_type") not in ("market", "manual"):
            raise ValueError("Valuation type must be 'market' or 'manual'")
    elif table == "valuations":
        if neg("value"):
            raise ValueError("Value cannot be negative")
    elif table == "cashflows":
        if r.get("flow_type") not in FLOW_TYPES:
            raise ValueError("Type must be one of: " + ", ".join(FLOW_TYPES))
        if r.get("amount") is None or float(r["amount"]) <= 0:
            raise ValueError("Amount must be positive (the Type gives the direction)")
    elif table == "fx_rates":
        if not re.fullmatch(r"[A-Z]{3}", str(r.get("currency") or "")):
            raise ValueError("Currency must be a 3-letter ISO code")
        if float(r.get("usd_per_unit") or 0) <= 0:
            raise ValueError("USD per unit must be greater than zero")
    elif table == "asset_classes":
        t = r.get("target_weight")
        if t is not None and not 0 <= t <= 1:
            raise ValueError("Target weight must be between 0 and 100%")


class Database:
    """Thin SQLite wrapper with generic audited CRUD."""

    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.init_schema()

    # -- basics -------------------------------------------------------------
    def init_schema(self):
        self.conn.executescript(SCHEMA)
        for k, v in DEFAULT_SETTINGS.items():
            self.conn.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        if self.conn.execute("SELECT COUNT(*) FROM asset_classes").fetchone()[0] == 0:
            for n in DEFAULT_ASSET_CLASSES:
                self.conn.execute("INSERT INTO asset_classes(name,is_custom) VALUES(?,0)", (n,))
        if self.conn.execute("SELECT COUNT(*) FROM country_region").fetchone()[0] == 0:
            self.conn.executemany("INSERT INTO country_region VALUES(?,?)", DEFAULT_COUNTRY_REGION.items())
        self.conn.commit()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def rows(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def df(self, sql: str, params: tuple = ()) -> pd.DataFrame:
        return pd.DataFrame(self.rows(sql, params))

    def scalar(self, sql: str, params: tuple = ()):
        r = self.conn.execute(sql, params).fetchone()
        return None if r is None else r[0]

    def columns(self, table: str) -> List[str]:
        return [r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")]

    # -- settings -----------------------------------------------------------
    def settings(self) -> Dict[str, str]:
        d = dict(DEFAULT_SETTINGS)
        d.update({r["key"]: r["value"] for r in self.rows("SELECT key,value FROM settings")})
        return d

    def get(self, key: str) -> str:
        return self.settings().get(key, "")

    def set(self, key: str, value: Any):
        old = self.scalar("SELECT value FROM settings WHERE key=?", (key,))
        self.conn.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (key, str(value)))
        if str(old) != str(value):
            self.audit("UPDATE", "settings", key, {"value": old}, {"value": str(value)})
        self.conn.commit()

    # -- audit --------------------------------------------------------------
    def audit(self, action, table, rid, old=None, new=None, note=None):
        self.conn.execute(
            "INSERT INTO audit_log(ts,action,table_name,record_id,old_value,new_value,note) VALUES(?,?,?,?,?,?,?)",
            (dt.datetime.now().isoformat(timespec="seconds"), action, table, str(rid),
             json.dumps(old, default=str) if old is not None else None,
             json.dumps(new, default=str) if new is not None else None, note))

    # -- generic audited CRUD ------------------------------------------------
    def insert(self, table: str, data: Dict[str, Any], commit: bool = True) -> int:
        cols = [c for c in self.columns(table) if c in data and c != "id"]
        cur = self.conn.execute(
            f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", [data[c] for c in cols])
        self.audit("INSERT", table, cur.lastrowid, None, {c: data[c] for c in cols})
        if commit:
            self.conn.commit()
        return cur.lastrowid

    def update(self, table: str, rid: int, data: Dict[str, Any], commit: bool = True):
        old = self.rows(f"SELECT * FROM {table} WHERE id=?", (rid,))
        if not old:
            raise KeyError(f"{table} id {rid} not found")
        cols = [c for c in self.columns(table) if c in data and c != "id"]
        if table == "asset_classes" and data.get("name") and data["name"] != old[0]["name"]:
            # investments refer to the class by name, so a rename must carry them along
            self.conn.execute("UPDATE investments SET asset_class=? WHERE asset_class=?", (data["name"], old[0]["name"]))
        self.conn.execute(f"UPDATE {table} SET {','.join(c + '=?' for c in cols)} WHERE id=?",
                          [data[c] for c in cols] + [rid])
        self.audit("UPDATE", table, rid, {c: old[0][c] for c in cols}, {c: data[c] for c in cols})
        if commit:
            self.conn.commit()

    def delete(self, table: str, rid: int, commit: bool = True):
        old = self.rows(f"SELECT * FROM {table} WHERE id=?", (rid,))
        if not old:
            return
        if table == "asset_classes":
            n = self.scalar("SELECT COUNT(*) FROM investments WHERE asset_class=?", (old[0]["name"],))
            if n:
                raise ValueError(f"Asset class '{old[0]['name']}' still holds {n} investment(s)")
        self.conn.execute(f"DELETE FROM {table} WHERE id=?", (rid,))
        self.audit("DELETE", table, rid, old[0], None)
        if commit:
            self.conn.commit()

    # -- domain helpers -----------------------------------------------------
    def asset_class_names(self) -> List[str]:
        return [r["name"] for r in self.rows("SELECT name FROM asset_classes ORDER BY id")]

    def ensure_asset_class(self, name: str) -> bool:
        if self.scalar("SELECT id FROM asset_classes WHERE name=?", (name,)) is None:
            self.insert("asset_classes", {"name": name, "is_custom": 1})
            return True
        return False

    def benchmark_id(self, name: Optional[str]) -> Optional[int]:
        if not name:
            return None
        return self.scalar("SELECT id FROM benchmarks WHERE name=?", (str(name).strip(),))

    def ensure_benchmark(self, entry: Dict[str, Any]) -> int:
        bid = self.benchmark_id(entry["name"])
        if bid is None:
            bid = self.insert("benchmarks", {"name": entry["name"], "symbol": entry.get("symbol"),
                                             "currency": entry.get("currency", "USD"),
                                             "provider": entry.get("provider", "Manual"),
                                             "notes": entry.get("note", "")})
        return bid

    def region_for_country(self, country: Optional[str]) -> Optional[str]:
        if not country:
            return None
        return self.scalar("SELECT region FROM country_region WHERE country=?", (country.strip(),))

    def investment_id(self, name: str) -> Optional[int]:
        return self.scalar("SELECT id FROM investments WHERE name=?", (str(name).strip(),))

    def bulk_series(self, table: str, key_col: str, date_col: str, val_col: str, rows: List[Tuple],
                    overwrite: bool, source: str = "") -> Tuple[int, int, int]:
        """rows: (key, date_iso, value[, source]) -> (inserted, updated, skipped). Single audit entry."""
        ins = upd = skp = 0
        for r in rows:
            key, d, v = r[0], r[1], r[2]
            src = r[3] if len(r) > 3 else source
            ex = self.conn.execute(f"SELECT id FROM {table} WHERE {key_col}=? AND {date_col}=?", (key, d)).fetchone()
            if ex is None:
                self.conn.execute(f"INSERT INTO {table}({key_col},{date_col},{val_col},source) VALUES(?,?,?,?)", (key, d, v, src))
                ins += 1
            elif overwrite:
                self.conn.execute(f"UPDATE {table} SET {val_col}=?, source=? WHERE id=?", (v, src, ex[0]))
                upd += 1
            else:
                skp += 1
        self.audit("BULK", table, "-", None, {"inserted": ins, "updated": upd, "skipped_duplicates": skp}, source)
        self.conn.commit()
        return ins, upd, skp

    # -- backup / restore ---------------------------------------------------
    def backup_to(self, path: str | Path):
        dst = sqlite3.connect(str(path))
        try:
            self.conn.backup(dst)
        finally:
            dst.close()
        self.audit("BACKUP", "database", "-", None, None, str(path))
        self.conn.commit()

    def restore_from(self, path: str | Path):
        src = sqlite3.connect(str(path))
        try:
            ok = src.execute("PRAGMA integrity_check").fetchone()[0]
            tabs = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if ok != "ok" or not {"investments", "valuations", "settings"} <= tabs:
                raise ValueError("File is not a valid Portfolio Analytics database backup")
            src.backup(self.conn)
        finally:
            src.close()
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.init_schema()
        self.audit("RESTORE", "database", "-", None, None, str(path))
        self.conn.commit()

    def clear_portfolio_data(self):
        for t in ("cashflows", "valuations", "investments", "bench_prices", "fx_rates",
                  "region_benchmarks", "commentary"):
            self.conn.execute(f"DELETE FROM {t}")
        self.conn.execute("DELETE FROM benchmarks")
        self.audit("CLEAR", "database", "-", None, None, "portfolio data cleared")
        self.conn.commit()


# --------------------------------------------------------------------------
# 3. CALCULATION ENGINE
# --------------------------------------------------------------------------
def cagr(v0: float, v1: float, years: float) -> Optional[float]:
    if v0 is None or v1 is None or v0 <= 0 or years <= 0 or v1 < 0:
        return None
    return (v1 / v0) ** (1.0 / years) - 1.0


def annualise(total_return: Optional[float], days: int) -> Optional[float]:
    """Annualise a cumulative return; only for periods of at least one year."""
    if total_return is None or days < 365 or total_return <= -1:
        return None
    return (1 + total_return) ** (365.0 / days) - 1


def xirr(flows: List[Tuple[D, float]]) -> Optional[float]:
    """Money-weighted return. Investor sign convention: investments negative,
    proceeds/ending value positive. Actual/365. Robust bisection + Newton polish."""
    flows = [(d, a) for d, a in flows if a is not None and abs(a) > 1e-12]
    if len(flows) < 2 or not (any(a > 0 for _, a in flows) and any(a < 0 for _, a in flows)):
        return None
    d0 = min(d for d, _ in flows)
    t = [((d - d0).days) / 365.0 for d, _ in flows]
    a = [x for _, x in flows]

    def f(r):
        return sum(ai / (1.0 + r) ** ti for ai, ti in zip(a, t))

    lo, hi = -0.999999, 1.0
    flo = f(lo)
    fhi = f(hi)
    n = 0
    while flo * fhi > 0 and hi < 1e7 and n < 60:
        hi *= 2
        fhi = f(hi)
        n += 1
    if flo * fhi > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        fm = f(mid)
        if flo * fm <= 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
        if hi - lo < 1e-14:
            break
    return (lo + hi) / 2


class FXTable:
    """currency -> sorted [(date, usd_per_unit)]. USD is 1.0. Missing => None (never invented)."""

    def __init__(self, rows: Dict[str, List[Tuple[D, float]]]):
        self.rows = {c.upper(): sorted(v) for c, v in rows.items()}
        self.dates = {c: [d for d, _ in v] for c, v in self.rows.items()}

    def usd(self, ccy: str, d: D) -> Optional[float]:
        ccy = ccy.upper()
        if ccy == "USD":
            return 1.0
        if ccy not in self.rows:
            return None
        i = bisect.bisect_right(self.dates[ccy], d) - 1
        return None if i < 0 else self.rows[ccy][i][1]

    def rate(self, frm: str, to: str, d: D) -> Optional[float]:
        if frm.upper() == to.upper():
            return 1.0
        a, b = self.usd(frm, d), self.usd(to, d)
        if a is None or b is None or b == 0:
            return None
        return a / b

    def convert(self, amount: float, frm: str, to: str, d: D) -> Optional[float]:
        r = self.rate(frm, to, d)
        return None if r is None else amount * r

    def last_date(self, ccy: str) -> Optional[D]:
        v = self.dates.get(ccy.upper())
        return v[-1] if v else None


FLOW_SIGN = {"contribution": 1.0, "withdrawal": -1.0, "distribution": -1.0}


class Member:
    """One investment's valuation / cash-flow history (native currency) with
    reporting-currency conversion through fxf(date)."""

    def __init__(self, key, name, start: D, vals: Dict[D, float],
                 flows: List[Tuple[D, float, str]], fxf: Callable[[D], float],
                 vtype: str = "manual"):
        self.key, self.name, self.start, self.fxf, self.vtype = key, name, start, fxf, vtype
        self.vd = sorted(vals)
        self.vv = [vals[d] for d in self.vd]
        fl = sorted((d, c, t) for d, c, t in flows if d > start)
        self.fd = [f[0] for f in fl]
        self.fc = [f[1] for f in fl]
        self.ft = [f[2] for f in fl]
        self.cum = [0.0]
        for c in self.fc:
            self.cum.append(self.cum[-1] + c)

    def _cf(self, d: D) -> float:
        return self.cum[bisect.bisect_right(self.fd, d)]

    def native_at(self, d: D) -> Optional[float]:
        """Last valuation on/before d plus net flows since (no market move assumed)."""
        if d < self.start:
            return None
        i = bisect.bisect_right(self.vd, d) - 1
        return self.vv[i] + self._cf(d) - self._cf(self.vd[i])

    def value_at(self, d: D) -> Optional[float]:
        n = self.native_at(d)
        return None if n is None else n * self.fxf(d)

    def last_valuation_date(self, d: D) -> Optional[D]:
        i = bisect.bisect_right(self.vd, d) - 1
        return self.vd[i] if i >= 0 else None

    def flows_between(self, t0: D, t1: D) -> List[Tuple[D, float, str]]:
        i, j = bisect.bisect_right(self.fd, t0), bisect.bisect_right(self.fd, t1)
        return [(self.fd[k], self.fc[k] * self.fxf(self.fd[k]), self.ft[k]) for k in range(i, j)]

    def initial_rep(self) -> float:
        return self.vv[0] * self.fxf(self.start)

    def localized(self) -> "Member":
        m = Member.__new__(Member)
        m.__dict__.update(self.__dict__)
        m.fxf = lambda d: 1.0
        return m


@dataclass
class SubPeriod:
    t0: D
    t1: D
    gain: Dict[Any, float]
    denom: Dict[Any, float]
    R: float = 0.0
    D: float = 0.0


@dataclass
class GroupResult:
    a: D
    b: D
    valid: bool = True
    reason: str = ""
    days: int = 0
    twr: Optional[float] = None
    hpr: Optional[float] = None
    xirr: Optional[float] = None
    annualised: Optional[float] = None
    v0: float = 0.0
    v1: float = 0.0
    net_flow: float = 0.0
    gain: float = 0.0
    income: float = 0.0           # distributions received (realised cash income)
    unrealised: float = 0.0       # valuation change (gain less distributions)
    contrib: Dict[Any, float] = field(default_factory=dict)
    gains: Dict[Any, float] = field(default_factory=dict)
    start_w: Dict[Any, float] = field(default_factory=dict)
    end_w: Dict[Any, float] = field(default_factory=dict)
    v0_by: Dict[Any, float] = field(default_factory=dict)
    v1_by: Dict[Any, float] = field(default_factory=dict)
    flow_by: Dict[Any, float] = field(default_factory=dict)
    income_by: Dict[Any, float] = field(default_factory=dict)
    subs: List[SubPeriod] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    # benchmark layer
    bm_twr: Optional[float] = None
    bm_coverage: float = 0.0
    bm_contrib: Dict[Any, float] = field(default_factory=dict)
    bm_notes: List[str] = field(default_factory=list)

    @property
    def excess(self) -> Optional[float]:
        return None if self.twr is None or self.bm_twr is None else self.twr - self.bm_twr


def compute_subperiods(members: Dict[Any, Member], a: D, b: D, ab_only: bool = False) -> List[SubPeriod]:
    if ab_only:
        bounds = [a, b]
    else:
        bounds = sorted({a, b} | {d for m in members.values() for d in m.vd if a < d < b})
    subs: List[SubPeriod] = []
    for t0, t1 in zip(bounds, bounds[1:]):
        T = (t1 - t0).days
        gain, den = {}, {}
        for k, m in members.items():
            v1 = m.value_at(t1)
            if v1 is None:
                continue
            v0 = m.value_at(t0)
            cfs = m.flows_between(t0, t1)
            if v0 is None:   # starts inside (t0, t1]: initial value = contribution on start date
                v0 = 0.0
                cfs = [(m.start, m.initial_rep(), "contribution")] + cfs
            g = v1 - v0 - sum(c for _, c, _ in cfs)
            dn = v0 + sum(c * ((t1 - d).days / T) for d, c, _ in cfs)
            gain[k], den[k] = g, dn
        G, Dn = sum(gain.values()), sum(den.values())
        if Dn > 1e-9:
            R = G / Dn
        else:
            R = 0.0
        subs.append(SubPeriod(t0, t1, gain, den, R, Dn))
    return subs


def link_returns(rs: List[float]) -> float:
    p = 1.0
    for r in rs:
        p *= 1 + r
    return p - 1


def carino_weights(rs: List[float], total: float) -> List[float]:
    """k_s / k smoothing factors so that sum(c_s * f_s) == linked total return."""
    def k(r):
        return 1.0 if abs(r) < 1e-10 else math.log1p(r) / r
    if total <= -1 or any(r <= -1 for r in rs):
        return [1.0] * len(rs)
    kt = k(total)
    return [k(r) / kt for r in rs]


def group_calc(members: Dict[Any, Member], a: D, b: D) -> GroupResult:
    res = GroupResult(a=a, b=b, days=(b - a).days)
    if b <= a:
        res.valid, res.reason = False, "Period end must be after period start"
        return res
    if not members:
        res.valid, res.reason = False, "No investments"
        return res
    history = any(m.start <= a for m in members.values())
    if not history:
        # returns are n/a, but values at the period end are still facts and are reported
        res.valid, res.reason = False, "Insufficient history (nothing held at period start)"
    else:
        subs = compute_subperiods(members, a, b)
        res.subs = subs
        rs = [s.R for s in subs]
        res.twr = link_returns(rs)
        f = carino_weights(rs, res.twr)
        for k in members:
            res.contrib[k] = sum((s.gain.get(k, 0.0) / s.D) * fs for s, fs in zip(subs, f) if s.D > 1e-9)
            res.gains[k] = sum(s.gain.get(k, 0.0) for s in subs)
    # values, flows
    income = netflow = 0.0
    xf: List[Tuple[D, float]] = []
    for k, m in members.items():
        v0 = m.value_at(a)
        v1 = m.value_at(b)
        if v0 is not None:
            res.v0_by[k] = v0
            res.v0 += v0
            if v0 > 0:
                xf.append((a, -v0))
        elif m.start <= b:
            xf.append((m.start, -m.initial_rep()))
            netflow += m.initial_rep()
            res.flow_by[k] = res.flow_by.get(k, 0.0) + m.initial_rep()
        if v1 is not None:
            res.v1_by[k] = v1
            res.v1 += v1
        for d, c, t in m.flows_between(a, b):
            netflow += c
            res.flow_by[k] = res.flow_by.get(k, 0.0) + c
            xf.append((d, -c))
            if t == "distribution":
                income += -c
                res.income_by[k] = res.income_by.get(k, 0.0) - c
    xf.append((b, res.v1))
    res.net_flow = netflow
    res.gain = res.v1 - res.v0 - netflow
    res.income = income
    res.unrealised = res.gain - income
    tv0 = sum(res.v0_by.values())
    tv1 = sum(res.v1_by.values())
    res.start_w = {k: v / tv0 for k, v in res.v0_by.items()} if tv0 > 0 else {}
    res.end_w = {k: v / tv1 for k, v in res.v1_by.items()} if tv1 > 0 else {}
    if not history:
        res.net_flow = res.gain = res.income = res.unrealised = None
        res.flow_by, res.income_by, res.start_w = {}, {}, {}
        return res
    res.xirr = xirr(xf)
    res.annualised = annualise(res.twr, res.days)
    ab = compute_subperiods(members, a, b, ab_only=True)
    res.hpr = ab[0].R if ab else None
    return res


# ---- risk analytics (pure functions) --------------------------------------
def max_drawdown(rets: List[float]) -> Tuple[Optional[float], Optional[int], Optional[int]]:
    if not rets:
        return None, None, None
    cum, peak, pk_i, mdd, s, e = 1.0, 1.0, -1, 0.0, None, None
    for i, r in enumerate(rets):
        cum *= 1 + r
        if cum > peak:
            peak, pk_i = cum, i
        dd = cum / peak - 1
        if dd < mdd:
            mdd, s, e = dd, pk_i, i
    return mdd, s, e


def risk_metrics(port: pd.Series, bench: Optional[pd.Series], rf_annual: float, min_months: int = 12) -> Dict[str, Any]:
    """Monthly-return based risk statistics. Returns {'insufficient': True,...} below min_months."""
    port = port.dropna()
    n = len(port)
    out: Dict[str, Any] = {"n": n, "insufficient": n < min_months, "min_months": min_months}
    if out["insufficient"]:
        return out
    r = port.to_numpy(float)
    rf_m = (1 + rf_annual) ** (1 / 12) - 1
    ex = r - rf_m
    vol_m = r.std(ddof=1)
    out["ann_return"] = float(np.prod(1 + r) ** (12 / n) - 1)
    out["volatility"] = float(vol_m * math.sqrt(12))
    sd_ex = ex.std(ddof=1)
    out["sharpe"] = float(ex.mean() / sd_ex * math.sqrt(12)) if sd_ex > 0 else None
    dd = math.sqrt(float(np.mean(np.minimum(ex, 0.0) ** 2)))
    out["downside_dev"] = dd * math.sqrt(12)
    out["sortino"] = float(ex.mean() * 12 / (dd * math.sqrt(12))) if dd > 0 else None
    mdd, s, e = max_drawdown(list(r))
    out["max_drawdown"] = mdd
    if bench is not None:
        j = pd.concat([port.rename("p"), bench.rename("b")], axis=1).dropna()
        out["n_bench"] = len(j)
        if len(j) >= min_months:
            p, b = j["p"].to_numpy(float), j["b"].to_numpy(float)
            vb = b.var(ddof=1)
            out["beta"] = float(np.cov(p, b, ddof=1)[0, 1] / vb) if vb > 0 else None
            if out["beta"] is not None:
                out["alpha"] = float(((p - rf_m).mean() - out["beta"] * (b - rf_m).mean()) * 12)
            out["correlation"] = float(np.corrcoef(p, b)[0, 1]) if p.std() > 0 and b.std() > 0 else None
            act = p - b
            te = act.std(ddof=1) * math.sqrt(12)
            out["tracking_error"] = float(te)
            out["information_ratio"] = float(act.mean() * 12 / te) if te > 0 else None
    return out


def herfindahl(weights: List[float]) -> Dict[str, float]:
    w = [x for x in weights if x and x > 0]
    s = sum(w)
    if s <= 0:
        return {"hhi": None, "effective_n": None, "top1": None, "top3": None, "top5": None}
    w = sorted((x / s for x in w), reverse=True)
    h = sum(x * x for x in w)
    return {"hhi": h, "effective_n": 1 / h, "top1": w[0], "top3": sum(w[:3]), "top5": sum(w[:5])}


def brinson_fachler(rows: List[Dict[str, float]]) -> Dict[str, Any]:
    """rows: wp, wb, rp, rb per segment. Single-period Brinson-Fachler (arithmetic)."""
    Rb = sum(r["wb"] * r["rb"] for r in rows)
    out, tot = [], {"allocation": 0.0, "selection": 0.0, "interaction": 0.0}
    for r in rows:
        al = (r["wp"] - r["wb"]) * (r["rb"] - Rb)
        se = r["wb"] * (r["rp"] - r["rb"])
        ia = (r["wp"] - r["wb"]) * (r["rp"] - r["rb"])
        out.append({**r, "allocation": al, "selection": se, "interaction": ia, "total": al + se + ia})
        tot["allocation"] += al
        tot["selection"] += se
        tot["interaction"] += ia
    Rp = sum(r["wp"] * r["rp"] for r in rows)
    return {"rows": out, "Rp": Rp, "Rb": Rb, "active": Rp - Rb, **tot}


def rebalance_trades(values: Dict[str, float], targets: Dict[str, float]) -> Dict[str, float]:
    """Trade amount per segment (+ buy / - sell) to reach target weights."""
    tot = sum(values.values())
    return {k: targets[k] * tot - values.get(k, 0.0) for k in targets}


# ---- benchmark series -----------------------------------------------------
class BenchSeries:
    def __init__(self, bid, name, symbol, ccy, provider, rows: List[Tuple[D, float]]):
        self.bid, self.name, self.symbol, self.ccy, self.provider = bid, name, symbol, ccy, provider
        rows = sorted(rows)
        self.dates = [d for d, _ in rows]
        self.vals = [v for _, v in rows]

    def carry_days(self, minimum: float) -> float:
        recent = self.dates[-13:]
        gaps = sorted((b - a).days for a, b in zip(recent, recent[1:]))
        return max(minimum, gaps[len(gaps) // 2] if gaps else 0)

    def raw_at(self, d: D) -> Optional[Tuple[float, D]]:
        i = bisect.bisect_right(self.dates, d) - 1
        return None if i < 0 else (self.vals[i], self.dates[i])


class Engine:
    """Loads the database into calculation objects and answers all analytic queries."""

    def __init__(self, db: Database, as_of: Optional[D] = None):
        self.db = db
        self.s = db.settings()
        self.rep = self.s["reporting_currency"].upper()
        self.basis = self.s["return_basis"]
        self.fy_month = int(float(self.s["fy_start_month"]))
        self.rf = float(self.s["risk_free_rate"])
        self.min_months = int(float(self.s["min_months"]))
        self.bm_fx = self.s["benchmark_fx_adjust"] in ("1", "true", "True")
        self.warnings: List[str] = []
        self.excluded: Dict[int, str] = {}
        self._load()
        latest = max((d for m in self.members.values() for d in m.vd), default=None)
        self.as_of = as_of or parse_date(self.s.get("as_of_date")) or latest
        if self.as_of:
            for i in [i for i, m in self.members.items() if m.start > self.as_of]:
                m = self.members.pop(i)
                self.warnings.append(f"{m.name}: bought {m.start}, after the valuation date {self.as_of} - not included")
        self.first = min((m.start for m in self.members.values()), default=None)

    # -- loading --------------------------------------------------------------
    def _load(self):
        db = self.db
        fx: Dict[str, List[Tuple[D, float]]] = {}
        for r in db.rows("SELECT currency, rate_date, usd_per_unit FROM fx_rates"):
            fx.setdefault(r["currency"], []).append((parse_date(r["rate_date"]), r["usd_per_unit"]))
        self.fx = FXTable(fx)
        self.bm: Dict[int, BenchSeries] = {}
        bp: Dict[int, List] = {}
        for r in db.rows("SELECT benchmark_id, price_date, value FROM bench_prices"):
            bp.setdefault(r["benchmark_id"], []).append((parse_date(r["price_date"]), r["value"]))
        for r in db.rows("SELECT * FROM benchmarks"):
            self.bm[r["id"]] = BenchSeries(r["id"], r["name"], r["symbol"], (r["currency"] or "USD").upper(),
                                           r["provider"], bp.get(r["id"], []))
        self.members: Dict[int, Member] = {}
        self.meta: Dict[int, Dict[str, Any]] = {}
        vals: Dict[int, Dict[D, float]] = {}
        for r in db.rows("SELECT investment_id, val_date, value FROM valuations"):
            vals.setdefault(r["investment_id"], {})[parse_date(r["val_date"])] = r["value"]
        flows: Dict[int, List] = {}
        for r in db.rows("SELECT investment_id, flow_date, flow_type, amount FROM cashflows"):
            flows.setdefault(r["investment_id"], []).append((parse_date(r["flow_date"]), r["amount"], r["flow_type"]))
        cr = {r["country"].lower(): r["region"] for r in db.rows("SELECT country, region FROM country_region")}
        for inv in db.rows("SELECT * FROM investments ORDER BY id"):
            iid, name = inv["id"], inv["name"]
            start = parse_date(inv["inv_date"])
            ccy = (inv["currency"] or "USD").upper()
            region = inv["region"] or cr.get((inv["country"] or "").lower()) or "Other / Global"
            self.meta[iid] = dict(id=iid, name=name, asset_class=inv["asset_class"], sub_class=inv["sub_class"] or "",
                                  country=inv["country"] or "", region=region, currency=ccy,
                                  sector=inv["sector"] or "Unclassified", benchmark_id=inv["benchmark_id"],
                                  valuation_type=inv["valuation_type"], start=start, status=inv["status"],
                                  fees=0.0)
            if start is None:
                self.excluded[iid] = "invalid investment date"
                continue
            v = {d: x for d, x in vals.get(iid, {}).items() if d > start}
            v[start] = inv["initial_value"]
            early = [d for d in vals.get(iid, {}) if d < start]
            if early:
                self.warnings.append(f"{name}: {len(early)} valuation(s) dated before the investment date were ignored")
            fl, ignored = [], 0
            for d, amt, typ in flows.get(iid, []):
                if d <= start:
                    ignored += 1
                    continue
                if typ in FLOW_SIGN:
                    fl.append((d, FLOW_SIGN[typ] * amt, typ))
                else:   # fee / transaction cost
                    self.meta[iid]["fees"] += amt
                    if self.basis == "gross":
                        fl.append((d, -amt, typ))
            if ignored:
                self.warnings.append(f"{name}: {ignored} cash flow(s) dated on/before the investment date were ignored (initial value is the opening contribution)")
            if self.fx.rate(ccy, self.rep, start) is None:
                self.excluded[iid] = f"no FX rate {ccy}->{self.rep} on/before {start}"
                self.warnings.append(f"{name}: excluded - missing FX rate {ccy}->{self.rep} (add FX data)")
                continue
            rep = self.rep
            fxt = self.fx
            self.members[iid] = Member(iid, name, start, v, fl,
                                       (lambda d, c=ccy, r=rep, t=fxt: t.rate(c, r, d)),
                                       inv["valuation_type"])

    # -- groups ---------------------------------------------------------------
    def ids(self, by: Optional[str] = None, value: Optional[str] = None) -> List[int]:
        if by is None:
            return list(self.members)
        return [i for i in self.members if self.meta[i][by] == value]

    def groups(self, by: str) -> Dict[str, List[int]]:
        g: Dict[str, List[int]] = {}
        for i in self.members:
            g.setdefault(self.meta[i][by], []).append(i)
        return g

    def sub(self, ids: List[int]) -> Dict[int, Member]:
        return {i: self.members[i] for i in ids if i in self.members}

    def period(self, name: str, ids: Optional[List[int]] = None, custom=None) -> Optional[Tuple[D, D]]:
        ids = ids if ids is not None else list(self.members)
        first = min((self.members[i].start for i in ids if i in self.members), default=None)
        return period_bounds(name, self.as_of, self.fy_month, first, custom)

    # -- benchmarks -----------------------------------------------------------
    def bm_price(self, bid: int, d: D) -> Optional[float]:
        s = self.bm.get(bid)
        if s is None:
            return None
        r = s.raw_at(d)
        if r is None:
            return None
        # Beyond the end of the series a price is only carried for one publication
        # interval (45 days for monthly data, ~92 for quarterly); after that the
        # benchmark is unavailable rather than silently showing a 0% return.
        if d > s.dates[-1] and (d - s.dates[-1]).days > s.carry_days(float(self.s["bm_stale_days"])):
            return None
        p = r[0]
        if self.bm_fx and s.ccy != self.rep:
            fxr = self.fx.rate(s.ccy, self.rep, d)
            if fxr is None:
                return None
            p *= fxr
        return p

    def bm_return(self, bid: Optional[int], t0: D, t1: D) -> Optional[float]:
        if not bid:
            return None
        p0, p1 = self.bm_price(bid, t0), self.bm_price(bid, t1)
        if p0 is None or p1 is None or p0 <= 0:
            return None
        return p1 / p0 - 1

    def bm_age_days(self, bid: int, d: D) -> Optional[int]:
        s = self.bm.get(bid)
        r = s.raw_at(d) if s else None
        return None if r is None else (d - r[1]).days

    def attach_benchmark(self, res: GroupResult, members: Dict[int, Member]):
        """Weighted benchmark (beginning-of-sub-period weights), linked + Carino contributions."""
        if not res.valid or not res.subs:
            return
        covered = []
        for k in members:
            bid = self.meta[k]["benchmark_id"]
            if not bid:
                res.bm_notes.append(f"{self.meta[k]['name']}: no benchmark assigned")
                continue
            ok = all(self.bm_return(bid, s.t0, s.t1) is not None for s in res.subs if k in s.denom and s.denom[k] > 0)
            if ok:
                covered.append(k)
            else:
                res.bm_notes.append(f"{self.meta[k]['name']}: benchmark '{self.bm[bid].name}' has no data for the full period")
        tot_all = sum(max(s.denom.get(k, 0), 0) for s in res.subs for k in members)
        tot_cov = sum(max(s.denom.get(k, 0), 0) for s in res.subs for k in covered)
        res.bm_coverage = tot_cov / tot_all if tot_all > 0 else 0.0
        if not covered:
            return
        rb, parts = [], []
        for s in res.subs:
            dc = sum(max(s.denom.get(k, 0), 0) for k in covered)
            if dc <= 1e-9:
                rb.append(0.0)
                parts.append({})
                continue
            p = {}
            for k in covered:
                dn = max(s.denom.get(k, 0), 0)
                if dn > 0:
                    p[k] = dn / dc * self.bm_return(self.meta[k]["benchmark_id"], s.t0, s.t1)
            rb.append(sum(p.values()))
            parts.append(p)
        res.bm_twr = link_returns(rb)
        f = carino_weights(rb, res.bm_twr)
        for k in covered:
            res.bm_contrib[k] = sum(p.get(k, 0.0) * fs for p, fs in zip(parts, f))
        if res.bm_coverage < 0.9999:
            res.bm_notes.append(f"Benchmark covers only {res.bm_coverage:.0%} of capital; weights renormalised over covered holdings")

    # -- main calculation entry ---------------------------------------------
    def calc(self, ids: Optional[List[int]], a: D, b: D, benchmark: bool = True) -> GroupResult:
        mem = self.sub(ids if ids is not None else list(self.members))
        res = group_calc(mem, a, b)
        if benchmark and res.valid:
            self.attach_benchmark(res, mem)
        return res

    def class_bm_return(self, name: str, a: D, b: D) -> Optional[float]:
        bid = self.db.scalar("SELECT benchmark_id FROM asset_classes WHERE name=?", (name,))
        return self.bm_return(bid, a, b)

    def region_bm_return(self, region: str, a: D, b: D) -> Optional[float]:
        bid = self.db.scalar("SELECT benchmark_id FROM region_benchmarks WHERE region=?", (region,))
        return self.bm_return(bid, a, b)

    def fx_effect(self, iid: int, a: D, b: D) -> Optional[float]:
        """Reporting-currency TWR minus local-currency TWR for one investment."""
        m = self.members.get(iid)
        if m is None or self.meta[iid]["currency"] == self.rep:
            return None
        r1 = group_calc({iid: m}, a, b)
        r0 = group_calc({iid: m.localized()}, a, b)
        if not r1.valid or not r0.valid:
            return None
        return r1.twr - r0.twr

    # -- monthly series --------------------------------------------------------
    def monthly(self, ids: Optional[List[int]] = None, with_bm: bool = True) -> pd.DataFrame:
        mem = self.sub(ids if ids is not None else list(self.members))
        if not mem or self.as_of is None:
            return pd.DataFrame(columns=["port", "bm"])
        first = min(m.start for m in mem.values())
        pts = [first] + [d for d in month_ends_between(first, self.as_of) if d > first]
        if pts[-1] < self.as_of:
            pts.append(self.as_of)
        rows = []
        for t0, t1 in zip(pts, pts[1:]):
            if not is_month_end(t0) or not is_month_end(t1):
                continue   # skip stub periods (partial months)
            r = group_calc(mem, t0, t1)
            if with_bm and r.valid:
                self.attach_benchmark(r, mem)
            rows.append((t1, r.twr if r.valid else np.nan, r.bm_twr if r.bm_twr is not None else np.nan))
        df = pd.DataFrame(rows, columns=["date", "port", "bm"]).set_index("date")
        return df

    # -- values / allocation -----------------------------------------------
    def value_at(self, ids: Optional[List[int]], d: D) -> float:
        return sum((m.value_at(d) or 0.0) for m in self.sub(ids if ids is not None else list(self.members)).values())

    def history(self, by: Optional[str] = None) -> pd.DataFrame:
        """Month-end valuation history (reporting ccy), optionally by group."""
        if self.first is None:
            return pd.DataFrame()
        pts = month_ends_between(self.first, self.as_of)
        if not pts or pts[-1] < self.as_of:
            pts.append(self.as_of)
        cols = {"Total": None} if by is None else {k: v for k, v in self.groups(by).items()}
        data = {}
        for name, ids in cols.items():
            data[name] = [self.value_at(ids, d) for d in pts]
        df = pd.DataFrame(data, index=pts)
        if by is not None:
            df["Total"] = df.sum(axis=1)
        return df

    def allocation(self, by: str, d: Optional[D] = None) -> pd.DataFrame:
        d = d or self.as_of
        g = self.groups(by)
        rows = [{by: k, "value": self.value_at(v, d), "n": len(v)} for k, v in g.items()]
        df = pd.DataFrame(rows, columns=[by, "value", "n"])
        tot = df["value"].sum()
        df["weight"] = df["value"] / tot if tot else 0.0
        return df.sort_values("value", ascending=False).reset_index(drop=True)

    def staleness(self) -> List[Dict[str, Any]]:
        out = []
        for i, m in self.members.items():
            lv = m.last_valuation_date(self.as_of)
            lim = float(self.s["stale_days_market" if m.vtype == "market" else "stale_days_manual"])
            age = (self.as_of - lv).days if lv else None
            out.append(dict(id=i, name=m.name, last_valuation=lv, age_days=age, stale=bool(age is not None and age > lim)))
        return out

    def data_quality(self) -> List[Tuple[str, str, str]]:
        """(severity, category, message)"""
        q: List[Tuple[str, str, str]] = []
        for w in self.warnings:
            q.append(("WARN", "Data", w))
        for i, why in self.excluded.items():
            q.append(("ERROR", "Excluded", f"{self.meta[i]['name']}: {why}"))
        if not self.members:
            q.append(("ERROR", "Data", "No investments with usable data"))
        for s in self.staleness():
            if s["stale"]:
                q.append(("WARN", "Stale valuation", f"{s['name']}: last valuation {s['last_valuation']} ({s['age_days']} days before {self.as_of})"))
        lim = float(self.s["bm_stale_days"])
        for i, m in self.members.items():
            bid = self.meta[i]["benchmark_id"]
            if not bid:
                q.append(("INFO", "Benchmark", f"{m.name}: no benchmark assigned"))
                continue
            sr = self.bm.get(bid)
            if not sr or not sr.dates:
                q.append(("WARN", "Benchmark", f"{m.name}: benchmark '{sr.name if sr else bid}' has no price data - import or fetch it"))
                continue
            age = self.bm_age_days(bid, self.as_of)
            if sr.dates[0] > m.start:
                q.append(("WARN", "Benchmark", f"{m.name}: benchmark '{sr.name}' starts {sr.dates[0]}, after investment date {m.start}"))
            if age is not None and age > lim:
                q.append(("WARN", "Stale benchmark", f"Benchmark '{sr.name}' last observation is {age} days old at {self.as_of}"))
            if self.bm_fx and sr.ccy != self.rep and self.fx.rate(sr.ccy, self.rep, self.as_of) is None:
                q.append(("WARN", "FX", f"Benchmark '{sr.name}' ({sr.ccy}) cannot be converted to {self.rep}: FX data missing"))
        used = {self.meta[i]["currency"] for i in self.members} | {self.rep}
        used |= {self.bm[self.meta[i]["benchmark_id"]].ccy for i in self.members
                 if self.meta[i]["benchmark_id"] in self.bm and self.bm_fx}
        for c in sorted(used - {"USD"}):
            last = self.fx.last_date(c)
            if last and self.as_of and (self.as_of - last).days > lim:
                q.append(("WARN", "FX", f"FX rate for {c} last updated {last} ({(self.as_of - last).days} days before "
                                        f"{self.as_of}); the last rate is being carried forward"))
        for i, m in self.members.items():
            gaps = [(m.vd[k + 1] - m.vd[k]).days for k in range(len(m.vd) - 1)]
            if len(m.vd) < 2:
                q.append(("WARN", "Valuations", f"{m.name}: only the initial valuation exists - no return can be measured"))
            elif max(gaps) > 100 and m.vtype == "market":
                q.append(("INFO", "Valuations", f"{m.name}: gap of {max(gaps)} days between valuations"))
        return list(dict.fromkeys(q))


# --------------------------------------------------------------------------
# 4. ANALYSIS BUILDER + COMMENTARY
# --------------------------------------------------------------------------
def calendar_returns(eng: Engine, ids: List[int], freq: str) -> pd.DataFrame:
    """Calendar quarter ('Q') or year ('Y') returns. The current, unfinished period is
    labelled 'to date'; periods that began before the first investment are omitted."""
    cols = ["Period", "From", "To", "Portfolio TWR", "Weighted Benchmark", "Excess Return", "Gain/Loss"]
    rows = []
    if eng.first is None or eng.as_of is None:
        return pd.DataFrame(columns=cols)
    step = 3 if freq == "Q" else 12
    start = D(eng.first.year, ((eng.first.month - 1) // step) * step + 1, 1)
    while start <= eng.as_of:
        end = add_months(start, step) - dt.timedelta(days=1)
        a, b = start - dt.timedelta(days=1), min(end, eng.as_of)
        label = f"{start.year}-Q{(start.month - 1) // 3 + 1}" if freq == "Q" else str(start.year)
        if b < end:
            label += " to date"
        r = eng.calc(ids, a, b)
        if r.valid:
            rows.append(dict(zip(cols, [label, a, b, r.twr, r.bm_twr, r.excess, r.gain])))
        start = add_months(start, step)
    return pd.DataFrame(rows, columns=cols)


def build_analysis(eng: Engine, period: str = "YTD", custom: Optional[Tuple[D, D]] = None) -> Dict[str, Any]:
    """Compute every table used by the dashboard and the reports for one reporting period."""
    an: Dict[str, Any] = {"engine": eng, "rep": eng.rep, "as_of": eng.as_of, "basis": eng.basis}
    if not eng.members or eng.as_of is None:
        an["empty"] = True
        an["quality"] = eng.data_quality()
        return an
    an["empty"] = False
    pb = eng.period(period, custom=custom)
    if pb is None:
        period, pb = "YTD", eng.period("YTD")
    a, b = pb
    an.update(period=period, period_label=PERIOD_LABELS.get(period.upper(), period), a=a, b=b)
    meta = eng.meta
    allids = list(eng.members)
    port = eng.calc(allids, a, b)
    an["port"] = port
    thr = float(eng.s["deviation_threshold"])

    # --- portfolio return table across all standard periods ---------------
    rows = []
    for p in PERIODS:
        pa, pbnd = period_bounds(p, eng.as_of, eng.fy_month, eng.first)
        r = eng.calc(allids, pa, pbnd)
        rows.append({"Period": PERIOD_LABELS[p], "From": pa, "To": pbnd,
                     "Portfolio TWR": r.twr if r.valid else None, "HPR": r.hpr if r.valid else None,
                     "XIRR (ann.)": r.xirr if r.valid else None, "Annualised TWR": r.annualised if r.valid else None,
                     "Weighted Benchmark": r.bm_twr if r.valid else None,
                     "Excess Return": r.excess if r.valid else None,
                     "Gain/Loss": r.gain if r.valid else None,
                     "Note": "" if r.valid else r.reason})
    an["periods"] = pd.DataFrame(rows)
    pr = {PERIOD_LABELS[p]: eng.calc(allids, *period_bounds(p, eng.as_of, eng.fy_month, eng.first)) for p in PERIODS}
    an["period_results"] = pr

    # --- investments --------------------------------------------------------
    inv_rows = []
    nil = 0.0 if port.valid else float("nan")   # period amounts are blank without history
    for i in allids:
        m, mt = eng.members[i], meta[i]
        ia = max(a, m.start)
        partial = m.start > a
        r = eng.calc([i], ia, b) if ia < b else GroupResult(ia, b, valid=False, reason="Starts at period end")
        bid = mt["benchmark_id"]
        lv = m.last_valuation_date(b)
        lim = float(eng.s["stale_days_market" if m.vtype == "market" else "stale_days_manual"])
        flags = []
        if partial:
            flags.append("Since inception (started after period start)")
        if lv and (b - lv).days > lim:
            flags.append(f"Stale valuation ({(b - lv).days}d)")
        if not bid:
            flags.append("No benchmark")
        elif r.valid and r.bm_twr is None:
            flags.append("Benchmark data missing")
        if not r.valid:
            flags.append(r.reason)
        ex = r.excess if r.valid else None
        if ex is not None and abs(ex) > thr:
            flags.append("Significant deviation vs benchmark")
        fxe = eng.fx_effect(i, ia, b) if ia < b else None
        inv_rows.append({
            "ID": i, "Investment": mt["name"], "Asset Class": mt["asset_class"], "Sub-Class": mt["sub_class"],
            "Country": mt["country"], "Region": mt["region"], "Currency": mt["currency"],
            "Valuation": mt["valuation_type"], "Sector": mt["sector"],
            "Start Value": port.v0_by.get(i, 0.0) + nil, "End Value": port.v1_by.get(i, 0.0),
            "Net Flows": port.flow_by.get(i, 0.0) + nil, "Gain/Loss": port.gains.get(i, 0.0) + nil,
            "Start Weight": port.start_w.get(i), "Weight": port.end_w.get(i),
            "HPR": r.hpr if r.valid else None, "TWR": r.twr if r.valid else None,
            "XIRR (ann.)": r.xirr if r.valid else None, "Annualised": r.annualised if r.valid else None,
            "Benchmark": eng.bm[bid].name if bid in eng.bm else "", "Benchmark Return": r.bm_twr if r.valid else None,
            "Excess Return": ex, "Contribution": port.contrib.get(i),
            "Benchmark Contribution": port.bm_contrib.get(i),
            "Excess Contribution": (port.contrib.get(i, 0.0) - port.bm_contrib[i]) if i in port.bm_contrib else None,
            "FX Effect": fxe, "Fees (period-agnostic)": mt["fees"], "Flags": "; ".join(flags),
            "Start Date": mt["start"]})
    inv = pd.DataFrame(inv_rows)
    an["investments"] = inv

    # --- groups ----------------------------------------------------------------
    targets = {r["name"]: r["target_weight"] for r in eng.db.rows("SELECT name,target_weight FROM asset_classes")}

    def group_table(by: str) -> pd.DataFrame:
        out = []
        for name, ids in eng.groups(by).items():
            r = eng.calc(ids, a, b)
            tv = port.v1
            val = sum(port.v1_by.get(i, 0.0) for i in ids)
            w0 = sum(port.v0_by.get(i, 0.0) for i in ids)
            c = sum(port.contrib.get(i, 0.0) for i in ids) if port.valid else float("nan")
            bc = sum(port.bm_contrib.get(i, 0.0) for i in ids) if port.bm_contrib else None
            assigned = (eng.class_bm_return(name, a, b) if by == "asset_class" else
                        eng.region_bm_return(name, a, b) if by == "region" else None)
            abid = eng.db.scalar("SELECT benchmark_id FROM asset_classes WHERE name=?", (name,)) if by == "asset_class" else \
                eng.db.scalar("SELECT benchmark_id FROM region_benchmarks WHERE region=?", (name,)) if by == "region" else None
            # money amounts are additive, so they are shown even when a return cannot be measured
            nil = 0.0 if port.valid else float("nan")
            row = {"Name": name, "Investments": len(ids), "Start Value": w0 + nil, "End Value": val,
                   "Net Flows": sum(port.flow_by.get(i, 0.0) for i in ids) + nil,
                   "Gain/Loss": sum(port.gains.get(i, 0.0) for i in ids) + nil,
                   "Income": sum(port.income_by.get(i, 0.0) for i in ids) + nil,
                   "Start Weight": (w0 / port.v0) if port.v0 else None, "Weight": val / tv if tv else None,
                   "HPR": r.hpr if r.valid else None, "TWR": r.twr if r.valid else None,
                   "XIRR (ann.)": r.xirr if r.valid else None,
                   "Annualised": r.annualised if r.valid else None,
                   "Weighted Benchmark": r.bm_twr if r.valid else None,
                   "Excess vs Weighted BM": r.excess if r.valid else None,
                   "Assigned Benchmark": eng.bm[abid].name if abid in eng.bm else "",
                   "Assigned BM Return": assigned,
                   "Excess vs Assigned BM": (r.twr - assigned) if (r.valid and assigned is not None) else None,
                   "Contribution": c, "Benchmark Contribution": bc,
                   "Note": r.reason if not r.valid else "; ".join(r.bm_notes[:1])}
            if by == "asset_class":
                row["Target Weight"] = targets.get(name)
                row["Deviation"] = (row["Weight"] - targets[name]) if targets.get(name) is not None and row["Weight"] is not None else None
            out.append(row)
        return pd.DataFrame(out).sort_values("End Value", ascending=False).reset_index(drop=True)

    an["classes"] = group_table("asset_class")
    an["regions"] = group_table("region")
    an["currencies"] = group_table("currency")
    an["sectors"] = group_table("sector")

    # --- KPIs ----------------------------------------------------------------
    def kp(label):
        r = pr[label]
        return r.twr if r.valid else None
    an["kpis"] = {
        "Total Portfolio Value": port.v1, "Total Portfolio Return (since inception)": kp("Since Inception"),
        "Monthly Return": kp("Month"), "YTD Return": kp("Year to Date"), "1-Year Return": kp("1 Year"),
        "Selected-Period Return": port.twr, "Weighted Benchmark Return": port.bm_twr,
        "Excess Return": port.excess, "Number of Investments": len(allids),
        "Gain/Loss (selected period)": port.gain, "Income (selected period)": port.income}

    # --- year-on-year ----------------------------------------------------------
    pa, pbd = shift_back_year(a, b)
    prev = eng.calc(allids, pa, pbd)
    ys = [("Portfolio TWR", port.twr, prev.twr if prev.valid else None, "pct"),
          ("Weighted benchmark", port.bm_twr, prev.bm_twr if prev.valid else None, "pct"),
          ("Excess return", port.excess, prev.excess if prev.valid else None, "pct"),
          ("Portfolio value (end)", port.v1, prev.v1 if prev.valid else None, "num"),
          ("Gain / loss", port.gain, prev.gain if prev.valid else None, "num"),
          ("Net flows", port.net_flow, prev.net_flow if prev.valid else None, "num")]
    an["yoy_prev"] = prev
    an["yoy_range"] = (pa, pbd)
    an["yoy"] = pd.DataFrame([{"Metric": n, "Current": c, "Prior Year": p,
                               "Change": (c - p) if (c is not None and p is not None) else None, "Kind": k}
                              for n, c, p, k in ys])
    yc = []
    for name, ids in eng.groups("asset_class").items():
        cur = eng.calc(ids, a, b)
        pre = eng.calc(ids, pa, pbd)
        wc = sum(port.v1_by.get(i, 0.0) for i in ids) / port.v1 if port.v1 else None
        wp = (sum(prev.v1_by.get(i, 0.0) for i in ids) / prev.v1) if (prev.valid and prev.v1) else None
        yc.append({"Asset Class": name, "Return": cur.twr if cur.valid else None,
                   "Prior Return": pre.twr if pre.valid else None,
                   "Return Change": (cur.twr - pre.twr) if cur.valid and pre.valid else None,
                   "Benchmark": cur.bm_twr if cur.valid else None, "Prior Benchmark": pre.bm_twr if pre.valid else None,
                   "Weight": wc, "Prior Weight": wp,
                   "Weight Change": (wc - wp) if wc is not None and wp is not None else None})
    an["yoy_classes"] = pd.DataFrame(yc)

    # --- allocation, targets, rebalancing, concentration -------------------------
    an["alloc"] = {by: eng.allocation(by) for by in ("asset_class", "region", "currency", "sector")}
    ai = inv[["Investment", "End Value", "Weight", "Asset Class"]].sort_values("End Value", ascending=False).reset_index(drop=True)
    an["alloc_inv"] = ai
    cls = an["classes"]
    held = {r["Name"]: r for _, r in cls.iterrows()}
    # every class with a target counts, including ones with nothing invested
    tg = {k: float(v) for k, v in targets.items() if v is not None and (v > 0 or k in held)}
    tot_t = sum(tg.values())
    complete = tot_t > 0 and abs(tot_t - 1) < 0.005
    tol = float(eng.s["drift_tolerance"])
    reb = []
    if tot_t > 0:
        vals = {n: r["End Value"] for n, r in held.items()}
        names = list(tg) + ([n for n in held if n not in tg] if complete else [])
        # targets that do not add to 100% are scaled for the trade amounts only
        trades = rebalance_trades(vals, {k: tg.get(k, 0.0) / tot_t for k in names})
        for k in names:
            t = tg.get(k, 0.0)
            w = vals.get(k, 0.0) / port.v1 if port.v1 else 0.0
            reb.append({"Asset Class": k, "Value": vals.get(k, 0.0), "Weight": w, "Target": t, "Deviation": w - t,
                        "Trade to Rebalance": trades.get(k, 0.0),
                        "Action": ("BUY" if trades.get(k, 0) > 0 else "SELL") if abs(w - t) > tol else "within tolerance"})
    an["rebalance"] = pd.DataFrame(reb)
    lim = float(eng.s["concentration_limit"])
    hi = herfindahl(inv["End Value"].tolist())
    hc = herfindahl(cls["End Value"].tolist())
    an["concentration"] = {"investments": hi, "asset_classes": hc,
                           "over_limit": inv[inv["Weight"] > lim][["Investment", "Weight"]].values.tolist(), "limit": lim}

    # --- attribution ----------------------------------------------------------
    att = inv[["Investment", "Asset Class", "Region", "Start Weight", "Contribution", "Benchmark Contribution",
               "Excess Contribution"]].copy()
    an["attribution_inv"] = att
    ac = cls[["Name", "Start Weight", "Contribution", "Benchmark Contribution"]].copy()
    ac["Excess Contribution"] = ac["Contribution"] - ac["Benchmark Contribution"]
    an["attribution_class"] = ac
    an["attribution_check"] = {
        "sum_inv_contrib": float(inv["Contribution"].sum()) if port.valid else None,
        "sum_class_contrib": float(cls["Contribution"].sum()) if port.valid else None,
        "portfolio_twr": port.twr}
    bf = None
    notes = []
    if complete:
        segs = []

        def num(x):
            return None if x is None or pd.isna(x) else float(x)

        for name in list(tg) + [n for n in held if n not in tg]:
            r = held.get(name)
            rb = eng.class_bm_return(name, a, b)
            if rb is None and r is not None:
                rb = num(r["Weighted Benchmark"])
            wp = num(r["Start Weight"]) or 0.0 if r is not None else 0.0
            rp = num(r["TWR"]) if r is not None else None
            if wp == 0.0:
                rp = rb      # nothing held at the period start: allocation effect only
            if rb is None or rp is None:
                notes.append(f"{name}: no return/benchmark data - excluded from Brinson attribution")
                continue
            segs.append({"segment": name, "wp": wp, "wb": tg.get(name, 0.0), "rp": rp, "rb": rb})
        if segs:
            bf = brinson_fachler(segs)
            notes.append("Brinson 'Total' compares class returns at actual start weights with a target-weighted policy benchmark, "
                         "so it differs from the holdings-weighted excess return shown elsewhere.")
    else:
        notes.append("Brinson attribution needs target allocations summing to 100% (set them under Asset Classes)")
    an["brinson"] = bf
    an["brinson_notes"] = notes

    # --- risk ----------------------------------------------------------------
    mon = eng.monthly(allids)
    an["monthly"] = mon
    an["risk"] = risk_metrics(mon["port"], mon["bm"] if mon["bm"].notna().sum() else None, eng.rf, eng.min_months) if len(mon) else {"n": 0, "insufficient": True, "min_months": eng.min_months}
    cm = {}
    risk_rows = []
    for name, ids in eng.groups("asset_class").items():
        mm = eng.monthly(ids, with_bm=True)
        cm[name] = mm["port"]
        rm = risk_metrics(mm["port"], mm["bm"] if mm["bm"].notna().sum() else None, eng.rf, eng.min_months)
        risk_rows.append({"Asset Class": name, "Months": rm["n"], **({"Volatility": rm.get("volatility"), "Sharpe": rm.get("sharpe"),
                          "Sortino": rm.get("sortino"), "Max Drawdown": rm.get("max_drawdown"), "Beta": rm.get("beta"),
                          "Alpha": rm.get("alpha"), "Tracking Error": rm.get("tracking_error"),
                          "Information Ratio": rm.get("information_ratio")} if not rm["insufficient"] else {"Note": f"Insufficient history ({rm['n']} of {rm['min_months']} months)"})})
    an["risk_classes"] = pd.DataFrame(risk_rows)
    cdf = pd.DataFrame(cm)
    an["corr"] = cdf.corr(min_periods=eng.min_months) if len(cdf) >= eng.min_months and cdf.shape[1] > 1 else pd.DataFrame()
    an["quarterly_table"] = calendar_returns(eng, allids, "Q")
    an["annual_table"] = calendar_returns(eng, allids, "Y")
    qt = an["quarterly_table"].dropna(subset=["Portfolio TWR"])
    an["quarterly"] = pd.Series(qt["Portfolio TWR"].to_numpy(float), index=list(qt["Period"]), dtype=float)

    # --- history -----------------------------------------------------------------
    an["history"] = eng.history()
    an["history_class"] = eng.history("asset_class")
    an["quality"] = eng.data_quality()
    an["commentary_auto"] = build_commentary(an)
    saved = {r["section"]: r["text"] for r in eng.db.rows("SELECT section,text FROM commentary")}
    an["commentary"] = {k: saved.get(k, v) for k, v in an["commentary_auto"].items()}
    return an


COMMENTARY_SECTIONS = ["Overall performance", "Benchmark comparison", "Asset classes", "Investments",
                       "Geography", "Contributors and detractors", "Year-on-year", "Possible drivers",
                       "Key risks and observations", "Areas requiring investigation"]


def build_commentary(an: Dict[str, Any]) -> Dict[str, str]:
    """Rule-based commentary. Every statement is derived from computed values;
    unsupported explanations are explicitly flagged as unavailable."""
    if an.get("empty"):
        return {k: "No data available." for k in COMMENTARY_SECTIONS}
    eng, port = an["engine"], an["port"]
    rep, P = an["rep"], fmt_pct
    inv, cls, reg = an["investments"], an["classes"], an["regions"]
    thr = float(eng.s["deviation_threshold"])
    c: Dict[str, str] = {}
    lbl = f"{an['period_label']} ({an['a']} to {an['b']})"

    def best_worst(df, col, name):
        d = df.dropna(subset=[col])
        if d.empty:
            return None, None
        return d.loc[d[col].idxmax()], d.loc[d[col].idxmin()]

    # overall
    s = (f"As at {an['as_of']} the portfolio is valued at {rep} {fmt_num(port.v1)} across {len(inv)} investments "
         f"in {len(cls)} asset classes ({an['basis']} return basis). ")
    if port.valid:
        s += f"For {lbl} the time-weighted return was {P(port.twr)}"
        s += f" against a holdings-weighted benchmark return of {P(port.bm_twr)}" if port.bm_twr is not None else \
            " (no complete benchmark data, so no benchmark comparison is made)"
        if port.excess is not None:
            s += f", i.e. {'outperformance' if port.excess >= 0 else 'underperformance'} of {P(abs(port.excess))}"
        s += f". Net gain was {rep} {fmt_num(port.gain)}, of which {rep} {fmt_num(port.income)} was distributed income and {rep} {fmt_num(port.unrealised)} valuation change. "
        if port.xirr is not None:
            s += f"The money-weighted return (XIRR, annualised) was {P(port.xirr)}."
    else:
        s += f"No return can be calculated for {lbl}: {port.reason}."
    c["Overall performance"] = s

    # benchmark
    if port.valid and port.bm_twr is not None:
        t = f"Weighted benchmark coverage is {port.bm_coverage:.0%} of invested capital. "
        big = inv.dropna(subset=["Excess Return"])
        out_n, und_n = int((big["Excess Return"] > 0).sum()), int((big["Excess Return"] < 0).sum())
        t += f"{out_n} investment(s) beat their benchmark and {und_n} lagged. "
        dev = big[big["Excess Return"].abs() > thr]
        if len(dev):
            t += "Deviations larger than " + P(thr, 1) + ": " + "; ".join(f"{r['Investment']} ({P(r['Excess Return'])})" for _, r in dev.iterrows()) + "."
        c["Benchmark comparison"] = t
    else:
        c["Benchmark comparison"] = "Benchmark comparison unavailable: " + ("; ".join(port.bm_notes[:3]) or "no benchmark data") + "."

    # classes
    b, w = best_worst(cls, "TWR", "class")
    c["Asset classes"] = (f"Best asset class: {b['Name']} ({P(b['TWR'])}); weakest: {w['Name']} ({P(w['TWR'])}). " if b is not None else "Asset-class returns unavailable for this period. ")
    big = cls.sort_values("Weight", ascending=False).iloc[0]
    c["Asset classes"] += f"Largest allocation: {big['Name']} at {P(big['Weight'], 1)} of the portfolio."
    # investments
    b, w = best_worst(inv, "TWR", "inv")
    c["Investments"] = (f"Best investment: {b['Investment']} ({P(b['TWR'])}); worst: {w['Investment']} ({P(w['TWR'])}). " if b is not None else "Investment returns unavailable. ")
    # geography
    b, w = best_worst(reg, "TWR", "reg")
    c["Geography"] = (f"Best region: {b['Name']} ({P(b['TWR'])}); weakest: {w['Name']} ({P(w['TWR'])}). Largest regional exposure: "
                      f"{reg.sort_values('Weight', ascending=False).iloc[0]['Name']} ({P(reg['Weight'].max(), 1)})." if b is not None else "Regional returns unavailable.")
    # contributors
    ci = inv.dropna(subset=["Contribution"]).sort_values("Contribution", ascending=False)
    if len(ci):
        top, bot = ci.head(3), ci.tail(3).iloc[::-1]
        c["Contributors and detractors"] = ("Top contributors: " + "; ".join(f"{r['Investment']} ({P(r['Contribution'])})" for _, r in top.iterrows()) +
                                            ". Bottom contributors: " + "; ".join(f"{r['Investment']} ({P(r['Contribution'])})" for _, r in bot.iterrows()) +
                                            f". Investment contributions sum to {P(an['attribution_check']['sum_inv_contrib'])} versus portfolio TWR {P(an['attribution_check']['portfolio_twr'])}.")
    else:
        c["Contributors and detractors"] = "Contributions unavailable."
    # yoy
    prev = an["yoy_prev"]
    if prev.valid and port.valid:
        c["Year-on-year"] = (f"Versus the same period a year earlier ({an['yoy_range'][0]} to {an['yoy_range'][1]}) the portfolio return changed from {P(prev.twr)} to {P(port.twr)} "
                             f"({(port.twr - prev.twr) * 100:+.2f} pp); portfolio value moved from {rep} {fmt_num(prev.v1)} to {rep} {fmt_num(port.v1)}"
                             + (f"; benchmark moved from {P(prev.bm_twr)} to {P(port.bm_twr)}." if prev.bm_twr is not None and port.bm_twr is not None else "."))
    else:
        c["Year-on-year"] = "Prior-year comparison unavailable: insufficient history for the corresponding earlier period."
    # drivers
    d = []
    bf = an["brinson"]
    if bf:
        d.append(f"Asset allocation vs target policy: allocation effect {bf['allocation'] * 100:+.2f} pp, selection {bf['selection'] * 100:+.2f} pp, interaction {bf['interaction'] * 100:+.2f} pp (single-period Brinson-Fachler against target weights).")
    else:
        d.append("Asset allocation effect: not assessed (needs target allocations summing to 100% and benchmark returns).")
    fxr = inv.dropna(subset=["FX Effect"])
    if len(fxr):
        f = fxr.reindex(fxr["FX Effect"].abs().sort_values(ascending=False).index).head(3)
        d.append("Currency movements (reporting-currency return minus local-currency return): " + "; ".join(f"{r['Investment']} ({r['FX Effect'] * 100:+.2f} pp)" for _, r in f.iterrows()) + ".")
    else:
        d.append("Currency movements: no foreign-currency holdings with FX data in this period.")
    d.append(f"Valuation changes vs income: unrealised {rep} {fmt_num(port.unrealised)}; distributions {rep} {fmt_num(port.income)}.")
    d.append("Market movements: see benchmark returns by asset class above; no external macro explanation is stored in the database.")
    d.append("Interest rates and sector effects: NOT ASSESSED - no interest-rate, duration or sector-benchmark data is held. Add data or write your own commentary.")
    c["Possible drivers"] = "\n".join("- " + x for x in d)
    # risks
    r = an["risk"]
    k = []
    if r.get("insufficient"):
        k.append(f"Risk statistics are not shown: only {r['n']} monthly observations (minimum {r['min_months']}).")
    else:
        k.append(f"Annualised volatility {P(r['volatility'])}, maximum drawdown {P(r['max_drawdown'])}"
                 + (f", Sharpe {r['sharpe']:.2f}" if r.get("sharpe") is not None else "") + (f", Sortino {r['sortino']:.2f}" if r.get("sortino") is not None else "") + ".")
        if r.get("beta") is not None:
            k.append(f"Beta {r['beta']:.2f}, alpha {P(r.get('alpha'))}, tracking error {P(r.get('tracking_error'))}, information ratio {r['information_ratio']:.2f}." if r.get("information_ratio") is not None else f"Beta {r['beta']:.2f}.")
    conc = an["concentration"]
    if conc["over_limit"]:
        k.append("Concentration: " + "; ".join(f"{n} {P(w, 1)}" for n, w in conc["over_limit"]) + f" exceed the {P(conc['limit'], 0)} single-holding limit.")
    if conc["investments"]["effective_n"]:
        k.append(f"Effective number of holdings: {conc['investments']['effective_n']:.1f}; top-5 holdings = {P(conc['investments']['top5'], 1)}.")
    rb = an["rebalance"]
    if len(rb):
        off = rb[rb["Action"] != "within tolerance"]
        if len(off):
            k.append("Allocation drift beyond tolerance: " + "; ".join(f"{r['Asset Class']} ({r['Deviation'] * 100:+.1f} pp)" for _, r in off.iterrows()) + ".")
    nonrep = inv[inv["Currency"] != eng.rep]["End Value"].sum()
    if nonrep and port.v1:
        k.append(f"Foreign-currency exposure: {nonrep / port.v1:.0%} of portfolio value is in currencies other than {rep}.")
    c["Key risks and observations"] = "\n".join("- " + x for x in k)
    # investigate
    inv_l = []
    for _, r_ in inv.iterrows():
        if r_["Flags"]:
            inv_l.append(f"{r_['Investment']}: {r_['Flags']}")
    for sev, cat, msg in an["quality"]:
        if sev in ("ERROR", "WARN") and cat in ("Excluded", "Stale benchmark", "FX", "Benchmark"):
            inv_l.append(msg)
    c["Areas requiring investigation"] = "\n".join("- " + x for x in dict.fromkeys(inv_l)) or "No items flagged."
    return c


def recon_text(chk: Dict[str, Any]) -> str:
    f = lambda v: fmt_pct(v, 6)  # noqa: E731
    return (f"Reconciliation: sum of investment contributions = {f(chk['sum_inv_contrib'])}; sum of asset-class contributions = "
            f"{f(chk['sum_class_contrib'])}; portfolio TWR = {f(chk['portfolio_twr'])}")


# --------------------------------------------------------------------------
# 5. DATA I/O: templates, import/export, market data, sample portfolio
# --------------------------------------------------------------------------
TEMPLATE_SPECS: Dict[str, Dict[str, Any]] = {
    "AssetClasses": {"cols": ["Name", "TargetWeight", "Benchmark"], "example": [["Listed Equities", 0.30, "S&P 500"], ["Infrastructure (custom)", 0.05, None]],
                     "help": "Custom asset classes are created automatically. TargetWeight is a fraction (0.30) or a percent (30). "
                             "Benchmark (optional) is the asset-class benchmark."},
    "Benchmarks": {"cols": ["Name", "Symbol", "Currency", "Provider", "Notes"],
                   "example": [["S&P 500", "^GSPC", "USD", "Yahoo", "Price index"], ["MSCI Europe", "MSCI_EUROPE", "EUR", "Manual", "Licensed - import prices manually"]],
                   "help": "Defines benchmark records. Prices go in BenchmarkPrices."},
    "Investments": {"cols": ["Name", "AssetClass", "SubClass", "Country", "Region", "Currency", "Sector", "InvestmentDate",
                             "InitialValue", "Benchmark", "ValuationType", "Notes"],
                    "example": [["US Equity Fund", "Listed Equities", "US Large Cap", "United States", "", "USD", "Diversified", "2023-01-31", 1000000, "S&P 500", "market", "example"]],
                    "help": "Region may be blank (derived from Country mapping). InitialValue is the value on InvestmentDate and is treated as the opening contribution. ValuationType = market | manual."},
    "Valuations": {"cols": ["Investment", "Date", "Value", "Source"],
                   "example": [["US Equity Fund", "2023-02-28", 1034000, "Custodian statement"]],
                   "help": "Closing value AFTER any cash flow dated the same day, in the investment's own currency."},
    "CashFlows": {"cols": ["Investment", "Date", "Type", "Amount", "Notes"],
                  "example": [["US Equity Fund", "2023-06-30", "contribution", 100000, ""], ["US Equity Fund", "2023-09-30", "distribution", 5000, "dividend"]],
                  "help": "Amount is always a POSITIVE number. Type: contribution | withdrawal | distribution | fee | transaction_cost (investment currency)."},
    "BenchmarkPrices": {"cols": ["Benchmark", "Date", "Value"],
                        "example": [["S&P 500", "2023-01-31", 4076.6], ["S&P 500", "2023-02-28", 3970.15]],
                        "help": "Index level (or total-return index level) in the benchmark's own currency. Use consistent price vs total return."},
    "FX_Rates": {"cols": ["Currency", "Date", "USD_per_unit"],
                 "example": [["EUR", "2023-01-31", 1.0861], ["INR", "2023-01-31", 0.01227]],
                 "help": "US dollars per ONE unit of the currency (EURUSD quote). INR 82.0 per USD => 0.012195. USD itself is not required."},
}
TEMPLATE_SPECS["RegionBenchmarks"] = {"cols": ["Region", "Benchmark"], "example": [["North America", "S&P 500"]],
                                      "help": "Benchmark assigned to a geographical region."}
REQUIRED_COLS = {"AssetClasses": ["Name", "TargetWeight"], "Benchmarks": ["Name", "Symbol"], "Investments": ["Name", "AssetClass", "InvestmentDate"],
                 "Valuations": ["Investment", "Date", "Value"], "CashFlows": ["Investment", "Date", "Type", "Amount"],
                 "BenchmarkPrices": ["Benchmark", "Date", "Value"], "FX_Rates": ["Currency", "Date", "USD_per_unit"],
                 "RegionBenchmarks": ["Region", "Benchmark"]}
IMPORT_ORDER = ["AssetClasses", "Benchmarks", "Investments", "Valuations", "CashFlows", "BenchmarkPrices", "FX_Rates", "RegionBenchmarks"]


def _norm(s: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


@dataclass
class ImportReport:
    inserted: Dict[str, int] = field(default_factory=dict)
    updated: Dict[str, int] = field(default_factory=dict)
    duplicates: Dict[str, int] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def bump(self, d: Dict[str, int], sheet: str, n: int = 1):
        d[sheet] = d.get(sheet, 0) + n

    def summary(self) -> str:
        lines = []
        for sh in IMPORT_ORDER:
            if sh in self.inserted or sh in self.updated or sh in self.duplicates:
                lines.append(f"{sh}: {self.inserted.get(sh, 0)} added, {self.updated.get(sh, 0)} updated, "
                             f"{self.duplicates.get(sh, 0)} duplicate(s) skipped")
        lines.append(f"{len(self.errors)} error(s), {len(self.warnings)} warning(s)")
        return "\n".join(lines)


def infer_kind(columns: List[str]) -> Optional[str]:
    cn = {_norm(c) for c in columns}
    best, score = None, 0
    for k, sp in TEMPLATE_SPECS.items():
        need = {_norm(c) for c in REQUIRED_COLS[k]}
        if need <= cn and len(need) > score:
            best, score = k, len(need)
    return best


def _canon(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    m = {_norm(c): c for c in TEMPLATE_SPECS[kind]["cols"]}
    df = df.rename(columns={c: m[_norm(c)] for c in df.columns if _norm(c) in m})
    for c in TEMPLATE_SPECS[kind]["cols"]:
        if c not in df.columns:
            df[c] = None
    return df


FLOW_SYNONYMS = {"contribution": "contribution", "contrib": "contribution", "capitalcall": "contribution", "call": "contribution",
                 "investment": "contribution", "purchase": "contribution", "withdrawal": "withdrawal", "redemption": "withdrawal",
                 "sale": "withdrawal", "distribution": "distribution", "dividend": "distribution", "income": "distribution",
                 "coupon": "distribution", "interest": "distribution", "fee": "fee", "managementfee": "fee",
                 "transactioncost": "transaction_cost", "cost": "transaction_cost", "commission": "transaction_cost"}


def import_dataframes(db: Database, sheets: Dict[str, pd.DataFrame], policy: Optional[str] = None) -> ImportReport:
    """Validate and load sheets in dependency order. Never aborts on bad rows - they are reported."""
    rep = ImportReport()
    overwrite = (policy or db.get("duplicate_policy")) == "overwrite"
    sheets = {k: _canon(v.dropna(how="all"), k) for k, v in sheets.items() if k in TEMPLATE_SPECS}
    inv_dates = {r["id"]: parse_date(r["inv_date"]) for r in db.rows("SELECT id, inv_date FROM investments")}

    def err(sh, i, msg):
        rep.errors.append(f"{sh} row {i + 2}: {msg}")

    class_bm: List[Tuple[int, str, str]] = []
    for sh in IMPORT_ORDER:
        if sh not in sheets:
            continue
        df = sheets[sh]
        seen = set()
        series_rows: List[Tuple] = []
        for i, r in df.reset_index(drop=True).iterrows():
            try:
                if sh == "AssetClasses":
                    name = str(r["Name"]).strip() if r["Name"] is not None and not pd.isna(r["Name"]) else ""
                    if not name:
                        err(sh, i, "missing Name")
                        continue
                    tw = parse_float(r["TargetWeight"])
                    if tw is not None and tw > 1:
                        tw /= 100
                    if tw is not None and not 0 <= tw <= 1:
                        err(sh, i, "TargetWeight must be between 0 and 1 (or 0-100)")
                        continue
                    if pd.notna(r["Benchmark"]) and str(r["Benchmark"]).strip():
                        class_bm.append((i, name, str(r["Benchmark"]).strip()))
                    ex = db.scalar("SELECT id FROM asset_classes WHERE name=?", (name,))
                    if ex is None:
                        db.insert("asset_classes", {"name": name, "target_weight": tw, "is_custom": 1}, commit=False)
                        rep.bump(rep.inserted, sh)
                    elif tw is not None:
                        db.update("asset_classes", ex, {"target_weight": tw}, commit=False)
                        rep.bump(rep.updated, sh)
                    else:
                        rep.bump(rep.duplicates, sh)
                elif sh == "Benchmarks":
                    name = str(r["Name"]).strip() if r["Name"] is not None and not pd.isna(r["Name"]) else ""
                    if not name:
                        err(sh, i, "missing Name")
                        continue
                    data = {"name": name, "symbol": r["Symbol"], "currency": (str(r["Currency"]).upper() if pd.notna(r["Currency"]) and r["Currency"] else "USD"),
                            "provider": r["Provider"] if pd.notna(r["Provider"]) and r["Provider"] else "Manual", "notes": r["Notes"] if pd.notna(r["Notes"]) else ""}
                    ex = db.benchmark_id(name)
                    if ex is None:
                        db.insert("benchmarks", data, commit=False)
                        rep.bump(rep.inserted, sh)
                    elif overwrite:
                        db.update("benchmarks", ex, data, commit=False)
                        rep.bump(rep.updated, sh)
                    else:
                        rep.bump(rep.duplicates, sh)
                elif sh == "Investments":
                    name = str(r["Name"]).strip() if r["Name"] is not None and not pd.isna(r["Name"]) else ""
                    d = parse_date(r["InvestmentDate"])
                    iv = parse_float(r["InitialValue"])
                    ac = str(r["AssetClass"]).strip() if r["AssetClass"] is not None and not pd.isna(r["AssetClass"]) else ""
                    ccy = str(r["Currency"]).strip().upper() if r["Currency"] is not None and not pd.isna(r["Currency"]) else ""
                    if not name or not ac:
                        err(sh, i, "Name and AssetClass are required")
                        continue
                    if d is None:
                        err(sh, i, f"invalid InvestmentDate '{r['InvestmentDate']}'")
                        continue
                    if iv is None or iv < 0:
                        err(sh, i, f"invalid InitialValue '{r['InitialValue']}'")
                        continue
                    if not re.fullmatch(r"[A-Z]{3}", ccy):
                        err(sh, i, f"invalid Currency '{ccy}' (3-letter ISO code)")
                        continue
                    vt = str(r["ValuationType"]).strip().lower() if pd.notna(r["ValuationType"]) and r["ValuationType"] else "market"
                    if vt not in ("market", "manual"):
                        rep.warnings.append(f"{sh} row {i + 2}: ValuationType '{vt}' not recognised - set to manual")
                        vt = "manual"
                    if db.ensure_asset_class(ac):
                        rep.warnings.append(f"{sh} row {i + 2}: new custom asset class '{ac}' created")
                    bname = str(r["Benchmark"]).strip() if pd.notna(r["Benchmark"]) and r["Benchmark"] else None
                    bid = db.benchmark_id(bname) if bname else None
                    if bname and bid is None:
                        bid = db.insert("benchmarks", {"name": bname, "currency": ccy, "provider": "Manual"}, commit=False)
                        rep.warnings.append(f"{sh} row {i + 2}: benchmark '{bname}' created without price data")
                    country = str(r["Country"]).strip() if pd.notna(r["Country"]) and r["Country"] else None
                    region = str(r["Region"]).strip() if pd.notna(r["Region"]) and r["Region"] else None
                    if not region and country and not db.region_for_country(country):
                        rep.warnings.append(f"{sh} row {i + 2}: country '{country}' has no region mapping - treated as Other / Global")
                    data = {"name": name, "asset_class": ac, "sub_class": r["SubClass"] if pd.notna(r["SubClass"]) else "",
                            "country": country, "region": region, "currency": ccy,
                            "sector": r["Sector"] if pd.notna(r["Sector"]) else "", "inv_date": d.isoformat(),
                            "initial_value": iv, "benchmark_id": bid, "valuation_type": vt,
                            "notes": r["Notes"] if pd.notna(r["Notes"]) else ""}
                    ex = db.investment_id(name)
                    if name.lower() in seen:
                        rep.bump(rep.duplicates, sh)
                    elif ex is None:
                        iid = db.insert("investments", data, commit=False)
                        inv_dates[iid] = d
                        rep.bump(rep.inserted, sh)
                    elif overwrite:
                        db.update("investments", ex, data, commit=False)
                        inv_dates[ex] = d
                        rep.bump(rep.updated, sh)
                    else:
                        rep.bump(rep.duplicates, sh)
                    seen.add(name.lower())
                elif sh in ("Valuations", "CashFlows"):
                    iid = db.investment_id(r["Investment"]) if pd.notna(r["Investment"]) else None
                    d = parse_date(r["Date"])
                    if iid is None:
                        err(sh, i, f"unknown investment '{r['Investment']}'")
                        continue
                    if d is None:
                        err(sh, i, f"invalid Date '{r['Date']}'")
                        continue
                    if inv_dates.get(iid) and d <= inv_dates[iid]:
                        rep.warnings.append(f"{sh} row {i + 2}: date {d} is on/before investment date {inv_dates[iid]} - it will be ignored in calculations")
                    if sh == "Valuations":
                        v = parse_float(r["Value"])
                        if v is None or v < 0:
                            err(sh, i, f"invalid Value '{r['Value']}'")
                            continue
                        key = (iid, d)
                        if key in seen:
                            rep.bump(rep.duplicates, sh)
                            continue
                        seen.add(key)
                        series_rows.append((iid, d.isoformat(), v, r["Source"] if pd.notna(r["Source"]) else "import"))
                    else:
                        t = FLOW_SYNONYMS.get(_norm(r["Type"]))
                        a = parse_float(r["Amount"])
                        if t is None:
                            err(sh, i, f"unknown flow Type '{r['Type']}' (use {', '.join(FLOW_TYPES)})")
                            continue
                        if a is None or a <= 0:
                            err(sh, i, f"Amount must be a positive number, got '{r['Amount']}'")
                            continue
                        key = (iid, d, t, round(a, 6))
                        dup = key in seen or db.scalar("SELECT id FROM cashflows WHERE investment_id=? AND flow_date=? AND flow_type=? AND ABS(amount-?)<1e-6",
                                                       (iid, d.isoformat(), t, a)) is not None
                        if dup:
                            rep.bump(rep.duplicates, sh)
                            continue
                        seen.add(key)
                        db.insert("cashflows", {"investment_id": iid, "flow_date": d.isoformat(), "flow_type": t, "amount": a,
                                                "notes": r["Notes"] if pd.notna(r["Notes"]) else ""}, commit=False)
                        rep.bump(rep.inserted, sh)
                elif sh == "RegionBenchmarks":
                    region = str(r["Region"]).strip() if pd.notna(r["Region"]) else ""
                    bid = db.benchmark_id(r["Benchmark"]) if pd.notna(r["Benchmark"]) else None
                    if not region or bid is None:
                        err(sh, i, f"unknown region/benchmark ('{r['Region']}', '{r['Benchmark']}')")
                        continue
                    old = db.scalar("SELECT benchmark_id FROM region_benchmarks WHERE region=?", (region,))
                    if old is not None and not overwrite:
                        rep.bump(rep.duplicates, sh)
                        continue
                    db.conn.execute("INSERT OR REPLACE INTO region_benchmarks(region,benchmark_id) VALUES(?,?)", (region, bid))
                    rep.bump(rep.inserted if old is None else rep.updated, sh)
                elif sh == "BenchmarkPrices":
                    bid = db.benchmark_id(r["Benchmark"]) if pd.notna(r["Benchmark"]) else None
                    d, v = parse_date(r["Date"]), parse_float(r["Value"])
                    if bid is None:
                        err(sh, i, f"unknown benchmark '{r['Benchmark']}' (add it to Benchmarks first)")
                        continue
                    if d is None or v is None or v <= 0:
                        err(sh, i, f"invalid Date/Value ('{r['Date']}', '{r['Value']}')")
                        continue
                    if (bid, d) in seen:
                        rep.bump(rep.duplicates, sh)
                        continue
                    seen.add((bid, d))
                    series_rows.append((bid, d.isoformat(), v, "import"))
                elif sh == "FX_Rates":
                    c = str(r["Currency"]).strip().upper() if pd.notna(r["Currency"]) else ""
                    d, v = parse_date(r["Date"]), parse_float(r["USD_per_unit"])
                    if not re.fullmatch(r"[A-Z]{3}", c) or d is None or v is None or v <= 0:
                        err(sh, i, "invalid Currency/Date/USD_per_unit")
                        continue
                    if (c, d) in seen:
                        rep.bump(rep.duplicates, sh)
                        continue
                    seen.add((c, d))
                    series_rows.append((c, d.isoformat(), v, "import"))
            except Exception as e:  # noqa: BLE001 - report, keep going
                err(sh, i, f"unexpected error: {e}")
        if sh == "Valuations":
            ins, upd, skp = db.bulk_series("valuations", "investment_id", "val_date", "value", series_rows, overwrite)
        elif sh == "BenchmarkPrices":
            ins, upd, skp = db.bulk_series("bench_prices", "benchmark_id", "price_date", "value", series_rows, overwrite, "import")
        elif sh == "FX_Rates":
            ins, upd, skp = db.bulk_series("fx_rates", "currency", "rate_date", "usd_per_unit", series_rows, overwrite, "import")
        else:
            ins = upd = skp = 0
        if series_rows:
            rep.bump(rep.inserted, sh, ins)
            rep.bump(rep.updated, sh, upd)
            rep.bump(rep.duplicates, sh, skp)
    for i, name, bname in class_bm:
        cid = db.scalar("SELECT id FROM asset_classes WHERE name=?", (name,))
        bid = db.benchmark_id(bname)
        if bid is None:
            rep.warnings.append(f"AssetClasses row {i + 2}: unknown benchmark '{bname}' - not assigned")
        elif cid is not None and (overwrite or db.scalar("SELECT benchmark_id FROM asset_classes WHERE id=?", (cid,)) is None):
            db.update("asset_classes", cid, {"benchmark_id": bid}, commit=False)
    db.audit("IMPORT", "multiple", "-", None, {"inserted": rep.inserted, "errors": len(rep.errors)}, "file import")
    db.conn.commit()
    return rep


def read_import_file(path: str | Path, kind: Optional[str] = None) -> Dict[str, pd.DataFrame]:
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        xl = pd.read_excel(p, sheet_name=None, dtype=object)
        out = {}
        for name, df in xl.items():
            k = next((s for s in TEMPLATE_SPECS if _norm(s) == _norm(name)), None) or infer_kind(list(df.columns))
            if k and _norm(name) != "instructions":
                out[k] = df
        return out
    df = pd.read_csv(p, dtype=object, encoding="utf-8-sig")
    k = kind or infer_kind(list(df.columns))
    if not k:
        raise ValueError("Cannot recognise the CSV columns - choose the data type explicitly")
    return {k: df}


def import_file(db: Database, path: str | Path, kind: Optional[str] = None, policy: Optional[str] = None) -> ImportReport:
    return import_dataframes(db, read_import_file(path, kind), policy)


def _style_header(ws, ncols: int):
    from openpyxl.styles import Alignment, Font, PatternFill
    for c in range(1, ncols + 1):
        cell = ws.cell(row=1, column=c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
        cell.alignment = Alignment(horizontal="center")
        ws.column_dimensions[cell.column_letter].width = max(14, len(str(cell.value)) + 4)
    ws.freeze_panes = "A2"


def write_template_workbook(path: str | Path):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Instructions"
    ws["A1"] = f"{APP_NAME} - import template"
    ws["A3"] = "Fill the sheets you need and use Data > Import. Sheets are imported in this order: " + ", ".join(IMPORT_ORDER)
    ws["A4"] = "Dates: YYYY-MM-DD (day-first d/m/Y also accepted). Numbers: no currency symbols."
    ws["A5"] = "Convention: a valuation is the closing value AFTER cash flows dated that day. Flow amounts are positive; Type gives the direction."
    ws["A6"] = "Duplicates are detected (same investment+date, benchmark+date, currency+date) and skipped unless the duplicate policy is 'overwrite'."
    r = 8
    for k, sp in TEMPLATE_SPECS.items():
        ws.cell(row=r, column=1, value=k).font = Font(bold=True)
        ws.cell(row=r, column=2, value=sp["help"])
        r += 1
    ws.column_dimensions["A"].width = 24
    for k, sp in TEMPLATE_SPECS.items():
        s = wb.create_sheet(k)
        s.append(sp["cols"])
        for ex in sp["example"]:
            s.append(ex)
        _style_header(s, len(sp["cols"]))
    wb.save(str(path))


def write_template_csvs(folder: str | Path):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for k, sp in TEMPLATE_SPECS.items():
        with open(folder / f"template_{k}.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(sp["cols"])
            for ex in sp["example"]:
                w.writerow(ex)


def export_database_sheets(db: Database) -> Dict[str, pd.DataFrame]:
    """DB -> template-shaped DataFrames (round-trippable through the importer)."""
    q = db.df
    out: Dict[str, pd.DataFrame] = {}
    out["AssetClasses"] = q("SELECT a.name AS Name, a.target_weight AS TargetWeight, b.name AS Benchmark FROM asset_classes a LEFT JOIN benchmarks b ON b.id=a.benchmark_id ORDER BY a.id")
    out["Benchmarks"] = q("SELECT name AS Name, symbol AS Symbol, currency AS Currency, provider AS Provider, notes AS Notes FROM benchmarks ORDER BY id")
    out["Investments"] = q("""SELECT i.name AS Name, i.asset_class AS AssetClass, i.sub_class AS SubClass, i.country AS Country,
        i.region AS Region, i.currency AS Currency, i.sector AS Sector, i.inv_date AS InvestmentDate, i.initial_value AS InitialValue,
        b.name AS Benchmark, i.valuation_type AS ValuationType, i.notes AS Notes FROM investments i LEFT JOIN benchmarks b ON b.id=i.benchmark_id ORDER BY i.id""")
    out["Valuations"] = q("SELECT i.name AS Investment, v.val_date AS Date, v.value AS Value, v.source AS Source FROM valuations v JOIN investments i ON i.id=v.investment_id ORDER BY i.id, v.val_date")
    out["CashFlows"] = q("SELECT i.name AS Investment, c.flow_date AS Date, c.flow_type AS Type, c.amount AS Amount, c.notes AS Notes FROM cashflows c JOIN investments i ON i.id=c.investment_id ORDER BY i.id, c.flow_date")
    out["BenchmarkPrices"] = q("SELECT b.name AS Benchmark, p.price_date AS Date, p.value AS Value FROM bench_prices p JOIN benchmarks b ON b.id=p.benchmark_id ORDER BY b.id, p.price_date")
    out["FX_Rates"] = q("SELECT currency AS Currency, rate_date AS Date, usd_per_unit AS USD_per_unit FROM fx_rates ORDER BY currency, rate_date")
    out["RegionBenchmarks"] = q("SELECT r.region AS Region, b.name AS Benchmark FROM region_benchmarks r JOIN benchmarks b ON b.id=r.benchmark_id ORDER BY r.region")
    for k in out:
        if out[k].empty:
            out[k] = pd.DataFrame(columns=TEMPLATE_SPECS[k]["cols"])
    return out


def export_database_xlsx(db: Database, path: str | Path):
    sheets = export_database_sheets(db)
    with pd.ExcelWriter(str(path), engine="openpyxl") as xw:
        for k in IMPORT_ORDER:
            sheets[k].to_excel(xw, sheet_name=k, index=False)
            _style_header(xw.sheets[k], len(sheets[k].columns))


# ---- market-data providers --------------------------------------------------
def parse_yahoo_chart(js: Dict[str, Any]) -> List[Tuple[D, float]]:
    res = js["chart"]["result"]
    if not res:
        raise ValueError((js["chart"].get("error") or {}).get("description", "no data returned"))
    r = res[0]
    ts = r.get("timestamp") or []
    cl = r["indicators"]["quote"][0].get("close") or []
    rows = [(dt.datetime.fromtimestamp(t, dt.timezone.utc).date(), float(c)) for t, c in zip(ts, cl) if c is not None]
    if not rows:
        raise ValueError("no closing prices returned")
    return rows


def month_end_observations(rows: List[Tuple[D, float]]) -> List[Tuple[D, float]]:
    """Reduce daily observations to the LAST observation in each month (+ the latest observation)."""
    last: Dict[Tuple[int, int], Tuple[D, float]] = {}
    for d, v in sorted(rows):
        last[(d.year, d.month)] = (d, v)
    return sorted(last.values())


def parse_alpha_vantage(js: Dict[str, Any]) -> List[Tuple[D, float]]:
    ts = js.get("Monthly Time Series")
    if not ts:
        raise ValueError(js.get("Note") or js.get("Information") or js.get("Error Message") or "no data returned")
    return sorted((parse_date(d), float(v["4. close"])) for d, v in ts.items())


def _http_json(url: str, timeout: int = 25) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (PortfolioAnalytics)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Download failed ({e}). Use the manual import template instead.") from e


def fetch_series(symbol: str, start: D, provider: str = "Yahoo", api_key: str = "") -> List[Tuple[D, float]]:
    if provider.lower().startswith("alpha"):
        if not api_key:
            raise RuntimeError("Alpha Vantage needs an API key (Settings > api_key)")
        url = ("https://www.alphavantage.co/query?function=TIME_SERIES_MONTHLY&symbol=" + urllib.parse.quote(symbol) + "&apikey=" + api_key)
        rows = parse_alpha_vantage(_http_json(url))
    else:
        p1 = int(dt.datetime.combine(start - dt.timedelta(days=10), dt.time()).replace(tzinfo=dt.timezone.utc).timestamp())
        p2 = int(dt.datetime.now(dt.timezone.utc).timestamp()) + 86400
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?period1={p1}&period2={p2}&interval=1d&events=history")
        rows = month_end_observations(parse_yahoo_chart(_http_json(url)))
    return [(d, v) for d, v in rows if d >= start - dt.timedelta(days=40)]


def fetchable(benchmark: Dict[str, Any]) -> bool:
    """True when a free data feed can be asked for this benchmark."""
    return (benchmark.get("provider") or "").lower() != "manual" and bool(benchmark.get("symbol"))


def fetch_benchmark(db: Database, bid: int, start: D) -> int:
    b = db.rows("SELECT * FROM benchmarks WHERE id=?", (bid,))[0]
    if not fetchable(b):
        raise RuntimeError(f"'{b['name']}' is a manual-import benchmark (no free data feed). Use Benchmarks > Import prices.")
    rows = fetch_series(b["symbol"], start, b["provider"], db.get("api_key"))
    return store_benchmark_prices(db, bid, rows, f"{b['provider']} {dt.date.today().isoformat()}")


def fx_symbol(ccy: str) -> Tuple[str, bool]:
    """Yahoo symbol for a currency and whether it is quoted directly in USD per unit."""
    direct = ccy in ("EUR", "GBP", "AUD", "NZD")
    return (f"{ccy}USD=X" if direct else f"USD{ccy}=X"), direct


def store_benchmark_prices(db: Database, bid: int, rows: List[Tuple[D, float]], source: str) -> int:
    ins, upd, _ = db.bulk_series("bench_prices", "benchmark_id", "price_date", "value",
                                 [(bid, d.isoformat(), v) for d, v in rows if v and v > 0], True, source)
    db.conn.execute("UPDATE benchmarks SET last_fetch=? WHERE id=?", (dt.datetime.now().isoformat(timespec="seconds"), bid))
    db.conn.commit()
    return ins + upd


def store_fx_rates(db: Database, ccy: str, rows: List[Tuple[D, float]], direct: bool, source: str) -> int:
    """Store downloaded quotes as USD per unit (indirect quotes are inverted)."""
    ins, upd, _ = db.bulk_series("fx_rates", "currency", "rate_date", "usd_per_unit",
                                 [(ccy, d.isoformat(), v if direct else 1.0 / v) for d, v in rows if v and v > 0], True, source)
    return ins + upd


# ---- sample portfolio (SYNTHETIC - clearly labelled) ---------------------------
SAMPLE_TAG = " [SAMPLE DATA]"


def load_sample_data(db: Database, seed: int = 2024) -> None:
    """Populate a demonstration portfolio. All prices/valuations/FX are SYNTHETIC random paths
    (labelled 'SAMPLE-SYNTHETIC'); they are NOT market data."""
    rng = np.random.default_rng(seed)
    db.clear_portfolio_data()
    months = month_ends_between(D(2022, 12, 31), D(2026, 11, 30))
    n = len(months)
    S = "SAMPLE-SYNTHETIC"

    bms = {  # key: (name, symbol, ccy, mu, vol, start level, quarterly?)
        "gold": ("LBMA Gold Price PM (USD)", "LBMA_GOLD_PM", "USD", .10, .15, 1800, False),
        "spx": ("S&P 500", "^GSPC", "USD", .11, .15, 3840, False),
        "acwi": ("MSCI ACWI", "MSCI_ACWI", "USD", .09, .14, 650, False),
        "stoxx": ("STOXX Europe 600", "^STOXX", "EUR", .06, .15, 430, False),
        "nifty": ("NIFTY 50", "^NSEI", "INR", .12, .16, 18100, False),
        "nikkei": ("Nikkei 225", "^N225", "JPY", .10, .17, 26100, False),
        "gcc": ("S&P GCC Composite", "SPGCC", "USD", .07, .14, 150, False),
        "agg": ("Bloomberg US Aggregate Bond Index", "LBUSTRUU", "USD", .03, .05, 2100, False),
        "epra": ("FTSE EPRA Nareit Developed", "EPRA_DEV", "USD", .05, .17, 3300, False),
        "pe": ("Cambridge Associates Private Equity Index", "CA_PE", "USD", .10, .08, 1000, True),
        "hfri": ("HFRI Fund Weighted Composite Index", "HFRI_FWC", "USD", .05, .06, 1400, False),
        "dl": ("Cliffwater Direct Lending Index", "CDLI", "USD", .08, .03, 300, False),
        "tbill": ("ICE BofA US 3M T-Bill Index", "USD_3M_TBILL", "USD", .04, .002, 100, False),
    }
    bid, brets = {}, {}
    for k, (nm, sym, ccy, mu, vol, lvl, q) in bms.items():
        r = rng.normal(mu / 12, vol / math.sqrt(12), n)
        brets[k] = r
        bid[k] = db.insert("benchmarks", {"name": nm + SAMPLE_TAG, "symbol": sym, "currency": ccy, "provider": "Manual",
                                          "notes": "SYNTHETIC demonstration data - not market data"}, commit=False)
        px, rows = lvl, []
        for i, d in enumerate(months):
            px *= 1 + r[i]
            if not q or d.month in (3, 6, 9, 12):
                rows.append((bid[k], d.isoformat(), round(px, 4), S))
        db.bulk_series("bench_prices", "benchmark_id", "price_date", "value", rows, True, S)

    fxspec = {"EUR": (1.07, .07), "JPY": (1 / 131.0, .09), "INR": (1 / 82.5, .03), "AED": (1 / 3.6725, 0.0), "SAR": (1 / 3.75, 0.0)}
    rows = []
    for c, (lvl, vol) in fxspec.items():
        px = lvl
        for d in months:
            px *= 1 + (rng.normal(0, vol / math.sqrt(12)) if vol else 0.0)
            rows.append((c, d.isoformat(), round(px, 8), S))
    db.bulk_series("fx_rates", "currency", "rate_date", "usd_per_unit", rows, True, S)

    # name, class, sub, country, ccy, sector, start, init, bm, beta, alpha_ann, te_ann, type, quarterly, flows
    specs = [
        ("Physical Gold Bullion", "Gold & Precious Metals", "Bullion", "Global", "USD", "Commodities", D(2022, 12, 31), 800000, "gold", 1.0, 0.0, .02, "market", False, [(14, 'c', .1)]),
        ("US Large Cap Equity Fund", "Listed Equities", "US Large Cap", "United States", "USD", "Diversified", D(2022, 12, 31), 2000000, "spx", 1.0, .01, .02, "market", False, [(10, 'c', .08), (30, 'd', .02)]),
        ("European Equity Portfolio", "Listed Equities", "Europe Large Cap", "Germany", "EUR", "Diversified", D(2022, 12, 31), 1200000, "stoxx", 0.95, -.01, .03, "market", False, [(20, 'c', .10)]),
        ("India Growth Fund", "Mutual Funds & ETFs", "India Equity", "India", "INR", "Diversified", D(2022, 12, 31), 90000000, "nifty", 1.0, .02, .04, "market", False, [(18, 'c', .12), (40, 'w', .10)]),
        ("Japan Equity Trust", "Listed Equities", "Japan", "Japan", "JPY", "Industrials", D(2022, 12, 31), 150000000, "nikkei", 0.95, .0, .04, "market", False, []),
        ("GCC Equity Fund", "Listed Equities", "GCC", "United Arab Emirates", "AED", "Financials", D(2023, 3, 31), 3000000, "gcc", 1.1, .01, .04, "market", False, [(24, 'c', .15)]),
        ("Global Equity ETF", "Mutual Funds & ETFs", "Global Equity ETF", "Global", "USD", "Diversified", D(2022, 12, 31), 900000, "acwi", 1.0, -.002, .01, "market", False, [(12, 'c', .20), (36, 'd', .03)]),
        ("Asia Pacific Private Equity Fund I", "Unlisted Equities / Private Equity", "Buyout", "Singapore", "USD", "Private Equity", D(2022, 12, 31), 500000, "pe", 1.2, .02, .04, "manual", True, [(3, 'c', .30), (6, 'c', .25), (15, 'c', .20), (30, 'd', .15), (42, 'd', .15)]),
        ("Tech Venture Co-Invest", "Unlisted Equities / Private Equity", "Venture", "United States", "USD", "Technology", D(2023, 9, 30), 300000, "pe", 1.5, .0, .10, "manual", True, [(8, 'c', .25), (20, 'c', .25)]),
        ("Dubai Commercial Property", "Real Estate", "Commercial", "United Arab Emirates", "AED", "Real Estate", D(2022, 12, 31), 6000000, "epra", 0.5, .03, .03, "manual", True, [(2, 'd', .02), (6, 'd', .02), (10, 'd', .02), (14, 'd', .02), (18, 'd', .02), (22, 'd', .02), (26, 'd', .02), (30, 'd', .02), (34, 'd', .02), (38, 'd', .02), (42, 'd', .02), (46, 'd', .02)]),
        ("Global REIT Fund", "Real Estate", "REIT", "Global", "USD", "Real Estate", D(2023, 6, 30), 700000, "epra", 1.0, -.005, .02, "market", False, []),
        ("US Aggregate Bond Fund", "Bonds & Fixed Income", "Core Bond", "United States", "USD", "Fixed Income", D(2022, 12, 31), 1500000, "agg", 1.0, .003, .01, "market", False, [(16, 'c', .10)]),
        ("Saudi Sukuk Portfolio", "Bonds & Fixed Income", "Sukuk", "Saudi Arabia", "SAR", "Fixed Income", D(2022, 12, 31), 3000000, None, 0.5, .01, .02, "market", False, []),
        ("Macro Hedge Fund", "Hedge Funds & Private Credit", "Macro", "Global", "USD", "Hedge Fund", D(2022, 12, 31), 600000, "hfri", 1.0, .0, .03, "manual", False, []),
        ("Direct Lending Fund", "Hedge Funds & Private Credit", "Private Credit", "United States", "USD", "Private Credit", D(2024, 3, 31), 400000, "dl", 1.0, .0, .01, "manual", True, [(8, 'd', .02), (12, 'd', .02), (16, 'd', .02), (20, 'd', .02), (24, 'd', .02), (28, 'd', .02), (32, 'd', .02), (36, 'd', .02), (40, 'd', .02), (44, 'd', .02)]),
        ("Operating Cash", "Cash & Other Investments", "Cash", "United States", "USD", "Cash", D(2022, 12, 31), 400000, "tbill", 1.0, .0, .001, "market", False, [(22, 'd', .30)]),
        ("Lisbon Apartment", "Real Estate", "Residential", "Portugal", "EUR", "Real Estate", D(2022, 12, 31), 450000, "epra", 0.3, .02, .02, "manual", True, []),
    ]
    for (name, ac, sub, country, ccy, sector, start, init, bk, beta, alpha, te, vtype, quarterly, flows) in specs:
        db.ensure_asset_class(ac)
        iid = db.insert("investments", {"name": name, "asset_class": ac, "sub_class": sub, "country": country, "region": None,
                                        "currency": ccy, "sector": sector, "inv_date": start.isoformat(), "initial_value": init,
                                        "benchmark_id": bid[bk] if bk else None, "valuation_type": vtype,
                                        "notes": "SAMPLE DATA - synthetic"}, commit=False)
        fl = {k: (t, f) for k, t, f in flows}
        v = float(init)
        vrows, frows = [], []
        i0 = months.index(start)
        stale_cut = 6 if name == "Lisbon Apartment" else None   # deliberately stale valuation
        for i in range(i0 + 1, n):
            rb = brets[bk][i] if bk else rng.normal(0.045 / 12, 0.02 / math.sqrt(12))
            r = beta * rb + alpha / 12 + rng.normal(0, te / math.sqrt(12))
            v *= max(1 + r, 0.2)
            d = months[i]
            if i in fl:
                t, f = fl[i]
                amt = round(v * f, 2)
                if t == "c":
                    v += amt
                    frows.append((iid, d.isoformat(), "contribution", amt, ""))
                elif t == "d":
                    v -= amt
                    frows.append((iid, d.isoformat(), "distribution", amt, ""))
                else:
                    v -= amt
                    frows.append((iid, d.isoformat(), "withdrawal", amt, ""))
            if stale_cut and i > i0 + stale_cut:
                continue
            if quarterly and d.month not in (3, 6, 9, 12):
                continue
            vrows.append((iid, d.isoformat(), round(v, 2), S))
        db.bulk_series("valuations", "investment_id", "val_date", "value", vrows, True, S)
        for fr in frows:
            db.insert("cashflows", {"investment_id": fr[0], "flow_date": fr[1], "flow_type": fr[2], "amount": fr[3], "notes": "synthetic"}, commit=False)
        if name in ("US Large Cap Equity Fund", "Macro Hedge Fund", "Asia Pacific Private Equity Fund I"):
            db.insert("cashflows", {"investment_id": iid, "flow_date": D(2023, 12, 31).isoformat(), "flow_type": "fee", "amount": round(init * 0.01, 2), "notes": "annual management fee (embedded in valuation)"}, commit=False)
    targets = {"Gold & Precious Metals": .05, "Listed Equities": .30, "Unlisted Equities / Private Equity": .10, "Real Estate": .12,
               "Bonds & Fixed Income": .18, "Mutual Funds & ETFs": .15, "Hedge Funds & Private Credit": .07, "Cash & Other Investments": .03}
    cb = {"Gold & Precious Metals": "gold", "Listed Equities": "acwi", "Unlisted Equities / Private Equity": "pe", "Real Estate": "epra",
          "Bonds & Fixed Income": "agg", "Mutual Funds & ETFs": "acwi", "Hedge Funds & Private Credit": "hfri", "Cash & Other Investments": "tbill"}
    for nm, w in targets.items():
        db.conn.execute("UPDATE asset_classes SET target_weight=?, benchmark_id=? WHERE name=?", (w, bid[cb[nm]], nm))
    for rg, k in {"North America": "spx", "Europe": "stoxx", "Asia Pacific": "nikkei", "GCC": "gcc", "Asia – Other": "nifty", "Other / Global": "acwi"}.items():
        db.conn.execute("INSERT OR REPLACE INTO region_benchmarks(region, benchmark_id) VALUES(?,?)", (rg, bid[k]))
    db.set("reporting_currency", "USD")
    db.audit("SAMPLE", "database", "-", None, None, "synthetic sample portfolio loaded")
    db.conn.commit()


def make_samples(folder: str | Path) -> List[Path]:
    """Write sample data workbook + import templates (xlsx and CSV) into a folder."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    db = Database(":memory:")
    load_sample_data(db)
    p1 = folder / "sample_portfolio_data.xlsx"
    export_database_xlsx(db, p1)
    p2 = folder / "import_template.xlsx"
    write_template_workbook(p2)
    write_template_csvs(folder / "csv_templates")
    db.close()
    return [p1, p2, folder / "csv_templates"]



# --------------------------------------------------------------------------
# 6. CHARTS AND REPORT WRITERS
# --------------------------------------------------------------------------
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402

THEMES: Dict[str, Dict[str, Any]] = {
    "Corporate Blue": dict(mode="light", bg="#E8EEF6", panel="#FFFFFF", fg="#0F2742", muted="#5B6B7F", accent="#1F4E8C",
                           header="#1F3A5F", header_fg="#FFFFFF", pos="#1E8E3E", neg="#C62828", grid="#D3DCE8",
                           series=["#1F4E8C", "#4F81BD", "#7FA8D9", "#C9A227", "#2A9D8F", "#8E5EA2", "#E07A5F", "#6C757D"],
                           sel="#CFE0F5"),
    "Professional Light": dict(mode="light", bg="#F6F6F4", panel="#FFFFFF", fg="#222222", muted="#6B6B6B", accent="#2E7D6B",
                               header="#2F3E46", header_fg="#FFFFFF", pos="#2E7D32", neg="#B71C1C", grid="#E3E3DF",
                               series=["#2E7D6B", "#52796F", "#84A98C", "#CAD2C5", "#B08968", "#7F5539", "#6D6875", "#B5838D"],
                               sel="#DDEBE4"),
    "Modern Dark": dict(mode="dark", bg="#12161C", panel="#1B222C", fg="#E6EBF2", muted="#8B98A9", accent="#4DA3FF",
                        header="#243044", header_fg="#E6EBF2", pos="#3DDC84", neg="#FF6B6B", grid="#2C3645",
                        series=["#4DA3FF", "#9B8CFF", "#3DDC84", "#FFB86B", "#FF6B9D", "#5CE1E6", "#C3E88D", "#8B98A9"],
                        sel="#2B3B55"),
}


def theme_of(name: str) -> Dict[str, Any]:
    return THEMES.get(name, THEMES["Corporate Blue"])


def _style_ax(ax, th, title=None):
    ax.set_facecolor(th["panel"])
    for sp in ax.spines.values():
        sp.set_color(th["grid"])
    ax.tick_params(colors=th["muted"], labelsize=7)
    ax.xaxis.label.set_color(th["muted"])
    ax.yaxis.label.set_color(th["muted"])
    ax.grid(True, color=th["grid"], linewidth=0.5, alpha=0.8)
    ax.set_axisbelow(True)
    if title:
        ax.set_title(title, color=th["fg"], fontsize=9, fontweight="bold", loc="left")


def _fig(th, size=(4.6, 3.1), dpi=100):
    f = Figure(figsize=size, dpi=dpi, facecolor=th["panel"])
    return f


def _short(s: str, n: int = 22) -> str:
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"


def _pct_axis(ax, axis="y"):
    from matplotlib.ticker import FuncFormatter
    target = ax.yaxis if axis == "y" else ax.xaxis

    def label(v, _pos=None):
        # decided at draw time, when Matplotlib has settled on the tick positions
        ticks = target.get_majorticklocs()
        dp = next((d for d in (0, 1) if all(abs(t * 100 - round(t * 100, d)) < 1e-7 for t in ticks)), 2)
        return "0%" if round(v * 100, dp) == 0 else f"{v * 100:.{dp}f}%"
    target.set_major_formatter(FuncFormatter(label))


def _empty(fig, th, title, msg="Insufficient data"):
    ax = fig.add_subplot(111)
    _style_ax(ax, th, title)
    ax.text(0.5, 0.5, msg, ha="center", va="center", color=th["muted"], transform=ax.transAxes)
    ax.set_xticks([])
    ax.set_yticks([])
    return fig, []


def chart_pie(an, th, key: str, title: str, size=(4.6, 3.1)):
    fig = _fig(th, size)
    df = an["alloc"][key] if key in an["alloc"] else None
    if df is None or df.empty or df["value"].sum() <= 0:
        return _empty(fig, th, title)
    ax = fig.add_subplot(111)
    ax.set_facecolor(th["panel"])
    d = df[df["value"] > 0]
    cols = [th["series"][i % len(th["series"])] for i in range(len(d))]
    wedges, _ = ax.pie(d["value"], colors=cols, startangle=90, counterclock=False, wedgeprops=dict(width=0.42, edgecolor=th["panel"]))
    ax.set_title(title, color=th["fg"], fontsize=9, fontweight="bold", loc="left")
    ax.legend(wedges, [f"{_short(n, 20)}  {w:.1%}" for n, w in zip(d[key], d["weight"])], loc="center left",
              bbox_to_anchor=(0.92, 0.5), fontsize=6.5, frameon=False, labelcolor=th["fg"])
    fig.subplots_adjust(left=0.02, right=0.62, top=0.88, bottom=0.04)
    hover = [(w, f"{n}\n{an['rep']} {v:,.0f} ({wt:.1%})") for w, n, v, wt in zip(wedges, d[key], d["value"], d["weight"])]
    return fig, hover


def chart_hbar(an, th, df, labelcol, valcol, title, top=12, size=(4.6, 3.1), pct=True):
    fig = _fig(th, size)
    d = df.dropna(subset=[valcol])
    if d.empty:
        return _empty(fig, th, title)
    d = d.reindex(d[valcol].abs().sort_values(ascending=False).index).head(top).iloc[::-1]
    ax = fig.add_subplot(111)
    _style_ax(ax, th, title)
    cols = [th["pos"] if v >= 0 else th["neg"] for v in d[valcol]] if valcol != "weight" and valcol != "Weight" else [th["accent"]] * len(d)
    bars = ax.barh([_short(x) for x in d[labelcol]], d[valcol], color=cols, height=0.65)
    if pct:
        _pct_axis(ax, "x")
    ax.tick_params(axis="y", labelsize=6.5)
    fig.subplots_adjust(left=0.38, right=0.96, top=0.9, bottom=0.12)
    hover = [(b, f"{n}\n{v:.2%}" if pct else f"{n}\n{v:,.0f}") for b, n, v in zip(bars, d[labelcol], d[valcol])]
    return fig, hover


def chart_grouped(an, th, df, labelcol, c1, c2, title, l1="Actual", l2="Benchmark", size=(4.6, 3.1)):
    fig = _fig(th, size)
    d = df.copy()
    if d.empty or d[c1].dropna().empty:
        return _empty(fig, th, title)
    ax = fig.add_subplot(111)
    _style_ax(ax, th, title)
    x = np.arange(len(d))
    w = 0.38
    b1 = ax.bar(x - w / 2, d[c1].astype(float).fillna(0), w, color=th["accent"], label=l1)
    b2 = ax.bar(x + w / 2, d[c2].astype(float).fillna(0), w, color=th["series"][3], label=l2)
    ax.set_xticks(x)
    ax.set_xticklabels([_short(n, 14) for n in d[labelcol]], rotation=35, ha="right", fontsize=6.5)
    _pct_axis(ax)
    ax.axhline(0, color=th["muted"], linewidth=0.6)
    ax.legend(fontsize=6.5, frameon=False, labelcolor=th["fg"], loc="best")
    fig.subplots_adjust(left=0.13, right=0.97, top=0.9, bottom=0.30)
    hover = []
    for bars, col, lab in ((b1, c1, l1), (b2, c2, l2)):
        for b, n, v in zip(bars, d[labelcol], d[col]):
            hover.append((b, f"{n}\n{lab}: {'n/a' if pd.isna(v) else f'{v:.2%}'}"))
    return fig, hover


def chart_monthly_quarterly(an, th, size=(4.6, 3.1)):
    fig = _fig(th, size)
    mon = an["monthly"]["port"].dropna() if "monthly" in an and len(an["monthly"]) else pd.Series(dtype=float)
    if mon.empty:
        return _empty(fig, th, "Monthly & Quarterly Returns")
    m = mon.tail(24)
    ax = fig.add_subplot(211)
    _style_ax(ax, th, "Monthly Returns (last 24)")
    bars = ax.bar(range(len(m)), m.values, color=[th["pos"] if v >= 0 else th["neg"] for v in m.values])
    ax.set_xticks(range(0, len(m), 3))
    ax.set_xticklabels([d.strftime("%b %y") for d in m.index[::3]], fontsize=6)
    _pct_axis(ax)
    q = an["quarterly"].tail(12)
    ax2 = fig.add_subplot(212)
    _style_ax(ax2, th, "Quarterly Returns")
    qb = ax2.bar(range(len(q)), q.values, color=[th["pos"] if v >= 0 else th["neg"] for v in q.values])
    ax2.set_xticks(range(len(q)))
    ax2.set_xticklabels(list(q.index), fontsize=6, rotation=30)
    _pct_axis(ax2)
    fig.subplots_adjust(left=0.12, right=0.97, top=0.93, bottom=0.12, hspace=0.75)
    hover = [(b, f"{d.strftime('%b %Y')}\n{v:.2%}") for b, d, v in zip(bars, m.index, m.values)]
    hover += [(b, f"{k}\n{v:.2%}") for b, k, v in zip(qb, q.index, q.values)]
    return fig, hover


def chart_port_vs_bm(an, th, size=(4.6, 3.1)):
    fig = _fig(th, size)
    mon = an.get("monthly")
    if mon is None or mon.empty or mon["port"].dropna().empty:
        return _empty(fig, th, "Portfolio vs Weighted Benchmark (cumulative)")
    ax = fig.add_subplot(111)
    _style_ax(ax, th, "Portfolio vs Weighted Benchmark (cumulative)")
    p = (1 + mon["port"].fillna(0)).cumprod() - 1
    ln1, = ax.plot(mon.index, p.values, color=th["accent"], linewidth=1.8, label="Portfolio (TWR)")
    hov = [(ln1, "Portfolio (TWR)")]
    if mon["bm"].notna().any():
        b = (1 + mon["bm"].fillna(0)).cumprod() - 1
        ln2, = ax.plot(mon.index, b.values, color=th["series"][3], linewidth=1.6, linestyle="--", label="Weighted benchmark")
        hov.append((ln2, "Weighted benchmark"))
    _pct_axis(ax)
    ax.legend(fontsize=6.5, frameon=False, labelcolor=th["fg"])
    fig.autofmt_xdate(rotation=0, ha="center")
    fig.subplots_adjust(left=0.13, right=0.97, top=0.9, bottom=0.14)
    return fig, []


def chart_history(an, th, size=(4.6, 3.1)):
    fig = _fig(th, size)
    h = an.get("history_class")
    if h is None or h.empty:
        return _empty(fig, th, "Historical Portfolio Value")
    ax = fig.add_subplot(111)
    _style_ax(ax, th, f"Historical Portfolio Value ({an['rep']})")
    cols = [c for c in h.columns if c != "Total"]
    ax.stackplot(h.index, [h[c].values for c in cols], labels=[_short(c, 18) for c in cols],
                 colors=[th["series"][i % len(th["series"])] for i in range(len(cols))], alpha=0.9)
    ax.yaxis.set_major_formatter(lambda x, p: f"{x / 1e6:.1f}M")
    ax.legend(fontsize=5.5, frameon=False, labelcolor=th["fg"], loc="upper left", ncol=2)
    fig.autofmt_xdate(rotation=0, ha="center")
    fig.subplots_adjust(left=0.13, right=0.97, top=0.9, bottom=0.14)
    return fig, []


CHART_BUILDERS: Dict[str, Callable] = {
    "Asset Class Allocation": lambda an, th, s=(4.6, 3.1): chart_pie(an, th, "asset_class", "Asset Class Allocation", s),
    "Geographical Allocation": lambda an, th, s=(4.6, 3.1): chart_pie(an, th, "region", "Geographical Allocation", s),
    "Investment Allocation": lambda an, th, s=(4.6, 3.1): chart_hbar(an, th, an["alloc_inv"], "Investment", "Weight", "Individual Investment Allocation", 12, s),
    "Monthly & Quarterly Returns": lambda an, th, s=(4.6, 3.1): chart_monthly_quarterly(an, th, s),
    "Portfolio vs Benchmark": lambda an, th, s=(4.6, 3.1): chart_port_vs_bm(an, th, s),
    "Asset Class vs Benchmark": lambda an, th, s=(4.6, 3.1): chart_grouped(an, th, an["classes"], "Name", "TWR", "Weighted Benchmark", "Asset Class vs Benchmark (" + an["period_label"] + ")", "Asset class", "Weighted benchmark", s),
    "Geographical Performance": lambda an, th, s=(4.6, 3.1): chart_grouped(an, th, an["regions"], "Name", "TWR", "Weighted Benchmark", "Geographical Performance (" + an["period_label"] + ")", "Region", "Weighted benchmark", s),
    "Investment Contribution": lambda an, th, s=(4.6, 3.1): chart_hbar(an, th, an["investments"], "Investment", "Contribution", "Contribution to Return (" + an["period_label"] + ")", 12, s),
    "Historical Performance": lambda an, th, s=(4.6, 3.1): chart_history(an, th, s),
}


def render_png(fig: Figure, dpi: int = 160) -> bytes:
    buf = io.BytesIO()
    FigureCanvasAgg(fig)
    fig.savefig(buf, format="png", dpi=dpi, facecolor=fig.get_facecolor())
    return buf.getvalue()


# ---- generic table helpers -----------------------------------------------------
_PCT_KEYS = ("weight", "return", "twr", "hpr", "xirr", "contribution", "deviation", "excess", "annualised", "target",
             "fx effect", "volatility", "drawdown", "alpha", "tracking", "selection", "allocation", "interaction", "total effect",
             "change", "top1", "top3", "top5", "benchmark")
_RATIO_KEYS = ("sharpe", "sortino", "beta", "information ratio", "correlation", "hhi", "effective n")
_INT_KEYS = ("months", "investments", "id", "n")


def guess_fmt(col: str, series: Optional[pd.Series] = None) -> str:
    c = col.lower()
    if series is not None and not pd.api.types.is_numeric_dtype(series):
        if series.dropna().map(lambda v: isinstance(v, (dt.date,))).all() and len(series.dropna()):
            return "date"
        return "text"
    if c in _INT_KEYS:
        return "int"
    if "date" in c or c in ("from", "to"):
        return "date"
    if "per unit" in c or "per_unit" in c:
        return "rate"
    if c.endswith(" wt"):
        return "pct"
    if any(k in c for k in _RATIO_KEYS):
        return "ratio"
    if any(k in c for k in _PCT_KEYS) and "value" not in c and "flows" not in c:
        return "pct"
    return "num"


def col_formats(df: pd.DataFrame, cols: List[str]) -> Dict[str, str]:
    """Display format per column; df.attrs['fmt'] overrides the name-based guess."""
    over = df.attrs.get("fmt", {})
    return {c: over.get(c) or guess_fmt(c, df[c]) for c in cols}


def cell_fmt(row, col: str, fmt: str) -> str:
    """Tables such as Year-on-Year mix percentages and amounts: the row's 'Kind' decides."""
    if col in ("Current", "Prior Year", "Change") and "Kind" in row:
        return row["Kind"]
    return fmt


def fv(x: Any, fmt: str) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)) or (x is pd.NaT):
        return ""
    try:
        if fmt == "pct":
            return f"{x * 100:.2f}%"
        if fmt == "num":
            return f"{x:,.0f}"
        if fmt == "ratio":
            return f"{x:.2f}"
        if fmt == "rate":
            return f"{x:,.6f}"
        if fmt == "price":
            return f"{x:,.2f}"
        if fmt == "int":
            return f"{int(x)}"
        if fmt == "date":
            return x.isoformat() if hasattr(x, "isoformat") else str(x)
    except (TypeError, ValueError):
        pass
    return str(x)


# ---- sections -------------------------------------------------------------------
REPORT_SECTIONS = [
    ("exec", "1. Executive Portfolio Report (cover, KPIs, summary)"),
    ("investments", "2. Individual Investment Performance"),
    ("classes", "3. Asset Class Performance"),
    ("geo", "4. Geographical Performance"),
    ("inv_vs_bm", "5. Investment vs Benchmark"),
    ("class_vs_bm", "6. Asset Class vs Benchmark"),
    ("port_vs_bm", "7. Portfolio vs Weighted Benchmark"),
    ("yoy", "8. Year-on-Year Comparison"),
    ("allocation", "9. Asset Allocation"),
    ("attribution", "10. Performance Attribution"),
    ("risk", "11. Risk and Return Analysis"),
    ("currency", "12. Currency Exposure"),
    ("history", "13. Historical Portfolio Valuation"),
    ("commentary", "Commentary"),
    ("quality", "Data Quality & Benchmark Sources"),
]
SECTION_KEYS = [k for k, _ in REPORT_SECTIONS]


def benchmark_sources(an) -> pd.DataFrame:
    eng = an["engine"]
    rows = []
    used = {m["benchmark_id"] for m in eng.meta.values() if m["benchmark_id"]}
    for bid in used:
        s = eng.bm.get(bid)
        if not s:
            continue
        age = eng.bm_age_days(bid, eng.as_of)
        srcs = eng.db.rows("SELECT DISTINCT source FROM bench_prices WHERE benchmark_id=?", (bid,))
        rows.append({"Benchmark": s.name, "Symbol": s.symbol, "Currency": s.ccy, "Provider": s.provider,
                     "Source tag(s)": ", ".join(sorted(str(r["source"]) for r in srcs if r["source"])) or "-",
                     "Observations": len(s.dates), "First date": s.dates[0] if s.dates else None,
                     "Last date": s.dates[-1] if s.dates else None,
                     "Status": "NO DATA" if not s.dates else ("STALE" if age is not None and age > float(eng.s["bm_stale_days"]) else "ok")})
    return pd.DataFrame(rows)


def section_tables(an: Dict[str, Any], key: str) -> List[Tuple[str, pd.DataFrame, Optional[str]]]:
    """(title, dataframe, chart-name|None) per section - shared by Excel and PDF writers."""
    inv, cls, reg = an["investments"], an["classes"], an["regions"]
    T: List[Tuple[str, pd.DataFrame, Optional[str]]] = []
    if key == "investments":
        c = ["Investment", "Asset Class", "Sub-Class", "Country", "Region", "Currency", "Valuation", "Start Value", "Net Flows", "Gain/Loss",
             "End Value", "Start Weight", "Weight", "HPR", "TWR", "XIRR (ann.)", "Annualised", "Contribution", "Flags"]
        T.append((f"Individual Investment Performance - {an['period_label']}", inv[c], "Investment Contribution"))
    elif key == "classes":
        c = ["Name", "Investments", "Start Value", "Net Flows", "Gain/Loss", "Income", "End Value", "Weight", "Target Weight", "Deviation",
             "HPR", "TWR", "XIRR (ann.)", "Annualised", "Contribution"]
        T.append((f"Asset Class Performance - {an['period_label']}", cls[c].rename(columns={"Name": "Asset Class"}), "Asset Class Allocation"))
    elif key == "geo":
        c = ["Name", "Investments", "Start Value", "End Value", "Gain/Loss", "Weight", "TWR", "XIRR (ann.)", "Weighted Benchmark",
             "Excess vs Weighted BM", "Assigned Benchmark", "Assigned BM Return", "Excess vs Assigned BM", "Contribution"]
        T.append((f"Geographical Performance - {an['period_label']}", reg[c].rename(columns={"Name": "Region"}), "Geographical Performance"))
    elif key == "inv_vs_bm":
        c = ["Investment", "Asset Class", "Benchmark", "TWR", "Benchmark Return", "Excess Return", "Contribution", "Benchmark Contribution", "Flags"]
        T.append((f"Investment vs Benchmark - {an['period_label']}", inv[c], None))
    elif key == "class_vs_bm":
        c = ["Name", "TWR", "Assigned Benchmark", "Assigned BM Return", "Excess vs Assigned BM", "Weighted Benchmark", "Excess vs Weighted BM", "Contribution", "Benchmark Contribution"]
        T.append((f"Asset Class vs Benchmark - {an['period_label']}", cls[c].rename(columns={"Name": "Asset Class"}), "Asset Class vs Benchmark"))
    elif key == "port_vs_bm":
        T.append(("Portfolio vs Weighted Benchmark - all periods", an["periods"].drop(columns=["HPR"]), "Portfolio vs Benchmark"))
        T.append(("Calendar-year returns", an["annual_table"], None))
        T.append(("Quarterly returns", an["quarterly_table"], None))
    elif key == "yoy":
        y = an["yoy"]
        T.append((f"Year-on-Year Comparison: {an['a']}..{an['b']} vs {an['yoy_range'][0]}..{an['yoy_range'][1]}", y, None))
        T.append(("Asset class: current vs prior year", an["yoy_classes"], None))
    elif key == "allocation":
        for by, ttl in (("asset_class", "Asset Class"), ("region", "Region"), ("currency", "Currency"), ("sector", "Sector")):
            T.append((f"Allocation by {ttl}", an["alloc"][by].rename(columns={by: ttl, "value": "Value", "n": "Investments", "weight": "Weight"}),
                      "Asset Class Allocation" if by == "asset_class" else ("Geographical Allocation" if by == "region" else None)))
        T.append(("Allocation by Investment", an["alloc_inv"], "Investment Allocation"))
        if len(an["rebalance"]):
            T.append(("Target allocation and rebalancing", an["rebalance"], None))
        cn = an["concentration"]
        T.append(("Concentration", pd.DataFrame([{"Level": "Investments", "HHI": cn["investments"]["hhi"], "Effective N": cn["investments"]["effective_n"],
                                                  "Top1": cn["investments"]["top1"], "Top3": cn["investments"]["top3"], "Top5": cn["investments"]["top5"]},
                                                 {"Level": "Asset classes", "HHI": cn["asset_classes"]["hhi"], "Effective N": cn["asset_classes"]["effective_n"],
                                                  "Top1": cn["asset_classes"]["top1"], "Top3": cn["asset_classes"]["top3"], "Top5": cn["asset_classes"]["top5"]}]), None))
    elif key == "attribution":
        T.append(("Contribution to portfolio return by asset class", an["attribution_class"].rename(columns={"Name": "Asset Class"}), None))
        T.append(("Contribution to portfolio return by investment (excess = actual - benchmark contribution)", an["attribution_inv"], "Investment Contribution"))
        bf = an["brinson"]
        if bf:
            rows = [{"Asset Class": r["segment"], "Portfolio Wt": r["wp"], "Target Wt": r["wb"], "Portfolio Return": r["rp"], "Benchmark Return": r["rb"],
                     "Allocation Effect": r["allocation"], "Selection Effect": r["selection"], "Interaction Effect": r["interaction"], "Total Effect": r["total"]} for r in bf["rows"]]
            rows.append({"Asset Class": "TOTAL", "Allocation Effect": bf["allocation"], "Selection Effect": bf["selection"], "Interaction Effect": bf["interaction"], "Total Effect": bf["active"]})
            T.append(("Brinson-Fachler attribution vs target allocation (single period, beginning weights, arithmetic)", pd.DataFrame(rows), None))
    elif key == "risk":
        r = an["risk"]
        if r.get("insufficient"):
            T.append(("Portfolio risk metrics", pd.DataFrame([{"Metric": "Status", "Value": f"Insufficient history: {r['n']} of {r['min_months']} monthly observations"}]), None))
        else:
            lab = [("Months of data", "n"), ("Annualised return (monthly TWR)", "ann_return"), ("Volatility (ann.)", "volatility"), ("Sharpe ratio", "sharpe"),
                   ("Sortino ratio", "sortino"), ("Downside deviation (ann.)", "downside_dev"), ("Maximum drawdown", "max_drawdown"), ("Beta vs weighted benchmark", "beta"),
                   ("Alpha (ann.)", "alpha"), ("Correlation vs benchmark", "correlation"), ("Tracking error (ann.)", "tracking_error"), ("Information ratio", "information_ratio")]
            rows = []
            for l, k in lab:
                v = r.get(k)
                f = "int" if k == "n" else "pct" if k in ("ann_return", "volatility", "downside_dev", "max_drawdown", "alpha", "tracking_error") else "ratio"
                rows.append({"Metric": l, "Value": fv(v, f) if v is not None else "n/a (insufficient benchmark history)"})
            T.append((f"Portfolio risk metrics (monthly returns; risk-free {an['engine'].rf:.2%} assumption)", pd.DataFrame(rows), None))
        T.append(("Risk by asset class", an["risk_classes"], None))
        if len(an["corr"]):
            cm = an["corr"].reset_index().rename(columns={"index": "Asset Class"})
            cm.attrs["fmt"] = {c: "ratio" for c in an["corr"].columns}
            T.append(("Correlation matrix of asset-class monthly returns", cm, None))
    elif key == "currency":
        cur = an["alloc"]["currency"].rename(columns={"currency": "Currency", "value": "Value", "n": "Investments", "weight": "Weight"})
        T.append((f"Currency exposure (reporting currency {an['rep']})", cur, None))
        T.append(("Return by currency of denomination", an["currencies"][["Name", "Investments", "End Value", "Weight", "TWR", "Contribution"]].rename(columns={"Name": "Currency"}), None))
        fx = inv[inv["Currency"] != an["rep"]][["Investment", "Currency", "End Value", "TWR", "FX Effect"]]
        T.append(("FX effect by investment (reporting-currency TWR minus local-currency TWR)", fx, None))
        T.append(("Sector exposure", an["alloc"]["sector"].rename(columns={"sector": "Sector", "value": "Value", "n": "Investments", "weight": "Weight"}), None))
    elif key == "history":
        h = an["history_class"].copy()
        h.insert(0, "Date", h.index)
        T.append((f"Historical portfolio valuation by asset class ({an['rep']}, month-end)", h.reset_index(drop=True), "Historical Performance"))
    elif key == "quality":
        q = pd.DataFrame(an["quality"], columns=["Severity", "Category", "Message"])
        if q.empty:
            q = pd.DataFrame([{"Severity": "OK", "Category": "-", "Message": "No data-quality issues detected"}])
        T.append(("Data-quality and missing-data warnings", q, None))
        T.append(("Benchmark data sources, dates and staleness", benchmark_sources(an), None))
    return T


def kpi_items(an) -> List[Tuple[str, str]]:
    k = an["kpis"]
    rep = an["rep"]
    return [("Total Portfolio Value", f"{rep} {fmt_num(k['Total Portfolio Value'])}"),
            ("Return Since Inception", fmt_pct(k["Total Portfolio Return (since inception)"])),
            ("Monthly Return", fmt_pct(k["Monthly Return"])), ("YTD Return", fmt_pct(k["YTD Return"])),
            ("1-Year Return", fmt_pct(k["1-Year Return"])),
            (f"Weighted Benchmark ({an['period_label']})", fmt_pct(k["Weighted Benchmark Return"])),
            (f"Portfolio ({an['period_label']})", fmt_pct(k["Selected-Period Return"])),
            ("Excess Return", fmt_pct(k["Excess Return"])), ("Investments", str(k["Number of Investments"]))]


# ---- Excel ----------------------------------------------------------------------
def write_excel(an: Dict[str, Any], path: str | Path, sections: List[str], title: str = "Portfolio Performance Report") -> Path:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference
    from openpyxl.chart.axis import ChartLines
    from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    if an.get("empty"):
        raise ValueError("No portfolio data to report")
    wb = Workbook()
    wb.remove(wb.active)
    HFILL = PatternFill("solid", fgColor="1F3A5F")
    HFONT = Font(bold=True, color="FFFFFF")
    thin = Side(style="thin", color="D0D7E2")
    FMT = {"pct": "0.00%", "num": "#,##0;[Red]-#,##0", "ratio": "0.00", "int": "0", "date": "yyyy-mm-dd", "text": "@",
           "rate": "#,##0.000000", "price": "#,##0.00"}
    GREEN, RED = Font(color="1E8E3E"), Font(color="C62828")
    info = f"{an['engine'].s['company']} | As at {an['as_of']} | Period {an['a']} to {an['b']} | Currency {an['rep']} | {an['basis']} basis | Generated {dt.datetime.now():%Y-%m-%d %H:%M}"

    def sheet(name):
        ws = wb.create_sheet(name[:31])
        ws["A1"] = title
        ws["A1"].font = Font(bold=True, size=15, color="1F3A5F")
        ws["A2"] = info
        ws["A2"].font = Font(italic=True, size=9, color="5B6B7F")
        ws.sheet_view.showGridLines = False
        return ws

    def put(ws, df, r0, heading, formulas=None, totals=None):
        """Write heading + table starting at r0; returns (next_row, header_row, first_data_row, last_data_row, letters)."""
        ws.cell(row=r0, column=1, value=heading).font = Font(bold=True, size=11, color="1F3A5F")
        hr = r0 + 1
        cols = [c for c in df.columns if c != "Kind"]
        letters = {c: get_column_letter(i + 1) for i, c in enumerate(cols)}
        fm = col_formats(df, cols)
        for j, c in enumerate(cols, 1):
            cell = ws.cell(row=hr, column=j, value=c)
            cell.fill, cell.font = HFILL, HFONT
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(j)].width = max(ws.column_dimensions[get_column_letter(j)].width or 0, min(max(11, len(str(c)) + 3), 34))
        r = hr
        for _, row in df.iterrows():
            r += 1
            for j, c in enumerate(cols, 1):
                v = row[c]
                if isinstance(v, (np.floating, np.integer)):
                    v = v.item()
                if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NaT:
                    v = None
                cell = ws.cell(row=r, column=j, value=v)
                f_ = cell_fmt(row, c, fm[c])
                if f_ in FMT and f_ != "text":
                    cell.number_format = FMT[f_]
                cell.border = Border(bottom=thin)
                letter = get_column_letter(j)
                need = len(fv(v, f_) if f_ != "text" else str(v or "")) + 3
                ws.column_dimensions[letter].width = max(ws.column_dimensions[letter].width or 0, min(need, 45))
                if isinstance(v, str) and len(v) > 40:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    ws.column_dimensions[get_column_letter(j)].width = max(ws.column_dimensions[get_column_letter(j)].width or 0, 45)
            for c, tpl in (formulas or {}).items():
                if c in letters:
                    f = re.sub(r"\[([^\]]+)\]", lambda m: letters[m.group(1)] + str(r), tpl)
                    ws.cell(row=r, column=cols.index(c) + 1, value=f)
        first, last = hr + 1, r
        if totals and last >= first:
            r += 1
            ws.cell(row=r, column=1, value="TOTAL").font = Font(bold=True)
            for c in totals:
                if c in letters:
                    cell = ws.cell(row=r, column=cols.index(c) + 1, value=f"=SUM({letters[c]}{first}:{letters[c]}{last})")
                    cell.font = Font(bold=True)
                    cell.number_format = FMT[fm[c]]
        # conditional formats on signed columns
        for c in cols:
            if fm[c] == "pct" and last >= first and any(k in c.lower() for k in ("return", "twr", "excess", "contribution", "effect", "gain", "xirr", "hpr", "change", "deviation", "annualised")):
                rng = f"{letters[c]}{first}:{letters[c]}{last}"
                ws.conditional_formatting.add(rng, CellIsRule(operator="lessThan", formula=["0"], font=RED))
                ws.conditional_formatting.add(rng, CellIsRule(operator="greaterThan", formula=["0"], font=GREEN))
            if fm[c] == "num" and "gain" in c.lower() and last >= first:
                rng = f"{letters[c]}{first}:{letters[c]}{last}"
                ws.conditional_formatting.add(rng, CellIsRule(operator="lessThan", formula=["0"], font=RED))
        if last >= first:
            for c in cols:
                if c in ("Excess Return", "Contribution", "Excess Contribution", "Excess vs Weighted BM", "Excess vs Assigned BM") and fm[c] == "pct":
                    ws.conditional_formatting.add(f"{letters[c]}{first}:{letters[c]}{last}",
                                                  ColorScaleRule(start_type="min", start_color="F8CBCB", mid_type="num", mid_value=0, mid_color="FFFFFF", end_type="max", end_color="C6E8CF"))
        return r + 2, hr, first, last, letters

    def note(ws, row, text):
        c = ws.cell(row=row, column=1, value=text)
        c.font = Font(italic=True, size=9, color="5B6B7F")
        return row + 1

    def add_bar(ws, anchor, hr, first, last, cat_col, val_cols, title_):
        ch = BarChart()
        ch.type, ch.title, ch.height, ch.width = "col", title_, 8.5, 18
        for vc in val_cols:
            ch.add_data(Reference(ws, min_col=vc, min_row=hr, max_row=last), titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=cat_col, min_row=first, max_row=last))
        ch.varyColors = False
        for series in ch.series:
            series.invertIfNegative = False     # otherwise Excel draws negative bars white
        show_axes(ch, "0%")
        if len(val_cols) == 1:
            ch.legend = None
        else:
            ch.legend.position = "b"
            ch.legend.overlay = False
        ws.add_chart(ch, anchor)

    def show_axes(ch, number_format):
        for ax in (ch.x_axis, ch.y_axis):
            ax.delete = False
        ch.x_axis.tickLblPos = "low"            # labels stay below negative bars
        ch.y_axis.number_format = number_format
        ch.y_axis.majorGridlines = ChartLines()

    def add_pie(ws, anchor, hr, first, last, cat_col, val_col, title_):
        ch = PieChart()
        ch.title, ch.height, ch.width = title_, 8.5, 12
        ch.add_data(Reference(ws, min_col=val_col, min_row=hr, max_row=last), titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=cat_col, min_row=first, max_row=last))
        ws.add_chart(ch, anchor)

    sel = [s for s in SECTION_KEYS if s in sections]
    FORM = {  # section -> {table index -> (formulas, totals)}
        "investments": {0: ({}, ["Start Value", "Net Flows", "Gain/Loss", "End Value", "Weight", "Contribution"])},
        "classes": {0: ({"Deviation": "=IF(OR([Weight]=\"\",[Target Weight]=\"\"),\"\",[Weight]-[Target Weight])"}, ["Start Value", "Net Flows", "Gain/Loss", "Income", "End Value", "Weight", "Contribution"])},
        "geo": {0: ({}, ["Start Value", "End Value", "Gain/Loss", "Weight", "Contribution"])},
        "inv_vs_bm": {0: ({"Excess Return": "=IF(OR([TWR]=\"\",[Benchmark Return]=\"\"),\"\",[TWR]-[Benchmark Return])"}, ["Contribution", "Benchmark Contribution"])},
        "class_vs_bm": {0: ({"Excess vs Assigned BM": "=IF(OR([TWR]=\"\",[Assigned BM Return]=\"\"),\"\",[TWR]-[Assigned BM Return])",
                             "Excess vs Weighted BM": "=IF(OR([TWR]=\"\",[Weighted Benchmark]=\"\"),\"\",[TWR]-[Weighted Benchmark])"}, ["Contribution", "Benchmark Contribution"])},
        "port_vs_bm": {0: ({"Excess Return": "=IF(OR([Portfolio TWR]=\"\",[Weighted Benchmark]=\"\"),\"\",[Portfolio TWR]-[Weighted Benchmark])"}, None)},
        "yoy": {0: ({"Change": "=IF(OR([Current]=\"\",[Prior Year]=\"\"),\"\",[Current]-[Prior Year])"}, None),
                1: ({"Return Change": "=IF(OR([Return]=\"\",[Prior Return]=\"\"),\"\",[Return]-[Prior Return])",
                     "Weight Change": "=IF(OR([Weight]=\"\",[Prior Weight]=\"\"),\"\",[Weight]-[Prior Weight])"}, None)},
        "allocation": {0: ({}, ["Value", "Weight"]), 1: ({}, ["Value", "Weight"]), 2: ({}, ["Value", "Weight"]), 3: ({}, ["Value", "Weight"]), 4: ({}, ["End Value", "Weight"])},
        "attribution": {0: ({"Excess Contribution": "=IF(OR([Contribution]=\"\",[Benchmark Contribution]=\"\"),\"\",[Contribution]-[Benchmark Contribution])"}, ["Contribution", "Benchmark Contribution", "Excess Contribution"]),
                        1: ({"Excess Contribution": "=IF(OR([Contribution]=\"\",[Benchmark Contribution]=\"\"),\"\",[Contribution]-[Benchmark Contribution])"}, ["Contribution", "Benchmark Contribution"])},
    }
    for key in sel:
        if key == "exec":
            ws = sheet("Executive Summary")
            ws["A4"] = "KPI DASHBOARD"
            ws["A4"].font = Font(bold=True, size=11, color="1F3A5F")
            r = 5
            for i, (k, v) in enumerate(kpi_items(an)):
                c1 = ws.cell(row=r + i // 3 * 2, column=1 + (i % 3) * 3, value=k)
                c1.font, c1.fill = Font(size=9, color="5B6B7F"), PatternFill("solid", fgColor="EAF0F7")
                c2 = ws.cell(row=r + i // 3 * 2 + 1, column=1 + (i % 3) * 3, value=v)
                c2.font, c2.fill = Font(bold=True, size=14, color="1F3A5F"), PatternFill("solid", fgColor="EAF0F7")
            r += 8
            ws.cell(row=r, column=1, value="EXECUTIVE SUMMARY").font = Font(bold=True, size=11, color="1F3A5F")
            r += 1
            for sec in COMMENTARY_SECTIONS[:3]:
                ws.cell(row=r, column=1, value=sec).font = Font(bold=True)
                ws.merge_cells(start_row=r + 1, start_column=1, end_row=r + 1, end_column=9)
                c = ws.cell(row=r + 1, column=1, value=an["commentary"].get(sec, ""))
                c.alignment = Alignment(wrap_text=True, vertical="top")
                ws.row_dimensions[r + 1].height = 62
                r += 3
            r, hr, f0, l0, L = put(ws, an["periods"].drop(columns=["HPR"]), r, "Portfolio returns by period",
                                   formulas={"Excess Return": "=IF(OR([Portfolio TWR]=\"\",[Weighted Benchmark]=\"\"),\"\",[Portfolio TWR]-[Weighted Benchmark])"})
            for col in "ABCDEFGHI":
                ws.column_dimensions[col].width = max(ws.column_dimensions[col].width or 0, 18)
            continue
        if key == "commentary":
            ws = sheet("Commentary")
            r = 4
            for sec in COMMENTARY_SECTIONS:
                ws.cell(row=r, column=1, value=sec).font = Font(bold=True, color="1F3A5F")
                ws.merge_cells(start_row=r + 1, start_column=1, end_row=r + 1, end_column=10)
                c = ws.cell(row=r + 1, column=1, value=an["commentary"].get(sec, ""))
                c.alignment = Alignment(wrap_text=True, vertical="top")
                ws.row_dimensions[r + 1].height = max(45, 16 * (len(an["commentary"].get(sec, "")) // 120 + an["commentary"].get(sec, "").count("\n") + 1))
                r += 3
            for col in "ABCDEFGHIJ":
                ws.column_dimensions[col].width = 16
            continue
        sname = {"investments": "Investment Performance", "classes": "Asset Class Performance", "geo": "Geographical Performance",
                 "inv_vs_bm": "Investment vs Benchmark", "class_vs_bm": "Asset Class vs Benchmark", "port_vs_bm": "Portfolio vs Benchmark",
                 "yoy": "Year-on-Year", "allocation": "Asset Allocation", "attribution": "Attribution", "risk": "Risk and Return",
                 "currency": "Currency Exposure", "history": "Historical Valuation", "quality": "Data Quality & Sources"}[key]
        ws = sheet(sname)
        r = 4
        tabs = section_tables(an, key)
        for ti, (heading, df, chart) in enumerate(tabs):
            if df is None or df.empty:
                r = note(ws, r, f"{heading}: no data")
                continue
            fo, tot = FORM.get(key, {}).get(ti, ({}, None))
            r, hr, first, last, L = put(ws, df, r, heading, fo, tot)
            if key == "investments" and ti == 0:
                add_bar(ws, f"A{r}", hr, first, last, 1, [list(df.columns).index("Contribution") + 1], "Contribution to return")
                r += 18
            if key == "classes":
                add_bar(ws, f"A{r}", hr, first, last, 1, [list(df.columns).index("TWR") + 1], "Asset class return")
                r += 18
            if key == "geo":
                cols = list(df.columns)
                add_bar(ws, f"A{r}", hr, first, last, 1, [cols.index("TWR") + 1, cols.index("Weighted Benchmark") + 1], "Region return vs weighted benchmark")
                r += 18
            if key == "inv_vs_bm":
                cols = list(df.columns)
                add_bar(ws, f"A{r}", hr, first, last, 1, [cols.index("TWR") + 1, cols.index("Benchmark Return") + 1], "Investment vs benchmark")
                r += 18
            if key == "class_vs_bm":
                cols = list(df.columns)
                add_bar(ws, f"A{r}", hr, first, last, 1, [cols.index("TWR") + 1, cols.index("Weighted Benchmark") + 1], "Asset class vs weighted benchmark")
                r += 18
            if key == "allocation" and ti in (0, 1):
                add_pie(ws, f"H{hr - 1}", hr, first, last, 1, 2, ["Asset class allocation", "Geographical allocation"][ti])
                r = max(r, hr + 18)
            if key == "history":
                ch = LineChart()
                ch.title, ch.height, ch.width = "Portfolio value by asset class", 9, 24
                ncol = len(df.columns)
                ch.add_data(Reference(ws, min_col=2, max_col=ncol, min_row=hr, max_row=last), titles_from_data=True)
                ch.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))
                show_axes(ch, "#,##0")
                ch.x_axis.number_format = "mmm yy"
                ch.legend.position = "b"
                ws.add_chart(ch, f"A{r}")
                r += 20
        if key == "port_vs_bm":
            mon = an["monthly"].copy()
            if len(mon):
                m = pd.DataFrame({"Month": mon.index, "Portfolio": mon["port"].values, "Weighted Benchmark": mon["bm"].values})
                m.attrs["fmt"] = {"Portfolio": "pct", "Weighted Benchmark": "pct"}
                r, hr, first, last, L = put(ws, m, r, "Monthly returns (time-weighted)", formulas=None)
                n = len(m)
                ws.cell(row=hr, column=4, value="Cum. Portfolio").fill = HFILL
                ws.cell(row=hr, column=4).font = HFONT
                ws.cell(row=hr, column=5, value="Cum. Benchmark").fill = HFILL
                ws.cell(row=hr, column=5).font = HFONT
                for i in range(n):
                    rr = first + i
                    prev_p = f"(1+D{rr - 1})" if i else "1"
                    prev_b = f"(1+E{rr - 1})" if i else "1"
                    ws.cell(row=rr, column=4, value=f"={prev_p}*(1+B{rr})-1").number_format = "0.00%"
                    ws.cell(row=rr, column=5, value=f"=IF(C{rr}=\"\",\"\",{prev_b}*(1+C{rr})-1)").number_format = "0.00%"
                ch = LineChart()
                ch.title, ch.height, ch.width = "Cumulative return: portfolio vs weighted benchmark", 9, 24
                ch.add_data(Reference(ws, min_col=4, max_col=5, min_row=hr, max_row=last), titles_from_data=True)
                ch.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))
                show_axes(ch, "0%")
                ch.x_axis.number_format = "mmm yy"
                ch.legend.position = "b"
                ws.add_chart(ch, f"G{hr}")
        if key == "attribution":
            chk = an["attribution_check"]
            r = note(ws, r, recon_text(chk))
            for n_ in an["brinson_notes"]:
                r = note(ws, r, n_)
        if key == "risk":
            r = note(ws, r, "Risk statistics are based on month-end time-weighted returns and are shown only when the minimum number of months exists.")
        r = note(ws, r, "Returns are time-weighted (Modified Dietz sub-periods, geometrically linked) unless stated. Benchmark data: see 'Data Quality & Sources'. Past performance is not a guide to future returns.")
        ws.freeze_panes = "A4"
    if not wb.sheetnames:
        raise ValueError("No sections selected")
    wb.save(str(path))
    return Path(path)


# ---- PDF -----------------------------------------------------------------------------
def write_pdf(an: Dict[str, Any], path: str | Path, sections: List[str], title: str = "Portfolio Performance Report",
              theme: str = "Corporate Blue") -> Path:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    if an.get("empty"):
        raise ValueError("No portfolio data to report")
    th = THEMES["Professional Light"]   # PDFs are always printed on a light chart theme
    NAVY, GREY = colors.HexColor("#1F3A5F"), colors.HexColor("#5B6B7F")
    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("H1", parent=ss["Heading1"], textColor=NAVY, fontSize=16, spaceAfter=6)
    H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=NAVY, fontSize=11, spaceBefore=8, spaceAfter=4)
    BODY = ParagraphStyle("B", parent=ss["BodyText"], fontSize=8.5, leading=11.5)
    TINY = ParagraphStyle("T", parent=BODY, fontSize=7, textColor=GREY)
    page = landscape(A4)
    W = page[0] - 24 * mm
    story: List[Any] = []

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(12 * mm, 7 * mm, f"{title}  |  As at {an['as_of']}  |  {an['rep']}  |  {an['basis']} basis  |  Generated by {APP_NAME}")
        canvas.drawRightString(page[0] - 12 * mm, 7 * mm, f"Page {doc.page}")
        canvas.restoreState()

    def df_flow(df: pd.DataFrame, widths_hint: Optional[List[float]] = None):
        cols = [c for c in df.columns if c != "Kind"]
        fm = col_formats(df, cols)
        fs = 7 if len(cols) <= 10 else 6.2 if len(cols) <= 14 else 5.4
        sty = ParagraphStyle("c", parent=BODY, fontSize=fs, leading=fs + 1.6)
        data = [[Paragraph(f"<b>{c}</b>", ParagraphStyle("h", parent=sty, textColor=colors.white)) for c in cols]]
        for _, row in df.iterrows():
            line = []
            for c in cols:
                v = row[c]
                if isinstance(v, (np.floating, np.integer)):
                    v = v.item()
                f_ = cell_fmt(row, c, fm[c])
                txt = fv(v, f_) if f_ != "text" else ("" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v))
                txt = txt.replace("&", "&amp;").replace("<", "&lt;")
                col = ""
                if f_ == "pct" and isinstance(v, float) and not math.isnan(v) and any(k in c.lower() for k in ("return", "twr", "excess", "contribution", "effect", "xirr", "hpr", "change")):
                    col = "#1E8E3E" if v > 0 else "#C62828" if v < 0 else ""
                line.append(Paragraph(f"<font color='{col}'>{txt}</font>" if col else txt, ParagraphStyle("r", parent=sty, alignment=0 if fm[c] == "text" else 2)))
            data.append(line)
        # widths: numbers get the room their widest value needs, text shares the rest
        pad = 13
        need, flex = [], []
        for c in cols:
            words = max(stringWidth(w_, "Helvetica-Bold", fs) for w_ in str(c).split())
            if fm[c] == "text":
                longest = max([stringWidth(str(v), "Helvetica", fs) for v in df[c] if v is not None] + [0])
                need.append(words + pad)
                flex.append(max(min(longest, 190) - words, 0))
            else:
                values = [stringWidth(fv(row[c], cell_fmt(row, c, fm[c])), "Helvetica", fs) for _, row in df.iterrows()]
                need.append(max([words] + values) + pad)
                flex.append(0)
        spare = W - sum(need)
        if spare >= 0:
            weights = flex if sum(flex) else need
            widths = [n_ + spare * w_ / sum(weights) for n_, w_ in zip(need, weights)]
        else:
            widths = [n_ * W / sum(need) for n_ in need]
        t = Table(data, colWidths=widths, repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D0D7E2")),
              ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")]),
              ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
        t.setStyle(TableStyle(st))
        return t

    def chart_img(name: str, w_mm=120, h_mm=78):
        fig, _ = CHART_BUILDERS[name](an, th, (6.0, 3.9))
        return Image(io.BytesIO(render_png(fig)), width=w_mm * mm, height=h_mm * mm)

    def para_block(text: str):
        for line in str(text).split("\n"):
            story.append(Paragraph(line.replace("&", "&amp;").replace("<", "&lt;") or "&nbsp;", BODY))

    sel = [s for s in SECTION_KEYS if s in sections]
    if not sel:
        raise ValueError("No sections selected")
    # cover
    story += [Spacer(1, 45 * mm), Paragraph(title, ParagraphStyle("t", parent=H1, fontSize=30, leading=36, alignment=TA_CENTER)),
              Spacer(1, 6 * mm),
              Paragraph(an["engine"].s["company"], ParagraphStyle("c", parent=BODY, fontSize=14, alignment=TA_CENTER, textColor=GREY)),
              Spacer(1, 14 * mm),
              Paragraph(f"Valuation date: <b>{an['as_of']}</b><br/>Reporting period: <b>{an['period_label']}</b> ({an['a']} to {an['b']})<br/>"
                        f"Reporting currency: <b>{an['rep']}</b> &nbsp;|&nbsp; Return basis: <b>{an['basis']}</b><br/>"
                        f"Prepared: {dt.date.today():%d %B %Y}", ParagraphStyle("d", parent=BODY, fontSize=11, leading=17, alignment=TA_CENTER)),
              Spacer(1, 30 * mm),
              Paragraph("Confidential. Returns are time-weighted unless stated. Past performance is not indicative of future results. "
                        "Benchmark data sources and data-quality warnings are listed in this report.", ParagraphStyle("x", parent=TINY, alignment=TA_CENTER)),
              PageBreak()]
    if "exec" in sel:
        story.append(Paragraph("Executive Summary", H1))
        for s_ in COMMENTARY_SECTIONS[:2]:
            story.append(Paragraph(s_, H2))
            para_block(an["commentary"].get(s_, ""))
        story.append(Paragraph("KPI Dashboard", H2))
        items = kpi_items(an)
        rows = []
        for i in range(0, len(items), 3):
            chunk = items[i:i + 3]
            rows.append([Paragraph(f"<font size=7 color='#5B6B7F'>{k}</font><br/><font size=14 color='#1F3A5F'><b>{v}</b></font>", ParagraphStyle("k", parent=BODY, leading=19)) for k, v in chunk] + [""] * (3 - len(chunk)))
        kt = Table(rows, colWidths=[W / 3] * 3, rowHeights=[16 * mm] * len(rows))
        kt.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D0D7E2")), ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D0D7E2")),
                                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EAF0F7")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
        story += [kt, Spacer(1, 4 * mm), Paragraph("Portfolio returns by period", H2),
                  Paragraph("Blank cells = insufficient history or missing benchmark data for that period (nothing is estimated). XIRR is annualised even for periods shorter than a year.", TINY),
                  df_flow(an["periods"].drop(columns=["HPR", "Note"])), PageBreak()]
        story.append(Paragraph("Allocation", H1))
        story.append(Table([[chart_img("Asset Class Allocation", 118, 77), chart_img("Geographical Allocation", 118, 77)]], colWidths=[W / 2] * 2))
        story.append(Table([[chart_img("Portfolio vs Benchmark", 118, 77), chart_img("Investment Contribution", 118, 77)]], colWidths=[W / 2] * 2))
        story.append(PageBreak())
    for key in sel:
        if key == "exec":
            continue
        label = dict(REPORT_SECTIONS)[key]
        if key == "commentary":
            story.append(Paragraph("Commentary", H1))
            for s_ in COMMENTARY_SECTIONS:
                story.append(Paragraph(s_, H2))
                para_block(an["commentary"].get(s_, ""))
            story.append(PageBreak())
            continue
        story.append(Paragraph(label, H1))
        for heading, df, chart in section_tables(an, key):
            title_ = Paragraph(heading, H2)
            if df is None or df.empty:
                story += [title_, Paragraph("No data available.", BODY)]
                continue
            d2 = df
            if key == "investments":
                d2 = df.drop(columns=["Sub-Class", "Country", "Valuation", "Net Flows"])
            if key == "history" and len(df) > 30:
                # every third month-end, always including the valuation date itself
                d2 = df.iloc[sorted(set(range(0, len(df), 3)) | {len(df) - 1})]
                block = [title_, Paragraph("Every third month-end is shown; the Excel report holds the full monthly series.", TINY)]
            else:
                block = [title_]
            block.append(df_flow(d2))
            story += [KeepTogether(block)] if len(d2) <= 24 else block
            if chart and key not in ("allocation", "investments", "history"):
                story += [Spacer(1, 3 * mm), chart_img(chart, 150, 85)]
            elif chart and key == "history":
                story += [Spacer(1, 2 * mm), chart_img(chart, 114, 70)]
            elif chart and key == "investments" and "exec" not in sel:    # already in the executive summary
                story += [Spacer(1, 3 * mm), chart_img(chart, 150, 85)]
        if key == "attribution":
            chk = an["attribution_check"]
            story.append(Paragraph(recon_text(chk), TINY))
            for n_ in an["brinson_notes"]:
                story.append(Paragraph(n_, TINY))
        if key == "allocation":
            story += [Spacer(1, 3 * mm), Table([[chart_img("Asset Class Allocation", 118, 77), chart_img("Investment Allocation", 118, 77)]], colWidths=[W / 2] * 2)]
        story.append(PageBreak())
    if story and isinstance(story[-1], PageBreak):
        story.pop()
    doc = SimpleDocTemplate(str(path), pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
                            title=title, author=APP_NAME)
    doc.build(story, onFirstPage=lambda c, d: None, onLaterPages=footer)
    return Path(path)


# --------------------------------------------------------------------------
# 7. CUSTOMTKINTER GUI
# --------------------------------------------------------------------------
HAVE_GUI = True
try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import customtkinter as ctk
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
except Exception:  # pragma: no cover - headless / missing customtkinter
    HAVE_GUI = False


def attach_hover(canvas, fig, items):
    """Tooltip on bars/wedges. items = [(artist, text)]."""
    if not items:
        return
    th_fg = "#111111"
    tip = fig.text(0, 0, "", fontsize=7, color=th_fg, visible=False, zorder=100,
                   bbox=dict(boxstyle="round,pad=0.35", fc="#FFF8DC", ec="#888888", alpha=0.97))

    def on_move(ev):
        if ev.x is None:
            return
        for art, txt in items:
            try:
                hit, _ = art.contains(ev)
            except Exception:
                hit = False
            if hit:
                w, h = fig.bbox.width, fig.bbox.height
                tip.set_text(txt)
                tip.set_position((min(ev.x / w + 0.01, 0.62), min(ev.y / h + 0.02, 0.9)))
                tip.set_visible(True)
                canvas.draw_idle()
                return
        if tip.get_visible():
            tip.set_visible(False)
            canvas.draw_idle()
    canvas.mpl_connect("motion_notify_event", on_move)


if HAVE_GUI:
    def apply_ttk_style(th):
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("Treeview", background=th["panel"], foreground=th["fg"], fieldbackground=th["panel"], rowheight=23,
                     borderwidth=0, font=("Segoe UI", 9))
        st.configure("Treeview.Heading", background=th["header"], foreground=th["header_fg"], relief="flat", font=("Segoe UI", 9, "bold"))
        st.map("Treeview", background=[("selected", th["sel"])], foreground=[("selected", th["fg"])])
        st.map("Treeview.Heading", background=[("active", th["accent"])])

    class DataTable(ctk.CTkFrame):
        """Searchable, sortable, filterable table with conditional formatting."""

        def __init__(self, master, th, height=12, signal=None, filter_col=None, on_double=None, hide=("ID", "Kind"), title=None):
            super().__init__(master, fg_color="transparent")
            self.th, self.signal, self.filter_col, self.on_double, self.hide = th, signal, filter_col, on_double, hide
            self.src = pd.DataFrame()
            self.view = pd.DataFrame()
            self.sort_col, self.sort_rev = None, False
            bar = ctk.CTkFrame(self, fg_color="transparent")
            bar.pack(fill="x", pady=(0, 3))
            if title:
                ctk.CTkLabel(bar, text=title, font=ctk.CTkFont(size=13, weight="bold"), text_color=th["accent"]).pack(side="left", padx=(2, 12))
            self.q = tk.StringVar()
            ctk.CTkLabel(bar, text="Search:", text_color=th["muted"]).pack(side="left", padx=(0, 4))
            self.search = ctk.CTkEntry(bar, textvariable=self.q, width=180, height=26)
            self.search.pack(side="left")
            self.q.trace_add("write", lambda *_: self._render())
            self.fvar = tk.StringVar(value="All")
            self.fmenu = None
            if filter_col:
                self.fmenu = ctk.CTkOptionMenu(bar, variable=self.fvar, values=["All"], width=170, height=26, command=lambda *_: self._render())
                self.fmenu.pack(side="left", padx=6)
            self.count = ctk.CTkLabel(bar, text="", text_color=th["muted"])
            self.count.pack(side="right", padx=4)
            ctk.CTkButton(bar, text="Export CSV", width=80, height=24, command=self.export_csv).pack(side="right", padx=4)
            box = ctk.CTkFrame(self, fg_color="transparent")
            box.pack(fill="both", expand=True)
            self.tree = ttk.Treeview(box, show="headings", height=height, selectmode="browse")
            vs = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
            hs = ttk.Scrollbar(box, orient="horizontal", command=self.tree.xview)
            self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
            self.tree.grid(row=0, column=0, sticky="nsew")
            vs.grid(row=0, column=1, sticky="ns")
            hs.grid(row=1, column=0, sticky="ew")
            box.grid_rowconfigure(0, weight=1)
            box.grid_columnconfigure(0, weight=1)
            self.tree.tag_configure("neg", foreground=th["neg"])
            self.tree.tag_configure("pos", foreground=th["pos"])
            self.tree.tag_configure("flag", background="#FFF2CC" if th["mode"] == "light" else "#4A3F1A")
            if on_double:
                self.tree.bind("<Double-1>", lambda e: on_double())

        def set_data(self, df: pd.DataFrame):
            self.src = df.copy() if df is not None else pd.DataFrame()
            cols = [c for c in self.src.columns if c not in self.hide]
            self.tree["columns"] = cols
            for c in cols:
                self.tree.heading(c, text=c, command=lambda c=c: self._sort(c))
                num = len(self.src) and pd.api.types.is_numeric_dtype(self.src[c])
                longest = int(self.src[c].astype(str).str.len().fillna(0).head(300).max()) if len(self.src) else 0
                self.tree.column(c, width=max(70, min(300, 8 * max(len(c) + 2, min(longest, 38)) + 16)), anchor="e" if num else "w", stretch=False)
            if self.fmenu is not None and self.filter_col in self.src.columns:
                vals = ["All"] + sorted(str(v) for v in self.src[self.filter_col].dropna().unique())
                self.fmenu.configure(values=vals)
                if self.fvar.get() not in vals:
                    self.fvar.set("All")
            self._render()

        def _sort(self, c):
            self.sort_rev = (not self.sort_rev) if self.sort_col == c else False
            self.sort_col = c
            self._render()

        def _render(self):
            df = self.src
            if df.empty:
                self.tree.delete(*self.tree.get_children())
                self.view = df
                self.count.configure(text="0 rows")
                return
            q = self.q.get().strip().lower()
            if q:
                mask = df.astype(str).apply(lambda s: s.str.lower().str.contains(q, regex=False)).any(axis=1)
                df = df[mask]
            if self.fmenu is not None and self.fvar.get() != "All" and self.filter_col in df.columns:
                df = df[df[self.filter_col].astype(str) == self.fvar.get()]
            if self.sort_col in df.columns:
                df = df.sort_values(self.sort_col, ascending=not self.sort_rev, na_position="last", key=lambda s: s if pd.api.types.is_numeric_dtype(s) else s.astype(str).str.lower())
            self.view = df.reset_index(drop=True)
            cols = [c for c in self.src.columns if c not in self.hide]
            fm = col_formats(self.src, cols)
            self.tree.delete(*self.tree.get_children())
            for i, row in self.view.iterrows():
                vals = [fv(row[c], cell_fmt(row, c, fm[c])) if cell_fmt(row, c, fm[c]) != "text" else ("" if row[c] is None or (isinstance(row[c], float) and math.isnan(row[c])) else str(row[c])) for c in cols]
                tags = []
                if self.signal and self.signal in self.view.columns:
                    v = row[self.signal]
                    if isinstance(v, (int, float, np.floating)) and not pd.isna(v):
                        tags.append("pos" if v > 0 else "neg" if v < 0 else "")
                if "Flags" in self.view.columns and row["Flags"]:
                    tags.append("flag")
                self.tree.insert("", "end", iid=str(i), values=vals, tags=tuple(t for t in tags if t))
            self.count.configure(text=f"{len(self.view)} of {len(self.src)} rows")

        def selected(self) -> Optional[Dict[str, Any]]:
            s = self.tree.selection()
            if not s or self.view.empty:
                return None
            return self.view.iloc[int(s[0])].to_dict()

        def export_csv(self):
            p = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if p:
                self.view.drop(columns=[c for c in self.hide if c in self.view.columns]).to_csv(p, index=False)

    class FormDialog(ctk.CTkToplevel):
        """fields: dict(key,label,kind=text|float|date|choice|pct,choices,required)"""

        def __init__(self, master, title, fields, initial=None):
            super().__init__(master)
            self.title(title)
            self.result = None
            self.fields = fields
            self.vars = {}
            self.geometry("460x%d" % min(120 + 44 * len(fields), 720))
            self.transient(master)
            body = ctk.CTkScrollableFrame(self)
            body.pack(fill="both", expand=True, padx=10, pady=10)
            for f in fields:
                row = ctk.CTkFrame(body, fg_color="transparent")
                row.pack(fill="x", pady=2)
                ctk.CTkLabel(row, text=f["label"] + (" *" if f.get("required") else ""), width=140, anchor="w").pack(side="left")
                v = tk.StringVar(value="" if initial is None or initial.get(f["key"]) is None else str(initial.get(f["key"])))
                if f["kind"] == "pct" and v.get() not in ("", "None"):
                    try:
                        v.set(f"{float(v.get()) * 100:g}")
                    except ValueError:
                        pass
                self.vars[f["key"]] = v
                if f["kind"] == "choice":
                    w = ctk.CTkComboBox(row, variable=v, values=[str(c) for c in f["choices"]], width=260)
                else:
                    w = ctk.CTkEntry(row, textvariable=v, width=260, placeholder_text={"date": "YYYY-MM-DD", "pct": "e.g. 25 for 25%"}.get(f["kind"], ""))
                w.pack(side="left")
            bt = ctk.CTkFrame(self, fg_color="transparent")
            bt.pack(pady=8)
            ctk.CTkButton(bt, text="Save", width=90, command=self.ok).pack(side="left", padx=6)
            ctk.CTkButton(bt, text="Cancel", width=90, fg_color="gray50", command=self.destroy).pack(side="left", padx=6)
            self.after(120, self._grab)

        def _grab(self):
            try:
                self.grab_set()
            except tk.TclError:
                pass

        def ok(self):
            out = {}
            for f in self.fields:
                s = self.vars[f["key"]].get().strip()
                k = f["kind"]
                if not s:
                    if f.get("required"):
                        messagebox.showerror("Missing value", f"'{f['label']}' is required", parent=self)
                        return
                    out[f["key"]] = None
                    continue
                if k == "float" or k == "pct":
                    x = parse_float(s)
                    if x is None:
                        messagebox.showerror("Invalid number", f"'{f['label']}' must be a number", parent=self)
                        return
                    out[f["key"]] = x / 100 if k == "pct" else x
                elif k == "date":
                    d = parse_date(s)
                    if d is None:
                        messagebox.showerror("Invalid date", f"'{f['label']}' must be a date (YYYY-MM-DD)", parent=self)
                        return
                    out[f["key"]] = d.isoformat()
                else:
                    out[f["key"]] = s
            self.result = out
            self.destroy()

    def ask_form(master, title, fields, initial=None):
        dlg = FormDialog(master, title, fields, initial)
        master.wait_window(dlg)
        return dlg.result

    class CrudTab(ctk.CTkFrame):
        def __init__(self, master, app, spec):
            super().__init__(master, fg_color="transparent")
            self.app, self.spec = app, spec
            bar = ctk.CTkFrame(self, fg_color="transparent")
            bar.pack(fill="x", pady=4)
            ctk.CTkButton(bar, text="+ Add", width=80, command=self.add).pack(side="left", padx=3)
            ctk.CTkButton(bar, text="Edit", width=80, command=self.edit).pack(side="left", padx=3)
            ctk.CTkButton(bar, text="Delete", width=80, fg_color="#B23B3B", hover_color="#8E2D2D", command=self.delete).pack(side="left", padx=3)
            for label, fn in spec.get("extra", []):
                ctk.CTkButton(bar, text=label, width=120, fg_color=app.th["accent"], command=lambda fn=fn: fn(self)).pack(side="left", padx=3)
            self.table = DataTable(self, app.th, height=18, filter_col=spec.get("filter"), on_double=self.edit, signal=spec.get("signal"))
            self.table.pack(fill="both", expand=True)
            self.reload()

        def reload(self):
            self.table.set_data(self.spec["query"](self.app.db))

        def _fields(self):
            f = self.spec["fields"]
            return f(self.app.db) if callable(f) else f

        def add(self):
            r = ask_form(self.winfo_toplevel(), "Add " + self.spec["name"], self._fields(), self.spec.get("defaults"))
            if r is None:
                return
            self._save(lambda: self.spec["insert"](self.app.db, r), r)

        def _save(self, action, record):
            try:
                validate_record(self.spec["table"], record)
                action()
            except sqlite3.IntegrityError as e:
                self.app.db.conn.rollback()
                msg = ("A record with the same name / date already exists." if "UNIQUE" in str(e)
                       else "Unknown investment - pick one from the list." if "investment_id" in str(e) else str(e))
                messagebox.showerror("Cannot save", msg)
                return
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Cannot save", str(e))
                return
            self.app.data_changed()
            self.reload()

        def edit(self):
            row = self.table.selected()
            if not row:
                messagebox.showinfo("Edit", "Select a row first")
                return
            init = self.spec["load"](self.app.db, int(row["ID"]))
            r = ask_form(self.winfo_toplevel(), "Edit " + self.spec["name"], self._fields(), init)
            if r is None:
                return
            self._save(lambda: self.spec["update"](self.app.db, int(row["ID"]), r), r)

        def delete(self):
            row = self.table.selected()
            if not row:
                messagebox.showinfo("Delete", "Select a row first")
                return
            if not messagebox.askyesno("Confirm delete", f"Delete the selected {self.spec['name']}? This is recorded in the audit trail."):
                return
            try:
                self.app.db.delete(self.spec["table"], int(row["ID"]))
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Cannot delete", str(e))
                return
            self.app.data_changed()
            self.reload()

    class StackView(ctk.CTkScrollableFrame):
        """Vertical stack of titled tables / text blocks."""

        def __init__(self, master, app):
            super().__init__(master, fg_color="transparent")
            self.app = app

        def show(self, blocks: List[Tuple[str, Any]]):
            for w in self.winfo_children():
                w.destroy()
            for title, obj in blocks:
                if isinstance(obj, str):
                    ctk.CTkLabel(self, text=title, font=ctk.CTkFont(size=13, weight="bold"), text_color=self.app.th["accent"]).pack(anchor="w", pady=(8, 0))
                    ctk.CTkLabel(self, text=obj, justify="left", wraplength=1150, anchor="w").pack(anchor="w")
                    continue
                t = DataTable(self, self.app.th, height=min(10, max(2, len(obj) + 1)), signal=None, title=title)
                t.pack(fill="x", pady=(8, 4))
                t.set_data(obj)

    class ChartWindow(ctk.CTkToplevel):
        def __init__(self, app, name):
            super().__init__(app)
            self.title(name)
            self.geometry("1000x680")
            fig, hover = CHART_BUILDERS[name](app.an, app.th, (10, 6.2))
            fig.set_dpi(100)
            self.canvas = FigureCanvasTkAgg(fig, master=self)
            NavigationToolbar2Tk(self.canvas, self).update()
            self.canvas.get_tk_widget().pack(fill="both", expand=True)
            attach_hover(self.canvas, fig, hover)
            self.canvas.draw()

    class App(ctk.CTk):
        TAB_NAMES = ["Dashboard", "Investments", "Valuations", "Cash Flows", "Asset Classes", "Performance", "Benchmarks",
                     "Analysis", "Commentary", "Reports", "Data", "Settings", "Tests"]

        def __init__(self, db_path: Optional[str] = None, load_sample_if_empty: bool = False):
            super().__init__()
            self.db = Database(db_path or (app_data_dir() / "portfolio.db"))
            self.title(f"{APP_NAME} v{APP_VERSION}")
            scale = self._get_window_scaling()        # geometry() is in unscaled units
            sw, sh = int(self.winfo_screenwidth() / scale), int(self.winfo_screenheight() / scale)
            self.geometry(f"{min(1480, sw - 20)}x{min(900, sh - 80)}+0+0")
            self.minsize(min(1100, sw - 20), min(650, sh - 80))
            if os.name == "nt":
                self.after(150, lambda: self.state("zoomed"))
            self.period_key = "YTD"
            self.custom_range: Optional[Tuple[D, D]] = None
            self.an: Dict[str, Any] = {"empty": True, "quality": []}
            self.eng: Optional[Engine] = None
            self.cruds: List[CrudTab] = []
            self.charts: List[Any] = []
            if load_sample_if_empty and self.db.scalar("SELECT COUNT(*) FROM investments") == 0:
                load_sample_data(self.db)
            self.th = theme_of(self.db.get("theme"))
            self.build_ui()
            self.recompute()
            if self.db.scalar("SELECT COUNT(*) FROM investments") == 0 and not load_sample_if_empty:
                self.after(400, self.offer_sample)

        # ---------------------------------------------------------------- layout
        def build_ui(self):
            th = self.th
            ctk.set_appearance_mode("dark" if th["mode"] == "dark" else "light")
            self.configure(fg_color=th["bg"])
            apply_ttk_style(th)
            for w in self.winfo_children():
                w.destroy()
            self.cruds, self.charts = [], []
            head = ctk.CTkFrame(self, fg_color=th["header"], corner_radius=0, height=50)
            head.pack(fill="x")
            ctk.CTkLabel(head, text=APP_NAME, font=ctk.CTkFont(size=18, weight="bold"), text_color=th["header_fg"]).pack(side="left", padx=14, pady=8)
            self.asof_lbl = ctk.CTkLabel(head, text="", text_color=th["header_fg"])
            self.asof_lbl.pack(side="left", padx=14)
            ctk.CTkLabel(head, text="Theme", text_color=th["header_fg"]).pack(side="right", padx=(0, 4))
            self.theme_menu = ctk.CTkOptionMenu(head, values=list(THEMES), width=150, command=self.set_theme)
            self.theme_menu.set(self.db.get("theme"))
            self.theme_menu.pack(side="right", padx=6)
            ctk.CTkButton(head, text="Refresh", width=70, command=self.recompute).pack(side="right", padx=6)
            self.cust_to = ctk.CTkEntry(head, width=92, placeholder_text="to YYYY-MM-DD")
            self.cust_to.pack(side="right", padx=2)
            self.cust_from = ctk.CTkEntry(head, width=92, placeholder_text="from YYYY-MM-DD")
            self.cust_from.pack(side="right", padx=2)
            self.period_menu = ctk.CTkOptionMenu(head, values=[PERIOD_LABELS[p] for p in PERIODS] + ["Custom"], width=140, command=self.set_period)
            self.period_menu.set(PERIOD_LABELS.get(self.period_key, "Custom"))
            self.period_menu.pack(side="right", padx=6)
            ctk.CTkLabel(head, text="Period", text_color=th["header_fg"]).pack(side="right")
            self.tabs = ctk.CTkTabview(self, fg_color=th["panel"], segmented_button_selected_color=th["accent"],
                                       segmented_button_fg_color=th["header"], segmented_button_unselected_color=th["header"],
                                       text_color=th["header_fg"])
            self.tabs.pack(fill="both", expand=True, padx=8, pady=8)
            self.tab = {n: self.tabs.add(n) for n in self.TAB_NAMES}
            self.build_dashboard()
            self.build_crud_tabs()
            self.build_performance()
            self.build_benchmarks()
            self.build_analysis_tab()
            self.build_commentary()
            self.build_reports()
            self.build_data()
            self.build_settings()
            self.build_tests()
            self.status = ctk.CTkLabel(self, text="Ready", anchor="w", text_color=th["muted"])
            self.status.pack(fill="x", padx=12)

        def say(self, msg: str):
            self.status.configure(text=msg)
            self.update_idletasks()

        def set_theme(self, name):
            self.db.set("theme", name)
            self.th = theme_of(name)
            self.build_ui()
            self.refresh_views()

        def set_period(self, label):
            key = next((k for k, v in PERIOD_LABELS.items() if v == label), "CUSTOM")
            if key == "CUSTOM":
                a, b = parse_date(self.cust_from.get()), parse_date(self.cust_to.get())
                latest = self.eng.as_of if self.eng else None
                problem = ("Enter valid 'from' and 'to' dates (YYYY-MM-DD) in the header boxes, then choose Custom again."
                           if not a or not b or a >= b else
                           f"'to' cannot be after the valuation date {latest}." if latest and b > latest else "")
                if problem:
                    self.period_menu.set(PERIOD_LABELS.get(self.period_key, "Custom"))
                    messagebox.showinfo("Custom period", problem)
                    return
                self.custom_range = (a, b)
            self.period_key = key
            self.recompute()

        def offer_sample(self):
            if messagebox.askyesno("Empty database", "No portfolio data found.\nLoad the SYNTHETIC sample portfolio so every feature can be demonstrated?"):
                load_sample_data(self.db)
                self.data_changed()

        # ---------------------------------------------------------------- compute
        def data_changed(self):
            self.recompute()

        def recompute(self):
            self.say("Calculating...")
            try:
                self.eng = Engine(self.db)
                self.an = build_analysis(self.eng, self.period_key, self.custom_range)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self.an = {"empty": True, "quality": [("ERROR", "Calculation", str(e))]}
                messagebox.showerror("Calculation error", str(e))
            self.refresh_views()
            self.say("Ready")

        def refresh_views(self):
            an = self.an
            self.asof_lbl.configure(text="" if an.get("empty") else f"As at {an['as_of']}   |   {an['rep']}   |   {an['basis']} basis   |   {an['a']} → {an['b']}")
            self.refresh_dashboard()
            self.refresh_performance()
            self.refresh_benchmarks()
            self.refresh_analysis()
            self.refresh_commentary()
            self.refresh_data()
            for c in self.cruds:
                c.reload()

        # ---------------------------------------------------------------- dashboard
        def build_dashboard(self):
            f = self.tab["Dashboard"]
            self.kpi_frame = ctk.CTkFrame(f, fg_color="transparent")
            self.kpi_frame.pack(fill="x", pady=(2, 6))
            self.chart_area = ctk.CTkScrollableFrame(f, fg_color="transparent")
            self.chart_area.pack(fill="both", expand=True)

        def refresh_dashboard(self):
            th = self.th
            for w in self.kpi_frame.winfo_children():
                w.destroy()
            for w in self.chart_area.winfo_children():
                w.destroy()
            self.charts = []
            if self.an.get("empty"):
                ctk.CTkLabel(self.kpi_frame, text="No portfolio data. Add investments and valuations, import a file, or load the sample portfolio (Data tab).",
                             text_color=th["muted"]).pack(pady=30)
                return
            items = kpi_items(self.an)
            for i, (k, v) in enumerate(items):
                card = ctk.CTkFrame(self.kpi_frame, fg_color=th["bg"], corner_radius=8)
                card.grid(row=0, column=i, padx=4, sticky="nsew")
                self.kpi_frame.grid_columnconfigure(i, weight=1)
                ctk.CTkLabel(card, text=k, font=ctk.CTkFont(size=10), text_color=th["muted"], wraplength=130).pack(anchor="w", padx=8, pady=(6, 0))
                neg = v.startswith("-")
                col = th["neg"] if (neg and "%" in v) else th["fg"]
                ctk.CTkLabel(card, text=v, font=ctk.CTkFont(size=16, weight="bold"), text_color=col).pack(anchor="w", padx=8, pady=(0, 6))
            names = list(CHART_BUILDERS)
            for i, n in enumerate(names):
                holder = ctk.CTkFrame(self.chart_area, fg_color=th["panel"], border_width=1, border_color=th["grid"])
                holder.grid(row=i // 3, column=i % 3, padx=4, pady=4, sticky="nsew")
                self.chart_area.grid_columnconfigure(i % 3, weight=1)
                try:
                    fig, hov = CHART_BUILDERS[n](self.an, th, (4.5, 2.9))
                    cv = FigureCanvasTkAgg(fig, master=holder)
                    w = cv.get_tk_widget()
                    w.pack(fill="both", expand=True)
                    attach_hover(cv, fig, hov)
                    w.bind("<Double-Button-1>", lambda e, n=n: ChartWindow(self, n))
                    cv.draw()
                    self.charts.append(cv)
                except Exception as e:  # noqa: BLE001
                    ctk.CTkLabel(holder, text=f"{n}: {e}", text_color=th["neg"]).pack()
            ctk.CTkLabel(self.chart_area, text="Tip: double-click a chart to open it enlarged with zoom / pan / save tools.", text_color=th["muted"]).grid(row=4, column=0, columnspan=3)

        # ---------------------------------------------------------------- CRUD tabs
        def build_crud_tabs(self):
            ccy = CURRENCIES
            bm_names = lambda d: [""] + [r["name"] for r in d.rows("SELECT name FROM benchmarks ORDER BY name")]  # noqa: E731
            inv_names = lambda d: [r["name"] for r in d.rows("SELECT name FROM investments ORDER BY name")]  # noqa: E731

            def inv_fields(d):
                return [dict(key="name", label="Investment name", kind="text", required=True),
                        dict(key="asset_class", label="Asset class", kind="choice", choices=d.asset_class_names(), required=True),
                        dict(key="sub_class", label="Sub-class", kind="text"),
                        dict(key="country", label="Country", kind="text"),
                        dict(key="region", label="Region (blank = from country)", kind="choice", choices=[""] + REGIONS),
                        dict(key="currency", label="Currency", kind="choice", choices=ccy, required=True),
                        dict(key="sector", label="Sector", kind="text"),
                        dict(key="inv_date", label="Investment date", kind="date", required=True),
                        dict(key="initial_value", label="Initial value (own ccy)", kind="float", required=True),
                        dict(key="benchmark", label="Benchmark", kind="choice", choices=bm_names(d)),
                        dict(key="valuation_type", label="Valuation type", kind="choice", choices=["market", "manual"], required=True),
                        dict(key="status", label="Status", kind="choice", choices=["active", "closed"]),
                        dict(key="notes", label="Notes", kind="text")]

            def inv_to_db(d, r):
                r = dict(r)
                r["benchmark_id"] = d.benchmark_id(r.pop("benchmark", None))
                r["region"] = r.get("region") or None
                if not r.get("status"):
                    r["status"] = "active"
                return r

            def inv_load(d, rid):
                x = d.rows("SELECT i.*, b.name AS benchmark FROM investments i LEFT JOIN benchmarks b ON b.id=i.benchmark_id WHERE i.id=?", (rid,))[0]
                return x

            def inv_insert(d, r):
                d.ensure_asset_class(r["asset_class"])
                d.insert("investments", inv_to_db(d, r))

            def inv_update(d, rid, r):
                d.ensure_asset_class(r["asset_class"])
                d.update("investments", rid, inv_to_db(d, r))

            def suggest_for(tab):
                row = tab.table.selected()
                if not row:
                    messagebox.showinfo("Suggest benchmark", "Select an investment first")
                    return
                self.suggest_dialog(int(row["ID"]))

            self.cruds.append(CrudTab(self.tab["Investments"], self, dict(
                name="investment", table="investments", filter="Asset Class",
                query=lambda d: d.df("""SELECT i.id AS ID, i.name AS Investment, i.asset_class AS "Asset Class", i.sub_class AS "Sub-Class",
                    i.country AS Country, COALESCE(i.region, cr.region, 'Other / Global') AS Region, i.currency AS Currency, i.sector AS Sector,
                    i.inv_date AS "Investment Date", i.initial_value AS "Initial Value", b.name AS Benchmark,
                    i.valuation_type AS Valuation, i.status AS Status,
                    (SELECT COUNT(*) FROM valuations v WHERE v.investment_id=i.id) AS "Valuations",
                    (SELECT MAX(val_date) FROM valuations v WHERE v.investment_id=i.id) AS "Latest Valuation"
                    FROM investments i LEFT JOIN benchmarks b ON b.id=i.benchmark_id LEFT JOIN country_region cr ON cr.country=i.country ORDER BY i.id"""),
                fields=inv_fields, load=inv_load, insert=inv_insert, update=inv_update,
                defaults={"currency": self.db.get("reporting_currency"), "valuation_type": "market", "status": "active"},
                extra=[("Suggest benchmark", suggest_for)])))
            self.cruds[-1].pack(fill="both", expand=True)

            self.cruds.append(CrudTab(self.tab["Valuations"], self, dict(
                name="valuation", table="valuations", filter="Investment",
                query=lambda d: d.df("SELECT v.id AS ID, i.name AS Investment, v.val_date AS Date, v.value AS Value, i.currency AS Currency, v.source AS Source FROM valuations v JOIN investments i ON i.id=v.investment_id ORDER BY i.name, v.val_date DESC"),
                fields=lambda d: [dict(key="investment", label="Investment", kind="choice", choices=inv_names(d), required=True),
                                  dict(key="val_date", label="Valuation date", kind="date", required=True),
                                  dict(key="value", label="Value (investment ccy)", kind="float", required=True),
                                  dict(key="source", label="Source", kind="text")],
                load=lambda d, rid: d.rows("SELECT v.*, i.name AS investment FROM valuations v JOIN investments i ON i.id=v.investment_id WHERE v.id=?", (rid,))[0],
                insert=lambda d, r: d.insert("valuations", {"investment_id": d.investment_id(r["investment"]), "val_date": r["val_date"], "value": r["value"], "source": r.get("source") or "manual"}),
                update=lambda d, rid, r: d.update("valuations", rid, {"investment_id": d.investment_id(r["investment"]), "val_date": r["val_date"], "value": r["value"], "source": r.get("source")}))))
            self.cruds[-1].pack(fill="both", expand=True)

            self.cruds.append(CrudTab(self.tab["Cash Flows"], self, dict(
                name="cash flow", table="cashflows", filter="Investment",
                query=lambda d: d.df("SELECT c.id AS ID, i.name AS Investment, c.flow_date AS Date, c.flow_type AS Type, c.amount AS Amount, i.currency AS Currency, c.notes AS Notes FROM cashflows c JOIN investments i ON i.id=c.investment_id ORDER BY c.flow_date DESC"),
                fields=lambda d: [dict(key="investment", label="Investment", kind="choice", choices=inv_names(d), required=True),
                                  dict(key="flow_date", label="Date", kind="date", required=True),
                                  dict(key="flow_type", label="Type", kind="choice", choices=FLOW_TYPES, required=True),
                                  dict(key="amount", label="Amount (positive)", kind="float", required=True),
                                  dict(key="notes", label="Notes", kind="text")],
                load=lambda d, rid: d.rows("SELECT c.*, i.name AS investment FROM cashflows c JOIN investments i ON i.id=c.investment_id WHERE c.id=?", (rid,))[0],
                insert=lambda d, r: d.insert("cashflows", {"investment_id": d.investment_id(r["investment"]), **{k: r.get(k) for k in ("flow_date", "flow_type", "amount", "notes")}}),
                update=lambda d, rid, r: d.update("cashflows", rid, {"investment_id": d.investment_id(r["investment"]), **{k: r.get(k) for k in ("flow_date", "flow_type", "amount", "notes")}}))))
            self.cruds[-1].pack(fill="both", expand=True)

            def ac_fields(d):
                return [dict(key="name", label="Asset class name", kind="text", required=True),
                        dict(key="target_weight", label="Target weight (%)", kind="pct"),
                        dict(key="benchmark", label="Asset-class benchmark", kind="choice", choices=bm_names(d))]

            def ac_to(d, r):
                return {"name": r["name"], "target_weight": r.get("target_weight"), "benchmark_id": d.benchmark_id(r.get("benchmark"))}

            self.cruds.append(CrudTab(self.tab["Asset Classes"], self, dict(
                name="asset class", table="asset_classes",
                query=lambda d: d.df("""SELECT a.id AS ID, a.name AS "Asset Class", a.target_weight AS "Target Weight", b.name AS Benchmark,
                    (SELECT COUNT(*) FROM investments i WHERE i.asset_class=a.name) AS Investments, CASE a.is_custom WHEN 1 THEN 'custom' ELSE 'standard' END AS Type
                    FROM asset_classes a LEFT JOIN benchmarks b ON b.id=a.benchmark_id ORDER BY a.id"""),
                fields=ac_fields, load=lambda d, rid: d.rows("SELECT a.*, b.name AS benchmark FROM asset_classes a LEFT JOIN benchmarks b ON b.id=a.benchmark_id WHERE a.id=?", (rid,))[0],
                insert=lambda d, r: d.insert("asset_classes", {**ac_to(d, r), "is_custom": 1}), update=lambda d, rid, r: d.update("asset_classes", rid, ac_to(d, r)))))
            self.cruds[-1].pack(fill="both", expand=True)

        def suggest_dialog(self, inv_id: int):
            r = self.db.rows("SELECT * FROM investments WHERE id=?", (inv_id,))[0]
            region = r["region"] or self.db.region_for_country(r["country"]) or ""
            sug = suggest_benchmarks(r["asset_class"], r["sub_class"], r["country"], region, r["currency"], self.db.get("reporting_currency"))
            win = ctk.CTkToplevel(self)
            win.title("Suggested benchmarks - " + r["name"])
            win.geometry("640x420")
            win.transient(self)
            ctk.CTkLabel(win, text="Suggestions are rules-based; choose one (or pick a custom benchmark in the Edit form).", wraplength=600).pack(pady=8)
            var = tk.IntVar(value=0)
            for i, s in enumerate(sug):
                txt = f"{s['name']}  [{s['symbol']}, {s['currency']}, {s['provider']}]\n{s['note']}  {('| ' + s['hint']) if s['hint'] else ''}"
                ctk.CTkRadioButton(win, text=txt, variable=var, value=i).pack(anchor="w", padx=20, pady=5)
            if not sug:
                ctk.CTkLabel(win, text="No catalogue suggestion - add a custom benchmark in the Benchmarks tab.").pack()

            def apply():
                if sug:
                    bid = self.db.ensure_benchmark(sug[var.get()])
                    self.db.update("investments", inv_id, {"benchmark_id": bid})
                    win.destroy()
                    self.data_changed()
                    messagebox.showinfo("Benchmark assigned", "Benchmark assigned. Fetch or import its prices in the Benchmarks tab.")
            ctk.CTkButton(win, text="Assign selected", command=apply).pack(pady=10)

        # ---------------------------------------------------------------- performance
        def build_performance(self):
            f = self.tab["Performance"]
            bar = ctk.CTkFrame(f, fg_color="transparent")
            bar.pack(fill="x")
            ctk.CTkLabel(bar, text="Level:").pack(side="left", padx=4)
            self.level_menu = ctk.CTkOptionMenu(bar, values=["Investments", "Asset Classes", "Geography", "Currency", "Sector"], command=lambda *_: self.refresh_performance(), width=150)
            self.level_menu.pack(side="left")
            ctk.CTkLabel(bar, text="  Periods use the header selector. Rows with flags are highlighted; green/red = sign of excess return.", text_color=self.th["muted"]).pack(side="left", padx=10)
            self.perf_table = DataTable(f, self.th, height=14, signal="Excess Return", filter_col=None)
            self.perf_table.pack(fill="both", expand=True, pady=4)
            self.period_table = DataTable(f, self.th, height=9, signal="Excess Return", title="Portfolio returns by period")
            self.period_table.pack(fill="x", pady=4)

        def refresh_performance(self):
            an = self.an
            if an.get("empty"):
                self.perf_table.set_data(pd.DataFrame())
                self.period_table.set_data(pd.DataFrame())
                return
            lvl = self.level_menu.get()
            if lvl == "Investments":
                c = ["ID", "Investment", "Asset Class", "Region", "Currency", "Start Value", "Net Flows", "Gain/Loss", "End Value", "Weight", "HPR", "TWR",
                     "XIRR (ann.)", "Annualised", "Benchmark", "Benchmark Return", "Excess Return", "Contribution", "FX Effect", "Flags"]
                df = an["investments"][c]
                self.perf_table.fmenu_cfg = None
            else:
                key = {"Asset Classes": "classes", "Geography": "regions", "Currency": "currencies", "Sector": "sectors"}[lvl]
                df = an[key].rename(columns={"Name": lvl[:-1] if lvl.endswith("s") else lvl})
                df = df.rename(columns={"Excess vs Weighted BM": "Excess Return", "Weighted Benchmark": "Benchmark Return"})
            self.perf_table.set_data(df)
            self.period_table.set_data(an["periods"].drop(columns=["HPR"]))

        # ---------------------------------------------------------------- benchmarks
        def build_benchmarks(self):
            f = self.tab["Benchmarks"]
            bar = ctk.CTkFrame(f, fg_color="transparent")
            bar.pack(fill="x", pady=4)
            for text, fn in [("+ Add", self.bm_add), ("Edit", self.bm_edit), ("Delete", self.bm_delete),
                             ("Add from catalogue", self.bm_catalog), ("Fetch prices (selected)", self.bm_fetch_sel),
                             ("Fetch all fetchable", self.bm_fetch_all), ("Import prices file", self.bm_import),
                             ("Fetch FX rates", self.fx_fetch), ("View prices", self.bm_view)]:
                ctk.CTkButton(bar, text=text, width=110, command=fn, fg_color=self.th["accent"] if "Fetch" in text or "Import" in text or "catalogue" in text else None).pack(side="left", padx=3)
            self.bm_table = DataTable(f, self.th, height=12, on_double=self.bm_edit, title="Benchmarks (source, dates and staleness)")
            self.bm_table.pack(fill="both", expand=True)
            ctk.CTkLabel(f, text="FX rates (USD per unit) and region benchmarks can be maintained in Settings. 'Manual' benchmarks have no free feed: use Import prices file.",
                         text_color=self.th["muted"]).pack(anchor="w")

        def refresh_benchmarks(self):
            rows = []
            for b in self.db.rows("SELECT * FROM benchmarks ORDER BY name"):
                st = self.db.rows("SELECT COUNT(*) n, MIN(price_date) a, MAX(price_date) z FROM bench_prices WHERE benchmark_id=?", (b["id"],))[0]
                last = parse_date(st["z"])
                ref = (self.eng.as_of if self.eng and self.eng.as_of else dt.date.today())
                age = (ref - last).days if last else None
                status = "NO DATA" if not st["n"] else ("STALE" if age is not None and age > float(self.db.get("bm_stale_days")) else "ok")
                rows.append({"ID": b["id"], "Benchmark": b["name"], "Symbol": b["symbol"], "Currency": b["currency"], "Provider": b["provider"],
                             "Observations": st["n"], "First": parse_date(st["a"]), "Last": last, "Age (days)": age, "Status": status,
                             "Last fetch": b["last_fetch"], "Notes": b["notes"]})
            self.bm_table.set_data(pd.DataFrame(rows))

        def _bm_fields(self):
            return [dict(key="name", label="Name", kind="text", required=True), dict(key="symbol", label="Symbol (Yahoo / ticker)", kind="text"),
                    dict(key="currency", label="Currency", kind="choice", choices=CURRENCIES, required=True),
                    dict(key="provider", label="Provider", kind="choice", choices=["Yahoo", "AlphaVantage", "Manual"]),
                    dict(key="notes", label="Notes", kind="text")]

        def bm_add(self):
            r = ask_form(self, "Add benchmark", self._bm_fields(), {"currency": "USD", "provider": "Manual"})
            if r:
                try:
                    self.db.insert("benchmarks", r)
                except Exception as e:  # noqa: BLE001
                    messagebox.showerror("Cannot save", str(e))
                self.data_changed()

        def bm_edit(self):
            row = self.bm_table.selected()
            if not row:
                return
            init = self.db.rows("SELECT * FROM benchmarks WHERE id=?", (int(row["ID"]),))[0]
            r = ask_form(self, "Edit benchmark", self._bm_fields(), init)
            if r:
                try:
                    self.db.update("benchmarks", int(row["ID"]), r)
                except Exception as e:  # noqa: BLE001
                    self.db.conn.rollback()
                    messagebox.showerror("Cannot save", str(e))
                self.data_changed()

        def bm_delete(self):
            row = self.bm_table.selected()
            if row and messagebox.askyesno("Delete benchmark", "Delete this benchmark AND its price history?"):
                self.db.delete("benchmarks", int(row["ID"]))
                self.data_changed()

        def bm_catalog(self):
            names = [f"{e['name']}  [{e['provider']}]" for e in BENCHMARK_CATALOG]
            r = ask_form(self, "Add benchmark from catalogue", [dict(key="pick", label="Catalogue entry", kind="choice", choices=names, required=True)])
            if r:
                self.db.ensure_benchmark(BENCHMARK_CATALOG[names.index(r["pick"])])
                self.data_changed()

        def _fetch_start(self) -> D:
            return (self.eng.first if self.eng and self.eng.first else D(2020, 1, 1)) - dt.timedelta(days=45)

        def _run_fetch(self, jobs: List[Tuple[str, str, Any]]):
            """jobs: (kind, label, args). Network in worker thread, DB writes on the GUI thread."""
            results: List[Tuple[str, str, Any]] = []
            key = self.db.get("api_key")
            start = self._fetch_start()

            def work():
                for kind, label, args in jobs:
                    try:
                        results.append((kind, label, args, fetch_series(args["symbol"], start, args["provider"] if args["provider"].lower().startswith("alpha") else "Yahoo", key)))
                    except Exception as e:  # noqa: BLE001
                        results.append((kind, label, args, e))
            th = threading.Thread(target=work, daemon=True)
            th.start()
            self.say(f"Downloading {len(jobs)} series...")

            def poll():
                if th.is_alive():
                    self.after(300, poll)
                    return
                ok, bad = 0, []
                for kind, label, args, res in results:
                    if isinstance(res, Exception):
                        bad.append(f"{label}: {res}")
                        continue
                    src = f"{args['provider']} {dt.date.today().isoformat()}"
                    if kind == "bm":
                        store_benchmark_prices(self.db, args["id"], res, src)
                    else:
                        store_fx_rates(self.db, label, res, args["direct"], src)
                    ok += 1
                self.db.conn.commit()
                self.data_changed()
                msg = f"{ok} series downloaded."
                if bad:
                    msg += "\n\nFailed (use the manual import template for these):\n" + "\n".join(bad[:10])
                messagebox.showinfo("Download finished", msg)
            self.after(300, poll)

        def _bm_job(self, b):
            if not fetchable(b):
                return None
            return ("bm", b["name"], {"id": b["id"], "symbol": b["symbol"], "provider": b["provider"]})

        def bm_fetch_sel(self):
            row = self.bm_table.selected()
            if not row:
                messagebox.showinfo("Fetch", "Select a benchmark first")
                return
            b = self.db.rows("SELECT * FROM benchmarks WHERE id=?", (int(row["ID"]),))[0]
            job = self._bm_job(b)
            if not job:
                messagebox.showinfo("Manual benchmark", f"'{b['name']}' has no free data feed. Use 'Import prices file' with the benchmark price template.")
                return
            self._run_fetch([job])

        def bm_fetch_all(self):
            jobs = [j for j in (self._bm_job(b) for b in self.db.rows("SELECT * FROM benchmarks")) if j]
            if not jobs:
                messagebox.showinfo("Fetch", "No benchmark has a fetchable provider/symbol.")
                return
            self._run_fetch(jobs)

        def fx_fetch(self):
            need = sorted({r["currency"] for r in self.db.rows("SELECT DISTINCT currency FROM investments")} | {b["currency"] for b in self.db.rows("SELECT DISTINCT currency FROM benchmarks")})
            need = [c for c in need if c and c != "USD"]
            if not need:
                messagebox.showinfo("FX", "Only USD is in use - no FX rates required.")
                return
            jobs = []
            for c in need:
                symbol, direct = fx_symbol(c)
                jobs.append(("fx", c, {"symbol": symbol, "provider": "Yahoo", "direct": direct}))
            self._run_fetch(jobs)

        def bm_import(self):
            p = filedialog.askopenfilename(filetypes=[("Excel / CSV", "*.xlsx *.csv")])
            if p:
                self.do_import(p, "BenchmarkPrices" if p.lower().endswith(".csv") else None)

        def bm_view(self):
            row = self.bm_table.selected()
            if not row:
                return
            win = ctk.CTkToplevel(self)
            win.title("Prices - " + row["Benchmark"])
            win.geometry("620x520")
            t = DataTable(win, self.th, height=20)
            t.pack(fill="both", expand=True, padx=8, pady=8)
            prices = self.db.df("SELECT price_date AS Date, value AS Value, source AS Source FROM bench_prices WHERE benchmark_id=? ORDER BY price_date DESC", (int(row["ID"]),))
            prices.attrs["fmt"] = {"Value": "price"}
            t.set_data(prices)

        # ---------------------------------------------------------------- analysis
        def build_analysis_tab(self):
            self.sub = ctk.CTkTabview(self.tab["Analysis"], fg_color=self.th["panel"], segmented_button_selected_color=self.th["accent"],
                                       segmented_button_fg_color=self.th["header"], segmented_button_unselected_color=self.th["header"],
                                       text_color=self.th["header_fg"])
            self.sub.pack(fill="both", expand=True)
            self.stacks = {}
            for key, label in [("attribution", "Attribution"), ("risk", "Risk & Return"), ("yoy", "Year-on-Year"), ("allocation", "Allocation & Rebalancing"),
                               ("currency", "Currency & Sector"), ("geo", "Geography"), ("class_vs_bm", "Asset Class vs BM"), ("inv_vs_bm", "Investment vs BM")]:
                t = self.sub.add(label)
                sv = StackView(t, self)
                sv.pack(fill="both", expand=True)
                self.stacks[key] = sv

        def refresh_analysis(self):
            if self.an.get("empty"):
                for sv in self.stacks.values():
                    sv.show([("No data", "Add or import data to see analysis.")])
                return
            for key, sv in self.stacks.items():
                blocks: List[Tuple[str, Any]] = []
                for title, df, _ in section_tables(self.an, key):
                    if df is not None and not df.empty:
                        blocks.append((title, df))
                if key == "attribution":
                    chk = self.an["attribution_check"]
                    blocks.append(("Reconciliation", recon_text(chk) + "\n" + "\n".join(self.an["brinson_notes"])))
                if key == "risk" and self.an["risk"].get("insufficient"):
                    blocks.insert(0, ("Risk metrics", f"Not displayed: {self.an['risk']['n']} monthly observations available, {self.an['risk']['min_months']} required (Settings > min_months)."))
                sv.show(blocks)

        # ---------------------------------------------------------------- commentary
        def build_commentary(self):
            f = self.tab["Commentary"]
            bar = ctk.CTkFrame(f, fg_color="transparent")
            bar.pack(fill="x")
            ctk.CTkButton(bar, text="Regenerate from data", command=self.regen_commentary).pack(side="left", padx=4)
            ctk.CTkButton(bar, text="Save edits", command=self.save_commentary, fg_color=self.th["accent"]).pack(side="left", padx=4)
            ctk.CTkLabel(bar, text="Text is generated only from calculated data. Edit freely - saved edits are used in the Excel/PDF reports.", text_color=self.th["muted"]).pack(side="left", padx=10)
            sc = ctk.CTkScrollableFrame(f, fg_color="transparent")
            sc.pack(fill="both", expand=True)
            self.comm_boxes = {}
            for s in COMMENTARY_SECTIONS:
                ctk.CTkLabel(sc, text=s, font=ctk.CTkFont(size=13, weight="bold"), text_color=self.th["accent"]).pack(anchor="w", pady=(8, 0))
                tb = ctk.CTkTextbox(sc, height=95, wrap="word")
                tb.pack(fill="x")
                self.comm_boxes[s] = tb

        def refresh_commentary(self):
            c = self.an.get("commentary", {})
            for s, tb in self.comm_boxes.items():
                tb.delete("1.0", "end")
                tb.insert("1.0", c.get(s, ""))

        def save_commentary(self):
            now = dt.datetime.now().isoformat(timespec="seconds")
            for s, tb in self.comm_boxes.items():
                self.db.conn.execute("INSERT INTO commentary(section,text,updated) VALUES(?,?,?) ON CONFLICT(section) DO UPDATE SET text=excluded.text, updated=excluded.updated", (s, tb.get("1.0", "end").strip(), now))
            self.db.audit("UPDATE", "commentary", "-", None, None, "commentary edited")
            self.db.conn.commit()
            if not self.an.get("empty"):
                self.an["commentary"] = {s: tb.get("1.0", "end").strip() for s, tb in self.comm_boxes.items()}
            self.say("Commentary saved")

        def regen_commentary(self):
            self.db.conn.execute("DELETE FROM commentary")
            self.db.conn.commit()
            self.recompute()

        # ---------------------------------------------------------------- reports
        def build_reports(self):
            f = self.tab["Reports"]
            ctk.CTkLabel(f, text="Select report sections, then export. 'Custom Report' = any combination of sections with your own title.", text_color=self.th["muted"]).pack(anchor="w", pady=4)
            row = ctk.CTkFrame(f, fg_color="transparent")
            row.pack(fill="x")
            ctk.CTkLabel(row, text="Report title:").pack(side="left", padx=4)
            self.rep_title = ctk.CTkEntry(row, width=380)
            self.rep_title.insert(0, "Portfolio Performance Report")
            self.rep_title.pack(side="left")
            self.sec_vars = {}
            box = ctk.CTkFrame(f, fg_color=self.th["bg"])
            box.pack(fill="x", pady=8, padx=2)
            for i, (k, lab) in enumerate(REPORT_SECTIONS):
                v = tk.BooleanVar(value=True)
                self.sec_vars[k] = v
                ctk.CTkCheckBox(box, text=lab, variable=v).grid(row=i % 8, column=i // 8, sticky="w", padx=14, pady=3)
            bt = ctk.CTkFrame(f, fg_color="transparent")
            bt.pack(fill="x", pady=4)
            ctk.CTkButton(bt, text="Executive Portfolio Report preset", command=lambda: self.preset(["exec", "classes", "geo", "class_vs_bm", "port_vs_bm", "allocation", "investments", "commentary", "quality"])).pack(side="left", padx=4)
            ctk.CTkButton(bt, text="Select all", command=lambda: self.preset(SECTION_KEYS), fg_color="gray50").pack(side="left", padx=4)
            ctk.CTkButton(bt, text="Clear", command=lambda: self.preset([]), fg_color="gray50").pack(side="left", padx=4)
            bt2 = ctk.CTkFrame(f, fg_color="transparent")
            bt2.pack(fill="x", pady=10)
            ctk.CTkButton(bt2, text="Export Excel report", width=170, height=36, command=lambda: self.export_report("xlsx"), fg_color=self.th["accent"]).pack(side="left", padx=4)
            ctk.CTkButton(bt2, text="Export PDF report", width=170, height=36, command=lambda: self.export_report("pdf"), fg_color=self.th["accent"]).pack(side="left", padx=4)
            ctk.CTkButton(bt2, text="Export both", width=140, height=36, command=lambda: self.export_report("both")).pack(side="left", padx=4)
            self.rep_msg = ctk.CTkLabel(f, text="", text_color=self.th["muted"], justify="left")
            self.rep_msg.pack(anchor="w", pady=6)

        def preset(self, keys):
            for k, v in self.sec_vars.items():
                v.set(k in keys)

        def selected_sections(self) -> List[str]:
            return [k for k, v in self.sec_vars.items() if v.get()]

        def export_report(self, kind: str):
            if self.an.get("empty"):
                messagebox.showinfo("Export", "No data to report.")
                return
            secs = self.selected_sections()
            if not secs:
                messagebox.showinfo("Export", "Select at least one section.")
                return
            title = self.rep_title.get().strip() or "Portfolio Performance Report"
            stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
            folder = filedialog.askdirectory(title="Choose output folder")
            if not folder:
                return
            made = []
            try:
                self.say("Building report...")
                if kind in ("xlsx", "both"):
                    made.append(write_excel(self.an, Path(folder) / f"Portfolio_Report_{stamp}.xlsx", secs, title))
                if kind in ("pdf", "both"):
                    made.append(write_pdf(self.an, Path(folder) / f"Portfolio_Report_{stamp}.pdf", secs, title, self.db.get("theme")))
                self.db.audit("EXPORT", "report", "-", None, {"sections": secs}, "; ".join(str(m) for m in made))
                self.db.conn.commit()
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                messagebox.showerror("Export failed", str(e))
                return
            self.rep_msg.configure(text="Created:\n" + "\n".join(str(m) for m in made))
            self.say("Report created")
            if messagebox.askyesno("Report created", "Open the output folder?"):
                try:
                    os.startfile(folder)  # type: ignore[attr-defined]
                except Exception:
                    pass

        # ---------------------------------------------------------------- data
        def build_data(self):
            f = self.tab["Data"]
            bar = ctk.CTkFrame(f, fg_color="transparent")
            bar.pack(fill="x", pady=4)
            self.kind_menu = ctk.CTkOptionMenu(bar, values=["Auto-detect"] + list(TEMPLATE_SPECS), width=150)
            self.kind_menu.pack(side="left", padx=4)
            for text, fn in [("Import Excel/CSV", self.import_dialog), ("Download templates", self.templates_dialog), ("Export all data (xlsx)", self.export_all),
                             ("Backup database", self.backup), ("Restore backup", self.restore), ("Load SAMPLE data", self.load_sample), ("Clear all data", self.clear_all)]:
                ctk.CTkButton(bar, text=text, width=130, command=fn, fg_color="#B23B3B" if "Clear" in text else None).pack(side="left", padx=3)
            self.dq_table = DataTable(f, self.th, height=9, title="Data-quality and missing-data warnings", signal=None)
            self.dq_table.pack(fill="both", expand=True, pady=4)
            self.audit_table = DataTable(f, self.th, height=9, title="Audit trail (latest 500 changes)")
            self.audit_table.pack(fill="both", expand=True, pady=4)

        def refresh_data(self):
            q = pd.DataFrame(self.an.get("quality", []), columns=["Severity", "Category", "Message"])
            self.dq_table.set_data(q)
            self.audit_table.set_data(self.db.df("SELECT ts AS Time, action AS Action, table_name AS 'Table', record_id AS Record, old_value AS Old, new_value AS New, note AS Note FROM audit_log ORDER BY id DESC LIMIT 500"))

        def do_import(self, path, kind=None):
            try:
                rep = import_file(self.db, path, kind)
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Import failed", str(e))
                return
            self.data_changed()
            win = ctk.CTkToplevel(self)
            win.title("Import result")
            win.geometry("760x520")
            tb = ctk.CTkTextbox(win, wrap="word")
            tb.pack(fill="both", expand=True, padx=8, pady=8)
            tb.insert("1.0", rep.summary() + "\n\nERRORS (rows not imported):\n" + ("\n".join(rep.errors[:200]) or "none") + "\n\nWARNINGS:\n" + ("\n".join(rep.warnings[:200]) or "none"))

        def import_dialog(self):
            p = filedialog.askopenfilename(filetypes=[("Excel / CSV", "*.xlsx *.xlsm *.csv")])
            if p:
                k = self.kind_menu.get()
                self.do_import(p, None if k.startswith("Auto") else k)

        def templates_dialog(self):
            folder = filedialog.askdirectory(title="Folder for import templates")
            if folder:
                write_template_workbook(Path(folder) / "import_template.xlsx")
                write_template_csvs(Path(folder) / "csv_templates")
                messagebox.showinfo("Templates", f"Saved to {folder}")

        def export_all(self):
            p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")], initialfile="portfolio_data_export.xlsx")
            if p:
                export_database_xlsx(self.db, p)
                messagebox.showinfo("Export", "Data exported (re-importable).")

        def backup(self):
            p = filedialog.asksaveasfilename(defaultextension=".db", filetypes=[("SQLite database", "*.db")], initialfile=f"portfolio_backup_{dt.date.today():%Y%m%d}.db")
            if p:
                self.db.backup_to(p)
                messagebox.showinfo("Backup", "Backup created.")

        def restore(self):
            p = filedialog.askopenfilename(filetypes=[("SQLite database", "*.db *.sqlite")])
            if p and messagebox.askyesno("Restore", "This REPLACES all current data with the backup. Continue?"):
                try:
                    self.db.restore_from(p)
                except Exception as e:  # noqa: BLE001
                    messagebox.showerror("Restore failed", str(e))
                    return
                self.th = theme_of(self.db.get("theme"))
                self.build_ui()
                self.recompute()

        def load_sample(self):
            if messagebox.askyesno("Load sample", "Replace current portfolio data with the SYNTHETIC sample portfolio?"):
                load_sample_data(self.db)
                self.data_changed()

        def clear_all(self):
            if messagebox.askyesno("Clear all", "Delete ALL investments, valuations, flows, benchmarks and FX data? (Backup first!)"):
                self.db.clear_portfolio_data()
                self.data_changed()

        # ---------------------------------------------------------------- settings
        def build_settings(self):
            f = self.tab["Settings"]
            sc = ctk.CTkScrollableFrame(f, fg_color="transparent")
            sc.pack(fill="both", expand=True)
            self.set_vars = {}
            s = self.db.settings()
            choices = {"theme": list(THEMES), "return_basis": ["net", "gross"], "duplicate_policy": ["skip", "overwrite"], "api_provider": ["Yahoo", "AlphaVantage"],
                       "reporting_currency": CURRENCIES, "benchmark_fx_adjust": ["1", "0"], "fy_start_month": [str(i) for i in range(1, 13)]}
            for k in DEFAULT_SETTINGS:
                row = ctk.CTkFrame(sc, fg_color="transparent")
                row.pack(fill="x", pady=2)
                ctk.CTkLabel(row, text=k, width=180, anchor="w", font=ctk.CTkFont(weight="bold")).pack(side="left")
                v = tk.StringVar(value=s.get(k, ""))
                self.set_vars[k] = v
                if k in choices:
                    ctk.CTkComboBox(row, variable=v, values=choices[k], width=220).pack(side="left")
                else:
                    ctk.CTkEntry(row, textvariable=v, width=220, show="*" if k == "api_key" else "").pack(side="left")
                ctk.CTkLabel(row, text=SETTING_HELP.get(k, ""), text_color=self.th["muted"]).pack(side="left", padx=10)
            bt = ctk.CTkFrame(sc, fg_color="transparent")
            bt.pack(fill="x", pady=10)
            ctk.CTkButton(bt, text="Save settings", command=self.save_settings, fg_color=self.th["accent"]).pack(side="left", padx=4)
            ctk.CTkButton(bt, text="Country → Region mapping", command=self.mapping_window).pack(side="left", padx=4)
            ctk.CTkButton(bt, text="Region benchmarks", command=self.region_bm_window).pack(side="left", padx=4)
            ctk.CTkButton(bt, text="FX rates", command=self.fx_window).pack(side="left", padx=4)

        def save_settings(self):
            for k, v in self.set_vars.items():
                val = v.get().strip()
                if k == "reporting_currency":
                    val = val.upper()
                if k in ("as_of_date",) and val and parse_date(val) is None:
                    messagebox.showerror("Invalid", "as_of_date must be YYYY-MM-DD or blank")
                    return
                if k in ("risk_free_rate", "drift_tolerance", "deviation_threshold", "concentration_limit", "min_months", "stale_days_market", "stale_days_manual", "bm_stale_days", "fy_start_month") and parse_float(val) is None:
                    messagebox.showerror("Invalid", f"{k} must be numeric")
                    return
                self.db.set(k, val)
            self.th = theme_of(self.db.get("theme"))
            self.build_ui()
            self.recompute()

        def mapping_window(self):
            win = ctk.CTkToplevel(self)
            win.title("Country → Region mapping (custom regions allowed)")
            win.geometry("620x560")
            t = DataTable(win, self.th, height=18, hide=())
            t.pack(fill="both", expand=True, padx=8, pady=8)

            def load():
                t.set_data(self.db.df("SELECT country AS Country, region AS Region FROM country_region ORDER BY region, country"))

            def add():
                r = ask_form(win, "Map country", [dict(key="country", label="Country", kind="text", required=True), dict(key="region", label="Region", kind="choice", choices=REGIONS, required=True)])
                if r:
                    self.db.conn.execute("INSERT OR REPLACE INTO country_region VALUES(?,?)", (r["country"], r["region"]))
                    self.db.audit("UPSERT", "country_region", r["country"], None, r)
                    self.db.conn.commit()
                    load()
                    self.recompute()

            def rm():
                s = t.selected()
                if s:
                    self.db.conn.execute("DELETE FROM country_region WHERE country=?", (s["Country"],))
                    self.db.audit("DELETE", "country_region", s["Country"], s, None)
                    self.db.conn.commit()
                    load()
                    self.recompute()
            bt = ctk.CTkFrame(win, fg_color="transparent")
            bt.pack()
            ctk.CTkButton(bt, text="Add / change", command=add).pack(side="left", padx=4)
            ctk.CTkButton(bt, text="Remove", command=rm, fg_color="#B23B3B").pack(side="left", padx=4)
            load()

        def region_bm_window(self):
            regs = sorted(set(REGIONS) | {m["region"] for m in self.eng.meta.values()} if self.eng else set(REGIONS))
            r = ask_form(self, "Region benchmark", [dict(key="region", label="Region", kind="choice", choices=regs, required=True),
                                                    dict(key="bm", label="Benchmark (blank = none)", kind="choice", choices=[""] + [x["name"] for x in self.db.rows("SELECT name FROM benchmarks ORDER BY name")])])
            if r:
                bid = self.db.benchmark_id(r.get("bm"))
                self.db.conn.execute("INSERT OR REPLACE INTO region_benchmarks(region,benchmark_id) VALUES(?,?)", (r["region"], bid))
                self.db.audit("UPSERT", "region_benchmarks", r["region"], None, r)
                self.db.conn.commit()
                self.recompute()

        def fx_window(self):
            win = ctk.CTkToplevel(self)
            win.title("FX rates (USD per 1 unit of currency)")
            win.geometry("700x560")
            tab = CrudTab(win, self, dict(
                name="FX rate", table="fx_rates", filter="Currency",
                query=lambda d: d.df("SELECT id AS ID, currency AS Currency, rate_date AS Date, usd_per_unit AS 'USD per unit', source AS Source FROM fx_rates ORDER BY currency, rate_date DESC"),
                fields=[dict(key="currency", label="Currency", kind="choice", choices=CURRENCIES, required=True), dict(key="rate_date", label="Date", kind="date", required=True),
                        dict(key="usd_per_unit", label="USD per unit", kind="float", required=True), dict(key="source", label="Source", kind="text")],
                load=lambda d, rid: d.rows("SELECT * FROM fx_rates WHERE id=?", (rid,))[0],
                insert=lambda d, r: d.insert("fx_rates", {**r, "source": r.get("source") or "manual"}), update=lambda d, rid, r: d.update("fx_rates", rid, r)))
            tab.pack(fill="both", expand=True)

        # ---------------------------------------------------------------- tests
        def build_tests(self):
            f = self.tab["Tests"]
            bar = ctk.CTkFrame(f, fg_color="transparent")
            bar.pack(fill="x", pady=4)
            ctk.CTkButton(bar, text="Run automated tests", command=self.run_tests_ui, fg_color=self.th["accent"]).pack(side="left", padx=4)
            self.test_summary = ctk.CTkLabel(bar, text="Not run yet", font=ctk.CTkFont(size=14, weight="bold"))
            self.test_summary.pack(side="left", padx=12)
            self.test_table = DataTable(f, self.th, height=24, hide=())
            self.test_table.pack(fill="both", expand=True)
            self.test_table.tree.tag_configure("FAIL", foreground=self.th["neg"])

        def run_tests_ui(self):
            self.say("Running tests (this uses temporary databases, your data is untouched)...")
            res = run_test_suite(include_gui=False)
            res += self.controls_check()
            df = pd.DataFrame(res, columns=["Test", "Status", "Detail"])
            self.test_table.set_data(df)
            for iid in self.test_table.tree.get_children():
                if self.test_table.view.iloc[int(iid)]["Status"] != "PASS":
                    self.test_table.tree.item(iid, tags=("neg",))
            n_pass = int((df["Status"] == "PASS").sum())
            self.test_summary.configure(text=f"{n_pass} / {len(df)} PASSED" + ("" if n_pass == len(df) else f"   ({len(df) - n_pass} FAILED/ERROR/SKIPPED)"),
                                        text_color=self.th["pos"] if n_pass == len(df) else self.th["neg"])
            self.say("Tests finished")

        def controls_check(self) -> List[Tuple[str, str, str]]:
            """Exercise live GUI controls (tabs, periods, table search/sort/filter)."""
            out = []

            def chk(name, fn):
                try:
                    fn()
                    out.append(("GUI live: " + name, "PASS", ""))
                except Exception as e:  # noqa: BLE001
                    out.append(("GUI live: " + name, "FAIL", f"{type(e).__name__}: {e}"))
            cur_tab, cur_period = self.tabs.get(), self.period_key

            def tabs():
                for n in self.TAB_NAMES:
                    self.tabs.set(n)
                    self.update_idletasks()
                self.tabs.set(cur_tab)

            def periods():
                for p in PERIODS:
                    self.period_key = p
                    self.recompute()
                self.period_key = cur_period
                self.recompute()

            def table():
                t = self.perf_table
                if t.src.empty:
                    raise AssertionError("performance table empty")
                t._sort(t.src.columns[1])
                t._sort(t.src.columns[1])
                t.q.set("zzzz-no-match")
                assert len(t.view) == 0, "search did not filter"
                t.q.set("")
                assert len(t.view) == len(t.src)

            def levels():
                for lv in ["Investments", "Asset Classes", "Geography", "Currency", "Sector"]:
                    self.level_menu.set(lv)
                    self.refresh_performance()
                    assert len(self.perf_table.src) > 0, lv
                self.level_menu.set("Investments")
                self.refresh_performance()

            def charts():
                assert len(self.charts) == len(CHART_BUILDERS), f"{len(self.charts)} charts drawn"

            chk("select every tab", tabs)
            chk("switch every reporting period", periods)
            chk("table search / sort", table)
            chk("performance level selector", levels)
            chk("dashboard charts rendered", charts)
            return out


# --------------------------------------------------------------------------
# 8. AUTOMATED TESTS  (independent hand-calculated expectations)
# --------------------------------------------------------------------------
def _mk(invs, bms=None, fx=None, settings=None, as_of=None):
    """Build an in-memory DB + Engine from compact specs.
    inv: dict(name, ac, ccy, start, init, vals{date:v}, flows[(date,type,amt)], bm, country)
    bms: {name: (ccy, {date: price})}   fx: {ccy: {date: usd_per_unit}}"""
    db = Database(":memory:")
    for k, v in (settings or {}).items():
        db.set(k, v)
    bid = {}
    for n, (ccy, px) in (bms or {}).items():
        bid[n] = db.insert("benchmarks", {"name": n, "currency": ccy, "provider": "Manual"})
        db.bulk_series("bench_prices", "benchmark_id", "price_date", "value", [(bid[n], d.isoformat(), v) for d, v in px.items()], True, "test")
    for c, px in (fx or {}).items():
        db.bulk_series("fx_rates", "currency", "rate_date", "usd_per_unit", [(c, d.isoformat(), v) for d, v in px.items()], True, "test")
    ids = {}
    for iv in invs:
        db.ensure_asset_class(iv.get("ac", "Listed Equities"))
        i = db.insert("investments", {"name": iv["name"], "asset_class": iv.get("ac", "Listed Equities"), "country": iv.get("country", "United States"),
                                      "currency": iv.get("ccy", "USD"), "inv_date": iv["start"].isoformat(), "initial_value": iv["init"],
                                      "benchmark_id": bid.get(iv.get("bm")), "valuation_type": iv.get("vt", "market"), "sector": iv.get("sector", "")})
        ids[iv["name"]] = i
        db.bulk_series("valuations", "investment_id", "val_date", "value", [(i, d.isoformat(), v) for d, v in iv.get("vals", {}).items()], True, "test")
        for d, t, a in iv.get("flows", []):
            db.insert("cashflows", {"investment_id": i, "flow_date": d.isoformat(), "flow_type": t, "amount": a})
    return db, Engine(db, as_of), ids


_SAMPLE_CACHE: Dict[str, Any] = {}


def _sample():
    if "db" not in _SAMPLE_CACHE:
        db = Database(":memory:")
        load_sample_data(db)
        _SAMPLE_CACHE["db"] = db
        _SAMPLE_CACHE["eng"] = Engine(db)
        _SAMPLE_CACHE["an"] = build_analysis(_SAMPLE_CACHE["eng"], "YTD")
    return _SAMPLE_CACHE["db"], _SAMPLE_CACHE["eng"], _SAMPLE_CACHE["an"]


class T01_ReturnMath(unittest.TestCase):
    def test_hpr_no_flows(self):
        db, e, ids = _mk([dict(name="A", start=D(2024, 1, 31), init=100, vals={D(2024, 2, 29): 110})])
        r = e.calc([ids["A"]], D(2024, 1, 31), D(2024, 2, 29))
        self.assertAlmostEqual(r.hpr, 0.10, 12)
        self.assertAlmostEqual(r.twr, 0.10, 12)
        self.assertAlmostEqual(r.gain, 10.0, 9)

    def test_twr_chain_with_end_of_period_contribution(self):
        # 100 -> 121 incl. 10 contribution (11%), then 121 -> 133.1 (10%) => 1.11*1.10-1 = 22.1%
        db, e, ids = _mk([dict(name="A", start=D(2024, 1, 31), init=100, vals={D(2024, 2, 29): 121, D(2024, 3, 31): 133.1},
                               flows=[(D(2024, 2, 29), "contribution", 10)])])
        r = e.calc([ids["A"]], D(2024, 1, 31), D(2024, 3, 31))
        self.assertAlmostEqual(r.twr, 0.221, 12)
        self.assertAlmostEqual(r.gain, 133.1 - 100 - 10, 9)
        self.assertAlmostEqual(r.net_flow, 10.0, 9)

    def test_modified_dietz_mid_period_flow(self):
        # 1000 -> 1300 with +200 on day 15 of 30: gain 100, denominator 1000+200*0.5 = 1100
        db, e, ids = _mk([dict(name="A", start=D(2024, 1, 1), init=1000, vals={D(2024, 1, 31): 1300},
                               flows=[(D(2024, 1, 16), "contribution", 200)])])
        r = e.calc([ids["A"]], D(2024, 1, 1), D(2024, 1, 31))
        self.assertAlmostEqual(r.hpr, 100 / 1100, 12)
        self.assertAlmostEqual(r.twr, 100 / 1100, 12)

    def test_distribution_is_income_and_adds_to_return(self):
        # value 100 -> 100 after paying 5 distribution => gain 5, return 5%, realised income 5
        db, e, ids = _mk([dict(name="A", start=D(2024, 1, 31), init=100, vals={D(2024, 2, 29): 100}, flows=[(D(2024, 2, 29), "distribution", 5)])])
        r = e.calc([ids["A"]], D(2024, 1, 31), D(2024, 2, 29))
        self.assertAlmostEqual(r.twr, 0.05, 12)
        self.assertAlmostEqual(r.income, 5.0, 9)
        self.assertAlmostEqual(r.unrealised, 0.0, 9)

    def test_xirr_two_years(self):
        self.assertAlmostEqual(xirr([(D(2022, 1, 1), -1000), (D(2024, 1, 1), 1210)]), 0.10, 9)

    def test_xirr_multiple_flows(self):
        # -100, -100, +231 at 365-day spacing => exactly 10%
        self.assertAlmostEqual(xirr([(D(2021, 1, 1), -100), (D(2022, 1, 1), -100), (D(2023, 1, 1), 231)]), 0.10, 9)

    def test_xirr_negative_and_invalid(self):
        self.assertAlmostEqual(xirr([(D(2022, 1, 1), -100), (D(2023, 1, 1), 90)]), -0.10, 9)
        self.assertIsNone(xirr([(D(2022, 1, 1), -100)]))
        self.assertIsNone(xirr([(D(2022, 1, 1), 100), (D(2023, 1, 1), 100)]))

    def test_xirr_matches_group_two_years(self):
        db, e, ids = _mk([dict(name="A", start=D(2022, 1, 1), init=1000, vals={D(2024, 1, 1): 1210})])
        r = e.calc([ids["A"]], D(2022, 1, 1), D(2024, 1, 1))
        self.assertAlmostEqual(r.xirr, 0.10, 9)
        self.assertAlmostEqual(r.annualised, 0.10, 9)   # (1.21)^(365/730)-1

    def test_cagr(self):
        self.assertAlmostEqual(cagr(100, 133.1, 3), 0.10, 12)
        self.assertIsNone(cagr(0, 10, 1))
        self.assertAlmostEqual(annualise(0.21, 730), 0.10, 9)
        self.assertIsNone(annualise(0.05, 200))     # shorter than a year is not annualised

    def test_fees_net_vs_gross(self):
        spec = dict(name="A", start=D(2024, 1, 31), init=100, vals={D(2024, 2, 29): 108}, flows=[(D(2024, 2, 29), "fee", 2)])
        db, e, ids = _mk([spec])
        self.assertAlmostEqual(e.calc([ids["A"]], D(2024, 1, 31), D(2024, 2, 29)).twr, 0.08, 12)    # net: fee already inside valuation
        db, e, ids = _mk([spec], settings={"return_basis": "gross"})
        self.assertAlmostEqual(e.calc([ids["A"]], D(2024, 1, 31), D(2024, 2, 29)).twr, 0.10, 12)    # gross: fee added back


class T02_GroupReturns(unittest.TestCase):
    def setUp(self):
        s, m = D(2024, 1, 31), D(2024, 2, 29)
        self.db, self.e, self.ids = _mk([
            dict(name="A", ac="Listed Equities", start=s, init=100, vals={m: 110}),
            dict(name="B", ac="Listed Equities", start=s, init=300, vals={m: 270}),
            dict(name="C", ac="Real Estate", start=s, init=100, vals={m: 120})])
        self.s, self.m = s, m

    def test_asset_class_return_is_beginning_weighted(self):
        r = self.e.calc([self.ids["A"], self.ids["B"]], self.s, self.m)
        self.assertAlmostEqual(r.twr, -0.05, 12)                          # (110+270-400)/400
        self.assertAlmostEqual(0.25 * 0.10 + 0.75 * -0.10, r.twr, 12)     # = sum(w_i r_i)
        self.assertAlmostEqual(r.start_w[self.ids["B"]], 0.75, 12)

    def test_portfolio_equals_asset_class_weights(self):
        p = self.e.calc(None, self.s, self.m)
        x = self.e.calc([self.ids["A"], self.ids["B"]], self.s, self.m).twr
        y = self.e.calc([self.ids["C"]], self.s, self.m).twr
        self.assertAlmostEqual(p.twr, 0.8 * x + 0.2 * y, 12)
        self.assertAlmostEqual(p.twr, 0.0, 12)

    def test_contributions(self):
        p = self.e.calc(None, self.s, self.m)
        self.assertAlmostEqual(p.contrib[self.ids["A"]], 0.02, 12)
        self.assertAlmostEqual(p.contrib[self.ids["B"]], -0.06, 12)
        self.assertAlmostEqual(p.contrib[self.ids["C"]], 0.04, 12)
        self.assertAlmostEqual(sum(p.contrib.values()), p.twr, 12)

    def test_portfolio_twr_uses_subperiods_not_average(self):
        # A: 100 ->(+100 flow, 10%) 210 -> 231 ; B: 100 -> 100 -> 90
        d0, d1, d2 = D(2024, 1, 31), D(2024, 2, 29), D(2024, 3, 31)
        db, e, ids = _mk([dict(name="A", start=d0, init=100, vals={d1: 210, d2: 231}, flows=[(d1, "contribution", 100)]),
                          dict(name="B", start=d0, init=100, vals={d1: 100, d2: 90})])
        p = e.calc(None, d0, d2)
        expected = 1.05 * (321 / 310) - 1
        self.assertAlmostEqual(p.twr, expected, 12)
        naive = ((1.1 * 1.1 - 1) + (1.0 * 0.9 - 1)) / 2
        self.assertGreater(abs(p.twr - naive), 0.02)                      # differs from simple average (5.5%)
        self.assertAlmostEqual(sum(p.contrib.values()), p.twr, 12)         # Carino reconciliation over 2 sub-periods
        self.assertGreater(p.contrib[ids["A"]], 0)
        self.assertLess(p.contrib[ids["B"]], 0)
        self.assertAlmostEqual(p.gain, 321 - 200 - 100, 9)

    def test_rebalancing_flows_do_not_distort_return(self):
        # transfer 50 from A to B at month end: no change in total TWR
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="A", start=d0, init=100, vals={d1: 60}, flows=[(d1, "withdrawal", 50)]),
                          dict(name="B", start=d0, init=100, vals={d1: 160}, flows=[(d1, "contribution", 50)])])
        p = e.calc(None, d0, d1)
        self.assertAlmostEqual(p.twr, 0.10, 12)    # A: 60+50-100=+10 ; B: 160-50-100=+10 => 20/200
        self.assertAlmostEqual(p.net_flow, 0.0, 9)

    def test_history_shorter_than_period_is_not_fabricated(self):
        r = self.e.calc(None, D(2023, 1, 31), self.m)
        self.assertFalse(r.valid)
        self.assertIsNone(r.twr)

    def test_new_investment_mid_period_enters_as_contribution(self):
        d0, d1, d2 = D(2024, 1, 31), D(2024, 2, 29), D(2024, 3, 31)
        db, e, ids = _mk([dict(name="A", start=d0, init=100, vals={d1: 100, d2: 100}),
                          dict(name="B", start=d1, init=100, vals={d2: 110})])
        p = e.calc(None, d0, d2)
        self.assertAlmostEqual(p.twr, 10 / 200, 12)          # only sub-period 2: gain 10 on 200
        self.assertAlmostEqual(p.net_flow, 100, 9)


class T03_Periods(unittest.TestCase):
    def test_bounds(self):
        a = D(2025, 5, 31)
        self.assertEqual(period_bounds("MTD", a), (D(2025, 4, 30), a))
        self.assertEqual(period_bounds("QTD", a), (D(2025, 3, 31), a))
        self.assertEqual(period_bounds("YTD", a), (D(2024, 12, 31), a))
        self.assertEqual(period_bounds("FYTD", a, 4), (D(2025, 3, 31), a))
        self.assertEqual(period_bounds("FYTD", D(2025, 2, 28), 4), (D(2024, 3, 31), D(2025, 2, 28)))
        self.assertEqual(period_bounds("1Y", a)[0], D(2024, 5, 31))
        self.assertEqual(period_bounds("3Y", a)[0], D(2022, 5, 31))
        self.assertEqual(period_bounds("5Y", a)[0], D(2020, 5, 31))
        self.assertEqual(period_bounds("1Y", D(2024, 2, 29))[0], D(2023, 2, 28))
        self.assertEqual(period_bounds("ITD", a, first=D(2020, 1, 31))[0], D(2020, 1, 31))
        self.assertEqual(period_bounds("CUSTOM", a, custom=(D(2025, 1, 1), D(2025, 2, 1))), (D(2025, 1, 1), D(2025, 2, 1)))
        self.assertEqual(shift_back_year(D(2024, 2, 29), D(2025, 2, 28)), (D(2023, 2, 28), D(2024, 2, 29)))  # month-end stays month-end

    def test_calendar_helpers(self):
        self.assertEqual(add_months(D(2024, 1, 31), 1), D(2024, 2, 29))
        self.assertEqual(month_end(D(2023, 2, 1)), D(2023, 2, 28))
        self.assertEqual(month_ends_between(D(2024, 1, 15), D(2024, 4, 30)), [D(2024, 1, 31), D(2024, 2, 29), D(2024, 3, 31), D(2024, 4, 30)])

    def test_monthly_quarterly_ytd_returns(self):
        # monthly returns 1%,2%,3% ... over Jan-Jun 2024 on a single 100 investment
        rets = [0.01, 0.02, 0.03, -0.01, 0.02, 0.04]
        dates = [D(2024, m, calendar.monthrange(2024, m)[1]) for m in range(1, 7)]
        v, vals = 100.0, {}
        for d, r in zip(dates, rets):
            v *= 1 + r
            vals[d] = v
        db, e, ids = _mk([dict(name="A", start=D(2023, 12, 31), init=100, vals=vals)], as_of=D(2024, 6, 30))
        an = build_analysis(e, "YTD")
        pr = an["period_results"]
        self.assertAlmostEqual(pr["Month"].twr, 0.04, 12)
        self.assertAlmostEqual(pr["Quarter"].twr, 0.99 * 1.02 * 1.04 - 1, 12)   # Apr-Jun
        ytd = 1.0
        for r in rets:
            ytd *= 1 + r
        self.assertAlmostEqual(pr["Year to Date"].twr, ytd - 1, 12)
        self.assertAlmostEqual(an["quarterly"]["2024-Q1"], 1.01 * 1.02 * 1.03 - 1, 12)
        self.assertAlmostEqual(an["monthly"]["port"].iloc[2], 0.03, 12)
        self.assertFalse(pr["1 Year"].valid)                               # only 6 months of history
        # financial year starting April (default): Apr-Jun 2024 only
        self.assertAlmostEqual(pr["Financial YTD"].twr, 0.99 * 1.02 * 1.04 - 1, 12)


class T04_Currency(unittest.TestCase):
    def test_fx_table_conversions(self):
        fx = FXTable({"EUR": [(D(2024, 1, 1), 1.25)], "INR": [(D(2024, 1, 1), 0.0125)]})
        self.assertAlmostEqual(fx.convert(125, "USD", "EUR", D(2024, 2, 1)), 100.0, 9)
        self.assertAlmostEqual(fx.convert(100, "EUR", "USD", D(2024, 2, 1)), 125.0, 9)
        self.assertAlmostEqual(fx.convert(1000, "INR", "EUR", D(2024, 2, 1)), 10.0, 9)
        self.assertEqual(fx.convert(5, "EUR", "EUR", D(2024, 2, 1)), 5)
        self.assertIsNone(fx.convert(1, "GBP", "USD", D(2024, 2, 1)))        # unknown currency never invented
        self.assertIsNone(fx.convert(1, "EUR", "USD", D(2023, 12, 1)))       # before first observation

    def test_reporting_currency_return_includes_fx(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="E", ccy="EUR", start=d0, init=100, vals={d1: 110})],
                         fx={"EUR": {d0: 1.00, d1: 1.10}})
        r = e.calc([ids["E"]], d0, d1)
        self.assertAlmostEqual(r.v0, 100.0, 9)
        self.assertAlmostEqual(r.v1, 121.0, 9)
        self.assertAlmostEqual(r.twr, 0.21, 12)
        self.assertAlmostEqual(e.fx_effect(ids["E"], d0, d1), 0.11, 12)

    def test_configurable_reporting_currency(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="U", ccy="USD", start=d0, init=125, vals={d1: 125})], fx={"EUR": {d0: 1.25, d1: 1.25}},
                         settings={"reporting_currency": "EUR"})
        self.assertAlmostEqual(e.calc(None, d0, d1).v0, 100.0, 9)

    def test_missing_fx_excludes_investment_with_warning(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="G", ccy="GBP", start=d0, init=100, vals={d1: 110}),
                          dict(name="U", start=d0, init=100, vals={d1: 105})])
        self.assertNotIn(ids["G"], e.members)
        self.assertTrue(any("missing FX" in w for w in e.warnings))
        self.assertAlmostEqual(e.calc(None, d0, d1).twr, 0.05, 12)


class T05_Benchmarks(unittest.TestCase):
    d0, d1 = D(2024, 1, 31), D(2024, 2, 29)

    def test_actual_vs_benchmark_and_excess(self):
        db, e, ids = _mk([dict(name="A", start=self.d0, init=100, vals={self.d1: 110}, bm="BM")],
                         bms={"BM": ("USD", {self.d0: 100, self.d1: 105})})
        r = e.calc([ids["A"]], self.d0, self.d1)
        self.assertAlmostEqual(r.twr, 0.10, 12)
        self.assertAlmostEqual(r.bm_twr, 0.05, 12)
        self.assertAlmostEqual(r.excess, 0.05, 12)

    def test_weighted_benchmark_and_coverage(self):
        db, e, ids = _mk([dict(name="A", start=self.d0, init=100, vals={self.d1: 100}, bm="B1"),
                          dict(name="B", start=self.d0, init=300, vals={self.d1: 300}, bm="B2"),
                          dict(name="C", start=self.d0, init=100, vals={self.d1: 100})],
                         bms={"B1": ("USD", {self.d0: 100, self.d1: 104}), "B2": ("USD", {self.d0: 200, self.d1: 216})})
        r = e.calc(None, self.d0, self.d1)
        self.assertAlmostEqual(r.bm_twr, (100 * 0.04 + 300 * 0.08) / 400, 12)     # 7%, renormalised over covered holdings
        self.assertAlmostEqual(r.bm_coverage, 0.8, 12)
        self.assertTrue(any("no benchmark" in n for n in r.bm_notes))
        self.assertAlmostEqual(r.bm_contrib[ids["A"]] + r.bm_contrib[ids["B"]], r.bm_twr, 12)

    def test_full_coverage_weighted_benchmark_25_75(self):
        db, e, ids = _mk([dict(name="A", start=self.d0, init=100, vals={self.d1: 100}, bm="B1"),
                          dict(name="B", start=self.d0, init=300, vals={self.d1: 300}, bm="B2")],
                         bms={"B1": ("USD", {self.d0: 100, self.d1: 104}), "B2": ("USD", {self.d0: 200, self.d1: 216})})
        self.assertAlmostEqual(e.calc(None, self.d0, self.d1).bm_twr, 0.25 * 0.04 + 0.75 * 0.08, 12)

    def test_missing_benchmark_data_not_fabricated(self):
        db, e, ids = _mk([dict(name="A", start=self.d0, init=100, vals={self.d1: 110}, bm="BM")],
                         bms={"BM": ("USD", {D(2024, 2, 15): 100, self.d1: 105})})    # no price on/before period start
        r = e.calc([ids["A"]], self.d0, self.d1)
        self.assertIsNone(r.bm_twr)
        self.assertIsNone(r.excess)
        self.assertTrue(r.bm_notes)

    def test_currency_adjusted_benchmark(self):
        db, e, ids = _mk([dict(name="A", start=self.d0, init=100, vals={self.d1: 110}, bm="EURIDX")],
                         bms={"EURIDX": ("EUR", {self.d0: 100, self.d1: 100})}, fx={"EUR": {self.d0: 1.0, self.d1: 1.1}})
        self.assertAlmostEqual(e.calc(None, self.d0, self.d1).bm_twr, 0.10, 12)      # flat in EUR, +10% in USD
        db2, e2, ids2 = _mk([dict(name="A", start=self.d0, init=100, vals={self.d1: 110}, bm="EURIDX")],
                            bms={"EURIDX": ("EUR", {self.d0: 100, self.d1: 100})}, fx={"EUR": {self.d0: 1.0, self.d1: 1.1}},
                            settings={"benchmark_fx_adjust": "0"})
        self.assertAlmostEqual(e2.calc(None, self.d0, self.d1).bm_twr, 0.0, 12)

    def test_contribution_reconciles_with_excess(self):
        db, e, ids = _mk([dict(name="A", start=self.d0, init=100, vals={self.d1: 110}, bm="B1"),
                          dict(name="B", start=self.d0, init=300, vals={self.d1: 330}, bm="B2")],
                         bms={"B1": ("USD", {self.d0: 100, self.d1: 104}), "B2": ("USD", {self.d0: 200, self.d1: 216})})
        an = build_analysis(e, "CUSTOM", (self.d0, self.d1))
        att = an["attribution_inv"]
        p = an["port"]
        self.assertAlmostEqual(att["Excess Contribution"].sum(), p.twr - p.bm_twr, 12)


class T06_Geography(unittest.TestCase):
    def test_region_aggregation_and_reconciliation(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="US", country="United States", start=d0, init=100, vals={d1: 110}),
                          dict(name="DE", country="Germany", start=d0, init=100, vals={d1: 90}),
                          dict(name="AE", country="United Arab Emirates", start=d0, init=200, vals={d1: 220})])
        an = build_analysis(e, "CUSTOM", (d0, d1))
        reg = an["regions"].set_index("Name")
        self.assertAlmostEqual(reg.loc["North America", "TWR"], 0.10, 12)
        self.assertAlmostEqual(reg.loc["Europe", "TWR"], -0.10, 12)
        self.assertAlmostEqual(reg.loc["GCC", "Weight"], 220 / 420, 12)
        self.assertAlmostEqual(reg["Weight"].sum(), 1.0, 12)
        self.assertAlmostEqual(reg["Contribution"].sum(), an["port"].twr, 12)
        self.assertAlmostEqual(reg.loc["GCC", "Contribution"], 0.5 * 0.10, 12)

    def test_custom_country_mapping(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="X", country="Atlantis", start=d0, init=100, vals={d1: 103})])
        self.assertEqual(e.meta[ids["X"]]["region"], "Other / Global")
        db.conn.execute("INSERT INTO country_region VALUES('Atlantis','Custom Region')")
        self.assertEqual(Engine(db).meta[ids["X"]]["region"], "Custom Region")
        self.assertEqual(len(REGIONS), 8)

    def test_explicit_region_overrides_country(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="X", country="Germany", start=d0, init=100, vals={d1: 103})])
        db.update("investments", ids["X"], {"region": "Asia Pacific"})
        self.assertEqual(Engine(db).meta[ids["X"]]["region"], "Asia Pacific")


class T07_YearOnYear(unittest.TestCase):
    def test_previous_year_comparison(self):
        db, e, ids = _mk([dict(name="A", start=D(2023, 12, 31), init=100, vals={D(2024, 12, 31): 110, D(2025, 12, 31): 132})], as_of=D(2025, 12, 31))
        an = build_analysis(e, "YTD")
        self.assertAlmostEqual(an["port"].twr, 0.20, 12)
        self.assertAlmostEqual(an["yoy_prev"].twr, 0.10, 12)
        y = an["yoy"].set_index("Metric")
        self.assertAlmostEqual(y.loc["Portfolio TWR", "Change"], 0.10, 12)
        self.assertAlmostEqual(y.loc["Portfolio value (end)", "Prior Year"], 110.0, 9)
        self.assertAlmostEqual(y.loc["Portfolio value (end)", "Change"], 22.0, 9)
        self.assertEqual(an["yoy_range"], (D(2023, 12, 31), D(2024, 12, 31)))

    def test_prior_year_unavailable_flagged(self):
        db, e, ids = _mk([dict(name="A", start=D(2024, 12, 31), init=100, vals={D(2025, 12, 31): 110})], as_of=D(2025, 12, 31))
        an = build_analysis(e, "YTD")
        self.assertFalse(an["yoy_prev"].valid)
        self.assertIn("unavailable", an["commentary"]["Year-on-year"])


class T08_Risk(unittest.TestCase):
    def test_volatility_sharpe_known_series(self):
        r = pd.Series([0.01, -0.01] * 6)
        m = risk_metrics(r, None, 0.0, 12)
        sd = math.sqrt(sum(x * x for x in r) / 11)
        self.assertAlmostEqual(m["volatility"], sd * math.sqrt(12), 12)
        self.assertAlmostEqual(m["sharpe"], 0.0, 12)
        self.assertAlmostEqual(m["max_drawdown"], 0.9999 ** 6 / 1.01 - 1, 12)   # trough after 6 down-months vs first peak

    def test_max_drawdown(self):
        self.assertAlmostEqual(max_drawdown([0.10, -0.20, 0.05])[0], 0.88 / 1.1 - 1, 12)
        self.assertEqual(max_drawdown([0.01, 0.02])[0], 0.0)

    def test_beta_alpha_tracking_error_ir(self):
        b = pd.Series([0.01, -0.02, 0.03, 0.00, 0.02, -0.01, 0.015, 0.005, -0.005, 0.02, -0.015, 0.01])
        p = 2 * b
        m = risk_metrics(p, b, 0.0, 12)
        self.assertAlmostEqual(m["beta"], 2.0, 10)
        self.assertAlmostEqual(m["alpha"], 0.0, 10)
        self.assertAlmostEqual(m["correlation"], 1.0, 10)
        act = (p - b).to_numpy()
        te = math.sqrt(sum((x - act.mean()) ** 2 for x in act) / 11) * math.sqrt(12)
        self.assertAlmostEqual(m["tracking_error"], te, 10)
        self.assertAlmostEqual(m["information_ratio"], act.mean() * 12 / te, 10)

    def test_sortino_downside_only(self):
        r = pd.Series([0.02, -0.01, 0.03, -0.02] * 3)
        m = risk_metrics(r, None, 0.0, 12)
        dd = math.sqrt(sum(min(x, 0) ** 2 for x in r) / len(r))
        self.assertAlmostEqual(m["sortino"], r.mean() * 12 / (dd * math.sqrt(12)), 10)

    def test_insufficient_history_hides_metrics(self):
        m = risk_metrics(pd.Series([0.01] * 5), None, 0.02, 12)
        self.assertTrue(m["insufficient"])
        self.assertNotIn("volatility", m)

    def test_concentration(self):
        h = herfindahl([50, 30, 20])
        self.assertAlmostEqual(h["hhi"], 0.25 + 0.09 + 0.04, 12)
        self.assertAlmostEqual(h["effective_n"], 1 / 0.38, 9)
        self.assertAlmostEqual(h["top1"], 0.5, 12)


class T09_AttributionRebalance(unittest.TestCase):
    def test_brinson_fachler_identity(self):
        bf = brinson_fachler([dict(segment="a", wp=.6, wb=.5, rp=.10, rb=.08), dict(segment="b", wp=.4, wb=.5, rp=.02, rb=.04)])
        self.assertAlmostEqual(bf["allocation"], 0.004, 12)
        self.assertAlmostEqual(bf["selection"], 0.0, 12)
        self.assertAlmostEqual(bf["interaction"], 0.004, 12)
        self.assertAlmostEqual(bf["allocation"] + bf["selection"] + bf["interaction"], bf["active"], 12)
        self.assertAlmostEqual(bf["active"], 0.068 - 0.06, 12)

    def test_rebalance_trades(self):
        t = rebalance_trades({"A": 700, "B": 300}, {"A": .6, "B": .4})
        self.assertAlmostEqual(t["A"], -100, 9)
        self.assertAlmostEqual(t["B"], 100, 9)
        self.assertAlmostEqual(sum(t.values()), 0, 9)

    def test_target_deviation_and_actions(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="A", ac="Listed Equities", start=d0, init=700, vals={d1: 700}),
                          dict(name="B", ac="Real Estate", start=d0, init=300, vals={d1: 300})])
        db.conn.execute("UPDATE asset_classes SET target_weight=0.6 WHERE name='Listed Equities'")
        db.conn.execute("UPDATE asset_classes SET target_weight=0.4 WHERE name='Real Estate'")
        an = build_analysis(Engine(db), "CUSTOM", (d0, d1))
        rb = an["rebalance"].set_index("Asset Class")
        self.assertAlmostEqual(rb.loc["Listed Equities", "Deviation"], 0.10, 12)
        self.assertAlmostEqual(rb.loc["Listed Equities", "Trade to Rebalance"], -100, 9)
        self.assertEqual(rb.loc["Listed Equities", "Action"], "SELL")
        self.assertIsNone(an["brinson"])                                         # no benchmark returns => Brinson not fabricated\n        self.assertTrue(any("no return/benchmark data" in n for n in an["brinson_notes"]))

    def test_portfolio_and_asset_class_contributions_reconcile_on_sample(self):
        db, e, an = _sample()
        c = an["attribution_check"]
        self.assertAlmostEqual(c["sum_inv_contrib"], c["portfolio_twr"], 10)
        self.assertAlmostEqual(c["sum_class_contrib"], c["portfolio_twr"], 10)
        for p in PERIODS:
            a, b = period_bounds(p, e.as_of, e.fy_month, e.first)
            r = e.calc(None, a, b)
            if r.valid:
                self.assertAlmostEqual(sum(r.contrib.values()), r.twr, 10, p)
                for by in ("asset_class", "region"):
                    tot = sum(sum(r.contrib[i] for i in ids) for ids in e.groups(by).values())
                    self.assertAlmostEqual(tot, r.twr, 10, f"{p}/{by}")


class T10_MissingData(unittest.TestCase):
    def test_only_initial_valuation_flagged(self):
        d0 = D(2024, 1, 31)
        db, e, ids = _mk([dict(name="A", start=d0, init=100, vals={D(2024, 6, 30): 100}),
                          dict(name="LONELY", start=d0, init=50, vals={}, vt="manual")], as_of=D(2024, 12, 31))
        msgs = " | ".join(m for _, _, m in e.data_quality())
        self.assertIn("only the initial valuation", msgs)
        self.assertIn("LONELY: last valuation", msgs)       # stale
        self.assertIn("no benchmark assigned", msgs)

    def test_empty_portfolio_and_benchmark_without_prices(self):
        db = Database(":memory:")
        an = build_analysis(Engine(db), "YTD")
        self.assertTrue(an["empty"])
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="A", start=d0, init=100, vals={d1: 101}, bm="NOPX")], bms={"NOPX": ("USD", {})})
        self.assertTrue(any("no price data" in m for _, _, m in e.data_quality()))
        self.assertIsNone(e.calc(None, d0, d1).bm_twr)

    def test_flows_on_or_before_inception_ignored_with_warning(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="A", start=d0, init=100, vals={d1: 110}, flows=[(d0, "contribution", 100)])])
        self.assertAlmostEqual(e.calc(None, d0, d1).twr, 0.10, 12)
        self.assertTrue(any("on/before the investment date" in w for w in e.warnings))

    def test_zero_denominator_safe(self):
        d0, d1 = D(2024, 1, 31), D(2024, 2, 29)
        db, e, ids = _mk([dict(name="Z", start=d0, init=0, vals={d1: 0})])
        r = e.calc(None, d0, d1)
        self.assertEqual(r.twr, 0.0)


class T11_Database(unittest.TestCase):
    def test_crud_and_audit_trail(self):
        db = Database(":memory:")
        i = db.insert("investments", {"name": "X", "asset_class": "Listed Equities", "currency": "USD", "inv_date": "2024-01-31", "initial_value": 5})
        db.update("investments", i, {"initial_value": 6})
        db.delete("investments", i)
        acts = [r["action"] for r in db.rows("SELECT action FROM audit_log WHERE table_name='investments' ORDER BY id")]
        self.assertEqual(acts, ["INSERT", "UPDATE", "DELETE"])
        upd = db.rows("SELECT old_value,new_value FROM audit_log WHERE action='UPDATE' AND table_name='investments'")[0]
        self.assertEqual(json.loads(upd["old_value"])["initial_value"], 5)
        self.assertEqual(json.loads(upd["new_value"])["initial_value"], 6)

    def test_constraints_and_cascade(self):
        db = Database(":memory:")
        i = db.insert("investments", {"name": "X", "asset_class": "Listed Equities", "currency": "USD", "inv_date": "2024-01-31", "initial_value": 5})
        db.insert("valuations", {"investment_id": i, "val_date": "2024-02-29", "value": 7})
        with self.assertRaises(sqlite3.IntegrityError):
            db.insert("valuations", {"investment_id": i, "val_date": "2024-02-29", "value": 8})      # duplicate
        with self.assertRaises(sqlite3.IntegrityError):
            db.insert("investments", {"name": "x", "asset_class": "Listed Equities", "currency": "USD", "inv_date": "2024-01-31", "initial_value": 5})
        with self.assertRaises(sqlite3.IntegrityError):
            db.insert("cashflows", {"investment_id": i, "flow_date": "2024-02-29", "flow_type": "contribution", "amount": -5})
        with self.assertRaises(ValueError):
            db.delete("asset_classes", db.scalar("SELECT id FROM asset_classes WHERE name='Listed Equities'"))
        db.delete("investments", i)
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM valuations"), 0)

    def test_custom_asset_class(self):
        db = Database(":memory:")
        self.assertTrue(db.ensure_asset_class("Infrastructure"))
        self.assertFalse(db.ensure_asset_class("infrastructure"))
        self.assertIn("Infrastructure", db.asset_class_names())
        self.assertEqual(len(DEFAULT_ASSET_CLASSES), 8)

    def test_backup_restore_roundtrip(self):
        tmp = Path(tempfile.mkdtemp())
        db = Database(tmp / "a.db")
        load_sample_data(db)
        n = db.scalar("SELECT COUNT(*) FROM valuations")
        db.backup_to(tmp / "b.db")
        db.clear_portfolio_data()
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM valuations"), 0)
        db.restore_from(tmp / "b.db")
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM valuations"), n)
        (tmp / "bad.db").write_bytes(b"not a database")
        with self.assertRaises(Exception):
            db.restore_from(tmp / "bad.db")
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM valuations"), n)     # failed restore leaves data intact
        db.close()

    def test_settings_persist(self):
        db = Database(":memory:")
        db.set("reporting_currency", "EUR")
        self.assertEqual(db.get("reporting_currency"), "EUR")
        self.assertEqual(db.get("return_basis"), "net")


class T12_ImportExport(unittest.TestCase):
    def test_template_files(self):
        tmp = Path(tempfile.mkdtemp())
        write_template_workbook(tmp / "t.xlsx")
        write_template_csvs(tmp / "csv")
        import openpyxl
        wb = openpyxl.load_workbook(tmp / "t.xlsx")
        self.assertEqual(wb.sheetnames, ["Instructions"] + list(TEMPLATE_SPECS))
        self.assertEqual(len(list((tmp / "csv").glob("*.csv"))), len(TEMPLATE_SPECS))

    def test_export_keeps_class_and_region_benchmarks(self):
        db, e, an = _sample()
        path = Path(tempfile.mkdtemp()) / "x.xlsx"
        export_database_xlsx(db, path)
        other = Database(":memory:")
        self.assertEqual(import_file(other, path).errors, [])
        got = build_analysis(Engine(other), "YTD")
        for table, col in (("classes", "Assigned BM Return"), ("regions", "Assigned BM Return")):
            a_ = an[table].set_index("Name")[col].sort_index()
            b_ = got[table].set_index("Name")[col].sort_index()
            pd.testing.assert_series_equal(a_, b_)
        self.assertAlmostEqual(got["brinson"]["active"], an["brinson"]["active"], 12)

    def test_export_import_roundtrip_identical_results(self):
        db, e, an = _sample()
        tmp = Path(tempfile.mkdtemp())
        export_database_xlsx(db, tmp / "x.xlsx")
        db2 = Database(":memory:")
        rep = import_file(db2, tmp / "x.xlsx")
        self.assertEqual(rep.errors, [], rep.errors[:3])
        for t in ("investments", "valuations", "cashflows", "benchmarks", "bench_prices", "fx_rates"):
            self.assertEqual(db2.scalar(f"SELECT COUNT(*) FROM {t}"), db.scalar(f"SELECT COUNT(*) FROM {t}"), t)
        e2 = Engine(db2)
        a, b = period_bounds("ITD", e.as_of, 4, e.first)
        self.assertAlmostEqual(e2.calc(None, a, b).twr, e.calc(None, a, b).twr, 9)
        self.assertAlmostEqual(e2.calc(None, a, b).bm_twr, e.calc(None, a, b).bm_twr, 9)
        rep2 = import_file(db2, tmp / "x.xlsx")           # duplicates detected, nothing added
        self.assertEqual(rep2.inserted.get("Valuations", 0), 0)
        self.assertGreater(rep2.duplicates.get("Valuations", 0), 100)
        self.assertEqual(rep2.duplicates.get("Investments"), db.scalar("SELECT COUNT(*) FROM investments"))

    def test_validation_errors_reported_good_rows_loaded(self):
        db = Database(":memory:")
        inv = pd.DataFrame({"Name": ["Good", "BadDate", "BadCcy", ""], "AssetClass": ["Listed Equities", "Listed Equities", "Listed Equities", "Listed Equities"],
                            "Currency": ["USD", "USD", "US", "USD"], "InvestmentDate": ["2024-01-31", "31/31/2024", "2024-01-31", "2024-01-31"],
                            "InitialValue": [100, 100, 100, 100]})
        val = pd.DataFrame({"Investment": ["Good", "Good", "Nope", "Good", "Good"], "Date": ["2024-02-29", "2024-02-29", "2024-02-29", "bad", "2024-03-31"],
                            "Value": [110, 111, 5, 5, -4]})
        cf = pd.DataFrame({"Investment": ["Good", "Good", "Good"], "Date": ["2024-02-29"] * 3, "Type": ["dividend", "gift", "contribution"], "Amount": [5, 5, -5]})
        rep = import_dataframes(db, {"Investments": inv, "Valuations": val, "CashFlows": cf})
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM investments"), 1)
        self.assertEqual(rep.inserted["Investments"], 1)
        self.assertEqual(rep.inserted["Valuations"], 1)
        self.assertEqual(rep.duplicates["Valuations"], 1)
        self.assertEqual(rep.inserted["CashFlows"], 1)
        self.assertGreaterEqual(len(rep.errors), 8)
        self.assertEqual(db.scalar("SELECT flow_type FROM cashflows"), "distribution")

    def test_csv_import_autodetect_and_overwrite_policy(self):
        tmp = Path(tempfile.mkdtemp())
        db = Database(":memory:")
        pd.DataFrame({"Name": ["A"], "AssetClass": ["Real Estate"], "Currency": ["USD"], "InvestmentDate": ["2024-01-31"], "InitialValue": [10]}).to_csv(tmp / "i.csv", index=False)
        import_file(db, tmp / "i.csv")
        pd.DataFrame({"Investment": ["A"], "Date": ["2024-02-29"], "Value": [12]}).to_csv(tmp / "v.csv", index=False)
        import_file(db, tmp / "v.csv")
        pd.DataFrame({"Investment": ["A"], "Date": ["2024-02-29"], "Value": [13]}).to_csv(tmp / "v2.csv", index=False)
        import_file(db, tmp / "v2.csv")
        self.assertEqual(db.scalar("SELECT value FROM valuations"), 12)          # skip policy keeps original
        import_file(db, tmp / "v2.csv", policy="overwrite")
        self.assertEqual(db.scalar("SELECT value FROM valuations"), 13)
        with self.assertRaises(ValueError):
            pd.DataFrame({"foo": [1]}).to_csv(tmp / "x.csv", index=False)
            import_file(db, tmp / "x.csv")

    def test_parse_helpers(self):
        self.assertEqual(parse_date("2024-02-29"), D(2024, 2, 29))
        self.assertEqual(parse_date("29/02/2024"), D(2024, 2, 29))
        self.assertEqual(parse_date(45351), D(2024, 2, 29))
        self.assertIsNone(parse_date("garbage"))
        self.assertEqual(parse_float("1,234.5"), 1234.5)
        self.assertEqual(parse_float("(50)"), -50.0)
        self.assertIsNone(parse_float("abc"))


class T13_MarketDataAndBenchmarkSuggestions(unittest.TestCase):
    def test_yahoo_parser(self):
        js = {"chart": {"result": [{"timestamp": [1704067200, 1706745600, 1709251200], "indicators": {"quote": [{"close": [100.0, None, 102.5]}]}}], "error": None}}
        rows = parse_yahoo_chart(js)
        self.assertEqual(rows, [(D(2024, 1, 1), 100.0), (D(2024, 3, 1), 102.5)])
        with self.assertRaises(ValueError):
            parse_yahoo_chart({"chart": {"result": None, "error": {"description": "Not found"}}})

    def test_month_end_reduction(self):
        rows = [(D(2024, 1, 2), 1), (D(2024, 1, 30), 2), (D(2024, 2, 28), 3), (D(2024, 2, 29), 4), (D(2024, 3, 5), 5)]
        self.assertEqual(month_end_observations(rows), [(D(2024, 1, 30), 2), (D(2024, 2, 29), 4), (D(2024, 3, 5), 5)])

    def test_alpha_vantage_parser(self):
        js = {"Monthly Time Series": {"2024-02-29": {"4. close": "11.5"}, "2024-01-31": {"4. close": "10.0"}}}
        self.assertEqual(parse_alpha_vantage(js), [(D(2024, 1, 31), 10.0), (D(2024, 2, 29), 11.5)])
        with self.assertRaises(ValueError):
            parse_alpha_vantage({"Note": "rate limit"})

    def test_manual_benchmark_fetch_refused(self):
        db = Database(":memory:")
        b = db.insert("benchmarks", {"name": "M", "provider": "Manual", "symbol": "X"})
        with self.assertRaises(RuntimeError):
            fetch_benchmark(db, b, D(2020, 1, 1))

    def test_suggestions(self):
        def top(ac, sub="", country="", region="", ccy="USD", n=1):
            return [s["name"] for s in suggest_benchmarks(ac, sub, country, region, ccy)][:n]
        self.assertEqual(top("Gold & Precious Metals")[0], "LBMA Gold Price PM (USD)")
        self.assertEqual(top("Listed Equities", "", "United States", "North America")[0], "S&P 500")
        self.assertEqual(top("Listed Equities", "", "Global", "Other / Global")[0], "MSCI ACWI (ACWI ETF proxy)")
        self.assertIn(top("Listed Equities", "", "Germany", "Europe", n=2)[0], ("MSCI Europe", "STOXX Europe 600"))
        self.assertEqual(top("Listed Equities", "", "India", "Asia – Other")[0], "NIFTY 50")
        self.assertIn(top("Listed Equities", "", "Japan", "Asia Pacific", n=2)[0], ("TOPIX", "Nikkei 225"))
        self.assertEqual(top("Listed Equities", "", "UAE", "GCC")[0], "S&P GCC Composite")
        self.assertEqual(top("Listed Equities", "", "Singapore", "Asia Pacific")[0], "MSCI AC Asia Pacific")
        self.assertEqual(top("Bonds & Fixed Income", "", "United States", "North America")[0], "Bloomberg US Aggregate Bond Index")
        self.assertEqual(top("Real Estate", "", "Global", "Other / Global")[0], "FTSE EPRA Nareit Developed")
        self.assertEqual(top("Unlisted Equities / Private Equity")[0], "Cambridge Associates Private Equity Index")
        self.assertEqual(top("Hedge Funds & Private Credit", "Macro")[0], "HFRI Fund Weighted Composite Index")
        self.assertEqual(top("Mutual Funds & ETFs", "Bond ETF", "United States", "North America")[0], "Bloomberg US Aggregate Bond Index")
        hint = suggest_benchmarks("Listed Equities", "", "India", "Asia – Other", "USD", "USD")[0]["hint"]
        self.assertIn("INR", hint)


class T14_Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db, cls.e, cls.an = _sample()
        cls.tmp = Path(tempfile.mkdtemp())

    def test_excel_all_sections(self):
        import openpyxl
        p = write_excel(self.an, self.tmp / "all.xlsx", SECTION_KEYS, "Test Report")
        wb = openpyxl.load_workbook(p)
        self.assertEqual(len(wb.sheetnames), len(SECTION_KEYS))
        ws = wb["Investment vs Benchmark"]
        formulas = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
        self.assertGreater(len(formulas), 10)                                   # live formulas (excess return, totals)
        self.assertTrue(any("-" in f for f in formulas))
        self.assertGreater(len(ws.conditional_formatting), 0)
        self.assertGreater(len(wb["Asset Class Performance"]._charts), 0)
        self.assertGreater(len(wb["Asset Allocation"]._charts), 0)
        self.assertGreater(len(wb["Portfolio vs Benchmark"]._charts), 0)
        self.assertGreater(len(wb["Historical Valuation"]._charts), 0)
        ws2 = wb["Asset Class Performance"]
        self.assertTrue(any(isinstance(c.value, str) and c.value.startswith("=SUM(") for row in ws2.iter_rows() for c in row))

    def test_excel_values_match_engine(self):
        import openpyxl
        p = write_excel(self.an, self.tmp / "v.xlsx", ["classes"])
        wb = openpyxl.load_workbook(p)
        self.assertEqual(wb.sheetnames, ["Asset Class Performance"])
        ws = wb.active
        hdr = [c.value for c in ws[5]]
        col = hdr.index("TWR") + 1
        got = {ws.cell(row=r, column=1).value: ws.cell(row=r, column=col).value for r in range(6, 6 + len(self.an["classes"]))}
        for _, row in self.an["classes"].iterrows():
            exp = row["TWR"]
            if exp is None or pd.isna(exp):
                self.assertIsNone(got[row["Name"]])
            else:
                self.assertAlmostEqual(got[row["Name"]], exp, 12)

    def test_pdf_report(self):
        p = write_pdf(self.an, self.tmp / "all.pdf", SECTION_KEYS, "Test Report")
        b = p.read_bytes()
        self.assertTrue(b.startswith(b"%PDF"))
        self.assertIn(b"%%EOF", b[-1024:])
        pages = len(re.findall(rb"/Type\s*/Page[^s]", b))
        self.assertGreaterEqual(pages, 12)
        p2 = write_pdf(self.an, self.tmp / "one.pdf", ["classes"], "One")
        pages2 = len(re.findall(rb"/Type\s*/Page[^s]", p2.read_bytes()))
        self.assertLess(pages2, pages)                                           # section selection respected
        self.assertGreaterEqual(pages2, 2)                                       # cover + section

    def test_empty_selection_rejected(self):
        with self.assertRaises(ValueError):
            write_excel(self.an, self.tmp / "e.xlsx", [])
        with self.assertRaises(ValueError):
            write_pdf(self.an, self.tmp / "e.pdf", [])

    def test_every_chart_builds_in_every_theme(self):
        for th in THEMES.values():
            for n, fn in CHART_BUILDERS.items():
                fig, hov = fn(self.an, th)
                self.assertGreater(len(render_png(fig, 60)), 1000, n)

    def test_commentary_never_invents_drivers(self):
        c = self.an["commentary"]
        self.assertEqual(list(c), COMMENTARY_SECTIONS)
        self.assertIn("NOT ASSESSED", c["Possible drivers"])
        self.assertIn("Lisbon Apartment", c["Areas requiring investigation"])        # stale valuation flagged
        self.assertIn("Saudi Sukuk Portfolio", c["Areas requiring investigation"])   # no benchmark flagged


class T15_SamplePortfolio(unittest.TestCase):
    def test_sample_integrity(self):
        db, e, an = _sample()
        self.assertEqual(len(e.members), 17)
        self.assertEqual(e.as_of, D(2026, 11, 30))
        self.assertAlmostEqual(an["investments"]["Weight"].sum(), 1.0, 12)
        self.assertAlmostEqual(an["classes"]["Weight"].sum(), 1.0, 12)
        self.assertAlmostEqual(an["regions"]["Weight"].sum(), 1.0, 12)
        self.assertAlmostEqual(an["port"].v1, sum(m.value_at(e.as_of) for m in e.members.values()), 6)
        self.assertFalse(an["risk"]["insufficient"])
        self.assertTrue(set(an["periods"]["Period"]) >= {"Month", "Quarter", "Year to Date", "Financial YTD", "1 Year", "2 Years", "3 Years", "5 Years", "Since Inception"})
        five = an["periods"].set_index("Period").loc["5 Years"]
        self.assertTrue(pd.isna(five["Portfolio TWR"]))                       # only ~4 years of history => n/a
        self.assertEqual(set(an["regions"]["Name"]) - set(REGIONS), set())
        self.assertAlmostEqual(an["rebalance"]["Target"].sum(), 1.0, 12)

    def test_all_periods_reconcile_and_xirr_sane(self):
        db, e, an = _sample()
        for _, r in an["periods"].iterrows():
            if pd.notna(r["Portfolio TWR"]):
                self.assertGreater(r["Portfolio TWR"], -1)
        itd = an["period_results"]["Since Inception"]
        self.assertTrue(-0.5 < itd.xirr < 1.0)
        self.assertAlmostEqual(itd.gain, itd.v1 - itd.v0 - itd.net_flow, 6)

    def test_realised_vs_unrealised_split(self):
        db, e, an = _sample()
        p = an["period_results"]["Since Inception"]
        self.assertAlmostEqual(p.income + p.unrealised, p.gain, 6)
        self.assertGreater(p.income, 0)


class T16_GUI(unittest.TestCase):
    """Builds the real application window (needs a display)."""
    def test_gui_controls(self):
        if not HAVE_GUI:
            self.skipTest("customtkinter not installed")
        try:
            app = App(db_path=str(Path(tempfile.mkdtemp()) / "g.db"), load_sample_if_empty=True)
        except tk.TclError as e:
            self.skipTest(f"no display available: {e}")
        try:
            app.withdraw()
            self.assertFalse(app.an["empty"])
            for t in THEMES:
                app.set_theme(t)
                self.assertEqual(app.th, THEMES[t])
                self.assertEqual(len(app.charts), len(CHART_BUILDERS))
            for r in app.controls_check():
                self.assertEqual(r[1], "PASS", r)
            # CRUD tabs list real rows & form validation path
            self.assertEqual(len(app.cruds[0].table.src), 17)
            n0 = app.db.scalar("SELECT COUNT(*) FROM valuations")
            app.db.insert("valuations", {"investment_id": 1, "val_date": "2026-12-31", "value": 123.0})
            app.data_changed()
            self.assertEqual(len(app.cruds[1].table.src), n0 + 1)
            # filter control
            t = app.cruds[0].table
            t.fvar.set("Real Estate")
            t._render()
            self.assertTrue(len(t.view) > 0 and set(t.view["Asset Class"]) == {"Real Estate"})
            # add / edit / delete through the real buttons and form dialogs
            inv_tab = app.cruds[0]
            answers: List[Dict[str, str]] = []
            shown: List[Tuple[str, str]] = []

            def fill(dialog):
                for k, v in answers.pop(0).items():
                    dialog.vars[k].set(v)
                dialog.ok()
                if dialog.result is None:
                    dialog.destroy()

            def select(tab, column, text):
                tab.table.q.set("")
                tab.table.fvar.set("All")
                tab.table._render()
                i = int(tab.table.view.index[tab.table.view[column] == text][0])
                tab.table.tree.selection_set(str(i))

            saved = (messagebox.showerror, messagebox.askyesno, app.wait_window)
            messagebox.showerror = lambda title, msg, **kw: shown.append((title, msg))
            messagebox.askyesno = lambda *a, **kw: True
            app.wait_window = fill
            try:
                form = dict(name="Form Test Holding", asset_class="Listed Equities", currency="USD", inv_date="2024-01-31",
                            initial_value="1,000", valuation_type="market")
                answers.append(form)
                inv_tab.add()
                row = app.db.rows("SELECT * FROM investments WHERE name='Form Test Holding'")
                self.assertEqual(len(row), 1, shown)
                self.assertEqual(row[0]["initial_value"], 1000.0)
                self.assertEqual(len(app.cruds[0].table.src), 18)
                select(inv_tab, "Investment", "Form Test Holding")
                answers.append({"initial_value": "1500", "sector": "Testing"})
                inv_tab.edit()
                got = app.db.rows("SELECT * FROM investments WHERE name='Form Test Holding'")[0]
                self.assertEqual((got["initial_value"], got["sector"]), (1500.0, "Testing"), shown)
                answers.append(form)          # duplicate name is refused with a message
                inv_tab.add()
                self.assertIn("same name", shown[-1][1])
                answers.append({**form, "name": "Bad One", "initial_value": "-5"})
                inv_tab.add()
                self.assertIsNone(app.db.investment_id("Bad One"))
                select(inv_tab, "Investment", "Form Test Holding")
                inv_tab.delete()
                self.assertIsNone(app.db.investment_id("Form Test Holding"))
                self.assertEqual(len(app.cruds[0].table.src), 17)
                # benchmark table add and delete
                answers.append({"name": "Form BM", "currency": "USD", "provider": "Manual"})
                app.bm_add()
                self.assertIsNotNone(app.db.benchmark_id("Form BM"))
                i = int(app.bm_table.view.index[app.bm_table.view["Benchmark"] == "Form BM"][0])
                app.bm_table.tree.selection_set(str(i))
                app.bm_delete()
                self.assertIsNone(app.db.benchmark_id("Form BM"))
                # an invalid custom period leaves the previous period in place
                before = app.period_key
                saved_info = messagebox.showinfo
                messagebox.showinfo = lambda *a, **kw: shown.append(("info", a[1]))
                try:
                    app.set_period("Custom")
                finally:
                    messagebox.showinfo = saved_info
                self.assertEqual(app.period_key, before)
                app.recompute()
                self.assertFalse(app.an.get("empty"))
                app.cust_from.insert(0, "2025-01-31")
                app.cust_to.insert(0, "2025-12-31")
                app.set_period("Custom")
                self.assertEqual((app.an["a"], app.an["b"]), (D(2025, 1, 31), D(2025, 12, 31)))
                # every dashboard theme renders
                for theme in THEMES:
                    app.set_theme(theme)
                    self.assertEqual(len(app.charts), len(CHART_BUILDERS), theme)
            finally:
                messagebox.showerror, messagebox.askyesno, app.wait_window = saved
            # report export from the live analysis
            tmp = Path(tempfile.mkdtemp())
            write_excel(app.an, tmp / "g.xlsx", ["exec", "classes"])
            write_pdf(app.an, tmp / "g.pdf", ["exec", "classes"])
            self.assertTrue((tmp / "g.pdf").exists())
        finally:
            app.destroy()


class T17_AccuracyRegressions(unittest.TestCase):
    def test_benchmark_that_stops_is_not_a_zero_return(self):
        px = {D(2024, 1, 31): 100.0, D(2024, 2, 29): 101.0, D(2024, 3, 31): 102.0}
        vals = {D(2024, m, month_end(D(2024, m, 1)).day): 100.0 + m for m in range(2, 7)}
        db, e, ids = _mk([dict(name="A", start=D(2024, 1, 31), init=100, vals=vals, bm="BM")], bms={"BM": ("USD", px)})
        self.assertAlmostEqual(e.calc([ids["A"]], D(2024, 1, 31), D(2024, 4, 30)).bm_twr, 0.02, 12)   # 30 days: carried
        r = e.calc([ids["A"]], D(2024, 1, 31), D(2024, 6, 30))                                       # 91 days: n/a
        self.assertIsNone(r.bm_twr)
        self.assertIsNone(r.excess)
        self.assertTrue(any("no data for the full period" in n for n in r.bm_notes))

    def test_quarterly_benchmark_is_carried_for_one_quarter(self):
        px = {D(2023, 3, 31): 100.0, D(2023, 6, 30): 102.0, D(2023, 9, 30): 104.0, D(2023, 12, 31): 106.0}
        db, e, ids = _mk([dict(name="A", start=D(2023, 3, 31), init=100, vals={D(2024, 2, 29): 110}, bm="Q")], bms={"Q": ("USD", px)})
        self.assertAlmostEqual(e.calc([ids["A"]], D(2023, 3, 31), D(2024, 2, 29)).bm_twr, 0.06, 12)
        self.assertIsNone(e.calc([ids["A"]], D(2023, 3, 31), D(2024, 6, 30)).bm_twr)

    def test_holding_bought_mid_period(self):
        # the purchase date splits the period: A alone earns 10%, then A and B both earn 10%
        px = {D(2024, 1, 31): 100.0, D(2024, 2, 15): 110.0, D(2024, 2, 29): 121.0}
        db, e, ids = _mk([dict(name="A", start=D(2024, 1, 31), init=100, vals={D(2024, 2, 29): 121}, bm="BM"),
                          dict(name="B", start=D(2024, 2, 15), init=100, vals={D(2024, 2, 29): 110}, bm="BM")],
                         bms={"BM": ("USD", px)})
        self.assertAlmostEqual(e.calc(None, D(2024, 1, 31), D(2024, 2, 29)).bm_twr, 1.1 * 1.1 - 1, 12)

    def test_month_end_periods(self):
        self.assertEqual(period_bounds("1Y", D(2025, 2, 28))[0], D(2024, 2, 29))
        self.assertEqual(period_bounds("1Y", D(2025, 2, 15))[0], D(2024, 2, 15))
        self.assertEqual(shift_back_year(D(2024, 12, 31), D(2025, 2, 28)), (D(2023, 12, 31), D(2024, 2, 29)))

    def test_values_are_shown_when_history_is_too_short(self):
        db, e, ids = _mk([dict(name="A", start=D(2024, 1, 31), init=100, vals={D(2024, 2, 29): 110})])
        an = build_analysis(e, "5Y")
        self.assertFalse(an["port"].valid)
        self.assertIsNone(an["port"].twr)
        self.assertIsNone(an["port"].gain)
        self.assertAlmostEqual(an["kpis"]["Total Portfolio Value"], 110.0, 9)
        row = an["investments"].iloc[0]
        self.assertAlmostEqual(row["End Value"], 110.0, 9)
        self.assertAlmostEqual(row["Weight"], 1.0, 12)
        self.assertTrue(pd.isna(row["Gain/Loss"]))
        self.assertAlmostEqual(an["classes"].iloc[0]["End Value"], 110.0, 9)

    def test_class_started_mid_period_still_reports_amounts(self):
        db, e, ids = _mk([dict(name="A", start=D(2023, 12, 31), init=100, vals={D(2024, 3, 31): 105}),
                          dict(name="G", ac="Gold & Precious Metals", start=D(2024, 1, 31), init=50, vals={D(2024, 3, 31): 58})])
        c = build_analysis(e, "YTD")["classes"].set_index("Name").loc["Gold & Precious Metals"]
        self.assertTrue(pd.isna(c["TWR"]))
        self.assertAlmostEqual(c["Gain/Loss"], 8.0, 9)
        self.assertAlmostEqual(c["Net Flows"], 50.0, 9)

    def test_targets_for_classes_not_held(self):
        s_, m = D(2023, 12, 31), D(2024, 1, 31)
        db, e, ids = _mk([dict(name="A", start=s_, init=100, vals={m: 108})],
                         bms={"EQ": ("USD", {s_: 100.0, m: 105.0}), "AU": ("USD", {s_: 100.0, m: 110.0})})
        for name, tw, bm in (("Listed Equities", 0.6, "EQ"), ("Gold & Precious Metals", 0.4, "AU")):
            db.conn.execute("UPDATE asset_classes SET target_weight=?, benchmark_id=? WHERE name=?", (tw, db.benchmark_id(bm), name))
        an = build_analysis(Engine(db), "MTD")
        reb = an["rebalance"].set_index("Asset Class")
        self.assertAlmostEqual(reb.loc["Gold & Precious Metals", "Trade to Rebalance"], 0.4 * 108, 9)
        self.assertEqual(reb.loc["Gold & Precious Metals", "Action"], "BUY")
        self.assertAlmostEqual(reb.loc["Listed Equities", "Trade to Rebalance"], -0.4 * 108, 9)
        bf = an["brinson"]     # Rp = 8%, Rb = 0.6*5% + 0.4*10% = 7%
        self.assertAlmostEqual(bf["allocation"], 0.4 * (0.05 - 0.07) - 0.4 * (0.10 - 0.07), 12)
        self.assertAlmostEqual(bf["selection"], 0.6 * 0.03, 12)
        self.assertAlmostEqual(bf["interaction"], 0.4 * 0.03, 12)
        self.assertAlmostEqual(bf["active"], 0.01, 12)

    def test_calendar_quarter_and_year_returns(self):
        db, e, ids = _mk([dict(name="A", start=D(2023, 12, 31), init=100, vals={D(2024, 3, 31): 110, D(2024, 5, 31): 99})])
        an = build_analysis(e, "YTD")
        q = an["quarterly_table"]
        self.assertEqual(list(q["Period"]), ["2024-Q1", "2024-Q2 to date"])
        self.assertAlmostEqual(q.iloc[0]["Portfolio TWR"], 0.10, 12)
        self.assertAlmostEqual(q.iloc[1]["Portfolio TWR"], -0.10, 12)
        y = an["annual_table"]
        self.assertEqual(list(y["Period"]), ["2024 to date"])
        self.assertAlmostEqual(y.iloc[0]["Portfolio TWR"], -0.01, 12)

    def test_stale_fx_is_reported_and_late_purchases_excluded(self):
        db, e, ids = _mk([dict(name="A", ccy="EUR", start=D(2024, 1, 31), init=100, vals={D(2024, 6, 30): 110}),
                          dict(name="L", start=D(2024, 9, 30), init=5)],
                         fx={"EUR": {D(2024, 1, 31): 1.10}}, settings={"as_of_date": "2024-06-30"})
        self.assertNotIn(ids["L"], e.members)
        msgs = [m for _, c, m in e.data_quality() if c == "FX"]
        self.assertTrue(any("carried forward" in m for m in msgs), msgs)


class T18_Presentation(unittest.TestCase):
    def test_formats_of_mixed_and_small_values(self):
        self.assertEqual(guess_fmt("HHI"), "ratio")
        self.assertEqual(guess_fmt("Effective N"), "ratio")
        self.assertEqual(guess_fmt("USD per unit"), "rate")
        self.assertEqual(fv(0.00675, "rate"), "0.006750")
        self.assertEqual(cell_fmt({"Kind": "pct"}, "Current", "num"), "pct")

    def test_excel_number_formats_and_no_self_reference(self):
        from openpyxl import load_workbook
        db, e, an = _sample()
        path = Path(tempfile.mkdtemp()) / "f.xlsx"
        write_excel(an, path, SECTION_KEYS)
        wb = load_workbook(path)
        yoy = {r[0].value: r for r in wb["Year-on-Year"].iter_rows() if r[0].value}
        self.assertEqual(yoy["Portfolio TWR"][1].number_format, "0.00%")
        self.assertTrue(yoy["Portfolio value (end)"][1].number_format.startswith("#,##0"))
        self.assertNotIn("Kind", [c.value for row in wb["Year-on-Year"].iter_rows() for c in row])
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str) and c.value.startswith("="):
                        refs = re.findall(r"(?<![A-Z])([A-Z]{1,3})(\d+)(?::([A-Z]{1,3})(\d+))?", c.value)
                        for c1, r1, c2, r2 in refs:
                            inside = (c2 and c1 <= c.column_letter <= c2 and int(r1) <= c.row <= int(r2)) or \
                                     (not c2 and c1 == c.column_letter and int(r1) == c.row)
                            self.assertFalse(inside, f"circular formula {ws.title}!{c.coordinate} {c.value}")

    def test_hand_entry_validation_and_class_rename(self):
        for table, rec in (("cashflows", {"flow_type": "dividnd", "amount": 5}), ("cashflows", {"flow_type": "fee", "amount": -1}),
                           ("valuations", {"value": -3}), ("fx_rates", {"currency": "EUR", "usd_per_unit": 0}),
                           ("investments", {"currency": "US", "initial_value": 1, "valuation_type": "market"}),
                           ("asset_classes", {"target_weight": 1.5})):
            with self.assertRaises(ValueError, msg=f"{table} {rec}"):
                validate_record(table, rec)
        db, e, ids = _mk([dict(name="A", start=D(2024, 1, 31), init=100)])
        db.update("asset_classes", db.scalar("SELECT id FROM asset_classes WHERE name='Listed Equities'"), {"name": "Public Equity"})
        self.assertEqual(db.scalar("SELECT asset_class FROM investments WHERE id=?", (ids["A"],)), "Public Equity")


def run_test_suite(include_gui: bool = True) -> List[Tuple[str, str, str]]:
    """Run all tests, return [(name, PASS|FAIL|ERROR|SKIPPED, detail)]."""
    results: List[Tuple[str, str, str]] = []

    class R(unittest.TestResult):
        def _n(self, t):
            return f"{type(t).__name__[4:].replace('_', ' ')} :: {t._testMethodName}"

        def addSuccess(self, t):
            results.append((self._n(t), "PASS", ""))

        def addFailure(self, t, err):
            results.append((self._n(t), "FAIL", str(err[1]).splitlines()[0][:300] if str(err[1]) else repr(err[1])))

        def addError(self, t, err):
            results.append((self._n(t), "ERROR", f"{err[0].__name__}: {str(err[1])[:300]}"))

        def addSkip(self, t, reason):
            results.append((self._n(t), "SKIPPED", reason))
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for cls in [T01_ReturnMath, T02_GroupReturns, T03_Periods, T04_Currency, T05_Benchmarks, T06_Geography, T07_YearOnYear, T08_Risk,
                T09_AttributionRebalance, T10_MissingData, T11_Database, T12_ImportExport, T13_MarketDataAndBenchmarkSuggestions,
                T14_Reports, T15_SamplePortfolio,
                T17_AccuracyRegressions, T18_Presentation] + ([T16_GUI] if include_gui else []):
        suite.addTests(loader.loadTestsFromTestCase(cls))
    suite.run(R())
    return results


def main(argv: List[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass
    if "--make-samples" in argv:
        i = argv.index("--make-samples")
        folder = argv[i + 1] if len(argv) > i + 1 else "samples"
        for p in make_samples(folder):
            print("created", p)
        return 0
    if "--test" in argv:
        res = run_test_suite(include_gui=True)
        w = max(len(r[0]) for r in res)
        lines = [f"{APP_NAME} v{APP_VERSION} - automated test results ({dt.datetime.now():%Y-%m-%d %H:%M})", "=" * 100]
        for n, s, d in res:
            lines.append(f"{s:<8} {n:<{w}}  {d}")
        npass = sum(1 for r in res if r[1] == "PASS")
        lines += ["=" * 100, f"{npass} passed, {sum(1 for r in res if r[1] in ('FAIL', 'ERROR'))} failed/error, {sum(1 for r in res if r[1] == 'SKIPPED')} skipped, {len(res)} total"]
        print("\n".join(lines))
        out = Path(argv[argv.index("--test") + 1]) if len(argv) > argv.index("--test") + 1 and not argv[argv.index("--test") + 1].startswith("-") else Path("test_results.txt")
        out.write_text("\n".join(lines), encoding="utf-8")
        return 0 if all(r[1] in ("PASS", "SKIPPED") for r in res) else 1
    if not HAVE_GUI:
        print("CustomTkinter is required for the GUI:  pip install customtkinter")
        return 2
    app = App(load_sample_if_empty=False)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

