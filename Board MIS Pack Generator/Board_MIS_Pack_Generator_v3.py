"""
Board MIS Pack Generator
========================
Turns monthly trial balances (Actual, Budget, Prior Year) into a board-ready Excel workbook and PowerPoint
presentation: statements, ratios, native charts, variance commentary and a watch-list.

DESIGN PRINCIPLE
    Python does ALL the arithmetic. The AI model only explains numbers that Python
    has already computed and verified. If the data cannot explain a variance, the
    commentary says "Management input required on the driver."

RUN
    pip install -r requirements.txt
    streamlit run app.py
    python app.py --selftest        # headless checks, no UI, no API key needed

PRIVACY
    API keys are held in memory for the session only. They are never written to disk,
    logged, or placed in the output workbook. Only computed figures (no raw ledger
    data) are sent to the AI provider.
"""
from __future__ import annotations

import io
import json
import logging
import math
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

import numpy as np
import pandas as pd
from pandas.tseries.offsets import MonthEnd

logger = logging.getLogger("board_mis")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# =====================================================================================
# 1. CONFIGURATION
# =====================================================================================
UNIT_SCALE = {"Rupees": 1.0, "Lakhs": 1e5, "Crores": 1e7}
UNIT_LABEL = {"Rupees": "₹", "Lakhs": "₹ Lakhs", "Crores": "₹ Crores"}
UNIT_WORD = {"Rupees": "", "Lakhs": "lakhs", "Crores": "crores"}

# Reporting heads the engine understands. Your Mapping sheet must use exactly these names.
PL_HEADS: dict[str, str] = {  # head -> natural side
    "Revenue from Operations": "income",
    "Cost of Goods Sold": "cost",
    "Employee Cost": "cost",
    "Rent": "cost",
    "Power & Fuel": "cost",
    "Marketing & Selling": "cost",
    "Professional Fees": "cost",
    "Travel & Conveyance": "cost",
    "Repairs & Maintenance": "cost",
    "Other Expenses": "cost",
    "Depreciation": "cost",
    "Finance Cost": "cost",
    "Other Income": "income",
    "Tax Expense": "cost",
}
BS_HEADS: dict[str, str] = {
    "Share Capital": "liability",
    "Reserves & Surplus": "liability",
    "Term Loan": "liability",
    "Working Capital Loan": "liability",
    "Trade Payables": "liability",
    "Other Current Liabilities": "liability",
    "Provisions": "liability",
    "Fixed Assets (Net)": "asset",
    "Inventory": "asset",
    "Trade Receivables": "asset",
    "Cash & Bank": "asset",
    "Other Current Assets": "asset",
}
OPEX_HEADS = ["Employee Cost", "Rent", "Power & Fuel", "Marketing & Selling", "Professional Fees",
              "Travel & Conveyance", "Repairs & Maintenance", "Other Expenses"]

# (line, kind, is_total).  kind: "income" -> higher is favourable, "cost" -> lower is favourable
PL_LINES: list[tuple[str, str, bool]] = [
    ("Revenue from Operations", "income", False),
    ("Cost of Goods Sold", "cost", False),
    ("Gross Profit", "income", True),
    *[(h, "cost", False) for h in OPEX_HEADS],
    ("Total Operating Expenses", "cost", True),
    ("EBITDA", "income", True),
    ("Depreciation", "cost", False),
    ("EBIT", "income", True),
    ("Finance Cost", "cost", False),
    ("Other Income", "income", False),
    ("Profit Before Tax", "income", True),
    ("Tax Expense", "cost", False),
    ("Profit After Tax", "income", True),
]
LINE_KIND = {n: k for n, k, _ in PL_LINES}
LINE_IS_TOTAL = {n: t for n, _, t in PL_LINES}
MAX_MATERIAL_PER_PERIOD = 14


# =====================================================================================
# 2. SMALL HELPERS
# =====================================================================================
def month_ends(start_year: int, n: int = 12) -> list[pd.Timestamp]:
    """Month-end dates for a financial year starting April `start_year`."""
    p = pd.period_range(f"{start_year}-04", periods=n, freq="M")
    return [pd.Timestamp(x.end_time.date()) for x in p]


def fy_start_year(ts) -> int:
    ts = pd.Timestamp(ts)
    return ts.year if ts.month >= 4 else ts.year - 1


def fy_index(ts) -> int:
    """1 = April ... 12 = March."""
    return (pd.Timestamp(ts).month - 4) % 12 + 1


def fy_label(start_year: int) -> str:
    return f"FY {start_year}-{str(start_year + 1)[-2:]}"


def mlabel(ts) -> str:
    return pd.Timestamp(ts).strftime("%b-%y")


def same_month_prior_year(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    return pd.Timestamp(ts.year - 1, ts.month, 1) + MonthEnd(0)


def ytd_by_fy(s: pd.Series) -> pd.Series:
    """Cumulative sum that restarts every April."""
    if s.empty:
        return s
    return s.groupby([fy_start_year(x) for x in s.index]).cumsum()


# =====================================================================================
# 3. DUMMY DATA GENERATOR (generic mid-size Indian company, ~Rs 60 crore revenue)
# =====================================================================================
SEASON = np.array([0.90, 0.92, 0.95, 0.97, 1.00, 1.02, 1.05, 1.08, 1.06, 1.05, 1.00, 1.00])

# ledger, group, head, sub-category, share of head amount (shares sum to 1 within a head)
_R = 0.988
PL_LEDGERS: list[tuple[str, str, str, str, float]] = [
    ("Sales - Domestic", "Sales Accounts", "Revenue from Operations", "Income", 0.86 / _R),
    ("Sales - Export", "Sales Accounts", "Revenue from Operations", "Income", 0.11 / _R),
    ("Other Operating Income", "Sales Accounts", "Revenue from Operations", "Income", 0.03 / _R),
    ("Sales Returns", "Sales Accounts", "Revenue from Operations", "Income", -0.012 / _R),
    ("Raw Material Consumed", "Direct Expenses", "Cost of Goods Sold", "Cost of Sales", 0.72),
    ("Direct Labour & Factory Wages", "Direct Expenses", "Cost of Goods Sold", "Cost of Sales", 0.14),
    ("Freight Inward & Packing", "Direct Expenses", "Cost of Goods Sold", "Cost of Sales", 0.08),
    ("Factory Overheads", "Direct Expenses", "Cost of Goods Sold", "Cost of Sales", 0.06),
    ("Salaries & Wages", "Indirect Expenses", "Employee Cost", "Operating Expense", 0.80),
    ("PF & ESI Contribution", "Indirect Expenses", "Employee Cost", "Operating Expense", 0.08),
    ("Staff Welfare", "Indirect Expenses", "Employee Cost", "Operating Expense", 0.04),
    ("Bonus & Incentives", "Indirect Expenses", "Employee Cost", "Operating Expense", 0.08),
    ("Office & Warehouse Rent", "Indirect Expenses", "Rent", "Operating Expense", 1.0),
    ("Electricity Charges", "Indirect Expenses", "Power & Fuel", "Operating Expense", 0.75),
    ("Fuel & Diesel", "Indirect Expenses", "Power & Fuel", "Operating Expense", 0.25),
    ("Advertising & Promotion", "Indirect Expenses", "Marketing & Selling", "Operating Expense", 0.55),
    ("Sales Commission", "Indirect Expenses", "Marketing & Selling", "Operating Expense", 0.30),
    ("Outward Freight & Distribution", "Indirect Expenses", "Marketing & Selling", "Operating Expense", 0.15),
    ("Legal & Professional Fees", "Indirect Expenses", "Professional Fees", "Operating Expense", 0.85),
    ("Audit Fees", "Indirect Expenses", "Professional Fees", "Operating Expense", 0.15),
    ("Travel & Conveyance", "Indirect Expenses", "Travel & Conveyance", "Operating Expense", 1.0),
    ("Plant & Machinery Repairs", "Indirect Expenses", "Repairs & Maintenance", "Operating Expense", 0.70),
    ("Building & Other Repairs", "Indirect Expenses", "Repairs & Maintenance", "Operating Expense", 0.30),
    ("Insurance", "Indirect Expenses", "Other Expenses", "Operating Expense", 0.20),
    ("Communication & Office Expenses", "Indirect Expenses", "Other Expenses", "Operating Expense", 0.25),
    ("Miscellaneous Expenses", "Indirect Expenses", "Other Expenses", "Operating Expense", 0.55),
    ("Depreciation on Fixed Assets", "Indirect Expenses", "Depreciation", "Depreciation", 1.0),
    ("Interest on Term Loan", "Indirect Expenses", "Finance Cost", "Finance Cost", 0.55),
    ("Interest on Working Capital Loan", "Indirect Expenses", "Finance Cost", "Finance Cost", 0.35),
    ("Bank Charges & Processing Fees", "Indirect Expenses", "Finance Cost", "Finance Cost", 0.10),
    ("Interest Income", "Indirect Incomes", "Other Income", "Other Income", 0.60),
    ("Miscellaneous Income", "Indirect Incomes", "Other Income", "Other Income", 0.40),
    ("Provision for Income Tax - Current", "Indirect Expenses", "Tax Expense", "Tax", 1.0),
]
# ledger, group, head, sub-category
BS_LEDGERS: list[tuple[str, str, str, str]] = [
    ("Equity Share Capital", "Capital Account", "Share Capital", "Equity"),
    ("Reserves & Surplus (Opening Balance)", "Reserves & Surplus", "Reserves & Surplus", "Equity"),
    ("Term Loan - Bank", "Secured Loans", "Term Loan", "Non-current Liability"),
    ("Working Capital Loan - Bank (CC/OD)", "Bank OD A/c", "Working Capital Loan", "Current Liability"),
    ("Sundry Creditors - Trade", "Sundry Creditors", "Trade Payables", "Current Liability"),
    ("Outstanding Expenses", "Current Liabilities", "Other Current Liabilities", "Current Liability"),
    ("GST & Statutory Dues Payable", "Duties & Taxes", "Other Current Liabilities", "Current Liability"),
    ("Provision for Income Tax", "Provisions", "Provisions", "Current Liability"),
    ("Provision for Gratuity & Leave Encashment", "Provisions", "Provisions", "Current Liability"),
    ("Fixed Assets - Net Block", "Fixed Assets", "Fixed Assets (Net)", "Non-current Asset"),
    ("Inventory - Closing Stock", "Stock-in-Hand", "Inventory", "Current Asset"),
    ("Sundry Debtors - Trade", "Sundry Debtors", "Trade Receivables", "Current Asset"),
    ("Cash in Hand", "Cash-in-Hand", "Cash & Bank", "Current Asset"),
    ("Bank - Current Account", "Bank Accounts", "Cash & Bank", "Current Asset"),
    ("Advances & Deposits", "Loans & Advances (Asset)", "Other Current Assets", "Current Asset"),
    ("GST Input Credit & Other Receivables", "Duties & Taxes", "Other Current Assets", "Current Asset"),
]
_BS_LED_HEAD = {led: head for led, _, head, _ in BS_LEDGERS}


def split_int(total: int, shares: list[float]) -> list[int]:
    """Split an integer total by shares; the last item absorbs rounding so the sum is exact."""
    parts = [int(round(total * s)) for s in shares[:-1]]
    return parts + [int(total) - sum(parts)]


def _post(month, ledger: str, amount: int, natural_credit: bool) -> dict:
    if natural_credit:
        credit, debit = max(amount, 0), max(-amount, 0)
    else:
        debit, credit = max(amount, 0), max(-amount, 0)
    return {"Month": month, "Ledger Name": ledger, "Debit": float(debit), "Credit": float(credit)}


def _tb_rows(month, pl_ytd: dict[str, int], bs_led: dict[str, int]) -> list[dict]:
    rows: list[dict] = []
    for head, kind in PL_HEADS.items():
        led = [x for x in PL_LEDGERS if x[2] == head]
        amounts = split_int(pl_ytd[head], [x[4] for x in led])
        rows += [_post(month, x[0], a, kind == "income") for x, a in zip(led, amounts)]
    for ledger, amt in bs_led.items():
        rows.append(_post(month, ledger, amt, BS_HEADS[_BS_LED_HEAD[ledger]] == "liability"))
    return rows


def _simulate(seed: int, fy_start: int) -> tuple[list[dict], list[dict]]:
    """Simulate 24 consecutive months (prior FY then current FY) with a consistent balance sheet.

    Returns (records, budget_rows). Each record holds integer P&L head amounts and balance-sheet
    ledger balances. Cash is the balancing figure; the working-capital loan flexes to keep cash >= Rs 2 cr.
    """
    rng = np.random.default_rng(seed)

    def n(sd: float) -> float:
        return float(rng.normal(0, sd))

    months = month_ends(fy_start - 1) + month_ends(fy_start)
    FA, TL, WCL, SC = 240_000_000, 110_000_000, 40_000_000, 50_000_000
    rev0, cogs0 = 42_000_000, 42_000_000 * 0.67
    rec, inv, tp = int(52 / 30 * rev0), int(45 / 30 * cogs0), int(40 / 30 * cogs0)
    oca, ocl, oprov, taxprov, cash = int(0.32 * rev0), int(0.28 * rev0), 5_500_000, 0, 30_000_000
    res_total = (FA + inv + rec + oca + cash) - (SC + TL + WCL + tp + ocl + oprov + taxprov)
    res_open = res_total

    records: list[dict] = []
    for t, m in enumerate(months):
        y, i = divmod(t, 12)
        if i == 0:
            res_open = res_total
        s = SEASON[i]
        if y == 0:  # prior year
            rev = 5.37e8 / 12 * s * (1 + n(0.015))
            cogs = rev * (0.665 + n(0.004))
            emp = (4.7e6 if i < 3 else 4.95e6) * (1 + n(0.004))
            rent = 7.5e5
            power = rev * 0.0145 * (1 + n(0.03))
            mkt = rev * 0.024 * (1 + n(0.05))
            prof = 8e5 * (1 + n(0.06))
            trav = rev * 0.008 * (1 + n(0.06))
            rep = rev * 0.010 * (1 + n(0.06))
            oth = rev * 0.020 * (1 + n(0.04))
            oi = 2.5e5 * (1 + n(0.08))
            dso, dio, dpo = 52 + 4 * (i + 1) / 12 + n(0.6), 45 + n(0.8), 40 + n(0.6)
            capex = 1.0e6 + (9.0e6 if i == 8 else 0)
        else:  # current year: weak H1, strong Q3, margin squeeze in Feb-Mar, debtors creeping up
            mult = 0.94 if i < 6 else (1.12 if i < 9 else 0.97)
            rev = 6.10e8 / 12 * s * mult * (1 + n(0.012))
            cogs = rev * ((0.655 if i < 10 else 0.690) + n(0.003))
            emp = (5.48e6 if i < 3 else 5.76e6) * (1 + n(0.004))
            rent = 8.0e5
            power = rev * (0.015 if i < 6 else 0.020) * (1 + n(0.03))
            mkt = rev * 0.025 * (1 + n(0.05))
            prof = 5.5e6 if i == 5 else 8.5e5 * (1 + n(0.05))  # one-off advisory fee in September
            trav = rev * 0.008 * (1 + n(0.06))
            rep = rev * 0.010 * (1 + n(0.06)) + (9e5 if i == 9 else 0)  # plant overhaul in January
            oth = rev * 0.020 * (1 + n(0.04))
            oi = 3.2e5 * (1 + n(0.08))
            dso = 55 + 13 * (i + 1) / 12 + n(0.6)
            dio, dpo = 46 + 3 * (i + 1) / 12 + n(0.8), 40 - 2 * (i + 1) / 12 + n(0.6)
            capex = 1.4e6 + (1.5e7 if i == 6 else 0)
        dep = FA * 0.008
        fin = TL * 0.105 / 12 + WCL * 0.11 / 12 + 2.5e5
        h = {"Revenue from Operations": rev, "Cost of Goods Sold": cogs, "Employee Cost": emp, "Rent": rent,
             "Power & Fuel": power, "Marketing & Selling": mkt, "Professional Fees": prof,
             "Travel & Conveyance": trav, "Repairs & Maintenance": rep, "Other Expenses": oth,
             "Depreciation": dep, "Finance Cost": fin, "Other Income": oi}
        h = {k: int(round(v)) for k, v in h.items()}
        pbt = (h["Revenue from Operations"] - h["Cost of Goods Sold"] - sum(h[x] for x in OPEX_HEADS)
               - h["Depreciation"] - h["Finance Cost"] + h["Other Income"])
        h["Tax Expense"] = int(round(max(pbt, 0) * 0.2517))
        res_total += pbt - h["Tax Expense"]

        rec = int(round(dso / 30 * h["Revenue from Operations"]))
        inv = int(round(dio / 30 * h["Cost of Goods Sold"]))
        tp = int(round(dpo / 30 * h["Cost of Goods Sold"]))
        oca = int(round(0.32 * h["Revenue from Operations"] * (1 + n(0.02))))
        ocl = int(round(0.28 * h["Revenue from Operations"] * (1 + n(0.02))))
        oprov += 120_000
        taxprov += h["Tax Expense"]
        if i in (2, 5, 8, 11):  # advance tax paid in Jun, Sep, Dec, Mar
            taxprov = 0
        FA = FA + int(round(capex)) - h["Depreciation"]
        TL -= 1_500_000
        base_liab = SC + res_total + TL + tp + ocl + oprov + taxprov
        noncash = FA + inv + rec + oca
        cash_pre = base_liab + WCL - noncash
        if cash_pre < 20_000_000:
            WCL += int(math.ceil((20_000_000 - cash_pre) / 1e5) * 1e5)
        elif cash_pre > 60_000_000 and WCL > 0:
            WCL -= min(WCL, int(math.floor((cash_pre - 30_000_000) / 1e5) * 1e5))
        cash = base_liab + WCL - noncash
        ocl_a, oca_a = int(round(ocl * 0.6)), int(round(oca * 0.45))
        bs = {
            "Equity Share Capital": SC, "Reserves & Surplus (Opening Balance)": res_open,
            "Term Loan - Bank": TL, "Working Capital Loan - Bank (CC/OD)": WCL, "Sundry Creditors - Trade": tp,
            "Outstanding Expenses": ocl_a, "GST & Statutory Dues Payable": ocl - ocl_a,
            "Provision for Income Tax": taxprov, "Provision for Gratuity & Leave Encashment": oprov,
            "Fixed Assets - Net Block": FA, "Inventory - Closing Stock": inv, "Sundry Debtors - Trade": rec,
            "Cash in Hand": 200_000, "Bank - Current Account": cash - 200_000,
            "Advances & Deposits": oca_a, "GST Input Credit & Other Receivables": oca - oca_a,
        }
        records.append({"month": m, "y": y, "i": i, "pl": h, "bs": {k: int(v) for k, v in bs.items()}})

    budget_rows: list[dict] = []
    for i, m in enumerate(month_ends(fy_start)):
        B = 6.10e8 / 12 * SEASON[i]
        b = {"Revenue from Operations": B, "Cost of Goods Sold": 0.65 * B,
             "Employee Cost": 5.4e6 if i < 3 else 5.65e6, "Rent": 8.0e5, "Power & Fuel": 0.015 * B,
             "Marketing & Selling": 0.025 * B, "Professional Fees": 1.0e6, "Travel & Conveyance": 0.008 * B,
             "Repairs & Maintenance": 0.010 * B, "Other Expenses": 0.020 * B, "Depreciation": 2.0e6,
             "Finance Cost": 1.2e6, "Other Income": 3.0e5}
        b = {k: int(round(v)) for k, v in b.items()}
        pbt = (b["Revenue from Operations"] - b["Cost of Goods Sold"] - sum(b[x] for x in OPEX_HEADS)
               - b["Depreciation"] - b["Finance Cost"] + b["Other Income"])
        b["Tax Expense"] = int(round(max(pbt, 0) * 0.2517))
        budget_rows += [{"Month": m, "Reporting Head": k, "Budget Amount": float(v)} for k, v in b.items()]
    return records, budget_rows


def generate_dummy_data(seed: int = 42, months_actual: int = 12, fy_start: int = 2025) -> dict[str, pd.DataFrame]:
    """Reproducible dummy dataset: Mapping, Actual_TB, Budget, PriorYear_TB.

    Planted talking points (current year): weak H1 vs strong Q3 revenue; one-off professional fee in
    September; power cost ~33% over budget in H2; plant overhaul repairs in January; gross margin squeeze in
    Feb-Mar; debtor days creeping up from ~55 to ~68 and funded by the working-capital loan.
    """
    months_actual = int(min(max(months_actual, 1), 12))
    records, budget_rows = _simulate(seed, fy_start)

    def build_tb(recs: list[dict]) -> pd.DataFrame:
        rows: list[dict] = []
        ytd = {h: 0 for h in PL_HEADS}
        for r in recs:
            for h in PL_HEADS:
                ytd[h] += r["pl"][h]
            rows += _tb_rows(r["month"], dict(ytd), r["bs"])
        return pd.DataFrame(rows)

    py = [r for r in records if r["y"] == 0]
    cy = [r for r in records if r["y"] == 1][:months_actual]
    mapping_rows = [(l, g, h, "P&L", sc) for l, g, h, sc, _ in PL_LEDGERS] + \
                   [(l, g, h, "BS", sc) for l, g, h, sc in BS_LEDGERS]
    mapping = pd.DataFrame(mapping_rows, columns=["Ledger Name", "Ledger Group", "Reporting Head", "Statement", "Sub-category"])
    return {"Mapping": mapping, "Actual_TB": build_tb(cy), "Budget": pd.DataFrame(budget_rows),
            "PriorYear_TB": build_tb(py)}


# =====================================================================================
# 4. INPUT LOADING AND VALIDATION
# =====================================================================================
class InputError(Exception):
    """Raised for problems with the uploaded workbook that the user can fix."""


SHEET_COLS = {
    "Mapping": ["Ledger Name", "Ledger Group", "Reporting Head", "Statement", "Sub-category"],
    "Actual_TB": ["Month", "Ledger Name", "Debit", "Credit"],
    "Budget": ["Month", "Reporting Head", "Budget Amount"],
    "PriorYear_TB": ["Month", "Ledger Name", "Debit", "Credit"],
}
_MONTH_FORMATS = ("%b-%y", "%b-%Y", "%B-%Y", "%b %Y", "%B %Y", "%Y-%m", "%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y")


def _parse_months(s: pd.Series) -> pd.Series:
    def one(v):
        if isinstance(v, (pd.Timestamp, datetime)):
            return pd.Timestamp(v)
        txt = str(v).strip()
        for f in _MONTH_FORMATS:
            try:
                return pd.Timestamp(datetime.strptime(txt, f))
            except ValueError:
                continue
        return pd.NaT

    out = pd.to_datetime(s.map(one), errors="coerce")
    if out.isna().any():
        raise InputError("Some values in a 'Month' column could not be read as dates. Use real Excel dates "
                         "(e.g. 30-Apr-2025) or text such as Apr-25.")
    return (out + MonthEnd(0)).dt.normalize()


def clean_input(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Normalise types so downstream code can rely on them."""
    out = {k: v.copy() for k, v in data.items()}
    mp = out["Mapping"]
    for c in SHEET_COLS["Mapping"]:
        if c not in mp.columns:
            mp[c] = ""
    for c in SHEET_COLS["Mapping"]:
        mp[c] = mp[c].fillna("").astype(str).str.strip()
    out["Mapping"] = mp[mp["Ledger Name"] != ""].reset_index(drop=True)
    for name in ("Actual_TB", "PriorYear_TB"):
        df = out[name]
        df = df[df["Ledger Name"].notna() & (df["Ledger Name"].astype(str).str.strip() != "")].copy()
        df["Ledger Name"] = df["Ledger Name"].astype(str).str.strip()
        for c in ("Debit", "Credit"):
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
        df["Month"] = _parse_months(df["Month"]) if len(df) else pd.to_datetime(df["Month"])
        out[name] = df.reset_index(drop=True)
    b = out["Budget"].dropna(subset=["Reporting Head"]).copy()
    b["Reporting Head"] = b["Reporting Head"].astype(str).str.strip()
    b["Budget Amount"] = pd.to_numeric(b["Budget Amount"], errors="coerce").fillna(0.0)
    b["Month"] = _parse_months(b["Month"]) if len(b) else pd.to_datetime(b["Month"])
    out["Budget"] = b.reset_index(drop=True)
    return out


def load_input_workbook(src) -> dict[str, pd.DataFrame]:
    """Read and clean the 4-sheet input workbook (file path or uploaded file object)."""
    try:
        sheets = pd.read_excel(src, sheet_name=None)
    except Exception as exc:  # noqa: BLE001 - surface any reader problem to the user
        raise InputError(f"Could not read the Excel file: {exc}") from exc
    lookup = {k.strip().casefold(): k for k in sheets}
    data: dict[str, pd.DataFrame] = {}
    for name, cols in SHEET_COLS.items():
        key = lookup.get(name.casefold())
        if key is None:
            raise InputError(f"Sheet '{name}' is missing. Sheets found: {', '.join(sheets) or 'none'}.")
        df = sheets[key].copy()
        df.columns = [str(c).strip() for c in df.columns]
        col_lookup = {c.casefold(): c for c in df.columns}
        required = ["Ledger Name", "Reporting Head"] if name == "Mapping" else cols
        missing = [c for c in required if c.casefold() not in col_lookup]
        if missing:
            raise InputError(f"Sheet '{name}' is missing column(s): {', '.join(missing)}. Found: {', '.join(df.columns)}.")
        data[name] = df.rename(columns={col_lookup[c.casefold()]: c for c in cols if c.casefold() in col_lookup})
    try:
        return clean_input(data)
    except InputError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise InputError(f"The workbook could not be processed: {exc}") from exc


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)        # blocking
    soft_errors: list[str] = field(default_factory=list)   # blocking unless the user overrides (TB not tallying)
    warnings: list[str] = field(default_factory=list)
    unmapped: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["Source", "Ledger Name"]))
    tb_diffs: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["Source", "Month", "Debit", "Credit", "Difference"]))


def _month_problems(months: list[pd.Timestamp], label: str) -> list[str]:
    ms = sorted(set(months))
    if not ms:
        return []
    if ms[0].month != 4:
        return [f"{label}: first month is {mlabel(ms[0])}. Data must start in April and run consecutively."]
    if len(ms) > 12:
        return [f"{label}: more than 12 months found. Provide one financial year only."]
    if ms != month_ends(fy_start_year(ms[0]), len(ms)):
        return [f"{label}: months are not consecutive from April ({', '.join(mlabel(m) for m in ms)})."]
    return []


def validate_inputs(data: dict[str, pd.DataFrame], tolerance: float = 1.0) -> ValidationReport:
    rep = ValidationReport()
    mp, act, py, bud = data["Mapping"], data["Actual_TB"], data["PriorYear_TB"], data["Budget"]
    all_heads = set(PL_HEADS) | set(BS_HEADS)

    bad = sorted(set(mp["Reporting Head"]) - all_heads)
    if bad:
        rep.errors.append("Mapping uses Reporting Head names the app does not recognise: " + "; ".join(bad) +
                          ". Allowed heads are listed on the Instructions sheet of the template.")
    dup = mp[mp["Ledger Name"].str.casefold().duplicated(keep=False)]["Ledger Name"].unique().tolist()
    if dup:
        rep.warnings.append("Ledgers appear more than once in Mapping (first mapping is used): " + "; ".join(dup[:10]))
    if act.empty:
        rep.errors.append("Actual_TB has no rows.")
    if bud.empty:
        rep.errors.append("Budget has no rows.")
    badb = sorted(set(bud["Reporting Head"]) - set(PL_HEADS))
    if badb:
        rep.errors.append("Budget uses heads that are not P&L reporting heads: " + "; ".join(badb))
    if rep.errors:
        return rep

    rep.errors += _month_problems(list(act["Month"].unique()), "Actual_TB")
    if len({fy_start_year(m) for m in act["Month"].unique()}) > 1:
        rep.errors.append("Actual_TB spans more than one financial year. Provide the current financial year only.")
    if not py.empty:
        rep.errors += _month_problems(list(py["Month"].unique()), "PriorYear_TB")
    else:
        rep.warnings.append("PriorYear_TB is empty: prior-year comparatives will show zero.")

    known = set(mp["Ledger Name"].str.casefold())
    um = []
    for src, df in (("Actual_TB", act), ("PriorYear_TB", py)):
        for led in sorted(set(df["Ledger Name"]) - set(mp["Ledger Name"])):
            if led.casefold() not in known:
                um.append({"Source": src, "Ledger Name": led})
    if um:
        rep.unmapped = pd.DataFrame(um)
        rep.warnings.append(f"{len(um)} ledger(s) are not in the Mapping sheet and will be excluded from the pack.")

    diffs = []
    for src, df in (("Actual_TB", act), ("PriorYear_TB", py)):
        if df.empty:
            continue
        g = df.groupby("Month")[["Debit", "Credit"]].sum()
        g["Difference"] = g["Debit"] - g["Credit"]
        for m, r in g[g["Difference"].abs() > tolerance].iterrows():
            diffs.append({"Source": src, "Month": mlabel(m), "Debit": r["Debit"], "Credit": r["Credit"], "Difference": r["Difference"]})
    if diffs:
        rep.tb_diffs = pd.DataFrame(diffs)
        rep.soft_errors.append(f"Trial balance does not tally (debits differ from credits by more than Rs {tolerance:,.0f}) "
                               f"in {len(diffs)} month(s). Fix the data, or tick the override to proceed.")
    missing_b = [mlabel(m) for m in sorted(act["Month"].unique()) if m not in set(bud["Month"])]
    if missing_b:
        rep.warnings.append("Budget has no rows for: " + ", ".join(missing_b) + " (treated as zero).")
    return rep


# =====================================================================================
# 5. CALCULATION ENGINE (all arithmetic happens here, never in the AI model)
# =====================================================================================
def compute_lines(h: pd.DataFrame) -> pd.DataFrame:
    """Head amounts (rows = periods; income and cost both positive) -> full P&L line table."""
    h = h.reindex(columns=list(PL_HEADS)).fillna(0.0)
    o = pd.DataFrame(index=h.index)
    o["Revenue from Operations"] = h["Revenue from Operations"]
    o["Cost of Goods Sold"] = h["Cost of Goods Sold"]
    o["Gross Profit"] = o["Revenue from Operations"] - o["Cost of Goods Sold"]
    for c in OPEX_HEADS:
        o[c] = h[c]
    o["Total Operating Expenses"] = h[OPEX_HEADS].sum(axis=1)
    o["EBITDA"] = o["Gross Profit"] - o["Total Operating Expenses"]
    o["Depreciation"] = h["Depreciation"]
    o["EBIT"] = o["EBITDA"] - o["Depreciation"]
    o["Finance Cost"] = h["Finance Cost"]
    o["Other Income"] = h["Other Income"]
    o["Profit Before Tax"] = o["EBIT"] - o["Finance Cost"] + o["Other Income"]
    o["Tax Expense"] = h["Tax Expense"]
    o["Profit After Tax"] = o["Profit Before Tax"] - o["Tax Expense"]
    return o[[n for n, _, _ in PL_LINES]]


def head_tables(tb: pd.DataFrame, mapping: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Trial balance -> (P&L YTD by head, balance sheet closing by head), natural sign, rows = month-ends."""
    cols_pl, cols_bs = list(PL_HEADS), list(BS_HEADS)
    if tb.empty:
        idx = pd.DatetimeIndex([])
        return pd.DataFrame(columns=cols_pl, index=idx, dtype=float), pd.DataFrame(columns=cols_bs, index=idx, dtype=float)
    mp = mapping.assign(key=mapping["Ledger Name"].str.casefold()).drop_duplicates("key")[["key", "Reporting Head"]]
    t = tb.assign(key=tb["Ledger Name"].str.casefold()).merge(mp, on="key", how="left").dropna(subset=["Reporting Head"])
    t["net_cr"] = t["Credit"] - t["Debit"]
    g = t.groupby(["Month", "Reporting Head"])["net_cr"].sum().unstack(fill_value=0.0).sort_index()
    pl = pd.DataFrame(index=g.index)
    for h, kind in PL_HEADS.items():
        v = g[h] if h in g else 0.0
        pl[h] = v if kind == "income" else -v
    bs = pd.DataFrame(index=g.index)
    for h, kind in BS_HEADS.items():
        v = g[h] if h in g else 0.0
        bs[h] = v if kind == "liability" else -v
    return pl.astype(float), bs.astype(float)


def monthly_from_ytd(ytd: pd.DataFrame) -> pd.DataFrame:
    """The TB carries cumulative (YTD) P&L balances; monthly activity = this month less last month, per FY."""
    if ytd.empty:
        return ytd
    keys = [fy_start_year(x) for x in ytd.index]
    return ytd.groupby(keys).diff().fillna(ytd)


def budget_heads(bud: pd.DataFrame) -> pd.DataFrame:
    p = bud.pivot_table(index="Month", columns="Reporting Head", values="Budget Amount", aggfunc="sum", fill_value=0.0)
    return p.reindex(columns=list(PL_HEADS), fill_value=0.0).sort_index()


def variance_table(a: pd.Series, b: pd.Series, p: pd.Series, abs_thr: float, pct_thr: float) -> pd.DataFrame:
    """Variances shown as Favourable (+) / Adverse (-) to profit. Material = beyond BOTH thresholds vs budget."""
    df = pd.DataFrame({"Actual": a, "Budget": b, "Prior Year": p})
    sign = pd.Series({n: (1.0 if k == "income" else -1.0) for n, k, _ in PL_LINES})
    df["Var vs Budget"] = (df["Actual"] - df["Budget"]) * sign
    df["Var % Budget"] = df["Var vs Budget"] / df["Budget"].abs().replace(0, np.nan)
    df["Var vs PY"] = (df["Actual"] - df["Prior Year"]) * sign
    df["Var % PY"] = df["Var vs PY"] / df["Prior Year"].abs().replace(0, np.nan)
    big = df["Var vs Budget"].abs() > abs_thr
    df["Material"] = (big & (df["Var % Budget"].abs() > pct_thr / 100.0)) | (big & (df["Budget"] == 0))
    return df


def bs_full(bs: pd.DataFrame, pat_ytd: pd.Series) -> pd.DataFrame:
    """Add current-year profit to reserves and derive totals and working-capital measures."""
    b = bs.copy()
    if b.empty:
        return b
    b["Reserves & Surplus"] = b["Reserves & Surplus"] + pat_ytd.reindex(b.index).fillna(0.0)
    b["Total Equity"] = b["Share Capital"] + b["Reserves & Surplus"]
    b["Total Debt"] = b["Term Loan"] + b["Working Capital Loan"]
    b["Total Equity & Liabilities"] = (b["Total Equity"] + b["Total Debt"] + b["Trade Payables"]
                                       + b["Other Current Liabilities"] + b["Provisions"])
    b["Total Assets"] = b[["Fixed Assets (Net)", "Inventory", "Trade Receivables", "Cash & Bank", "Other Current Assets"]].sum(axis=1)
    b["Difference"] = b["Total Assets"] - b["Total Equity & Liabilities"]
    b["Current Assets"] = b[["Inventory", "Trade Receivables", "Cash & Bank", "Other Current Assets"]].sum(axis=1)
    b["Current Liabilities"] = b[["Working Capital Loan", "Trade Payables", "Other Current Liabilities", "Provisions"]].sum(axis=1)
    b["Net Working Capital"] = (b[["Inventory", "Trade Receivables", "Other Current Assets"]].sum(axis=1)
                                - b[["Trade Payables", "Other Current Liabilities", "Provisions"]].sum(axis=1))
    b["Net Debt"] = b["Total Debt"] - b["Cash & Bank"]
    return b


# name, unit type, formula text, better direction
RATIO_META: list[tuple[str, str, str, str]] = [
    ("Gross Margin %", "pct", "Gross Profit ÷ Revenue (month)", "higher"),
    ("EBITDA Margin %", "pct", "EBITDA ÷ Revenue (month)", "higher"),
    ("PAT Margin %", "pct", "Profit After Tax ÷ Revenue (month)", "higher"),
    ("YTD EBITDA Margin %", "pct", "YTD EBITDA ÷ YTD Revenue", "higher"),
    ("Current Ratio", "x", "Current assets ÷ current liabilities (WC loan, payables, other liabilities, provisions)", "higher"),
    ("Debtor Days", "days", "Trade receivables ÷ revenue of last 3 months × days in those months", "lower"),
    ("Inventory Days", "days", "Inventory ÷ COGS of last 3 months × days in those months", "lower"),
    ("Creditor Days", "days", "Trade payables ÷ COGS of last 3 months × days in those months (higher = longer supplier credit)", "higher"),
    ("Net Debt", "amt", "Term loan + working-capital loan − cash & bank", "lower"),
    ("Debt / Equity", "x", "(Term loan + working-capital loan) ÷ total equity", "lower"),
    ("Interest Cover (YTD)", "x", "YTD EBIT ÷ YTD finance cost", "higher"),
]


def _div(a: pd.Series, b: pd.Series) -> pd.Series:
    return a / b.replace(0, np.nan)


def ratio_frame(lines: pd.DataFrame, bs: pd.DataFrame) -> pd.DataFrame:
    """Ratios for every month of a continuous monthly series (prior year followed by current year)."""
    lines = lines.sort_index()
    bs = bs.reindex(lines.index)
    rev, cogs = lines["Revenue from Operations"], lines["Cost of Goods Sold"]
    n3 = rev.rolling(3, min_periods=1).count()
    r3, c3 = rev.rolling(3, min_periods=1).sum(), cogs.rolling(3, min_periods=1).sum()
    days = 30.4 * n3
    ytd = lines.groupby([fy_start_year(x) for x in lines.index]).cumsum()
    o = pd.DataFrame(index=lines.index)
    o["Gross Margin %"] = _div(lines["Gross Profit"], rev)
    o["EBITDA Margin %"] = _div(lines["EBITDA"], rev)
    o["PAT Margin %"] = _div(lines["Profit After Tax"], rev)
    o["YTD EBITDA Margin %"] = _div(ytd["EBITDA"], ytd["Revenue from Operations"])
    o["Current Ratio"] = _div(bs["Current Assets"], bs["Current Liabilities"])
    o["Debtor Days"] = _div(bs["Trade Receivables"], r3) * days
    o["Inventory Days"] = _div(bs["Inventory"], c3) * days
    o["Creditor Days"] = _div(bs["Trade Payables"], c3) * days
    o["Net Debt"] = bs["Net Debt"]
    o["Debt / Equity"] = _div(bs["Total Debt"], bs["Total Equity"])
    o["Interest Cover (YTD)"] = _div(ytd["EBIT"], ytd["Finance Cost"])
    return o


@dataclass
class Settings:
    company: str = "Demo Company Pvt Ltd"
    cur: Optional[pd.Timestamp] = None
    unit: str = "Lakhs"
    pct_thr: float = 10.0
    abs_thr_lakhs: float = 5.0


@dataclass
class MISModel:
    company: str
    unit: str
    scale: float
    cur: pd.Timestamp
    fy: str
    months: list
    pct_thr: float
    abs_thr: float            # in rupees
    has_py: bool
    act: pd.DataFrame         # monthly lines (rupees)
    bud: pd.DataFrame
    py: pd.DataFrame
    pl_month: pd.DataFrame
    pl_ytd: pd.DataFrame
    bs_cur: pd.Series
    bs_py_end: Optional[pd.Series]
    py_end_label: str
    bs_act: pd.DataFrame
    ratios_all: pd.DataFrame
    ratio_rows: list
    trend: pd.DataFrame
    variances: pd.DataFrame
    mapping: pd.DataFrame
    checks: dict


def build_model(data: dict[str, pd.DataFrame], st: Settings) -> MISModel:
    mp = data["Mapping"]
    pl_a_ytd, bs_a = head_tables(data["Actual_TB"], mp)
    pl_p_ytd, bs_p = head_tables(data["PriorYear_TB"], mp)
    has_py = not pl_p_ytd.empty
    all_months = list(pl_a_ytd.index)
    if not all_months:
        raise InputError("No actual data to report on.")
    cur = pd.Timestamp(st.cur) if st.cur is not None else all_months[-1]
    if cur not in all_months:
        raise InputError(f"Reporting month {mlabel(cur)} is not in the actual data.")
    months = [m for m in all_months if m <= cur]

    act_all = compute_lines(monthly_from_ytd(pl_a_ytd))
    py_all = compute_lines(monthly_from_ytd(pl_p_ytd)) if has_py else compute_lines(pd.DataFrame(columns=list(PL_HEADS), index=pd.DatetimeIndex([]), dtype=float))
    bud_all = compute_lines(budget_heads(data["Budget"]))

    act = act_all.loc[months]
    bud = bud_all.reindex(months).fillna(0.0)
    py_idx = py_all.copy()
    py_idx.index = [fy_index(m) for m in py_idx.index]
    py = py_idx.reindex([fy_index(m) for m in months]).fillna(0.0)
    py.index = months

    abs_thr = st.abs_thr_lakhs * 1e5
    pl_month = variance_table(act.loc[cur], bud.loc[cur], py.loc[cur], abs_thr, st.pct_thr)
    pl_ytd = variance_table(act.sum(), bud.sum(), py.sum(), abs_thr, st.pct_thr)

    bs_act = bs_full(bs_a.loc[months], ytd_by_fy(act["Profit After Tax"]))
    bs_py = bs_full(bs_p, ytd_by_fy(py_all["Profit After Tax"])) if has_py else bs_act.iloc[0:0]
    bs_cur = bs_act.loc[cur]
    bs_py_end = bs_py.iloc[-1] if has_py else None
    py_end_label = mlabel(bs_py.index[-1]) if has_py else "n/a"

    lines_all = pd.concat([py_all, act]).sort_index() if has_py else act
    bs_all = pd.concat([bs_py, bs_act]).sort_index() if has_py else bs_act
    ratios_all = ratio_frame(lines_all, bs_all)

    prev_pos = ratios_all.index.get_loc(cur) - 1
    prev_m = ratios_all.index[prev_pos] if prev_pos >= 0 else None
    py_m = same_month_prior_year(cur)
    ratio_rows = []
    for name, unit_t, formula, better in RATIO_META:
        cv = ratios_all.at[cur, name]
        pv = ratios_all.at[prev_m, name] if prev_m is not None else np.nan
        yv = ratios_all.at[py_m, name] if py_m in ratios_all.index else np.nan
        ratio_rows.append({"name": name, "unit": unit_t, "formula": formula, "better": better,
                           "current": cv, "prior_month": pv, "prior_year_month": yv,
                           "arrow": _arrow(cv, pv), "assessment": _assess(cv, pv, better)})

    r = ratios_all.loc[months]
    trend = pd.DataFrame(index=months)
    trend["Revenue - Actual"], trend["Revenue - Budget"], trend["Revenue - Prior Year"] = (
        act["Revenue from Operations"], bud["Revenue from Operations"], py["Revenue from Operations"])
    trend["EBITDA - Actual"], trend["EBITDA - Budget"] = act["EBITDA"], bud["EBITDA"]
    trend["Gross Margin %"], trend["EBITDA Margin %"], trend["PAT Margin %"] = r["Gross Margin %"], r["EBITDA Margin %"], r["PAT Margin %"]
    trend["Cash & Bank"], trend["Net Debt"] = bs_act["Cash & Bank"], bs_act["Net Debt"]
    trend["Debtor Days"], trend["Inventory Days"], trend["Creditor Days"] = r["Debtor Days"], r["Inventory Days"], r["Creditor Days"]

    variances = _material_items(act, bud, pl_month, pl_ytd, cur, months)
    checks = {
        "tb_max_diff": float(max(
            [abs((g["Debit"] - g["Credit"])).max() for g in
             (data["Actual_TB"].groupby("Month")[["Debit", "Credit"]].sum(),
              data["PriorYear_TB"].groupby("Month")[["Debit", "Credit"]].sum() if has_py else pd.DataFrame({"Debit": [0.0], "Credit": [0.0]})) ])),
        "bs_max_diff": float(bs_act["Difference"].abs().max()),
    }
    return MISModel(company=st.company, unit=st.unit, scale=UNIT_SCALE[st.unit], cur=cur, fy=fy_label(fy_start_year(cur)),
                    months=months, pct_thr=st.pct_thr, abs_thr=abs_thr, has_py=has_py, act=act, bud=bud, py=py,
                    pl_month=pl_month, pl_ytd=pl_ytd, bs_cur=bs_cur, bs_py_end=bs_py_end, py_end_label=py_end_label,
                    bs_act=bs_act, ratios_all=ratios_all, ratio_rows=ratio_rows, trend=trend, variances=variances,
                    mapping=mp, checks=checks)


def _arrow(cur: float, prev: float) -> str:
    if pd.isna(cur) or pd.isna(prev):
        return "–"
    if abs(cur - prev) <= 0.005 * max(abs(prev), 1e-9):
        return "►"
    return "▲" if cur > prev else "▼"


def _assess(cur: float, prev: float, better: str) -> str:
    a = _arrow(cur, prev)
    if a in ("–", "►"):
        return "Stable" if a == "►" else "n/a"
    up = a == "▲"
    return "Improving" if (up and better == "higher") or (not up and better == "lower") else "Worsening"


def _material_items(act, bud, pl_month, pl_ytd, cur, months) -> pd.DataFrame:
    """Material variances (both periods) with data-based driver hints for the commentary."""
    rows = []
    sign = {n: (1.0 if k == "income" else -1.0) for n, k, _ in PL_LINES}
    for period, tbl, prefix in (("Month", pl_month, "M"), ("YTD", pl_ytd, "Y")):
        t = tbl[tbl["Material"]].copy()
        t["abs"] = t["Var vs Budget"].abs()
        t = t.sort_values("abs", ascending=False).head(MAX_MATERIAL_PER_PERIOD)
        for k, (line, r) in enumerate(t.iterrows(), start=1):
            mv = (act[line] - bud[line]) * sign[line]
            if period == "YTD":
                big = mv.abs().idxmax()
                hint = {"largest_variance_month": mlabel(big), "largest_month_variance": float(mv[big]),
                        "months_adverse": int((mv < 0).sum()), "months_favourable": int((mv > 0).sum()),
                        "months_in_ytd": int(len(mv))}
            else:
                pos = list(months).index(cur) - 1
                hint = {"prior_month_variance_vs_budget": float(mv.iloc[pos])} if pos >= 0 else {}
            rows.append({"id": f"{prefix}{k}", "period": period, "line": line, "actual": r["Actual"], "budget": r["Budget"],
                         "prior_year": r["Prior Year"], "var": r["Var vs Budget"], "var_pct": r["Var % Budget"],
                         "var_py": r["Var vs PY"], "var_py_pct": r["Var % PY"], "favourable": bool(r["Var vs Budget"] > 0),
                         "is_total": LINE_IS_TOTAL[line], "hint": hint})
    return pd.DataFrame(rows)


# =====================================================================================
# 6. COMMENTARY LAYER (AI explains; Python has already calculated)
# =====================================================================================
PROVIDERS: dict[str, dict] = {
    "Claude (Anthropic)": {"id": "anthropic", "default_model": "claude-sonnet-5-5", "key_hint": "sk-ant-..."},
    "OpenAI": {"id": "openai", "default_model": "gpt-4o", "key_hint": "sk-..."},
    "Gemini (Google)": {"id": "gemini", "default_model": "gemini-2.5-flash", "key_hint": "AIza..."},
    "None (rule-based template)": {"id": "none", "default_model": "", "key_hint": ""},
}

# Offline suggestions are not a guarantee of account access. Refresh to list models from your key.
MODEL_CHOICES = {
    "anthropic": ["claude-sonnet-5-5", "claude-sonnet-4-5", "claude-haiku-4-5", "claude-opus-4-6"],
    "openai": ["gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini", "gpt-5", "gpt-5-mini"],
    "gemini": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite"],
}

def list_provider_models(pid: str, key: str) -> list[str]:
    """Get account-visible model IDs, filtering out obvious non-text models."""
    if not key.strip():
        raise ValueError("Enter your API key first.")
    if pid == "anthropic":
        import anthropic
        client = anthropic.Anthropic(api_key=key, timeout=20.0)
        ids = [x.id for x in client.models.list(limit=100)]
    elif pid == "openai":
        from openai import OpenAI
        client = OpenAI(api_key=key, timeout=20.0)
        ids = [x.id for x in client.models.list()]
        ids = [x for x in ids if re.match(r"^(gpt-|o[1-9])", x) and not any(z in x.lower() for z in ("audio", "realtime", "transcribe", "tts", "image", "search", "embedding", "moderation"))]
    elif pid == "gemini":
        from google import genai
        client = genai.Client(api_key=key)
        ids = [x.name.removeprefix("models/") for x in client.models.list() if x.name and "generateContent" in (x.supported_actions or []) and not any(z in x.name.lower() for z in ("image", "tts", "audio", "embedding", "live"))]
    else:
        return []
    return sorted(set(ids))


class CommentaryError(Exception):
    """AI call or parsing failed; the caller falls back to template commentary."""


SYSTEM_PROMPT = """You are a finance business partner writing management commentary for the Board of Directors of an Indian company, on behalf of a Chartered Accountant.

RULES
1. Use ONLY the figures in the JSON data supplied. Never calculate, estimate, re-round, convert units (for example lakhs to crores) or introduce any number that is not in the data. Quote figures exactly as given: same value, same decimals, same unit.
2. Sign convention: a positive variance is favourable to profit, a negative variance is adverse.
3. Mention a probable driver only if the data supports it (driver_hint, monthly trends, related ratios). Otherwise write exactly: "Management input required on the driver."
4. Be objective, concise and plain. No speculation, no blame, no assumptions about facts that are not in the data.
5. Return ONLY valid JSON in the requested schema. No markdown, no code fences, no preamble."""

USER_PROMPT = """Prepare the board commentary for the verified data below.

Return JSON with exactly this schema:
{{
  "executive_highlights": ["5 to 7 bullets, each at most 45 words"],
  "positive_points": ["2 to 4 bullets"],
  "line_commentary": [{{"id": "echo the id from material_variances", "line_item": "...", "period": "Month or YTD", "comment": "1 to 3 sentences"}}],
  "watch_list": [{{"item": "...", "why_it_matters": "...", "suggested_action": "..."}}]
}}
Include one line_commentary entry for EVERY item in material_variances. Provide 3 to 6 watch_list items.

DATA (amounts in {units}; percentages are in percent units):
{data}"""


def build_payload(m: MISModel) -> dict:
    """Only computed figures go to the AI. No ledger-level data, no identifiers beyond the company name."""
    sc = m.scale
    r2 = lambda x: None if pd.isna(x) else round(float(x) / sc, 2)  # noqa: E731
    pc = lambda x: None if pd.isna(x) else round(float(x) * 100, 1)  # noqa: E731
    pl = {}
    for key, tbl in (("month", m.pl_month), ("ytd", m.pl_ytd)):
        pl[key] = {line: {"actual": r2(r["Actual"]), "budget": r2(r["Budget"]), "prior_year": r2(r["Prior Year"]),
                          "variance_vs_budget": r2(r["Var vs Budget"]), "variance_pct_vs_budget": pc(r["Var % Budget"]),
                          "variance_vs_prior_year_pct": pc(r["Var % PY"])} for line, r in tbl.iterrows()}
    mv = []
    for _, r in m.variances.iterrows():
        hint = {}
        for k, v in r["hint"].items():
            hint[k] = r2(v) if k.endswith("variance") or k.endswith("vs_budget") else v
        mv.append({"id": r["id"], "period": r["period"], "line_item": r["line"], "actual": r2(r["actual"]),
                   "budget": r2(r["budget"]), "prior_year": r2(r["prior_year"]), "variance_vs_budget": r2(r["var"]),
                   "variance_pct_vs_budget": pc(r["var_pct"]), "variance_vs_prior_year_pct": pc(r["var_py_pct"]),
                   "favourable": r["favourable"], "driver_hint": hint})
    ratios = []
    for r in m.ratio_rows:
        f = {"pct": lambda x: pc(x), "x": lambda x: None if pd.isna(x) else round(float(x), 2),
             "days": lambda x: None if pd.isna(x) else round(float(x), 1), "amt": r2}[r["unit"]]
        ratios.append({"name": r["name"], "unit": {"pct": "%", "x": "times", "days": "days", "amt": UNIT_LABEL[m.unit]}[r["unit"]],
                       "current": f(r["current"]), "prior_month": f(r["prior_month"]),
                       "same_month_prior_year": f(r["prior_year_month"]), "better_when": r["better"]})
    bs_items = ["Cash & Bank", "Trade Receivables", "Inventory", "Trade Payables", "Term Loan", "Working Capital Loan",
                "Net Working Capital", "Net Debt"]
    bs = {k: {"current": r2(m.bs_cur[k]), "prior_year_end": r2(m.bs_py_end[k]) if m.bs_py_end is not None else None} for k in bs_items}
    t = m.trend
    trend = {"months": [mlabel(x) for x in t.index],
             "revenue_actual": [r2(v) for v in t["Revenue - Actual"]], "revenue_budget": [r2(v) for v in t["Revenue - Budget"]],
             "ebitda_actual": [r2(v) for v in t["EBITDA - Actual"]], "ebitda_budget": [r2(v) for v in t["EBITDA - Budget"]],
             "gross_margin_pct": [pc(v) for v in t["Gross Margin %"]],
             "debtor_days": [None if pd.isna(v) else round(float(v), 1) for v in t["Debtor Days"]],
             "cash_and_bank": [r2(v) for v in t["Cash & Bank"]]}
    return {"company": m.company, "reporting_month": mlabel(m.cur), "financial_year": m.fy, "currency_units": UNIT_LABEL[m.unit],
            "unit_word": UNIT_WORD[m.unit], "materiality": {"variance_pct_threshold": m.pct_thr,
                                                           "variance_amount_threshold": round(m.abs_thr / sc, 2)},
            "profit_and_loss": pl, "material_variances": mv, "ratios": ratios, "balance_sheet": bs, "monthly_trend": trend}


# ---------------------------------------------------------------- provider adapters
def _clean_error(exc: Exception, key: str) -> str:
    msg = f"{type(exc).__name__}: {exc}"
    if key:
        msg = msg.replace(key, "***")
    low = msg.lower()
    if any(s in low for s in ("401", "authentication", "invalid x-api-key", "api key not valid", "incorrect api key", "permission")):
        return "Authentication failed. Check that the API key is correct and active for this provider."
    return msg[:300]


def _call_anthropic(model: str, key: str, system: str, user: str, max_tokens: int = 4096) -> str:
    import anthropic
    client = anthropic.Anthropic(api_key=key, timeout=120.0)
    kw = dict(model=model, max_tokens=max_tokens, system=system, messages=[{"role": "user", "content": user}])
    try:
        resp = client.messages.create(temperature=0.2, **kw)
    except Exception as exc:  # some models reject a temperature setting: retry once without it
        if "temperature" in str(exc).lower():
            resp = client.messages.create(**kw)
        else:
            raise
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _call_openai(model: str, key: str, system: str, user: str, max_tokens: int = 4096) -> str:
    from openai import OpenAI
    client = OpenAI(api_key=key, timeout=120.0)
    kw = dict(model=model, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
              response_format={"type": "json_object"})
    try:
        resp = client.chat.completions.create(temperature=0.2, **kw)
    except Exception as exc:
        if "temperature" in str(exc).lower():
            resp = client.chat.completions.create(**kw)
        else:
            raise
    return resp.choices[0].message.content or ""


def _call_gemini(model: str, key: str, system: str, user: str, max_tokens: int = 4096) -> str:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=key)
    cfg = types.GenerateContentConfig(system_instruction=system, temperature=0.2, response_mime_type="application/json")
    return client.models.generate_content(model=model, contents=user, config=cfg).text or ""


_ADAPTERS = {"anthropic": _call_anthropic, "openai": _call_openai, "gemini": _call_gemini}


def ping_provider(provider_id: str, model: str, key: str) -> str:
    """Tiny round trip used by the 'Test connection' button. Returns a short status message or raises CommentaryError."""
    if provider_id not in _ADAPTERS:
        return "No API needed for rule-based commentary."
    try:
        _ADAPTERS[provider_id](model, key, "Return a JSON object with the single key status and value OK.", "ping", max_tokens=16)
        return "Connection OK."
    except Exception as exc:  # noqa: BLE001
        logger.error("AI connection test failed: %s", type(exc).__name__)
        raise CommentaryError(_clean_error(exc, key)) from exc


def parse_json_reply(text: str) -> dict:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("No JSON object found in the reply.")
    return json.loads(t[a:b + 1])


def normalize_commentary(obj: dict) -> dict:
    def strs(x) -> list[str]:
        return [str(i).strip() for i in x if str(i).strip()] if isinstance(x, list) else []
    lc = []
    for i in obj.get("line_commentary", []) if isinstance(obj.get("line_commentary"), list) else []:
        if isinstance(i, dict) and i.get("comment"):
            lc.append({"id": str(i.get("id", "")), "line_item": str(i.get("line_item", "")),
                       "period": str(i.get("period", "")), "comment": str(i["comment"]).strip()})
    wl = []
    for i in obj.get("watch_list", []) if isinstance(obj.get("watch_list"), list) else []:
        if isinstance(i, dict) and i.get("item"):
            wl.append({k: str(i.get(k, "")).strip() for k in ("item", "why_it_matters", "suggested_action")})
    return {"executive_highlights": strs(obj.get("executive_highlights")), "positive_points": strs(obj.get("positive_points")),
            "line_commentary": lc, "watch_list": wl}


# ---------------------------------------------------------------- rule-based template commentary
def template_commentary(p: dict) -> dict:
    """Deterministic commentary built only from payload figures (works with no API)."""
    u = p["unit_word"]
    money = lambda x: (f"₹{x:,.2f} {u}" if u else f"₹{x:,.2f}").strip()  # noqa: E731
    pct = lambda x: f"{abs(x):.1f}%"  # noqa: E731
    mo, yt = p["profit_and_loss"]["month"], p["profit_and_loss"]["ytd"]
    ratio = {r["name"]: r for r in p["ratios"]}
    month = p["reporting_month"]

    def vs_budget(d: dict) -> str:
        if d["variance_pct_vs_budget"] is None:
            return ""
        return f"{pct(d['variance_pct_vs_budget'])} {'above' if d['variance_vs_budget'] > 0 else 'below'} budget"

    def vs_py(d: dict) -> str:
        v = d["variance_vs_prior_year_pct"]
        return "" if v is None else f"{pct(v)} {'above' if v > 0 else 'below'} the prior year"

    hl: list[str] = []
    r_m, r_y = mo["Revenue from Operations"], yt["Revenue from Operations"]
    hl.append(f"Revenue for {month} was {money(r_m['actual'])}, {vs_budget(r_m)} and {vs_py(r_m)}. "
              f"YTD revenue is {money(r_y['actual'])} against a budget of {money(r_y['budget'])} ({vs_budget(r_y)}).")
    e_y = yt["EBITDA"]
    hl.append(f"YTD EBITDA is {money(e_y['actual'])} against a budget of {money(e_y['budget'])}, {vs_budget(e_y)}. "
              f"YTD EBITDA margin is {ratio['YTD EBITDA Margin %']['current']:.1f}%.")
    pa_y, pa_m = yt["Profit After Tax"], mo["Profit After Tax"]
    hl.append(f"YTD profit after tax is {money(pa_y['actual'])} against a budget of {money(pa_y['budget'])}, {vs_budget(pa_y)}. "
              f"For {month} alone, profit after tax was {money(pa_m['actual'])}.")
    ytd_items = [v for v in p["material_variances"] if v["period"] == "YTD" and v["id"].startswith("Y")]
    plain = {n for n, _, t in PL_LINES if not t and n != "Tax Expense"}  # tax simply follows profit
    lines_only = [v for v in ytd_items if v["line_item"] in plain]
    adverse = sorted([v for v in lines_only if not v["favourable"]], key=lambda v: v["variance_vs_budget"])
    favour = sorted([v for v in lines_only if v["favourable"]], key=lambda v: -v["variance_vs_budget"])
    if adverse:
        v = adverse[0]
        hl.append(f"The largest adverse YTD line variance is {v['line_item']}: {money(abs(v['variance_vs_budget']))} "
                  f"({pct(v['variance_pct_vs_budget'])}) against budget. Management input required on the driver.")
    dd = ratio["Debtor Days"]
    if dd["current"] is not None and dd["same_month_prior_year"] is not None:
        hl.append(f"Debtor days are {dd['current']:.1f}, against {dd['prior_month']:.1f} last month and "
                  f"{dd['same_month_prior_year']:.1f} in the same month last year.")
    bs = p["balance_sheet"]
    if bs["Cash & Bank"]["prior_year_end"] is not None:
        hl.append(f"Cash and bank closed at {money(bs['Cash & Bank']['current'])} against {money(bs['Cash & Bank']['prior_year_end'])} "
                  f"at the prior year-end. Net debt is {money(bs['Net Debt']['current'])}.")
    else:
        hl.append(f"Cash and bank closed at {money(bs['Cash & Bank']['current'])}. Net debt is {money(bs['Net Debt']['current'])}.")
    hl = hl[:7]

    pos: list[str] = []
    if r_y["variance_vs_prior_year_pct"] is not None and r_y["variance_vs_prior_year_pct"] > 0:
        pos.append(f"YTD revenue is {pct(r_y['variance_vs_prior_year_pct'])} above the prior year.")
    for v in favour[:2]:
        pos.append(f"{v['line_item']} is favourable to budget by {money(v['variance_vs_budget'])} ({pct(v['variance_pct_vs_budget'])}) YTD.")
    best = [v for v in p["material_variances"] if v["period"] == "Month" and v["favourable"] and v["line_item"] in plain]
    for v in best[:1]:
        pos.append(f"{v['line_item']} was favourable to budget by {money(v['variance_vs_budget'])} in {month}.")
    ic = ratio["Interest Cover (YTD)"]["current"]
    if ic is not None and ic >= 3:
        pos.append(f"Interest cover for the year to date is {ic:.2f} times.")
    if not pos:
        pos.append("No material favourable variances were flagged against budget in this period.")

    lc = []
    for v in p["material_variances"]:
        side = "favourable" if v["favourable"] else "adverse"
        txt = (f"{v['line_item']} is {money(abs(v['variance_vs_budget']))} ({pct(v['variance_pct_vs_budget'])}) {side} to budget: "
               f"actual {money(v['actual'])} against budget {money(v['budget'])}.")
        h = v["driver_hint"]
        if v["period"] == "YTD" and h:
            txt += (f" The largest single-month variance arose in {h['largest_variance_month']} ({money(abs(h['largest_month_variance']))}); "
                    f"the variance was adverse in {h['months_adverse']} of {h['months_in_ytd']} months.")
        elif v["period"] == "Month" and h.get("prior_month_variance_vs_budget") is not None:
            pv = h["prior_month_variance_vs_budget"]
            txt += f" In the previous month the variance was {money(abs(pv))} {'favourable' if pv > 0 else 'adverse'}."
        txt += " Management input required on the driver."
        lc.append({"id": v["id"], "line_item": v["line_item"], "period": v["period"], "comment": txt})

    wl = []
    gm = ratio["Gross Margin %"]
    if gm["current"] is not None and gm["same_month_prior_year"] is not None and gm["current"] < gm["same_month_prior_year"]:
        wl.append({"item": "Gross margin below prior year",
                   "why_it_matters": f"Gross margin is {gm['current']:.1f}% against {gm['same_month_prior_year']:.1f}% in the same month last year.",
                   "suggested_action": "Review input costs, pricing and product mix; confirm whether the pressure is temporary."})
    if dd["current"] is not None and dd["same_month_prior_year"] is not None and dd["current"] > dd["same_month_prior_year"]:
        wl.append({"item": "Rising debtor days",
                   "why_it_matters": f"Debtor days are {dd['current']:.1f} against {dd['same_month_prior_year']:.1f} a year ago, which absorbs cash.",
                   "suggested_action": "Review the ageing of receivables, tighten collections on overdue accounts and revisit credit terms."})
    wcl = bs["Working Capital Loan"]
    if wcl["prior_year_end"] is not None and wcl["current"] > wcl["prior_year_end"]:
        wl.append({"item": "Higher working-capital borrowing",
                   "why_it_matters": f"The working-capital loan is {money(wcl['current'])} against {money(wcl['prior_year_end'])} at the prior year-end.",
                   "suggested_action": "Link the borrowing trend to receivable and inventory build-up and review the funding plan."})
    for v in adverse[:3]:
        wl.append({"item": f"{v['line_item']} over budget (YTD)",
                   "why_it_matters": f"Adverse variance of {money(abs(v['variance_vs_budget']))} ({pct(v['variance_pct_vs_budget'])}) against budget.",
                   "suggested_action": "Obtain the budget owner's explanation and confirm whether the item is one-off or recurring."})
    if ic is not None and ic < 2.5:
        wl.append({"item": "Thin interest cover",
                   "why_it_matters": f"YTD interest cover is {ic:.2f} times.",
                   "suggested_action": "Monitor covenant headroom and the trend in finance cost."})
    return {"executive_highlights": hl, "positive_points": pos[:4], "line_commentary": lc, "watch_list": wl[:6]}


# ---------------------------------------------------------------- verification of quoted figures
_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers_in(obj: Any, out: list[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        if not (isinstance(obj, float) and math.isnan(obj)):
            out.append(abs(float(obj)))
    elif isinstance(obj, dict):
        for v in obj.values():
            _numbers_in(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _numbers_in(v, out)


def unverified_figures(text: str, allowed: np.ndarray) -> list[str]:
    """Figures quoted in `text` that do not match any figure supplied to the AI (within rounding)."""
    bad = []
    for mt in _NUM_RE.finditer(text):
        raw = mt.group().rstrip(",")
        s = raw.replace(",", "")
        try:
            val = float(s)
        except ValueError:
            continue
        dec = len(s.split(".")[1]) if "." in s else 0
        is_pct = text[mt.end():mt.end() + 1] == "%"
        if dec == 0 and 1900 <= val <= 2100:
            continue  # a year
        if dec == 0 and val < 100 and not is_pct:
            continue  # small counts such as "3 of 12 months", "Q3", day counts
        if allowed.size and np.any(np.abs(allowed - val) <= 0.5 * 10 ** (-dec) + 1e-9):
            continue
        bad.append(raw)
    return bad


def verify_commentary(c: dict, payload: dict) -> tuple[dict, list[dict]]:
    """Flag any number in the commentary that is not in the supplied data. Returns (annotated commentary, issues)."""
    nums: list[float] = []
    _numbers_in(payload, nums)
    allowed = np.array(sorted(set(nums)))
    issues: list[dict] = []

    def check(text: str, where: str) -> str:
        bad = unverified_figures(text, allowed)
        if bad:
            issues.append({"where": where, "figures": bad})
            return text + f"  ⚠ [unverified figure: {', '.join(bad)}]"
        return text

    out = {"executive_highlights": [check(t, "Executive highlight") for t in c["executive_highlights"]],
           "positive_points": [check(t, "Positive point") for t in c["positive_points"]],
           "line_commentary": [dict(i, comment=check(i["comment"], f"{i['line_item']} ({i['period']})")) for i in c["line_commentary"]],
           "watch_list": [dict(i, why_it_matters=check(i["why_it_matters"], f"Watch-list: {i['item']}"),
                               suggested_action=check(i["suggested_action"], f"Watch-list: {i['item']}")) for i in c["watch_list"]]}
    return out, issues


def generate_commentary(provider_label: str, model_name: str, api_key: str, payload: dict) -> tuple[dict, dict]:
    """Return (commentary, meta). Never raises: any AI failure falls back to the rule-based template."""
    prov = PROVIDERS[provider_label]
    meta = {"provider": provider_label, "model": model_name if prov["id"] != "none" else "", "fallback_reason": None,
            "source": "Rule-based template" if prov["id"] == "none" else f"{provider_label} ({model_name})", "issues": []}
    commentary = None
    if prov["id"] != "none":
        if not api_key.strip():
            meta["fallback_reason"] = "No API key was entered."
        else:
            user = USER_PROMPT.format(units=payload["currency_units"], data=json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
            last_err = ""
            for attempt in range(2):
                try:
                    prompt = user if attempt == 0 else user + "\n\nYour previous reply was not valid JSON in the required schema. Reply again with ONLY the JSON object."
                    raw = _ADAPTERS[prov["id"]](model_name, api_key, SYSTEM_PROMPT, prompt)
                    commentary = normalize_commentary(parse_json_reply(raw))
                    if not commentary["executive_highlights"]:
                        raise ValueError("The reply had no executive highlights.")
                    break
                except (ValueError, KeyError, json.JSONDecodeError) as exc:
                    last_err = f"The AI reply could not be parsed ({type(exc).__name__})."
                    logger.warning("AI reply parse failure on attempt %d", attempt + 1)
                except Exception as exc:  # noqa: BLE001 - network, auth, quota, model name...
                    last_err = _clean_error(exc, api_key)
                    logger.error("AI call failed: %s", type(exc).__name__)
                    break
            if commentary is None:
                meta["fallback_reason"] = last_err or "The AI call failed."
    if commentary is None:
        commentary = template_commentary(payload)
        meta["source"] = "Rule-based template" + (" (fallback)" if meta["fallback_reason"] else "")
    commentary, meta["issues"] = verify_commentary(commentary, payload)
    return commentary, meta


# =====================================================================================
# 7. EXCEL OUTPUT (xlsxwriter: native, editable charts)
# =====================================================================================
import xlsxwriter  # noqa: E402
from xlsxwriter.utility import xl_rowcol_to_cell  # noqa: E402

NAVY, BLUE, LIGHT, GREY, AMBER = "#102C46", "#007F83", "#E4F1F2", "#F3F7FA", "#FFF0D4"
GREEN_T, RED_T, ORANGE = "#16745D", "#B24140", "#C58B3A"
PCT_FMT = '0.0%;(0.0%);"-"'


def _numfmt(unit: str) -> str:
    return '#,##0;(#,##0);"-"' if unit == "Rupees" else '#,##0.00;(#,##0.00);"-"'


class _Formats:
    """Format cache so identical formats are created once."""

    def __init__(self, wb):
        self.wb, self._c = wb, {}

    def __call__(self, **kw):
        base = {"font_name": "Aptos", "font_size": 10, "valign": "vcenter", "font_color": "#243B53"}
        base.update(kw)
        key = json.dumps(base, sort_keys=True)
        if key not in self._c:
            self._c[key] = self.wb.add_format(base)
        return self._c[key]


def _setup(ws, landscape: bool = True) -> None:
    ws.hide_gridlines(2)
    ws.set_zoom(95)
    ws.set_paper(9)
    if landscape:
        ws.set_landscape()
    ws.fit_to_pages(1, 0)
    ws.set_margins(0.5, 0.5, 0.6, 0.6)
    ws.set_footer("&L&8Draft - subject to CA review&R&8Page &P of &N")


def _rowh(text: str, chars: int) -> float:
    return max(15.0, 13.5 * math.ceil(max(len(text), 1) / chars) + 3)


def _na(x):
    return "n/a" if pd.isna(x) else float(x)


def _cover(ws, F, m, meta):
    _setup(ws, landscape=False)
    ws.set_column("A:A", 3); ws.set_column("B:B", 34); ws.set_column("C:C", 78)
    ws.merge_range("B2:C2", "BOARD MIS PACK", F(bold=True, font_size=26, font_color="white", bg_color=NAVY, indent=1))
    ws.set_row(1, 48)
    ws.merge_range("B4:C4", m.company, F(bold=True, font_size=18, font_color=NAVY, bg_color=LIGHT, text_wrap=True, indent=1))
    ws.set_row(3, 35)
    info = [("Reporting month", m.cur.strftime("%B %Y")), ("Financial year", m.fy),
            ("Amounts in", UNIT_LABEL[m.unit]),
            ("Materiality (variance vs budget)", f"More than {m.pct_thr:g}% AND more than ₹{m.abs_thr / 1e5:g} lakhs"),
            ("Commentary source", meta["source"]), ("Generated on", datetime.now().strftime("%d %b %Y, %H:%M"))]
    for i, (k, v) in enumerate(info):
        ws.set_row(5+i,24)
        ws.write(5 + i, 1, k, F(bold=True, font_color=BLUE, bg_color=GREY, text_wrap=True, indent=1))
        ws.write(5 + i, 2, v, F(bg_color="white", indent=1))
    ws.merge_range("B13:C13", "DRAFT: figures computed by software from the trial balance; commentary requires review by a Chartered Accountant before circulation.",
                   F(bold=True, font_color="white", bg_color=RED_T, text_wrap=True, align="center"))
    ws.set_row(12, 34)
    ws.write("B15", "Contents", F(bold=True, font_size=12, font_color=NAVY))
    toc = [("Executive Summary", "KPI tiles, key highlights, top variances"), ("P&L", "Month and YTD: Actual vs Budget vs Prior Year"),
           ("Balance Sheet", "Summary, working capital and net debt"), ("Ratios", "Margins, working-capital days, leverage, trend"),
           ("Variance Commentary", "Material variances with commentary and space for management comments"),
           ("Charts", "Seven native Excel charts"), ("Watch-list", "Items needing management attention"),
           ("Notes", "Basis of preparation, formulas, limitations"), ("Mapping Used", "Ledger to reporting-head mapping"),
           ("Chart Data", "Data behind the charts")]
    for i, (s, d) in enumerate(toc):
        ws.write_url(15 + i, 1, f"internal:'{s}'!A1", F(font_color="blue", underline=1), string=s)
        ws.write(15 + i, 2, d, F())


def _tile(ws, F, c0, title, value, line3, line3_good, line4):
    box = dict(bg_color=LIGHT, align="center", left=1, right=1, left_color="#C9DEE2", right_color="#C9DEE2")
    ws.merge_range(3, c0, 3, c0 + 2, title, F(bold=True, font_color="white", bg_color=BLUE, align="center"))
    ws.merge_range(4, c0, 4, c0 + 2, value, F(bold=True, font_size=21, font_color=NAVY, **box))
    ws.merge_range(5, c0, 5, c0 + 2, line3, F(bold=True, font_color=GREEN_T if line3_good else RED_T, **box))
    ws.merge_range(6, c0, 6, c0 + 2, line4, F(font_size=9, bottom=1, bottom_color="#C9DEE2", **box))


def _exec_summary(ws, F, m, commentary, meta):
    _setup(ws)
    ws.set_column("A:A", 2); ws.set_column("B:M", 16)
    sc, u = m.scale, UNIT_LABEL[m.unit]
    nfmt = "{:,.0f}" if m.unit == "Rupees" else "{:,.2f}"
    f = lambda x: nfmt.format(x / sc)  # noqa: E731
    ws.merge_range("B2:M2", f"Executive Summary: {m.company} | {m.cur.strftime('%B %Y')} | amounts in {u}", F(bold=True, font_size=14, font_color=NAVY))
    ws.set_row(1, 24)
    y, mo = m.pl_ytd, m.pl_month

    def tile_for(c0, line, label):
        v, p = y.loc[line, "Var vs Budget"], y.loc[line, "Var % Budget"]
        txt = "vs budget n/a" if pd.isna(p) else f"{'▲' if v > 0 else '▼'} {abs(p) * 100:.1f}% {'favourable' if v > 0 else 'adverse'} vs budget"
        pm = mo.loc[line, "Var % Budget"]
        mtxt = f"{mlabel(m.cur)}: {f(mo.loc[line, 'Actual'])}" + ("" if pd.isna(pm) else f" ({'+' if mo.loc[line, 'Var vs Budget'] > 0 else '-'}{abs(pm) * 100:.1f}% vs budget)")
        _tile(ws, F, c0, f"{label} (YTD)", f(y.loc[line, "Actual"]), txt, v > 0, mtxt)

    tile_for(1, "Revenue from Operations", "Revenue")
    tile_for(4, "EBITDA", "EBITDA")
    tile_for(7, "Profit After Tax", "PAT")
    cash, nd = m.bs_cur["Cash & Bank"], m.bs_cur["Net Debt"]
    if m.bs_py_end is not None and m.bs_py_end["Cash & Bank"]:
        ch = cash / m.bs_py_end["Cash & Bank"] - 1
        _tile(ws, F, 10, f"Cash & Bank ({mlabel(m.cur)})", f(cash), f"{'▲' if ch > 0 else '▼'} {abs(ch) * 100:.1f}% vs {m.py_end_label}", ch > 0, f"Net debt: {f(nd)}")
    else:
        _tile(ws, F, 10, f"Cash & Bank ({mlabel(m.cur)})", f(cash), "Prior year-end n/a", True, f"Net debt: {f(nd)}")
    for r,h in ((3,23),(4,38),(5,24),(6,24)):
        ws.set_row(r,h)

    row = 8
    bullet = F(text_wrap=True, valign="top")
    head = F(bold=True, font_color="white", bg_color=NAVY)

    def section(title: str, items: list[str]):
        nonlocal row
        ws.merge_range(row, 1, row, 12, title, head)
        row += 1
        for t in items:
            ws.merge_range(row, 1, row, 12, "•  " + t, bullet)
            ws.set_row(row, _rowh(t, 135))
            row += 1
        row += 1

    section("Key highlights", commentary["executive_highlights"])
    section("Positive points", commentary["positive_points"])
    ws.merge_range(row, 1, row, 12, "Top material variances: year to date (vs budget, favourable / (adverse))", head)
    row += 1
    hdr = F(bold=True, bg_color=LIGHT, align="center", text_wrap=True)
    ws.merge_range(row, 1, row, 4, "Line item", F(bold=True, bg_color=LIGHT))
    for j, h in enumerate(["Actual", "Budget", "Variance", "Variance %"]):
        ws.write(row, 5 + j, h, hdr)
    row += 1
    yv = m.variances if m.variances.empty else m.variances[(m.variances["period"] == "YTD") & (~m.variances["is_total"]) & (m.variances["line"] != "Tax Expense")]
    top = yv.head(6)
    for _, r in top.iterrows():
        ws.merge_range(row, 1, row, 4, r["line"], F())
        ws.write_number(row, 5, r["actual"] / sc, F(num_format=_numfmt(m.unit)))
        ws.write_number(row, 6, r["budget"] / sc, F(num_format=_numfmt(m.unit)))
        ws.write_number(row, 7, r["var"] / sc, F(num_format=_numfmt(m.unit), font_color=GREEN_T if r["var"] > 0 else RED_T))
        if pd.isna(r["var_pct"]):
            ws.write(row, 8, "n/a", F(align="right"))
        else:
            ws.write_number(row, 8, r["var_pct"], F(num_format=PCT_FMT, font_color=GREEN_T if r["var"] > 0 else RED_T))
        row += 1
    if top.empty:
        ws.merge_range(row, 1, row, 8, "No material YTD variances at the selected thresholds.", F(italic=True))
        row += 1
    row += 1
    ws.merge_range(row, 1, row, 12, f"Commentary source: {meta['source']}. Review all commentary before circulation.", F(italic=True, font_size=9, font_color="#595959"))


def _pl_sheet(ws, F, m):
    _setup(ws)
    sc, nf = m.scale, _numfmt(m.unit)
    ws.set_column(0, 0, 32); ws.set_column(1, 7, 12.5); ws.set_column(8, 8, 2); ws.set_column(9, 15, 12.5)
    ws.merge_range(0, 0, 0, 15, f"Profit & Loss: {m.company}", F(bold=True, font_size=14, font_color=NAVY))
    ws.merge_range(1, 0, 1, 15, f"Amounts in {UNIT_LABEL[m.unit]}  |  Variances shown as Favourable / (Adverse) to profit  |  Amber = material variance vs budget",
                   F(italic=True, font_color="#595959"))
    grp = F(bold=True, font_color="white", bg_color=NAVY, align="center")
    ws.merge_range(3, 1, 3, 7, f"Month: {mlabel(m.cur)}", grp)
    ws.merge_range(3, 9, 3, 15, f"Year to date: {mlabel(m.months[0])} to {mlabel(m.cur)}", grp)
    hdr = F(bold=True, bg_color=LIGHT, align="center", text_wrap=True, bottom=1)
    ws.write(4, 0, "Particulars", F(bold=True, bg_color=LIGHT, bottom=1))
    heads = ["Actual", "Budget", "Prior Year", "Var vs Budget", "Var %", "Var vs PY", "Var % PY"]
    for c0 in (1, 9):
        for j, h in enumerate(heads):
            ws.write(4, c0 + j, h, hdr)
    r0 = 5
    for k, (name, kind, is_total) in enumerate(PL_LINES):
        r = r0 + k
        ws.write(r, 0, name, F(bold=is_total, top=1 if is_total else 0, indent=0 if is_total or name in ("Revenue from Operations", "Cost of Goods Sold") else 1))
        for tbl, c0 in ((m.pl_month, 1), (m.pl_ytd, 9)):
            row = tbl.loc[name]
            base = dict(bold=is_total, top=1 if is_total else 0)
            mat = dict(bg_color=AMBER) if row["Material"] else {}
            A, B, P = (xl_rowcol_to_cell(r, c0 + j) for j in range(3))
            for j, key in enumerate(("Actual", "Budget", "Prior Year")):
                ws.write_number(r, c0 + j, row[key] / sc, F(num_format=nf, **base))
            sg = (lambda x, y: f"{x}-{y}") if kind == "income" else (lambda x, y: f"{y}-{x}")
            vb, vp = xl_rowcol_to_cell(r, c0 + 3), xl_rowcol_to_cell(r, c0 + 5)
            ws.write_formula(r, c0 + 3, "=" + sg(A, B), F(num_format=nf, **base, **mat), row["Var vs Budget"] / sc)
            ws.write_formula(r, c0 + 4, f'=IF({B}=0,"n/a",{vb}/ABS({B}))', F(num_format=PCT_FMT, align="right", **base, **mat), _na(row["Var % Budget"]))
            ws.write_formula(r, c0 + 5, "=" + sg(A, P), F(num_format=nf, **base), row["Var vs PY"] / sc)
            ws.write_formula(r, c0 + 6, f'=IF({P}=0,"n/a",{vp}/ABS({P}))', F(num_format=PCT_FMT, align="right", **base), _na(row["Var % PY"]))
    r_end = r0 + len(PL_LINES) - 1
    good = F.wb.add_format({"font_color": GREEN_T})
    bad = F.wb.add_format({"font_color": RED_T})
    for c0 in (1, 9):
        for c in range(c0 + 3, c0 + 7):
            first = xl_rowcol_to_cell(r0, c)
            ws.conditional_format(r0, c, r_end, c, {"type": "formula", "criteria": f"=AND(ISNUMBER({first}),{first}>0)", "format": good})
            ws.conditional_format(r0, c, r_end, c, {"type": "formula", "criteria": f"=AND(ISNUMBER({first}),{first}<0)", "format": bad})
    n = r_end + 2
    note = F(italic=True, font_size=9, font_color="#595959")
    ws.write(n, 0, "Variance columns are formulas on the figures beside them. Cost lines: variance = Budget less Actual; income lines: Actual less Budget.", note)
    ws.write(n + 1, 0, f"Material = variance beyond {m.pct_thr:g}% of budget AND beyond ₹{m.abs_thr / 1e5:g} lakhs. Prior-year figures are matched by financial-year month.", note)
    ws.freeze_panes(5, 1)


def _bs_sheet(ws, F, m):
    _setup(ws, landscape=False)
    sc, nf = m.scale, _numfmt(m.unit)
    ws.set_column(0, 0, 44); ws.set_column(1, 4, 17)
    ws.merge_range(0, 0, 0, 4, f"Balance Sheet Summary: {m.company}", F(bold=True, font_size=14, font_color=NAVY))
    ws.merge_range(1, 0, 1, 4, f"Amounts in {UNIT_LABEL[m.unit]}  |  Reserves include current-year profit to date", F(italic=True, font_color="#595959"))
    hdr = F(bold=True, bg_color=LIGHT, align="center", text_wrap=True, bottom=1)
    ws.write(3, 0, "Particulars", F(bold=True, bg_color=LIGHT, bottom=1))
    ws.write(3, 1, f"As at {mlabel(m.cur)}", hdr)
    ws.write(3, 2, f"As at {m.py_end_label} (prior year-end)", hdr)
    ws.write(3, 3, "Change", hdr); ws.write(3, 4, "Change %", hdr)
    ws.set_row(3, 30)
    layout = [("EQUITY & LIABILITIES", None, "sec"), ("Share Capital", "Share Capital", "i"),
              ("Reserves & Surplus (incl. current-year profit)", "Reserves & Surplus", "i"), ("Total Equity", "Total Equity", "t"),
              ("Term Loan", "Term Loan", "i"), ("Working Capital Loan", "Working Capital Loan", "i"), ("Trade Payables", "Trade Payables", "i"),
              ("Other Current Liabilities", "Other Current Liabilities", "i"), ("Provisions", "Provisions", "i"),
              ("Total Equity & Liabilities", "Total Equity & Liabilities", "t"),
              ("ASSETS", None, "sec"), ("Fixed Assets (Net)", "Fixed Assets (Net)", "i"), ("Inventory", "Inventory", "i"),
              ("Trade Receivables", "Trade Receivables", "i"), ("Cash & Bank", "Cash & Bank", "i"),
              ("Other Current Assets", "Other Current Assets", "i"), ("Total Assets", "Total Assets", "t"),
              ("Check: Total Assets less Total Equity & Liabilities (should be nil)", "Difference", "chk"),
              ("WORKING CAPITAL & LIQUIDITY", None, "sec"), ("Current Assets", "Current Assets", "i"), ("Current Liabilities", "Current Liabilities", "i"),
              ("Net Working Capital (inventory + receivables + other assets less payables, other liabilities, provisions)", "Net Working Capital", "t"),
              ("Total Debt (term loan + working-capital loan)", "Total Debt", "i"), ("Cash & Bank", "Cash & Bank", "i"), ("Net Debt", "Net Debt", "t")]
    r = 4
    for label, key, typ in layout:
        if typ == "sec":
            ws.merge_range(r, 0, r, 4, label, F(bold=True, font_color="white", bg_color=NAVY))
        else:
            tot = typ == "t"
            base = dict(bold=tot, top=1 if tot else 0, italic=typ == "chk")
            ws.write(r, 0, label, F(text_wrap=True, **base))
            ws.write_number(r, 1, m.bs_cur[key] / sc, F(num_format=nf, **base))
            if m.bs_py_end is not None:
                ws.write_number(r, 2, m.bs_py_end[key] / sc, F(num_format=nf, **base))
                b, c, d = xl_rowcol_to_cell(r, 1), xl_rowcol_to_cell(r, 2), xl_rowcol_to_cell(r, 3)
                ws.write_formula(r, 3, f"={b}-{c}", F(num_format=nf, **base), (m.bs_cur[key] - m.bs_py_end[key]) / sc)
                pv = (m.bs_cur[key] - m.bs_py_end[key]) / abs(m.bs_py_end[key]) if m.bs_py_end[key] else "n/a"
                ws.write_formula(r, 4, f'=IF({c}=0,"n/a",{d}/ABS({c}))', F(num_format=PCT_FMT, align="right", **base), pv)
            else:
                for c in (2, 3, 4):
                    ws.write(r, c, "n/a", F(align="right", **base))
            if len(label) > 50:
                ws.set_row(r, 28)
        r += 1
    ws.write(r + 1, 0, "Budget is prepared for the P&L only; balance-sheet comparison is against the prior year-end.", F(italic=True, font_size=9, font_color="#595959"))
    ws.freeze_panes(4, 1)


def _ratio_fmt(F, unit_t: str, m, **kw):
    nf = {"pct": PCT_FMT, "x": '0.00"x"', "days": '0.0', "amt": _numfmt(m.unit)}[unit_t]
    return F(num_format=nf, align="right", **kw)


def _ratios_sheet(ws, F, m):
    _setup(ws)
    sc = m.scale
    ws.set_column(0, 0, 24); ws.set_column(1, 1, 60); ws.set_column(2, 4, 14); ws.set_column(5, 5, 8); ws.set_column(6, 6, 13)
    ws.merge_range(0, 0, 0, 6, f"Key Ratios: {m.company} | {mlabel(m.cur)}", F(bold=True, font_size=14, font_color=NAVY))
    ws.merge_range(1, 0, 1, 6, f"Net debt in {UNIT_LABEL[m.unit]}. Working-capital days use the last 3 months' revenue / COGS to smooth seasonality.", F(italic=True, font_color="#595959"))
    hdr = F(bold=True, bg_color=LIGHT, align="center", text_wrap=True, bottom=1)
    for j, h in enumerate(["Ratio", "Formula", f"{mlabel(m.cur)}", "Prior month", "Same month last year", "Trend", "Assessment"]):
        ws.write(3, j, h, hdr if j else F(bold=True, bg_color=LIGHT, bottom=1))
    ws.set_row(3, 30)
    for i, r in enumerate(m.ratio_rows):
        row = 4 + i
        ws.write(row, 0, r["name"], F(bold=True))
        ws.write(row, 1, r["formula"], F(text_wrap=True, font_size=9))
        for j, key in enumerate(("current", "prior_month", "prior_year_month")):
            v = r[key]
            if pd.isna(v):
                ws.write(row, 2 + j, "n/a", F(align="right"))
            else:
                ws.write_number(row, 2 + j, v / sc if r["unit"] == "amt" else v, _ratio_fmt(F, r["unit"], m))
        ws.write(row, 5, r["arrow"], F(align="center"))
        ws.write(row, 6, r["assessment"], F(align="center"))
        ws.set_row(row, 26)
    last = 4 + len(m.ratio_rows) - 1
    ws.conditional_format(4, 6, last, 6, {"type": "text", "criteria": "containing", "value": "Improving", "format": F.wb.add_format({"font_color": GREEN_T, "bold": True})})
    ws.conditional_format(4, 6, last, 6, {"type": "text", "criteria": "containing", "value": "Worsening", "format": F.wb.add_format({"font_color": RED_T, "bold": True})})
    t0 = last + 3
    ws.merge_range(t0, 0, t0, 1 + len(m.months), "Monthly trend", F(bold=True, font_color="white", bg_color=NAVY))
    ws.write(t0 + 1, 0, "Ratio", F(bold=True, bg_color=LIGHT, bottom=1)); ws.write(t0 + 1, 1, "", F(bg_color=LIGHT, bottom=1))
    for j, mo in enumerate(m.months):
        ws.write(t0 + 1, 2 + j, mlabel(mo), hdr)
        if 2 + j > 6:
            ws.set_column(2 + j, 2 + j, 11)
    for i, (name, unit_t, _, _) in enumerate(RATIO_META):
        ws.write(t0 + 2 + i, 0, name, F(bold=True)); ws.write(t0 + 2 + i, 1, "")
        for j, mo in enumerate(m.months):
            v = m.ratios_all.at[mo, name]
            if pd.isna(v):
                ws.write(t0 + 2 + i, 2 + j, "n/a", F(align="right"))
            else:
                ws.write_number(t0 + 2 + i, 2 + j, v / sc if unit_t == "amt" else v, _ratio_fmt(F, unit_t, m))
    ws.freeze_panes(4, 1)


def _variance_sheet(ws, F, m, commentary):
    _setup(ws)
    sc, nf = m.scale, _numfmt(m.unit)
    widths = [6, 8, 26, 12, 12, 13, 10, 11, 12, 72, 42]
    for i, w in enumerate(widths):
        ws.set_column(i, i, w)
    ws.merge_range(0, 0, 0, 10, f"Variance Commentary: material variances vs budget | {mlabel(m.cur)} | {UNIT_LABEL[m.unit]}", F(bold=True, font_size=14, font_color=NAVY))
    ws.merge_range(1, 0, 1, 10, f"Material = beyond {m.pct_thr:g}% AND ₹{m.abs_thr / 1e5:g} lakhs. Variance shown as Favourable / (Adverse). "
                   f"Yellow column is for management's own explanation. ⚠ marks a figure that could not be matched to the computed data.",
                   F(italic=True, font_color="#595959", text_wrap=True))
    ws.set_row(1, 28)
    heads = ["ID", "Period", "Line item", "Actual", "Budget", "Variance", "Var %", "Var % vs PY", "Fav / Adv", "Commentary", "Management comment (to be filled)"]
    hdr = F(bold=True, font_color="white", bg_color=NAVY, align="center", text_wrap=True)
    for j, h in enumerate(heads):
        ws.write(3, j, h, hdr)
    by_id = {c["id"]: c["comment"] for c in commentary["line_commentary"] if c["id"]}
    by_key = {(c["line_item"], c["period"]): c["comment"] for c in commentary["line_commentary"]}
    r = 4
    for _, v in m.variances.iterrows():
        text = by_id.get(v["id"]) or by_key.get((v["line"], v["period"])) or "Management input required on the driver. (No commentary was returned for this item.)"
        col = GREEN_T if v["favourable"] else RED_T
        wrap = F(text_wrap=True, valign="top")
        ws.write(r, 0, v["id"], wrap); ws.write(r, 1, v["period"], wrap)
        ws.write(r, 2, v["line"], F(text_wrap=True, valign="top", bold=v["is_total"]))
        ws.write_number(r, 3, v["actual"] / sc, F(num_format=nf, valign="top"))
        ws.write_number(r, 4, v["budget"] / sc, F(num_format=nf, valign="top"))
        ws.write_number(r, 5, v["var"] / sc, F(num_format=nf, valign="top", font_color=col))
        ws.write(r, 6, "n/a", F(align="right", valign="top")) if pd.isna(v["var_pct"]) else ws.write_number(r, 6, v["var_pct"], F(num_format=PCT_FMT, valign="top", font_color=col))
        ws.write(r, 7, "n/a", F(align="right", valign="top")) if pd.isna(v["var_py_pct"]) else ws.write_number(r, 7, v["var_py_pct"], F(num_format=PCT_FMT, valign="top"))
        ws.write(r, 8, "Favourable" if v["favourable"] else "Adverse", F(valign="top", font_color=col, bold=True))
        ws.write(r, 9, text, wrap)
        ws.write(r, 10, "", F(bg_color="#FFFBE6", text_wrap=True, valign="top", border=1, border_color="#E0D9B5"))
        ws.set_row(r, _rowh(text, 78))
        r += 1
    if m.variances.empty:
        ws.merge_range(4, 0, 4, 10, "No variance exceeded the materiality thresholds in this period.", F(italic=True))
    ws.freeze_panes(4, 3)
    if len(m.variances):
        ws.autofilter(3, 0, r - 1, 10)


def _chart_data(ws, F, m):
    sc, nf = m.scale, _numfmt(m.unit)
    t = m.trend
    cols = ["Month"] + list(t.columns)
    ws.set_column(0, 0, 26); ws.set_column(1, len(cols), 14)
    hdr = F(bold=True, bg_color=LIGHT, text_wrap=True, align="center")
    for j, c in enumerate(cols):
        ws.write(0, j, c, hdr)
    amt_cols = {"Revenue - Actual", "Revenue - Budget", "Revenue - Prior Year", "EBITDA - Actual", "EBITDA - Budget", "Cash & Bank", "Net Debt"}
    for i, (mo, row) in enumerate(t.iterrows(), start=1):
        ws.write(i, 0, mlabel(mo), F())
        for j, c in enumerate(t.columns, start=1):
            v = row[c]
            if pd.isna(v):
                ws.write(i, j, None)
            else:
                ws.write_number(i, j, v / sc if c in amt_cols else v, F(num_format=PCT_FMT if "%" in c else ('0.0' if "Days" in c else nf)))
    n = len(t)
    ob = n + 3
    ws.write(ob, 0, "Operating expenses, YTD", hdr); ws.write(ob, 1, "Actual", hdr); ws.write(ob, 2, "Budget", hdr)
    for k, h in enumerate(OPEX_HEADS, start=1):
        ws.write(ob + k, 0, h, F())
        ws.write_number(ob + k, 1, m.pl_ytd.loc[h, "Actual"] / sc, F(num_format=nf))
        ws.write_number(ob + k, 2, m.pl_ytd.loc[h, "Budget"] / sc, F(num_format=nf))
    wb_ = ob + len(OPEX_HEADS) + 3
    for j, h in enumerate(["EBITDA bridge, YTD: Budget to Actual", "Base (hidden)", "Increase", "Decrease", "Total"]):
        ws.write(wb_, j, h, hdr)
    y = m.pl_ytd
    other = sum(y.loc[h, "Var vs Budget"] for h in OPEX_HEADS if h not in ("Employee Cost", "Professional Fees"))
    steps = [("Budget EBITDA", y.loc["EBITDA", "Budget"], True), ("Revenue", y.loc["Revenue from Operations", "Var vs Budget"], False),
             ("Cost of goods sold", y.loc["Cost of Goods Sold", "Var vs Budget"], False), ("Employee cost", y.loc["Employee Cost", "Var vs Budget"], False),
             ("Professional fees", y.loc["Professional Fees", "Var vs Budget"], False), ("Other operating expenses", other, False),
             ("Actual EBITDA", y.loc["EBITDA", "Actual"], True)]
    level = 0.0
    for k, (label, val, total) in enumerate(steps, start=1):
        base = inc = dec = tot = 0.0
        if total:
            tot = val / sc
            level = val if k == 1 else level
        else:
            new = level + val
            base, inc, dec = min(level, new) / sc, max(val, 0) / sc, max(-val, 0) / sc
            level = new
        ws.write(wb_ + k, 0, label, F())
        for j, x in enumerate((base, inc, dec, tot), start=1):
            ws.write_number(wb_ + k, j, x, F(num_format=nf))
    lv = [y.loc["EBITDA", "Budget"]]
    for _, val, total in steps[1:-1]:
        lv.append(lv[-1] + val)
    lv.append(y.loc["EBITDA", "Actual"])
    lo, hi = min(lv) / sc, max(lv) / sc
    span = max(hi - lo, abs(hi) * 0.05, 1e-9)
    raw = lo - 1.5 * span
    nice = 10 ** int(math.floor(math.log10(span)))
    ymin = 0 if raw <= 0 else math.floor(raw / nice) * nice
    return {"n": n, "opex0": ob + 1, "wf0": wb_ + 1, "wf_n": len(steps), "wf_min": ymin}


def _charts_sheet(wb, ws, F, m, cd):
    _setup(ws)
    sheet, n = "Chart Data", cd["n"]
    u = UNIT_LABEL[m.unit]
    ws.write("B1", f"Charts: {m.company} | {mlabel(m.cur)} | amounts in {u}", F(bold=True, font_size=14, font_color=NAVY))
    cats = [sheet, 1, 0, n, 0]
    col = lambda c: [sheet, 1, c, n, c]  # noqa: E731
    grid = {"major_gridlines": {"visible": True, "line": {"color": "#D9D9D9"}}}
    size = {"width": 640, "height": 330}

    def finish(ch, title, y_fmt="#,##0", legend=True):
        ch.set_title({"name": title, "name_font": {"size": 11, "bold": True, "name": "Aptos"}})
        ch.set_y_axis({"num_format": y_fmt, **grid, "num_font": {"size": 9}})
        ch.set_x_axis({"num_font": {"size": 9}})
        ch.set_legend({"position": "bottom", "font": {"size": 9}} if legend else {"none": True})
        ch.set_chartarea({"fill":{"color":"#FFFFFF"},"border":{"color":"#DCE5EC","width":1}})
        ch.set_plotarea({"fill":{"color":"#FFFFFF"},"border":{"none":True}})
        ch.set_size(size)

    c1 = wb.add_chart({"type": "column"})
    c1.add_series({"name": [sheet, 0, 1], "categories": cats, "values": col(1), "fill": {"color": NAVY}, "gap": 80})
    l1 = wb.add_chart({"type": "line"})
    l1.add_series({"name": [sheet, 0, 2], "categories": cats, "values": col(2), "line": {"color": ORANGE, "width": 2.25}, "marker": {"type": "circle", "size": 5, "fill": {"color": ORANGE}, "border": {"color": ORANGE}}})
    l1.add_series({"name": [sheet, 0, 3], "categories": cats, "values": col(3), "line": {"color": "#7F7F7F", "width": 1.75, "dash_type": "dash"}})
    c1.combine(l1)
    finish(c1, f"Revenue by month: Actual vs Budget vs Prior Year ({u})")

    c2 = wb.add_chart({"type": "column"})
    c2.add_series({"name": [sheet, 0, 4], "categories": cats, "values": col(4), "fill": {"color": NAVY}})
    c2.add_series({"name": [sheet, 0, 5], "categories": cats, "values": col(5), "fill": {"color": "#9DB8C6"}})
    finish(c2, f"EBITDA by month: Actual vs Budget ({u})")

    o0, k = cd["opex0"], len(OPEX_HEADS)
    c3 = wb.add_chart({"type": "bar"})
    for j, color in ((1, NAVY), (2, "#9DB8C6")):
        c3.add_series({"name": [sheet, o0 - 1, j], "categories": [sheet, o0, 0, o0 + k - 1, 0], "values": [sheet, o0, j, o0 + k - 1, j], "fill": {"color": color}})
    finish(c3, f"Operating expenses, YTD: Actual vs Budget ({u})")
    c3.set_y_axis({"reverse": True, "interval_unit": 1, "num_font": {"size": 8}})
    c3.set_size({"width": 640, "height": 360})
    c3.set_x_axis({"num_format": "#,##0", **grid, "num_font": {"size": 9}})

    w0, wn = cd["wf0"], cd["wf_n"]
    wcat = [sheet, w0, 0, w0 + wn - 1, 0]
    c4 = wb.add_chart({"type": "column", "subtype": "stacked"})
    lab = {"value": True, "num_format": '#,##0.0;-#,##0.0;;', "font": {"size": 9}}
    c4.add_series({"name": "Base", "categories": wcat, "values": [sheet, w0, 1, w0 + wn - 1, 1], "fill": {"none": True}, "border": {"none": True}})
    c4.add_series({"name": "Total", "categories": wcat, "values": [sheet, w0, 4, w0 + wn - 1, 4], "fill": {"color": NAVY}, "data_labels": dict(lab, font={"size": 9, "color": "white", "bold": True}), "gap": 60})
    c4.add_series({"name": "Favourable", "categories": wcat, "values": [sheet, w0, 2, w0 + wn - 1, 2], "fill": {"color": "#5CB59B"}, "data_labels": lab})
    c4.add_series({"name": "Adverse", "categories": wcat, "values": [sheet, w0, 3, w0 + wn - 1, 3], "fill": {"color": "#D9867B"}, "data_labels": lab})
    finish(c4, f"EBITDA bridge, YTD: Budget to Actual ({u}; axis starts at {cd['wf_min']:,.0f})" if cd["wf_min"] else f"EBITDA bridge, YTD: Budget to Actual ({u})")
    c4.set_y_axis({"min": cd["wf_min"], "num_format": "#,##0", **grid, "num_font": {"size": 9}})
    c4.set_legend({"position": "bottom", "delete_series": [0], "font": {"size": 9}})

    c5 = wb.add_chart({"type": "line"})
    c5.add_series({"name": [sheet, 0, 9], "categories": cats, "values": col(9), "line": {"color": NAVY, "width": 2.5}, "marker": {"type": "circle", "size": 5}})
    c5.add_series({"name": [sheet, 0, 10], "categories": cats, "values": col(10), "line": {"color": RED_T, "width": 2.5}, "marker": {"type": "diamond", "size": 6}})
    finish(c5, f"Cash & bank and net debt ({u})")

    c6 = wb.add_chart({"type": "line"})
    for j, color in ((6, NAVY), (7, ORANGE), (8, "#327A86")):
        c6.add_series({"name": [sheet, 0, j], "categories": cats, "values": col(j), "line": {"color": color, "width": 2.25}, "marker": {"type": "circle", "size": 5}})
    finish(c6, "Margins: gross, EBITDA and PAT (% of revenue)", y_fmt="0%")

    c7 = wb.add_chart({"type": "line"})
    for j, color in ((11, RED_T), (12, NAVY), (13, "#327A86")):
        c7.add_series({"name": [sheet, 0, j], "categories": cats, "values": col(j), "line": {"color": color, "width": 2.25}, "marker": {"type": "circle", "size": 5}})
    finish(c7, "Working-capital days (3-month basis)", y_fmt="0")

    pos = ["B3", "L3", "B21", "L21", "B42", "L42", "B60"]
    for ch, p in zip((c1, c2, c3, c4, c5, c6, c7), pos):
        ws.insert_chart(p, ch, {"object_position": 1})


def _watch_sheet(ws, F, m, commentary):
    _setup(ws)
    for i, w in enumerate([5, 30, 55, 55, 18, 16]):
        ws.set_column(i, i, w)
    ws.merge_range(0, 0, 0, 5, f"Watch-list: items for management attention | {mlabel(m.cur)}", F(bold=True, font_size=14, font_color=NAVY))
    hdr = F(bold=True, font_color="white", bg_color=NAVY, align="center", text_wrap=True)
    for j, h in enumerate(["#", "Item", "Why it matters", "Suggested action", "Owner (to fill)", "Target date (to fill)"]):
        ws.write(2, j, h, hdr)
    wrap = F(text_wrap=True, valign="top")
    fill = F(bg_color="#FFFBE6", border=1, border_color="#E0D9B5")
    for i, w in enumerate(commentary["watch_list"]):
        r = 3 + i
        ws.write(r, 0, i + 1, F(valign="top", align="center"))
        ws.write(r, 1, w["item"], F(text_wrap=True, valign="top", bold=True))
        ws.write(r, 2, w["why_it_matters"], wrap); ws.write(r, 3, w["suggested_action"], wrap)
        ws.write(r, 4, "", fill); ws.write(r, 5, "", fill)
        ws.set_row(r, max(_rowh(w["why_it_matters"], 60), _rowh(w["suggested_action"], 60)))
    if not commentary["watch_list"]:
        ws.merge_range(3, 0, 3, 5, "No watch-list items were generated.", F(italic=True))


def _notes_sheet(ws, F, m, meta):
    _setup(ws, landscape=False)
    ws.set_column("A:A", 2); ws.set_column("B:B", 130)
    ws.write("B1", "Notes: basis of preparation, formulas and limitations", F(bold=True, font_size=14, font_color=NAVY))
    ai = meta["source"] + (f". AI call not used because: {meta['fallback_reason']}" if meta.get("fallback_reason") else "")
    issues = "; ".join(f"{i['where']}: {', '.join(i['figures'])}" for i in meta.get("issues", [])) or "None. Every figure quoted in the commentary matched the computed data."
    blocks = [
        ("Basis of preparation", [
            "Figures are derived from month-end trial balances. P&L ledgers carry cumulative year-to-date balances; monthly amounts are the change from the previous month. Balance-sheet ledgers carry closing balances.",
            "The 'Reserves & Surplus' ledger is the balance at the start of the year; current-year profit is added to show total reserves.",
            "Ledgers are mapped to reporting heads using the mapping shown on the 'Mapping Used' sheet. Ledgers not in the mapping are excluded.",
            f"Amounts are shown in {UNIT_LABEL[m.unit]}. Prior-year figures are matched to the same financial-year month.",
            "Budget is available for the P&L only. The balance sheet is compared with the prior year-end."]),
        ("Sign convention and materiality", [
            "Variances are shown as Favourable (positive) or Adverse (negative, in brackets) to profit. For cost lines, variance = Budget less Actual; for income and profit lines, variance = Actual less Budget.",
            f"A variance is material if it exceeds {m.pct_thr:g}% of budget AND ₹{m.abs_thr / 1e5:g} lakhs (both conditions). If budget is nil, the amount test alone applies."]),
        ("Ratio formulas", [f"{n}: {f}" for n, _, f, _ in RATIO_META] + ["Current liabilities include the working-capital loan; the term loan is shown as non-current in full (no current-portion split)."]),
        ("How the commentary was produced", [
            "All calculations are done in Python. The AI model receives only the computed figures and is instructed to explain them, not recalculate. Where the data does not show the cause, the commentary says 'Management input required on the driver.'",
            f"Commentary source: {ai}.",
            f"Figures quoted in the commentary that could not be matched to the computed data: {issues}",
            "Provider and model names are recorded here; the API key is never stored or written to this file."]),
        ("Limitations", [
            "Commentary identifies what changed and where; it cannot know business reasons that are not in the data. Management input is needed for drivers.",
            "Cost variances are against the original budget (not flexed for volume), so a cost can look favourable simply because revenue is lower.",
            "Quality depends on the ledger mapping and on the trial balance tallying. Review the validation messages before relying on the pack.",
            "The EBITDA bridge chart assumes EBITDA stays positive throughout the bridge."]),
        ("Disclaimer", ["This is a draft management report generated with software assistance. It must be reviewed by a Chartered Accountant before circulation. It is not an audit or assurance report."]),
    ]
    r = 2
    for title, lines in blocks:
        ws.write(r, 1, title, F(bold=True, font_color="white", bg_color=NAVY)); r += 1
        for t in lines:
            ws.write(r, 1, "•  " + t, F(text_wrap=True, valign="top")); ws.set_row(r, _rowh(t, 150)); r += 1
        r += 1


def _mapping_sheet(ws, F, m):
    _setup(ws)
    for i, w in enumerate([40, 28, 28, 12, 22]):
        ws.set_column(i, i, w)
    cols = ["Ledger Name", "Ledger Group", "Reporting Head", "Statement", "Sub-category"]
    for j, c in enumerate(cols):
        ws.write(0, j, c, F(bold=True, font_color="white", bg_color=NAVY))
    for i, row in enumerate(m.mapping[cols].itertuples(index=False), start=1):
        for j, v in enumerate(row):
            ws.write(i, j, v, F())
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, len(m.mapping), 4)


def build_workbook(m: MISModel, commentary: dict, meta: dict) -> bytes:
    """Write the complete board pack and return the .xlsx bytes."""
    bio = io.BytesIO()
    wb = xlsxwriter.Workbook(bio, {"in_memory": True, "nan_inf_to_errors": False})
    wb.set_properties({"title": f"Board MIS Pack - {m.company} - {mlabel(m.cur)}", "author": "Board MIS Pack Generator",
                       "comments": "Draft - subject to CA review"})
    F = _Formats(wb)
    names = ["Cover", "Executive Summary", "P&L", "Balance Sheet", "Ratios", "Variance Commentary", "Charts", "Watch-list", "Notes", "Mapping Used", "Chart Data"]
    ws = {n: wb.add_worksheet(n) for n in names}
    for n, color in zip(names, [NAVY, BLUE, BLUE, BLUE, BLUE, ORANGE, "#327A86", RED_T, "#7F7F7F", "#7F7F7F", "#7F7F7F"]):
        ws[n].set_tab_color(color)
    _cover(ws["Cover"], F, m, meta)
    _exec_summary(ws["Executive Summary"], F, m, commentary, meta)
    _pl_sheet(ws["P&L"], F, m)
    _bs_sheet(ws["Balance Sheet"], F, m)
    _ratios_sheet(ws["Ratios"], F, m)
    _variance_sheet(ws["Variance Commentary"], F, m, commentary)
    cd = _chart_data(ws["Chart Data"], F, m)
    _charts_sheet(wb, ws["Charts"], F, m, cd)
    _watch_sheet(ws["Watch-list"], F, m, commentary)
    _notes_sheet(ws["Notes"], F, m, meta)
    _mapping_sheet(ws["Mapping Used"], F, m)
    ws["Executive Summary"].activate()
    wb.close()
    return bio.getvalue()


# =====================================================================================
# 8. INPUT TEMPLATE / SAMPLE WORKBOOK WRITER
# =====================================================================================
INSTRUCTIONS = [
    "HOW TO PREPARE THIS FILE",
    "1. Export a month-end Trial Balance from your accounting software for every month of the financial year (April to March).",
    "2. Actual_TB and PriorYear_TB: one row per ledger per month. Month = month-end date. Debit and Credit = closing balance on that side.",
    "3. P&L ledgers must carry CUMULATIVE year-to-date balances (the normal Tally / ERP trial balance). Balance-sheet ledgers carry closing balances.",
    "4. The Reserves & Surplus ledger must be the balance at the START of the year (before current-year profit). The app adds current-year profit itself.",
    "5. Each month's debits must equal credits. The app stops and tells you which month does not tally.",
    "6. Mapping: list every ledger once and map it to one of the Reporting Heads below. Unmapped ledgers are excluded from the pack.",
    "7. Budget: monthly (not cumulative) amounts per P&L Reporting Head, as positive numbers. Budget is not required for balance-sheet heads.",
    "8. Actual_TB must start in April and run consecutively. PriorYear_TB is the previous financial year, also April to March.",
    "9. Use dummy or anonymised data for demonstrations. Do not upload client data to public tools.",
    "",
    "ALLOWED REPORTING HEADS (P&L): " + "; ".join(PL_HEADS),
    "ALLOWED REPORTING HEADS (Balance Sheet): " + "; ".join(BS_HEADS),
    "",
    "The sheets in this file contain EXAMPLE data. Replace it with your own.",
]


def build_input_workbook(data: dict[str, pd.DataFrame], sample_rows: Optional[int] = None) -> bytes:
    """Write the 4-sheet input workbook (full data, or a template with a few example rows)."""
    bio = io.BytesIO()
    wb = xlsxwriter.Workbook(bio, {"in_memory": True})
    F = _Formats(wb)
    ins = wb.add_worksheet("Instructions")
    ins.set_column("A:A", 150)
    for i, line in enumerate(INSTRUCTIONS):
        ins.write(i, 0, line, F(bold=(i == 0), font_size=12 if i == 0 else 10, text_wrap=True))
    date_fmt = F(num_format="mmm-yy", align="left")
    for name, cols in SHEET_COLS.items():
        ws = wb.add_worksheet(name)
        df = data[name]
        if sample_rows and name != "Mapping":
            df = df.head(sample_rows)
        for j, c in enumerate(cols):
            ws.write(0, j, c, F(bold=True, font_color="white", bg_color=NAVY))
            ws.set_column(j, j, 36 if "Name" in c or "Head" in c else 16)
        for i, row in enumerate(df[cols].itertuples(index=False), start=1):
            for j, v in enumerate(row):
                if cols[j] == "Month":
                    ws.write_datetime(i, j, pd.Timestamp(v).to_pydatetime(), date_fmt)
                elif isinstance(v, (int, float, np.integer, np.floating)):
                    ws.write_number(i, j, float(v), F(num_format="#,##0.00"))
                else:
                    ws.write(i, j, v, F())
        ws.freeze_panes(1, 0)
    wb.close()
    return bio.getvalue()


# =====================================================================================
# 9. STREAMLIT APP
# =====================================================================================
def _fmt_amt(x: float, scale: float, unit: str) -> str:
    return "n/a" if pd.isna(x) else (f"{x / scale:,.0f}" if unit == "Rupees" else f"{x / scale:,.2f}")


def _fmt_pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{x * 100:.1f}%"


def _pl_preview(tbl: pd.DataFrame, m: MISModel) -> pd.DataFrame:
    o = pd.DataFrame(index=tbl.index)
    for c in ("Actual", "Budget", "Prior Year", "Var vs Budget"):
        o[c] = tbl[c].map(lambda x: _fmt_amt(x, m.scale, m.unit))
    o["Var %"] = tbl["Var % Budget"].map(_fmt_pct)
    o["Var vs PY"] = tbl["Var vs PY"].map(lambda x: _fmt_amt(x, m.scale, m.unit))
    o["Var % PY"] = tbl["Var % PY"].map(_fmt_pct)
    o["Material"] = tbl["Material"].map(lambda b: "●" if b else "")
    return o


def _ratio_preview(m: MISModel) -> pd.DataFrame:
    def f(r, v):
        if pd.isna(v):
            return "n/a"
        return {"pct": f"{v * 100:.1f}%", "x": f"{v:.2f}x", "days": f"{v:.1f}", "amt": _fmt_amt(v, m.scale, m.unit)}[r["unit"]]
    rows = [{"Ratio": r["name"], m.cur.strftime("%b-%y"): f(r, r["current"]), "Prior month": f(r, r["prior_month"]),
             "Same month last year": f(r, r["prior_year_month"]), "Trend": r["arrow"], "Assessment": r["assessment"]} for r in m.ratio_rows]
    return pd.DataFrame(rows).set_index("Ratio")


def build_presentation(m: MISModel, commentary: dict, meta: dict, workbook_bytes: bytes) -> bytes:
    """Produce a widescreen, editable PPTX using standard OOXML; no PowerPoint or PPT library required."""
    import zipfile
    import textwrap
    from xml.sax.saxutils import escape

    navy, teal, ink, muted = '102C46', '007F83', '243B53', '64788A'
    paper, white, pale, red, green = 'F3F7FA', 'FFFFFF', 'DCE5EC', 'B24140', '16745D'
    a_ns = 'http://schemas.openxmlformats.org/drawingml/2006/main'
    p_ns = 'http://schemas.openxmlformats.org/presentationml/2006/main'
    r_ns = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    ns = f'xmlns:a="{a_ns}" xmlns:p="{p_ns}" xmlns:r="{r_ns}"'
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    def safe(v):
        return escape(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(v)))
    def emu(v): return int(v * 12700)
    def fill(c): return f'<a:solidFill><a:srgbClr val="{c}"/></a:solidFill>'
    group = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
    slides = []
    shapes = []
    def shape(x,y,w,h, color=None, txt=None, size=18, fg=ink, bold=False, align='l', name='Content'):
        i = len(shapes)+2
        sp = f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{safe(name)} {i}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill(color) if color else "<a:noFill/>"}<a:ln><a:noFill/></a:ln></p:spPr>'
        if txt is not None:
            paragraphs=[]
            for line in str(txt).split('\n'):
                paragraphs.append(f'<a:p><a:pPr algn="{align}"><a:lnSpc><a:spcPct val="105000"/></a:lnSpc></a:pPr><a:r><a:rPr lang="en-US" sz="{int(size*100)}" b="{int(bold)}">{fill(fg)}<a:latin typeface="Aptos"/></a:rPr><a:t>{safe(line)}</a:t></a:r><a:endParaRPr lang="en-US" sz="{int(size*100)}"/></a:p>')
            sp += '<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="t"><a:noAutofit/></a:bodyPr><a:lstStyle/>'+''.join(paragraphs)+'</p:txBody>'
        shapes.append(sp+'</p:sp>')
    def txt(x,y,w,h,v,size=18,fg=ink,bold=False,align='l',name='Text'):
        shape(x,y,w,h,None,v,size,fg,bold,align,name)
    def wrap(v, width, max_lines):
        lines=textwrap.wrap(' '.join(str(v).split()),width=width,break_long_words=True,break_on_hyphens=False) or ['']
        if len(lines)>max_lines: lines=lines[:max_lines]; lines[-1]=lines[-1].rstrip('.,; ')+'…'
        return '\n'.join(lines)
    def end():
        slides.append(xml+f'<p:sld {ns}><p:cSld><p:spTree>{group}{"".join(shapes)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
        shapes.clear()
    def begin(title, sub=''):
        shape(0,0,960,540,paper); shape(0,0,960,70,navy); shape(0,70,960,4,teal)
        txt(38,19,884,43,title,29,white,True,name='Title')
        if sub: txt(38,84,884,21,sub,13,muted)
        shape(38,505,884,1,pale)
        txt(38,514,760,18,f'{wrap(m.company,70,1)}  |  {mlabel(m.cur)}  |  Source: MIS calculations',10,muted)
        txt(855,514,67,18,f'{len(slides)+1:02d}',10,muted,False,'r')
    unit = UNIT_LABEL[m.unit]
    amount = lambda v: _fmt_amt(v,m.scale,m.unit)
    def pct(v): return _fmt_pct(v)
    def delta(v): return ('+' if v>0 else '')+amount(v)
    def comparison(v): return green if v>0 else red if v<0 else muted
    def card(x,y,w,h,label,value,detail='',tone=teal):
        shape(x,y,w,h,pale); shape(x+1,y+1,w-2,h-2,white); shape(x,y,w,4,tone)
        txt(x+17,y+13,w-30,24,label,15,muted,True)
        txt(x+17,y+38,w-30,42,value,29,navy,True)
        if detail: txt(x+17,y+83,w-30,h-83,detail,12,tone)
    def table(headers,rows,widths,top=116,rowh=36,colors=None):
        x0=38; x=x0
        for j,(v,w) in enumerate(zip(headers,widths)):
            shape(x,top,w,33,navy); txt(x+8,top+8,w-16,20,v,13,white,True,'l' if j==0 else 'r'); x+=w
        for rowno,row in enumerate(rows):
            x=x0; y=top+33+rowno*rowh
            is_total=str(row[0]) in ('Gross Profit','EBITDA','Profit Before Tax','Profit After Tax','Net Working Capital','Net Debt')
            shape(x0,y,sum(widths),rowh,'E2F1F2' if is_total else white if rowno%2==0 else 'EAF0F5')
            if is_total: shape(x0,y,4,rowh,teal)
            for j,(v,w) in enumerate(zip(row,widths)):
                fg=colors[rowno][j] if colors else ink
                txt(x+8,y+8,w-16,rowh-7,str(v),14,fg,j==0 or is_total,'l' if j==0 else 'r'); x+=w
    # Cover — restrained corporate typography and a clean accent panel.
    shape(0,0,960,540,navy); shape(730,0,230,540,'164A61'); shape(730,0,7,540,teal)
    shape(48,82,72,5,'4EBDB5')
    txt(48,110,657,105,wrap(m.company,34,2),35,white,True,name='Title')
    txt(48,230,660,62,'Board MIS Pack',48,white,True)
    txt(48,305,650,34,f'{m.cur.strftime("%B %Y")} | {m.fy}',22,'C1DDE4')
    shape(48,390,645,1,'3E6175')
    txt(48,408,650,30,'Management reporting',17,'C1DDE4')
    txt(48,480,650,22,'Review draft',13,'C1DDE4')
    txt(750,415,190,30,m.cur.strftime('%b').upper(),24,'B1DFDD',True,'ctr')
    txt(750,445,190,50,str(m.cur.year),34,white,True,'ctr'); end()
    # KPI dashboard
    begin('Financial performance at a glance',f'Year to date through {mlabel(m.cur)}  |  Amounts in {unit}')
    y=m.pl_ytd
    metrics=['Revenue from Operations','Gross Profit','EBITDA','Profit After Tax']
    for i,k in enumerate(metrics):
        r=y.loc[k]; d=r['Var vs Budget']; label='Revenue' if i==0 else k
        card(38+(i%2)*450,115+(i//2)*122,434,111,label,amount(r['Actual']),f'{delta(d)} vs budget ({pct(r["Var % Budget"])})',comparison(d))
    rr=m.ratios_all.loc[m.cur]
    card(38,365,284,122,'YTD EBITDA margin',pct(rr['YTD EBITDA Margin %']), 'Actual YTD margin')
    card(338,365,284,122,'Cash and bank',amount(m.bs_cur['Cash & Bank']), 'Period-end balance')
    card(638,365,284,122,'Current ratio',f'{rr["Current Ratio"]:.2f}x' if pd.notna(rr['Current Ratio']) else 'n/a','Period-end liquidity'); end()
    # P&L snapshots, month and YTD
    for title,frame in [('Monthly profit and loss',m.pl_month),('Year-to-date profit and loss',m.pl_ytd)]:
        begin(title,f'{mlabel(m.cur)}  |  Amounts in {unit}; favourable variance positive')
        lines=['Revenue from Operations','Cost of Goods Sold','Gross Profit','Total Operating Expenses','EBITDA','Finance Cost','Profit Before Tax','Profit After Tax']
        rows=[]; cols=[]
        for k in lines:
            r=frame.loc[k]; v=r['Var vs Budget']
            rows.append([k,amount(r['Actual']),amount(r['Budget']),amount(r['Prior Year']) if m.has_py else 'n/a',delta(v),pct(r['Var % Budget'])]); cols.append([ink,ink,ink,ink,comparison(v),comparison(v)])
        table(['P&L line','Actual','Budget','Prior year','Var vs bud.','Var %'],rows,[250,122,122,140,131,119],top=112,rowh=42,colors=cols); end()
    # Trend: editable native shapes and labels, common baseline and scale
    begin('Monthly revenue trend',f'Actual and budget by month  |  {unit}')
    shape(38,112,884,345,white)
    t=m.trend; series=[('Actual','Revenue - Actual',teal),('Budget','Revenue - Budget','9DB8C6')]
    vals=[float(v/m.scale) for _,k,_ in series for v in t[k]]; low=min(0,min(vals)); high=max(0,max(vals)); span=high-low or 1
    left,top,w,h=99,145,797,278
    def yval(v): return top+(high-v)/span*h
    for j in range(5):
        v=low+span*j/4; yy=yval(v); shape(left,yy,w,0.8,pale); txt(43,yy-8,48,18,f'{v:,.0f}',10,muted,False,'r')
    base=yval(0); step=w/len(t); bw=min(21,step*.30)
    for i,(dt,row) in enumerate(t.iterrows()):
        mid=left+step*(i+.5)
        for j,(_,key,col) in enumerate(series):
            yy=yval(float(row[key]/m.scale)); shape(mid+(j-1)*bw,min(base,yy),bw-1,max(1,abs(base-yy)),col)
        txt(mid-step/2,431,step,20,mlabel(dt),10,muted,False,'ctr')
    for j,(lbl,_,col) in enumerate(series):
        shape(690+j*110,113,12,12,col); txt(708+j*110,110,92,20,lbl,12,ink)
    txt(38,469,884,22,f'YTD revenue: {amount(y.loc["Revenue from Operations","Actual"])} actual vs {amount(y.loc["Revenue from Operations","Budget"])} budget',15,navy,True); end()
    # Balance sheet and working capital indicators
    begin('Liquidity and working capital',f'Period-end balances in {unit}; efficiency ratios in days')
    keys=['Cash & Bank','Trade Receivables','Inventory','Trade Payables','Net Working Capital','Net Debt']
    rows=[[k,amount(m.bs_cur[k]),amount(m.bs_py_end[k]) if m.bs_py_end is not None else 'n/a'] for k in keys]
    table(['Balance sheet measure','Current',m.py_end_label if m.has_py else 'Prior FY end'],rows,[390,247,247],top=112,rowh=35)
    for i,k in enumerate(['Debtor Days','Inventory Days','Creditor Days']):
        vv=rr[k]; card(38+i*300,370,284,117,k,f'{vv:.1f}' if pd.notna(vv) else 'n/a','days')
    end()
    # Ratio scorecard
    begin('Financial ratios and operating efficiency',f'Current month, previous month and same month prior year')
    def fmt_ratio(r,v):
        if pd.isna(v): return 'n/a'
        return pct(v) if r['unit']=='pct' else f'{v:.2f}x' if r['unit']=='x' else f'{v:.1f}' if r['unit']=='days' else amount(v)
    rows=[]; cc=[]
    for r in m.ratio_rows:
        a=r['assessment']; rows.append([r['name'],fmt_ratio(r,r['current']),fmt_ratio(r,r['prior_month']),fmt_ratio(r,r['prior_year_month']),a]); cc.append([ink,ink,ink,ink,green if a=='Improving' else red if a=='Worsening' else muted])
    table(['KPI','Current','Prior month','Same month PY','Assessment'],rows,[264,137,137,168,178],top=110,rowh=31,colors=cc); end()
    # Largest material variances by period; no unverified commentary in exhibits
    for period in ('Month','YTD'):
        begin(f'{period} material variances',f'Largest absolute budget variances in {unit}; both materiality thresholds applied')
        v=m.variances
        if v.empty or not (v['period']==period).any():
            txt(58,157,840,70,'No material variances exceeded the selected thresholds.',24,navy,True)
        else:
            records=v[v['period']==period].assign(magnitude=lambda f:f['var'].abs()).sort_values('magnitude',ascending=False).head(8)
            rows=[]; cc=[]
            for _,r in records.iterrows():
                rows.append([r['line'],amount(r['actual']),amount(r['budget']),delta(r['var']),pct(r['var_pct'])]); cc.append([ink,ink,ink,comparison(r['var']),comparison(r['var'])])
            table(['Line item','Actual','Budget','Var vs budget','Var %'],rows,[320,141,141,151,131],top=112,rowh=42,colors=cc)
        end()
    # Executive commentary and watch list: use verified template if numeric flags exist.
    c=template_commentary(build_payload(m)) if meta.get('issues') else commentary
    src='Rule-based template (numeric review required)' if meta.get('issues') else meta.get('source','Rule-based template')
    begin('Executive highlights',f'Commentary: {wrap(src,90,1)}')
    items=c.get('executive_highlights',[])[:5]
    for i,item in enumerate(items):
        yy=115+i*74; shape(38,yy,884,65,white); shape(38,yy,5,65,teal); txt(55,yy+9,850,53,wrap(item,108,3),16,ink)
    end()
    begin('Management watch list','Suggested actions for discussion; review the Excel pack for complete commentary')
    items=c.get('watch_list',[])[:4]
    for i,item in enumerate(items):
        yy=112+i*94; shape(38,yy,884,86,white); shape(38,yy,5,86,teal)
        txt(52,yy+8,235,68,wrap(item.get('item',''),28,3),17,navy,True)
        txt(300,yy+8,610,72,wrap(item.get('why_it_matters','')+' Action: '+item.get('suggested_action',''),86,4),14,ink)
    end()
    # Assemble a self-contained PowerPoint package. The theme is the default DrawingML theme
    # from the Excel workbook; all slides declare their own colours and font explicitly.
    reltype='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
    def rels(entries):
        return xml+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Id="{i}" Type="{reltype+t}" Target="{target}"/>' for i,t,target in entries)+'</Relationships>'
    cm='<p:clrMap accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" bg1="lt1" bg2="lt2" folHlink="folHlink" hlink="hlink" tx1="dk1" tx2="dk2"/>'
    types={'/ppt/presentation.xml':'presentation.main+xml','/ppt/slideMasters/slideMaster1.xml':'slideMaster+xml','/ppt/slideLayouts/slideLayout1.xml':'slideLayout+xml'}
    types.update({f'/ppt/slides/slide{i}.xml':'slide+xml' for i in range(1,len(slides)+1)})
    ct=xml+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'+''.join(f'<Override PartName="{k}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.{v}"/>' for k,v in types.items())+'</Types>'
    ids=''.join(f'<p:sldId id="{255+i}" r:id="rId{i+1}"/>' for i in range(1,len(slides)+1))
    pres=xml+f'<p:presentation {ns}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000" type="screen16x9"/><p:notesSz cx="6858000" cy="9144000"/><p:defaultTextStyle/></p:presentation>'
    master=xml+f'<p:sldMaster {ns}><p:cSld name="MIS master"><p:spTree>{group}</p:spTree></p:cSld>{cm}<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>'
    layout=xml+f'<p:sldLayout {ns} type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{group}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
    with zipfile.ZipFile(io.BytesIO(workbook_bytes)) as wb: theme=wb.read('xl/theme/theme1.xml')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for path,content in {'[Content_Types].xml':ct,'_rels/.rels':rels([('rId1','officeDocument','ppt/presentation.xml')]),'ppt/presentation.xml':pres,'ppt/_rels/presentation.xml.rels':rels([('rId1','slideMaster','slideMasters/slideMaster1.xml')]+[(f'rId{i+1}','slide',f'slides/slide{i}.xml') for i in range(1,len(slides)+1)]),'ppt/slideMasters/slideMaster1.xml':master,'ppt/slideMasters/_rels/slideMaster1.xml.rels':rels([('rId1','slideLayout','../slideLayouts/slideLayout1.xml'),('rId2','theme','../theme/theme1.xml')]),'ppt/slideLayouts/slideLayout1.xml':layout,'ppt/slideLayouts/_rels/slideLayout1.xml.rels':rels([('rId1','slideMaster','../slideMasters/slideMaster1.xml')]),'ppt/theme/theme1.xml':theme}.items(): z.writestr(path,content)
        for i,s in enumerate(slides,1):
            z.writestr(f'ppt/slides/slide{i}.xml',s); z.writestr(f'ppt/slides/_rels/slide{i}.xml.rels',rels([('rId1','slideLayout','../slideLayouts/slideLayout1.xml')]))
    return out.getvalue()




def _apply_dashboard_theme(st):
    st.markdown('''<style>
    :root { --mis-navy:#102C46; --mis-teal:#007F83; --mis-ink:#243B53; --mis-muted:#64788A; --mis-border:#DCE5EC; }
    .stApp { background:#F3F7FA; color:var(--mis-ink); }
    [data-testid="stHeader"] { background:rgba(243,247,250,.95); }
    [data-testid="stSidebar"] { background:#FFFFFF; border-right:1px solid #DCE5EC; }
    [data-testid="stSidebarContent"] { padding-top:1.5rem; }
    [data-testid="stSidebar"] h2 { font-size:1.12rem; color:var(--mis-navy); }
    [data-testid="stSidebar"] h3 { color:var(--mis-navy); font-size:1rem; margin-top:.25rem; }
    .block-container { padding:1.4rem 2.5rem 3.5rem; max-width:1500px; }
    .mis-hero { background:linear-gradient(116deg,#102C46 0%,#17465C 75%,#006E73 100%); border-radius:18px; padding:29px 34px; color:#FFFFFF; box-shadow:0 7px 24px rgba(16,44,70,.10); display:flex; gap:24px; justify-content:space-between; align-items:center; }
    .mis-hero h1 { color:#FFFFFF!important; font-size:clamp(1.7rem,3vw,2.55rem); line-height:1.15; margin:0 0 8px; padding:0; font-weight:750; letter-spacing:-.035em; }
    .mis-hero p { color:#D8E6ED; font-size:.99rem; margin:0; max-width:660px; line-height:1.6; }
    .mis-hero-side { border-left:1px solid #ffffff44; padding-left:24px; min-width:165px; text-align:right; white-space:nowrap; }
    .mis-hero-side small { display:block; color:#BAD9DA; font-size:.77rem; }
    .mis-hero-side strong { display:block; color:#FFFFFF; font-size:1.05rem; margin-top:4px; }
    .mis-heading { display:flex; justify-content:space-between; align-items:end; margin:18px 0 8px; gap:15px; }
    .mis-heading h2 { color:var(--mis-navy)!important; padding:0; margin:0; font-size:1.43rem; font-weight:750; letter-spacing:-.02em; }
    .mis-heading span { color:var(--mis-muted); font-size:.82rem; text-align:right; }
    .mis-kpis { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:13px; margin:7px 0 14px; }
    .mis-kpi { min-width:0; border-radius:13px; background:#FFFFFF; border:1px solid var(--mis-border); border-top:4px solid var(--accent,#007F83); padding:16px 16px 13px; box-shadow:0 2px 8px rgba(16,44,70,.045); }
    .mis-kpi-label { color:#597083; font-size:.81rem; font-weight:650; letter-spacing:.01em; }
    .mis-kpi-value { color:var(--mis-navy); font-size:clamp(1.40rem,2.4vw,2.10rem); font-weight:750; margin:5px 0; line-height:1.2; font-variant-numeric:tabular-nums; overflow-wrap:anywhere; letter-spacing:-.035em; }
    .mis-kpi-note { color:#64788A; font-size:.75rem; line-height:1.45; overflow-wrap:anywhere; }
    .mis-kpi-note.good { color:#16745D; } .mis-kpi-note.bad { color:#B24140; }
    [data-testid="stVerticalBlockBorderWrapper"] { border-radius:15px; border-color:#DCE5EC!important; background:#FFFFFF; box-shadow:0 2px 8px rgba(16,44,70,.035); }
    [data-testid="stButton"] button,[data-testid="stDownloadButton"] button { border-radius:9px; font-weight:650; min-height:2.65rem; border-color:#C7D6E0; }
    [data-testid="stButton"] button[kind="primary"],[data-testid="stDownloadButton"] button[kind="primary"] { background:#007F83; color:white; border-color:#007F83; }
    [data-testid="stButton"] button[kind="primary"]:hover,[data-testid="stDownloadButton"] button[kind="primary"]:hover { background:#006A6D; border-color:#006A6D; }
    [data-testid="stDataFrame"] { border:1px solid #DCE5EC; border-radius:11px; overflow:hidden; }
    [data-baseweb="tab-list"] { gap:12px; background:#FFFFFF; border-radius:12px; padding:5px 8px; border:1px solid #DCE5EC; }
    [data-baseweb="tab"] { font-weight:600; padding:9px 13px; }
    [aria-selected="true"][data-baseweb="tab"] { color:#007F83; }
    [data-testid="stExpander"] { background:white; border-radius:12px; }
    @media (max-width:1150px) { .mis-kpis { grid-template-columns:repeat(2,minmax(0,1fr)); } }
    @media (max-width:640px) { .block-container { padding:1rem; } .mis-hero { padding:20px; display:block; } .mis-hero-side { border-left:0; border-top:1px solid #ffffff44; padding:12px 0 0; text-align:left; margin-top:12px; } .mis-heading { display:block; } .mis-kpis { gap:8px; } .mis-kpi { padding:10px; } .mis-kpi-value { font-size:1.3rem; } }
    @media (prefers-color-scheme:dark) { .mis-heading h2 { color:#102C46!important; } }
    </style>''',unsafe_allow_html=True)


def _dashboard_overview(st,m):
    from html import escape
    import altair as alt
    fmt=lambda x:_fmt_amt(x,m.scale,m.unit)
    unit=UNIT_LABEL[m.unit]
    y=m.pl_ytd; rr=m.ratios_all.loc[m.cur]
    def card(label,value,note,accent='#007F83',state=''):
        return f'<div class="mis-kpi" style="--accent:{accent}"><div class="mis-kpi-label">{escape(label)}</div><div class="mis-kpi-value">{escape(str(value))}</div><div class="mis-kpi-note {state}">{escape(note)}</div></div>'
    cards=[]
    for k,label in [('Revenue from Operations','Revenue · YTD'),('Gross Profit','Gross profit · YTD'),('EBITDA','EBITDA · YTD'),('Profit After Tax','PAT · YTD')]:
        r=y.loc[k]; v=r['Var vs Budget']; vp=r['Var % Budget']
        if pd.isna(vp): note=f'{fmt(v)} vs budget | % n/a'
        elif abs(v)<.01: note='On budget'
        else: note=f'{abs(vp)*100:.1f}% {"favourable" if v>0 else "adverse"} vs budget'
        cards.append(card(label,fmt(r['Actual']),note,'#007F83' if v>=0 else '#C35B56','good' if v>0 else 'bad' if v<0 else ''))
    cards.append(card('Cash and bank',fmt(m.bs_cur['Cash & Bank']),'Period-end balance','#3267A2'))
    cards.append(card('Net debt',fmt(m.bs_cur['Net Debt']),'Period-end balance','#3267A2'))
    cards.append(card('EBITDA margin · YTD',_fmt_pct(rr['YTD EBITDA Margin %']),'Profitability','#007F83'))
    cards.append(card('Current ratio',f'{rr["Current Ratio"]:.2f}x' if pd.notna(rr['Current Ratio']) else 'n/a','Liquidity','#3267A2'))
    st.markdown(f'<div class="mis-heading"><h2>{escape(m.company)} — Financial overview</h2><span>{escape(mlabel(m.cur))} | {escape(m.fy)} | {escape(unit)}</span></div><div class="mis-kpis">'+''.join(cards)+'</div>',unsafe_allow_html=True)
    columns=st.columns(2)
    t=m.trend.copy(); t['Month']=[mlabel(x) for x in t.index]; order=list(t['Month'])
    with columns[0]:
        with st.container(border=True):
            st.markdown('**Revenue trend**')
            fields=['Revenue - Actual','Revenue - Budget']+(['Revenue - Prior Year'] if m.has_py else [])
            d=t[['Month']+fields].melt('Month',var_name='Series',value_name='Revenue'); d['Revenue']/=m.scale; d['Series']=d['Series'].str.replace('Revenue - ','',regex=False)
            ch=alt.Chart(d).mark_line(point=True,strokeWidth=2.8).encode(x=alt.X('Month:N',sort=order,axis=alt.Axis(title=None,labelAngle=-35)), y=alt.Y('Revenue:Q',title=unit,scale=alt.Scale(zero=False)),color=alt.Color('Series:N',scale=alt.Scale(domain=['Actual','Budget','Prior Year'],range=['#007F83','#90A8BA','#D19B48']),legend=alt.Legend(orient='top',title=None)),tooltip=['Month','Series',alt.Tooltip('Revenue:Q',format=',.2f')]).properties(height=228)
            st.altair_chart(ch,width="stretch")
    with columns[1]:
        with st.container(border=True):
            st.markdown('**Monthly profitability**')
            d=t[['Month','Gross Margin %','EBITDA Margin %','PAT Margin %']].melt('Month',var_name='Margin',value_name='Rate')
            ch=alt.Chart(d).mark_line(point=True,strokeWidth=2.4).encode(x=alt.X('Month:N',sort=order,axis=alt.Axis(title=None,labelAngle=-35)),y=alt.Y('Rate:Q',axis=alt.Axis(format='.0%',title=None),scale=alt.Scale(zero=False)),color=alt.Color('Margin:N',scale=alt.Scale(domain=['Gross Margin %','EBITDA Margin %','PAT Margin %'],range=['#3267A2','#007F83','#D19B48']),legend=alt.Legend(orient='top',title=None)),tooltip=['Month','Margin',alt.Tooltip('Rate:Q',format='.1%')]).properties(height=228)
            st.altair_chart(ch,width="stretch")




def main() -> None:  # pragma: no cover - UI
    import streamlit as st

    st.set_page_config(page_title="Board MIS Pack Generator", page_icon="📊", layout="wide")
    _apply_dashboard_theme(st)
    st.markdown("""<div class="mis-hero"><div><h1>Board MIS Pack Generator</h1><p>Transform monthly trial balances into a board-ready financial reporting pack with verified calculations, KPI analysis and management commentary.</p></div><div class="mis-hero-side"><small>Report formats</small><strong>Excel + PowerPoint</strong></div></div>""",unsafe_allow_html=True)

    sb = st.sidebar
    sb.header("Reporting settings")
    company = sb.text_input("Company name", "Demo Company Pvt Ltd")
    period_box = sb.container()
    unit = sb.selectbox("Units", list(UNIT_SCALE), index=1)
    pct_thr = sb.number_input("Variance threshold (% of budget)", 0.0, 1000.0, 10.0, 0.5)
    abs_thr = sb.number_input("Variance threshold (₹ lakhs)", 0.0, 1_000_000.0, 5.0, 0.5)
    sb.caption("A variance is flagged as material only when BOTH thresholds are exceeded.")
    sb.divider()
    sb.subheader("AI commentary")
    provider = sb.selectbox("AI provider", list(PROVIDERS))
    pid = PROVIDERS[provider]["id"]
    model_name, api_key = "", ""
    if pid != "none":
        import hashlib
        api_key = sb.text_input("API key", type="password", key=f"apikey_{pid}", placeholder=PROVIDERS[provider]["key_hint"])
        fingerprint = hashlib.sha256(api_key.strip().encode()).hexdigest()
        list_key = f"available_models_{pid}"
        if sb.button("Load available models", key=f"load_models_{pid}"):
            try:
                with st.spinner("Retrieving models from the provider..."):
                    available = list_provider_models(pid, api_key.strip())
                if available:
                    st.session_state[list_key] = (fingerprint, available)
                    st.session_state.pop(f"selected_model_{pid}", None)
                    sb.success(f"Loaded {len(available)} model IDs.")
                else:
                    sb.warning("No compatible-looking models were returned. Use a suggested or custom model.")
            except Exception as exc:
                sb.error(_clean_error(exc, api_key))
        cached = st.session_state.get(list_key)
        live = bool(cached and cached[0] == fingerprint)
        choices = list(cached[1] if live else MODEL_CHOICES[pid])
        default = PROVIDERS[provider]["default_model"]
        if default in choices:
            choices.remove(default); choices.insert(0, default)
        choices.append("Custom model ID...")
        selection = sb.selectbox("Model", choices, key=f"selected_model_{pid}", help="Use Load available models to retrieve IDs visible to your API key. Suggested IDs may not be enabled for your account.")
        model_name = sb.text_input("Custom model ID", key=f"custom_model_{pid}", placeholder="Enter exact model ID").strip() if selection == "Custom model ID..." else selection
        sb.caption("Account model list" if live else "Suggested model list; refresh with your API key for current availability.")
        sb.caption("🔒 Used only for this session in memory. Never saved, logged or written to the Excel file. "
                   "Only computed figures are sent, not your ledger data.")
        if sb.button("Test connection"):
            if not api_key.strip():
                sb.warning("Enter an API key first.")
            else:
                with st.spinner("Testing connection..."):
                    try:
                        sb.success(ping_provider(pid, model_name, api_key))
                    except CommentaryError as exc:
                        sb.error(str(exc))
    else:
        sb.caption("No API needed. Commentary is built from fixed templates using the computed figures.")

    # ---------------------------------------------------------------- 1. data
    st.markdown('<div class="mis-heading"><h2>Data source</h2><span>Upload or use sample data</span></div>',unsafe_allow_html=True)
    source = st.radio("Data source", ["Use built-in dummy data", "Upload my Excel file"], horizontal=True, label_visibility="collapsed")
    data = None
    if source.startswith("Use"):
        c1, c2 = st.columns(2)
        months_actual = c1.slider("Months of actual data", 3, 12, 12)
        seed = c2.number_input("Random seed", value=42, step=1)
        key = (int(seed), int(months_actual))
        if st.session_state.get("dummy_key") != key:
            st.session_state["dummy_key"], st.session_state["dummy"] = key, clean_input(generate_dummy_data(*key))
        data = st.session_state["dummy"]
        st.download_button("⬇ Download this dummy data as an Excel input file", build_input_workbook(data), "dummy_input_data.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.caption("Generic mid-size company, about ₹60 crore revenue. It has planted talking points (a one-off fee, rising debtor days, "
                   "a margin squeeze) so the commentary has something to say.")
    else:
        st.download_button("⬇ Download input template", build_input_workbook(generate_dummy_data(), sample_rows=3), "MIS_input_template.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        up = st.file_uploader("Upload your input workbook (.xlsx)", type=["xlsx"])
        if up is None:
            st.info("Download the template, fill in your own data (dummy or anonymised for demos), then upload it here.")
            return
        try:
            data = load_input_workbook(up)
        except InputError as exc:
            st.error(str(exc))
            return

    rep = validate_inputs(data)
    for e in rep.errors:
        st.error(e)
    if rep.errors:
        return
    for e in rep.soft_errors:
        st.error(e)
    if rep.soft_errors:
        st.dataframe(rep.tb_diffs, hide_index=True)
        if not st.checkbox("Proceed anyway (the pack will not tie out; not recommended)"):
            return
    for w in rep.warnings:
        st.warning(w)
    if not rep.unmapped.empty:
        with st.expander(f"Unmapped ledgers ({len(rep.unmapped)})"):
            st.dataframe(rep.unmapped, hide_index=True)
    if not rep.errors and not rep.soft_errors:
        st.success("Validation passed: mapping complete, trial balances tally, months are consecutive.")

    months = [pd.Timestamp(x) for x in sorted(data["Actual_TB"]["Month"].unique())]
    with period_box:
        cur = st.selectbox("Reporting month", months, index=len(months) - 1, format_func=mlabel)
        st.caption(f"Financial year: {fy_label(fy_start_year(cur))}")

    try:
        model = build_model(data, Settings(company, cur, unit, pct_thr, abs_thr))
    except InputError as exc:
        st.error(str(exc))
        return
    except Exception:  # noqa: BLE001
        logger.exception("Model build failed")
        st.error("The pack could not be calculated from this data. Check the mapping and the month columns, then try again.")
        return
    if model.checks["bs_max_diff"] > 1:
        st.warning(f"The balance sheet does not balance (largest difference ₹{model.checks['bs_max_diff']:,.0f}). Check the mapping and the Reserves ledger.")

    # ---------------------------------------------------------------- 2. preview
    _dashboard_overview(st,model)
    st.markdown('<div class="mis-heading"><h2>Financial statements and analysis</h2><span>Review the calculated results before export</span></div>',unsafe_allow_html=True)
    st.caption(f"Amounts in {UNIT_LABEL[unit]}. Variances: favourable positive, adverse in minus. ● = material variance.")
    tabs = st.tabs([f"P&L {mlabel(cur)}", "P&L YTD", "Balance sheet", "Ratios", "Material variances"])
    with tabs[0]:
        st.dataframe(_pl_preview(model.pl_month, model), height=550)
    with tabs[1]:
        st.dataframe(_pl_preview(model.pl_ytd, model), height=550)
    with tabs[2]:
        keys = ["Share Capital", "Reserves & Surplus", "Total Equity", "Term Loan", "Working Capital Loan", "Trade Payables",
                "Other Current Liabilities", "Provisions", "Total Equity & Liabilities", "Fixed Assets (Net)", "Inventory",
                "Trade Receivables", "Cash & Bank", "Other Current Assets", "Total Assets", "Net Working Capital", "Net Debt"]
        bs = pd.DataFrame({f"As at {mlabel(cur)}": [_fmt_amt(model.bs_cur[k], model.scale, unit) for k in keys]}, index=keys)
        if model.bs_py_end is not None:
            bs[f"As at {model.py_end_label}"] = [_fmt_amt(model.bs_py_end[k], model.scale, unit) for k in keys]
        st.dataframe(bs, height=520)
    with tabs[3]:
        st.dataframe(_ratio_preview(model))
    with tabs[4]:
        if model.variances.empty:
            st.info("No variance exceeded both thresholds.")
        else:
            v = model.variances
            st.dataframe(pd.DataFrame({"ID": v["id"], "Period": v["period"], "Line item": v["line"],
                                       "Actual": v["actual"].map(lambda x: _fmt_amt(x, model.scale, unit)),
                                       "Budget": v["budget"].map(lambda x: _fmt_amt(x, model.scale, unit)),
                                       "Variance": v["var"].map(lambda x: _fmt_amt(x, model.scale, unit)),
                                       "Var %": v["var_pct"].map(_fmt_pct)}), hide_index=True)

    # ---------------------------------------------------------------- 3. generate
    st.markdown('<div class="mis-heading"><h2>Generate board pack</h2><span>Excel workbook and optional presentation</span></div>',unsafe_allow_html=True)
    include_ppt = st.checkbox("Generate PowerPoint board presentation (.pptx) alongside Excel", value=True)
    data_signature = tuple(int(pd.util.hash_pandas_object(data[k], index=True).sum()) for k in SHEET_COLS)
    sig = (company, cur, unit, pct_thr, abs_thr, provider, model_name, source, data_signature, include_ppt)
    if st.button("Generate Board Pack", type="primary", width="stretch"):
        with st.spinner("Writing commentary and building the board outputs..."):
            payload = build_payload(model)
            commentary, meta = generate_commentary(provider, model_name, api_key, payload)
            xlsx = build_workbook(model, commentary, meta)
            pptx, ppt_error = None, None
            if include_ppt:
                try:
                    pptx = build_presentation(model, commentary, meta, xlsx)
                except Exception as exc:
                    logger.exception("PowerPoint generation failed")
                    ppt_error = f"{type(exc).__name__}: PowerPoint could not be generated. Excel is still available."
        safe = re.sub(r"[^A-Za-z0-9]+", "_", company).strip("_") or "Company"
        st.session_state["pack"] = {"sig": sig, "xlsx": xlsx, "pptx": pptx, "ppt_error": ppt_error, "commentary": commentary, "meta": meta,
                                    "name": f"Board_MIS_Pack_{safe}_{cur.strftime('%b-%Y')}.xlsx"}
    pack = st.session_state.get("pack")
    if pack and pack["sig"] != sig:
        st.info("Settings changed since the last pack was generated. Click Generate again to refresh.")
    elif pack:
        meta = pack["meta"]
        if meta["fallback_reason"]:
            st.warning(f"AI commentary was not used: {meta['fallback_reason']} Rule-based commentary was used instead.")
        st.success(f"Pack ready. Commentary source: {meta['source']}.")
        if meta["issues"]:
            st.warning("Some figures in the commentary could not be matched to the computed data and are marked ⚠ in the workbook: " +
                       "; ".join(f"{i['where']} ({', '.join(i['figures'])})" for i in meta["issues"]))
        export_cols=st.columns(2)
        with export_cols[0]:
            st.download_button("Download Excel board pack (.xlsx)", pack["xlsx"], pack["name"],
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary", width="stretch")
        if pack.get("ppt_error"):
            st.error(pack["ppt_error"])
        if pack.get("pptx"):
            with export_cols[1]:
                st.download_button("Download PowerPoint (.pptx)", pack["pptx"], pack["name"].removesuffix(".xlsx")+".pptx",
                                   "application/vnd.openxmlformats-officedocument.presentationml.presentation", type="primary", width="stretch")
        with st.expander("Executive highlights (preview)", expanded=True):
            for h in pack["commentary"]["executive_highlights"]:
                st.markdown(f"- {h}")
        with st.expander("Watch-list (preview)"):
            for w in pack["commentary"]["watch_list"]:
                st.markdown(f"**{w['item']}**: {w['why_it_matters']} *Action:* {w['suggested_action']}")
    st.caption("Draft output. Commentary must be reviewed by a Chartered Accountant before it goes to the board.")


# =====================================================================================
# 10. SELF-CHECKS (python app.py --selftest)
# =====================================================================================
def run_self_checks() -> None:
    import zipfile

    data = clean_input(generate_dummy_data(42, 12))
    rep = validate_inputs(data)
    assert not rep.errors and not rep.soft_errors, (rep.errors, rep.soft_errors)
    for k in ("Actual_TB", "PriorYear_TB"):  # 1. trial balances tally
        g = data[k].groupby("Month")[["Debit", "Credit"]].sum()
        assert (g["Debit"] - g["Credit"]).abs().max() < 1, f"{k} does not tally"
    m = build_model(data, Settings())
    assert m.checks["bs_max_diff"] < 1, "balance sheet does not balance"  # 2. balance sheet balances
    t = variance_table(pd.Series({"Revenue from Operations": 110.0, "Cost of Goods Sold": 70.0}),
                       pd.Series({"Revenue from Operations": 100.0, "Cost of Goods Sold": 60.0}),
                       pd.Series({"Revenue from Operations": 90.0, "Cost of Goods Sold": 50.0}), abs_thr=5, pct_thr=5)
    assert t.loc["Revenue from Operations", "Var vs Budget"] == 10 and t.loc["Cost of Goods Sold", "Var vs Budget"] == -10  # 3. sign logic
    assert bool(t.loc["Revenue from Operations", "Material"]) and bool(t.loc["Cost of Goods Sold", "Material"])
    y = m.pl_ytd
    assert abs(y.loc["EBITDA", "Actual"] - (y.loc["Gross Profit", "Actual"] - y.loc["Total Operating Expenses", "Actual"])) < 1e-6
    assert abs(y.loc["Profit After Tax", "Actual"] - m.act["Profit After Tax"].sum()) < 1e-6
    bridge = (y.loc["EBITDA", "Budget"] + y.loc["Revenue from Operations", "Var vs Budget"] + y.loc["Cost of Goods Sold", "Var vs Budget"]
              + sum(y.loc[h, "Var vs Budget"] for h in OPEX_HEADS))
    assert abs(bridge - y.loc["EBITDA", "Actual"]) < 1e-6, "EBITDA bridge does not reconcile"
    p = build_payload(m)
    c, meta = generate_commentary("None (rule-based template)", "", "", p)
    assert meta["issues"] == [], meta["issues"]  # template quotes only verified figures
    assert len(c["line_commentary"]) == len(m.variances)
    allowed: list[float] = []
    _numbers_in(p, allowed)
    assert unverified_figures("Revenue rose 123.45 lakhs", np.array(sorted(set(allowed)))) == ["123.45"]  # 4. verifier catches invented numbers
    assert parse_json_reply('```json\n{"a": 1}\n```') == {"a": 1}
    x = build_workbook(m, c, meta)
    assert zipfile.ZipFile(io.BytesIO(x)).testzip() is None
    from xml.etree import ElementTree as ET
    ppt = build_presentation(m, c, meta, x)
    with zipfile.ZipFile(io.BytesIO(ppt)) as pz:
        assert pz.testzip() is None
        assert len([f for f in pz.namelist() if re.fullmatch(r"ppt/slides/slide[0-9]+\.xml", f)]) == 11
        for f in pz.namelist():
            if f.endswith((".xml", ".rels")):
                ET.fromstring(pz.read(f))
    m5 = build_model(clean_input(generate_dummy_data(7, 5)), Settings(unit="Crores"))  # partial year, other units
    assert mlabel(m5.cur) == "Aug-25" and build_workbook(m5, *generate_commentary("None (rule-based template)", "", "", build_payload(m5)))
    bad = {k: v.copy() for k, v in data.items()}
    bad["Actual_TB"].loc[0, "Debit"] += 5000
    assert validate_inputs(bad).soft_errors, "unbalanced TB not detected"
    bad2 = {k: v.copy() for k, v in data.items()}
    bad2["Mapping"] = bad2["Mapping"].iloc[1:].reset_index(drop=True)
    assert not validate_inputs(bad2).unmapped.empty, "unmapped ledger not detected"
    _, meta2 = generate_commentary("Claude (Anthropic)", "x", "", p)
    assert meta2["fallback_reason"] and "fallback" in meta2["source"]  # no key -> graceful fallback
    print("All self-checks passed.")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        run_self_checks()
    else:
        main()
