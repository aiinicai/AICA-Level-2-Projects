"""
Core finance engine.

Everything the dashboard shows is calculated here, deterministically, from the
uploaded trial balances (and budget).  The AI layer only *explains* these numbers;
it never calculates them.

Conventions
-----------
* Trial-balance balances are stored signed (debit +, credit -).
* P&L accounts in the TB are year-to-date (YTD) as in most ERP extracts (Oracle EBS,
  SAP, Tally ...).  Monthly movement = YTD(this month) - YTD(prior month); the first
  month of the financial year restarts from zero.
* Balance-sheet "natural" amounts: assets = debit balance, liabilities & equity = credit balance.
* P&L "natural" amounts: income and expenses are both shown positive.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import BS_LINES, FS_LINE_NAMES, FS_META, OPEX_LINES, PL_LINES
from .mapping import build_mapping, map_account

INCOME_LINES = [l for l in PL_LINES if FS_META[l]["nature"] == "income"]

# P&L presentation: (label, kind, source)   kind: line | sum
IS_LAYOUT = [
    ("Revenue", "line", "Revenue"),
    ("Cost of sales", "line", "Cost of sales"),
    ("Gross profit", "calc", None),
    ("Staff costs", "line", "Staff costs"),
    ("Occupancy costs", "line", "Occupancy costs"),
    ("Selling, marketing & travel", "line", "Selling, marketing & travel"),
    ("Administrative expenses", "line", "Administrative expenses"),
    ("Total operating expenses", "calc", None),
    ("EBITDA", "calc", None),
    ("Depreciation & amortisation", "line", "Depreciation & amortisation"),
    ("EBIT (operating profit)", "calc", None),
    ("Other income", "line", "Other income"),
    ("Finance costs", "line", "Finance costs"),
    ("Profit before tax", "calc", None),
    ("Income tax", "line", "Income tax"),
    ("Net profit", "calc", None),
]
FAVOURABLE_WHEN_HIGHER = {"Revenue", "Gross profit", "EBITDA", "EBIT (operating profit)", "Other income",
                          "Profit before tax", "Net profit"}
SUBTOTALS = {"Gross profit", "Total operating expenses", "EBITDA", "EBIT (operating profit)",
             "Profit before tax", "Net profit"}


def build_is(v: dict | pd.Series) -> pd.Series:
    """Turn {FS line: natural amount} into the full ordered income statement."""
    g = lambda k: float(v.get(k, 0.0) or 0.0) if not pd.isna(v.get(k, 0.0)) else np.nan
    rev, cogs = g("Revenue"), g("Cost of sales")
    gp = rev - cogs
    opex = sum(g(l) for l in OPEX_LINES)
    ebitda = gp - opex
    ebit = ebitda - g("Depreciation & amortisation")
    pbt = ebit + g("Other income") - g("Finance costs")
    net = pbt - g("Income tax")
    out = {}
    for label, kind, src in IS_LAYOUT:
        out[label] = {"Gross profit": gp, "Total operating expenses": opex, "EBITDA": ebitda,
                      "EBIT (operating profit)": ebit, "Profit before tax": pbt,
                      "Net profit": net}.get(label) if kind == "calc" else g(src)
    return pd.Series(out)


def fy_of(p: pd.Timestamp, fy_start: int = 1) -> int:
    return p.year if p.month >= fy_start else p.year - 1


@dataclass
class FinancialModel:
    tb: pd.DataFrame                     # Period, Code, Name, Balance [, FS Line]
    mapping: pd.DataFrame                # Code, Name, FS Line, Source
    budget: pd.DataFrame | None = None   # Period, Code, Amount
    fy_start: int = 1
    company: str = "Company"
    currency: str = "OMR"
    notes: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------ init
    def __post_init__(self):
        m = self.mapping.set_index("Code")["FS Line"]
        tb = self.tb.copy()
        tb["Line"] = tb["Code"].map(m)
        self.tb = tb
        self.periods: list[pd.Timestamp] = sorted(tb["Period"].unique())
        self.periods = [pd.Timestamp(p) for p in self.periods]
        piv = tb.pivot_table(index="Line", columns="Period", values="Balance", aggfunc="sum").reindex(FS_LINE_NAMES).fillna(0.0)
        piv.columns = [pd.Timestamp(c) for c in piv.columns]
        self.signed = piv                                    # debit +, credit -
        nat = piv.copy()
        for l in FS_LINE_NAMES:
            if FS_META[l]["nature"] in ("liability", "equity", "income"):
                nat.loc[l] = -piv.loc[l]
        self.natural = nat                                   # natural sign per line
        self.pl_ytd = nat.loc[PL_LINES]
        self.bs_nat = nat.loc[BS_LINES]
        self.net_profit_ytd = self.pl_ytd.apply(lambda c: build_is(c)["Net profit"])
        self._compute_monthly_pl()
        self._compute_cash_flow()
        self._prepare_budget()

    # -------------------------------------------------------------- monthly P&L
    def fy(self, p) -> int:
        return fy_of(pd.Timestamp(p), self.fy_start)

    def _compute_monthly_pl(self) -> None:
        cols, span = {}, {}
        prev = None
        for p in self.periods:
            ytd = self.pl_ytd[p]
            if prev is None:
                cols[p] = ytd if p.month == self.fy_start else pd.Series(np.nan, index=PL_LINES)
                span[p] = 1
            else:
                months = (p.year - prev.year) * 12 + p.month - prev.month
                if self.fy(p) == self.fy(prev):
                    if ytd.abs().sum() < 0.5 and self.pl_ytd[prev].abs().sum() > 0.5:
                        cols[p] = pd.Series(np.nan, index=PL_LINES)
                        self.notes.append(f"{p:%b-%Y}: P&L balances are zero (post-closing TB); monthly P&L for this period is unavailable.")
                    else:
                        cols[p] = ytd - self.pl_ytd[prev]
                else:
                    cols[p] = ytd
                span[p] = months
            prev = p
        self.pl_month = pd.DataFrame(cols)
        self.span = pd.Series(span)

    # ---------------------------------------------------------------- cash flow
    CF_LAYOUT = [
        ("Net profit for the period", "op"), ("Add: depreciation & amortisation", "op"),
        ("(Increase)/decrease in trade receivables (net)", "op"),
        ("(Increase)/decrease in other receivables & prepayments", "op"),
        ("(Increase)/decrease in inventories (net)", "op"),
        ("Increase/(decrease) in trade payables", "op"),
        ("Increase/(decrease) in accruals & other payables", "op"),
        ("Increase/(decrease) in tax payable & employee benefits", "op"),
        ("Net cash from operating activities", "op_total"),
        ("Purchase of property, plant & equipment", "inv"),
        ("Disposals & other fixed-asset movements", "inv"),
        ("Net cash from investing activities", "inv_total"),
        ("Net change in short-term borrowings", "fin"),
        ("Term loan drawn / (repaid)", "fin"),
        ("Share capital & reserves movements", "fin"),
        ("Dividends & other equity movements", "fin"),
        ("Net cash from financing activities", "fin_total"),
        ("Net change in cash", "net"),
    ]

    def _compute_cash_flow(self) -> None:
        S = self.signed
        cols = {}
        for i, p in enumerate(self.periods):
            names = [c[0] for c in self.CF_LAYOUT]
            if i == 0 or self.pl_month[p].isna().any():
                cols[p] = pd.Series(np.nan, index=names)
                continue
            q = self.periods[i - 1]
            d = lambda *lines: sum(S.loc[l, p] - S.loc[l, q] for l in lines)
            mp = build_is(self.pl_month[p])
            npm = mp["Net profit"]
            dep = float(self.pl_month.loc["Depreciation & amortisation", p])
            re_total = lambda x: S.loc["Retained earnings", x] + (-self.net_profit_ytd[x])
            row = {
                "Net profit for the period": npm,
                "Add: depreciation & amortisation": dep,
                "(Increase)/decrease in trade receivables (net)": -d("Trade receivables", "ECL allowance"),
                "(Increase)/decrease in other receivables & prepayments": -d("Other receivables", "Prepayments"),
                "(Increase)/decrease in inventories (net)": -d("Inventory", "Inventory provision"),
                "Increase/(decrease) in trade payables": -d("Trade payables"),
                "Increase/(decrease) in accruals & other payables": -d("Accrued expenses", "Other payables"),
                "Increase/(decrease) in tax payable & employee benefits": -d("Income tax payable", "Employee end-of-service benefits"),
                "Purchase of property, plant & equipment": -d("Property, plant & equipment"),
                "Disposals & other fixed-asset movements": -d("Accumulated depreciation") - dep,
                "Net change in short-term borrowings": -d("Short-term borrowings"),
                "Term loan drawn / (repaid)": -d("Current portion of term loan", "Term loan - non-current"),
                "Share capital & reserves movements": -d("Share capital", "Reserves"),
                "Dividends & other equity movements": -((re_total(p) - re_total(q)) + npm),
            }
            row["Net cash from operating activities"] = sum(list(row.values())[:8])
            row["Net cash from investing activities"] = row["Purchase of property, plant & equipment"] + row["Disposals & other fixed-asset movements"]
            row["Net cash from financing activities"] = sum(row[k] for k in (
                "Net change in short-term borrowings", "Term loan drawn / (repaid)",
                "Share capital & reserves movements", "Dividends & other equity movements"))
            row["Net change in cash"] = (row["Net cash from operating activities"]
                                         + row["Net cash from investing activities"]
                                         + row["Net cash from financing activities"])
            cols[p] = pd.Series(row).reindex(names)
        self.cf_month = pd.DataFrame(cols)

    def cash(self, p) -> float:
        return float(self.bs_nat.loc["Cash & bank", pd.Timestamp(p)])

    def prev_period(self, p):
        i = self.periods.index(pd.Timestamp(p))
        return self.periods[i - 1] if i > 0 else None

    def period_range_ytd(self, p) -> list[pd.Timestamp]:
        p = pd.Timestamp(p)
        return [x for x in self.periods if self.fy(x) == self.fy(p) and x <= p]

    def cashflow(self, periods: list[pd.Timestamp]) -> pd.DataFrame:
        """Sum monthly cash flows over a list of periods; adds opening / closing cash and a check."""
        cols = [c for c in periods if c in self.cf_month.columns]
        if not cols:
            return pd.DataFrame()
        s = self.cf_month[cols].sum(axis=1, min_count=1)
        first_prev = self.prev_period(cols[0])
        opening = self.cash(first_prev) if first_prev is not None else np.nan
        closing = self.cash(cols[-1])
        out = s.to_frame("Amount")
        out.loc["Opening cash & bank"] = opening
        out.loc["Closing cash & bank"] = closing
        out.loc["Check: movement vs balance sheet"] = (
            (opening + s["Net change in cash"]) - closing) if not np.isnan(opening) else np.nan
        return out

    # ------------------------------------------------------------------- budget
    def _prepare_budget(self) -> None:
        self.has_budget = self.budget is not None and len(self.budget) > 0
        if not self.has_budget:
            self.bud_month = pd.DataFrame(index=PL_LINES)
            return
        m = self.mapping.set_index("Code")["FS Line"].to_dict()
        b = self.budget.copy()
        b["Line"] = [m.get(c) or map_account(c, c)[0] for c in b["Code"]]
        b = b[b["Line"].isin(PL_LINES)]
        piv = b.pivot_table(index="Line", columns="Period", values="Amount", aggfunc="sum").reindex(PL_LINES).fillna(0.0)
        piv.columns = [pd.Timestamp(c) for c in piv.columns]
        self.bud_month = piv

    # ----------------------------------------------------------- value accessors
    def month_vals(self, p) -> pd.Series:
        return self.pl_month[pd.Timestamp(p)]

    def ytd_vals(self, p) -> pd.Series:
        return self.pl_ytd[pd.Timestamp(p)]

    def ltm_vals(self, p) -> pd.Series | None:
        """Last 12 months; None when fewer than 12 monthly movements are available."""
        p = pd.Timestamp(p)
        idx = [x for x in self.periods if x <= p][-12:]
        if len(idx) < 12 or self.pl_month[idx].isna().any().any():
            return None
        if int(self.span[idx].sum()) != 12:
            return None
        return self.pl_month[idx].sum(axis=1)

    def annual_vals(self, p) -> tuple[pd.Series, str]:
        """LTM when possible, otherwise annualised FY-to-date. Returns (values, basis label)."""
        l = self.ltm_vals(p)
        if l is not None:
            return l, "LTM"
        y = self.ytd_vals(p)
        n = max((pd.Timestamp(p).month - self.fy_start) % 12 + 1, 1)
        return y * 12 / n, f"annualised {n}M"

    def bud_vals(self, p, basis: str) -> pd.Series | None:
        if not self.has_budget:
            return None
        p = pd.Timestamp(p)
        if basis == "Month":
            if p not in self.bud_month.columns:
                return None
            return self.bud_month[p]
        cols = [x for x in self.bud_month.columns if self.fy(x) == self.fy(p) and x <= p]
        if not cols:
            return None
        return self.bud_month[cols].sum(axis=1)

    def prior_year_period(self, p):
        p = pd.Timestamp(p)
        t = (p - pd.DateOffset(years=1)) + pd.offsets.MonthEnd(0)
        return t if t in self.pl_ytd.columns else None

    def py_vals(self, p, basis: str) -> pd.Series | None:
        t = self.prior_year_period(p)
        if t is None:
            return None
        v = self.month_vals(t) if basis == "Month" else self.ytd_vals(t)
        return None if v.isna().all() else v

    def actual_vals(self, p, basis: str) -> pd.Series:
        return self.month_vals(p) if basis == "Month" else self.ytd_vals(p)

    # --------------------------------------------------------------- statements
    def income_statement(self, p, basis: str = "YTD") -> pd.DataFrame:
        """Columns: Actual, Budget, Variance, Var %, Prior year, YoY %. basis: Month | YTD"""
        a = build_is(self.actual_vals(p, basis))
        out = pd.DataFrame({"Actual": a})
        bv = self.bud_vals(p, basis)
        if bv is not None:
            b = build_is(bv)
            out["Budget"] = b
            fav = pd.Series({k: 1 if k in FAVOURABLE_WHEN_HIGHER else -1 for k in a.index})
            out["Variance"] = (a - b) * fav            # + = favourable, - = adverse
            out["Var %"] = np.where(b.abs() > 1e-9, out["Variance"] / b.abs() * 100, np.nan)
        pv = self.py_vals(p, basis)
        if pv is not None:
            c = build_is(pv)
            out["Prior year"] = c
            out["YoY %"] = np.where(c.abs() > 1e-9, (a - c) / c.abs() * 100, np.nan)
        return out

    def is_trend(self) -> pd.DataFrame:
        """Monthly income statement (rows = IS lines, columns = periods with data)."""
        cols = {p: build_is(self.pl_month[p]) for p in self.periods if not self.pl_month[p].isna().any()}
        return pd.DataFrame(cols)

    def balance_sheet(self, p) -> pd.DataFrame:
        """Presentation balance sheet: columns Section, Line, Amount (natural)."""
        p = pd.Timestamp(p)
        b = self.bs_nat[p]
        np_ytd = float(self.net_profit_ytd[p])
        rows = [
            ("Non-current assets", "Property, plant & equipment (net)", b["Property, plant & equipment"] + b["Accumulated depreciation"]),
            ("Current assets", "Cash & bank", b["Cash & bank"]),
            ("Current assets", "Trade receivables (net)", b["Trade receivables"] + b["ECL allowance"]),
            ("Current assets", "Other receivables", b["Other receivables"]),
            ("Current assets", "Prepayments", b["Prepayments"]),
            ("Current assets", "Inventories (net)", b["Inventory"] + b["Inventory provision"]),
            ("Equity", "Share capital", b["Share capital"]),
            ("Equity", "Reserves", b["Reserves"]),
            ("Equity", "Retained earnings (incl. current-year profit)", b["Retained earnings"] + np_ytd),
            ("Non-current liabilities", "Term loan - non-current", b["Term loan - non-current"]),
            ("Non-current liabilities", "Employee end-of-service benefits", b["Employee end-of-service benefits"]),
            ("Current liabilities", "Trade payables", b["Trade payables"]),
            ("Current liabilities", "Accrued expenses", b["Accrued expenses"]),
            ("Current liabilities", "Other payables", b["Other payables"]),
            ("Current liabilities", "Income tax payable", b["Income tax payable"]),
            ("Current liabilities", "Short-term borrowings", b["Short-term borrowings"]),
            ("Current liabilities", "Current portion of term loan", b["Current portion of term loan"]),
        ]
        return pd.DataFrame(rows, columns=["Section", "Line", "Amount"])

    def bs_totals(self, p) -> dict:
        df = self.balance_sheet(p)
        s = df.groupby("Section")["Amount"].sum()
        g = lambda k: float(s.get(k, 0.0))
        out = {
            "Non-current assets": g("Non-current assets"), "Current assets": g("Current assets"),
            "Equity": g("Equity"), "Non-current liabilities": g("Non-current liabilities"),
            "Current liabilities": g("Current liabilities"),
        }
        out["Total assets"] = out["Non-current assets"] + out["Current assets"]
        out["Total liabilities"] = out["Non-current liabilities"] + out["Current liabilities"]
        out["Total equity & liabilities"] = out["Equity"] + out["Total liabilities"]
        out["Difference"] = out["Total assets"] - out["Total equity & liabilities"]
        return out

    def bs_comparison(self, p, q) -> pd.DataFrame:
        a, b = self.balance_sheet(p), self.balance_sheet(q)
        df = a.merge(b, on=["Section", "Line"], suffixes=("", "_cmp"))
        df["Change"] = df["Amount"] - df["Amount_cmp"]
        return df

    # ------------------------------------------------------- balance-sheet helpers
    def gross(self, line: str, p) -> float:
        return float(self.bs_nat.loc[line, pd.Timestamp(p)])

    def debt(self, p) -> float:
        return sum(self.gross(l, p) for l in ("Short-term borrowings", "Current portion of term loan", "Term loan - non-current"))

    def net_debt(self, p) -> float:
        return self.debt(p) - self.cash(p)

    def equity(self, p) -> float:
        return self.bs_totals(p)["Equity"]

    def months_in_fy(self, p) -> int:
        p = pd.Timestamp(p)
        return (p.month - self.fy_start) % 12 + 1


def build_model(tb: pd.DataFrame, budget: pd.DataFrame | None = None, overrides: dict | None = None,
                company: str = "Company", currency: str = "OMR", fy_start: int = 1) -> FinancialModel:
    accounts = tb[["Code", "Name"] + (["FS Line"] if "FS Line" in tb else [])].drop_duplicates("Code")
    mapping = build_mapping(accounts, overrides)
    return FinancialModel(tb=tb.drop(columns=["FS Line"], errors="ignore"), mapping=mapping, budget=budget,
                          fy_start=fy_start, company=company, currency=currency)
