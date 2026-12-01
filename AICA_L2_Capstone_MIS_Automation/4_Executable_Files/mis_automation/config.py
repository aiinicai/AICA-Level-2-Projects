"""Static configuration: company master data, chart of accounts, MIS structure, palette.

ALL DATA IN THIS PROJECT IS FICTITIOUS. The company, profit centres and numbers are
invented for the AICA Level 2 capstone and do not relate to any real entity.
"""
from __future__ import annotations

COMPANY = {
    "name": "Orion Peak Industrial Group SAOC",
    "short": "Orion Peak",
    "country": "Sultanate of Oman",
    "currency": "OMR",
    "fy": 2026,
    "report_month": 11,
    "tax_rate": 0.15,
    "basis": "Management accounts - unaudited - illustrative sample data",
}

# code -> (name, type)
PROFIT_CENTERS = {
    "FAB": ("Fabrication & Engineering Works", "Operating"),
    "LOG": ("Logistics & Haulage", "Operating"),
    "FMS": ("Facility Management Services", "Operating"),
    "EQR": ("Equipment Rental", "Operating"),
    "TRD": ("Trading & Supplies", "Operating"),
    "CORP": ("Corporate & Shared Services", "Corporate"),
}
OPERATING_PCS = [c for c, (_, t) in PROFIT_CENTERS.items() if t == "Operating"]
PC_ORDER = list(PROFIT_CENTERS)

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# --------------------------------------------------------------------------------------
# Chart of accounts + mapping.
# (gl, name, type, fs_statement, fs_caption, fs_group, mis_line, mis_section)
# type: A=Asset L=Liability E=Equity I=Income X=Expense
# --------------------------------------------------------------------------------------
REV_FS = "Revenue from contracts with customers"
EMP_FS = "Employee benefits expense"
OTH_FS = "Other operating expenses"

COA = [
    # ---- assets
    (1010, "Cash at bank", "A", "SOFP", "Cash and cash equivalents", "Current", "", "Balance sheet"),
    (1100, "Trade receivables", "A", "SOFP", "Trade and other receivables", "Current", "", "Balance sheet"),
    (1110, "Prepayments and advances", "A", "SOFP", "Trade and other receivables", "Current", "", "Balance sheet"),
    (1200, "Inventories", "A", "SOFP", "Inventories", "Current", "", "Balance sheet"),
    (1500, "Property, plant & equipment - cost", "A", "SOFP", "Property, plant and equipment", "Non-current", "", "Balance sheet"),
    (1590, "Accumulated depreciation", "A", "SOFP", "Property, plant and equipment", "Non-current", "", "Balance sheet"),
    # ---- liabilities
    (2010, "Trade payables", "L", "SOFP", "Trade and other payables", "Current", "", "Balance sheet"),
    (2020, "Accruals and other payables", "L", "SOFP", "Trade and other payables", "Current", "", "Balance sheet"),
    (2040, "Income tax payable", "L", "SOFP", "Current tax liability", "Current", "", "Balance sheet"),
    (2100, "Term loan - current portion", "L", "SOFP", "Borrowings - current", "Current", "", "Balance sheet"),
    (2110, "Term loan - non-current portion", "L", "SOFP", "Borrowings - non-current", "Non-current", "", "Balance sheet"),
    (2200, "End of service benefits provision", "L", "SOFP", "Employees' end of service benefits", "Non-current", "", "Balance sheet"),
    # ---- equity
    (3010, "Share capital", "E", "SOFP", "Share capital", "Equity", "", "Balance sheet"),
    (3020, "Legal reserve", "E", "SOFP", "Legal reserve", "Equity", "", "Balance sheet"),
    (3030, "Retained earnings b/f", "E", "SOFP", "Retained earnings", "Equity", "", "Balance sheet"),
    (3040, "Dividends paid during the year", "E", "SOFP", "Retained earnings", "Equity", "", "Balance sheet"),
    # ---- income
    (4010, "Revenue - fabrication contracts", "I", "SOPL", REV_FS, "", "Revenue", "Income"),
    (4020, "Revenue - freight & haulage", "I", "SOPL", REV_FS, "", "Revenue", "Income"),
    (4030, "Revenue - facility services", "I", "SOPL", REV_FS, "", "Revenue", "Income"),
    (4040, "Revenue - equipment rental", "I", "SOPL", REV_FS, "", "Revenue", "Income"),
    (4050, "Revenue - trading sales", "I", "SOPL", REV_FS, "", "Revenue", "Income"),
    (4900, "Other operating income", "I", "SOPL", "Other operating income", "", "Other operating income", "Other income"),
    (4910, "Interest income", "I", "SOPL", "Finance income", "", "Finance income", "Finance"),
    # ---- direct costs
    (5010, "Materials & consumables", "X", "SOPL", "Cost of materials and goods sold", "", "Materials & goods sold", "Direct costs"),
    (5020, "Direct labour", "X", "SOPL", EMP_FS, "", "Direct labour", "Direct costs"),
    (5030, "Subcontractors", "X", "SOPL", "Subcontractor costs", "", "Subcontractors", "Direct costs"),
    (5040, "Fuel & vehicle running", "X", "SOPL", OTH_FS, "", "Fuel & equipment costs", "Direct costs"),
    (5050, "Equipment hire & maintenance", "X", "SOPL", OTH_FS, "", "Fuel & equipment costs", "Direct costs"),
    (5060, "Cost of goods sold - trading", "X", "SOPL", "Cost of materials and goods sold", "", "Materials & goods sold", "Direct costs"),
    # ---- overheads
    (6010, "Salaries & benefits - support staff", "X", "SOPL", EMP_FS, "", "Staff costs", "Overheads"),
    (6012, "End of service benefits charge", "X", "SOPL", EMP_FS, "", "Staff costs", "Overheads"),
    (6020, "Rent", "X", "SOPL", OTH_FS, "", "Premises & utilities", "Overheads"),
    (6030, "Utilities", "X", "SOPL", OTH_FS, "", "Premises & utilities", "Overheads"),
    (6040, "Repairs & maintenance", "X", "SOPL", OTH_FS, "", "Premises & utilities", "Overheads"),
    (6050, "Insurance", "X", "SOPL", OTH_FS, "", "Insurance, professional & other", "Overheads"),
    (6060, "Travel", "X", "SOPL", OTH_FS, "", "Travel & marketing", "Overheads"),
    (6070, "Professional fees", "X", "SOPL", OTH_FS, "", "Insurance, professional & other", "Overheads"),
    (6080, "Marketing", "X", "SOPL", OTH_FS, "", "Travel & marketing", "Overheads"),
    (6090, "IT & communication", "X", "SOPL", OTH_FS, "", "IT & communication", "Overheads"),
    (6100, "Credit loss expense", "X", "SOPL", "Impairment losses on trade receivables", "", "Credit loss expense", "Overheads"),
    (6110, "Other general expenses", "X", "SOPL", OTH_FS, "", "Insurance, professional & other", "Overheads"),
    (6200, "Depreciation", "X", "SOPL", "Depreciation", "", "Depreciation", "Depreciation"),
    # ---- finance & tax
    (7010, "Interest on term loan", "X", "SOPL", "Finance costs", "", "Finance costs", "Finance"),
    (7020, "Bank charges", "X", "SOPL", "Finance costs", "", "Finance costs", "Finance"),
    (8010, "Income tax expense", "X", "SOPL", "Income tax expense", "", "Income tax", "Tax"),
]
GL_TYPE = {g: t for g, _, t, *_ in COA}
GL_NAME = {g: n for g, n, *_ in COA}

# --------------------------------------------------------------------------------------
# MIS structure:  (key, label, direction, kind, expression)
# direction: +1 income-like (higher is favourable)  -1 cost-like (lower is favourable)
# kind: leaf | sum | pct | section
# --------------------------------------------------------------------------------------
MIS_SPEC = [
    ("REV", "Revenue", 1, "leaf", None),
    ("S_DC", "DIRECT COSTS", 0, "section", None),
    ("MAT", "Materials & goods sold", -1, "leaf", None),
    ("DL", "Direct labour", -1, "leaf", None),
    ("SUB", "Subcontractors", -1, "leaf", None),
    ("FEQ", "Fuel & equipment costs", -1, "leaf", None),
    ("TDC", "Total direct costs", -1, "sum", "{MAT}+{DL}+{SUB}+{FEQ}"),
    ("GP", "Gross profit", 1, "sum", "{REV}-{TDC}"),
    ("GPP", "Gross margin %", 1, "pct", "IF({REV}=0,0,{GP}/{REV})"),
    ("S_OH", "OVERHEADS", 0, "section", None),
    ("STF", "Staff costs", -1, "leaf", None),
    ("PRM", "Premises & utilities", -1, "leaf", None),
    ("INS", "Insurance, professional & other", -1, "leaf", None),
    ("TRV", "Travel & marketing", -1, "leaf", None),
    ("ITC", "IT & communication", -1, "leaf", None),
    ("CLE", "Credit loss expense", -1, "leaf", None),
    ("TOH", "Total overheads", -1, "sum", "{STF}+{PRM}+{INS}+{TRV}+{ITC}+{CLE}"),
    ("OOI", "Other operating income", 1, "leaf", None),
    ("EBITDA", "EBITDA", 1, "sum", "{GP}-{TOH}+{OOI}"),
    ("EBITDAP", "EBITDA margin %", 1, "pct", "IF({REV}=0,0,{EBITDA}/{REV})"),
    ("DEP", "Depreciation", -1, "leaf", None),
    ("EBIT", "EBIT (operating profit)", 1, "sum", "{EBITDA}-{DEP}"),
    ("FIN_INC", "Finance income", 1, "leaf", None),
    ("FIN_COST", "Finance costs", -1, "leaf", None),
    ("PBT", "Profit before tax", 1, "sum", "{EBIT}+{FIN_INC}-{FIN_COST}"),
    ("TAX", "Income tax", -1, "leaf", None),
    ("PAT", "Profit after tax", 1, "sum", "{PBT}-{TAX}"),
    ("PATP", "Net margin %", 1, "pct", "IF({REV}=0,0,{PAT}/{REV})"),
]
# leaf key -> MIS line name used in the data
LEAF_NAME = {k: lbl for k, lbl, _, kind, _ in MIS_SPEC if kind == "leaf"}
SPEC_KEYS = [k for k, *_ in MIS_SPEC]

# --------------------------------------------------------------------------------------
# Palette (hex without #)  -  one visual identity for Excel, PPT and Word
# --------------------------------------------------------------------------------------
NAVY = "12263A"
TEAL = "0F7B8A"
AMBER = "E8A33D"
LIGHT = "EAF3F5"
GREY = "F4F6F8"
MID = "8A97A3"
RED = "C0392B"
GREEN = "2E8B57"
WHITE = "FFFFFF"
INK = "1F2933"
