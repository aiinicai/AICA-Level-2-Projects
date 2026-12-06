"""Statistical projection, 6-month cash & debt outlook and what-if scenarios."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import FinancialModel, build_is
from .ratios import ratios_at


def seasonal_forecast(series: pd.Series, horizon: int = 6) -> pd.DataFrame:
    """Linear trend x seasonal index (needs every calendar month at least once for seasonality).
    Returns DataFrame[Forecast, Lower, Upper] indexed by future month-ends; empty if < 6 points."""
    s = series.dropna()
    n = len(s)
    if n < 6:
        return pd.DataFrame(columns=["Forecast", "Lower", "Upper"])
    t = np.arange(n)
    b, a = np.polyfit(t, s.values, 1)
    fit = a + b * t
    seasonal = pd.Series(1.0, index=range(1, 13))
    if s.index.month.nunique() == 12:
        r = pd.Series(s.values / fit, index=s.index.month).groupby(level=0).mean()
        seasonal = r / r.mean()
    resid = s.values - fit * seasonal.reindex(s.index.month).values
    sd = float(np.std(resid, ddof=2)) if n > 3 else 0.0
    last = s.index[-1]
    idx = [(last + pd.offsets.MonthEnd(k)) for k in range(1, horizon + 1)]
    fc = [(a + b * (n - 1 + k)) * seasonal[i.month] for k, i in enumerate(idx, 1)]
    out = pd.DataFrame({"Forecast": fc, "Lower": np.array(fc) - 1.28 * sd, "Upper": np.array(fc) + 1.28 * sd}, index=idx)
    out.attrs["method"] = ("linear trend x seasonal index" if s.index.month.nunique() == 12 else "linear trend")
    return out


def cash_outlook(m: FinancialModel, p, horizon: int = 6, capex_total: float = 0.0, capex_month: int = 1,
                 dividend: float = 0.0, dividend_month: int = 1, tax_rate: float = 0.15,
                 interest_rate: float | None = None, opex_growth_pct: float = 0.0,
                 revenue_adj_pct: float = 0.0) -> pd.DataFrame:
    """Indicative monthly free-cash-flow and net-debt projection (driver based)."""
    p = pd.Timestamp(p)
    rev_hist = pd.Series({x: m.pl_month.loc["Revenue", x] for x in m.periods})
    fc = seasonal_forecast(rev_hist, horizon)
    if fc.empty:
        return pd.DataFrame()
    ann, _ = m.annual_vals(p)
    a = build_is(ann)
    gm = a["Gross profit"] / a["Revenue"]
    opex_m = a["Total operating expenses"] / 12 * (1 + opex_growth_pct / 100)
    dep_m = a["Depreciation & amortisation"] / 12
    r = ratios_at(m, p)
    if interest_rate is None:
        avg_debt = m.debt(p)
        interest_rate = a["Finance costs"] / avg_debt if avg_debt else 0.0
    rev_f = fc["Forecast"] * (1 + revenue_adj_pct / 100)
    full = pd.concat([rev_hist.dropna(), rev_f])
    rev3 = full.rolling(3, min_periods=1).sum()
    k = lambda days: days / 90.0
    wc = lambda t: (k(r["Receivable days (DSO)"]) * rev3[t]
                    + (k(r["Inventory days (DIO)"]) - k(r["Payable days (DPO)"])) * rev3[t] * (1 - gm))
    wc_prev = wc(rev_hist.dropna().index[-1])
    nd = m.net_debt(p)
    rows = []
    for i, t in enumerate(rev_f.index, 1):
        rev = rev_f[t]
        ebitda = rev * gm - opex_m
        interest = max(nd, 0) * interest_rate / 12
        tax = max(tax_rate * (ebitda - dep_m - interest), 0.0)
        w = wc(t)
        d_wc = w - wc_prev
        wc_prev = w
        capex = capex_total if i == capex_month else 0.0
        div = dividend if i == dividend_month else 0.0
        fcf = ebitda - tax - interest - d_wc - capex - div
        nd = nd - fcf
        rows.append({"Period": t, "Revenue": rev, "EBITDA": ebitda, "Interest": -interest, "Tax": -tax,
                     "Working capital (increase)/release": -d_wc, "Capex": -capex, "Dividends": -div,
                     "Free cash flow after dividends": fcf, "Net debt (closing)": nd})
    out = pd.DataFrame(rows).set_index("Period")
    out.attrs["gm"] = gm
    return out


def scenario(m: FinancialModel, p, d_revenue_pct=0.0, d_gm_pts=0.0, d_opex_pct=0.0,
             d_dso=0.0, d_dio=0.0, d_dpo=0.0, capex=0.0, tax_rate=0.15) -> pd.DataFrame:
    """Annualised what-if on LTM / annualised actuals."""
    ann, basis = m.annual_vals(p)
    a = build_is(ann)
    r = ratios_at(m, p)
    rev0, gp0, opex0 = a["Revenue"], a["Gross profit"], a["Total operating expenses"]
    dep, fin, oth = a["Depreciation & amortisation"], a["Finance costs"], a["Other income"]
    cogs0 = rev0 - gp0
    gm0 = gp0 / rev0
    rev1 = rev0 * (1 + d_revenue_pct / 100)
    gm1 = gm0 + d_gm_pts / 100
    gp1 = rev1 * gm1
    cogs1 = rev1 - gp1
    opex1 = opex0 * (1 + d_opex_pct / 100)
    ebitda1 = gp1 - opex1
    pbt1 = ebitda1 - dep + oth - fin
    tax1 = max(pbt1, 0) * tax_rate
    np1 = pbt1 - tax1
    dso0, dio0, dpo0 = r["Receivable days (DSO)"], r["Inventory days (DIO)"], r["Payable days (DPO)"]
    wc0 = dso0 / 365 * rev0 + dio0 / 365 * cogs0 - dpo0 / 365 * cogs0
    wc1 = (dso0 + d_dso) / 365 * rev1 + (dio0 + d_dio) / 365 * cogs1 - (dpo0 + d_dpo) / 365 * cogs1
    base_np = a["Net profit"]
    fcf0 = base_np + dep
    fcf1 = np1 + dep - (wc1 - wc0) - capex
    nd0 = m.net_debt(p)
    rows = [
        ("Revenue", rev0, rev1), ("Gross profit", gp0, gp1), ("Gross margin %", gm0 * 100, gm1 * 100),
        ("Operating expenses", opex0, opex1), ("EBITDA", a["EBITDA"], ebitda1),
        ("EBITDA margin %", a["EBITDA"] / rev0 * 100, ebitda1 / rev1 * 100 if rev1 else np.nan),
        ("Net profit", base_np, np1), ("Net working capital (trade)", wc0, wc1),
        ("Cash released / (absorbed) by working capital", 0.0, -(wc1 - wc0)),
        ("Capex", 0.0, -capex), ("Free cash flow (before financing)", fcf0, fcf1),
        ("Net debt after 12 months (before dividends)", nd0 - fcf0, nd0 - fcf1),
        ("Net debt / EBITDA after 12 months (x)", (nd0 - fcf0) / a["EBITDA"] if a["EBITDA"] else np.nan,
         (nd0 - fcf1) / ebitda1 if ebitda1 > 0 else np.nan),
    ]
    df = pd.DataFrame(rows, columns=["Metric", "Base", "Scenario"]).set_index("Metric")
    df["Change"] = df["Scenario"] - df["Base"]
    df.attrs["basis"] = basis
    return df
