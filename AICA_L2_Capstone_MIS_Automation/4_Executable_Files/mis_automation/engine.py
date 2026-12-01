"""Calculation engine: tidy data model + independent pandas computation of every KPI.

The Excel workbooks recompute the same numbers with live formulas; the automated tests
compare those formula results with the numbers produced here (two independent paths).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import config as C
from .loader import Inputs

INCOME_LINES = {"Revenue", "Other operating income", "Finance income"}


@dataclass
class Model:
    inp: Inputs
    company: str
    currency: str
    fy: int
    rep_month: int
    tax_rate: float
    pnl: pd.DataFrame            # long: Scenario, Month, PC, GL, GL Name, MIS Line, MIS Section, FS Caption, Amount
    bs: pd.DataFrame             # GL, GL Name, FS Caption, FS Group, Opening, Closing  (Dr +)
    tb_mapped: pd.DataFrame      # FS workbook feed (GL x PC)
    metrics: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ P&L tables
    def line_sums(self, scenario="Actual", months=None, pc=None) -> pd.Series:
        df = self.pnl[self.pnl["Scenario"] == scenario]
        if months is not None:
            df = df[df["Month"].isin(list(months))]
        if pc is not None:
            df = df[df["PC"] == pc]
        return df.groupby("MIS Line")["Amount"].sum()

    def pnl_table(self, scenario="Actual", months=None, pc=None) -> dict:
        """Return {KEY: value} for every row of MIS_SPEC (leaves, sums and margin %)."""
        s = self.line_sums(scenario, months, pc)
        v: dict[str, float] = {}
        for key, label, _d, kind, expr in C.MIS_SPEC:
            if kind == "leaf":
                v[key] = float(s.get(label, 0.0))
        for key, label, _d, kind, expr in C.MIS_SPEC:
            if kind in ("sum", "pct"):
                v[key] = _eval_spec(expr, v)   # fixed grammar, no eval()
        return v

    def ytd(self, scenario="Actual", pc=None):
        return self.pnl_table(scenario, range(1, self.rep_month + 1), pc)

    def month(self, scenario="Actual", m=None, pc=None):
        return self.pnl_table(scenario, [m or self.rep_month], pc)

    def monthly_series(self, key, scenario="Actual") -> list[float]:
        return [self.pnl_table(scenario, [m])[key] for m in range(1, self.rep_month + 1)]


def _eval_spec(expr: str, v: dict) -> float:
    """Evaluate the small, fixed grammar of MIS_SPEC expressions safely."""
    if expr.startswith("IF("):
        # IF({REV}=0,0,{X}/{REV})
        inner = expr[3:-1]
        num_key = inner.split(",")[2].split("/")[0].strip("{}")
        return 0.0 if v["REV"] == 0 else v[num_key] / v["REV"]
    total, sign, token = 0.0, 1, ""
    for ch in expr + "+":
        if ch in "+-":
            if token:
                total += sign * v[token.strip("{}")]
                token = ""
            sign = 1 if ch == "+" else -1
        else:
            token += ch
    return total


def _natural(df: pd.DataFrame, typ: pd.Series) -> pd.Series:
    t = df["GL Code"].map(typ)
    return (df["Credit"] - df["Debit"]).where(t == "I", df["Debit"] - df["Credit"])


def build_model(inp: Inputs) -> Model:
    mp = inp.mapping.set_index("GL Code")
    typ = mp["Account Type"]
    cfg = inp.config
    fy = int(cfg.get("Financial year", C.COMPANY["fy"]))
    rep = int(cfg["Reporting month (1-12)"])

    def decorate(df, scenario):
        out = pd.DataFrame({
            "Scenario": scenario, "Month": df["Month"].values, "PC": df["Profit Center"].values,
            "GL": df["GL Code"].values,
        })
        out["GL Name"] = out["GL"].map(mp["GL Name"])
        out["MIS Line"] = out["GL"].map(mp["MIS Line"])
        out["MIS Section"] = out["GL"].map(mp["MIS Section"])
        out["FS Caption"] = out["GL"].map(mp["FS Caption"])
        return out

    mv = inp.tb[inp.tb["Balance Type"] == "Movement"]
    act = decorate(mv, "Actual")
    act["Amount"] = _natural(mv, typ).values
    bud = decorate(inp.budget, "Budget")
    bud["Amount"] = inp.budget["Amount"].values
    pyr = decorate(inp.py, "PY")
    pyr["Amount"] = inp.py["Amount"].values
    pnl = pd.concat([act, bud, pyr], ignore_index=True)
    pnl = pnl[pnl["MIS Line"].astype(str).str.len() > 0]
    pnl = (pnl.groupby(["Scenario", "Month", "PC", "GL", "GL Name", "MIS Line", "MIS Section", "FS Caption"],
                       as_index=False)["Amount"].sum())

    # --- balance sheet (Dr +, Cr -)
    def bal(bt):
        d = inp.tb[inp.tb["Balance Type"] == bt]
        return (d.assign(Net=d["Debit"] - d["Credit"]).groupby("GL Code")["Net"].sum())
    bs = mp[mp["Account Type"].isin(list("ALE"))][["GL Name", "FS Caption", "FS Group"]].copy()
    bs["Opening"] = bal("Opening").reindex(bs.index).fillna(0)
    bs["Closing"] = bal("Closing").reindex(bs.index).fillna(0)
    bs = bs.reset_index().rename(columns={"GL Code": "GL"})

    # --- GL x PC feed for the financial statements workbook (Dr +)
    ytd_months = range(1, rep + 1)
    a = mv[mv["Month"].isin(ytd_months)].assign(Net=lambda d: d["Debit"] - d["Credit"])
    a = a.groupby(["GL Code", "Profit Center"])["Net"].sum().rename("YTD").reset_index()
    p = inp.py[inp.py["Month"].isin(ytd_months)].copy()
    p["Net"] = [(-x if typ[g] == "I" else x) for g, x in zip(p["GL Code"], p["Amount"])]
    p = p.groupby(["GL Code", "Profit Center"])["Net"].sum().rename("PY").reset_index()
    pl = a.merge(p, on=["GL Code", "Profit Center"], how="outer").fillna(0)
    pl["Opening"] = 0.0
    bsf = bs.rename(columns={"GL": "GL Code"})[["GL Code", "Opening", "Closing"]].copy()
    bsf["Profit Center"] = "CORP"
    bsf["PY"] = 0.0
    bsf = bsf.rename(columns={"Closing": "YTD"})
    tbm = pd.concat([pl[["GL Code", "Profit Center", "Opening", "YTD", "PY"]],
                     bsf[["GL Code", "Profit Center", "Opening", "YTD", "PY"]]], ignore_index=True)
    tbm["GL Name"] = tbm["GL Code"].map(mp["GL Name"])
    tbm["FS Statement"] = tbm["GL Code"].map(mp["FS Statement"])
    tbm["FS Caption"] = tbm["GL Code"].map(mp["FS Caption"])
    tbm["FS Group"] = tbm["GL Code"].map(mp["FS Group"])
    tbm = tbm.sort_values(["GL Code", "Profit Center"]).reset_index(drop=True)

    model = Model(inp=inp, company=str(cfg.get("Company name", C.COMPANY["name"])),
                  currency=str(cfg.get("Currency", "OMR")), fy=fy, rep_month=rep,
                  tax_rate=float(cfg.get("Income tax rate", 0.15)), pnl=pnl, bs=bs, tb_mapped=tbm)
    model.metrics = compute_metrics(model)
    return model


# --------------------------------------------------------------------------------------
def compute_metrics(m: Model) -> dict:
    """Headline numbers used by the PPT, commentary and the tests."""
    ytd = {s: m.ytd(s) for s in ("Actual", "Budget", "PY")}
    mon = {s: m.month(s) for s in ("Actual", "Budget", "PY")}
    pcs = {pc: {s: m.ytd(s, pc) for s in ("Actual", "Budget", "PY")} for pc in C.PC_ORDER}

    cap = m.bs.groupby("FS Caption")[["Opening", "Closing"]].sum()
    gl = m.bs.set_index("GL")[["Opening", "Closing"]]
    days = (pd.Timestamp(m.fy, m.rep_month, 1) + pd.offsets.MonthEnd(0) - pd.Timestamp(m.fy, 1, 1)).days + 1

    def pick(col):
        g = lambda code: float(gl.loc[code, col])
        recv, inv = g(1100), g(1200)
        pay = -g(2010)
        cash = g(1010)
        debt = -(g(2100) + g(2110))
        cur_assets = cash + recv + g(1110) + inv
        cur_liab = -(g(2010) + g(2020) + g(2040) + g(2100))
        equity = -(g(3010) + g(3020) + g(3030) + g(3040))
        return dict(cash=cash, recv=recv, inv=inv, pay=pay, debt=debt, cur_assets=cur_assets,
                    cur_liab=cur_liab, equity=equity)
    op, cl = pick("Opening"), pick("Closing")
    ytd_a, ytd_py = ytd["Actual"], ytd["PY"]
    cl["equity"] += ytd_a["PAT"]
    purchases = lambda t: t["MAT"] + t["SUB"] + t["FEQ"]

    def kpis(b, t):
        return {
            "DSO": b["recv"] / t["REV"] * days if t["REV"] else 0,
            "DIO": b["inv"] / t["MAT"] * days if t["MAT"] else 0,
            "DPO": b["pay"] / purchases(t) * days if purchases(t) else 0,
            "Current ratio": b["cur_assets"] / b["cur_liab"],
            "Quick ratio": (b["cur_assets"] - b["inv"]) / b["cur_liab"],
            "Net debt": b["debt"] - b["cash"],
            "Gearing": b["debt"] / (b["debt"] + b["equity"]),
        }
    k_open, k_close = kpis(op, ytd_py), kpis(cl, ytd_a)
    for k in (k_open, k_close):
        k["CCC"] = k["DSO"] + k["DIO"] - k["DPO"]
    k_close["Net debt / EBITDA (annualised)"] = k_close["Net debt"] / (ytd_a["EBITDA"] * 12 / m.rep_month)
    k_open["Net debt / EBITDA (annualised)"] = k_open["Net debt"] / (ytd_py["EBITDA"] * 12 / m.rep_month)
    k_close["Interest cover"] = ytd_a["EBIT"] / ytd_a["FIN_COST"] if ytd_a["FIN_COST"] else 0
    k_open["Interest cover"] = ytd_py["EBIT"] / ytd_py["FIN_COST"] if ytd_py["FIN_COST"] else 0

    # --- cash flow (indirect) from balance-sheet movements
    g = lambda code, col: float(gl.loc[code, col])
    d = lambda code: g(code, "Closing") - g(code, "Opening")
    pat, pbt = ytd_a["PAT"], ytd_a["PBT"]
    dep = ytd_a["DEP"]
    cf = {
        "PBT": pbt, "Depreciation": dep,
        "EOSB movement": -d(2200),
        "Receivables": -(d(1100) + d(1110)), "Inventories": -d(1200), "Payables": -(d(2010) + d(2020)),
    }
    cf["Cash generated from operations"] = sum(cf.values())
    cf["Tax paid"] = -(-g(2040, "Opening") + ytd_a["TAX"] - -g(2040, "Closing"))
    cf["Net cash from operations"] = cf["Cash generated from operations"] + cf["Tax paid"]
    cf["Capex"] = -d(1500)
    cf["Net cash from investing"] = cf["Capex"]
    cf["Borrowings repaid"] = -(d(2100) + d(2110))
    cf["Dividends paid"] = -g(3040, "Closing")
    cf["Share capital"] = -d(3010)
    cf["Net cash from financing"] = cf["Borrowings repaid"] + cf["Dividends paid"] + cf["Share capital"]
    cf["Net change in cash"] = cf["Net cash from operations"] + cf["Net cash from investing"] + cf["Net cash from financing"]
    cf["Opening cash"] = g(1010, "Opening")
    cf["Closing cash"] = cf["Opening cash"] + cf["Net change in cash"]

    return {"ytd": ytd, "month": mon, "pc": pcs, "days": days, "bs_open": op, "bs_close": cl,
            "kpi_open": k_open, "kpi_close": k_close, "cf": cf, "tb_cash_close": g(1010, "Closing")}
