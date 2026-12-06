"""Financial ratios (liquidity, profitability, efficiency, leverage) with traffic-light status."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import FinancialModel, build_is

# name: (category, unit, direction, green, amber, guide)
#   direction: "high" = higher is better, "low" = lower is better, None = no rule of thumb
RATIO_DEFS = {
    "Current ratio": ("Liquidity", "x", "high", 1.5, 1.2, "Current assets / current liabilities. Rule of thumb: >= 1.5"),
    "Quick ratio": ("Liquidity", "x", "high", 1.0, 0.8, "(Cash + receivables) / current liabilities. >= 1.0"),
    "Cash ratio": ("Liquidity", "x", "high", 0.2, 0.1, "Cash / current liabilities. >= 0.2"),
    "Working capital": ("Liquidity", "amt", None, None, None, "Current assets - current liabilities"),
    "Gross margin": ("Profitability", "%", None, None, None, "Gross profit / revenue"),
    "EBITDA margin": ("Profitability", "%", "high", 10, 6, "EBITDA / revenue. >= 10% for trading businesses"),
    "EBIT margin": ("Profitability", "%", "high", 6, 3, "EBIT / revenue"),
    "Net profit margin": ("Profitability", "%", "high", 5, 2, "Net profit / revenue"),
    "Return on equity": ("Profitability", "%", "high", 12, 8, "Annualised net profit / closing equity"),
    "Return on capital employed": ("Profitability", "%", "high", 12, 8, "Annualised EBIT / (total assets - current liabilities)"),
    "Return on assets": ("Profitability", "%", "high", 5, 3, "Annualised net profit / total assets"),
    "Receivable days (DSO)": ("Efficiency", "days", "low", 60, 75, "Trade receivables / revenue x days (last 3 months)"),
    "Inventory days (DIO)": ("Efficiency", "days", "low", 75, 100, "Inventory / cost of sales x days (last 3 months)"),
    "Payable days (DPO)": ("Efficiency", "days", "high", 50, 40, "Trade payables / cost of sales x days (last 3 months)"),
    "Cash conversion cycle": ("Efficiency", "days", "low", 60, 90, "DSO + DIO - DPO"),
    "Asset turnover": ("Efficiency", "x", None, None, None, "Annualised revenue / total assets"),
    "Debt to equity": ("Leverage", "x", "low", 0.5, 1.0, "Interest-bearing debt / equity. <= 0.5 comfortable"),
    "Net debt": ("Leverage", "amt", None, None, None, "Borrowings - cash & bank"),
    "Net debt / EBITDA": ("Leverage", "x", "low", 2.0, 3.0, "Net debt / annualised EBITDA. <= 2.0"),
    "Interest cover": ("Leverage", "x", "high", 4.0, 2.5, "Annualised EBIT / finance costs. >= 4.0"),
    "Equity ratio": ("Leverage", "%", "high", 40, 30, "Equity / total assets"),
}


def _safe(a, b, mult=1.0):
    return np.nan if b is None or pd.isna(b) or abs(b) < 1e-9 or pd.isna(a) else a / b * mult


def _t3m(m: FinancialModel, p, line: str):
    """Sum of up to the last three monthly values of a P&L line; returns (sum, days)."""
    idx = [x for x in m.periods if x <= pd.Timestamp(p)][-3:]
    vals = [(m.pl_month.loc[line, x], int(m.span[x])) for x in idx if not pd.isna(m.pl_month.loc[line, x])]
    if not vals:
        return np.nan, np.nan
    return sum(v for v, _ in vals), 30.0 * sum(s for _, s in vals)


def ratios_at(m: FinancialModel, p) -> dict:
    p = pd.Timestamp(p)
    t = m.bs_totals(p)
    ann, _ = m.annual_vals(p)
    a = build_is(ann)
    cash = m.cash(p)
    tr, tp = m.gross("Trade receivables", p), m.gross("Trade payables", p)
    inv = m.gross("Inventory", p)
    rev3, d3 = _t3m(m, p, "Revenue")
    cogs3, _ = _t3m(m, p, "Cost of sales")
    if pd.isna(rev3):
        rev3, cogs3, d3 = a["Revenue"], a["Cost of sales"], 365.0
    dso = _safe(tr, rev3, d3)
    dio = _safe(inv, cogs3, d3)
    dpo = _safe(tp, cogs3, d3)
    debt = m.debt(p)
    quick_assets = cash + m.gross("Trade receivables", p) + m.gross("ECL allowance", p) + m.gross("Other receivables", p)
    r = {
        "Current ratio": _safe(t["Current assets"], t["Current liabilities"]),
        "Quick ratio": _safe(quick_assets, t["Current liabilities"]),
        "Cash ratio": _safe(cash, t["Current liabilities"]),
        "Working capital": t["Current assets"] - t["Current liabilities"],
        "Gross margin": _safe(a["Gross profit"], a["Revenue"], 100),
        "EBITDA margin": _safe(a["EBITDA"], a["Revenue"], 100),
        "EBIT margin": _safe(a["EBIT (operating profit)"], a["Revenue"], 100),
        "Net profit margin": _safe(a["Net profit"], a["Revenue"], 100),
        "Return on equity": _safe(a["Net profit"], t["Equity"], 100),
        "Return on capital employed": _safe(a["EBIT (operating profit)"], t["Total assets"] - t["Current liabilities"], 100),
        "Return on assets": _safe(a["Net profit"], t["Total assets"], 100),
        "Receivable days (DSO)": dso, "Inventory days (DIO)": dio, "Payable days (DPO)": dpo,
        "Cash conversion cycle": dso + dio - dpo,
        "Asset turnover": _safe(a["Revenue"], t["Total assets"]),
        "Debt to equity": _safe(debt, t["Equity"]),
        "Net debt": debt - cash,
        "Net debt / EBITDA": _safe(debt - cash, a["EBITDA"]),
        "Interest cover": _safe(a["EBIT (operating profit)"], a["Finance costs"]),
        "Equity ratio": _safe(t["Equity"], t["Total assets"], 100),
    }
    return r


def status_of(name: str, value) -> str:
    cat, unit, direction, green, amber, _ = RATIO_DEFS[name]
    if direction is None or pd.isna(value):
        return "n/a"
    if direction == "high":
        return "Good" if value >= green else "Watch" if value >= amber else "Weak"
    return "Good" if value <= green else "Watch" if value <= amber else "Weak"


def ratio_table(m: FinancialModel, p) -> pd.DataFrame:
    cur = ratios_at(m, p)
    py = m.prior_year_period(p)
    prev = ratios_at(m, py) if py is not None else {}
    rows = []
    for name, (cat, unit, *_rest, guide) in RATIO_DEFS.items():
        rows.append({"Category": cat, "Ratio": name, "Value": cur[name], "Unit": unit,
                     "Prior year": prev.get(name, np.nan), "Status": status_of(name, cur[name]), "Guide": guide})
    return pd.DataFrame(rows)


def ratio_trend(m: FinancialModel, names: list[str] | None = None) -> pd.DataFrame:
    names = names or list(RATIO_DEFS)
    rows = {}
    for p in m.periods:
        if p == m.periods[0] and m.pl_month[p].isna().any():
            continue
        try:
            r = ratios_at(m, p)
        except Exception:
            continue
        rows[p] = {n: r[n] for n in names}
    return pd.DataFrame(rows).T
