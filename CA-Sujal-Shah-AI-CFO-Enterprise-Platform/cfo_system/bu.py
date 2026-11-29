"""Business-unit (segment) analytics: BU P&L, budget variance, shared-cost allocation, segment assets and ROCE.

Input: a BU-tagged trial balance (Period, Code, Name, BU, Balance) and an optional BU-tagged budget.
All maths is deterministic; the AI layer only narrates these results.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import FS_LINE_NAMES, PL_LINES
from .data_loader import LoadResult, _find, _month_end, _num, _pick_sheet
from .engine import build_is
from .mapping import build_mapping

BU_NAMES_DEFAULT = {"HES": "Heavy Equipment Sales", "SPA": "Spare Parts & Aftermarket", "REN": "Equipment Rental",
                    "SVC": "Service & Maintenance", "COR": "Corporate & Shared"}
SHARED = "COR"


def has_bu(sheets) -> bool:
    df = _pick_sheet(sheets, ["trialbalance", "tb"])
    return _find(df, "bu") is not None


def load_tb_bu(sheets) -> LoadResult:
    res = LoadResult()
    df = _pick_sheet(sheets, ["trialbalance", "tb"])
    bc = _find(df, "bu")
    if bc is None:
        res.errors.append("No Business Unit column in the trial balance.")
        return res
    pc, cc = _find(df, "period"), _find(df, "code")
    dc, cr, bal = _find(df, "debit"), _find(df, "credit"), _find(df, "balance")
    nc = _find(df, "name")
    out = pd.DataFrame({"Period": _month_end(df[pc]), "Code": df[cc].astype(str).str.strip().str.replace(r"\.0$", "", regex=True),
                        "Name": df[nc].astype(str) if nc is not None else df[cc].astype(str),
                        "BU": df[bc].astype(str).str.strip().replace({"nan": SHARED, "": SHARED})})
    out["Balance"] = (_num(df[dc]) - _num(df[cr])) if (dc is not None and cr is not None) else _num(df[bal])
    out = out.dropna(subset=["Period"]).groupby(["Period", "Code", "BU"], as_index=False).agg({"Balance": "sum", "Name": "first"})
    res.data = out
    return res


def load_budget_bu(sheets) -> LoadResult:
    res = LoadResult()
    df = _pick_sheet(sheets, ["budget", "plan"])
    bc = _find(df, "bu")
    pc, cc, ac = _find(df, "period"), _find(df, "code"), _find(df, "budget")
    if bc is None or pc is None or cc is None or ac is None:
        return res
    out = pd.DataFrame({"Period": _month_end(df[pc]), "Code": df[cc].astype(str).str.strip().str.replace(r"\.0$", "", regex=True),
                        "BU": df[bc].astype(str).str.strip().replace({"nan": SHARED, "": SHARED}), "Amount": _num(df[ac])})
    res.data = out.dropna(subset=["Period"]).groupby(["Period", "Code", "BU"], as_index=False)["Amount"].sum()
    return res


class BUModel:
    def __init__(self, tb_bu: pd.DataFrame, budget_bu: pd.DataFrame | None = None, overrides: dict | None = None,
                 names: dict | None = None, fy_start: int = 1):
        self.fy_start = fy_start
        self.names = {**BU_NAMES_DEFAULT, **(names or {})}
        acc = tb_bu[["Code", "Name"]].drop_duplicates("Code")
        self.mapping = build_mapping(acc, overrides)
        m = dict(zip(self.mapping["Code"], self.mapping["FS Line"]))
        t = tb_bu.assign(Line=tb_bu["Code"].map(m))
        self.bus = [b for b in sorted(t["BU"].unique(), key=lambda x: (x == SHARED, x))]
        self.ops = [b for b in self.bus if b != SHARED]
        nat = {l: n for l, n in zip(FS_LINE_NAMES, [__import__("cfo_system.config", fromlist=["FS_META"]).FS_META[l]["nature"] for l in FS_LINE_NAMES])}
        t["Nat"] = t["Line"].map(nat)
        t["Sign"] = np.where(t["Nat"].isin(["asset", "expense"]), 1.0, -1.0)
        t["Natural"] = t["Balance"] * t["Sign"]
        self._tb = t
        pl = t[t["Line"].isin(PL_LINES)]
        ytd = pl.pivot_table(index=["Period", "BU"], columns="Line", values="Natural", aggfunc="sum").fillna(0.0)
        for l in PL_LINES:
            if l not in ytd:
                ytd[l] = 0.0
        ytd = ytd[PL_LINES]
        # complete the grid so every BU has every period
        periods = sorted(t["Period"].unique())
        ytd = ytd.reindex(pd.MultiIndex.from_product([periods, self.bus], names=["Period", "BU"])).fillna(0.0)
        mon = ytd.copy()
        for b in self.bus:
            prev = None
            for p in periods:
                cur = ytd.loc[(p, b)]
                mon.loc[(p, b)] = cur if (prev is None or p.month == fy_start) else cur - ytd.loc[(prev, b)]
                prev = p
        self.ytd, self.monthly, self.periods = ytd, mon, periods
        self.budget = None
        if budget_bu is not None and len(budget_bu):
            bm = dict(zip(self.mapping["Code"], self.mapping["FS Line"]))
            b2 = budget_bu.assign(Line=budget_bu["Code"].map(bm)).dropna(subset=["Line"])
            b2 = b2[b2["Line"].isin(PL_LINES)]
            self.budget = b2.pivot_table(index=["Period", "BU"], columns="Line", values="Amount", aggfunc="sum").fillna(0.0)
            for l in PL_LINES:
                if l not in self.budget:
                    self.budget[l] = 0.0
            self.budget = self.budget[PL_LINES]

    # ------------------------------------------------------------ helpers
    def _fy_periods(self, p) -> list:
        p = pd.Timestamp(p)
        return [q for q in self.periods if q <= p and (q.year, q.month >= self.fy_start) and
                ((q.year == p.year and q.month >= self.fy_start) or (self.fy_start > 1 and q.year == p.year - 1 and q.month >= self.fy_start))] if self.fy_start == 1 else \
            [q for q in self.periods if q <= p and q > p - pd.DateOffset(months=12)]

    def _sum(self, frame, bu, periods):
        idx = [(q, bu) for q in periods if (q, bu) in frame.index]
        return frame.loc[idx].sum() if idx else pd.Series(0.0, index=PL_LINES)

    def actual(self, bu, p, basis="YTD") -> pd.Series:
        p = pd.Timestamp(p)
        if basis == "Month":
            return self.monthly.loc[(p, bu)]
        return self._sum(self.monthly, bu, self._fy_periods(p))

    def budget_vals(self, bu, p, basis="YTD"):
        if self.budget is None:
            return None
        p = pd.Timestamp(p)
        per = [p] if basis == "Month" else self._fy_periods(p)
        return self._sum(self.budget, bu, per)

    # --------------------------------------------------------------- P&L
    def pl_table(self, p, basis="YTD", allocate=False) -> pd.DataFrame:
        """BU columns of a full income statement (+ Company). allocate=True spreads shared (COR) cost to operating BUs by revenue."""
        raw = {b: self.actual(b, p, basis) for b in self.bus}
        if allocate and SHARED in raw:
            rev = {b: raw[b]["Revenue"] for b in self.ops}
            tot = sum(rev.values()) or 1.0
            cor = raw[SHARED]
            raw2 = {}
            for b in self.ops:
                v = raw[b].copy()
                w = rev[b] / tot
                for l in PL_LINES:
                    if l not in ("Revenue", "Income tax"):
                        v[l] = v[l] + cor[l] * w
                v["Revenue"] += cor["Revenue"] * w
                raw2[b] = v
            raw = raw2
            cols = self.ops
        else:
            cols = self.bus
        out = {self.names.get(b, b): build_is(raw[b]) for b in cols}
        df = pd.DataFrame(out)
        df["Company"] = sum(build_is(raw[b]) for b in cols)
        return df

    def kpi_table(self, p, basis="YTD", allocate=False) -> pd.DataFrame:
        t = self.pl_table(p, basis, allocate)
        rev = t.loc["Revenue"].replace(0, np.nan)
        k = pd.DataFrame({"Revenue": t.loc["Revenue"], "Gross profit": t.loc["Gross profit"],
                          "Gross margin %": t.loc["Gross profit"] / rev * 100, "EBITDA": t.loc["EBITDA"],
                          "EBITDA margin %": t.loc["EBITDA"] / rev * 100, "EBIT": t.loc["EBIT (operating profit)"],
                          "EBIT margin %": t.loc["EBIT (operating profit)"] / rev * 100,
                          "Revenue share %": t.loc["Revenue"] / t.loc["Revenue", "Company"] * 100})
        return k

    def variance_table(self, p, basis="YTD") -> pd.DataFrame | None:
        """Actual vs budget by BU for Revenue, Gross profit, EBITDA, EBIT (positive variance = favourable)."""
        if self.budget is None:
            return None
        rows = []
        for b in self.bus:
            a, bd = self.actual(b, p, basis), self.budget_vals(b, p, basis)
            ia, ib = build_is(a), build_is(bd)
            for m in ("Revenue", "Gross profit", "EBITDA", "EBIT (operating profit)"):
                rows.append({"BU": self.names.get(b, b), "Code": b, "Metric": m, "Actual": ia[m], "Budget": ib[m],
                             "Variance": ia[m] - ib[m], "Var %": (ia[m] - ib[m]) / abs(ib[m]) * 100 if ib[m] else np.nan})
        return pd.DataFrame(rows)

    def monthly_series(self, metric="Revenue") -> pd.DataFrame:
        rows = {}
        for b in self.bus:
            rows[self.names.get(b, b)] = pd.Series({p: build_is(self.monthly.loc[(p, b)])[metric] for p in self.periods})
        return pd.DataFrame(rows)

    # ----------------------------------------------------- segment assets
    def segment_assets(self, p) -> pd.DataFrame:
        p = pd.Timestamp(p)
        t = self._tb[(self._tb["Period"] == p)]
        g = lambda line: t[t["Line"] == line].groupby("BU")["Natural"].sum()
        df = pd.DataFrame({"Trade receivables (net)": g("Trade receivables").add(g("ECL allowance"), fill_value=0),
                           "Inventory (net)": g("Inventory").add(g("Inventory provision"), fill_value=0),
                           "PPE (net)": g("Property, plant & equipment").add(g("Accumulated depreciation"), fill_value=0)}).reindex(self.bus).fillna(0.0)
        df["Segment operating assets"] = df.sum(axis=1)
        df.index = [self.names.get(b, b) for b in df.index]
        return df

    def roce(self, p, basis="YTD") -> pd.DataFrame:
        """Return on operating assets by BU (annualised EBIT after shared-cost allocation / segment assets)."""
        p = pd.Timestamp(p)
        k = self.kpi_table(p, basis, allocate=True)
        sa = self.segment_assets(p)["Segment operating assets"]
        n = len(self._fy_periods(p)) if basis == "YTD" else 1
        out = pd.DataFrame({"EBIT (allocated)": k["EBIT"]})
        out["Segment assets"] = [sa.get(i, np.nan) for i in out.index]
        out.loc["Company", "Segment assets"] = sa.sum()
        out["Return on assets % (annualised)"] = out["EBIT (allocated)"] * 12 / n / out["Segment assets"] * 100
        return out

    def working_capital_by_bu(self, p) -> pd.DataFrame:
        sa = self.segment_assets(p)
        k = self.kpi_table(p, "YTD", False)
        n = len(self._fy_periods(p))
        rev_ann = k["Revenue"] * 12 / n
        out = pd.DataFrame({"Receivables": sa["Trade receivables (net)"], "Inventory": sa["Inventory (net)"]})
        out["DSO (days)"] = (out["Receivables"] / rev_ann.reindex(out.index) * 365).replace([np.inf], np.nan)
        return out.loc[[i for i in out.index if i != self.names[SHARED]]]
