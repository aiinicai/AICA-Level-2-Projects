"""Budget-vs-actual variance analysis (statement-line and account level)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import FS_META, OPEX_LINES, PL_LINES
from .engine import FinancialModel, build_is


def _account_natural(m: FinancialModel) -> pd.DataFrame:
    """Account x period YTD P&L amounts, natural sign."""
    mp = m.mapping.set_index("Code")
    tb = m.tb.merge(mp[["FS Line"]], left_on="Code", right_index=True)
    tb = tb[tb["FS Line"].isin(PL_LINES)]
    piv = tb.pivot_table(index="Code", columns="Period", values="Balance", aggfunc="sum").fillna(0.0)
    piv.columns = [pd.Timestamp(c) for c in piv.columns]
    for c in piv.index:
        if FS_META[mp.loc[c, "FS Line"]]["nature"] == "income":
            piv.loc[c] = -piv.loc[c]
    return piv


def account_variance(m: FinancialModel, p, basis: str = "YTD") -> pd.DataFrame:
    if not m.has_budget:
        return pd.DataFrame()
    p = pd.Timestamp(p)
    ytd = _account_natural(m)
    if p not in ytd.columns:
        return pd.DataFrame()
    if basis == "Month":
        q = m.prev_period(p)
        act = ytd[p] - ytd[q] if (q is not None and m.fy(q) == m.fy(p)) else ytd[p]
        cols = [p]
    else:
        act = ytd[p]
        cols = [x for x in m.bud_month.columns if m.fy(x) == m.fy(p) and x <= p]
    mp = m.mapping.set_index("Code")
    b = m.budget[m.budget["Period"].isin(cols)].groupby("Code")["Amount"].sum()
    df = pd.DataFrame({"Actual": act}).join(b.rename("Budget"), how="outer").fillna(0.0)
    df["Name"] = [mp["Name"].get(c, c) for c in df.index]
    df["FS Line"] = [mp["FS Line"].get(c, "Administrative expenses") for c in df.index]
    sign = np.array([1 if FS_META[l]["nature"] == "income" else -1 for l in df["FS Line"]])
    df["Variance"] = (df["Actual"] - df["Budget"]) * sign          # + favourable
    df["Var %"] = np.where(df["Budget"].abs() > 1e-9, df["Variance"] / df["Budget"].abs() * 100, np.nan)
    df["Type"] = np.where(sign > 0, "Income", "Cost")
    df = df.reset_index().rename(columns={"index": "Code"})
    df.rename(columns={df.columns[0]: "Code"}, inplace=True)
    return df[["Code", "Name", "FS Line", "Actual", "Budget", "Variance", "Var %", "Type"]]


def waterfall_steps(m: FinancialModel, p, basis: str = "YTD") -> pd.DataFrame:
    """Walk from budget net profit to actual net profit by P&L line (favourable +, adverse -)."""
    bv, av = m.bud_vals(p, basis), m.actual_vals(p, basis)
    if bv is None:
        return pd.DataFrame()
    rows = []
    for l in PL_LINES:
        sign = 1 if FS_META[l]["nature"] == "income" else -1
        rows.append((l, (float(av[l]) - float(bv[l])) * sign))
    df = pd.DataFrame(rows, columns=["Line", "Impact"])
    df["Impact"] = df["Impact"].fillna(0.0)
    return df


def top_variances(df: pd.DataFrame, n: int = 6) -> pd.DataFrame:
    if df.empty:
        return df
    d = df.reindex(df["Variance"].abs().sort_values(ascending=False).index)
    return d.head(n)


def monthly_vs_budget(m: FinancialModel) -> pd.DataFrame:
    """Monthly revenue & net profit: actual vs budget."""
    rows = []
    for p in m.periods:
        if m.pl_month[p].isna().any():
            continue
        a = build_is(m.month_vals(p))
        row = {"Period": p, "Revenue": a["Revenue"], "EBITDA": a["EBITDA"], "Net profit": a["Net profit"]}
        bv = m.bud_vals(p, "Month")
        if bv is not None:
            b = build_is(bv)
            row.update({"Budget revenue": b["Revenue"], "Budget EBITDA": b["EBITDA"], "Budget net profit": b["Net profit"]})
        rows.append(row)
    if not rows:
        return pd.DataFrame(columns=["Revenue", "EBITDA", "Net profit"])
    return pd.DataFrame(rows).set_index("Period")
