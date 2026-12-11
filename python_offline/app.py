"""
FinLedger MIS — Offline Python Application (Streamlit)
ICAI AICA Level-2 Capstone Project

Run locally / offline:
    pip install -r requirements.txt
    streamlit run app.py
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
from datetime import date
from typing import Dict, List, Optional, Tuple

if __name__ == "__main__":
    import importlib.util

    missing = [
        pkg for pkg in ("streamlit", "pandas", "openpyxl", "plotly")
        if importlib.util.find_spec(pkg) is None
    ]
    if missing:
        print(
            "Missing required Python packages: "
            + ", ".join(missing)
            + "\nPlease run:\n    pip install -r requirements.txt"
        )
        sys.exit(1)

    if os.environ.get("_FINLEDGER_BOOTSTRAPPED") != "1":
        get_ctx = None
        for mod_path in (
            "streamlit.runtime.scriptrunner_utils.script_run_context",
            "streamlit.runtime.scriptrunner",
        ):
            try:
                mod = __import__(mod_path, fromlist=["get_script_run_ctx"])
                get_ctx = getattr(mod, "get_script_run_ctx", None)
                if get_ctx is not None:
                    break
            except Exception:
                continue

        is_in_streamlit = False
        try:
            if get_ctx is not None:
                is_in_streamlit = get_ctx() is not None
            else:
                import streamlit as _st_check
                is_in_streamlit = bool(getattr(_st_check, "runtime", None) and _st_check.runtime.exists())
        except Exception:
            is_in_streamlit = False

        if not is_in_streamlit:
            env = os.environ.copy()
            env["_FINLEDGER_BOOTSTRAPPED"] = "1"
            subprocess.run(
                [sys.executable, "-m", "streamlit", "run", os.path.abspath(__file__)],
                env=env,
                check=False,
            )
            sys.exit(0)

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

try:
    from fpdf import FPDF
    HAS_FPDF = True
except ImportError:
    FPDF = None  # type: ignore[assignment]
    HAS_FPDF = False

# ---------------------------------------------------------------------------
# Page Config & Mint / White / Sky-Blue Theme CSS
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="FinLedger MIS — ICAI AICA Level-2 Capstone (Offline)",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
.stApp {
    background: linear-gradient(135deg, #f2fbf6 0%, #ffffff 50%, #eef6ff 100%);
    color: #0f2926;
}
[data-testid="stSidebar"] {
    background-color: #ffffff;
    border-right: 1px solid #d5e7e1;
}
.mis-card {
    background-color: #ffffff;
    border: 1px solid #d5e7e1;
    border-radius: 12px;
    padding: 16px 18px;
    margin-bottom: 12px;
}
.mis-kpi-mint {
    background-color: #f4fbf8;
    border: 1px solid #d5e7e1;
    border-radius: 12px;
    padding: 14px 16px;
}
.mis-kpi-blue {
    background-color: #f3f8ff;
    border: 1px solid #c7def8;
    border-radius: 12px;
    padding: 14px 16px;
}
.mis-kpi-label {
    font-size: 12px;
    color: #475569;
    font-weight: 500;
}
.mis-kpi-value {
    font-size: 22px;
    font-weight: 700;
    color: #0f2926;
    font-variant-numeric: tabular-nums;
    margin-top: 4px;
}
.mis-kpi-sub-fav {
    font-size: 12px;
    font-weight: 600;
    color: #047857;
    margin-top: 6px;
}
.mis-kpi-sub-unfav {
    font-size: 12px;
    font-weight: 600;
    color: #dc2626;
    margin-top: 6px;
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Constants & Schedule III Taxonomy
# ---------------------------------------------------------------------------
FISCAL_MONTHS: List[str] = [
    "Apr", "May", "Jun", "Jul", "Aug", "Sep",
    "Oct", "Nov", "Dec", "Jan", "Feb", "Mar",
]

ACCOUNT_GROUPS: List[str] = [
    "Revenue from Operations",
    "Other Income",
    "Cost of Materials & Direct Expenses",
    "Employee Benefit Expenses",
    "Operating & Admin Expenses",
    "Finance Costs",
    "Depreciation & Amortization",
    "Tax Expense",
    "Share Capital",
    "Reserves & Surplus",
    "Long-Term Borrowings",
    "Short-Term Borrowings",
    "Trade Payables",
    "Other Current Liabilities",
    "Property, Plant & Equipment",
    "Intangible Assets & CWIP",
    "Non-Current Investments",
    "Inventories",
    "Trade Receivables",
    "Cash & Cash Equivalents",
    "Other Current Assets",
]

PNL_HEADS: List[Tuple[str, str, str]] = [
    ("Revenue from Operations", "Revenue from Operations", "Income"),
    ("Other Income", "Other Income", "Income"),
    ("Cost of Materials & Direct Expenses", "Cost of Materials & Direct Expenses", "Expense"),
    ("Employee Benefit Expenses", "Employee Benefit Expenses", "Expense"),
    ("Operating & Admin Expenses", "Operating & Admin Expenses", "Expense"),
    ("Finance Costs", "Finance Costs", "Expense"),
    ("Depreciation & Amortization", "Depreciation & Amortization", "Expense"),
    ("Tax Expense", "Tax Expense", "Expense"),
]

SEASONALITY_CURVE: Dict[str, float] = {
    "Apr": 0.072, "May": 0.076, "Jun": 0.081, "Jul": 0.078,
    "Aug": 0.082, "Sep": 0.088, "Oct": 0.095, "Nov": 0.092,
    "Dec": 0.089, "Jan": 0.081, "Feb": 0.079, "Mar": 0.097,
}

MFG_ACTUAL_WEIGHTS = [0.071, 0.074, 0.082, 0.077, 0.081, 0.091, 0.098, 0.094, 0.088, 0.079, 0.076, 0.089]
MFG_BUDGET_WEIGHTS = [0.075, 0.078, 0.082, 0.080, 0.082, 0.086, 0.090, 0.089, 0.086, 0.082, 0.082, 0.088]
SAAS_WEIGHTS = [0.070, 0.073, 0.077, 0.079, 0.082, 0.085, 0.087, 0.088, 0.090, 0.089, 0.088, 0.092]
FLAT_WEIGHTS = [1.0] * 12


def distribute_by_weights(annual_amount: float, weights: List[float]) -> Dict[str, float]:
    total_w = sum(weights)
    result: Dict[str, float] = {}
    running = 0.0
    for idx, month in enumerate(FISCAL_MONTHS):
        if idx == len(FISCAL_MONTHS) - 1:
            result[month] = round(annual_amount - running)
        else:
            val = round((annual_amount * weights[idx]) / total_w)
            result[month] = val
            running += val
    return result


# ---------------------------------------------------------------------------
# Sample Datasets (100% Balanced Trial Balances)
# ---------------------------------------------------------------------------
def build_apex_dataset() -> Tuple[pd.DataFrame, pd.DataFrame]:
    rows = [
        ("4001", "Domestic Sales - Precision Components", "Revenue from Operations", 0, 98500000, MFG_ACTUAL_WEIGHTS),
        ("4002", "Export Sales - Auto Assemblies", "Revenue from Operations", 0, 26500000, [0.065, 0.07, 0.08, 0.085, 0.08, 0.095, 0.1, 0.095, 0.09, 0.08, 0.075, 0.085]),
        ("4101", "Interest Income on Fixed Deposits", "Other Income", 0, 1450000, FLAT_WEIGHTS),
        ("4102", "Scrap & By-Product Realisation", "Other Income", 0, 950000, MFG_ACTUAL_WEIGHTS),
        ("5001", "Raw Material Consumed (Steel & Alloys)", "Cost of Materials & Direct Expenses", 56400000, 0, MFG_ACTUAL_WEIGHTS),
        ("5002", "Power, Fuel & Factory Consumables", "Cost of Materials & Direct Expenses", 8200000, 0, MFG_ACTUAL_WEIGHTS),
        ("5003", "Sub-Contracting & Job Work Charges", "Cost of Materials & Direct Expenses", 4600000, 0, MFG_ACTUAL_WEIGHTS),
        ("5101", "Salaries, Wages & Bonus", "Employee Benefit Expenses", 16800000, 0, [0.078, 0.078, 0.08, 0.08, 0.08, 0.082, 0.11, 0.085, 0.082, 0.081, 0.081, 0.083]),
        ("5102", "PF, ESIC & Staff Welfare Expenses", "Employee Benefit Expenses", 1950000, 0, FLAT_WEIGHTS),
        ("5201", "Factory & Warehouse Rent", "Operating & Admin Expenses", 3600000, 0, FLAT_WEIGHTS),
        ("5202", "Freight, Logistics & Dispatch Costs", "Operating & Admin Expenses", 4100000, 0, MFG_ACTUAL_WEIGHTS),
        ("5203", "Repairs, Maintenance & Quality Testing", "Operating & Admin Expenses", 2350000, 0, [0.07, 0.07, 0.09, 0.08, 0.08, 0.09, 0.08, 0.08, 0.1, 0.08, 0.08, 0.1]),
        ("5204", "Legal, Audit & IT Systems Expenses", "Operating & Admin Expenses", 1850000, 0, FLAT_WEIGHTS),
        ("5301", "Interest on Term Loan & Cash Credit", "Finance Costs", 2850000, 0, FLAT_WEIGHTS),
        ("5401", "Depreciation on Plant & Machinery", "Depreciation & Amortization", 4950000, 0, FLAT_WEIGHTS),
        ("5501", "Current & Deferred Income Tax Provision", "Tax Expense", 4920000, 0, MFG_ACTUAL_WEIGHTS),
        ("2001", "Equity Share Capital (15,00,000 Shares @ Rs.10)", "Share Capital", 0, 15000000, None),
        ("2002", "Opening Retained Earnings & General Reserve", "Reserves & Surplus", 0, 22400000, None),
        ("2101", "HDFC Term Loan (Secured)", "Long-Term Borrowings", 0, 14500000, None),
        ("2201", "Working Capital Cash Credit Facility", "Short-Term Borrowings", 0, 6800000, None),
        ("2202", "Sundry Creditors (Trade Payables)", "Trade Payables", 0, 13200000, None),
        ("2203", "GST Payable, TDS & Accrued Expenses", "Other Current Liabilities", 0, 4180000, None),
        ("1001", "Land, Factory Building & CNC Machinery (WDV)", "Property, Plant & Equipment", 42500000, 0, None),
        ("1002", "ERP Software & Capital WIP", "Intangible Assets & CWIP", 3400000, 0, None),
        ("1003", "Long-Term Sovereign & Mutual Fund Reserves", "Non-Current Investments", 4500000, 0, None),
        ("1101", "Closing Inventories (RM, WIP & FG)", "Inventories", 14600000, 0, None),
        ("1102", "Sundry Debtors (Trade Receivables)", "Trade Receivables", 16850000, 0, None),
        ("1103", "HDFC Current A/c & Liquid FDs", "Cash & Cash Equivalents", 6460000, 0, None),
        ("1104", "Input GST Credit & Prepaid Advances", "Other Current Assets", 2600000, 0, None),
    ]
    records = []
    for code, name, grp, dr, cr, w in rows:
        rec = {"Account Code": code, "Ledger Name": name, "Schedule III Group": grp, "Debit": float(dr), "Credit": float(cr)}
        if w is not None:
            dist = distribute_by_weights(float(cr if cr > dr else dr), w)
            rec.update(dist)
        else:
            for m in FISCAL_MONTHS:
                rec[m] = 0.0
        records.append(rec)
    tb_df = pd.DataFrame(records)

    budget_specs = [
        ("Revenue from Operations", "Income", 122000000, MFG_BUDGET_WEIGHTS),
        ("Other Income", "Income", 2100000, FLAT_WEIGHTS),
        ("Cost of Materials & Direct Expenses", "Expense", 67500000, MFG_BUDGET_WEIGHTS),
        ("Employee Benefit Expenses", "Expense", 18200000, FLAT_WEIGHTS),
        ("Operating & Admin Expenses", "Expense", 12400000, MFG_BUDGET_WEIGHTS),
        ("Finance Costs", "Expense", 3000000, FLAT_WEIGHTS),
        ("Depreciation & Amortization", "Expense", 4800000, FLAT_WEIGHTS),
        ("Tax Expense", "Expense", 4650000, MFG_BUDGET_WEIGHTS),
    ]
    b_records = []
    for head, typ, amt, w in budget_specs:
        rec = {"P&L Head": head, "Type": typ}
        rec.update(distribute_by_weights(float(amt), w))
        b_records.append(rec)
    budget_df = pd.DataFrame(b_records)
    return tb_df, budget_df


def build_verdant_dataset() -> Tuple[pd.DataFrame, pd.DataFrame]:
    rows = [
        ("4001", "SaaS Subscription Revenue (India & APAC)", "Revenue from Operations", 0, 64000000, SAAS_WEIGHTS),
        ("4002", "Enterprise Implementation & Advisory Fees", "Revenue from Operations", 0, 18500000, SAAS_WEIGHTS),
        ("4101", "Treasury & Liquid Fund Gain", "Other Income", 0, 1850000, FLAT_WEIGHTS),
        ("5001", "Cloud Hosting, AWS & API Infrastructure", "Cost of Materials & Direct Expenses", 14200000, 0, SAAS_WEIGHTS),
        ("5101", "Engineering & Product Payroll", "Employee Benefit Expenses", 34800000, 0, FLAT_WEIGHTS),
        ("5201", "Digital Marketing, GTM & Office Lease", "Operating & Admin Expenses", 11400000, 0, SAAS_WEIGHTS),
        ("5301", "Lease Liability Interest & Bank Charges", "Finance Costs", 450000, 0, FLAT_WEIGHTS),
        ("5401", "Amortization of IP & Laptop Hardware", "Depreciation & Amortization", 2650000, 0, FLAT_WEIGHTS),
        ("5501", "Corporate Income Tax Provision", "Tax Expense", 5250000, 0, SAAS_WEIGHTS),
        ("2001", "Paid-Up Equity Share Capital", "Share Capital", 0, 10000000, None),
        ("2002", "Securities Premium & Retained Earnings", "Reserves & Surplus", 0, 26500000, None),
        ("2101", "Long-Term Office Lease Liability", "Long-Term Borrowings", 0, 3200000, None),
        ("2202", "Cloud & Vendor Payables", "Trade Payables", 0, 4850000, None),
        ("2203", "Unearned Deferred SaaS Revenue & GST", "Other Current Liabilities", 0, 7400000, None),
        ("1001", "Workstations, Servers & Office Fit-outs", "Property, Plant & Equipment", 7800000, 0, None),
        ("1002", "Capitalized Core SaaS Platform IP", "Intangible Assets & CWIP", 11200000, 0, None),
        ("1003", "Corporate Debt Mutual Funds (Non-Current)", "Non-Current Investments", 12000000, 0, None),
        ("1102", "Enterprise B2B Trade Receivables", "Trade Receivables", 13450000, 0, None),
        ("1103", "ICICI Current Account & Sweep FDs", "Cash & Cash Equivalents", 19600000, 0, None),
        ("1104", "TDS Receivable & Security Deposits", "Other Current Assets", 3500000, 0, None),
    ]
    records = []
    for code, name, grp, dr, cr, w in rows:
        rec = {"Account Code": code, "Ledger Name": name, "Schedule III Group": grp, "Debit": float(dr), "Credit": float(cr)}
        if w is not None:
            dist = distribute_by_weights(float(cr if cr > dr else dr), w)
            rec.update(dist)
        else:
            for m in FISCAL_MONTHS:
                rec[m] = 0.0
        records.append(rec)
    tb_df = pd.DataFrame(records)

    budget_specs = [
        ("Revenue from Operations", "Income", 80000000, SAAS_WEIGHTS),
        ("Other Income", "Income", 1500000, FLAT_WEIGHTS),
        ("Cost of Materials & Direct Expenses", "Expense", 13500000, SAAS_WEIGHTS),
        ("Employee Benefit Expenses", "Expense", 34000000, FLAT_WEIGHTS),
        ("Operating & Admin Expenses", "Expense", 12200000, SAAS_WEIGHTS),
        ("Finance Costs", "Expense", 500000, FLAT_WEIGHTS),
        ("Depreciation & Amortization", "Expense", 2600000, FLAT_WEIGHTS),
        ("Tax Expense", "Expense", 4700000, SAAS_WEIGHTS),
    ]
    b_records = []
    for head, typ, amt, w in budget_specs:
        rec = {"P&L Head": head, "Type": typ}
        rec.update(distribute_by_weights(float(amt), w))
        b_records.append(rec)
    budget_df = pd.DataFrame(b_records)
    return tb_df, budget_df


# ---------------------------------------------------------------------------
# Ledger Classifier & File Parser
# ---------------------------------------------------------------------------
def infer_account_group(ledger_name: str, debit: float, credit: float, explicit_group: str = "") -> str:
    if explicit_group:
        norm = explicit_group.strip().lower()
        for g in ACCOUNT_GROUPS:
            if g.lower() == norm:
                return g

    name = ledger_name.lower()
    if re.search(r"(sale|revenue|turnover|service fee|export|subscription)", name):
        return "Revenue from Operations"
    if re.search(r"(other income|interest income|dividend|scrap|misc income|gain)", name):
        return "Other Income"
    if re.search(r"(purchase|raw material|cogs|cost of goods|freight inward|power|fuel|job work|hosting|direct)", name):
        return "Cost of Materials & Direct Expenses"
    if re.search(r"(salary|salaries|wages|bonus|pf|esic|staff|payroll|gratuity|employee)", name):
        return "Employee Benefit Expenses"
    if re.search(r"(depreciation|amortization|amortisation)", name):
        return "Depreciation & Amortization"
    if re.search(r"(interest on|finance cost|bank charge|loan interest)", name):
        return "Finance Costs"
    if re.search(r"(income tax|tax expense|deferred tax|provision for tax)", name):
        return "Tax Expense"
    if re.search(r"(rent|audit|legal|marketing|travel|repair|admin|insurance|electricity|office|printing|freight|logistics)", name):
        return "Operating & Admin Expenses"
    if re.search(r"(share capital|equity capital|paid up|paid-up)", name):
        return "Share Capital"
    if re.search(r"(reserve|surplus|retained earning|p&l account|profit and loss|securities premium)", name):
        return "Reserves & Surplus"
    if re.search(r"(term loan|debenture|long term|non-current borrowing|lease liability)", name):
        return "Long-Term Borrowings"
    if re.search(r"(cash credit|overdraft|od limit|short term borrowing|working capital loan)", name):
        return "Short-Term Borrowings"
    if re.search(r"(creditor|trade payable|vendor payable|accounts payable)", name):
        return "Trade Payables"
    if re.search(r"(gst payable|tds|provident fund payable|accrued|unearned|current liab|provision)", name):
        return "Other Current Liabilities"
    if re.search(r"(land|building|machinery|furniture|vehicle|computer|laptop|equipment|plant|fixed asset|ppe)", name):
        return "Property, Plant & Equipment"
    if re.search(r"(intangible|goodwill|software|patent|cwip|capital work|platform ip)", name):
        return "Intangible Assets & CWIP"
    if re.search(r"(investment|mutual fund|bond|sovereign)", name):
        return "Non-Current Investments"
    if re.search(r"(inventory|inventories|stock|closing stock|wip|finished goods)", name):
        return "Inventories"
    if re.search(r"(debtor|receivable|accounts receivable)", name):
        return "Trade Receivables"
    if re.search(r"(cash|bank|hdfc|icici|sbi|axis|fd|fixed deposit|petty cash)", name):
        return "Cash & Cash Equivalents"
    if re.search(r"(prepaid|advance|gst credit|itc|tds receivable|deposit|other current asset)", name):
        return "Other Current Assets"
    return "Other Current Liabilities" if credit > debit else "Other Current Assets"


def clean_number(val) -> float:
    if pd.isna(val):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    s = re.sub(r"[₹$,\s]", "", s)
    s = re.sub(r"^\((.*)\)$", r"-\1", s)
    try:
        return float(s)
    except ValueError:
        return 0.0


def parse_uploaded_trial_balance(uploaded_file) -> Tuple[pd.DataFrame, pd.DataFrame, bool]:
    uploaded_file.seek(0)
    if uploaded_file.name.lower().endswith(".csv"):
        raw_df = pd.read_csv(uploaded_file)
        budget_sheet_df = None
    else:
        xl = pd.ExcelFile(uploaded_file)
        raw_df = xl.parse(xl.sheet_names[0])
        budget_sheet_name = next((s for s in xl.sheet_names[1:] if re.search(r"(budget|bgt)", s, re.I)), None)
        budget_sheet_df = xl.parse(budget_sheet_name) if budget_sheet_name else None

    cols = list(raw_df.columns)

    def find_col(candidates: List[str]) -> Optional[str]:
        for c in candidates:
            for col in cols:
                if str(col).strip().lower() == c.lower():
                    return col
        for c in candidates:
            for col in cols:
                if c.lower() in str(col).strip().lower():
                    return col
        return None

    code_col = find_col(["Account Code", "Code", "Ledger Code", "GL Code"])
    name_col = find_col(["Ledger Name", "Particulars", "Account Name", "Ledger", "Account", "Description"])
    grp_col = find_col(["Schedule III Group", "Group", "Category", "Account Group", "Head"])
    dr_col = find_col(["Debit", "Dr", "Debit (INR)", "Closing Debit"])
    cr_col = find_col(["Credit", "Cr", "Credit (INR)", "Closing Credit"])
    ann_bgt_col = find_col(["Annual Budget", "Budget Total", "FY Budget"])

    if not name_col:
        raise ValueError("Uploaded file must contain a Ledger Name or Particulars column.")

    month_act_cols: Dict[str, str] = {}
    month_bgt_cols: Dict[str, str] = {}
    for m in FISCAL_MONTHS:
        ml = m.lower()
        for col in cols:
            cl = str(col).strip().lower()
            if cl in (f"{ml} budget", f"{ml} bgt", f"{ml}-budget", f"{ml}_budget", f"budget {ml}", f"bgt {ml}"):
                month_bgt_cols[m] = col
                break
        for col in cols:
            if col == month_bgt_cols.get(m):
                continue
            cl = str(col).strip().lower()
            if (
                cl in (ml, f"{ml} actual", f"{ml} act", f"{ml}-actual", f"{ml}_actual", f"actual {ml}", f"act {ml}")
                or (cl.startswith(ml + " ") and "budget" not in cl and "bgt" not in cl)
            ):
                month_act_cols[m] = col
                break

    has_monthly = len(month_act_cols) >= 6
    has_bgt_cols = len(month_bgt_cols) >= 6

    if not dr_col and not cr_col and not has_monthly:
        raise ValueError("Uploaded file must contain Debit/Credit or Monthly Actual columns.")

    bgt_acc: Dict[str, Dict[str, float]] = {
        head: {m: 0.0 for m in FISCAL_MONTHS} for head, _, _ in PNL_HEADS
    }
    found_budget = False
    pnl_head_names = {h for h, _, _ in PNL_HEADS}

    parsed_rows = []
    for idx, row in raw_df.iterrows():
        name = str(row[name_col]).strip() if pd.notna(row[name_col]) else ""
        if not name or re.match(r"^(total|grand total|sum)$", name, re.I):
            continue
        dr = max(0.0, clean_number(row[dr_col])) if dr_col else 0.0
        cr = max(0.0, clean_number(row[cr_col])) if cr_col else 0.0
        explicit_grp = str(row[grp_col]).strip() if grp_col and pd.notna(row[grp_col]) else ""
        grp = infer_account_group(name, dr, cr, explicit_grp)

        m_act_vals = {}
        m_act_sum = 0.0
        if has_monthly:
            for m in FISCAL_MONTHS:
                v = abs(clean_number(row[month_act_cols[m]])) if m in month_act_cols else 0.0
                m_act_vals[m] = v
                m_act_sum += v

        if dr == 0 and cr == 0 and m_act_sum > 0:
            if grp in ("Revenue from Operations", "Other Income"):
                cr = m_act_sum
            else:
                dr = m_act_sum

        row_bgt_sum = 0.0
        if grp in pnl_head_names:
            if has_bgt_cols:
                for m in FISCAL_MONTHS:
                    bv = max(0.0, clean_number(row[month_bgt_cols[m]])) if m in month_bgt_cols else 0.0
                    if bv > 0:
                        bgt_acc[grp][m] += round(bv)
                        row_bgt_sum += bv
                        found_budget = True
            elif ann_bgt_col:
                ab = max(0.0, clean_number(row[ann_bgt_col]))
                if ab > 0:
                    for m in FISCAL_MONTHS:
                        bgt_acc[grp][m] += round(ab * SEASONALITY_CURVE[m])
                    row_bgt_sum = ab
                    found_budget = True

        if dr == 0 and cr == 0 and row_bgt_sum == 0:
            continue

        code = str(row[code_col]).strip() if code_col and pd.notna(row[code_col]) else str(1000 + len(parsed_rows))
        rec = {
            "Account Code": code,
            "Ledger Name": name,
            "Schedule III Group": grp,
            "Debit": dr,
            "Credit": cr,
        }
        net_amt = cr - dr if grp in ("Revenue from Operations", "Other Income") else dr - cr
        for m in FISCAL_MONTHS:
            rec[m] = m_act_vals[m] if has_monthly else round(max(0.0, net_amt) * SEASONALITY_CURVE[m])
        parsed_rows.append(rec)

    if not parsed_rows:
        raise ValueError("No valid Trial Balance rows with non-zero balances were found.")

    tb_out = pd.DataFrame(parsed_rows)

    if not found_budget and budget_sheet_df is not None and not budget_sheet_df.empty:
        b_cols = list(budget_sheet_df.columns)
        h_col = next((c for c in b_cols if re.search(r"(head|particular|group|category|ledger)", str(c), re.I)), None)
        if h_col:
            for _, br in budget_sheet_df.iterrows():
                lbl = str(br[h_col]).strip() if pd.notna(br[h_col]) else ""
                if not lbl:
                    continue
                inferred = infer_account_group(lbl, 0.0, 0.0, lbl)
                if inferred in pnl_head_names:
                    for m in FISCAL_MONTHS:
                        mc = next((c for c in b_cols if str(c).strip().lower() == m.lower()), None)
                        if mc:
                            bv = max(0.0, clean_number(br[mc]))
                            if bv > 0:
                                bgt_acc[inferred][m] += round(bv)
                                found_budget = True

    if found_budget:
        b_records = []
        for head, typ, _ in PNL_HEADS:
            rec = {"P&L Head": head, "Type": typ}
            rec.update(bgt_acc[head])
            b_records.append(rec)
        budget_out = pd.DataFrame(b_records)
    else:
        budget_out = build_default_budget_from_tb(tb_out)

    return tb_out, budget_out, found_budget


def build_default_budget_from_tb(tb_df: pd.DataFrame) -> pd.DataFrame:
    records = []
    for head, typ, _ in PNL_HEADS:
        sub = tb_df[tb_df["Schedule III Group"] == head]
        if typ == "Income":
            actual_amt = max(0.0, float((sub["Credit"] - sub["Debit"]).sum()))
            target = actual_amt * 0.97
        else:
            actual_amt = max(0.0, float((sub["Debit"] - sub["Credit"]).sum()))
            target = actual_amt * 0.98
        rec = {"P&L Head": head, "Type": typ}
        rec.update(distribute_by_weights(target, FLAT_WEIGHTS))
        records.append(rec)
    return pd.DataFrame(records)


# ---------------------------------------------------------------------------
# Financial Computation Engine
# ---------------------------------------------------------------------------
def format_money(amount_inr: float, scale_mode: str, pdf_safe: bool = False) -> str:
    neg = amount_inr < 0
    abs_val = abs(amount_inr)
    sym = "Rs." if pdf_safe else "₹"
    if scale_mode == "INR (Lakhs)":
        s = f"{sym} {abs_val / 100000:,.2f} L"
    elif scale_mode == "INR (Crores)":
        s = f"{sym} {abs_val / 10000000:,.2f} Cr"
    elif scale_mode == "USD ($)":
        s = f"$ {abs_val / 84:,.0f}"
    else:
        s = f"{sym} {abs_val:,.0f}"
    return f"({s})" if neg else s


def compute_pnl(tb_df: pd.DataFrame, budget_df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, float]]:
    def act_inc(grp: str) -> float:
        s = tb_df[tb_df["Schedule III Group"] == grp]
        return float((s["Credit"] - s["Debit"]).sum())

    def act_exp(grp: str) -> float:
        s = tb_df[tb_df["Schedule III Group"] == grp]
        return float((s["Debit"] - s["Credit"]).sum())

    def bgt_head(head: str) -> float:
        row = budget_df[budget_df["P&L Head"] == head]
        if row.empty:
            return 0.0
        return float(row[FISCAL_MONTHS].iloc[0].sum())

    rev_a, rev_b = act_inc("Revenue from Operations"), bgt_head("Revenue from Operations")
    oi_a, oi_b = act_inc("Other Income"), bgt_head("Other Income")
    tot_inc_a, tot_inc_b = rev_a + oi_a, rev_b + oi_b

    cogs_a, cogs_b = act_exp("Cost of Materials & Direct Expenses"), bgt_head("Cost of Materials & Direct Expenses")
    gp_a, gp_b = rev_a - cogs_a, rev_b - cogs_b

    emp_a, emp_b = act_exp("Employee Benefit Expenses"), bgt_head("Employee Benefit Expenses")
    opex_a, opex_b = act_exp("Operating & Admin Expenses"), bgt_head("Operating & Admin Expenses")
    ebitda_a = tot_inc_a - cogs_a - emp_a - opex_a
    ebitda_b = tot_inc_b - cogs_b - emp_b - opex_b

    fin_a, fin_b = act_exp("Finance Costs"), bgt_head("Finance Costs")
    dep_a, dep_b = act_exp("Depreciation & Amortization"), bgt_head("Depreciation & Amortization")
    pbt_a, pbt_b = ebitda_a - fin_a - dep_a, ebitda_b - fin_b - dep_b

    tax_a, tax_b = act_exp("Tax Expense"), bgt_head("Tax Expense")
    pat_a, pat_b = pbt_a - tax_a, pbt_b - tax_b

    def make_row(label: str, kind: str, actual: float, budget: float, is_income_or_profit: bool) -> dict:
        var = (actual - budget) if is_income_or_profit else (budget - actual)
        var_pct = (var / abs(budget) * 100.0) if budget != 0 else 0.0
        tol = max(1000.0, abs(budget) * 0.002)
        if abs(var) <= tol:
            status = "On Target"
        elif var > 0:
            status = "Favorable"
        else:
            status = "Unfavorable"
        return {
            "Particulars": label,
            "Kind": kind,
            "Actual": actual,
            "Budget": budget,
            "Variance": var,
            "Var %": var_pct,
            "Status": status,
        }

    pnl_rows = [
        make_row("Revenue from Operations", "Item", rev_a, rev_b, True),
        make_row("Other Income", "Item", oi_a, oi_b, True),
        make_row("Total Income", "Subtotal", tot_inc_a, tot_inc_b, True),
        make_row("Cost of Materials & Direct Expenses", "Item", cogs_a, cogs_b, False),
        make_row("Gross Profit", "Subtotal", gp_a, gp_b, True),
        make_row("Employee Benefit Expenses", "Item", emp_a, emp_b, False),
        make_row("Operating & Admin Expenses", "Item", opex_a, opex_b, False),
        make_row("EBITDA", "Subtotal", ebitda_a, ebitda_b, True),
        make_row("Finance Costs", "Item", fin_a, fin_b, False),
        make_row("Depreciation & Amortization", "Item", dep_a, dep_b, False),
        make_row("Profit Before Tax (PBT)", "Subtotal", pbt_a, pbt_b, True),
        make_row("Tax Expense", "Item", tax_a, tax_b, False),
        make_row("Net Profit After Tax (PAT)", "Total", pat_a, pat_b, True),
    ]
    totals = {
        "rev_a": rev_a, "rev_b": rev_b,
        "gp_a": gp_a, "gp_b": gp_b,
        "ebitda_a": ebitda_a, "ebitda_b": ebitda_b,
        "pat_a": pat_a, "pat_b": pat_b,
    }
    return pd.DataFrame(pnl_rows), totals


def compute_balance_sheet(tb_df: pd.DataFrame, pat_actual: float) -> Tuple[pd.DataFrame, pd.DataFrame, dict]:
    def liab(grp: str) -> float:
        s = tb_df[tb_df["Schedule III Group"] == grp]
        return float((s["Credit"] - s["Debit"]).sum())

    def asset(grp: str) -> float:
        s = tb_df[tb_df["Schedule III Group"] == grp]
        return float((s["Debit"] - s["Credit"]).sum())

    eq_items = [
        ("I. Shareholders' Funds", "Share Capital", liab("Share Capital")),
        ("I. Shareholders' Funds", "Opening Reserves & Surplus", liab("Reserves & Surplus")),
        ("I. Shareholders' Funds", "Current Period Net Profit (from P&L)", pat_actual),
        ("II. Non-Current Liabilities", "Long-Term Borrowings", liab("Long-Term Borrowings")),
        ("III. Current Liabilities", "Short-Term Borrowings", liab("Short-Term Borrowings")),
        ("III. Current Liabilities", "Trade Payables", liab("Trade Payables")),
        ("III. Current Liabilities", "Other Current Liabilities", liab("Other Current Liabilities")),
    ]
    asset_items = [
        ("I. Non-Current Assets", "Property, Plant & Equipment", asset("Property, Plant & Equipment")),
        ("I. Non-Current Assets", "Intangible Assets & CWIP", asset("Intangible Assets & CWIP")),
        ("I. Non-Current Assets", "Non-Current Investments", asset("Non-Current Investments")),
        ("II. Current Assets", "Inventories", asset("Inventories")),
        ("II. Current Assets", "Trade Receivables", asset("Trade Receivables")),
        ("II. Current Assets", "Cash & Cash Equivalents", asset("Cash & Cash Equivalents")),
        ("II. Current Assets", "Other Current Assets", asset("Other Current Assets")),
    ]
    eq_df = pd.DataFrame(eq_items, columns=["Section", "Line Item", "Amount"])
    as_df = pd.DataFrame(asset_items, columns=["Section", "Line Item", "Amount"])

    tot_eq = float(eq_df["Amount"].sum())
    tot_as = float(as_df["Amount"].sum())

    curr_assets = float(as_df[as_df["Section"] == "II. Current Assets"]["Amount"].sum())
    curr_liab = float(eq_df[eq_df["Section"] == "III. Current Liabilities"]["Amount"].sum()) or 1.0
    inventories = asset("Inventories")
    sh_funds = float(eq_df[eq_df["Section"] == "I. Shareholders' Funds"]["Amount"].sum()) or 1.0
    total_debt = liab("Long-Term Borrowings") + liab("Short-Term Borrowings")

    meta = {
        "total_eq_liab": tot_eq,
        "total_assets": tot_as,
        "difference": round(tot_as - tot_eq),
        "is_balanced": abs(tot_as - tot_eq) <= 5.0,
        "current_ratio": curr_assets / curr_liab,
        "quick_ratio": (curr_assets - inventories) / curr_liab,
        "debt_to_equity": total_debt / sh_funds,
        "shareholders_equity": sh_funds,
        "working_capital": curr_assets - float(eq_df[eq_df["Section"] == "III. Current Liabilities"]["Amount"].sum()),
    }
    return eq_df, as_df, meta


def compute_monthly_trends(tb_df: pd.DataFrame, budget_df: pd.DataFrame) -> pd.DataFrame:
    def act_month(grp: str, month: str, is_income: bool) -> float:
        sub = tb_df[tb_df["Schedule III Group"] == grp]
        if sub.empty:
            return 0.0
        if month in sub.columns:
            vals = pd.to_numeric(sub[month], errors="coerce").fillna(0.0)
            if vals.sum() > 0:
                return float(vals.sum())
        net = float((sub["Credit"] - sub["Debit"]).sum()) if is_income else float((sub["Debit"] - sub["Credit"]).sum())
        return round(net * SEASONALITY_CURVE[month])

    def bgt_month(head: str, month: str) -> float:
        row = budget_df[budget_df["P&L Head"] == head]
        if row.empty:
            return 0.0
        return float(row[month].iloc[0])

    rows = []
    for m in FISCAL_MONTHS:
        rev_a = act_month("Revenue from Operations", m, True)
        oi_a = act_month("Other Income", m, True)
        cogs_a = act_month("Cost of Materials & Direct Expenses", m, False)
        emp_a = act_month("Employee Benefit Expenses", m, False)
        opex_a = act_month("Operating & Admin Expenses", m, False)
        fin_a = act_month("Finance Costs", m, False)
        dep_a = act_month("Depreciation & Amortization", m, False)
        tax_a = act_month("Tax Expense", m, False)

        rev_b = bgt_month("Revenue from Operations", m)
        oi_b = bgt_month("Other Income", m)
        cogs_b = bgt_month("Cost of Materials & Direct Expenses", m)
        emp_b = bgt_month("Employee Benefit Expenses", m)
        opex_b = bgt_month("Operating & Admin Expenses", m)
        fin_b = bgt_month("Finance Costs", m)
        dep_b = bgt_month("Depreciation & Amortization", m)
        tax_b = bgt_month("Tax Expense", m)

        gp_a, gp_b = rev_a - cogs_a, rev_b - cogs_b
        eb_a = rev_a + oi_a - cogs_a - emp_a - opex_a
        eb_b = rev_b + oi_b - cogs_b - emp_b - opex_b
        pat_a = eb_a - fin_a - dep_a - tax_a
        pat_b = eb_b - fin_b - dep_b - tax_b

        rows.append({
            "Month": m,
            "Revenue Actual": rev_a,
            "Revenue Budget": rev_b,
            "Revenue Var": rev_a - rev_b,
            "Revenue Var %": ((rev_a - rev_b) / abs(rev_b) * 100.0) if rev_b else 0.0,
            "Gross Profit Actual": gp_a,
            "Gross Profit Budget": gp_b,
            "EBITDA Actual": eb_a,
            "EBITDA Budget": eb_b,
            "PAT Actual": pat_a,
            "PAT Budget": pat_b,
            "PAT Var": pat_a - pat_b,
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Offline PDF Presentation Generator (FPDF2)
# ---------------------------------------------------------------------------
def pdf_clean(text: object) -> str:
    s = str(text)
    s = (
        s.replace("₹", "Rs.")
        .replace("–", "-")
        .replace("—", "-")
        .replace("·", "|")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
    )
    return s.encode("latin-1", "replace").decode("latin-1")


def generate_presentation_pdf_bytes(
    profile: dict,
    pnl_df: pd.DataFrame,
    pnl_totals: dict,
    eq_df: pd.DataFrame,
    as_df: pd.DataFrame,
    bs_meta: dict,
    trends_df: pd.DataFrame,
    scale_mode: str,
) -> bytes:
    if not HAS_FPDF or FPDF is None:
        return b""
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    w, h = 297, 210

    def chrome(slide_no: int, title: str, subtitle: str):
        pdf.set_fill_color(238, 249, 244)
        pdf.rect(0, 0, w * 0.55, 24, "F")
        pdf.set_fill_color(238, 245, 255)
        pdf.rect(w * 0.55, 0, w * 0.45, 24, "F")
        pdf.set_draw_color(15, 118, 110)
        pdf.line(12, 24, w - 12, 24)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(15, 41, 38)
        pdf.set_xy(12, 5)
        pdf.cell(180, 7, pdf_clean(title))
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(71, 85, 105)
        pdf.set_xy(12, 13)
        pdf.cell(180, 6, pdf_clean(subtitle))
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(15, 118, 110)
        pdf.set_xy(w - 110, 6)
        pdf.cell(98, 5, "ICAI AICA LEVEL-2 CAPSTONE", align="R")
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(71, 85, 105)
        pdf.set_xy(w - 110, 12)
        pdf.cell(98, 5, pdf_clean(f"{profile['company']} | {profile['fy']}"), align="R")
        pdf.set_draw_color(213, 231, 225)
        pdf.line(12, h - 12, w - 12, h - 12)
        pdf.set_xy(12, h - 10)
        pdf.cell(180, 5, pdf_clean(f"Prepared by: {profile['name']} ({profile['reg_no']}) | Batch: {profile['batch']}"))
        pdf.set_xy(w - 50, h - 10)
        pdf.cell(38, 5, f"Slide {slide_no} of 5", align="R")

    # Slide 1: Cover
    pdf.add_page()
    pdf.set_fill_color(242, 251, 246)
    pdf.rect(0, 0, w * 0.55, h, "F")
    pdf.set_fill_color(239, 246, 255)
    pdf.rect(w * 0.55, 0, w * 0.45, h, "F")
    pdf.set_fill_color(255, 255, 255)
    pdf.set_draw_color(209, 231, 222)
    pdf.rect(16, 18, w - 32, h - 36, "FD")
    pdf.set_fill_color(15, 118, 110)
    pdf.rect(16, 18, w - 32, 3, "F")
    pdf.set_xy(26, 36)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(15, 118, 110)
    pdf.cell(0, 6, "INSTITUTE OF CHARTERED ACCOUNTANTS OF INDIA (ICAI) - AICA LEVEL-2 CAPSTONE")
    pdf.set_xy(26, 50)
    pdf.set_font("Helvetica", "B", 24)
    pdf.set_text_color(15, 41, 38)
    pdf.cell(0, 12, "FinLedger MIS Interactive Dashboard")
    pdf.set_xy(26, 65)
    pdf.set_font("Helvetica", "", 12)
    pdf.set_text_color(51, 65, 85)
    pdf.cell(0, 8, "Trial Balance Automation, Schedule III Statements & Monthly Budget Variance Analytics")

    pdf.set_fill_color(244, 251, 248)
    pdf.rect(26, 90, 118, 65, "FD")
    pdf.set_xy(32, 97)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(15, 118, 110)
    pdf.cell(0, 6, "CANDIDATE DETAILS")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(30, 41, 59)
    for idx, txt in enumerate([
        f"Candidate: {profile['name']}",
        f"ICAI Reg. No.: {profile['reg_no']}",
        f"Batch: {profile['batch']}",
        f"Generated: {date.today().strftime('%d %b %Y')}",
    ]):
        pdf.set_xy(32, 108 + idx * 9)
        pdf.cell(106, 6, pdf_clean(txt))

    pdf.set_fill_color(239, 246, 255)
    pdf.rect(152, 90, 118, 65, "FD")
    pdf.set_xy(158, 97)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(3, 105, 161)
    pdf.cell(0, 6, "ENTITY SUMMARY")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(30, 41, 59)
    for idx, txt in enumerate([
        f"Entity: {profile['company']}",
        f"Period: {profile['fy']}",
        f"Revenue: {format_money(pnl_totals['rev_a'], scale_mode, True)}",
        f"Net Profit (PAT): {format_money(pnl_totals['pat_a'], scale_mode, True)}",
    ]):
        pdf.set_xy(158, 108 + idx * 9)
        pdf.cell(106, 6, pdf_clean(txt))

    # Slide 2: Executive KPIs & Ratios
    pdf.add_page()
    chrome(2, "Executive Financial KPIs & Ratios", f"Performance & Liquidity Snapshot for {profile['company']}")
    cards = [
        ("Revenue", format_money(pnl_totals["rev_a"], scale_mode, True), f"Budget: {format_money(pnl_totals['rev_b'], scale_mode, True)}"),
        ("EBITDA", format_money(pnl_totals["ebitda_a"], scale_mode, True), f"Budget: {format_money(pnl_totals['ebitda_b'], scale_mode, True)}"),
        ("Net Profit (PAT)", format_money(pnl_totals["pat_a"], scale_mode, True), f"Budget: {format_money(pnl_totals['pat_b'], scale_mode, True)}"),
        ("Total Assets", format_money(bs_meta["total_assets"], scale_mode, True), f"Current Ratio: {bs_meta['current_ratio']:.2f}x"),
    ]
    for idx, (lbl, val, sub) in enumerate(cards):
        x = 12 + idx * 69
        pdf.set_fill_color(244 if idx % 2 == 0 else 239, 251 if idx % 2 == 0 else 246, 248 if idx % 2 == 0 else 255)
        pdf.rect(x, 32, 65, 36, "FD")
        pdf.set_xy(x + 4, 36)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(57, 5, pdf_clean(lbl))
        pdf.set_xy(x + 4, 45)
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(15, 41, 38)
        pdf.cell(57, 7, pdf_clean(val))
        pdf.set_xy(x + 4, 56)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(15, 118, 110)
        pdf.cell(57, 5, pdf_clean(sub))

    # Slide 3: P&L Table
    pdf.add_page()
    chrome(3, "Statement of Profit & Loss (Actual vs. Budget)", f"Schedule III MIS Statement ({profile['fy']})")
    pdf.set_xy(12, 30)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_fill_color(15, 118, 110)
    pdf.set_text_color(255, 255, 255)
    col_w = [95, 38, 38, 38, 25, 38]
    headers = ["Particulars", "Actual", "Budget", "Variance", "Var %", "Status"]
    for cw, htxt in zip(col_w, headers):
        pdf.cell(cw, 8, htxt, border=1, fill=True, align="C" if htxt != "Particulars" else "L")
    pdf.ln()
    pdf.set_text_color(15, 41, 38)
    for _, r in pnl_df.iterrows():
        is_sub = r["Kind"] in ("Subtotal", "Total")
        pdf.set_font("Helvetica", "B" if is_sub else "", 8)
        if r["Kind"] == "Total":
            pdf.set_fill_color(232, 247, 239)
        elif r["Kind"] == "Subtotal":
            pdf.set_fill_color(239, 246, 255)
        else:
            pdf.set_fill_color(255, 255, 255)
        pdf.set_x(12)
        pdf.cell(col_w[0], 7.5, pdf_clean(r["Particulars"]), border=1, fill=True)
        pdf.cell(col_w[1], 7.5, pdf_clean(format_money(r["Actual"], scale_mode, True)), border=1, fill=True, align="R")
        pdf.cell(col_w[2], 7.5, pdf_clean(format_money(r["Budget"], scale_mode, True)), border=1, fill=True, align="R")
        pdf.cell(col_w[3], 7.5, pdf_clean(format_money(r["Variance"], scale_mode, True)), border=1, fill=True, align="R")
        pdf.cell(col_w[4], 7.5, f"{r['Var %']:+.1f}%", border=1, fill=True, align="R")
        pdf.cell(col_w[5], 7.5, pdf_clean(r["Status"]), border=1, fill=True, align="C")
        pdf.ln()

    # Slide 4: Balance Sheet
    pdf.add_page()
    chrome(4, "Balance Sheet Summary (Schedule III)", "Equity & Liabilities vs. Assets")
    pdf.set_xy(12, 32)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(15, 118, 110)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(88, 8, "Equity & Liabilities", border=1, fill=True)
    pdf.cell(42, 8, "Amount", border=1, fill=True, align="R")
    pdf.set_xy(154, 32)
    pdf.set_fill_color(3, 105, 161)
    pdf.cell(88, 8, "Assets", border=1, fill=True)
    pdf.cell(43, 8, "Amount", border=1, fill=True, align="R")

    pdf.set_text_color(15, 41, 38)
    pdf.set_font("Helvetica", "", 8.5)
    for i, (_, r) in enumerate(eq_df.iterrows()):
        pdf.set_xy(12, 40 + i * 8)
        pdf.cell(88, 8, pdf_clean(r["Line Item"]), border=1)
        pdf.cell(42, 8, pdf_clean(format_money(r["Amount"], scale_mode, True)), border=1, align="R")
    pdf.set_xy(12, 40 + len(eq_df) * 8)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(232, 247, 239)
    pdf.cell(88, 9, "TOTAL EQUITY & LIABILITIES", border=1, fill=True)
    pdf.cell(42, 9, pdf_clean(format_money(bs_meta["total_eq_liab"], scale_mode, True)), border=1, fill=True, align="R")

    pdf.set_font("Helvetica", "", 8.5)
    for i, (_, r) in enumerate(as_df.iterrows()):
        pdf.set_xy(154, 40 + i * 8)
        pdf.cell(88, 8, pdf_clean(r["Line Item"]), border=1)
        pdf.cell(43, 8, pdf_clean(format_money(r["Amount"], scale_mode, True)), border=1, align="R")
    pdf.set_xy(154, 40 + len(as_df) * 8)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(239, 246, 255)
    pdf.cell(88, 9, "TOTAL ASSETS", border=1, fill=True)
    pdf.cell(43, 9, pdf_clean(format_money(bs_meta["total_assets"], scale_mode, True)), border=1, fill=True, align="R")

    # Slide 5: Monthly Revenue Bar Chart (Vector)
    pdf.add_page()
    chrome(5, "12-Month Revenue Trend: Actual vs. Budget", "Apr to Mar Monthly Performance & Variance")
    cx, cy, cw, ch = 20, 38, 256, 75
    max_r = max(1.0, float(trends_df[["Revenue Actual", "Revenue Budget"]].max().max()))
    pdf.set_draw_color(148, 163, 184)
    pdf.line(cx, cy + ch, cx + cw, cy + ch)
    slot_w = cw / 12.0
    for idx, r in trends_df.iterrows():
        bx = cx + idx * slot_w + 3
        bw = (slot_w - 8) / 2
        ha = max(1.0, (float(r["Revenue Actual"]) / max_r) * (ch - 8))
        hb = max(1.0, (float(r["Revenue Budget"]) / max_r) * (ch - 8))
        pdf.set_fill_color(15, 118, 110)
        pdf.rect(bx, cy + ch - ha, bw, ha, "F")
        pdf.set_fill_color(96, 165, 250)
        pdf.rect(bx + bw + 1, cy + ch - hb, bw, hb, "F")
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(71, 85, 105)
        pdf.set_xy(cx + idx * slot_w, cy + ch + 2)
        pdf.cell(slot_w, 5, pdf_clean(r["Month"]), align="C")

    return bytes(pdf.output())


# ---------------------------------------------------------------------------
# Session State Initialization & Two-Way Widget Synchronization
# ---------------------------------------------------------------------------
if "tb_df" not in st.session_state:
    tb_init, bgt_init = build_apex_dataset()
    st.session_state.tb_df = tb_init
    st.session_state.budget_df = bgt_init
    st.session_state.dataset_name = "Apex Precision Manufacturing Pvt. Ltd."
    st.session_state.fy = "FY 2025-26"
    st.session_state.cand_name = "CA Swaroop"
    st.session_state.cand_reg = "ICAI-M-XXXXXX"
    st.session_state.cand_batch = "AICA Level-2 Capstone"
    st.session_state.faculty_mentor = "ICAI AICA Faculty Panel"
    st.session_state.last_uploaded_sig = ""
    st.session_state.tb_version = 0
    st.session_state.bgt_version = 0
    st.session_state.sidebar_company_name = st.session_state.dataset_name
    st.session_state.sidebar_fy = st.session_state.fy
    st.session_state.sidebar_cand_name = st.session_state.cand_name
    st.session_state.sidebar_cand_reg = st.session_state.cand_reg
    st.session_state.sidebar_cand_batch = st.session_state.cand_batch

# Apply any queued profile updates BEFORE sidebar widgets instantiate
for _wkey, _wval in st.session_state.pop("_pending_widget_sync", {}).items():
    st.session_state[_wkey] = _wval


def _sync_sidebar_field(canonical_key: str, widget_key: str) -> None:
    st.session_state[canonical_key] = st.session_state[widget_key]


def _queue_profile_updates(updates: Dict[str, str]) -> None:
    widget_map = {
        "dataset_name": "sidebar_company_name",
        "fy": "sidebar_fy",
        "cand_name": "sidebar_cand_name",
        "cand_reg": "sidebar_cand_reg",
        "cand_batch": "sidebar_cand_batch",
    }
    pending = st.session_state.get("_pending_widget_sync", {})
    for ckey, val in updates.items():
        st.session_state[ckey] = val
        if ckey in widget_map:
            pending[widget_map[ckey]] = val
    st.session_state["_pending_widget_sync"] = pending


# ---------------------------------------------------------------------------
# Sidebar Controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### FinLedger MIS (Offline)")
    st.caption("ICAI AICA Level-2 Capstone · Python Edition")

    nav = st.radio(
        "Workspace View",
        [
            "Executive MIS",
            "Trial Balance",
            "Profit & Loss",
            "Balance Sheet",
            "Budgeted P&L Editor",
            "Monthly Trends",
            "Monthly MIS Compare",
            "ICAI Capstone PDF",
        ],
    )

    st.divider()
    scale_mode = st.selectbox(
        "Display Scale",
        ["INR (Lakhs)", "INR (Crores)", "INR (Exact)", "USD ($)"],
        index=0,
    )

    st.divider()
    st.markdown("**Company & Candidate Details**")
    st.text_input(
        "Company / Entity Name",
        key="sidebar_company_name",
        on_change=_sync_sidebar_field,
        args=("dataset_name", "sidebar_company_name"),
    )
    st.text_input(
        "Financial Year",
        key="sidebar_fy",
        on_change=_sync_sidebar_field,
        args=("fy", "sidebar_fy"),
    )
    st.text_input(
        "Candidate Name",
        key="sidebar_cand_name",
        on_change=_sync_sidebar_field,
        args=("cand_name", "sidebar_cand_name"),
    )
    st.text_input(
        "ICAI Reg. No.",
        key="sidebar_cand_reg",
        on_change=_sync_sidebar_field,
        args=("cand_reg", "sidebar_cand_reg"),
    )
    st.text_input(
        "Batch",
        key="sidebar_cand_batch",
        on_change=_sync_sidebar_field,
        args=("cand_batch", "sidebar_cand_batch"),
    )

cand_name = st.session_state.cand_name
profile = {
    "name": st.session_state.cand_name,
    "reg_no": st.session_state.cand_reg,
    "batch": st.session_state.cand_batch,
    "company": st.session_state.dataset_name,
    "fy": st.session_state.fy,
    "mentor": st.session_state.faculty_mentor,
}

# Compute live statements
tb_df: pd.DataFrame = st.session_state.tb_df
budget_df: pd.DataFrame = st.session_state.budget_df
pnl_df, pnl_totals = compute_pnl(tb_df, budget_df)
eq_df, as_df, bs_meta = compute_balance_sheet(tb_df, pnl_totals["pat_a"])
trends_df = compute_monthly_trends(tb_df, budget_df)

# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------
if nav == "Executive MIS":
    st.title(f"{st.session_state.dataset_name}")
    st.caption(f"ICAI AICA Level-2 Capstone · {st.session_state.fy} · Prepared by {cand_name}")

    c1, c2, c3, c4 = st.columns(4)
    rev_var = pnl_totals["rev_a"] - pnl_totals["rev_b"]
    eb_var = pnl_totals["ebitda_a"] - pnl_totals["ebitda_b"]
    pat_var = pnl_totals["pat_a"] - pnl_totals["pat_b"]

    with c1:
        cls = "mis-kpi-sub-fav" if rev_var >= 0 else "mis-kpi-sub-unfav"
        st.markdown(
            f"<div class='mis-kpi-mint'><div class='mis-kpi-label'>Revenue from Operations</div>"
            f"<div class='mis-kpi-value'>{format_money(pnl_totals['rev_a'], scale_mode)}</div>"
            f"<div class='{cls}'>{'Favorable' if rev_var >= 0 else 'Unfavorable'} {format_money(rev_var, scale_mode)} vs Budget</div></div>",
            unsafe_allow_html=True,
        )
    with c2:
        cls = "mis-kpi-sub-fav" if eb_var >= 0 else "mis-kpi-sub-unfav"
        st.markdown(
            f"<div class='mis-kpi-blue'><div class='mis-kpi-label'>Operating EBITDA</div>"
            f"<div class='mis-kpi-value'>{format_money(pnl_totals['ebitda_a'], scale_mode)}</div>"
            f"<div class='{cls}'>{'Favorable' if eb_var >= 0 else 'Unfavorable'} {format_money(eb_var, scale_mode)} vs Budget</div></div>",
            unsafe_allow_html=True,
        )
    with c3:
        cls = "mis-kpi-sub-fav" if pat_var >= 0 else "mis-kpi-sub-unfav"
        st.markdown(
            f"<div class='mis-kpi-mint'><div class='mis-kpi-label'>Net Profit After Tax (PAT)</div>"
            f"<div class='mis-kpi-value'>{format_money(pnl_totals['pat_a'], scale_mode)}</div>"
            f"<div class='{cls}'>{'Favorable' if pat_var >= 0 else 'Unfavorable'} {format_money(pat_var, scale_mode)} vs Budget</div></div>",
            unsafe_allow_html=True,
        )
    with c4:
        cls = "mis-kpi-sub-fav" if bs_meta["is_balanced"] else "mis-kpi-sub-unfav"
        st.markdown(
            f"<div class='mis-kpi-blue'><div class='mis-kpi-label'>Balance Sheet Footing</div>"
            f"<div class='mis-kpi-value'>{format_money(bs_meta['total_assets'], scale_mode)}</div>"
            f"<div class='{cls}'>{'Reconciled (Dr = Cr)' if bs_meta['is_balanced'] else 'Check Imbalance'}</div></div>",
            unsafe_allow_html=True,
        )

    st.subheader("Monthly Revenue: Actual vs. Budget")
    fig = go.Figure()
    fig.add_bar(x=trends_df["Month"], y=trends_df["Revenue Actual"], name="Actual", marker_color="#0f766e")
    fig.add_bar(x=trends_df["Month"], y=trends_df["Revenue Budget"], name="Budget", marker_color="#60a5fa")
    fig.add_scatter(
        x=trends_df["Month"],
        y=trends_df["Revenue Actual"],
        mode="lines+markers",
        name="Actual Trend",
        line=dict(color="#065f46", width=2, dash="dot"),
    )
    fig.update_layout(barmode="group", height=360, plot_bgcolor="#ffffff", paper_bgcolor="#ffffff")
    st.plotly_chart(fig, use_container_width=True)

elif nav == "Trial Balance":
    st.title("Trial Balance Ingestion & Ledger Classification")

    col_u, col_s = st.columns([3, 2])
    with col_u:
        uploaded = st.file_uploader("Upload Annual or Monthly Trial Balance + Budget (.xlsx, .xls, .csv)", type=["xlsx", "xls", "csv"])
        if uploaded is not None:
            up_sig = f"{uploaded.name}:{uploaded.size}"
            if up_sig != st.session_state.get("last_uploaded_sig", ""):
                try:
                    parsed_df, parsed_bgt, has_bgt = parse_uploaded_trial_balance(uploaded)
                    st.session_state.tb_df = parsed_df
                    st.session_state.budget_df = parsed_bgt
                    _queue_profile_updates({"dataset_name": uploaded.name.rsplit(".", 1)[0]})
                    st.session_state.last_uploaded_sig = up_sig
                    st.session_state.tb_version += 1
                    st.session_state.bgt_version += 1
                    msg = f"Loaded {len(parsed_df)} ledger accounts from {uploaded.name}."
                    if has_bgt:
                        msg += " Monthly Budget numbers imported for comparison."
                    st.success(msg)
                    st.rerun()
                except Exception as exc:
                    st.error(f"Upload failed: {exc}")

        # Monthly TB + Budget Template Download
        tpl_buf = io.BytesIO()
        tpl_rows = []
        for _, r in tb_df.iterrows():
            row_d = {
                "Account Code": r["Account Code"],
                "Ledger Name": r["Ledger Name"],
                "Schedule III Group": r["Schedule III Group"],
                "Debit": r["Debit"],
                "Credit": r["Credit"],
            }
            for m in FISCAL_MONTHS:
                row_d[f"{m} Actual"] = r[m] if m in r else 0
                b_match = budget_df[budget_df["P&L Head"] == r["Schedule III Group"]]
                if not b_match.empty:
                    grp_sum = max(1.0, float(tb_df[tb_df["Schedule III Group"] == r["Schedule III Group"]][["Debit", "Credit"]].sum().sum()))
                    share = (float(r["Debit"]) + float(r["Credit"])) / grp_sum
                    row_d[f"{m} Budget"] = round(float(b_match[m].iloc[0]) * share)
                else:
                    row_d[f"{m} Budget"] = 0
            tpl_rows.append(row_d)
        with pd.ExcelWriter(tpl_buf, engine="openpyxl") as writer:
            pd.DataFrame(tpl_rows).to_excel(writer, sheet_name="Monthly TB & Budget", index=False)
            budget_df.to_excel(writer, sheet_name="Budgeted PnL", index=False)
        st.download_button(
            "Download Monthly TB + Budget Template (.xlsx)",
            data=tpl_buf.getvalue(),
            file_name="Monthly_Trial_Balance_With_Budget.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    with col_s:
        st.markdown("**Load Sample ICAI Case Entities**")
        if st.button("Load Apex Precision Manufacturing", use_container_width=True):
            t, b = build_apex_dataset()
            st.session_state.tb_df = t
            st.session_state.budget_df = b
            _queue_profile_updates({
                "dataset_name": "Apex Precision Manufacturing Pvt. Ltd.",
                "fy": "FY 2025-26",
            })
            st.session_state.tb_version += 1
            st.session_state.bgt_version += 1
            st.rerun()
        if st.button("Load Verdant Tech & Analytics", use_container_width=True):
            t, b = build_verdant_dataset()
            st.session_state.tb_df = t
            st.session_state.budget_df = b
            _queue_profile_updates({
                "dataset_name": "Verdant Tech & Analytics Pvt. Ltd.",
                "fy": "FY 2025-26",
            })
            st.session_state.tb_version += 1
            st.session_state.bgt_version += 1
            st.rerun()

    tot_dr = float(tb_df["Debit"].sum())
    tot_cr = float(tb_df["Credit"].sum())
    if abs(tot_dr - tot_cr) <= 5:
        st.success(f"Trial Balance Reconciled: Total Debit = Total Credit = ₹ {tot_dr:,.0f}")
    else:
        st.warning(f"Trial Balance Difference: ₹ {tot_dr - tot_cr:,.0f}")

    edited_tb = st.data_editor(
        tb_df[["Account Code", "Ledger Name", "Schedule III Group", "Debit", "Credit"]],
        column_config={
            "Schedule III Group": st.column_config.SelectboxColumn("Schedule III Group", options=ACCOUNT_GROUPS, required=True),
            "Debit": st.column_config.NumberColumn("Debit (INR)", min_value=0, format="%.0f"),
            "Credit": st.column_config.NumberColumn("Credit (INR)", min_value=0, format="%.0f"),
        },
        use_container_width=True,
        num_rows="dynamic",
        key=f"tb_editor_{st.session_state.tb_version}",
    )
    if st.button("Apply Trial Balance Changes"):
        clean_tb = edited_tb.copy().reset_index(drop=True)
        clean_tb["Account Code"] = clean_tb["Account Code"].fillna("9999").astype(str)
        clean_tb["Ledger Name"] = clean_tb["Ledger Name"].fillna("New Ledger").astype(str)
        clean_tb["Schedule III Group"] = clean_tb["Schedule III Group"].fillna("Operating & Admin Expenses").astype(str)
        clean_tb["Debit"] = pd.to_numeric(clean_tb["Debit"], errors="coerce").fillna(0.0)
        clean_tb["Credit"] = pd.to_numeric(clean_tb["Credit"], errors="coerce").fillna(0.0)
        for m in FISCAL_MONTHS:
            m_vals = []
            for _, r in clean_tb.iterrows():
                is_inc = r["Schedule III Group"] in ("Revenue from Operations", "Other Income")
                net = max(0.0, float(r["Credit"]) - float(r["Debit"])) if is_inc else max(0.0, float(r["Debit"]) - float(r["Credit"]))
                m_vals.append(round(net * SEASONALITY_CURVE[m]))
            clean_tb[m] = m_vals
        st.session_state.tb_df = clean_tb
        st.session_state.tb_version += 1
        st.success("Updated Trial Balance and recalculated P&L and Balance Sheet.")
        st.rerun()

elif nav == "Profit & Loss":
    st.title("Statement of Profit & Loss (Actual vs. Budget)")
    disp = pnl_df.copy()
    disp["Actual"] = disp["Actual"].apply(lambda v: format_money(v, scale_mode))
    disp["Budget"] = disp["Budget"].apply(lambda v: format_money(v, scale_mode))
    disp["Variance"] = disp["Variance"].apply(lambda v: format_money(v, scale_mode))
    disp["Var %"] = disp["Var %"].apply(lambda v: f"{v:+.1f}%")
    st.dataframe(disp[["Particulars", "Actual", "Budget", "Variance", "Var %", "Status"]], use_container_width=True, hide_index=True)

elif nav == "Balance Sheet":
    st.title("Balance Sheet (Schedule III Format)")
    if bs_meta["is_balanced"]:
        st.success("Reconciled: Total Assets equal Equity & Liabilities (Net Profit linked from P&L).")
    else:
        st.error(f"Imbalance detected: {format_money(bs_meta['difference'], scale_mode)}")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("A. Equity & Liabilities")
        e_disp = eq_df.copy()
        e_disp["Amount"] = e_disp["Amount"].apply(lambda v: format_money(v, scale_mode))
        st.dataframe(e_disp, use_container_width=True, hide_index=True)
        st.info(f"Total Equity & Liabilities: {format_money(bs_meta['total_eq_liab'], scale_mode)}")
    with c2:
        st.subheader("B. Assets")
        a_disp = as_df.copy()
        a_disp["Amount"] = a_disp["Amount"].apply(lambda v: format_money(v, scale_mode))
        st.dataframe(a_disp, use_container_width=True, hide_index=True)
        st.info(f"Total Assets: {format_money(bs_meta['total_assets'], scale_mode)}")

    r1, r2, r3 = st.columns(3)
    r1.metric("Current Ratio", f"{bs_meta['current_ratio']:.2f}x")
    r2.metric("Quick Ratio", f"{bs_meta['quick_ratio']:.2f}x")
    r3.metric("Debt-to-Equity", f"{bs_meta['debt_to_equity']:.2f}x")

elif nav == "Budgeted P&L Editor":
    st.title("Editable Monthly Budgeted P&L (INR)")
    st.caption("Edit any monthly value below and click Save Budget Changes. Quick scenarios update targets instantly.")

    b_col1, b_col2, b_col3, b_col4 = st.columns(4)
    if b_col1.button("+10% Revenue Target", use_container_width=True):
        idx = budget_df["P&L Head"] == "Revenue from Operations"
        for m in FISCAL_MONTHS:
            st.session_state.budget_df.loc[idx, m] = (st.session_state.budget_df.loc[idx, m] * 1.1).round()
        st.session_state.bgt_version += 1
        st.rerun()
    if b_col2.button("-5% OpEx & COGS", use_container_width=True):
        idx = budget_df["P&L Head"].isin(["Cost of Materials & Direct Expenses", "Employee Benefit Expenses", "Operating & Admin Expenses"])
        for m in FISCAL_MONTHS:
            st.session_state.budget_df.loc[idx, m] = (st.session_state.budget_df.loc[idx, m] * 0.95).round()
        st.session_state.bgt_version += 1
        st.rerun()
    if b_col3.button("Set Budget = Actuals", use_container_width=True):
        for head, typ, _ in PNL_HEADS:
            sub = tb_df[tb_df["Schedule III Group"] == head]
            idx = budget_df["P&L Head"] == head
            for m in FISCAL_MONTHS:
                val = float(pd.to_numeric(sub[m], errors="coerce").fillna(0).sum()) if (not sub.empty and m in sub.columns) else 0.0
                if val == 0 and not sub.empty:
                    net = float((sub["Credit"] - sub["Debit"]).sum()) if typ == "Income" else float((sub["Debit"] - sub["Credit"]).sum())
                    val = round(max(0.0, net) * SEASONALITY_CURVE[m])
                st.session_state.budget_df.loc[idx, m] = val
        st.session_state.bgt_version += 1
        st.rerun()
    if b_col4.button("Reset Baseline", use_container_width=True):
        st.session_state.budget_df = build_default_budget_from_tb(tb_df)
        st.session_state.bgt_version += 1
        st.rerun()

    edited_bgt = st.data_editor(
        budget_df[["P&L Head", "Type"] + FISCAL_MONTHS],
        disabled=["P&L Head", "Type"],
        use_container_width=True,
        key=f"budget_editor_grid_{st.session_state.bgt_version}",
    )
    if st.button("Save Manual Budget Changes", type="primary"):
        st.session_state.budget_df = edited_bgt
        st.session_state.bgt_version += 1
        st.success("Budgeted P&L updated and synced across all variance reports.")
        st.rerun()

elif nav == "Monthly Trends":
    st.title("Monthly Trends & Variance Matrix")
    metric_choice = st.selectbox("Select Metric", ["Revenue", "Gross Profit", "EBITDA", "PAT"])
    fig_m = go.Figure()
    fig_m.add_bar(x=trends_df["Month"], y=trends_df[f"{metric_choice} Actual"], name="Actual", marker_color="#0f766e")
    fig_m.add_bar(x=trends_df["Month"], y=trends_df[f"{metric_choice} Budget"], name="Budget", marker_color="#60a5fa")
    fig_m.update_layout(barmode="group", height=360, plot_bgcolor="#ffffff", paper_bgcolor="#ffffff")
    st.plotly_chart(fig_m, use_container_width=True)

    var_series = trends_df[f"{metric_choice} Actual"] - trends_df[f"{metric_choice} Budget"]
    colors = ["#059669" if v >= 0 else "#dc2626" for v in var_series]
    fig_v = go.Figure(go.Bar(x=trends_df["Month"], y=var_series, marker_color=colors, name="Variance"))
    fig_v.update_layout(title=f"Monthly {metric_choice} Variance (Actual - Budget)", height=260, plot_bgcolor="#ffffff", paper_bgcolor="#ffffff")
    st.plotly_chart(fig_v, use_container_width=True)

    st.dataframe(trends_df, use_container_width=True, hide_index=True)

elif nav == "Monthly MIS Compare":
    st.title("Monthly MIS Columnar Comparison (Actual vs. Budget)")
    st.caption("Compare every Schedule III P&L line across months side-by-side.")

    scope = st.selectbox(
        "Period Columns",
        ["All 12 Months (Apr-Mar)", "Q1 (Apr-Jun)", "Q2 (Jul-Sep)", "Q3 (Oct-Dec)", "Q4 (Jan-Mar)"],
    )
    scope_map = {
        "All 12 Months (Apr-Mar)": FISCAL_MONTHS,
        "Q1 (Apr-Jun)": ["Apr", "May", "Jun"],
        "Q2 (Jul-Sep)": ["Jul", "Aug", "Sep"],
        "Q3 (Oct-Dec)": ["Oct", "Nov", "Dec"],
        "Q4 (Jan-Mar)": ["Jan", "Feb", "Mar"],
    }
    sel_months = scope_map[scope]

    def m_act(grp: str, month: str, is_inc: bool) -> float:
        sub = tb_df[tb_df["Schedule III Group"] == grp]
        if sub.empty:
            return 0.0
        if month in sub.columns:
            vals = pd.to_numeric(sub[month], errors="coerce").fillna(0.0)
            if vals.sum() > 0:
                return float(vals.sum())
        net = float((sub["Credit"] - sub["Debit"]).sum()) if is_inc else float((sub["Debit"] - sub["Credit"]).sum())
        return round(net * SEASONALITY_CURVE[month])

    def m_bgt(head: str, month: str) -> float:
        r = budget_df[budget_df["P&L Head"] == head]
        return float(r[month].iloc[0]) if not r.empty else 0.0

    line_defs = [
        ("Revenue from Operations", True, lambda m: (m_act("Revenue from Operations", m, True), m_bgt("Revenue from Operations", m))),
        ("Other Income", True, lambda m: (m_act("Other Income", m, True), m_bgt("Other Income", m))),
        ("Total Income", True, lambda m: (m_act("Revenue from Operations", m, True) + m_act("Other Income", m, True), m_bgt("Revenue from Operations", m) + m_bgt("Other Income", m))),
        ("Cost of Materials & Direct Expenses", False, lambda m: (m_act("Cost of Materials & Direct Expenses", m, False), m_bgt("Cost of Materials & Direct Expenses", m))),
        ("Gross Profit", True, lambda m: (m_act("Revenue from Operations", m, True) - m_act("Cost of Materials & Direct Expenses", m, False), m_bgt("Revenue from Operations", m) - m_bgt("Cost of Materials & Direct Expenses", m))),
        ("Employee Benefit Expenses", False, lambda m: (m_act("Employee Benefit Expenses", m, False), m_bgt("Employee Benefit Expenses", m))),
        ("Operating & Admin Expenses", False, lambda m: (m_act("Operating & Admin Expenses", m, False), m_bgt("Operating & Admin Expenses", m))),
        ("EBITDA", True, lambda m: (
            m_act("Revenue from Operations", m, True) + m_act("Other Income", m, True) - m_act("Cost of Materials & Direct Expenses", m, False) - m_act("Employee Benefit Expenses", m, False) - m_act("Operating & Admin Expenses", m, False),
            m_bgt("Revenue from Operations", m) + m_bgt("Other Income", m) - m_bgt("Cost of Materials & Direct Expenses", m) - m_bgt("Employee Benefit Expenses", m) - m_bgt("Operating & Admin Expenses", m),
        )),
        ("Finance Costs", False, lambda m: (m_act("Finance Costs", m, False), m_bgt("Finance Costs", m))),
        ("Depreciation & Amortization", False, lambda m: (m_act("Depreciation & Amortization", m, False), m_bgt("Depreciation & Amortization", m))),
        ("Tax Expense", False, lambda m: (m_act("Tax Expense", m, False), m_bgt("Tax Expense", m))),
        ("Net Profit After Tax (PAT)", True, lambda m: (
            m_act("Revenue from Operations", m, True) + m_act("Other Income", m, True) - m_act("Cost of Materials & Direct Expenses", m, False) - m_act("Employee Benefit Expenses", m, False) - m_act("Operating & Admin Expenses", m, False) - m_act("Finance Costs", m, False) - m_act("Depreciation & Amortization", m, False) - m_act("Tax Expense", m, False),
            m_bgt("Revenue from Operations", m) + m_bgt("Other Income", m) - m_bgt("Cost of Materials & Direct Expenses", m) - m_bgt("Employee Benefit Expenses", m) - m_bgt("Operating & Admin Expenses", m) - m_bgt("Finance Costs", m) - m_bgt("Depreciation & Amortization", m) - m_bgt("Tax Expense", m),
        )),
    ]

    mis_records = []
    for lbl, is_inc_pft, fn in line_defs:
        rec: Dict[str, str] = {"Particulars": lbl}
        fy_a, fy_b = 0.0, 0.0
        for m in FISCAL_MONTHS:
            a, b = fn(m)
            fy_a += a
            fy_b += b
            if m in sel_months:
                v = (a - b) if is_inc_pft else (b - a)
                rec[f"{m} Act"] = format_money(a, scale_mode)
                rec[f"{m} Bgt"] = format_money(b, scale_mode)
                rec[f"{m} Var"] = format_money(v, scale_mode)
        fy_v = (fy_a - fy_b) if is_inc_pft else (fy_b - fy_a)
        rec["FY Act"] = format_money(fy_a, scale_mode)
        rec["FY Bgt"] = format_money(fy_b, scale_mode)
        rec["FY Var"] = format_money(fy_v, scale_mode)
        mis_records.append(rec)

    st.dataframe(pd.DataFrame(mis_records), use_container_width=True, hide_index=True)

elif nav == "ICAI Capstone PDF":
    st.title("ICAI AICA Level-2 Offline Export Kit")

    st.subheader("Edit Company & Candidate Submission Details")
    with st.form("capstone_details_form"):
        e1, e2 = st.columns(2)
        with e1:
            new_comp = st.text_input("Company / Entity Name", value=st.session_state.dataset_name)
            new_fy = st.text_input("Financial Year", value=st.session_state.fy)
            new_mentor = st.text_input("Faculty / Mentor", value=st.session_state.faculty_mentor)
        with e2:
            new_name = st.text_input("Candidate Name", value=st.session_state.cand_name)
            new_reg = st.text_input("ICAI Reg. / Mem. No.", value=st.session_state.cand_reg)
            new_batch = st.text_input("AICA Batch", value=st.session_state.cand_batch)
        submitted = st.form_submit_button("Save Company & Candidate Details", type="primary")

    if submitted:
        _queue_profile_updates({
            "dataset_name": new_comp,
            "fy": new_fy,
            "faculty_mentor": new_mentor,
            "cand_name": new_name,
            "cand_reg": new_reg,
            "cand_batch": new_batch,
        })
        st.success("Company and candidate details updated across all reports and PDF exports.")
        st.rerun()

    st.divider()
    if HAS_FPDF:
        pdf_bytes = generate_presentation_pdf_bytes(
            profile, pnl_df, pnl_totals, eq_df, as_df, bs_meta, trends_df, scale_mode
        )
        st.download_button(
            label="Download 5-Slide Executive Presentation (PDF)",
            data=pdf_bytes,
            file_name="ICAI_AICA_Level2_Offline_Presentation.pdf",
            mime="application/pdf",
            type="primary",
        )
    else:
        st.warning("PDF export requires `fpdf2`. Install it with: `pip install fpdf2`")

    xlsx_buf = io.BytesIO()
    with pd.ExcelWriter(xlsx_buf, engine="openpyxl") as writer:
        tb_df.to_excel(writer, sheet_name="Trial Balance", index=False)
        budget_df.to_excel(writer, sheet_name="Budgeted PnL", index=False)
        pnl_df.to_excel(writer, sheet_name="PnL Variance", index=False)
        trends_df.to_excel(writer, sheet_name="Monthly Trends", index=False)
    st.download_button(
        label="Download Complete MIS Workbook (.xlsx)",
        data=xlsx_buf.getvalue(),
        file_name="FinLedger_MIS_Offline_Workbook.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
