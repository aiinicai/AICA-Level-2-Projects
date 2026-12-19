"""Creates sample_data/Sample_Input_Pack.xlsx (fictitious company) and templates/Blank_Input_Pack.xlsx.
The sample is built by simulating two years of balanced journal entries, so TB, PPE, ageing, equity and cash flow all tie.
Run:  python tools/generate_sample_data.py"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine.cashflow import build_cf_rows  # noqa: E402
from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.loader import empty_pack, pack_to_bytes  # noqa: E402
from engine.utils import fmt, rnd  # noqa: E402

L = 100000  # one lakh, used only to write readable amounts below
GRAN = 1000.0  # rounding granularity in rupees (set per company so figures are exact in the reporting unit)


def r(x):
    return float(round(x / GRAN) * GRAN)


# GL Code, GL Name, Line Code, Sub-head, Detail
CHART = [
    ("1101", "Freehold Land", "BS_PPE", "Freehold land", "Gross"),
    ("1102", "Buildings - Gross Block", "BS_PPE", "Buildings", "Gross"),
    ("1103", "Buildings - Accumulated Depreciation", "BS_PPE", "Buildings", "Accumulated depreciation"),
    ("1104", "Plant & Machinery - Gross Block", "BS_PPE", "Plant and equipment", "Gross"),
    ("1105", "Plant & Machinery - Accumulated Depreciation", "BS_PPE", "Plant and equipment", "Accumulated depreciation"),
    ("1106", "Furniture & Fixtures - Gross Block", "BS_PPE", "Furniture and fixtures", "Gross"),
    ("1107", "Furniture & Fixtures - Accumulated Depreciation", "BS_PPE", "Furniture and fixtures", "Accumulated depreciation"),
    ("1108", "Vehicles - Gross Block", "BS_PPE", "Vehicles", "Gross"),
    ("1109", "Vehicles - Accumulated Depreciation", "BS_PPE", "Vehicles", "Accumulated depreciation"),
    ("1110", "Computers - Gross Block", "BS_PPE", "Computers", "Gross"),
    ("1111", "Computers - Accumulated Depreciation", "BS_PPE", "Computers", "Accumulated depreciation"),
    ("1201", "Investment in Government Securities", "BS_NC_INV", "Investment in government securities (at amortised cost)", ""),
    ("1301", "Security Deposits", "BS_NC_OFA", "Security deposits", ""),
    ("1401", "Capital Advances", "BS_NC_OA", "Capital advances", ""),
    ("1501", "Raw Materials Inventory", "BS_INV", "Raw materials", ""),
    ("1502", "Finished Goods Inventory", "BS_INV", "Finished goods", ""),
    ("1503", "Stores and Spares", "BS_INV", "Stores and spares", ""),
    ("1601", "Trade Receivables - Domestic", "BS_TR", "Unsecured, considered good", ""),
    ("1602", "Trade Receivables - Export", "BS_TR", "Unsecured, considered good", ""),
    ("1701", "Cash on Hand", "BS_CASH", "Cash on hand", ""),
    ("1702", "Bank Current Account - Bank A", "BS_CASH", "Balances with banks in current accounts", ""),
    ("1703", "Bank Current Account - Bank B", "BS_CASH", "Balances with banks in current accounts", ""),
    ("1801", "Fixed Deposits (3-12 months)", "BS_BANK", "Deposits with original maturity of more than 3 months but less than 12 months", ""),
    ("1901", "Interest Accrued on Deposits", "BS_C_OFA", "Interest accrued on fixed deposits", ""),
    ("1902", "Advances to Employees", "BS_C_OFA", "Advances to employees", ""),
    ("2001", "Prepaid Expenses", "BS_C_OA", "Prepaid expenses", ""),
    ("2002", "GST Input Credit", "BS_C_OA", "Balances with government authorities", ""),
    ("2003", "Advances to Suppliers", "BS_C_OA", "Advances to suppliers", ""),
    ("3001", "Equity Share Capital", "BS_ESC", "Issued, subscribed and fully paid-up equity shares", ""),
    ("3101", "Securities Premium", "BS_OE", "Securities premium", ""),
    ("3102", "General Reserve", "BS_OE", "General reserve", ""),
    ("3103", "Retained Earnings (Opening)", "BS_OE", "Retained earnings", ""),
    ("3104", "OCI Reserve (Opening)", "BS_OE", "Other comprehensive income", ""),
    ("4001", "Term Loan from Bank - Non-current", "BS_NC_BORR", "Term loans from banks (secured)", ""),
    ("4002", "Vehicle Loans - Non-current", "BS_NC_BORR", "Vehicle loans (secured)", ""),
    ("4101", "Provision for Gratuity - Non-current", "BS_NC_PROV", "Provision for gratuity", ""),
    ("4102", "Provision for Leave Encashment - Non-current", "BS_NC_PROV", "Provision for compensated absences", ""),
    ("4201", "Deferred Tax Liability", "BS_DTL", "Deferred tax liabilities (net)", ""),
    ("5001", "Cash Credit from Bank", "BS_C_BORR", "Cash credit from banks (secured)", ""),
    ("5002", "Current Maturities of Term Loan", "BS_C_BORR", "Current maturities of long-term borrowings", ""),
    ("5101", "Sundry Creditors - MSME", "BS_TP_MSME", "Micro and small enterprises", ""),
    ("5102", "Sundry Creditors - Others", "BS_TP_OTH", "Others", ""),
    ("5201", "Interest Accrued on Borrowings", "BS_C_OFL", "Interest accrued but not due on borrowings", ""),
    ("5202", "Salary and Wages Payable", "BS_C_OFL", "Employee benefits payable", ""),
    ("5301", "Statutory Dues Payable", "BS_C_OL", "Statutory dues payable", ""),
    ("5302", "Advance from Customers", "BS_CONTRACT_LIAB", "Advances from customers", ""),
    ("5401", "Provision for Gratuity - Current", "BS_C_PROV", "Provision for gratuity (current)", ""),
    ("5402", "Provision for Leave Encashment - Current", "BS_C_PROV", "Provision for compensated absences (current)", ""),
    ("5501", "Provision for Income Tax (net of advance tax)", "BS_CTL", "Provision for income tax (net of advance tax)", ""),
    ("6001", "Sales - Domestic", "PL_REV", "Sale of products", ""),
    ("6002", "Sales - Export", "PL_REV", "Sale of products", ""),
    ("6003", "Scrap Sales", "PL_REV", "Other operating revenue - sale of scrap", ""),
    ("6101", "Interest on Fixed Deposits", "PL_OI", "Interest income on bank deposits", ""),
    ("6102", "Profit on Sale of Fixed Assets", "PL_OI", "Profit on sale of property, plant and equipment", ""),
    ("6103", "Miscellaneous Income", "PL_OI", "Miscellaneous income", ""),
    ("7001", "Raw Material Consumed", "PL_COMC", "Raw materials consumed", ""),
    ("7101", "Changes in Inventory - Finished Goods", "PL_CHINV", "Finished goods", ""),
    ("7201", "Salaries, Wages and Bonus", "PL_EMP", "Salaries, wages and bonus", ""),
    ("7202", "Contribution to PF and ESI", "PL_EMP", "Contribution to provident and other funds", ""),
    ("7203", "Gratuity Expense", "PL_EMP", "Gratuity", ""),
    ("7204", "Staff Welfare", "PL_EMP", "Staff welfare expenses", ""),
    ("7301", "Interest on Term Loans", "PL_FIN", "Interest on borrowings", ""),
    ("7302", "Interest on Cash Credit", "PL_FIN", "Interest on borrowings", ""),
    ("7303", "Bank Charges and Processing Fees", "PL_FIN", "Other borrowing costs", ""),
    ("7401", "Depreciation", "PL_DEP", "Depreciation on property, plant and equipment", ""),
    ("7501", "Power and Fuel", "PL_OTH", "Power and fuel", ""),
    ("7502", "Rent", "PL_OTH", "Rent", ""),
    ("7503", "Repairs to Machinery", "PL_OTH", "Repairs and maintenance - machinery", ""),
    ("7504", "Insurance", "PL_OTH", "Insurance", ""),
    ("7505", "Rates and Taxes", "PL_OTH", "Rates and taxes", ""),
    ("7506", "Freight Outward", "PL_OTH", "Freight and forwarding", ""),
    ("7507", "Advertisement", "PL_OTH", "Advertisement and sales promotion", ""),
    ("7508", "Legal and Professional", "PL_OTH", "Legal and professional fees", ""),
    ("7509", "Audit Fees", "PL_OTH", "Payment to auditors", ""),
    ("7510", "CSR Expenditure", "PL_OTH", "Corporate social responsibility expenditure", ""),
    ("7511", "Travelling and Conveyance", "PL_OTH", "Travelling and conveyance", ""),
    ("7512", "Miscellaneous Expenses", "PL_OTH", "Miscellaneous expenses", ""),
    ("8001", "Current Tax", "PL_TAX_CUR", "Current tax", ""),
    ("8002", "Deferred Tax Expense", "PL_TAX_DEF", "Deferred tax", ""),
    ("8101", "Remeasurement of Defined Benefit Plans", "PL_OCI_A", "Remeasurement gains/(losses) on defined benefit plans", ""),
    ("8102", "Tax on OCI Items", "PL_OCI_A_TAX", "Income tax relating to items that will not be reclassified", ""),
]
LEASE_GLS = [
    ("1150", "Right of Use Asset - Buildings (net)", "BS_ROU", "Right-of-use assets - buildings", "Gross"),
    ("4050", "Lease Liability - Non-current", "BS_NC_LEASE", "Lease liabilities - non-current", ""),
    ("5050", "Lease Liability - Current", "BS_C_LEASE", "Lease liabilities - current", ""),
    ("7304", "Interest on Lease Liabilities", "PL_FIN", "Interest on lease liabilities", ""),
    ("7402", "Depreciation on Right of Use Assets", "PL_DEP", "Depreciation on right-of-use assets", ""),
]
INVPROP_GLS = [
    ("1250", "Investment Property - Commercial Complex", "BS_INV_PROP", "Investment property - buildings", "Gross"),
    ("6104", "Rental Income from Investment Property", "PL_OI", "Rental income", ""),
]
FULL_GLS = [  # extra accounts for the comprehensive demo (every major note)
    ("1130", "ERP Software Licences - Gross Block", "BS_INTANG", "Computer software", "Gross"),
    ("1131", "ERP Software Licences - Accumulated Amortisation", "BS_INTANG", "Computer software", "Accumulated depreciation"),
    ("1140", "Capital Work in Progress - Plant Expansion", "BS_CWIP", "Capital work-in-progress", ""),
    ("1260", "Investment in Subsidiary - Bharat Power Pvt Ltd", "BS_NC_INV", "Investment in subsidiaries (at cost)", ""),
    ("1270", "Quoted Equity Investments at FVOCI", "BS_NC_INV", "Equity instruments at FVOCI", ""),
    ("1280", "Liquid Mutual Fund Units", "BS_C_INV", "Investments in mutual funds (at FVTPL)", ""),
    ("1290", "Goodwill on Business Acquisition", "BS_GOODWILL", "Goodwill", ""),
    ("1310", "Loan to Subsidiary", "BS_NC_LOANS", "Loans to related parties (non-current)", ""),
    ("1603", "Allowance for Expected Credit Loss", "BS_TR", "Less: Allowance for expected credit loss", ""),
    ("1802", "Bank - Unpaid Dividend Account", "BS_BANK", "Earmarked balances - unpaid dividend accounts", ""),
    ("2010", "Unbilled Revenue", "BS_CONTRACT_ASSETS", "Unbilled revenue", ""),
    ("3105", "Share Options Outstanding Account", "BS_OE", "Share options outstanding account", ""),
    ("4004", "Non-Convertible Debentures (Secured)", "BS_NC_BORR", "Non-convertible debentures (secured)", ""),
    ("4301", "Deferred Government Grant - Capital Subsidy", "BS_NC_OL", "Deferred government grant (non-current)", ""),
    ("5204", "Unpaid Dividends", "BS_C_OFL", "Unpaid dividends", ""),
    ("5403", "Provision for Warranty - Current", "BS_C_PROV", "Provision for warranty (current)", ""),
    ("6106", "Dividend Income from Subsidiary", "PL_OI", "Dividend income", ""),
    ("7205", "Employee Stock Option Expense", "PL_EMP", "Share-based payment expense", ""),
    ("7403", "Amortisation of Intangible Assets", "PL_DEP", "Amortisation of intangible assets", ""),
    ("7513", "Provision for Expected Credit Loss", "PL_OTH", "Provision for expected credit loss", ""),
    ("7514", "Warranty Expenses", "PL_OTH", "Warranty expenses", ""),
    ("8103", "OCI - Fair Value Change on FVOCI Equity", "PL_OCI_A", "Fair value changes on equity instruments through OCI", ""),
]
ALL_GLS = CHART + LEASE_GLS + INVPROP_GLS + FULL_GLS
NAME = {c[0]: c[1] for c in ALL_GLS}
LINE = {c[0]: c[2] for c in ALL_GLS}
SUBH = {c[0]: c[3] for c in ALL_GLS}
PL_GLS = [c[0] for c in ALL_GLS if c[2].startswith("PL_")]
BANK, CLASSES = "1702", [("Freehold land", "1101", None, 0), ("Buildings", "1102", "1103", 0.0317),
                         ("Plant and equipment", "1104", "1105", 0.0633), ("Furniture and fixtures", "1106", "1107", 0.095),
                         ("Vehicles", "1108", "1109", 0.1188), ("Computers", "1110", "1111", 0.3167)]

OPENING = {  # 31 March 2024, rupees, debit +
    "1101": 120 * L, "1102": 450 * L, "1103": -90 * L, "1104": 980 * L, "1105": -320 * L, "1106": 45 * L, "1107": -18 * L,
    "1108": 62 * L, "1109": -24 * L, "1110": 28 * L, "1111": -16 * L, "1201": 50 * L, "1301": 18 * L, "1401": 10 * L,
    "1501": 340 * L, "1502": 210 * L, "1503": 35 * L, "1601": 920 * L, "1602": 240 * L, "1701": 2 * L, "1702": 150 * L,
    "1703": 40 * L, "1801": 100 * L, "1901": 3 * L, "1902": 6 * L, "2001": 12 * L, "2002": 48 * L, "2003": 22 * L,
    "3001": -500 * L, "3101": -250 * L, "3102": -300 * L, "3104": -2 * L, "4001": -600 * L, "4002": -18 * L,
    "4101": -62 * L, "4102": -28 * L, "4201": -74 * L, "5001": -280 * L, "5002": -150 * L, "5101": -160 * L,
    "5102": -540 * L, "5201": -4 * L, "5202": -38 * L, "5301": -32 * L, "5302": -26 * L, "5401": -8 * L, "5402": -6 * L,
    "5501": -12 * L,
}
OPENING["3103"] = -sum(OPENING.values())

YEARS = {
    "PY": dict(sales_d=5850, sales_e=1320, scrap=85, int_inc=7.5, misc=12, rm_cons=4610, rm_close=385, fg_close=245, stores_close=38,
               tr_close=(1010, 270), tp_close=(185, 610), salaries=560, pf=42, welfare=18, grat_exp=16, grat_paid=9, remeas=4,
               leave_exp=8, leave_paid=5, emp_dues=44, grat_cur=9, leave_cur=7,
               other={"7501": 310, "7502": 36, "7503": 48, "7504": 14, "7505": 6, "7506": 185, "7507": 22, "7508": 18, "7509": 6, "7510": 9, "7511": 26, "7512": 14},
               additions={"Plant and equipment": 140, "Computers": 8, "Furniture and fixtures": 5}, disposal=None, cap_adv=15,
               inv_purch=25, fd_net=20, tl_new=0, tl_reclass=150, veh_repay=6, cc_close=310, int_tl=64, int_cc=27, bank_ch=4,
               ctl_close=15, dividend=50, to_gr=0, stat=36, adv_cust=30, prepaid=14, gst=52, adv_sup=25, emp_adv=7),
    "CY": dict(sales_d=6840, sales_e=1560, scrap=102, int_inc=9.2, misc=14, rm_cons=5420, rm_close=460, fg_close=295, stores_close=44,
               tr_close=(1195, 330), tp_close=(220, 705), salaries=648, pf=49, welfare=21, grat_exp=18.5, grat_paid=11, remeas=6,
               leave_exp=9, leave_paid=6, emp_dues=51, grat_cur=10, leave_cur=8,
               other={"7501": 362, "7502": 38, "7503": 55, "7504": 16, "7505": 7, "7506": 216, "7507": 31, "7508": 20, "7509": 7, "7510": 11, "7511": 30, "7512": 17},
               additions={"Buildings": 60, "Plant and equipment": 225, "Vehicles": 18, "Computers": 12},
               disposal=("Vehicles", 14, 9, 7.5), cap_adv=8, inv_purch=0, fd_net=35, tl_new=200, tl_reclass=170, veh_repay=6,
               cc_close=240, int_tl=62, int_cc=25, bank_ch=5, ctl_close=18, dividend=75, to_gr=100, stat=41, adv_cust=24,
               prepaid=16, gst=61, adv_sup=19, emp_adv=8),
}


YEARS["PY"].update(lease=dict(new=300, dep=60, int=25, pay=75, cur=70), rent=36,
                   full=dict(sw_add=20, amort=6, cwip_add=40, mf_buy=50, fvoci=8, ecl=6, warranty=10, warr_used=7, sbp=8, div_inc=12, unbilled=30))
YEARS["CY"].update(lease=dict(new=120, dep=72, int=30, pay=85, cur=80), rent=40,
                   full=dict(sw_add=15, amort=8, cwip_add=90, mf_buy=80, fvoci=12, ecl=8, warranty=12, warr_used=9, sbp=12, div_inc=15, unbilled=42))
FULL_OPENING = {"1130": 40, "1131": -12, "1140": 0, "1260": 250, "1270": 60, "1280": 0, "1290": 85, "1310": 120, "1603": -10, "1802": 4,
                "2010": 25, "3105": 0, "4004": -300, "4301": -45, "5204": -4, "5403": -6}


def simulate(bal, p, scale=1, feats=()):
    """Apply one year of journals. Returns (closing balances incl. P&L, cash-flow tags, PPE movement rows, equity moves, info)."""
    L = 100000 * scale  # noqa: N806 - lakh multiplier scaled for the company size
    b = dict(bal)
    info = {"grat_open": -(b.get("4101", 0) + b.get("5401", 0)), "rou_open": b.get("1150", 0.0)}
    for g in PL_GLS:
        b[g] = 0.0
    tags = {}

    def j(entries, tag=None):
        entries = {k: r(v) for k, v in entries.items()}
        assert abs(sum(entries.values())) < 1, entries
        for k, v in entries.items():
            b[k] = b.get(k, 0.0) + v
        if tag:
            tags[tag] = tags.get(tag, 0.0) + sum(v for k, v in entries.items() if k in ("1701", "1702", "1703"))

    def to_target(gl, target_lakhs, counter=BANK, tag=None):
        delta = r(target_lakhs * L) * (-1 if "3000" <= gl < "6000" else 1) - b.get(gl, 0.0)
        if delta:
            j({gl: delta, counter: -delta}, tag)

    # revenue and collections
    j({"1601": p["sales_d"] * L, "6001": -p["sales_d"] * L})
    j({"1602": p["sales_e"] * L, "6002": -p["sales_e"] * L})
    j({BANK: p["scrap"] * L, "6003": -p["scrap"] * L})
    j({BANK: p["misc"] * L, "6103": -p["misc"] * L})
    j({BANK: p["int_inc"] * L, "6101": -p["int_inc"] * L}, "CF_INT_RECD")
    to_target("1601", p["tr_close"][0])
    to_target("1602", p["tr_close"][1])
    # materials: purchases on credit (30% MSME / 70% others), consumption, finished goods
    purchases = p["rm_close"] * L - b["1501"] + p["rm_cons"] * L
    j({"1501": purchases, "5101": -r(purchases * 0.3), "5102": -(r(purchases) - r(purchases * 0.3))})
    j({"7001": p["rm_cons"] * L, "1501": -p["rm_cons"] * L})
    fg = p["fg_close"] * L - b["1502"]
    j({"1502": fg, "7101": -fg})
    to_target("1503", p["stores_close"])
    # other expenses paid in cash
    for gl, amt in p["other"].items():
        j({gl: amt * L, BANK: -amt * L})
    to_target("5101", p["tp_close"][0])
    to_target("5102", p["tp_close"][1])
    # employees
    j({"7201": p["salaries"] * L, BANK: -p["salaries"] * L})
    j({"7202": p["pf"] * L, BANK: -p["pf"] * L})
    j({"7204": p["welfare"] * L, BANK: -p["welfare"] * L})
    to_target("5202", p["emp_dues"], counter="7201")
    j({"7203": p["grat_exp"] * L, "4101": -p["grat_exp"] * L})
    j({"4101": p["grat_paid"] * L, BANK: -p["grat_paid"] * L})
    j({"8101": p["remeas"] * L, "4101": -p["remeas"] * L})
    j({"4201": r(p["remeas"] * L * 0.25168), "8102": -r(p["remeas"] * L * 0.25168)})
    j({"7201": p["leave_exp"] * L, "4102": -p["leave_exp"] * L})
    j({"4102": p["leave_paid"] * L, BANK: -p["leave_paid"] * L})
    to_target("5401", p["grat_cur"], counter="4101")
    to_target("5402", p["leave_cur"], counter="4102")
    # other working capital items settled through bank
    for gl, key in (("5301", "stat"), ("5302", "adv_cust"), ("2001", "prepaid"), ("2002", "gst"), ("2003", "adv_sup"), ("1902", "emp_adv")):
        to_target(gl, p[key])
    # PPE
    ppe_rows, dep_total = [], 0.0
    for cls, g_gl, d_gl, rate in CLASSES:
        add = p["additions"].get(cls, 0) * L
        gross_open, dep_open = b[g_gl], -b.get(d_gl, 0.0) if d_gl else 0.0
        if add:
            j({g_gl: add, BANK: -add}, "CF_PPE_PURCH")
        disp_g = disp_d = 0.0
        if p["disposal"] and p["disposal"][0] == cls:
            _, dg, dd, proceeds = p["disposal"]
            disp_g, disp_d = dg * L, dd * L
            gain = proceeds * L - (disp_g - disp_d)
            j({BANK: proceeds * L, d_gl: disp_d, g_gl: -disp_g, "6102": -gain}, "CF_PPE_SALE")
        dep = r((gross_open - disp_g) * rate + add * rate / 2) if d_gl else 0.0
        if dep:
            j({"7401": dep, d_gl: -dep})
        dep_total += dep
        ppe_rows.append({"Asset Class": cls, "Gross Opening": gross_open, "Additions": add, "Disposals": disp_g,
                         "Dep Opening": dep_open, "Dep For Year": dep, "Dep On Disposals": disp_d})
    to_target("1401", p["cap_adv"], tag="CF_PPE_PURCH")
    if p["inv_purch"]:
        j({"1201": p["inv_purch"] * L, BANK: -p["inv_purch"] * L}, "CF_INV_PURCH")
    j({"1801": p["fd_net"] * L, BANK: -p["fd_net"] * L}, "CF_DEP_PLACED")
    # borrowings
    if p["tl_new"]:
        j({BANK: p["tl_new"] * L, "4001": -p["tl_new"] * L}, "CF_BORR_PROC")
    j({"5002": -b["5002"], BANK: b["5002"]}, "CF_BORR_REPAY")  # repay opening current maturities
    j({"4001": p["tl_reclass"] * L, "5002": -p["tl_reclass"] * L})
    j({"4002": p["veh_repay"] * L, BANK: -p["veh_repay"] * L}, "CF_BORR_REPAY")
    cc_delta = -p["cc_close"] * L - b["5001"]
    j({"5001": cc_delta, BANK: -cc_delta}, "CF_BORR_PROC" if cc_delta < 0 else "CF_BORR_REPAY")
    for gl, amt in (("7301", p["int_tl"]), ("7302", p["int_cc"]), ("7303", p["bank_ch"])):
        j({gl: amt * L, BANK: -amt * L}, "CF_INT_PAID")
    # leases (Ind AS 116) and investment property
    if "lease" in feats:
        lp = p["lease"]
        if lp["new"]:
            j({"1150": lp["new"] * L, "4050": -lp["new"] * L})
        j({"7402": lp["dep"] * L, "1150": -lp["dep"] * L})
        j({"7304": lp["int"] * L, "4050": -lp["int"] * L})
        j({"4050": lp["pay"] * L, BANK: -lp["pay"] * L}, "CF_LEASE_PAY")
        to_target("5050", lp["cur"], counter="4050")
        info.update(rou_add=lp["new"] * L, rou_dep=lp["dep"] * L)
    if "invprop" in feats:
        j({BANK: p["rent"] * L, "6104": -p["rent"] * L})
    if "full" in feats:
        fp = p["full"]
        j({"1130": fp["sw_add"] * L, BANK: -fp["sw_add"] * L}, "CF_PPE_PURCH")
        j({"7403": fp["amort"] * L, "1131": -fp["amort"] * L})
        j({"1140": fp["cwip_add"] * L, BANK: -fp["cwip_add"] * L}, "CF_PPE_PURCH")
        j({"1280": fp["mf_buy"] * L, BANK: -fp["mf_buy"] * L}, "CF_INV_PURCH")
        j({"1270": fp["fvoci"] * L, "8103": -fp["fvoci"] * L})
        j({"8102": r(fp["fvoci"] * L * 0.1426), "4201": -r(fp["fvoci"] * L * 0.1426)})
        j({"7513": fp["ecl"] * L, "1603": -fp["ecl"] * L})
        j({"7514": fp["warranty"] * L, "5403": -fp["warranty"] * L})
        j({"5403": fp["warr_used"] * L, BANK: -fp["warr_used"] * L})
        j({"7205": fp["sbp"] * L, "3105": -fp["sbp"] * L})
        j({BANK: fp["div_inc"] * L, "6106": -fp["div_inc"] * L})
        to_target("2010", fp["unbilled"], counter="6001")
        info.update(ecl=fp["ecl"] * L, warranty=fp["warranty"] * L, warr_used=fp["warr_used"] * L, sbp=fp["sbp"] * L, fvoci=fp["fvoci"] * L)
    info.update(grat_cost=p["grat_exp"] * L, grat_remeas=p["remeas"] * L, grat_paid=p["grat_paid"] * L)
    # taxes
    pbt = -sum(b[g] for g in PL_GLS if LINE[g] not in ("PL_TAX_CUR", "PL_TAX_DEF", "PL_OCI_A", "PL_OCI_A_TAX"))
    cur_tax, def_tax = r(pbt * 0.244), r(pbt * 0.008)
    j({"8001": cur_tax, "5501": -cur_tax})
    j({"8002": def_tax, "4201": -def_tax})
    paid = -b["5501"] - p["ctl_close"] * L
    j({"5501": paid, BANK: -paid}, "CF_TAXPAID")
    # equity
    moves = []
    if "full" in feats:
        moves.append(("Share options outstanding account", "Share-based payments", p["full"]["sbp"] * L))
    j({"3103": p["dividend"] * L, BANK: -p["dividend"] * L}, "CF_DIV_PAID")
    moves.append(("Retained earnings", "Dividends paid", -p["dividend"] * L))
    if p["to_gr"]:
        j({"3103": p["to_gr"] * L, "3102": -p["to_gr"] * L})
        moves += [("Retained earnings", "Transfer to general reserve", -p["to_gr"] * L),
                  ("General reserve", "Transfer to general reserve", p["to_gr"] * L)]
    info["grat_close"] = -(b.get("4101", 0) + b.get("5401", 0))
    info["rou_close"] = b.get("1150", 0.0)
    return b, tags, ppe_rows, moves, info


def roll_forward(b):
    nb = dict(b)
    pat = -sum(b[g] for g in PL_GLS if not LINE[g].startswith("PL_OCI"))
    oci = -sum(b[g] for g in PL_GLS if LINE[g].startswith("PL_OCI"))
    nb["3103"] = b["3103"] - pat
    nb["3104"] = b["3104"] - oci
    for g in PL_GLS:
        nb[g] = 0.0
    return nb


def line_value(b, code, nature):
    s = sum(v for g, v in b.items() if LINE.get(g) == code)
    return s if nature == "debit" else -s




# ------------------------------------------------------------------ demo companies (written as import kits)
import json  # noqa: E402
import shutil  # noqa: E402

from engine.forms import company_workbook, je_template  # noqa: E402
from engine.loader import _normalise  # noqa: E402
from engine.mapper import Mapper  # noqa: E402

SPECS = [
    dict(kit="Test kit - Bharat Steelworks Limited (comprehensive)", name="Bharat Steelworks Limited", cin="L27100MH1998PLC999101", pan="AABCB9991F",
         type="Public Limited", listed="Yes", activity="manufacture and sale of steel products and captive power generation", inc="1998-04-12",
         unit="Crores", scale=30, code=lambda c: "00" + c + "0000", feats=("lease", "invprop", "full"), tb_format="sap",
         office="Steel House, 21 Demo Marg, Nariman Point, Mumbai 400021", email="secretarial@bharatsteel.demo", web="www.bharatsteel.demo",
         people=[("Vikram Rao", "Managing Director", "Chairman and Managing Director", "DIN", "08880011", "Yes", "Yes"),
                 ("Anjali Kapoor", "Independent Director", "Independent Director", "DIN", "08880012", "Yes", "Yes"),
                 ("Rajiv Menon", "Chief Financial Officer", "Chief Financial Officer", "PAN", "AAAPM9911K", "Yes", "No"),
                 ("Pooja Shah", "Company Secretary", "Company Secretary", "Membership No", "A88801", "Yes", "No")],
         auditor=("Demo Mehta & Co LLP", "100001W/W100001", "Kiran Joshi", "120001", "26120001BXYZAB1234"), place="Mumbai", sign="2026-05-14",
         segments=("Steel", "Power"), holders=[("Rao Family Holdings Private Limited", "Yes", 0.46, 0.45), ("Vikram Rao", "Yes", 0.08, 0.08),
                                              ("Demo Mutual Fund", "No", 0.12, 0.11), ("Foreign portfolio investors", "No", 0.14, 0.15), ("Public and others", "No", 0.20, 0.21)],
         answers_no=("Q25", "Q26")),
    dict(kit="Demo - Navya Demo Industries Private Limited", name="Navya Demo Industries Private Limited", cin="U25209MH2015PTC999999",
         pan="AAFCN9999Q", type="Private Limited", listed="No", activity="manufacture and sale of engineered polymer components", inc="2015-06-18",
         unit="Lakhs", scale=1, code=lambda c: c, feats=(), tb_format="drcr", office="Plot 12, Demo Industrial Estate, Andheri (East), Mumbai 400093",
         email="accounts@navya.demo", web="", people=[("Arjun Mehta", "Managing Director", "Managing Director", "DIN", "09999901", "Yes", "Yes"),
                                                       ("Kavita Mehta", "Director", "Director", "DIN", "09999902", "Yes", "Yes")],
         auditor=("Demo & Associates", "999999W", "Rahul Desai", "199999", ""), place="Mumbai", sign="2026-05-22", segments=None,
         holders=[("Arjun Mehta", "Yes", 0.44, 0.42), ("Kavita Mehta", "Yes", 0.28, 0.28), ("Mehta Family Trust", "Yes", 0.12, 0.14),
                  ("Rohan Shah", "No", 0.10, 0.10), ("Others (12 shareholders)", "No", 0.06, 0.06)], answers_no=None),
]


def build_company(spec, cfg):
    global GRAN
    lay = cfg["layout"]
    items = {it["code"]: it for st in lay["statements"].values() for it in st["items"] if it["type"] == "line"}
    k, feats, code = spec["scale"], spec["feats"], spec["code"]
    div = cfg["settings"]["units"][spec["unit"]]
    GRAN = div / 100.0
    opening = {g: v * k for g, v in OPENING.items() if g != "3103"}
    if "invprop" in feats:
        opening["1250"] = 400 * L * k
    if "full" in feats:
        opening.update({g: v * L * k for g, v in FULL_OPENING.items()})
    opening["3103"] = -sum(opening.values())
    gls = list(CHART) + (LEASE_GLS if "lease" in feats else []) + (INVPROP_GLS if "invprop" in feats else []) + (FULL_GLS if "full" in feats else [])
    py, tags_py, ppe_py, mv_py, info_py = simulate(opening, YEARS["PY"], k, feats)
    cy_open = roll_forward(py)
    cy, tags_cy, ppe_cy, mv_cy, info_cy = simulate(cy_open, YEARS["CY"], k, feats)
    for nm, bal in (("PY", py), ("CY", cy)):
        assert abs(sum(bal.values())) < 1, nm
    u = L * k
    adjustments = [("AJE-01", "AJE", "2026-03-31", "7501", "Provision for power cost of March 2026", 3 * u, 0, "Unrecorded liability found in cut-off testing"),
                   ("AJE-01", "AJE", "2026-03-31", "5102", "Provision for power cost of March 2026", 0, 3 * u, "Unrecorded liability found in cut-off testing"),
                   ("RJE-01", "RJE", "2026-03-31", "2003", "Debit balances in creditors shown as advances", 2 * u, 0, "Presentation - Schedule III"),
                   ("RJE-01", "RJE", "2026-03-31", "5102", "Debit balances in creditors shown as advances", 0, 2 * u, "Presentation - Schedule III")]
    adjustments += [(n, t, d, g, ds, dr * u, cr_ * u, rs) for n, t, d, g, ds, dr, cr_, rs in spec.get("extra_adj", ())]
    cy_final = dict(cy)
    for _, t_, _, gl, _, dr, crd, _ in adjustments:
        if cfg["schema"]["adjustment_types"][t_]["year"] == "CY":
            cy_final[gl] += dr - crd

    def lv(b, c):
        return line_value(b, c, items[c]["nature"])

    def sub_val(b, c, sub):
        return sum(v for g, v in b.items() if LINE.get(g) == c and SUBH[g] == sub) * (1 if items[c]["nature"] == "debit" else -1)
    pbt_py = -sum(py[g] for g in PL_GLS if LINE[g] not in ("PL_TAX_CUR", "PL_TAX_DEF", "PL_OCI_A", "PL_OCI_A_TAX"))

    def get_py(kind, c, row):
        if kind == "line":
            return (pbt_py if row["ref"] == "PL_PBT" else lv(py, row["ref"])) * row.get("sign", 1)
        if kind == "subhead":
            return sub_val(py, row["ref"], row["subhead"]) * row.get("sign", 1)
        if kind == "wc":
            o, cl = line_value(opening, c, row["nature"]), line_value(py, c, row["nature"])
            return (o - cl) if row["nature"] == "debit" else (cl - o)
        if kind == "opening":
            return sum(opening[g] for g in ("1701", "1702", "1703"))
        return tags_py.get(c, 0.0)
    py_cf = build_cf_rows(cfg["cashflow"], lay, get_py)
    assert abs(next(x for x in py_cf if x["code"] == "CF_CLOSE")["value"] - sum(py[g] for g in ("1701", "1702", "1703"))) < 1, "PY cash flow"

    a = spec["auditor"]
    shares = 5000000 * k
    company = {"Company Name": spec["name"], "CIN": spec["cin"], "PAN": spec["pan"], "Registered Office": spec["office"], "Company Type": spec["type"],
               "Listed": spec["listed"], "Principal Activity": spec["activity"], "Date of Incorporation": spec["inc"], "Email": spec["email"], "Website": spec["web"],
               "Framework": cfg["framework"], "Financial Year End": "2026-03-31", "Previous Year End": "2025-03-31", "Currency Symbol": "₹",
               "Reporting Unit": spec["unit"], "Decimals": "2", "Face Value per Share": "10", "Authorised Shares": str(int(shares * 1.5)),
               "Weighted Average Shares CY": str(shares), "Weighted Average Shares PY": str(shares), "Diluted Weighted Average Shares CY": str(shares),
               "Diluted Weighted Average Shares PY": str(shares), "Auditor Firm": a[0], "Auditor FRN": a[1], "Audit Partner": a[2], "Partner Membership No": a[3],
               "Auditor UDIN": a[4], "Place of Signing": spec["place"], "Date of Signing": spec["sign"]}
    pack = empty_pack(cfg)
    pack["Company"] = pd.DataFrame({"Field": list(company), "Value": list(company.values())})
    pack["People"] = pd.DataFrame([{"Order": i + 1, "Name": n, "Role": r_, "Designation": d, "ID Type": it, "ID Number": idn, "Signs FS": sf, "Signs Board Report": sb}
                                   for i, (n, r_, d, it, idn, sf, sb) in enumerate(spec["people"])])
    grp = {"BS": lambda c: "Assets" if items[c]["nature"] == "debit" else ("Equity" if c in ("BS_ESC", "BS_OE") else "Liabilities"),
           "PL": lambda c: "Income" if items[c]["nature"] == "credit" and not c.startswith("PL_OCI") else ("OCI" if c.startswith("PL_OCI") else "Expenses")}

    def tbrow(g):
        o, c_ = cy_open.get(g[0], 0.0), cy.get(g[0], 0.0)
        po, pc = opening.get(g[0], 0.0), py.get(g[0], 0.0)
        return {"GL Code": code(g[0]), "GL Name": g[1], "ERP Group": grp[g[2][:2]](g[2]), "GL Type": "ERP",
                "Opening": o, "Period Dr": max(c_ - o, 0.0), "Period Cr": max(o - c_, 0.0), "CY Closing": c_,
                "PY Opening": po, "PY Period Dr": max(pc - po, 0.0), "PY Period Cr": max(po - pc, 0.0), "PY Closing": pc}
    pack["TB"] = pd.DataFrame([tbrow(g) for g in gls])
    mp = Mapper(cfg)
    ids = pd.DataFrame([{"GL Code": code(g[0]), "Map ID": mp.by_fields[(g[2], g[3], g[4])]} for g in gls])
    pack["Mapping"] = mp.to_mapping(ids)
    pack["Adjustments"] = pd.DataFrame([(n, t, d, code(g), ds, dr, cr_, rs) for n, t, d, g, ds, dr, cr_, rs in adjustments],
                                       columns=["Adj No", "Type", "Date", "GL Code", "Description", "Debit", "Credit", "Reason"])
    cf = pack["CF_Inputs"].copy()
    cf["CY"] = cf["Code"].map(lambda c: tags_cy.get(c, 0.0))
    cf["PY"] = cf["Code"].map(lambda c: tags_py.get(c, 0.0))
    extra = [{"Code": x["code"], "Particulars": x["label"] + " (previous year)", "CY": 0.0, "PY": x["value"]}
             for x in py_cf if x["kind"] == "row" and x["code"] not in set(cf["Code"]) and x["code"] != "CF_OPEN"]
    extra.append({"Code": cfg["cashflow"]["opening_cash_code"], "Particulars": "Cash and cash equivalents at the beginning of previous year",
                  "CY": 0.0, "PY": get_py("opening", None, None)})
    pack["CF_Inputs"] = pd.concat([cf, pd.DataFrame(extra)], ignore_index=True)
    pack["Equity_Movements"] = pd.DataFrame([{"Component": c, "Movement": m, "CY": 0.0, "PY": v} for c, m, v in mv_py] +
                                            [{"Component": c, "Movement": m, "CY": v, "PY": 0.0} for c, m, v in mv_cy]
                                            ).groupby(["Component", "Movement"], as_index=False, sort=False).sum()
    pack["PPE_Movement"] = pd.DataFrame([dict(Year="PY", **x) for x in ppe_py] + [dict(Year="CY", **x) for x in ppe_cy])

    def split(total, pcts):
        vals = [r(total * q) for q in pcts[:-1]]
        return vals + [total - sum(vals)]
    ar, ap = [], []
    for y, b in (("PY", py), ("CY", cy_final)):
        ar.append(dict(zip(["Year", "Category", "Not due", "< 6 months", "6 months - 1 year", "1-2 years", "2-3 years", "> 3 years"],
                           [y, "(i) Undisputed trade receivables - considered good"] + split(lv(b, "BS_TR"), [0.55, 0.35, 0.06, 0.03, 0.007, 0.003]))))
        cols = ["Year", "Category", "Not due", "< 1 year", "1-2 years", "2-3 years", "> 3 years"]
        ap.append(dict(zip(cols, [y, "(i) MSME"] + split(lv(b, "BS_TP_MSME"), [0.8, 0.2, 0, 0, 0]))))
        ap.append(dict(zip(cols, [y, "(ii) Others"] + split(lv(b, "BS_TP_OTH"), [0.7, 0.27, 0.02, 0.006, 0.004]))))
    pack["Ageing_Receivables"], pack["Ageing_Payables"] = pd.DataFrame(ar), pd.DataFrame(ap)
    hold, left = [], {"CY": shares, "PY": shares}
    for i, (n, prom, c_, p_) in enumerate(spec["holders"]):
        last = i == len(spec["holders"]) - 1
        cyv, pyv = (left["CY"], left["PY"]) if last else (round(shares * c_), round(shares * p_))
        left["CY"] -= cyv
        left["PY"] -= pyv
        hold.append((n, prom, cyv, pyv))
    pack["Shareholding"] = pd.DataFrame(hold, columns=["Shareholder", "Promoter", "Shares CY", "Shares PY"])
    pack["Note_Settings"] = pd.DataFrame([
        {"Key": "PPE", "Note Text": "The Company has not revalued its property, plant and equipment during the current or previous year. Refer borrowings note for assets pledged as security."},
        {"Key": "BS_INV", "Note Text": "Inventories are valued at the lower of cost and net realisable value and are hypothecated as security for working capital facilities."}])
    qa = {q["id"]: q["default"] for q in cfg["forms"]["questions"]}
    if spec["answers_no"] is not None:
        qa = {q: ("No" if q in spec["answers_no"] else "Yes") for q in qa}
    pack["Questionnaire"] = pd.DataFrame([{"ID": q, "Answer": a_} for q, a_ in qa.items()])
    pack = {kk: _normalise(v, cfg["schema"]["sheets"][kk]) for kk, v in pack.items()}
    from engine.forms import sync_disclosures
    pack["Disclosures"], _ = sync_disclosures(pack["Disclosures"].iloc[0:0], pack, cfg)
    res = build(pack, cfg)
    pack["Disclosures"] = fill_forms(spec, res, pack, info_py, info_cy, opening, py, cy, cfg)
    res = build(pack, cfg)
    reasons = {"Debt service coverage ratio": "higher profit and lower scheduled repayments", "Return on investment": "higher yield on bank deposits",
               "Debt-equity ratio": "repayment of borrowings and higher retained profits", "Return on equity": "higher profit for the year",
               "Net profit ratio": "improved operating margins", "Return on capital employed": "higher earnings before interest and tax"}
    pack["Ratio_Explanations"] = pd.DataFrame(
        [{"Ratio": x["name"], "Explanation": f"{'Increase' if x['variance'] > 0 else 'Decrease'} mainly due to {reasons.get(x['name'], 'change in business volumes')}."}
         for x in res.ratios if x["needs_reason"]], columns=["Ratio", "Explanation"])
    return pack, py, cy, gls


def fill_forms(spec, R, pack, ipy, icy, opening, py, cy, cfg):
    f = lambda x: fmt(x, R.dec)  # noqa: E731
    u = lambda x: rnd(x / R.div, R.dec)  # noqa: E731
    v, sv = R["values"], R.sub_value
    Y = ("CY", "PY")
    tbls = {}

    def two(label, fn):
        return [label, f(fn("CY")), f(fn("PY"))]
    tax = lambda y: v["PL_TAX"][y]  # noqa: E731
    pbt = lambda y: v["PL_PBT"][y]  # noqa: E731
    exp_ = lambda y: rnd(pbt(y) * 0.25168, R.dec)  # noqa: E731
    nond = lambda y: rnd(sv("PL_OTH", "Corporate social responsibility expenditure", y) * 0.25168, R.dec)  # noqa: E731
    exem = lambda y: -rnd(sv("PL_OI", "Dividend income", y) * 0.25168, R.dec)  # noqa: E731
    tbls["F_TAX_RECON"] = [two("Profit before tax", pbt), ["Enacted income tax rate in India", "25.17%", "25.17%"], two("Expected income tax expense", exp_),
                           two("Tax effect of non-deductible expenses", nond), two("Tax effect of income exempt / taxed at lower rate", exem),
                           two("Others", lambda y: tax(y) - exp_(y) - nond(y) - exem(y)), two("Income tax expense recognised in profit or loss", tax)]
    dtl_o, dtl_c = v["BS_DTL"]["PY"] - v["BS_DTA"]["PY"], v["BS_DTL"]["CY"] - v["BS_DTA"]["CY"]
    oci_t = -v["PL_OCI_A_TAX"]["CY"]
    tbls["F_DT_MOVE"] = [["Property, plant and equipment", f(dtl_o), f(v["PL_TAX_DEF"]["CY"]), "-", f(dtl_o + v["PL_TAX_DEF"]["CY"])],
                         ["Employee benefits and FVOCI (through OCI)", "-", "-", f(oci_t), f(oci_t)],
                         ["Net deferred tax liability / (asset)", f(dtl_o), f(v["PL_TAX_DEF"]["CY"]), f(oci_t), f(dtl_c)]]
    tbls["F_TITLE_DEEDS"] = [["None", "-", "-", "-", "-", "-"]]
    if "full" in spec["feats"]:
        c1, c2 = u(YEARS["CY"]["full"]["cwip_add"] * L * spec["scale"]), u(YEARS["PY"]["full"]["cwip_add"] * L * spec["scale"])
        tbls["F_CWIP_AGEING"] = [["Projects in progress", f(c1), f(c2), "-", "-", f(c1 + c2)], ["Projects temporarily suspended", "-", "-", "-", "-", "-"],
                                 ["Total", f(c1), f(c2), "-", "-", f(v["BS_CWIP"]["CY"])]]
        tbls["F_INV_SUBS"] = [["Bharat Power Private Limited", "Subsidiary", "India", "100%", f(sv("BS_NC_INV", "Investment in subsidiaries (at cost)", "CY")),
                               f(sv("BS_NC_INV", "Investment in subsidiaries (at cost)", "PY"))]]
        lr = v["BS_NC_LOANS"]["CY"]
        tbls["F_LOANS_RP"] = [["Promoters", "-", "-"], ["Directors", "-", "-"], ["KMPs", "-", "-"], ["Related parties", f(lr), "100.00%"]]
        wo = u(opening["5403"]) * -1
        made, used = u(icy["warranty"]), u(icy["warr_used"])
        po = -u(py["5403"])
        tbls["F_PROV_MOVE"] = [["Opening balance", f(po), "-", f(po)], ["Provision made during the year", f(made), "-", f(made)],
                               ["Utilised during the year", f(-used), "-", f(-used)], ["Reversed during the year", "-", "-", "-"],
                               ["Closing balance", f(po + made - used), "-", f(po + made - used)]]
        _ = wo
        tbls["F_SBP"] = [["Outstanding at the beginning", "4,00,000", "2,50,000"], ["Granted", "1,50,000", "1,75,000"], ["Exercised", "-", "-"],
                         ["Lapsed / forfeited", "(20,000)", "(25,000)"], ["Outstanding at the end", "5,30,000", "4,00,000"], ["Exercisable at the end", "1,20,000", "-"]]
        s1, s2 = spec["segments"]
        rev, res_, ta = v["PL_REV"]["CY"], v["PL_PBT"]["CY"] + v["PL_FIN"]["CY"], v["BS_TOTAL_ASSETS"]["CY"]
        tl = v["BS_LIAB_TOTAL"]["CY"]
        sp = lambda x: (rnd(x * .86, R.dec), x - rnd(x * .86, R.dec))  # noqa: E731
        tbls["F_SEGMENT"] = [["Segment revenue", f(sp(rev)[0]), f(sp(rev)[1]), f(rev)], ["Segment result", f(sp(res_)[0]), f(sp(res_)[1]), f(res_)],
                             ["Segment assets", f(sp(ta)[0]), f(sp(ta)[1]), f(ta)], ["Segment liabilities", f(sp(tl)[0]), f(sp(tl)[1]), f(tl)]]
        al = {y: -u((opening if y == "PO" else (py if y == "PY" else cy))["1603"]) for y in ("PO", "PY", "CY")}
        tbls["F_RISK_CREDIT"] = [["Opening allowance", f(al["PY"]), f(al["PO"])], ["Provided during the year", f(u(icy["ecl"])), f(u(ipy["ecl"]))],
                                 ["Amounts written off", "-", "-"], ["Closing allowance", f(al["CY"]), f(al["PY"])]]
        exp_tr = {y: u(-0 + (cy if y == "CY" else py)[("1602")]) for y in Y}
        tbls["F_FX_EXPOSURE"] = [["USD", f"{exp_tr['CY'] * R.div / 83.5 / 1e6:,.2f} million", "-", f(exp_tr["CY"]), f(exp_tr["PY"])]]
        dv_ = {y: -v["CF_DIV_PAID"][y] if "CF_DIV_PAID" in v else 0 for y in Y}
        dps = {y: (abs(next(r_ for r_ in R.cashflow if r_["code"] == "CF_DIV_PAID")[y]) * R.div) / (5000000 * spec["scale"]) for y in Y}
        tbls["F_DIVIDEND"] = [two("Final dividend paid for previous year", lambda y: abs(next(r_ for r_ in R.cashflow if r_["code"] == "CF_DIV_PAID")[y])),
                              ["Interim dividend paid", "-", "-"], ["Dividend per share (Rs.)", f"{dps['CY']:.2f}", f"{dps['PY']:.2f}"],
                              ["Proposed final dividend (not recognised)", f(rnd(v["PL_PAT"]["CY"] * 0.06, R.dec)), f(abs(next(r_ for r_ in R.cashflow if r_["code"] == "CF_DIV_PAID")["CY"]))]]
        _ = dv_
        gr = v["BS_NC_OL"]
        tbls["F_GRANTS"] = [two("Opening balance", lambda y: gr[y]), ["Received during the year", "-", "-"], ["Released to profit and loss", "-", "-"], two("Closing balance", lambda y: gr[y])]
    if "lease" in spec["feats"]:
        tbls["F_ROU"] = [["Opening balance", f(u(icy["rou_open"])), f(u(ipy["rou_open"]))], ["Additions", f(u(icy["rou_add"])), f(u(ipy["rou_add"]))],
                         ["Depreciation", f(-u(icy["rou_dep"])), f(-u(ipy["rou_dep"]))], ["Deletions", "-", "-"],
                         ["Closing balance", f(u(icy["rou_close"])), f(u(ipy["rou_close"]))]]
        lm = lambda y: (rnd(v["BS_C_LEASE"][y] * 1.1, R.dec), rnd(v["BS_NC_LEASE"][y] * 0.95, R.dec), rnd(v["BS_NC_LEASE"][y] * 0.35, R.dec))  # noqa: E731
        tbls["F_LEASE_MAT"] = [["Less than one year", f(lm("CY")[0]), f(lm("PY")[0])], ["One to five years", f(lm("CY")[1]), f(lm("PY")[1])],
                               ["More than five years", f(lm("CY")[2]), f(lm("PY")[2])], ["Total undiscounted lease liabilities", f(sum(lm("CY"))), f(sum(lm("PY")))]]
    tl_ = {y: sv("BS_NC_BORR", "Term loans from banks (secured)", y) + sv("BS_C_BORR", "Current maturities of long-term borrowings", y) for y in Y}
    tbls["F_BORR_TERMS"] = [["Term loans from banks", "8.75% - 9.50% p.a.", "Quarterly instalments till 2031", "First pari passu charge on property, plant and equipment",
                             f(tl_["CY"]), f(tl_["PY"])],
                            ["Cash credit", "MCLR + 0.75%", "Repayable on demand", "Hypothecation of inventories and trade receivables",
                             f(sv("BS_C_BORR", "Cash credit from banks (secured)", "CY")), f(sv("BS_C_BORR", "Cash credit from banks (secured)", "PY"))],
                            ["Vehicle loans", "9.25% p.a.", "Monthly instalments", "Hypothecation of vehicles",
                             f(sv("BS_NC_BORR", "Vehicle loans (secured)", "CY")), f(sv("BS_NC_BORR", "Vehicle loans (secured)", "PY"))]]
    if "full" in spec["feats"]:
        tbls["F_BORR_TERMS"].insert(1, ["Non-convertible debentures", "8.75% p.a.", "Bullet repayment in 2029", "Exclusive charge on plant and equipment",
                                        f(sv("BS_NC_BORR", "Non-convertible debentures (secured)", "CY")), f(sv("BS_NC_BORR", "Non-convertible debentures (secured)", "PY"))])
    tbls["F_GRATUITY"] = [["Obligation at the beginning of the year", f(u(icy["grat_open"])), f(u(ipy["grat_open"]))],
                          ["Current service cost", f(u(icy["grat_cost"] * 0.8)), f(u(ipy["grat_cost"] * 0.8))],
                          ["Interest cost", f(u(icy["grat_cost"]) - u(icy["grat_cost"] * 0.8)), f(u(ipy["grat_cost"]) - u(ipy["grat_cost"] * 0.8))],
                          ["Remeasurement (gains)/losses", f(u(icy["grat_remeas"])), f(u(ipy["grat_remeas"]))],
                          ["Benefits paid", f(-u(icy["grat_paid"])), f(-u(ipy["grat_paid"]))],
                          ["Obligation at the end of the year", f(u(icy["grat_close"])), f(u(ipy["grat_close"]))],
                          ["Discount rate", "6.90%", "7.15%"], ["Salary escalation rate", "8.00%", "8.00%"], ["Attrition rate", "5.00%", "5.00%"]]
    exp_s = {y: -u((cy if y == "CY" else py)["1602"] if False else 0) for y in Y}
    _ = exp_s
    out_ind = {y: u(-(cy if y == "CY" else py)["6002"]) for y in Y}
    tbls["F_REV_DISAGG"] = [two("Revenue - India", lambda y: v["PL_REV"][y] - out_ind[y]), two("Revenue - outside India", lambda y: out_ind[y]),
                            two("Total revenue from operations", lambda y: v["PL_REV"][y]), two("Goods transferred at a point in time", lambda y: v["PL_REV"][y]),
                            ["Services transferred over time", "-", "-"]]
    tbls["F_CONTRACT_BAL"] = [two("Trade receivables", lambda y: v["BS_TR"][y] + v["BS_NC_TR"][y]), two("Contract assets", lambda y: v["BS_CONTRACT_ASSETS"][y]),
                              two("Contract liabilities", lambda y: v["BS_CONTRACT_LIAB"][y] + v["BS_NC_CONTRACT_LIAB"][y])]
    ppl = pack["People"]
    tbls["F_RPT_PARTIES"] = ([["Bharat Power Private Limited", "Subsidiary"], ["Rao Family Holdings Private Limited", "Entity having significant influence"]]
                             if "full" in spec["feats"] else []) + [[p["Name"], f"Key managerial personnel ({p['Designation']})"] for _, p in ppl.iterrows()]
    emp = {y: v["PL_EMP"][y] for y in Y}
    rt = [["Remuneration", ppl.iloc[0]["Name"], f(rnd(emp["CY"] * 0.012, R.dec)), f(rnd(emp["PY"] * 0.012, R.dec))]]
    if "full" in spec["feats"]:
        rt = [two("Dividend received", lambda y: sv("PL_OI", "Dividend income", y))[:1] + ["Bharat Power Private Limited"] + two("", lambda y: sv("PL_OI", "Dividend income", y))[1:],
              ["Loan given - balance outstanding", "Bharat Power Private Limited", f(v["BS_NC_LOANS"]["CY"]), f(v["BS_NC_LOANS"]["PY"])]] + rt
    tbls["F_RPT_TXN"] = rt
    fi = [["Investments in mutual funds", "FVTPL", "Level 1", f(v["BS_C_INV"]["CY"]), f(v["BS_C_INV"]["PY"])],
          ["Equity instruments", "FVOCI", "Level 1", f(sv("BS_NC_INV", "Equity instruments at FVOCI", "CY")), f(sv("BS_NC_INV", "Equity instruments at FVOCI", "PY"))],
          ["Investment in government securities", "Amortised cost", "Level 2", f(sv("BS_NC_INV", "Investment in government securities (at amortised cost)", "CY")),
           f(sv("BS_NC_INV", "Investment in government securities (at amortised cost)", "PY"))],
          ["Trade receivables", "Amortised cost", "-", f(v["BS_TR"]["CY"]), f(v["BS_TR"]["PY"])],
          ["Borrowings", "Amortised cost", "-", f(v["BS_NC_BORR"]["CY"] + v["BS_C_BORR"]["CY"]), f(v["BS_NC_BORR"]["PY"] + v["BS_C_BORR"]["PY"])]]
    tbls["F_FI_CAT"] = fi
    tp = v["BS_TP_MSME"]["CY"] + v["BS_TP_OTH"]["CY"]
    tbls["F_RISK_LIQ"] = [["Borrowings", f(v["BS_C_BORR"]["CY"]), f(rnd(v["BS_NC_BORR"]["CY"] * .8, R.dec)), f(v["BS_NC_BORR"]["CY"] - rnd(v["BS_NC_BORR"]["CY"] * .8, R.dec)),
                           f(v["BS_C_BORR"]["CY"] + v["BS_NC_BORR"]["CY"])],
                          ["Lease liabilities", f(v["BS_C_LEASE"]["CY"]), f(v["BS_NC_LEASE"]["CY"]), "-", f(v["BS_C_LEASE"]["CY"] + v["BS_NC_LEASE"]["CY"])],
                          ["Trade payables", f(tp), "-", "-", f(tp)], ["Other financial liabilities", f(v["BS_C_OFL"]["CY"]), "-", "-", f(v["BS_C_OFL"]["CY"])]]
    fl = {y: rnd((v["BS_NC_BORR"][y] + v["BS_C_BORR"][y]) * 0.005, R.dec) for y in Y}
    fx = {y: rnd(u(-(cy if y == "CY" else py)["6002"]) * 0.05 * 0.2, R.dec) for y in Y}
    tbls["F_RISK_MKT"] = [two("Interest rate +50 bps", lambda y: -fl[y]), two("Interest rate -50 bps", lambda y: fl[y]),
                          two("INR / USD +5%", lambda y: fx[y]), two("INR / USD -5%", lambda y: -fx[y])]
    borr = {y: sum(v[c][y] for c in ("BS_NC_BORR", "BS_C_BORR", "BS_NC_LEASE", "BS_C_LEASE")) for y in Y}
    nd = {y: borr[y] - v["BS_CASH"][y] for y in Y}
    tbls["F_CAPITAL"] = [two("Total borrowings (including lease liabilities)", lambda y: borr[y]), two("Less: cash and cash equivalents", lambda y: v["BS_CASH"][y]),
                         two("Net debt", lambda y: nd[y]), two("Total equity", lambda y: v["BS_EQ_TOTAL"][y]),
                         ["Net debt to equity ratio", f"{nd['CY'] / v['BS_EQ_TOTAL']['CY']:.2f}", f"{nd['PY'] / v['BS_EQ_TOTAL']['PY']:.2f}"]]
    ci = {y: rnd(v["PL_REV"][y] * 0.004, R.dec) for y in Y}
    tbls["F_CONTINGENT"] = [two("Income tax demands under appeal", lambda y: ci[y]), two("Indirect tax demands under appeal", lambda y: rnd(ci[y] * .5, R.dec)),
                            two("Bank guarantees issued", lambda y: rnd(ci[y] * 1.2, R.dec)), ["Other claims", "-", "-"]]
    tbls["F_COMMIT"] = [two("Estimated amount of capital contracts not provided for (net of advances)", lambda y: rnd(ci[y] * 2, R.dec)), ["Other commitments", "-", "-"]]
    csr = lambda y: sv("PL_OTH", "Corporate social responsibility expenditure", y)  # noqa: E731
    tbls["F_CSR"] = [two("Amount required to be spent during the year", csr), two("Amount spent during the year", csr), ["Shortfall at the end of the year", "-", "-"],
                     ["Nature of CSR activities", "Education and healthcare", "Education and healthcare"]]
    tbls["F_MSME"] = [two("Principal amount remaining unpaid", lambda y: v["BS_TP_MSME"][y] + v["BS_NC_TP_MSME"][y]), ["Interest due thereon", "-", "-"],
                      ["Interest paid under Section 16", "-", "-"], ["Interest accrued and remaining unpaid", "-", "-"]]
    aud = lambda y: sv("PL_OTH", "Payment to auditors", y)  # noqa: E731
    st_ = lambda y: rnd(aud(y) * .7, R.dec)  # noqa: E731
    ta_ = lambda y: rnd(aud(y) * .15, R.dec)  # noqa: E731
    tbls["F_AUDITORS"] = [two("Statutory audit", st_), two("Tax audit", ta_), two("Other services", lambda y: aud(y) - st_(y) - ta_(y)),
                          ["Reimbursement of expenses", "-", "-"], two("Total", aud)]
    texts = {"F_EVENTS": "On 14 May 2026, the Board of Directors recommended a final dividend of Rs. 1.50 per equity share for the year, subject to shareholders' approval. "
                         "The dividend is not recognised as a liability as at 31 March 2026." if "full" in spec["feats"] else None}
    disc = pack["Disclosures"].copy()
    for i, row in disc.iterrows():
        fid = row["Form ID"]
        try:
            t = json.loads(row["Table"]) if row["Table"] else None
        except ValueError:
            t = None
        if t is not None and fid == "F_SEGMENT" and spec.get("segments"):
            t["columns"] = ["Particulars", spec["segments"][0], spec["segments"][1], "Total"]
        if t is not None and fid in tbls and tbls[fid]:
            t["rows"] = tbls[fid]
            disc.at[i, "Table"] = json.dumps(t)
        if texts.get(fid):
            disc.at[i, "Text"] = texts[fid]
    return disc


SAP_STYLE = {"sap": ("Company Code", "G/L Account", "G/L Acct Long Text", "Balance"), "drcr": (None, "GL Code", "GL Name", None)}


def tb_file(spec, tb, year, extra_cc=True):
    """Raw ERP export as a client would send it. SAP: S_ALR_87012277 layout (carryforward, period debit / credit, accumulated balance).
    Simple company: Tally style (opening and closing with Dr / Cr text, period debit and credit)."""
    o, d, c, k = ("Opening", "Period Dr", "Period Cr", "CY Closing") if year == "CY" else ("PY Opening", "PY Period Dr", "PY Period Cr", "PY Closing")

    def drcr(v):
        return f"{abs(v):,.2f} {'Dr' if v >= 0 else 'Cr'}" if round(v, 2) else ""
    if spec["tb_format"] == "sap":
        rows = [{"Company Code": "1000", "G/L Account": r["GL Code"], "G/L Acct Long Text": r["GL Name"].upper(), "Currency": "INR",
                 "Balance Carryforward": round(r[o], 2), "Debit Rept.Period": round(r[d], 2), "Credit Report Per.": round(r[c], 2),
                 "Accumulated Balance": round(r[k], 2)} for _, r in tb.iterrows()]
        if extra_cc:
            rows.append({"Company Code": "2000", "G/L Account": "1702", "G/L Acct Long Text": "BANK ACCOUNT - OTHER COMPANY CODE", "Currency": "INR",
                         "Balance Carryforward": 0.0, "Debit Rept.Period": 123456.0, "Credit Report Per.": 0.0, "Accumulated Balance": 123456.0})
        return pd.DataFrame(rows)
    return pd.DataFrame([{"GL Code": r["GL Code"], "Particulars": r["GL Name"], "Under": r["ERP Group"], "Opening Balance": drcr(r[o]),
                          "Debit": round(r[d], 2) or "", "Credit": round(r[c], 2) or "", "Closing Balance": drcr(r[k])} for _, r in tb.iterrows()])


HOWTO = """HOW TO RUN THIS DEMO (building the financial statements from scratch)

Start the app (2_Start_App_Windows.bat). Start screen -> Create company:
name as in '1 Company master.xlsx', financial year end 31-03-2026, unit {unit}. Then choose ONE route.

ROUTE A - one workbook (fastest)
  Import data -> Master import template -> upload 'A Master import template (all inputs).xlsx'
  -> every section shows 'ready' -> Accept ticked sections.
  Company, people, trial balance (opening, debits, credits, closing for both years) with mapping,
  adjustments, checklist, every note form, schedules and texts are loaded in one go.

ROUTE B - from the raw ERP files, step by step
  1 Company & people -> Import from Excel -> '1 Company master.xlsx'
  2 Import data -> Trial balance from ERP file -> '3 TB FY2025-26 (current year).xlsx'
      the columns are recognised automatically{flt} -> Check -> Import
    then '2 TB FY2024-25 (previous year).xlsx' (the year is taken from the file name) -> Check -> Import
  3 Map TB -> Run auto-mapping -> every GL is mapped -> check the 'Suggested' ones
  4 Adjustments -> Entries -> Paste from Excel / New entry, or the JEs in '4 Audit JEs FY2025-26.xlsx'
  5 Checklist & forms -> answer the checklist; fill the note forms and schedules
      (or upload '5 Checklist and note forms FY2025-26.xlsx' under Import data -> Master import template)

Then (both routes):
  Document Studio -> click anything in the preview to edit; drag to reorder
  Review & cast  -> every check green
  Export         -> Excel (live formulas) / Word / PDF

Shortcut: Start screen -> Open a demo opens the finished result in one click.
"""


def main():
    cfg = load_config()
    out = ROOT / "sample_data"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    (ROOT / "templates").mkdir(exist_ok=True)
    from engine.importer import template_bytes
    from engine.forms import guide_bytes
    (ROOT / "templates" / "Blank_Input_Pack.xlsx").write_bytes(pack_to_bytes(empty_pack(cfg), cfg))
    (ROOT / "templates" / "TB_Import_Template.xlsx").write_bytes(template_bytes())
    (ROOT / "templates" / "Mapping_Guide.xlsx").write_bytes(guide_bytes(cfg))
    from engine.template import export_template
    (ROOT / "templates" / "Master_Import_Template_blank.xlsx").write_bytes(export_template(empty_pack(cfg), cfg, "blank"))
    for spec in SPECS:
        from engine.template import export_template
        pack, py, cy, gls = build_company(spec, cfg)
        kit = out / spec["kit"]
        kit.mkdir()
        (kit / "1 Company master.xlsx").write_bytes(company_workbook(pack, cfg))
        tb_file(spec, pack["TB"], "PY", extra_cc=False).to_excel(kit / "2 TB FY2024-25 (previous year).xlsx", index=False)
        tb_file(spec, pack["TB"], "CY").to_excel(kit / "3 TB FY2025-26 (current year).xlsx", index=False)
        (kit / "4 Audit JEs FY2025-26.xlsx").write_bytes(je_template(pack))
        (kit / "5 Checklist and note forms FY2025-26.xlsx").write_bytes(export_template(pack, cfg, "full", {"notes", "schedules"}))
        (kit / "A Master import template (all inputs).xlsx").write_bytes(export_template(pack, cfg, "full"))
        (kit / "Complete Input Pack (one-click demo).xlsx").write_bytes(pack_to_bytes(pack, cfg))
        flt = " (keep only Company Code 1000)" if spec["tb_format"] == "sap" else ""
        (kit / "HOW TO RUN THIS DEMO.txt").write_text(HOWTO.format(unit=spec["unit"], flt=flt), encoding="utf-8")
        R = build(pack, cfg)
        bad = [c for c in R.checks if c["Status"] not in ("OK",)]
        vis = sum(1 for n in R.notes) + 1 + len(R.disclosure_notes)
        att = sum(len(x) for x in R.note_attachments.values())
        print(f"{spec['name']}: revenue {R['values']['PL_REV']['CY']:,.2f} {spec['unit']}, notes {vis} (+{att} attached tables), "
              f"GLs {len(gls)}, checks {len(R.checks)}, not OK {len(bad)}")
        for c in bad:
            print("   ", c["Area"], "|", c["Check"], "|", c["Year"], c["A"], c["B"], c["Status"])


if __name__ == "__main__":
    main()
