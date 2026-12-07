#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GSTR 9 and 9C Preparation  -  Windows desktop app (Tkinter, single file)

Run:   python GSTR_9_9C.py
Needs: Python 3.8+ (Tkinter ships with the Windows installer).
Optional (recommended):
    pip install pdfplumber      (reads the GST-portal summary PDFs)   [or: pip install pypdf]
    pip install openpyxl        (read / write Excel; needed for the invoice-data features)
    pip install xlrd            (only for very old .xls files)

Theme: saffron / navy / green desktop look (colour constants near the top of the file).

Workflow (also shown on the "Process Flow" tab):
  1 Profile -> 2 Download summary PDFs from the GST portal -> 3 Import PDFs ->
  4 Review GSTR-9 -> 5 Validate -> 6 GSTR-9C reconciliation -> 7 Export & file.

Figures are working papers only. Verify against the GST portal and current
CBIC notifications before filing.
"""
import csv
import datetime
import html
import json
import os
import re
import sys
import webbrowser
from collections import OrderedDict, defaultdict
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
except Exception:  # pragma: no cover
    openpyxl = None

APP_NAME = "GSTR 9 and 9C Preparation"
VERSION = "1.2"

# ---- colour theme: saffron (primary) with navy, green and cream accents
SAFFRON = "#FF9933"      # primary
SAFFRON_DK = "#E07B00"   # hover / pressed / emphasis
SAFFRON_MD = "#FFC680"   # selection
SAFFRON_LT = "#FFE3C2"   # headers, inactive tabs
SAFFRON_XL = "#FFF1DE"   # calculated rows
CREAM = "#FFF9F1"        # window background
NAVY = "#1B2A49"         # text on light, status bar
GREEN = "#138808"        # success accent
INK = "#2B2B2B"
MUTED = "#6B6B6B"
BORDER = "#EBC48F"
FONT = "Segoe UI"

# ----------------------------------------------------------------------------
# Utilities
# ----------------------------------------------------------------------------
GST_STATES = {
    "01": "Jammu & Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra & Nagar Haveli and Daman & Diu", "27": "Maharashtra", "29": "Karnataka", "30": "Goa",
    "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman & Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
    "97": "Other Territory", "99": "Centre Jurisdiction",
}


def fmt_inr(v):
    """Format a number with Indian digit grouping and 2 decimals."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return ""
    neg = v < 0
    s = "%.2f" % abs(round(v, 2))
    ip, dp = s.split(".")
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ",".join(parts + [tail])
    return ("-" if neg else "") + ip + "." + dp


def parse_num(s):
    """Parse user typed number: 1,23,456.50  (1000)  1000+250  -> float. Raises ValueError."""
    s = str(s).strip().replace(",", "").replace("Rs.", "").replace("Rs", "").strip()
    if not s:
        return 0.0
    if re.fullmatch(r"\(\s*[0-9.]+\s*\)", s):
        s = "-" + s.strip("() ")
    if not re.fullmatch(r"[0-9.+\-*/() ]+", s):
        raise ValueError("bad number")
    try:
        return float(eval(s, {"__builtins__": {}}, {}))
    except Exception:
        raise ValueError("bad number")


def parse_date(s):
    for f in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.datetime.strptime(str(s).strip(), f).date()
        except ValueError:
            pass
    return None


_B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def valid_gstin(g):
    g = (g or "").strip().upper()
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", g):
        return False
    total = 0
    for i, ch in enumerate(g[:14]):
        prod = _B36.index(ch) * (1 if i % 2 == 0 else 2)
        total += prod // 36 + prod % 36
    return _B36[(36 - total % 36) % 36] == g[14]


# ----------------------------------------------------------------------------
# Data model: sections (tables) of GSTR-9 and GSTR-9C
#   row tuple: ("H", text)                 -> heading
#              (ref, label)                -> input row
#              (ref, label, formula)       -> calculated row
#   formula: "4A+4B-4C"  or  callable(g, col) where g(ref, col) reads a value
# ----------------------------------------------------------------------------
def _parse_formula(f):
    if f is None or callable(f):
        return f
    return [(-1 if s == "-" else 1, r) for s, r in re.findall(r"([+-]?)\s*([A-Za-z0-9_]+)", f)]


def mk(sid, title, cols, rows):
    out = []
    for r in rows:
        if r[0] == "H":
            out.append({"type": "hdr", "ref": "", "label": r[1], "f": None})
        elif len(r) == 2:
            out.append({"type": "inp", "ref": r[0], "label": r[1], "f": None})
        else:
            out.append({"type": "calc", "ref": r[0], "label": r[1], "f": _parse_formula(r[2])})
    return {"id": sid, "title": title, "cols": cols, "rows": out}


C5 = ["Taxable Value", "Central Tax", "State/UT Tax", "Integrated Tax", "Cess"]
C4 = ["Central Tax", "State/UT Tax", "Integrated Tax", "Cess"]

P2 = [
    ("H", "Table 4 - Outward supplies and advances on which tax is payable (as declared in returns filed during the FY)"),
    ("4A", "A. Supplies made to un-registered persons (B2C)"),
    ("4B", "B. Supplies made to registered persons (B2B)"),
    ("4C", "C. Zero rated supply (Export) on payment of tax (except supplies to SEZs)"),
    ("4D", "D. Supply to SEZs on payment of tax"),
    ("4E", "E. Deemed Exports"),
    ("4F", "F. Advances on which tax has been paid but invoice has not been issued (not covered under A to E)"),
    ("4G", "G. Inward supplies on which tax is to be paid on reverse charge basis"),
    ("4H", "H. Sub-total (A to G)", "4A+4B+4C+4D+4E+4F+4G"),
    ("4I", "I. Credit Notes issued in respect of transactions specified in B to E (-)  [enter as positive]"),
    ("4J", "J. Debit Notes issued in respect of transactions specified in B to E (+)"),
    ("4K", "K. Supplies / tax declared through Amendments (+)"),
    ("4L", "L. Supplies / tax reduced through Amendments (-)  [enter as positive]"),
    ("4M", "M. Sub-total (I to L)", "4J+4K-4I-4L"),
    ("4N", "N. Supplies and advances on which tax is to be paid (H + M)", "4H+4M"),
    ("H", "Table 5 - Outward supplies on which tax is not payable as declared in returns filed during the FY"),
    ("5A", "A. Zero rated supply (Export) without payment of tax"),
    ("5B", "B. Supply to SEZs without payment of tax"),
    ("5C", "C. Supplies on which tax is to be paid by the recipient on reverse charge basis"),
    ("5D", "D. Exempted"),
    ("5E", "E. Nil Rated"),
    ("5F", "F. Non-GST supply (includes 'no supply')"),
    ("5G", "G. Sub-total (A to F)", "5A+5B+5C+5D+5E+5F"),
    ("5H", "H. Credit Notes issued in respect of transactions specified in A to F (-)  [enter as positive]"),
    ("5I", "I. Debit Notes issued in respect of transactions specified in A to F (+)"),
    ("5J", "J. Supplies declared through Amendments (+)"),
    ("5K", "K. Supplies reduced through Amendments (-)  [enter as positive]"),
    ("5L", "L. Sub-total (H to K)", "5I+5J-5H-5K"),
    ("5M", "M. Turnover on which tax is not to be paid (G + L)", "5G+5L"),
    ("5N", "N. Total Turnover including advances (4N + 5M - 4G)", "4N+5M-4G"),
]

P3 = [
    ("H", "Table 6 - Details of ITC availed during the financial year"),
    ("6A", "A. Total amount of ITC availed through FORM GSTR-3B (sum total of Table 4A of GSTR-3B)"),
    ("6B1", "B. Inward supplies (other than imports and RCM, incl. SEZ services) - (i) Inputs"),
    ("6B2", "B. Inward supplies (other than imports and RCM, incl. SEZ services) - (ii) Capital goods"),
    ("6B3", "B. Inward supplies (other than imports and RCM, incl. SEZ services) - (iii) Input services"),
    ("6C1", "C. Inward supplies from UNREGISTERED persons liable to RCM (tax paid & ITC availed) - (i) Inputs"),
    ("6C2", "C. Inward supplies from UNREGISTERED persons liable to RCM - (ii) Capital goods"),
    ("6C3", "C. Inward supplies from UNREGISTERED persons liable to RCM - (iii) Input services"),
    ("6D1", "D. Inward supplies from REGISTERED persons liable to RCM (tax paid & ITC availed) - (i) Inputs"),
    ("6D2", "D. Inward supplies from REGISTERED persons liable to RCM - (ii) Capital goods"),
    ("6D3", "D. Inward supplies from REGISTERED persons liable to RCM - (iii) Input services"),
    ("6E1", "E. Import of goods (including supplies from SEZs) - (i) Inputs"),
    ("6E2", "E. Import of goods (including supplies from SEZs) - (ii) Capital goods"),
    ("6F", "F. Import of services (excluding inward supplies from SEZs)"),
    ("6G", "G. Input Tax credit received from ISD"),
    ("6H", "H. Amount of ITC reclaimed (other than B above) under the provisions of the Act"),
    ("6I", "I. Sub-total (B to H)",
     "6B1+6B2+6B3+6C1+6C2+6C3+6D1+6D2+6D3+6E1+6E2+6F+6G+6H"),
    ("6J", "J. Difference (I - A)", "6I-6A"),
    ("6K", "K. Transition Credit through TRAN-I (including revisions if any)"),
    ("6L", "L. Transition Credit through TRAN-II"),
    ("6M", "M. Any other ITC availed but not specified above"),
    ("6N", "N. Sub-total (K to M)", "6K+6L+6M"),
    ("6O", "O. Total ITC availed (I + N)", "6I+6N"),
    ("H", "Table 7 - Details of ITC reversed and ineligible ITC for the financial year"),
    ("7A", "A. As per Rule 37"),
    ("7B", "B. As per Rule 39"),
    ("7C", "C. As per Rule 42"),
    ("7D", "D. As per Rule 43"),
    ("7E", "E. As per section 17(5)"),
    ("7F", "F. Reversal of TRAN-I credit"),
    ("7G", "G. Reversal of TRAN-II credit"),
    ("7H", "H. Other reversals (please specify)"),
    ("7I", "I. Total ITC reversed (A to H)", "7A+7B+7C+7D+7E+7F+7G+7H"),
    ("7J", "J. Net ITC available for utilization (6O - 7I)", "6O-7I"),
    ("H", "Table 8 - Other ITC related information"),
    ("8A", "A. ITC as per GSTR-2A / 2B (Table 3 & 5 of GSTR-2A)"),
    ("8B", "B. ITC as per sum total of 6(B) and 6(H) above", "6B1+6B2+6B3+6H"),
    ("8C", "C. ITC on inward supplies received during the FY but availed in next FY (up to specified period)"),
    ("8D", "D. Difference [A - (B + C)]", "8A-8B-8C"),
    ("8E", "E. ITC available but not availed"),
    ("8F", "F. ITC available but ineligible"),
    ("8G", "G. IGST paid on import of goods (including supplies from SEZ)"),
    ("8H", "H. IGST credit availed on import of goods (as per 6E above)",
     lambda g, c: (g("6E1", c) + g("6E2", c)) if c == 2 else 0.0),
    ("8I", "I. Difference (G - H)", "8G-8H"),
    ("8J", "J. ITC available but not availed on import of goods (equal to I)", "8I"),
    ("8K", "K. Total ITC to be lapsed in current financial year (E + F + J)", "8E+8F+8J"),
]

T9_COLS = ["Tax Payable", "Paid through Cash", "Paid via ITC - Integrated", "Paid via ITC - Central",
           "Paid via ITC - State/UT", "Paid via ITC - Cess"]
P4 = [
    ("H", "Table 9 - Details of tax paid as declared in returns filed during the financial year"),
    ("9A", "Integrated Tax"), ("9B", "Central Tax"), ("9C", "State/UT Tax"), ("9D", "Cess"),
    ("9E", "Interest"), ("9F", "Late fee"), ("9G", "Penalty"), ("9H", "Other"),
    ("9T", "Total", "9A+9B+9C+9D+9E+9F+9G+9H"),
]

P5A = [
    ("H", "Particulars of transactions for the previous FY declared in Apr-Sep of the current FY / up to filing"),
    ("10", "Table 10 - Supplies / tax declared through Amendments (+) (net of debit notes)"),
    ("11", "Table 11 - Supplies / tax reduced through Amendments (-) (net of credit notes)"),
    ("12", "Table 12 - Reversal of ITC availed during previous financial year (ITC columns)"),
    ("13", "Table 13 - ITC availed for the previous financial year (ITC columns)"),
]
P5B = [
    ("H", "Table 14 - Differential tax paid on account of declaration in 10 & 11 above"),
    ("14A", "Integrated Tax"), ("14B", "Central Tax"), ("14C", "State/UT Tax"), ("14D", "Cess"), ("14E", "Interest"),
]
P5C = [
    ("H", "Table 15 - Particulars of demands and refunds"),
    ("15A", "A. Total Refund claimed"),
    ("15B", "B. Total Refund sanctioned"),
    ("15C", "C. Total Refund rejected"),
    ("15D", "D. Total Refund pending"),
    ("15E", "E. Total demand of taxes"),
    ("15F", "F. Total taxes paid in respect of E above"),
    ("15G", "G. Total demands pending out of E above"),
]
P5D = [
    ("H", "Table 16 - Supplies received from composition taxpayers, deemed supply u/s 143 and goods sent on approval basis"),
    ("16A", "A. Supplies received from Composition taxpayers"),
    ("16B", "B. Deemed supply under section 143"),
    ("16C", "C. Goods sent on approval basis but not returned"),
]
P5E = [
    ("H", "Table 19 - Late fee payable and paid"),
    ("19A", "A. Late fee payable"),
    ("19B", "B. Late fee paid"),
]

C_T5 = [
    ("H", "Table 5 - Reconciliation of turnover in audited Annual Financial Statement with turnover in GSTR-9"),
    ("C5A", "A. Turnover (including exports) as per audited financial statements for the State/UT"),
    ("C5B", "B. Unbilled revenue at the beginning of the FY (+)"),
    ("C5C", "C. Unadjusted advances at the end of the FY (+)"),
    ("C5D", "D. Deemed supply under Schedule I (+)"),
    ("C5E", "E. Credit notes issued after the end of the FY but reflected in the annual return (+)"),
    ("C5F", "F. Trade discounts accounted in FS but not permissible under section 15 (+)"),
    ("C5G", "G. Turnover from April 1, 2017 to June 30, 2017 (-)  [FY 2017-18 only]"),
    ("C5H", "H. Unbilled revenue at the end of the FY (-)"),
    ("C5I", "I. Unadjusted advances at the beginning of the FY (-)"),
    ("C5J", "J. Credit notes accounted in FS but not permissible under section 15 (-)"),
    ("C5K", "K. Adjustments on account of supply of goods by SEZ units to DTA units (-)"),
    ("C5L", "L. Turnover for the period under composition scheme (-)"),
    ("C5M", "M. Adjustments in turnover under section 15 and rules thereunder (+/-)"),
    ("C5N", "N. Adjustments in turnover due to foreign exchange fluctuations (+/-)"),
    ("C5O", "O. Adjustments in turnover due to reasons not listed above (+/-)"),
    ("C5P", "P. Annual turnover after adjustments (A to O)",
     "C5A+C5B+C5C+C5D+C5E+C5F-C5G-C5H-C5I-C5J-C5K-C5L+C5M+C5N+C5O"),
    ("C5Q", "Q. Turnover as declared in Annual Return (GSTR-9) [auto: Table 5N]", lambda g, c: g("5N", 0)),
    ("C5R", "R. Un-reconciled turnover (Q - P)", "C5Q-C5P"),
    ("H", "Table 7 - Reconciliation of taxable turnover"),
    ("C7A", "A. Annual turnover after adjustments (from 5P)", "C5P"),
    ("C7B", "B. Value of Exempted, Nil Rated, Non-GST supplies, No-Supply turnover"),
    ("C7C", "C. Zero rated supplies without payment of tax"),
    ("C7D", "D. Supplies on which tax is to be paid by the recipient on reverse charge basis"),
    ("C7E", "E. Taxable turnover as per adjustments above (A - B - C - D)", "C7A-C7B-C7C-C7D"),
    ("C7F", "F. Taxable turnover as per liability declared in GSTR-9 [auto: 4N - 4G]",
     lambda g, c: g("4N", 0) - g("4G", 0)),
    ("C7G", "G. Un-reconciled taxable turnover (F - E)", "C7F-C7E"),
]


def _paid(g, ref):
    return sum(g(ref, i) for i in range(1, 6))


C_T9 = [
    ("H", "Table 9 - Reconciliation of rate-wise liability and amount payable (enter tax as per books / tax audit)"),
    ("C9a", "5%"), ("C9b", "5% (RCM)"), ("C9c", "12%"), ("C9d", "12% (RCM)"), ("C9e", "18%"), ("C9f", "18% (RCM)"),
    ("C9g", "28%"), ("C9h", "28% (RCM)"), ("C9i", "3%"), ("C9j", "0.25%"), ("C9k", "0.10%"), ("C9l", "Others"),
    ("C9T", "Total amount to be paid as per books / tax audit",
     "C9a+C9b+C9c+C9d+C9e+C9f+C9g+C9h+C9i+C9j+C9k+C9l"),
    ("C9P", "Total amount paid as declared in GSTR-9 (Table 9: cash + ITC) [auto]",
     lambda g, c: [g("4N", 0) - g("4G", 0), _paid(g, "9B"), _paid(g, "9C"), _paid(g, "9A"), _paid(g, "9D")][c]),
    ("C9U", "Un-reconciled payment of amount (Total - Paid)", "C9T-C9P"),
]

C_T11 = [
    ("H", "Table 11 / 16 - Additional liability due to non-reconciliation (if any)"),
    ("C11A", "A. Tax payable on un-reconciled turnover / taxable value (Tables 5R, 7G)"),
    ("C11B", "B. Tax payable on rate-wise payment difference (Table 9)"),
    ("C11C", "C. Tax payable / ITC to be reversed on un-reconciled ITC (Tables 12F, 14T)"),
    ("C11T", "Total additional liability", "C11A+C11B+C11C"),
]

C_T12 = [
    ("H", "Table 12 - Reconciliation of ITC"),
    ("C12A", "A. ITC availed as per audited Annual Financial Statement / books of account"),
    ("C12B", "B. ITC booked in earlier FY(s) claimed in the current FY (+)"),
    ("C12C", "C. ITC booked in the current FY to be claimed in subsequent FY(s) (-)"),
    ("C12D", "D. ITC available for the FY as per books (A + B - C)", "C12A+C12B-C12C"),
    ("C12E", "E. ITC claimed in Annual Return (GSTR-9) [auto: Table 7J, all heads]",
     lambda g, c: sum(g("7J", i) for i in range(4))),
    ("C12F", "F. Un-reconciled ITC (D - E)", "C12D-C12E"),
]

_exp = [("C14A", "A. Purchases"), ("C14B", "B. Freight / Carriage"), ("C14C", "C. Power and Fuel"),
        ("C14D", "D. Imported goods (including received from SEZs)"), ("C14E", "E. Rent and Insurance expenses"),
        ("C14F", "F. Goods lost, stolen, destroyed, written off or disposed of by way of gift / free samples"),
        ("C14G", "G. Royalties"), ("C14H", "H. Employees' cost (salaries, wages, bonus etc.)"),
        ("C14I", "I. Conveyance charges"), ("C14J", "J. Bank charges"), ("C14K", "K. Entertainment charges"),
        ("C14L", "L. Stationery expenses"), ("C14M", "M. Repair and maintenance"),
        ("C14N", "N. Other miscellaneous expenses"), ("C14O", "O. Capital goods"),
        ("C14P", "P. Any other expense 1"), ("C14Q", "Q. Any other expense 2")]
C_T14 = ([("H", "Table 14 - Reconciliation of ITC declared in GSTR-9 with ITC availed on expenses as per audited FS")]
         + _exp
         + [("C14R", "R. Total ITC availed on expenses as per audited FS",
             lambda g, c: sum(g(r, c) for r, _ in _exp)),
            ("C14S", "S. ITC claimed in Annual Return (GSTR-9) [auto: 7J, all heads -> Eligible col]",
             lambda g, c: sum(g("7J", i) for i in range(4)) if c == 2 else 0.0),
            ("C14T", "T. Un-reconciled ITC (R - S) [Eligible col]",
             lambda g, c: (g("C14R", 2) - g("C14S", 2)) if c == 2 else 0.0)])

MONTHS = [("M04", "April"), ("M05", "May"), ("M06", "June"), ("M07", "July"), ("M08", "August"),
          ("M09", "September"), ("M10", "October"), ("M11", "November"), ("M12", "December"),
          ("M01", "January"), ("M02", "February"), ("M03", "March")]
MON_COLS = ["B2B Taxable", "B2C Taxable", "Exempt/Nil/Non-GST", "Zero-rated (no tax)",
            "Output IGST", "Output CGST", "Output SGST", "Output Cess",
            "ITC IGST", "ITC CGST", "ITC SGST", "ITC Cess"]
MON_ROWS = [(r, n) for r, n in MONTHS] + [("MTOT", "TOTAL", "+".join(r for r, _ in MONTHS))]

SECTIONS = [
    mk("G9P2", "GSTR-9 Part II - Outward and inward supplies (Tables 4 and 5)", C5, P2),
    mk("G9P3", "GSTR-9 Part III - Input Tax Credit (Tables 6, 7 and 8)", C4, P3),
    mk("G9T9", "GSTR-9 Part IV - Tax paid (Table 9)", T9_COLS, P4),
    mk("G9T10", "GSTR-9 Part V - Previous FY transactions (Tables 10 to 13)", C5, P5A),
    mk("G9T14", "GSTR-9 Part V - Table 14", ["Tax Payable", "Paid"], P5B),
    mk("G9T15", "GSTR-9 Part V - Table 15",
       ["Central Tax", "State/UT Tax", "Integrated Tax", "Cess", "Interest", "Penalty", "Late fee / Others"], P5C),
    mk("G9T16", "GSTR-9 Part V - Table 16", C5, P5D),
    mk("G9T19", "GSTR-9 Part VI - Table 19 Late fee", ["Central Tax", "State/UT Tax"], P5E),
    mk("C5", "GSTR-9C Part II - Turnover and taxable value reconciliation (Tables 5 and 7)", ["Amount (Rs.)"], C_T5),
    mk("C9", "GSTR-9C Part III - Rate-wise liability (Table 9)", C5, C_T9),
    mk("C11", "GSTR-9C - Additional liability (Tables 11 and 16)", C5, C_T11),
    mk("C12", "GSTR-9C Part IV - ITC reconciliation (Table 12)", ["Amount (Rs.)"], C_T12),
    mk("C14", "GSTR-9C Part IV - ITC on expenses (Table 14)",
       ["Value of expense", "ITC availed", "Eligible ITC", "Ineligible ITC"], C_T14),
    mk("MON", "Monthly working (optional) - totals feed GSTR-9 using 'Fill GSTR-9 from monthly data'",
       MON_COLS, MON_ROWS),
]
SECMAP = {s["id"]: s for s in SECTIONS}
ROWINFO = {}
for _s in SECTIONS:
    for _r in _s["rows"]:
        if _r["type"] != "hdr":
            ROWINFO[_r["ref"]] = (_s, _r)

G9_TABS = [("Part II: Tables 4-5", "G9P2"), ("Part III: Tables 6-8", "G9P3"), ("Part IV: Table 9", "G9T9"),
           ("Tables 10-13", "G9T10"), ("Table 14", "G9T14"), ("Table 15", "G9T15"), ("Table 16", "G9T16"),
           ("Table 19", "G9T19"), ("HSN: 17 & 18", "HSN")]
C9_TABS = [("Tables 5 & 7", "C5"), ("Table 9", "C9"), ("Tables 11 & 16", "C11"), ("Table 12", "C12"),
           ("Table 14", "C14")]
NOTE_FIELDS = [
    ("turnover", "Table 6 (9C) - Reasons for un-reconciled difference in annual gross turnover"),
    ("taxable", "Table 8 (9C) - Reasons for un-reconciled difference in taxable value"),
    ("payment", "Table 10 (9C) - Reasons for un-reconciled payment of amount"),
    ("itc", "Table 13 (9C) - Reasons for un-reconciled difference in ITC"),
    ("expenses", "Table 15 (9C) - Reasons for un-reconciled difference in ITC on expenses (Table 14)"),
    ("general", "General notes / working remarks"),
]
PROFILE_KEYS = ["gstin", "legal", "trade", "fy", "cert_name", "cert_desig", "cert_memno", "cert_firm",
                "cert_place", "cert_date", "due", "filed", "perday"]
HSN_COLS = ("HSN", "Description", "UQC", "Quantity", "Taxable Value", "Rate %", "Central Tax",
            "State/UT Tax", "Integrated Tax", "Cess")

# ----------------------------------------------------------------------------
# PDF summary reading and extraction
# ----------------------------------------------------------------------------
def pdf_lines(path):
    """Return text lines of a PDF using whichever library is installed."""
    errs = []
    try:
        import pdfplumber
        out = []
        with pdfplumber.open(path) as pdf:
            for pg in pdf.pages:
                out.extend((pg.extract_text() or "").splitlines())
        if any(l.strip() for l in out):
            return out
    except ImportError:
        errs.append("pdfplumber not installed")
    except Exception as e:
        errs.append("pdfplumber: %s" % e)
    try:
        from pypdf import PdfReader
        out = []
        for pg in PdfReader(path).pages:
            out.extend((pg.extract_text() or "").splitlines())
        if any(l.strip() for l in out):
            return out
    except ImportError:
        errs.append("pypdf not installed")
    except Exception as e:
        errs.append("pypdf: %s" % e)
    try:
        import fitz
        out = []
        for pg in fitz.open(path):
            out.extend(pg.get_text().splitlines())
        if any(l.strip() for l in out):
            return out
    except ImportError:
        errs.append("PyMuPDF not installed")
    except Exception as e:
        errs.append("PyMuPDF: %s" % e)
    raise RuntimeError("No text could be read from this PDF (%s).\nInstall a reader:  pip install pdfplumber  "
                       "(or pypdf).  Scanned image-only PDFs cannot be read." % "; ".join(errs))


AMT_RE = re.compile(r"(?<![\w.,])\(?-?\d[\d,]*\.\d{1,2}\)?(?![\w.])")
INT_TAIL = re.compile(r"(?:\s+\(?-?\d[\d,]*\)?){2,}\s*$")
ENUM_RE = re.compile(r"^\s*\W{0,2}[A-Za-z0-9]{1,2}\)")


def _tofloat(tok):
    neg = tok.startswith("(") or tok.startswith("-")
    v = float(tok.strip("()-").replace(",", "") or 0)
    return -v if neg else v


def amounts(line):
    line = line.strip()
    toks = AMT_RE.findall(line)
    if not toks:
        m = INT_TAIL.search(" " + line)
        if m:
            toks = re.findall(r"\(?-?\d[\d,]*\)?", m.group(0))
    out = []
    for t in toks:
        try:
            out.append(_tofloat(t))
        except ValueError:
            pass
    return out


def line_amounts(lines, i, need, allow_wrap):
    a = amounts(lines[i])
    used = [i]
    if allow_wrap and len(a) < need:
        tmp, j = [], i + 1
        while j < len(lines) and j <= i + 3 and len(a) < need:
            nxt = lines[j]
            if not nxt.strip():
                j += 1
                continue
            if ENUM_RE.match(nxt):
                break
            b = amounts(nxt)
            if b:
                a = a + b
                used += tmp + [j]
                tmp = []
            else:
                if a:
                    break
                tmp.append(j)
            j += 1
    return a, used


SEC3B = [("3.1", r"details of outward supplies|^\s*3\.1\b"), ("3.2", r"details of inter-?state|^\s*3\.2\b"),
         ("4", r"eligible itc|^\s*4\.?\s+eligible"), ("5", r"values of exempt"),
         ("5.1", r"interest and late fee"), ("6.1", r"payment of tax|^\s*6\.1\b")]

# (doc type, 3B section, label regex, fact key, number of amounts)
RULES = [
    ("3B", "3.1", r"outward taxable supplies.*other than zero", "3B.31a", 5),
    ("3B", "3.1", r"zero rated", "3B.31b", 5),
    ("3B", "3.1", r"nil rated|exempted", "3B.31c", 5),
    ("3B", "3.1", r"inward supplies.*reverse charge", "3B.31d", 5),
    ("3B", "3.1", r"non[- ]?gst outward", "3B.31e", 5),
    ("3B", "4", r"import of goods", "3B.4A1", 4),
    ("3B", "4", r"import of services", "3B.4A2", 4),
    ("3B", "4", r"inward supplies.*reverse charge", "3B.4A3", 4),
    ("3B", "4", r"from isd", "3B.4A4", 4),
    ("3B", "4", r"all other itc", "3B.4A5", 4),
    ("3B", "4", r"rules? 38|as per rules", "3B.4B1", 4),
    ("3B", "4", r"^\W*[a-z0-9]{0,2}\)?\W*others\b", "3B.4B2", 4),
    ("3B", "4", r"reclaimed", "3B.4D1", 4),
    ("3B", "4", r"ineligible itc|section 16\(4\)", "3B.4D2", 4),
    ("3B", "6.1", r"^\W*integrated\s+tax", "3B.61I", 10),
    ("3B", "6.1", r"^\W*central\s+tax", "3B.61C", 10),
    ("3B", "6.1", r"^\W*state\s*/?\s*ut\s+tax", "3B.61S", 10),
    ("3B", "6.1", r"^\W*cess\b", "3B.61X", 10),
    ("1", None, r"\bb2b\b", "G1.B2B", 5),
    ("1", None, r"\bb2c\b", "G1.B2C", 5),
    ("2B", None, r"total\s+itc\s+available|net\s+itc\s+available", "2B.ITC", 4),
    ("2A", None, r"total\s+itc\s+available|net\s+itc\s+available", "2B.ITC", 4),
    ("9", None, r"un-?registered persons", "G9.4A", 5),
    ("9", None, r"registered persons.*b2b|\(b2b\)", "G9.4B", 5),
    ("9", None, r"zero rated.*on payment", "G9.4C", 5),
    ("9", None, r"sezs? on payment", "G9.4D", 5),
    ("9", None, r"deemed exports?", "G9.4E", 5),
    ("9", None, r"advances on which tax has been paid", "G9.4F", 5),
    ("9", None, r"inward supplies.*reverse charge", "G9.4G", 5),
    ("9", None, r"zero rated.*without payment", "G9.5A", 5),
    ("9", None, r"sezs? without payment", "G9.5B", 5),
    ("9", None, r"recipient on reverse charge", "G9.5C", 5),
    ("9", None, r"\bexempted\b", "G9.5D", 5),
    ("9", None, r"nil rated", "G9.5E", 5),
    ("9", None, r"non-?gst supply", "G9.5F", 5),
]
DOC_LABEL = {"3B": "GSTR-3B", "1": "GSTR-1", "2B": "GSTR-2B", "2A": "GSTR-2A",
             "9": "GSTR-9 auto-drafted", "OTHER": "Other (manual map)"}
MONTH_RE = re.compile(r"\b(april|may|june|july|august|september|october|november|december|january|february|march)\b",
                      re.I)


def detect_doc(lines):
    head = " ".join(lines[:60]).lower()
    t = "OTHER"
    if re.search(r"gstr[- ]?3b", head):
        t = "3B"
    elif re.search(r"gstr[- ]?2b", head):
        t = "2B"
    elif re.search(r"gstr[- ]?2a", head):
        t = "2A"
    elif re.search(r"gstr[- ]?9(?![0-9a-z])", head):
        t = "9"
    elif re.search(r"gstr[- ]?1(?![0-9a-z])", head):
        t = "1"
    fy = ""
    m = re.search(r"(20\d\d)\s*[-/]\s*(\d{2,4})", head)
    if m:
        fy = "%s-%s" % (m.group(1), str(int(m.group(1)) + 1)[2:])
    pm = re.search(r"(?:period|tax period|month)\W{0,6}" + MONTH_RE.pattern, head, re.I)
    period = pm.group(1).title() if pm else ""
    return t, fy, period


def scan_lines(lines, dtype):
    """Return [(fact_key, [amounts])] found in the text lines of a summary PDF."""
    items, seen, consumed, sec = [], set(), set(), None
    for i, raw in enumerate(lines):
        if i in consumed:
            continue
        low = raw.lower()
        if dtype == "3B":
            for name, pat in SEC3B:
                if re.search(pat, low):
                    sec = name
        for dt, rs, pat, key, n in RULES:
            if dt != dtype or (rs and rs != sec) or key in seen or not re.search(pat, low):
                continue
            wrap = (dtype != "3B") or bool(ENUM_RE.match(raw))
            amts, used = line_amounts(lines, i, n, wrap)
            if len(amts) < n:
                continue
            items.append((key, amts[-n:]))
            seen.add(key)
            consumed.update(used)
            break
    return items


def compose(facts):
    """facts: key -> summed amounts. Returns proposals [(ref, values-with-None, source note)]."""
    P = []

    def rd5(v):   # [tv, igst, cgst, sgst, cess] -> [tv, central, state, integrated, cess]
        return [v[0], v[2], v[3], v[1], v[4]]

    def rd4(v):   # [igst, cgst, sgst, cess] -> [central, state, integrated, cess]
        return [v[1], v[2], v[0], v[3]]

    for k in sorted(facts):
        if k.startswith("G9."):
            P.append((k[3:], list(facts[k]), "GSTR-9 auto-drafted PDF"))
    if "G1.B2B" in facts or "G1.B2C" in facts:
        if "G1.B2B" in facts:
            P.append(("4B", rd5(facts["G1.B2B"]), "GSTR-1 summary (B2B)"))
        if "G1.B2C" in facts:
            P.append(("4A", rd5(facts["G1.B2C"]), "GSTR-1 summary (B2C)"))
    elif "3B.31a" in facts:
        P.append(("4B", rd5(facts["3B.31a"]), "GSTR-3B 3.1(a) - B2B/B2C split not in 3B; booked in 4B, split manually"))
    if "3B.31b" in facts:
        v = facts["3B.31b"]
        P.append(("4C" if sum(v[1:]) else "5A", rd5(v), "GSTR-3B 3.1(b) - split 4C/4D/5A/5B as needed"))
    if "3B.31c" in facts:
        P.append(("5D", rd5(facts["3B.31c"]), "GSTR-3B 3.1(c) - split exempt (5D) / nil (5E) as needed"))
    if "3B.31d" in facts:
        P.append(("4G", rd5(facts["3B.31d"]), "GSTR-3B 3.1(d) RCM inward supplies"))
    if "3B.31e" in facts:
        P.append(("5F", rd5(facts["3B.31e"]), "GSTR-3B 3.1(e) non-GST"))
    itc_map = [("3B.4A1", "6E1", "4A(1) import of goods (inputs)"), ("3B.4A2", "6F", "4A(2) import of services"),
               ("3B.4A3", "6D3", "4A(3) RCM inward - re-split among 6C/6D as per books"),
               ("3B.4A4", "6G", "4A(4) ISD"), ("3B.4A5", "6B1", "4A(5) all other ITC - split inputs/capital/services")]
    tot = None
    for k, ref, note in itc_map:
        if k in facts:
            v = rd4(facts[k])
            P.append((ref, v, "GSTR-3B " + note))
            tot = v[:] if tot is None else [a + b for a, b in zip(tot, v)]
    if tot is not None:
        P.append(("6A", tot, "GSTR-3B Table 4(A) total"))
    rev = [facts[k] for k in ("3B.4B1", "3B.4B2") if k in facts]
    if rev:
        P.append(("7H", rd4([sum(x[i] for x in rev) for i in range(4)]),
                  "GSTR-3B 4(B) reversals - re-classify to 7A-7E as per books"))
    if "3B.4D1" in facts:
        P.append(("6H", rd4(facts["3B.4D1"]), "GSTR-3B 4(D)(1) ITC reclaimed"))
    if "3B.4D2" in facts:
        P.append(("8F", rd4(facts["3B.4D2"]), "GSTR-3B 4(D)(2) ineligible ITC"))
    if "2B.ITC" in facts:
        P.append(("8A", rd4(facts["2B.ITC"]), "GSTR-2A/2B summary total ITC available"))
    if any(k.startswith("3B.61") for k in facts):
        for k, ref in (("3B.61I", "9A"), ("3B.61C", "9B"), ("3B.61S", "9C"), ("3B.61X", "9D")):
            if k in facts:
                v = facts[k]   # payable, neg.adj, itcI, itcC, itcS, itcCess, tds/tcs, cash, interest, late fee
                P.append((ref, [v[0], v[7], v[2], v[3], v[4], v[5]], "GSTR-3B 6.1 payment of tax"))
    elif "3B.31a" in facts:
        a, b, d = facts["3B.31a"], facts.get("3B.31b", [0] * 5), facts.get("3B.31d", [0] * 5)
        for ref, idx in (("9A", 1), ("9B", 2), ("9C", 3), ("9D", 4)):
            P.append((ref, [a[idx] + b[idx] + d[idx], None, None, None, None, None],
                      "Tax payable from 3B 3.1 (paid columns: fill manually)"))
    return P


# ----------------------------------------------------------------------------
# Excel / CSV invoice registers and portal Table 8A (any column layout)
# ----------------------------------------------------------------------------
KIND_LABEL = OrderedDict([("sales", "Sales / outward register"), ("purchase", "Purchase / inward register"),
                          ("portal", "Table 8A / GSTR-2A / 2B (GST portal)")])
FIELD_LABELS = OrderedDict([
    ("gstin", "GSTIN of party"), ("party", "Party name"), ("inv_no", "Invoice / note number"),
    ("inv_date", "Invoice / note date"), ("doc_type", "Invoice / document / note type"),
    ("taxable", "Taxable value"), ("igst", "Integrated tax (IGST)"), ("cgst", "Central tax (CGST)"),
    ("sgst", "State/UT tax (SGST/UTGST)"), ("cess", "Cess"), ("tax_total", "Total tax (if not split)"),
    ("inv_value", "Invoice value"), ("rate", "GST rate %"), ("pos", "Place of supply"),
    ("rcm", "Reverse charge (Y/N)"), ("itc", "ITC availability / eligibility"),
    ("category", "Category / ledger / goods-services / capital"), ("hsn", "HSN / SAC")])
FIELD_SYN = {
    "gstin": ["gstin of supplier", "gstin of recipient", "gstin uin of recipient", "gstin uin", "customer gstin",
              "supplier gstin", "party gstin", "buyer gstin", "vendor gstin", "recipient gstin", "gstin no",
              "gstin", "gst no", "gst number", "gstn", "uin"],
    "party": ["trade legal name", "trade name", "legal name", "party name", "customer name", "supplier name",
              "name of party", "name of customer", "name of supplier", "vendor name", "buyer name", "receiver name",
              "recipient name", "particulars", "party", "customer", "supplier", "vendor"],
    "inv_no": ["invoice number", "invoice no", "invoice num", "inv no", "inv number", "bill no", "bill number",
               "document number", "document no", "doc no", "doc number", "voucher no", "voucher number", "vch no",
               "note number", "note no", "credit note number", "debit note number", "note refund voucher number",
               "bill of entry number", "boe number", "supplier invoice no", "supplier invoice number",
               "vendor invoice no", "reference no", "ref no", "invoice"],
    "inv_date": ["invoice date", "inv date", "bill date", "document date", "doc date", "voucher date", "vch date",
                 "note date", "note refund voucher date", "bill of entry date", "boe date",
                 "supplier invoice date", "date"],
    "doc_type": ["invoice type", "document type", "doc type", "voucher type", "vch type", "transaction type",
                 "note type", "note refund voucher type", "supply type", "type of supply", "sales type",
                 "purchase type", "nature of document", "type"],
    "taxable": ["taxable value", "taxable amount", "taxable amt", "taxable", "assessable value", "basic value",
                "basic amount", "net amount", "net value", "value of supply"],
    "inv_value": ["invoice value", "invoice amount", "invoice total", "total invoice value", "gross total",
                  "gross amount", "total amount", "bill amount", "bill value", "note value", "document value",
                  "grand total"],
    "rate": ["rate", "gst rate", "tax rate", "rate of tax", "rate percent", "gst percent", "gst percentage",
             "tax percent", "applicable rate"],
    "tax_total": ["total tax", "tax amount", "total tax amount", "gst amount", "total gst", "gst tax", "tax", "gst"],
    "pos": ["place of supply", "pos", "state of supply", "place of supply state"],
    "rcm": ["supply attract reverse charge", "supply attracts reverse charge", "reverse charge",
            "reverse charge applicable", "rcm applicable", "rcm"],
    "itc": ["itc availability", "itc available", "itc eligibility", "eligibility of itc", "itc eligible",
            "eligible for itc", "availability of itc"],
    "category": ["ledger name", "ledger", "expense head", "expense", "nature", "category", "item type",
                 "goods services", "goods or services", "capital goods", "type of purchase", "purchase ledger",
                 "sales ledger", "account", "item group", "product type"],
    "hsn": ["hsn", "hsn code", "hsn sac", "hsn sac code", "sac", "sac code", "hsn no"],
}
STD_RATES = (0, 0.1, 0.25, 1, 1.5, 3, 5, 6, 7.5, 12, 18, 28, 40)
NUM_FIELDS = ("taxable", "igst", "cgst", "sgst", "cess", "tax_total", "inv_value", "rate")


def nh(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


FIELD_SYN_N = {f: [nh(s) for s in v] for f, v in FIELD_SYN.items()}


def colname(j):
    s, j = "", j + 1
    while j:
        j, rem = divmod(j - 1, 26)
        s = chr(65 + rem) + s
    return s


def cell_text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.strftime("%d-%m-%Y")
    return str(v).strip()


def to_num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s.lower() in ("", "-", "--", "na", "n/a", "nil", "none"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


def to_date(v):
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    if isinstance(v, (int, float)) and 20000 < v < 80000:
        return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(v))
    s = str(v or "").strip()
    if not s:
        return None
    for f in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y", "%d.%m.%Y", "%d %b %Y",
              "%d-%B-%Y", "%Y/%m/%d", "%d-%m-%y"):
        try:
            return datetime.datetime.strptime(s[:20], f).date()
        except ValueError:
            pass
    return None


def state_code(s):
    s = str(s or "").strip()
    m = re.match(r"^(\d{2})", s)
    if m and m.group(1) in GST_STATES:
        return m.group(1)
    low = s.lower()
    if len(low) > 3:
        for c, n in GST_STATES.items():
            if n.lower() in low:
                return c
    return ""


def read_workbook(path):
    """Return OrderedDict: sheet name -> list of rows (lists of cell values). Supports xlsx/xlsm/xls/csv."""
    ext = os.path.splitext(path)[1].lower()
    out = OrderedDict()
    if ext in (".csv", ".txt", ".tsv"):
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            sample = f.read(4096)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            out[os.path.basename(path)] = [list(r) for r in csv.reader(f, dialect)]
        return out
    if ext == ".xls":
        try:
            import xlrd
        except ImportError:
            raise RuntimeError("Old .xls files need xlrd (pip install xlrd). Alternatively open the file in Excel "
                               "and save it as .xlsx.")
        wb = xlrd.open_workbook(path)
        for sh in wb.sheets():
            rows = []
            for r in range(sh.nrows):
                row = []
                for c in range(sh.ncols):
                    v = sh.cell_value(r, c)
                    if sh.cell_type(r, c) == xlrd.XL_CELL_DATE:
                        try:
                            v = xlrd.xldate_as_datetime(v, wb.datemode)
                        except Exception:
                            pass
                    row.append(v)
                rows.append(row)
            out[sh.name] = rows
        return out
    if openpyxl is None:
        raise RuntimeError("Reading Excel files needs openpyxl:  pip install openpyxl")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            rows = []
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                rows.append(list(row))
                if i >= 300000:
                    break
            out[ws.title] = rows
    finally:
        wb.close()
    return out


def match_score(hn, syns):
    best = 0
    padded = " " + hn + " "
    for s in syns:
        if hn == s:
            return 3
        if " " + s + " " in padded:
            best = max(best, 2 if " " in s else (1.5 if len(s) >= 4 else 0))
    return best


def header_scores(h):
    hn = nh(h)
    res = []
    if not hn:
        return res
    is_rate = bool(re.search(r"\brate\b|percent|\bpct\b", hn)) or "%" in str(h)
    if not is_rate:
        if re.search(r"igst|integrated", hn):
            res.append(("igst", 2.6))
        if re.search(r"cgst|central", hn):
            res.append(("cgst", 2.6))
        if re.search(r"sgst|utgst|ugst|state ut|state tax", hn):
            res.append(("sgst", 2.6))
        if "cess" in hn:
            res.append(("cess", 2.6))
    for f, syns in FIELD_SYN_N.items():
        sc = match_score(hn, syns)
        if sc:
            res.append((f, sc))
    return res


def combined_headers(rows, h):
    if not rows or h >= len(rows):
        return []
    width = max(len(rows[h]), len(rows[h - 1]) if h > 0 else 0)
    out = []
    for j in range(width):
        a = cell_text(rows[h][j]) if j < len(rows[h]) else ""
        if not a and h > 0 and j < len(rows[h - 1]):
            a = cell_text(rows[h - 1][j])
        out.append(a)
    return out


def assign_map(headers):
    cands = []
    for j, h in enumerate(headers):
        for f, s in header_scores(h):
            cands.append((s, -j, f, j))
    cands.sort(reverse=True)
    mp, used = {}, set()
    for s, _n, f, j in cands:
        if f in mp or j in used or s < 1.5:
            continue
        mp[f] = j
        used.add(j)
    return mp


def detect_header(rows):
    best, hit = 0, None
    for h in range(min(len(rows), 40)):
        mp = assign_map(combined_headers(rows, h))
        core = any(k in mp for k in ("taxable", "igst", "cgst", "sgst", "tax_total", "inv_value"))
        if core and len(mp) >= 3 and len(mp) > best:
            best, hit = len(mp), h
    return hit, best


# ----------------------------------------------------------------------------
# GST paid (GSTR-3B 6.1 / PMT-06 challans, month-wise)  ->  GSTR-9 Table 9 and Table 19
# ----------------------------------------------------------------------------
PAID_HEADS = [("9A", r"integrated|igst"), ("9B", r"central|cgst"), ("9C", r"state|sgst|utgst|ut\s*tax"),
              ("9D", r"cess"), ("9E", r"interest"), ("9F", r"late\s*fee|latefee"), ("9G", r"penalt"),
              ("9H", r"other|fee")]
PAID_TEMPLATE = [["Month", "Challan / ARN ref", "Date of payment", "Tax Head", "Tax Payable", "Paid through Cash",
                  "ITC - Integrated", "ITC - Central", "ITC - State/UT", "ITC - Cess"],
                 ["April", "PMT-06/0001", "20-05-2025", "Integrated Tax", 0, 0, 0, 0, 0, 0],
                 ["April", "PMT-06/0002", "20-05-2025", "Central Tax", 0, 0, 0, 0, 0, 0],
                 ["April", "PMT-06/0003", "20-05-2025", "State/UT Tax", 0, 0, 0, 0, 0, 0],
                 ["April", "PMT-06/0004", "20-05-2025", "Cess", 0, 0, 0, 0, 0, 0],
                 ["April", "PMT-06/0005", "20-05-2025", "Interest", 0, 0, 0, 0, 0, 0],
                 ["April", "PMT-06/0006", "20-05-2025", "Late fee", 0, 0, 0, 0, 0, 0]]


def _paid_col(h):
    l = str(h or "").strip().lower()
    if not l:
        return None
    if "cash" in l:
        return "cash"
    if re.search(r"itc|credit", l):
        for k, pat in (("i0", r"integrated|igst"), ("i1", r"central|cgst"), ("i2", r"state|sgst|utgst|\but\b"),
                       ("i3", r"cess")):
            if re.search(pat, l):
                return k
        return None
    if re.search(r"payable|liabilit", l):
        return "pay"
    if re.search(r"^(tax\s*)?head|^description|^particular|^tax\b|^head", l):
        return "head"
    if re.search(r"month|period", l):
        return "month"
    return None


def parse_gst_paid(path):
    """Read a month-wise 'GST paid' CSV / Excel file (one row per month and tax head).
    Returns (values, info): values = {GSTR-9 ref: [payable, cash, ITC-I, ITC-C, ITC-S, ITC-Cess]} for 9A-9H,
    info = dict(rows, months, untied (list of messages), late_fee)."""
    book = read_workbook(path)
    rows = next(iter(book.values()))
    hi = next((i for i, r in enumerate(rows) if sum(1 for c in r if _paid_col(c)) >= 4), None)
    if hi is None:
        raise ValueError("Header row not found. Needed columns: Month, Tax Head, Tax Payable, Paid through Cash, "
                         "ITC - Integrated / Central / State-UT / Cess (use 'Save GST paid template').")
    cols = {}
    for j, c in enumerate(rows[hi]):
        k = _paid_col(c)
        if k and k not in cols:
            cols[k] = j
    for need in ("head", "pay", "cash"):
        if need not in cols:
            raise ValueError("Column missing: %s" % {"head": "Tax Head", "pay": "Tax Payable",
                                                     "cash": "Paid through Cash"}[need])
    vals = OrderedDict((ref, [0.0] * 6) for ref, _ in PAID_HEADS)
    untied, months, n = [], set(), 0
    for r in rows[hi + 1:]:
        if len(r) <= cols["head"] or not str(r[cols["head"]] or "").strip():
            continue
        head = str(r[cols["head"]]).strip().lower()
        if head.startswith("total"):
            continue
        ref = next((x for x, pat in PAID_HEADS if re.search(pat, head)), None)
        if ref is None:
            continue

        def num(k):
            j = cols.get(k)
            if j is None or j >= len(r) or r[j] in (None, ""):
                return 0.0
            return float(r[j]) if isinstance(r[j], (int, float)) else parse_num(r[j])
        row = [num("pay"), num("cash"), num("i0"), num("i1"), num("i2"), num("i3")]
        mon = str(r[cols["month"]]).strip() if "month" in cols and cols["month"] < len(r) else ""
        if abs(row[0] - sum(row[1:])) > 0.5:
            untied.append("%s %s: payable %s but cash + ITC = %s" % (mon or "row %d" % (n + 1), head.title(),
                                                                      fmt_inr(row[0]), fmt_inr(sum(row[1:]))))
        for i in range(6):
            vals[ref][i] += row[i]
        months.add(mon)
        n += 1
    if not n:
        raise ValueError("No tax-head rows found in the file.")
    return ({k: [round(x, 2) for x in v] for k, v in vals.items()},
            {"rows": n, "months": len([m for m in months if m]), "untied": untied})


# ----------------------------------------------------------------------------
# Profile from Excel / CSV  (label + value pairs, any sheet)
# ----------------------------------------------------------------------------
PROFILE_SYN = [
    ("gstin", r"^gstin|^gst\s*(no|number|in)|^gstn"), ("trade", r"trade\s*name"), ("legal", r"legal\s*name|^name of (the )?(taxpayer|assessee|company)|^taxpayer"),
    ("fy", r"financial\s*year|^fy\b|^year"),
    ("cert_name", r"(certifier|auditor|preparer|signatory|ca|cma)\b.*name|^name of (the )?(certifier|auditor|ca)|^cert.*name"),
    ("cert_desig", r"designation"), ("cert_memno", r"member|^cert.*(no|number)"),
    ("cert_firm", r"firm|organi[sz]ation"), ("cert_place", r"^place"), ("cert_date", r"date of cert|certification date|^cert.*date"),
    ("due", r"due\s*date"), ("filed", r"filing\s*date|date of filing|filed on"),
    ("perday", r"per\s*day|fee per day|late fee per"),
]


def _prof_date(v):
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.strftime("%d/%m/%Y")
    t = str(v or "").strip()
    d = parse_date(t) if t else None
    return d.strftime("%d/%m/%Y") if d else t


def parse_profile(path):
    """Read profile details from an Excel / CSV file with 'Field | Value' rows (or a header row + one value row).
    Returns OrderedDict key -> text, using the same keys as the Profile tab."""
    out = OrderedDict()
    for _name, rows in read_workbook(path).items():
        for r in rows:
            cells = [c for c in r if c not in (None, "")]
            if len(cells) < 2:
                continue
            label = str(cells[0]).strip().lower()
            key = next((k for k, pat in PROFILE_SYN if re.search(pat, label)), None)
            if key is None or key in out:
                continue
            v = cells[1]
            if key in ("cert_date", "due", "filed"):
                v = _prof_date(v)
            elif key == "gstin":
                v = re.sub(r"\s+", "", str(v)).upper()
            elif key == "fy":
                m = re.search(r"(20\d\d)\s*[-/]\s*(\d{2,4})", str(v))
                v = "%s-%s" % (m.group(1), str(int(m.group(1)) + 1)[2:]) if m else str(v).strip()
            elif key == "perday":
                v = str(v).strip()
            else:
                v = str(v).strip()
            out[key] = v
    if not out:
        raise ValueError("No profile fields found. Use two columns: Field (e.g. GSTIN, Legal name, Financial year) "
                         "and Value.")
    return out


# ----------------------------------------------------------------------------
# Table values from Excel (rows keyed by GSTR-9 / 9C reference: 4F, 6H, 7A, 10 ... 19B)
# ----------------------------------------------------------------------------
def parse_table_values(path):
    """Read 'Ref | Particulars | numbers...' sheets. Sheets named 9C_* map to GSTR-9C rows (prefix C).
    Returns OrderedDict ref -> values (as many as the row has columns)."""
    out = OrderedDict()
    skip = ("readme", "audited_fs", "profile", "t17", "t18", "9c_t14", "9c_t9", "9c_reasons")
    for name, rows in read_workbook(path).items():
        lname = name.strip().lower()
        if lname.startswith(skip):
            continue
        prefix = "C" if lname.startswith("9c") else ""
        for r in rows:
            if not r or r[0] in (None, ""):
                continue
            first = str(r[0]).strip()
            nums = [float(c) for c in r[2:] if isinstance(c, (int, float)) and not isinstance(c, bool)]
            if lname == "t9":
                ref = next((x for x, pat in PAID_HEADS if re.search(pat, first.lower())), None)
                if ref and len(nums) >= 6:
                    out[ref] = nums[:6]
                continue
            ref = prefix + first
            info = ROWINFO.get(ref)
            if not info or info[1]["f"] is not None or not nums:
                continue
            n = len(info[0]["cols"])
            out[ref] = (nums[-n:] if len(nums) >= n else nums + [0.0] * (n - len(nums)))
    if not out:
        raise ValueError("No rows with GSTR-9 / 9C references (4F, 6H, 7A ... 19B) were found.")
    return out


def make_cfg(name, rows, kind):
    h, _s = detect_header(rows)
    cfg = {"name": name, "rows": rows, "hdr": h if h is not None else 0, "detected": h is not None}
    cfg["headers"] = combined_headers(rows, cfg["hdr"])
    cfg["map"] = assign_map(cfg["headers"]) if h is not None else {}
    cfg["use"] = h is not None
    if kind == "portal" and re.search(r"b2ba|cdnra|amend|isda", name.lower()):
        cfg["use"] = False
    return cfg


def _truthy(v):
    s = str(v or "").strip().lower()
    return s in ("1", "true") or s.startswith(("y", "rcm", "reverse"))


def extract_records(cfg, kind, dsname, own_state, fy_range):
    rows, mp, recs = cfg["rows"], cfg["map"], []

    def g(row, f):
        j = mp.get(f)
        return row[j] if j is not None and j < len(row) else None
    for ri in range(cfg["hdr"] + 1, len(rows)):
        row = rows[ri]
        if not any(cell_text(c) for c in row):
            continue
        first = " ".join(cell_text(c).lower() for c in row[:3])
        if re.match(r"\s*(grand\s+)?total\b", first):
            continue
        v = {f: to_num(g(row, f)) for f in NUM_FIELDS}
        if all(v[f] is None for f in ("taxable", "igst", "cgst", "sgst", "cess", "tax_total", "inv_value")):
            continue
        gs = cell_text(g(row, "gstin")).upper().replace(" ", "")
        if gs in ("URP", "NA", "N/A", "UNREGISTERED", "-", "NIL"):
            gs = ""
        r = {"ds": dsname, "dkind": kind, "sheet": cfg["name"], "row": ri + 1, "issues": [], "gstin": gs,
             "party": cell_text(g(row, "party")), "inv_no": cell_text(g(row, "inv_no")),
             "doc_type": cell_text(g(row, "doc_type")), "pos": cell_text(g(row, "pos")),
             "category": cell_text(g(row, "category")), "hsn": cell_text(g(row, "hsn")),
             "rcm": _truthy(g(row, "rcm")), "itc_text": cell_text(g(row, "itc")), "rate": v["rate"]}
        r["date"] = to_date(g(row, "inv_date"))
        ig, cg, sg, ce = (v[k] or 0.0 for k in ("igst", "cgst", "sgst", "cess"))
        taxable = v["taxable"]
        place = state_code(r["pos"]) or (gs[:2] if len(gs) == 15 else "")
        intra = (place == own_state) if (place and own_state) else None
        has_split = any(f in mp for f in ("igst", "cgst", "sgst"))
        tt = v["tax_total"]
        if not has_split and tt is None and taxable is not None and v["rate"] is not None:
            tt = round(taxable * v["rate"] / 100.0, 2)
            r["issues"].append(("INFO", "Tax computed from rate (no tax columns in sheet)"))
        if not has_split and tt is not None:
            if intra:
                cg = sg = round(tt / 2.0, 2)
            else:
                ig = tt
            r["issues"].append(("INFO", "Tax split into IGST / CGST+SGST by place of supply (assumed)"))
        if taxable is None:
            if v["inv_value"] is not None:
                taxable = v["inv_value"] - (ig + cg + sg + ce)
                r["issues"].append(("INFO", "Taxable value derived as invoice value minus tax"))
            else:
                taxable = 0.0
        r.update(taxable=taxable, igst=ig, cgst=cg, sgst=sg, cess=ce, inv_value=v["inv_value"] or 0.0)
        r["kind"] = doc_kind(r)
        if r["kind"] == "CN":
            for k in ("taxable", "igst", "cgst", "sgst", "cess", "inv_value"):
                r[k] = -abs(r[k])
        elif r["kind"] == "DN":
            for k in ("taxable", "igst", "cgst", "sgst", "cess", "inv_value"):
                r[k] = abs(r[k])
        s = r["itc_text"].lower()
        r["itc_no"] = bool(s) and bool(re.match(r"(no\b|n$|inelig|not elig|not avail|block|nil)", s))
        quality_checks(r, intra, fy_range)
        recs.append(r)
    return recs


def doc_kind(r):
    d = str(r["doc_type"]).strip().lower()
    sh = r["sheet"].lower()
    if re.search(r"credit|return|\bcn\b|\bcrn\b", d) or d in ("c", "cr"):
        return "CN"
    if re.search(r"debit|\bdn\b|\bdrn\b", d) or d in ("d", "dr"):
        if r["dkind"] == "purchase":
            r["issues"].append(("INFO", "Debit note in purchase register treated as ITC increase; change the type "
                                        "if it is a purchase return"))
        return "DN"
    if not d and "cdn" in sh:
        r["issues"].append(("INFO", "Note type missing - treated as credit note"))
        return "CN"
    return "INV"


def quality_checks(r, intra, fy_range):
    iss = r["issues"]
    g = r["gstin"]
    if g and (len(g) != 15 or not valid_gstin(g)):
        iss.append(("WARN", "GSTIN '%s' is invalid" % g))
    if not r["date"]:
        iss.append(("WARN", "Date missing or unreadable"))
    elif fy_range and not (fy_range[0] <= r["date"] <= fy_range[1]):
        r["outfy"] = True
        iss.append(("INFO", "Dated outside the financial year (%s)" % r["date"].strftime("%d-%m-%Y")))
    if not r["inv_no"]:
        iss.append(("WARN", "Invoice / note number missing"))
    if r["igst"] and (r["cgst"] or r["sgst"]):
        iss.append(("WARN", "Both IGST and CGST/SGST charged on the same invoice"))
    if abs(r["cgst"] - r["sgst"]) > 1:
        iss.append(("WARN", "CGST and SGST differ (%s vs %s)" % (fmt_inr(r["cgst"]), fmt_inr(r["sgst"]))))
    if intra is True and r["igst"]:
        iss.append(("WARN", "IGST charged on an intra-state supply"))
    if intra is False and (r["cgst"] or r["sgst"]):
        iss.append(("WARN", "CGST/SGST charged on an inter-state supply"))
    tx = abs(r["taxable"])
    if tx >= 10:
        imp = (abs(r["igst"]) + abs(r["cgst"]) + abs(r["sgst"])) / tx * 100.0
        if imp > 0.05 and min(abs(imp - s) for s in STD_RATES) > 0.6:
            iss.append(("WARN", "Implied tax rate %.2f%% is not a standard GST rate" % imp))


def mark_duplicates(recs):
    seen = {}
    for r in recs:
        if not r["inv_no"]:
            continue
        k = (r["gstin"], r["inv_no"].upper(), r["kind"], r["sheet"])
        if k in seen:
            r["issues"].append(("WARN", "Duplicate of row %d (same GSTIN, number and type)" % seen[k]))
        else:
            seen[k] = r["row"]


def sales_ref(r):
    t = " ".join([str(r["doc_type"]), str(r["category"]), r["sheet"]]).lower()
    tax = r["igst"] + r["cgst"] + r["sgst"] + r["cess"]
    if re.search(r"advance", t) and not re.search(r"adjust", t):
        return "4F"
    if re.search(r"\bsez", t):
        return "4D" if abs(tax) > 0.005 else "5B"
    if re.search(r"deemed|\bde\b", t):
        return "4E"
    if re.search(r"export|expwp|expwop|\bexp\b|zero rated|\bzero\b", t):
        return "4C" if abs(tax) > 0.005 else "5A"
    if re.search(r"non[- ]?gst|nongst|no supply", t):
        return "5F"
    if "exempt" in t:
        return "5D"
    if re.search(r"\bnil\b", t):
        return "5E"
    if r["rcm"]:
        return "5C"
    if re.search(r"b2cs|b2cl|cdnur|b2c|unregistered|consumer|retail", t):
        return "4A"
    if abs(tax) < 0.005 and abs(r["taxable"]) > 0.005 and r["rate"] in (None, 0.0):
        r["issues"].append(("INFO", "No tax and no rate: classed as nil-rated (5E); split exempt / nil / non-GST "
                                    "if needed"))
        return "5E"
    if len(r["gstin"]) == 15 or re.search(r"b2b|cdnr|registered", t):
        return "4B"
    return "4A"


def sales_target(r):
    base = sales_ref(r)
    k = r["kind"]
    if k == "INV":
        return base, 1
    if base == "4A":
        return "4A", 1
    if base in ("4B", "4C", "4D", "4E", "4F"):
        return ("4I", -1) if k == "CN" else ("4J", 1)
    return ("5H", -1) if k == "CN" else ("5I", 1)


def purchase_target(r):
    t = " ".join([str(r["doc_type"]), str(r["category"]), r["sheet"]]).lower()
    cat = (str(r["category"]) + " " + str(r["doc_type"])).lower()
    reg = len(r["gstin"]) == 15
    cap = bool(re.search(r"capital|asset|machinery|equipment|plant|\bcg\b", t))
    svc = bool(re.search(r"service|expense|professional|rent|freight|labou?r|fees|charges|commission|insurance|"
                         r"repair|maintenance", cat))
    idx = 2 if cap else (3 if svc else 1)
    imp = bool(re.search(r"import|bill of entry|\bboe\b|impg", t))
    isd = bool(re.search(r"\bisd\b|input service distributor", t))
    out = {"ref": "6B%d" % idx, "g4": False, "g8": False}
    if r["itc_no"]:
        out["ref"] = "8F"
    elif imp:
        if svc and not cap:
            out.update(ref="6F", g4=True)
        else:
            out.update(ref="6E%d" % (2 if cap else 1), g8=True)
    elif isd:
        out["ref"] = "6G"
    elif r["rcm"]:
        out.update(ref=("6D%d" if reg else "6C%d") % idx, g4=True)
    return out


def norm_inv(s):
    s = re.sub(r"[^A-Z0-9]", "", str(s).upper())
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", s)


def rtax(r):
    return r["igst"] + r["cgst"] + r["sgst"] + r["cess"]


RECON_STATUS = ["Matched", "Matched - amount differs", "Probable match (invoice no. differs)",
                "In books only (not in 8A/2B)", "In 8A/2B only (not in books)"]


def _rrow(status, b, p):
    d = {"status": status, "b": b, "p": p}
    src = b or p
    d["gstin"], d["party"] = src["gstin"], (b or p)["party"] or (p or b)["party"]
    d["b_inv"], d["p_inv"] = (b["inv_no"] if b else ""), (p["inv_no"] if p else "")
    d["b_tx"], d["p_tx"] = (b["taxable"] if b else 0.0), (p["taxable"] if p else 0.0)
    d["b_tax"], d["p_tax"] = (rtax(b) if b else 0.0), (rtax(p) if p else 0.0)
    d["diff"] = d["b_tax"] - d["p_tax"]
    return d


def reconcile(books, portal, tol=1.0):
    rows, pidx, used = [], defaultdict(list), set()
    for i, p in enumerate(portal):
        pidx[(p["gstin"], norm_inv(p["inv_no"]), p["kind"] == "CN")].append(i)
    left = []
    for b in books:
        lst = [i for i in pidx.get((b["gstin"], norm_inv(b["inv_no"]), b["kind"] == "CN"), []) if i not in used]
        if lst:
            used.add(lst[0])
            p = portal[lst[0]]
            ok = abs(rtax(b) - rtax(p)) <= tol and abs(b["taxable"] - p["taxable"]) <= tol
            rows.append(_rrow("Matched" if ok else "Matched - amount differs", b, p))
        else:
            left.append(b)
    rest = defaultdict(list)
    for i in range(len(portal)):
        if i not in used:
            rest[portal[i]["gstin"]].append(i)
    for b in left:
        hit = None
        for i in rest.get(b["gstin"], []):
            p = portal[i]
            if (b["kind"] == "CN") == (p["kind"] == "CN") and abs(rtax(b) - rtax(p)) <= tol \
                    and abs(b["taxable"] - p["taxable"]) <= tol:
                hit = i
                break
        if hit is not None:
            rest[b["gstin"]].remove(hit)
            used.add(hit)
            rows.append(_rrow("Probable match (invoice no. differs)", b, portal[hit]))
        else:
            rows.append(_rrow("In books only (not in 8A/2B)", b, None))
    for lst in rest.values():
        for i in lst:
            rows.append(_rrow("In 8A/2B only (not in books)", None, portal[i]))
    summ = OrderedDict((s, [0, 0.0, 0.0]) for s in RECON_STATUS)
    for d in rows:
        e = summ[d["status"]]
        e[0] += 1
        e[1] += d["b_tax"]
        e[2] += d["p_tax"]
    return rows, summ


def analyse_data(datasets, own_state, fy_range, opts):
    """Classify every invoice row and build the GSTR-9 figures, month-wise data and the books-vs-8A recon."""
    res = {"sales": OrderedDict(), "purch": OrderedDict(), "portal": [0.0] * 4, "portal_n": 0, "portal_skip": 0,
           "mon": {}, "recon": [], "recon_sum": OrderedDict(), "issues": [], "skipped_fy": 0,
           "has": {"sales": False, "purchase": False, "portal": False}}

    def add(dic, ref, vec):
        e = dic.setdefault(ref, [[0.0] * len(vec), 0])
        e[0] = [a + b for a, b in zip(e[0], vec)]
        e[1] += 1
    books, portal = [], []
    for ds in datasets:
        res["has"][ds["kind"]] = True
        for r in ds["records"]:
            r["tgt"], r["used"] = "", True
            if opts.get("fy_only") and r.get("outfy"):
                r["used"] = False
                res["skipped_fy"] += 1
                continue
            mref = ("M%02d" % r["date"].month) if r["date"] else None
            mv = res["mon"].setdefault(mref, [0.0] * 12) if (mref and ds["kind"] != "portal") else None
            if ds["kind"] == "sales":
                ref, mult = sales_target(r)
                r["tgt"] = ref
                add(res["sales"], ref, [x * mult for x in (r["taxable"], r["cgst"], r["sgst"], r["igst"], r["cess"])])
                if mv is not None:
                    base = sales_ref(r)
                    col = 1 if base == "4A" else (2 if base in ("5C", "5D", "5E", "5F") else
                                                  (3 if base in ("5A", "5B") else 0))
                    mv[col] += r["taxable"]
                    for k, i in (("igst", 4), ("cgst", 5), ("sgst", 6), ("cess", 7)):
                        mv[i] += r[k]
            elif ds["kind"] == "purchase":
                t = purchase_target(r)
                r["tgt"] = t["ref"]
                vec4 = [r["cgst"], r["sgst"], r["igst"], r["cess"]]
                add(res["purch"], t["ref"], vec4)
                if t["g4"]:
                    add(res["purch"], "4G", [r["taxable"]] + vec4)
                if t["g8"]:
                    add(res["purch"], "8G", [0.0, 0.0, r["igst"], 0.0])
                if mv is not None and t["ref"].startswith("6"):
                    for k, i in (("igst", 8), ("cgst", 9), ("sgst", 10), ("cess", 11)):
                        mv[i] += r[k]
                if t["ref"].startswith("6B") and len(r["gstin"]) == 15 and not r["rcm"]:
                    books.append(r)
            else:
                if (opts.get("excl_rcm") and r["rcm"]) or (opts.get("excl_noitc") and r["itc_no"]):
                    r["used"] = False
                    res["portal_skip"] += 1
                    continue
                r["tgt"] = "8A"
                res["portal"] = [a + b for a, b in zip(res["portal"], (r["cgst"], r["sgst"], r["igst"], r["cess"]))]
                res["portal_n"] += 1
                portal.append(r)
            for sev, msg in r["issues"]:
                res["issues"].append((sev, ds["name"], r["sheet"], r["row"], r["inv_no"], msg))
    if not res["has"]["sales"]:
        for v in res["mon"].values():
            for i in range(8):
                v[i] = None
    if not res["has"]["purchase"]:
        for v in res["mon"].values():
            for i in range(8, 12):
                v[i] = None
    if res["has"]["purchase"] and res["has"]["portal"]:
        res["recon"], res["recon_sum"] = reconcile(books, portal)
    return res


def sort_refs(refs):
    return sorted(refs, key=lambda r: [(0, int(x), "") if x.isdigit() else (1, 0, x)
                                       for x in re.findall(r"\d+|[A-Za-z]+", r)])


def summary_rows(res):
    """Rows for the analysis summary: (kind, label, count, [taxable, cgst, sgst, igst, cess] or [cgst..cess], note)."""
    out = []

    def lab(ref):
        return "%s  %s" % (ref, ROWINFO[ref][1]["label"][:80]) if ref in ROWINFO else ref
    if res["has"]["sales"]:
        out.append(("grp", "SALES / OUTWARD REGISTER -> GSTR-9 Part II", None, None, ""))
        for ref in sort_refs(res["sales"]):
            v, n = res["sales"][ref]
            out.append(("row", lab(ref), n, v, ""))
    if res["has"]["purchase"]:
        out.append(("grp", "PURCHASE / INWARD REGISTER -> GSTR-9 Table 4G, 6, 8F, 8G", None, None, ""))
        for ref in sort_refs(res["purch"]):
            v, n = res["purch"][ref]
            out.append(("row", lab(ref), n, v, "4-column: Central, State/UT, Integrated, Cess"
                        if len(v) == 4 else ""))
    if res["has"]["portal"]:
        out.append(("grp", "TABLE 8A / GSTR-2A / 2B (PORTAL)", None, None, ""))
        out.append(("row", "8A  ITC as per portal (RCM and ITC-not-available rows per options)",
                    res["portal_n"], res["portal"], "%d rows left out by options" % res["portal_skip"]))
    if res["recon_sum"]:
        out.append(("grp", "RECONCILIATION - books purchases vs Table 8A (tax amounts)", None, None, ""))
        for s, (n, bt, pt) in res["recon_sum"].items():
            out.append(("row", s, n, [0.0, 0.0, 0.0, bt, pt], "books tax | portal tax"))
    return out


def build_proposals(res):
    """[use, ref, values, source] for applying analysis to the return."""
    P = []
    for ref in sort_refs(res["sales"]):
        v, n = res["sales"][ref]
        P.append([True, ref, [round(x, 2) for x in v], "Sales register (%d rows)" % n])
    for ref in sort_refs(res["purch"]):
        v, n = res["purch"][ref]
        P.append([True, ref, [round(x, 2) for x in v], "Purchase register (%d rows)" % n])
    if res["portal_n"]:
        P.append([True, "8A", [round(x, 2) for x in res["portal"]], "Table 8A / 2A / 2B (%d rows)" % res["portal_n"]])
    if res["recon_sum"]:
        n, bt, pt = res["recon_sum"]["In 8A/2B only (not in books)"]
        po = [0.0] * 4
        for d in res["recon"]:
            if d["status"].startswith("In 8A/2B only") and d["p"]:
                po = [a + b for a, b in zip(po, (d["p"]["cgst"], d["p"]["sgst"], d["p"]["igst"], d["p"]["cess"]))]
        if n:
            P.append([False, "8E", [round(x, 2) for x in po],
                      "SUGGESTION ONLY: ITC in 8A/2B but not in books (%d invoices) - review before using" % n])
    for mref in sorted(res["mon"], key=lambda m: [4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3].index(int(m[1:]))):
        P.append([True, mref, [None if x is None else round(x, 2) for x in res["mon"][mref]],
                  "Month-wise from invoice dates"])
    return P


def analysis_blocks(res, datasets):
    """Export blocks (sheet, title, cols, rows[(kind, cells)]) for the invoice analysis."""
    B = []
    rows = []
    for kind, label, n, v, note in summary_rows(res):
        if kind == "grp":
            rows.append(("hdr", [label, "", "", "", "", "", ""]))
        else:
            vv = list(v)
            if len(vv) == 4:
                vv = [0.0] + vv
            rows.append(("inp", [label, n] + [float(x) for x in vv[:5]]))
    B.append(("Invoice Summary", "Analysis summary", ["Item", "Rows", "Taxable", "Central", "State/UT", "Integrated",
                                                      "Cess"], rows))
    if res["recon"]:
        B.append(("Recon", "Books vs Table 8A - invoice level",
                  ["Status", "GSTIN", "Party", "Invoice (books)", "Invoice (8A)", "Taxable (books)", "Taxable (8A)",
                   "Tax (books)", "Tax (8A)", "Difference"],
                  [("inp", [d["status"], d["gstin"], d["party"], d["b_inv"], d["p_inv"], float(d["b_tx"]),
                            float(d["p_tx"]), float(d["b_tax"]), float(d["p_tax"]), float(d["diff"])])
                   for d in res["recon"]]))
    B.append(("Data Issues", "Data quality issues", ["Level", "Dataset", "Sheet", "Row", "Invoice", "Issue"],
              [("inp", list(i)) for i in res["issues"]]))
    inv = []
    for ds in datasets:
        for r in ds["records"]:
            inv.append(("inp", [ds["name"], KIND_LABEL[ds["kind"]], r["date"].strftime("%d-%m-%Y") if r["date"] else "",
                                r["gstin"], r["party"], r["inv_no"], r["kind"], float(r["taxable"]), float(r["cgst"]),
                                float(r["sgst"]), float(r["igst"]), float(r["cess"]), r.get("tgt", ""),
                                "Yes" if r.get("used", True) else "No"]))
    B.append(("Invoices", "All invoice rows read", ["Dataset", "Type", "Date", "GSTIN", "Party", "Invoice no.", "Kind",
                                                    "Taxable", "Central", "State/UT", "Integrated", "Cess",
                                                    "GSTR-9 row", "Included"], inv))
    return B


def write_xlsx(path, blocks):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    sheets, rowpos = {}, {}
    for sheet, title, cols, rows in blocks:
        ws = sheets.get(sheet) or wb.create_sheet(sheet[:31])
        sheets[sheet] = ws
        r = rowpos.get(sheet, 1)
        ws.cell(r, 1, title).font = Font(bold=True, size=12)
        r += 1
        for j, c in enumerate(cols):
            x = ws.cell(r, j + 1, c)
            x.font = Font(bold=True)
            x.fill = PatternFill("solid", fgColor="DFE7F2")
        r += 1
        for kind, cells in rows:
            for j, v in enumerate(cells):
                x = ws.cell(r, j + 1, v)
                if isinstance(v, float):
                    x.number_format = "#,##0.00"
                if kind in ("hdr", "calc"):
                    x.font = Font(bold=True)
                if sheet in ("Notes", "Checks", "Data Issues"):
                    x.alignment = Alignment(wrap_text=True, vertical="top")
            r += 1
        rowpos[sheet] = r + 1
    for ws in sheets.values():
        ws.column_dimensions["A"].width = 14
        ws.column_dimensions["B"].width = 60
        for col in "CDEFGHIJKLMN":
            ws.column_dimensions[col].width = 18
    wb.save(path)


# ----------------------------------------------------------------------------
# GUI widgets
# ----------------------------------------------------------------------------
def fixed_map(style, option):
    return [e for e in style.map("Treeview", query_opt=option) if e[:2] != ("!disabled", "!selected")]


class SectionGrid(ttk.Frame):
    """Spreadsheet-like grid for one section (table) of the return."""

    def __init__(self, master, app, sec):
        super().__init__(master)
        self.app, self.sec, self.cur_col, self.editor, self.edit_state = app, sec, 0, None, None
        self.rows = {}
        self.order = []
        n = len(sec["cols"])
        ttk.Label(self, text=sec["title"], font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=6, pady=(6, 2))
        ttk.Label(self, text="Double-click a white cell (or press Enter) to type. Enter = down, Tab = right, "
                             "Esc = cancel, Del = clear. Grey rows are calculated.",
                  foreground="#555").pack(anchor="w", padx=6)
        fr = ttk.Frame(self)
        fr.pack(fill="both", expand=True, padx=6, pady=4)
        cols = ("ref", "desc") + tuple("v%d" % i for i in range(n))
        self.tree = ttk.Treeview(fr, columns=cols, show="headings", selectmode="browse")
        ysb = ttk.Scrollbar(fr, orient="vertical", command=self.tree.yview)
        xsb = ttk.Scrollbar(fr, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")
        fr.rowconfigure(0, weight=1)
        fr.columnconfigure(0, weight=1)
        self.tree.heading("ref", text="Ref")
        self.tree.column("ref", width=60, stretch=False)
        self.tree.heading("desc", text="Particulars")
        self.tree.column("desc", width=560 if n <= 5 else 420, stretch=True)
        for i, name in enumerate(sec["cols"]):
            self.tree.heading("v%d" % i, text=name)
            self.tree.column("v%d" % i, width=130 if n <= 6 else 115, anchor="e", stretch=False)
        self.tree.tag_configure("hdr", background=SAFFRON_LT, foreground=NAVY, font=("Segoe UI", 10, "bold"))
        self.tree.tag_configure("calc", background=SAFFRON_XL, foreground=NAVY, font=("Segoe UI", 10, "bold"))
        self.tree.tag_configure("inp", background="#ffffff")
        for i, r in enumerate(sec["rows"]):
            iid = r["ref"] or "h%d" % i
            self.rows[iid] = r
            self.tree.insert("", "end", iid=iid, tags=(r["type"],), values=("", r["label"]) + ("",) * n)
            if r["type"] == "inp":
                self.order.append(iid)
        self.detail = ttk.Label(self, text="", wraplength=1000, foreground="#222")
        self.detail.pack(anchor="w", padx=8, pady=(0, 6))
        self.tree.bind("<<TreeviewSelect>>", self._select)
        self.tree.bind("<Double-1>", self._dbl)
        self.tree.bind("<Button-1>", self._click, add="+")
        self.tree.bind("<Return>", lambda e: self._start_sel())
        self.tree.bind("<Delete>", lambda e: self._clear())
        self.refresh()

    def refresh(self):
        n = len(self.sec["cols"])
        for iid, r in self.rows.items():
            if r["type"] == "hdr":
                continue
            vals = [fmt_inr(self.app.get(r["ref"], i)) for i in range(n)]
            self.tree.item(iid, values=(r["ref"], r["label"]) + tuple(vals))

    def _select(self, _e):
        s = self.tree.selection()
        if s:
            r = self.rows[s[0]]
            self.detail.config(text=("%s  %s" % (r["ref"], r["label"])).strip())

    def _click(self, e):
        col = self.tree.identify_column(e.x)
        try:
            self.cur_col = max(0, int(col[1:]) - 3)
        except ValueError:
            pass
        self._finish(True)

    def _dbl(self, e):
        iid = self.tree.identify_row(e.y)
        col = self.tree.identify_column(e.x)
        try:
            ci = int(col[1:]) - 3
        except ValueError:
            return
        if iid and ci >= 0:
            self.start_edit(iid, ci)

    def _start_sel(self):
        s = self.tree.selection()
        if s:
            self.start_edit(s[0], min(self.cur_col, len(self.sec["cols"]) - 1))

    def _clear(self):
        s = self.tree.selection()
        if s and self.rows[s[0]]["type"] == "inp":
            self.app.set_value(s[0], self.cur_col, 0.0)

    def start_edit(self, iid, ci):
        r = self.rows.get(iid)
        if not r or r["type"] != "inp":
            self.bell()
            return
        self._finish(True)
        self.tree.selection_set(iid)
        self.tree.see(iid)
        self.update_idletasks()
        bb = self.tree.bbox(iid, "#%d" % (ci + 3))
        if not bb:
            return
        v = self.app.get(iid, ci)
        e = ttk.Entry(self.tree, justify="right")
        e.insert(0, "" if not v else "%.2f" % v)
        e.select_range(0, "end")
        e.place(x=bb[0], y=bb[1], width=bb[2], height=bb[3])
        e.focus_set()
        e.bind("<Return>", lambda ev: self._finish(True, "down"))
        e.bind("<Tab>", lambda ev: (self._finish(True, "right"), "break")[1])
        e.bind("<Escape>", lambda ev: self._finish(False))
        e.bind("<FocusOut>", lambda ev: self._finish(True))
        self.editor, self.edit_state, self.cur_col = e, (iid, ci), ci

    def _finish(self, commit, move=None):
        if not self.editor:
            return
        ed, (iid, ci) = self.editor, self.edit_state
        self.editor = None
        text = ed.get()
        ed.destroy()
        if commit:
            try:
                v = parse_num(text)
            except ValueError:
                self.bell()
                messagebox.showwarning(APP_NAME, "Please enter a valid number.")
                return
            if abs(v - self.app.get(iid, ci)) > 1e-9:
                self.app.set_value(iid, ci, v)
        if move:
            n = len(self.sec["cols"])
            k = self.order.index(iid)
            if move == "down" and k + 1 < len(self.order):
                self.after(20, lambda: self.start_edit(self.order[k + 1], ci))
            elif move == "right":
                if ci + 1 < n:
                    self.after(20, lambda: self.start_edit(iid, ci + 1))
                elif k + 1 < len(self.order):
                    self.after(20, lambda: self.start_edit(self.order[k + 1], 0))


class HsnGrid(ttk.Frame):
    """HSN-wise summary list (GSTR-9 Table 17 outward / Table 18 inward)."""

    def __init__(self, master, app, key, title):
        super().__init__(master)
        self.app, self.key = app, key
        ttk.Label(self, text=title, font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=6, pady=(6, 2))
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=6)
        for t, cmd in (("Add", lambda: self.dialog(None)), ("Edit", self.edit_sel), ("Delete", self.delete_sel),
                       ("Import CSV...", self.import_csv)):
            ttk.Button(bar, text=t, command=cmd).pack(side="left", padx=2, pady=3)
        self.total = ttk.Label(bar, text="")
        self.total.pack(side="right")
        fr = ttk.Frame(self)
        fr.pack(fill="both", expand=True, padx=6, pady=4)
        self.tree = ttk.Treeview(fr, columns=HSN_COLS, show="headings", selectmode="browse")
        sb = ttk.Scrollbar(fr, orient="vertical", command=self.tree.yview)
        sx = ttk.Scrollbar(fr, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sb.set, xscrollcommand=sx.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        fr.rowconfigure(0, weight=1)
        fr.columnconfigure(0, weight=1)
        for i, c in enumerate(HSN_COLS):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=110 if i != 1 else 220, anchor="w" if i < 3 else "e")
        self.tree.bind("<Double-1>", lambda e: self.edit_sel())
        self.refresh()

    @property
    def data(self):
        return self.app.hsn[self.key]

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.data):
            self.tree.insert("", "end", iid=str(i),
                             values=tuple(r[:3]) + tuple(fmt_inr(x) for x in r[3:]))
        t = [sum(r[j] for r in self.data) for j in (4, 6, 7, 8, 9)]
        self.total.config(text="Rows: %d | Taxable %s | CGST %s | SGST %s | IGST %s | Cess %s" %
                          ((len(self.data),) + tuple(fmt_inr(x) for x in t)))

    def edit_sel(self):
        s = self.tree.selection()
        if s:
            self.dialog(int(s[0]))

    def delete_sel(self):
        s = self.tree.selection()
        if s:
            del self.data[int(s[0])]
            self.app.set_dirty()
            self.app.refresh_all()

    def import_csv(self):
        p = filedialog.askopenfilename(filetypes=[("CSV", "*.csv"), ("All", "*.*")])
        if not p:
            return
        n = 0
        # column positions: by header names when the file has a header row, else the fixed order of HSN_COLS
        order = list(range(3, 10))     # quantity, taxable, rate, central, state, integrated, cess
        with open(p, newline="", encoding="utf-8-sig") as f:
            for row in csv.reader(f):
                low = [c.strip().lower() for c in row]
                if "hsn" in (low[0] if low else "") or any("taxable" in c for c in low):
                    def find(*pats, default):
                        return next((i for i, c in enumerate(low) if any(re.search(x, c) for x in pats)), default)
                    order = [find(r"quantity|qty", default=3), find(r"taxable", default=4), find(r"rate", default=5),
                             find(r"central|cgst", default=6), find(r"state|sgst|utgst", default=7),
                             find(r"integrated|igst", default=8), find(r"cess", default=9)]
                    continue
                if len(row) < 10:
                    continue
                try:
                    vals = [parse_num(row[i]) for i in order]
                except (ValueError, IndexError):
                    continue
                self.data.append([row[0].strip(), row[1].strip(), row[2].strip()] + vals)
                n += 1
        self.app.set_dirty()
        self.app.refresh_all()
        messagebox.showinfo(APP_NAME, "%d HSN rows imported.\nColumn order: %s" % (n, ", ".join(HSN_COLS)))

    def dialog(self, idx):
        row = list(self.data[idx]) if idx is not None else ["", "", "", 0, 0, 0, 0, 0, 0, 0]
        dlg = tk.Toplevel(self)
        dlg.title("HSN row")
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        ents = []
        for i, name in enumerate(HSN_COLS):
            ttk.Label(dlg, text=name).grid(row=i, column=0, sticky="w", padx=8, pady=3)
            e = ttk.Entry(dlg, width=40)
            e.grid(row=i, column=1, padx=8, pady=3)
            e.insert(0, str(row[i]) if i < 3 else ("" if not row[i] else "%.2f" % row[i]))
            ents.append(e)

        def ok():
            try:
                new = [e.get().strip() for e in ents[:3]] + [parse_num(e.get()) for e in ents[3:]]
            except ValueError:
                messagebox.showwarning(APP_NAME, "Enter valid numbers.", parent=dlg)
                return
            if not new[0]:
                messagebox.showwarning(APP_NAME, "HSN code is required.", parent=dlg)
                return
            if idx is None:
                self.data.append(new)
            else:
                self.data[idx] = new
            self.app.set_dirty()
            self.app.refresh_all()
            dlg.destroy()
        ttk.Button(dlg, text="Save", command=ok).grid(row=len(HSN_COLS), column=1, sticky="e", padx=8, pady=8)
        ents[0].focus_set()


# ----------------------------------------------------------------------------
# PDF import dialog
# ----------------------------------------------------------------------------
class ImportDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Import data from summary PDFs")
        self.geometry("1100x720")
        self.transient(app)
        self.files = []          # dicts: path,name,type,fy,period,lines,items
        self.manual = []         # proposals added from the manual mapper
        self.props = []          # [use, ref, vals, src]
        top = ttk.LabelFrame(self, text="1. Add PDF files downloaded from the GST portal "
                                        "(GSTR-1 / GSTR-3B monthly or annual summary / GSTR-2B or 2A summary / "
                                        "GSTR-9 auto-drafted summary)", padding=6)
        top.pack(fill="x", padx=8, pady=6)
        bar = ttk.Frame(top)
        bar.pack(fill="x")
        ttk.Button(bar, text="Add PDF files...", command=self.add_files).pack(side="left", padx=2)
        ttk.Button(bar, text="Remove selected", command=self.remove_file).pack(side="left", padx=2)
        ttk.Label(bar, text="  Document type:").pack(side="left")
        self.tvar = tk.StringVar()
        cb = ttk.Combobox(bar, textvariable=self.tvar, state="readonly", width=22,
                          values=[DOC_LABEL[k] for k in ("3B", "1", "2B", "2A", "9", "OTHER")])
        cb.pack(side="left", padx=4)
        ttk.Button(bar, text="Set type & re-scan", command=self.set_type).pack(side="left", padx=2)
        self.ftree = ttk.Treeview(top, columns=("name", "type", "fy", "period", "n"), show="headings", height=5,
                                  selectmode="browse")
        for c, t, w in (("name", "File", 420), ("type", "Detected type", 160), ("fy", "FY", 80),
                        ("period", "Period", 100), ("n", "Items found", 90)):
            self.ftree.heading(c, text=t)
            self.ftree.column(c, width=w)
        self.ftree.pack(fill="x", pady=4)
        self.ftree.bind("<<TreeviewSelect>>", self.show_lines)
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=4)
        # review tab
        rv = ttk.Frame(self.nb)
        self.nb.add(rv, text="2. Review extracted data")
        rb = ttk.Frame(rv)
        rb.pack(fill="x", pady=3)
        ttk.Label(rb, text="Double-click a row to include / exclude it.").pack(side="left", padx=4)
        ttk.Button(rb, text="Select all", command=lambda: self.mark(True)).pack(side="right", padx=2)
        ttk.Button(rb, text="Select none", command=lambda: self.mark(False)).pack(side="right", padx=2)
        self.ptree = ttk.Treeview(rv, columns=("use", "ref", "desc", "vals", "src"), show="headings")
        for c, t, w in (("use", "Use", 45), ("ref", "Ref", 55), ("desc", "Particulars", 330),
                        ("vals", "Values (in the column order of the target table)", 380), ("src", "Source", 260)):
            self.ptree.heading(c, text=t)
            self.ptree.column(c, width=w, anchor="w")
        self.ptree.pack(fill="both", expand=True)
        self.ptree.bind("<Double-1>", self.toggle)
        # manual tab
        mn = ttk.Frame(self.nb)
        self.nb.add(mn, text="Manual mapper (any PDF layout)")
        ttk.Label(mn, text="Pick a line from the selected PDF, choose the target row, and add. "
                           "Use this when the automatic scan misses a figure or the layout differs.",
                  wraplength=1000).pack(anchor="w", padx=4, pady=3)
        mp = ttk.Frame(mn)
        mp.pack(fill="both", expand=True)
        self.lb = tk.Listbox(mp, font=("Consolas", 9), exportselection=False)
        sb = ttk.Scrollbar(mp, orient="vertical", command=self.lb.yview)
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.lb.bind("<<ListboxSelect>>", self.pick_line)
        mf = ttk.Frame(mn)
        mf.pack(fill="x", pady=4)
        self.amt_lbl = ttk.Label(mf, text="Numbers: -")
        self.amt_lbl.grid(row=0, column=0, columnspan=4, sticky="w", padx=4)
        ttk.Label(mf, text="Target row:").grid(row=1, column=0, sticky="w", padx=4)
        self.target = tk.StringVar()
        self.refs = ["%s  %s" % (r, ROWINFO[r][1]["label"][:70]) for r in ROWINFO
                     if ROWINFO[r][1]["type"] == "inp" and ROWINFO[r][0]["id"] not in ("MON",)]
        ttk.Combobox(mf, textvariable=self.target, values=self.refs, width=90, state="readonly").grid(
            row=1, column=1, columnspan=3, sticky="w", padx=4)
        ttk.Label(mf, text="Start at column no. (1 = first):").grid(row=2, column=0, sticky="w", padx=4, pady=3)
        self.off = tk.IntVar(value=1)
        ttk.Spinbox(mf, from_=1, to=10, textvariable=self.off, width=5).grid(row=2, column=1, sticky="w")
        ttk.Button(mf, text="Add mapping", command=self.add_manual).grid(row=2, column=2, padx=8)
        # bottom
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=8, pady=6)
        self.mode = tk.StringVar(value="overwrite")
        ttk.Radiobutton(bt, text="Overwrite existing values", variable=self.mode, value="overwrite").pack(side="left")
        ttk.Radiobutton(bt, text="Add to existing values", variable=self.mode, value="add").pack(side="left", padx=8)
        ttk.Button(bt, text="3. Apply to return", command=self.apply).pack(side="right", padx=4)
        ttk.Button(bt, text="Close", command=self.destroy).pack(side="right")
        self.cur_amts = []
        self.lbmap = []
        self.warned = set()

    # --- files
    def add_files(self):
        paths = filedialog.askopenfilenames(parent=self, title="Select summary PDFs",
                                            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")])
        for p in paths:
            if any(f["path"] == p for f in self.files):
                continue
            try:
                lines = pdf_lines(p)
            except Exception as e:
                messagebox.showerror(APP_NAME, "%s\n\n%s" % (os.path.basename(p), e), parent=self)
                continue
            t, fy, per = detect_doc(lines)
            fe = {"path": p, "name": os.path.basename(p), "type": t, "fy": fy, "period": per, "lines": lines,
                  "items": scan_lines(lines, t)}
            self.files.append(fe)
            if fy and app_fy_mismatch(self.app, fy):
                messagebox.showwarning(APP_NAME, "%s looks like FY %s but the profile FY is %s." %
                                       (fe["name"], fy, self.app.pv["fy"].get()), parent=self)
        self.rebuild()

    def remove_file(self):
        s = self.ftree.selection()
        if s:
            del self.files[int(s[0])]
            self.rebuild()

    def set_type(self):
        s = self.ftree.selection()
        if not s:
            return
        inv = {v: k for k, v in DOC_LABEL.items()}
        fe = self.files[int(s[0])]
        fe["type"] = inv.get(self.tvar.get(), fe["type"])
        fe["items"] = scan_lines(fe["lines"], fe["type"])
        self.rebuild()

    def rebuild(self):
        self.ftree.delete(*self.ftree.get_children())
        facts, seen_period = {}, {}
        for i, fe in enumerate(self.files):
            self.ftree.insert("", "end", iid=str(i), values=(fe["name"], DOC_LABEL[fe["type"]], fe["fy"],
                                                            fe["period"], len(fe["items"])))
            key = (fe["type"], fe["period"])
            if fe["period"] and key in seen_period and fe["path"] not in self.warned:
                self.warned.add(fe["path"])
                messagebox.showwarning(APP_NAME, "Possible duplicate: %s and %s are both %s for %s." %
                                       (seen_period[key], fe["name"], DOC_LABEL[fe["type"]], fe["period"]),
                                       parent=self)
            seen_period[key] = fe["name"]
            for k, v in fe["items"]:
                facts[k] = [a + b for a, b in zip(facts[k], v)] if k in facts else list(v)
        self.props = [[True, r, v, s] for r, v, s in compose(facts)] + [[True] + m for m in self.manual]
        self.draw_props()

    def draw_props(self):
        self.ptree.delete(*self.ptree.get_children())
        for i, (use, ref, vals, src) in enumerate(self.props):
            lab = ROWINFO[ref][1]["label"][:60] if ref in ROWINFO else "?"
            self.ptree.insert("", "end", iid=str(i), values=(
                "Yes" if use else "No", ref, lab, "  |  ".join("-" if v is None else fmt_inr(v) for v in vals), src))

    def toggle(self, e):
        iid = self.ptree.identify_row(e.y)
        if iid:
            self.props[int(iid)][0] = not self.props[int(iid)][0]
            self.draw_props()

    def mark(self, v):
        for p in self.props:
            p[0] = v
        self.draw_props()

    # --- manual
    def show_lines(self, _e=None):
        s = self.ftree.selection()
        self.lb.delete(0, "end")
        self.lbmap = []
        if not s:
            return
        fe = self.files[int(s[0])]
        self.tvar.set(DOC_LABEL[fe["type"]])
        for i, l in enumerate(fe["lines"]):
            if amounts(l):
                self.lb.insert("end", "%4d  %s" % (i + 1, l.strip()[:170]))
                self.lbmap.append(i)

    def pick_line(self, _e=None):
        s, f = self.lb.curselection(), self.ftree.selection()
        if s and f:
            self.cur_amts = amounts(self.files[int(f[0])]["lines"][self.lbmap[s[0]]])
            self.amt_lbl.config(text="Numbers: " + "  |  ".join(fmt_inr(a) for a in self.cur_amts))

    def add_manual(self):
        if not self.cur_amts or not self.target.get():
            messagebox.showinfo(APP_NAME, "Select a PDF line and a target row first.", parent=self)
            return
        ref = self.target.get().split()[0]
        n = len(ROWINFO[ref][0]["cols"])
        off = max(0, self.off.get() - 1)
        vals = ([None] * off + list(self.cur_amts))[:n]
        vals += [None] * (n - len(vals))
        self.manual.append([ref, vals, "Manual mapping"])
        self.rebuild()
        self.nb.select(0)

    def apply(self):
        use = [p for p in self.props if p[0]]
        if not use:
            messagebox.showinfo(APP_NAME, "Nothing selected to apply.", parent=self)
            return
        if not messagebox.askyesno(APP_NAME, "Apply %d rows to the return (%s)?" % (
                len(use), "overwrite" if self.mode.get() == "overwrite" else "add"), parent=self):
            return
        self.app.apply_proposals([(p[1], p[2]) for p in use], self.mode.get() == "add",
                                 [f["name"] for f in self.files])
        messagebox.showinfo(APP_NAME, "Data applied. Review each table in GSTR-9, then run Validate.", parent=self)
        self.destroy()


def app_fy_mismatch(app, fy):
    cur = app.pv["fy"].get()
    return bool(cur) and fy != cur


# ----------------------------------------------------------------------------
# Excel / CSV data: column mapper, review dialog and the "Invoice Data & 8A" tab
# ----------------------------------------------------------------------------
class MapperDialog(tk.Toplevel):
    """Shows the detected header row and column mapping for each sheet; the user can correct anything."""

    def __init__(self, app, path, kind, cfgs):
        super().__init__(app)
        self.title("Map columns - %s" % os.path.basename(path))
        self.geometry("1180x740")
        self.transient(app)
        self.cfgs, self.result, self.cur = cfgs, None, None
        self.kind = tk.StringVar(value=KIND_LABEL[kind])
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="File: %s      Data type:" % os.path.basename(path)).pack(side="left")
        ttk.Combobox(top, textvariable=self.kind, state="readonly", width=38,
                     values=list(KIND_LABEL.values())).pack(side="left", padx=4)
        ttk.Label(self, foreground="#555", wraplength=1100,
                  text="Columns are detected automatically from the header row of each sheet. Check the mapping, "
                       "correct the header row or any column, and untick sheets to skip (double-click a sheet to "
                       "include / skip it).").pack(anchor="w", padx=8)
        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, padx=8, pady=4)
        self.st = ttk.Treeview(mid, columns=("use", "sheet", "hdr", "rows", "maps"), show="headings", height=14,
                               selectmode="browse")
        for c, t, w in (("use", "Use", 40), ("sheet", "Sheet", 150), ("hdr", "Header row", 75),
                        ("rows", "Rows", 55), ("maps", "Fields", 50)):
            self.st.heading(c, text=t)
            self.st.column(c, width=w, anchor="w")
        self.st.pack(side="left", fill="y")
        self.st.bind("<<TreeviewSelect>>", self.on_select)
        self.st.bind("<Double-1>", lambda e: self.toggle_use())
        right = ttk.Frame(mid)
        right.pack(side="left", fill="both", expand=True, padx=8)
        hf = ttk.Frame(right)
        hf.pack(fill="x")
        ttk.Label(hf, text="Header row no.:").pack(side="left")
        self.hv = tk.IntVar(value=1)
        sp = ttk.Spinbox(hf, from_=1, to=300, textvariable=self.hv, width=6, command=self.hdr_changed)
        sp.pack(side="left", padx=4)
        sp.bind("<Return>", lambda e: self.hdr_changed())
        sp.bind("<FocusOut>", lambda e: self.hdr_changed())
        ttk.Button(hf, text="Include / skip this sheet", command=self.toggle_use).pack(side="left", padx=8)
        grid = ttk.LabelFrame(right, text="Field  ->  column in your file", padding=6)
        grid.pack(fill="x", pady=6)
        self.fv, self.cb = {}, {}
        for i, (f, lab) in enumerate(FIELD_LABELS.items()):
            r, c = divmod(i, 2)
            ttk.Label(grid, text=lab).grid(row=r, column=c * 2, sticky="w", padx=4, pady=2)
            v = tk.StringVar()
            cb = ttk.Combobox(grid, textvariable=v, state="readonly", width=34)
            cb.grid(row=r, column=c * 2 + 1, padx=4, pady=2)
            cb.bind("<<ComboboxSelected>>", lambda e, f=f: self.field_changed(f))
            self.fv[f], self.cb[f] = v, cb
        self.prev = tk.Text(right, height=9, wrap="none", font=("Consolas", 9))
        self.prev.pack(fill="both", expand=True)
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=8, pady=6)
        ttk.Button(bt, text="Import selected sheets", command=self.ok).pack(side="right", padx=4)
        ttk.Button(bt, text="Cancel", command=self.destroy).pack(side="right")
        for i in range(len(cfgs)):
            self.st.insert("", "end", iid=str(i), values=self.sheet_row(i))
        if cfgs:
            self.st.selection_set("0")
        self.wait_visibility()
        self.grab_set()

    def sheet_row(self, i):
        c = self.cfgs[i]
        return ("Yes" if c["use"] else "No", c["name"], c["hdr"] + 1, max(0, len(c["rows"]) - c["hdr"] - 1),
                len(c["map"]))

    def refresh_tree(self):
        for i in range(len(self.cfgs)):
            self.st.item(str(i), values=self.sheet_row(i))

    def on_select(self, _e=None):
        s = self.st.selection()
        if not s:
            return
        self.cur = int(s[0])
        self.populate()

    def populate(self):
        c = self.cfgs[self.cur]
        self.hv.set(c["hdr"] + 1)
        opts = ["(none)"] + ["%s: %s" % (colname(j), (h or "-")[:40]) for j, h in enumerate(c["headers"])]
        for f, cb in self.cb.items():
            cb["values"] = opts
            j = c["map"].get(f)
            self.fv[f].set(opts[j + 1] if j is not None and j + 1 < len(opts) else "(none)")
        self.prev.delete("1.0", "end")
        for row in c["rows"][c["hdr"]:c["hdr"] + 10]:
            self.prev.insert("end", " | ".join(cell_text(x)[:16] for x in row[:14]) + "\n")

    def field_changed(self, f):
        c = self.cfgs[self.cur]
        k = self.cb[f].current()
        if k <= 0:
            c["map"].pop(f, None)
        else:
            for other, j in list(c["map"].items()):
                if j == k - 1 and other != f:
                    c["map"].pop(other)
                    self.fv[other].set("(none)")
            c["map"][f] = k - 1
        self.refresh_tree()

    def hdr_changed(self):
        if self.cur is None:
            return
        c = self.cfgs[self.cur]
        try:
            h = max(0, min(len(c["rows"]) - 1, int(self.hv.get()) - 1))
        except (tk.TclError, ValueError):
            return
        if h != c["hdr"]:
            c["hdr"] = h
            c["headers"] = combined_headers(c["rows"], h)
            c["map"] = assign_map(c["headers"])
            self.populate()
            self.refresh_tree()

    def toggle_use(self):
        if self.cur is not None:
            self.cfgs[self.cur]["use"] = not self.cfgs[self.cur]["use"]
            self.refresh_tree()

    def ok(self):
        used = [c for c in self.cfgs if c["use"]]
        if not used:
            messagebox.showinfo(APP_NAME, "Select at least one sheet to import.", parent=self)
            return
        for c in used:
            if not any(f in c["map"] for f in ("taxable", "igst", "cgst", "sgst", "tax_total", "inv_value")):
                messagebox.showwarning(APP_NAME, "Sheet '%s' has no amount column mapped (taxable value / tax / "
                                                 "invoice value). Map one or skip the sheet." % c["name"], parent=self)
                return
        inv = {v: k for k, v in KIND_LABEL.items()}
        self.result = {"kind": inv[self.kind.get()], "cfgs": used}
        self.destroy()


class ReviewDialog(tk.Toplevel):
    """Review [use, ref, values, source] proposals before they are applied to the return."""

    def __init__(self, app, props, heading):
        super().__init__(app)
        self.app, self.props = app, props
        self.title(heading)
        self.geometry("1100x640")
        self.transient(app)
        ttk.Label(self, text=heading + " - double-click a row to include / exclude it.").pack(anchor="w", padx=8,
                                                                                               pady=6)
        self.tree = ttk.Treeview(self, columns=("use", "ref", "desc", "vals", "src"), show="headings")
        for c, t, w in (("use", "Use", 45), ("ref", "Ref", 55), ("desc", "Particulars", 320),
                        ("vals", "Values (column order of the target table)", 400), ("src", "Source", 280)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=8)
        self.tree.bind("<Double-1>", self.toggle)
        bt = ttk.Frame(self)
        bt.pack(fill="x", padx=8, pady=6)
        self.mode = tk.StringVar(value="overwrite")
        ttk.Radiobutton(bt, text="Overwrite existing values", variable=self.mode, value="overwrite").pack(side="left")
        ttk.Radiobutton(bt, text="Add to existing values", variable=self.mode, value="add").pack(side="left", padx=8)
        ttk.Button(bt, text="Apply to return", command=self.apply).pack(side="right", padx=4)
        ttk.Button(bt, text="Close", command=self.destroy).pack(side="right")
        self.draw()

    def draw(self):
        self.tree.delete(*self.tree.get_children())
        for i, (use, ref, vals, src) in enumerate(self.props):
            lab = ROWINFO[ref][1]["label"][:56] if ref in ROWINFO else "?"
            self.tree.insert("", "end", iid=str(i), values=(
                "Yes" if use else "No", ref, lab, "  |  ".join("-" if v is None else fmt_inr(v) for v in vals), src))

    def toggle(self, e):
        iid = self.tree.identify_row(e.y)
        if iid:
            self.props[int(iid)][0] = not self.props[int(iid)][0]
            self.draw()

    def apply(self):
        use = [p for p in self.props if p[0]]
        if not use:
            messagebox.showinfo(APP_NAME, "Nothing selected.", parent=self)
            return
        if not messagebox.askyesno(APP_NAME, "Apply %d rows to the return (%s)?" % (
                len(use), "overwrite" if self.mode.get() == "overwrite" else "add"), parent=self):
            return
        self.app.apply_proposals([(p[1], p[2]) for p in use], self.mode.get() == "add", [])
        self.app.excel_applied = True
        self.app.flow.draw()
        messagebox.showinfo(APP_NAME, "Applied. Review GSTR-9 tables, split combined rows where needed, then run "
                                      "Checks.", parent=self)
        self.destroy()


class InvoiceTab(ttk.Frame):
    """Load sales / purchase registers (any Excel layout) and Table 8A / GSTR-2A / 2B from the portal,
    analyse, reconcile and push the figures into GSTR-9."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.o_fy = tk.BooleanVar(value=True)
        self.o_rcm = tk.BooleanVar(value=True)
        self.o_noitc = tk.BooleanVar(value=False)
        b1 = ttk.Frame(self)
        b1.pack(fill="x", padx=6, pady=(8, 2))
        for t, k in (("Load SALES register...", "sales"), ("Load PURCHASE register...", "purchase"),
                     ("Load Table 8A / GSTR-2A / 2B (portal)...", "portal")):
            ttk.Button(b1, text=t, command=lambda k=k: self.load(k)).pack(side="left", padx=3)
        ttk.Button(b1, text="Remove selected", command=self.remove).pack(side="left", padx=12)
        ttk.Button(b1, text="Clear all", command=self.clear).pack(side="left")
        b2 = ttk.Frame(self)
        b2.pack(fill="x", padx=6, pady=2)
        ttk.Checkbutton(b2, text="Ignore rows dated outside the FY", variable=self.o_fy).pack(side="left", padx=3)
        ttk.Checkbutton(b2, text="Leave reverse-charge rows out of 8A", variable=self.o_rcm).pack(side="left", padx=8)
        ttk.Checkbutton(b2, text="Leave 'ITC not available' rows out of 8A", variable=self.o_noitc).pack(
            side="left", padx=8)
        b3 = ttk.Frame(self)
        b3.pack(fill="x", padx=6, pady=4)
        ttk.Button(b3, text="Analyse & reconcile", command=self.analyse).pack(side="left", padx=3)
        ttk.Button(b3, text="Apply to GSTR-9...", command=self.apply).pack(side="left", padx=3)
        ttk.Button(b3, text="Export analysis to Excel...", command=self.export).pack(side="left", padx=3)
        ttk.Label(b3, foreground="#555", text="   Datasets are not stored in the project file - reload them "
                                              "when you reopen it.").pack(side="left")
        self.dt = ttk.Treeview(self, columns=("name", "kind", "rows", "taxable", "tax", "issues"), show="headings",
                               height=4, selectmode="browse")
        for c, t, w, a in (("name", "File", 380, "w"), ("kind", "Data type", 230, "w"), ("rows", "Rows", 70, "e"),
                           ("taxable", "Taxable value", 140, "e"), ("tax", "Total tax", 130, "e"),
                           ("issues", "Issues", 70, "e")):
            self.dt.heading(c, text=t)
            self.dt.column(c, width=w, anchor=a)
        self.dt.pack(fill="x", padx=6, pady=4)
        self.nb = ttk.Notebook(self, style="Sub.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=6, pady=4)
        self.sum_t = self._tree(("item", "n", "tv", "cg", "sg", "ig", "ce", "note"),
                                (("item", "GSTR-9 row / item", 520, "w"), ("n", "Rows", 60, "e"),
                                 ("tv", "Taxable", 120, "e"), ("cg", "Central", 110, "e"),
                                 ("sg", "State/UT", 110, "e"), ("ig", "Integrated", 110, "e"),
                                 ("ce", "Cess", 90, "e"), ("note", "Note", 260, "w")), "Summary")
        self.sum_t.tag_configure("grp", background=SAFFRON_LT, font=("Segoe UI", 10, "bold"))
        self.iss_t = self._tree(("sev", "ds", "sheet", "row", "inv", "msg"),
                                (("sev", "Level", 60, "w"), ("ds", "File", 200, "w"), ("sheet", "Sheet", 110, "w"),
                                 ("row", "Row", 55, "e"), ("inv", "Invoice", 130, "w"), ("msg", "Issue", 600, "w")),
                                "Data issues")
        self.iss_t.tag_configure("WARN", background="#fff3cd")
        rf = ttk.Frame(self.nb)
        self.nb.add(rf, text="Books vs 8A reconciliation")
        fb = ttk.Frame(rf)
        fb.pack(fill="x", pady=3)
        ttk.Label(fb, text="Show:").pack(side="left", padx=4)
        self.rf = tk.StringVar(value="All")
        cb = ttk.Combobox(fb, textvariable=self.rf, state="readonly", width=40, values=["All"] + RECON_STATUS)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.fill_recon())
        self.rec_t = ttk.Treeview(rf, columns=("st", "g", "p", "bi", "pi", "bt", "pt", "bx", "px", "df"),
                                  show="headings")
        for c, t, w, a in (("st", "Status", 230, "w"), ("g", "GSTIN", 130, "w"), ("p", "Party", 170, "w"),
                           ("bi", "Invoice (books)", 110, "w"), ("pi", "Invoice (8A)", 110, "w"),
                           ("bt", "Taxable (books)", 105, "e"), ("pt", "Taxable (8A)", 105, "e"),
                           ("bx", "Tax (books)", 95, "e"), ("px", "Tax (8A)", 95, "e"), ("df", "Difference", 90, "e")):
            self.rec_t.heading(c, text=t)
            self.rec_t.column(c, width=w, anchor=a)
        self.rec_t.tag_configure("bad", background="#ffcdd2")
        self.rec_t.tag_configure("mid", background="#fff3cd")
        self.rec_t.tag_configure("ok", background="#e8f5e9")
        self.rec_t.pack(fill="both", expand=True)
        self.inv_t = self._tree(("ds", "dt", "gstin", "party", "no", "kind", "tv", "cg", "sg", "ig", "ce", "tgt"),
                                (("ds", "File", 130, "w"), ("dt", "Date", 80, "w"), ("gstin", "GSTIN", 130, "w"),
                                 ("party", "Party", 160, "w"), ("no", "Invoice no.", 100, "w"),
                                 ("kind", "Kind", 45, "w"), ("tv", "Taxable", 100, "e"), ("cg", "Central", 85, "e"),
                                 ("sg", "State/UT", 85, "e"), ("ig", "Integrated", 85, "e"), ("ce", "Cess", 70, "e"),
                                 ("tgt", "GSTR-9 row", 70, "w")), "Invoices (first 3,000)")
        self.res = None

    def _tree(self, cols, spec, title):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=title)
        t = ttk.Treeview(f, columns=cols, show="headings")
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        for c, tt, w, a in spec:
            t.heading(c, text=tt)
            t.column(c, width=w, anchor=a)
        t.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        return t

    # ---- loading
    def load(self, kind):
        paths = filedialog.askopenfilenames(
            title="Select " + KIND_LABEL[kind], filetypes=[("Excel / CSV", "*.xlsx *.xlsm *.xls *.csv *.tsv *.txt"),
                                                           ("All files", "*.*")])
        own = self.app.own_state()
        for p in paths:
            try:
                wb = read_workbook(p)
            except Exception as e:
                messagebox.showerror(APP_NAME, "%s\n\n%s" % (os.path.basename(p), e))
                continue
            cfgs = [make_cfg(n, rows, kind) for n, rows in wb.items()
                    if any(any(cell_text(c) for c in r) for r in rows[:300])]
            if not cfgs:
                messagebox.showinfo(APP_NAME, "%s has no data." % os.path.basename(p))
                continue
            dlg = MapperDialog(self.app, p, kind, cfgs)
            self.wait_window(dlg)
            if not dlg.result:
                continue
            recs = []
            for cfg in dlg.result["cfgs"]:
                part = extract_records(cfg, dlg.result["kind"], os.path.basename(p), own, self.app.fy_range())
                mark_duplicates(part)
                recs += part
            self.app.datasets.append({"name": os.path.basename(p), "kind": dlg.result["kind"], "records": recs,
                                      "path": p})
            if not recs:
                messagebox.showwarning(APP_NAME, "No invoice rows were read from %s. Check the header row and "
                                                 "column mapping." % os.path.basename(p))
        self.refresh_ds()

    def refresh_ds(self):
        self.dt.delete(*self.dt.get_children())
        for i, d in enumerate(self.app.datasets):
            tv = sum(r["taxable"] for r in d["records"])
            tx = sum(rtax(r) for r in d["records"])
            iss = sum(1 for r in d["records"] for s, _m in r["issues"] if s == "WARN")
            self.dt.insert("", "end", iid=str(i), values=(d["name"], KIND_LABEL[d["kind"]], len(d["records"]),
                                                          fmt_inr(tv), fmt_inr(tx), iss))
        self.app.set_dirty(self.app.dirty)
        self.app.flow.draw()

    def remove(self):
        s = self.dt.selection()
        if s:
            del self.app.datasets[int(s[0])]
            self.refresh_ds()

    def clear(self):
        self.app.datasets = []
        self.app.analysis = None
        self.res = None
        self.refresh_ds()
        for t in (self.sum_t, self.iss_t, self.rec_t, self.inv_t):
            t.delete(*t.get_children())

    # ---- analysis
    def analyse(self):
        if not self.app.datasets:
            messagebox.showinfo(APP_NAME, "Load a sales register, purchase register or Table 8A file first.")
            return None
        opts = {"fy_only": self.o_fy.get(), "excl_rcm": self.o_rcm.get(), "excl_noitc": self.o_noitc.get()}
        self.res = analyse_data(self.app.datasets, self.app.own_state(), self.app.fy_range(), opts)
        self.app.analysis = self.res
        self.sum_t.delete(*self.sum_t.get_children())
        for kind, label, n, v, note in summary_rows(self.res):
            if kind == "grp":
                self.sum_t.insert("", "end", values=(label, "", "", "", "", "", "", ""), tags=("grp",))
            else:
                vv = list(v)
                tv = ""
                if len(vv) == 5:
                    tv, vv = fmt_inr(vv[0]), vv[1:]
                self.sum_t.insert("", "end", values=(label, n, tv) + tuple(fmt_inr(x) for x in vv) + (note,))
        self.iss_t.delete(*self.iss_t.get_children())
        for it in self.res["issues"]:
            self.iss_t.insert("", "end", values=it, tags=(it[0],))
        self.fill_recon()
        self.inv_t.delete(*self.inv_t.get_children())
        k = 0
        for d in self.app.datasets:
            for r in d["records"]:
                if k >= 3000:
                    break
                self.inv_t.insert("", "end", values=(
                    d["name"], r["date"].strftime("%d-%m-%Y") if r["date"] else "", r["gstin"], r["party"],
                    r["inv_no"], r["kind"], fmt_inr(r["taxable"]), fmt_inr(r["cgst"]), fmt_inr(r["sgst"]),
                    fmt_inr(r["igst"]), fmt_inr(r["cess"]), r.get("tgt", "") if r.get("used", True) else "(skipped)"))
                k += 1
        self.refresh_ds()
        self.nb.select(0)
        self.app.flow.draw()
        return self.res

    def fill_recon(self):
        self.rec_t.delete(*self.rec_t.get_children())
        if not self.res:
            return
        f = self.rf.get()
        for d in self.res["recon"]:
            if f != "All" and d["status"] != f:
                continue
            tag = "ok" if d["status"] == "Matched" else ("mid" if d["status"].startswith(("Matched", "Probable"))
                                                         else "bad")
            self.rec_t.insert("", "end", tags=(tag,), values=(
                d["status"], d["gstin"], d["party"], d["b_inv"], d["p_inv"], fmt_inr(d["b_tx"]), fmt_inr(d["p_tx"]),
                fmt_inr(d["b_tax"]), fmt_inr(d["p_tax"]), fmt_inr(d["diff"])))

    def apply(self):
        res = self.res or self.analyse()
        if not res:
            return
        props = build_proposals(res)
        if not props:
            messagebox.showinfo(APP_NAME, "Nothing to apply.")
            return
        ReviewDialog(self.app, props, "Apply invoice analysis to GSTR-9")

    def export(self):
        res = self.res or self.analyse()
        if not res:
            return
        if openpyxl is None:
            messagebox.showinfo(APP_NAME, "Excel export needs openpyxl:  pip install openpyxl")
            return
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                         initialfile="Invoice_analysis_%s.xlsx" % self.app.pv["fy"].get())
        if p:
            write_xlsx(p, analysis_blocks(res, self.app.datasets))
            messagebox.showinfo(APP_NAME, "Saved: %s" % p)


# ----------------------------------------------------------------------------
# Process flow tab
# ----------------------------------------------------------------------------
FLOW_STEPS = [
    ("Set up profile", "GSTIN, name, FY", "profile",
     "Enter the GSTIN, legal name and financial year on the Profile tab. The GSTIN check-digit is verified and the "
     "state / PAN are derived. The due date and late-fee calculator are also on that tab."),
    ("Collect data", "Portal PDFs + books", "info",
     "From the GST portal download: GSTR-1 / GSTR-3B summary PDFs (monthly or annual), the GSTR-9 auto-drafted "
     "summary, and Table 8A (GSTR-9 page > Download Table 8A, Excel / CSV; GSTR-2A / 2B Excel also works). From your "
     "accounts software export the sales register and the purchase register to Excel / CSV (any layout)."),
    ("Import PDFs", "Auto-extract + map", "import",
     "Import > Import from PDF summaries. Files are identified by type, figures are extracted and mapped to GSTR-9 "
     "rows (3B 3.1 -> Tables 4/5, 3B Table 4 -> Tables 6/7, 3B 6.1 -> Table 9, GSTR-2B -> 8A, GSTR-1 -> 4A/4B, "
     "GSTR-9 draft -> Tables 4/5). Review, untick anything doubtful, use the Manual mapper for other layouts, Apply."),
    ("Invoices & 8A", "Excel analysis + recon", "excel",
     "Invoice Data & 8A tab: load the sales register, purchase register and the portal Table 8A file. Columns are "
     "detected automatically and can be corrected. Analyse & reconcile classifies every invoice into GSTR-9 rows "
     "(B2B / B2C / exports / SEZ / exempt / credit notes / ITC heads / RCM / imports), flags data errors and "
     "matches books purchases to 8A invoice by invoice. Then Apply to GSTR-9."),
    ("Review GSTR-9", "Parts II to VI + HSN", "g9",
     "Go through Part II (Tables 4-5), Part III (Tables 6-8), Part IV (Table 9) and Part V (Tables 10-16, 19). "
     "Split the combined figures that registers and PDFs cannot separate (exempt / nil, rule-wise reversals, "
     "inputs / capital goods). Add HSN-wise summaries (Tables 17/18)."),
    ("Validate", "Checks & late fee", "checks",
     "Run the Checks tab: GSTIN, 6A vs 6I, 8A vs 8B, books-vs-8A ITC at risk, net ITC vs ITC used in Table 9, tax "
     "liability vs Table 9, negative figures, late fee and missing reasons. Fix all ERRORs before filing."),
    ("GSTR-9C", "Audited accounts + recon", "c9",
     "Upload the audited accounts on the Audited Accounts tab (or enter turnover and ITC per the accounts by hand: "
     "Tables 5, 7, 9, 12, 14). GSTR-9 figures flow in automatically; the un-reconciled differences are computed. Record reasons on the Notes tab and any "
     "additional liability (Tables 11 and 16)."),
    ("Export & file", "Excel / HTML / save", "export",
     "Export to Excel (includes the invoice analysis and reconciliation) or an HTML report (print to PDF), save the "
     "project file, then key the figures into the GST portal (or the offline utility) and file with DSC / EVC. "
     "GSTR-9C is filed after GSTR-9."),
]


class FlowFrame(ttk.Frame):
    COL = {"done": ("#E3F4E1", GREEN, "DONE"), "part": ("#FFEBCC", SAFFRON_DK, "IN PROGRESS"),
           "todo": ("#F6F1EA", "#9A8F82", "PENDING"), "info": ("#E6EBF5", NAVY, "MANUAL STEP")}

    def __init__(self, master, app):
        super().__init__(master)
        self.app, self.sel, self.rects = app, 0, []
        ttk.Label(self, text="Process flow - GSTR-9 and GSTR-9C preparation", font=("Segoe UI", 14, "bold"), foreground=SAFFRON_DK).pack(
            anchor="w", padx=10, pady=(8, 0))
        ttk.Label(self, text="Click a step to see what to do; colours update as you work. Double-click a step "
                             "to jump to it.", foreground="#555").pack(anchor="w", padx=10)
        self.cv = tk.Canvas(self, height=330, bg="#FFFDF9", highlightthickness=1, highlightbackground=BORDER)
        self.cv.pack(fill="x", padx=10, pady=8)
        self.cv.bind("<Configure>", lambda e: self.draw())
        self.cv.bind("<Button-1>", self.click)
        self.cv.bind("<Double-1>", lambda e: self.go())
        self.title = ttk.Label(self, text="", font=("Segoe UI", 11, "bold"))
        self.title.pack(anchor="w", padx=10)
        self.txt = tk.Text(self, height=6, wrap="word", font=("Segoe UI", 10), bg="#FFFDF9", fg=INK, relief="flat", highlightthickness=1, highlightbackground=BORDER)
        self.txt.pack(fill="x", padx=10, pady=4)
        ttk.Button(self, text="Go to this step", command=self.go).pack(anchor="w", padx=10, pady=4)
        self.show()

    def draw(self):
        c = self.cv
        c.delete("all")
        w = max(c.winfo_width(), 900)
        st = self.app.flow_status()
        gap, per_row, bh = 40, 4, 115
        bw = (w - 40 - gap * (per_row - 1)) / per_row
        self.rects = []
        pos = []
        for i in range(len(FLOW_STEPS)):
            r, k = divmod(i, per_row)
            x1 = 20 + k * (bw + gap)
            y1 = 20 + r * (bh + 55)
            pos.append((x1, y1, x1 + bw, y1 + bh))
        for i, (x1, y1, x2, y2) in enumerate(pos):
            fill, edge, label = self.COL[st[i]]
            c.create_rectangle(x1, y1, x2, y2, fill=fill, outline=edge, width=4 if i == self.sel else 2)
            c.create_oval(x1 + 8, y1 + 8, x1 + 34, y1 + 34, fill=edge, outline=edge)
            c.create_text(x1 + 21, y1 + 21, text=str(i + 1), fill="white", font=("Segoe UI", 11, "bold"))
            c.create_text(x1 + 44, y1 + 21, text=FLOW_STEPS[i][0], anchor="w", font=("Segoe UI", 11, "bold"))
            c.create_text(x1 + 12, y1 + 60, text=FLOW_STEPS[i][1], anchor="w", font=("Segoe UI", 10), fill="#333")
            c.create_text(x1 + 12, y1 + 92, text=label, anchor="w", font=("Segoe UI", 9, "bold"), fill=edge)
            self.rects.append((x1, y1, x2, y2, i))
        for i in range(len(pos) - 1):
            a, b = pos[i], pos[i + 1]
            if a[1] == b[1]:
                c.create_line(a[2], (a[1] + a[3]) / 2, b[0], (b[1] + b[3]) / 2, arrow=tk.LAST, width=2,
                              fill=NAVY)
            else:
                cx1, cx2, ym = (a[0] + a[2]) / 2, (b[0] + b[2]) / 2, a[3] + 27
                c.create_line(cx1, a[3], cx1, ym, cx2, ym, cx2, b[1], arrow=tk.LAST, width=2, fill=NAVY)
        yl = pos[-1][3] + 24
        c.create_text(20, yl, anchor="w", font=("Segoe UI", 9), fill="#555",
                      text="Data path:  portal PDFs + books Excel + Table 8A  ->  Import / Analyse  ->  GSTR-9 tables  ->  "
                           "GSTR-9C (+ audited FS)  ->  Checks  ->  Export")
        c.configure(height=int(yl + 20))

    def click(self, e):
        for x1, y1, x2, y2, i in self.rects:
            if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                self.sel = i
                self.show()
                self.draw()
                return

    def show(self):
        n, sub, _t, desc = FLOW_STEPS[self.sel]
        self.title.config(text="Step %d - %s" % (self.sel + 1, n))
        self.txt.config(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", desc)
        self.txt.config(state="disabled")

    def go(self):
        self.app.goto(FLOW_STEPS[self.sel][2])




# ----------------------------------------------------------------------------
# Audited financial accounts -> GSTR-9C validation
# ----------------------------------------------------------------------------
FS_TOL = 1.0
_FS_ENUM = re.compile(r"^\s*(?:\(?[A-Za-z]{1,2}\)?|[ivxIVX]+|\d+(?:\.\d+)?)[\.\)]\s+")
_FS_NUM = re.compile(r"^\(?-?[\d,]+(?:\.\d+)?\)?$")
C14_HEADS = [("C14A", r"^purchases?\b"), ("C14B", r"freight|carriage"), ("C14C", r"power (and|&) fuel"),
             ("C14D", r"imported goods"), ("C14E", r"^rent|insurance"),
             ("C14F", r"goods lost|stolen|written off|free samples"), ("C14G", r"royalt"), ("C14H", r"employee"),
             ("C14I", r"conveyance"), ("C14J", r"bank charges"), ("C14K", r"entertainment"), ("C14L", r"stationery"),
             ("C14M", r"repair"), ("C14N", r"miscellaneous|^legal"), ("C14O", r"capital goods"),
             ("C14P", r"any other expense 1"), ("C14Q", r"any other expense 2")]
C9_RATE = {"5": ("C9a", "C9b"), "12": ("C9c", "C9d"), "18": ("C9e", "C9f"), "28": ("C9g", "C9h"),
           "3": ("C9i", None), "0.25": ("C9j", None), "0.1": ("C9k", None), "0.10": ("C9k", None)}
FS_NCOLS = {"C5": 1, "C7": 1, "C12": 1, "C14": 4, "C9": 5}


def fs_num(c):
    if isinstance(c, bool) or c is None:
        return None
    if isinstance(c, (int, float)):
        return float(c)
    t = str(c).strip()
    if t and _FS_NUM.match(t):
        return to_num(t)
    return None


def fs_rows(path):
    """Rows of an audited-accounts file: Excel / CSV via read_workbook, PDF via its text lines."""
    if os.path.splitext(path)[1].lower() == ".pdf":
        rows = []
        for ln in pdf_lines(path):
            a = amounts(ln)
            lab = re.sub(r"(\s+\(?-?\d[\d,]*(?:\.\d{1,2})?\)?)+\s*$", "", ln).strip()
            rows.append([lab] + a if a else [lab])
        return OrderedDict([("PDF", rows)])
    return read_workbook(path)


def fs_extract(book):
    """Scan every sheet / line and propose figures for GSTR-9C. Returns (candidates, integrity)."""
    cands, integ = [], {}

    def add(ref, vals, prio, label, src):
        cands.append({"use": False, "ref": ref, "vals": vals, "prio": prio, "label": label, "src": src})
    for sh, rows in book.items():
        hdr = {}
        for ri, row in enumerate(rows, 1):
            cells = list(row)
            texts = [(i, str(c).strip()) for i, c in enumerate(cells) if isinstance(c, str) and c.strip()]
            lab_i = next((i for i, t in texts if re.search(r"[A-Za-z]{3}", t) and fs_num(t) is None), None)
            if lab_i is None:      # rate rows such as "5%" or "18%" have no letters
                lab_i = next((i for i, t in texts if re.match(r"^\d+(?:\.\d+)?\s*%", t)), None)
            nums = [(i, fs_num(c)) for i, c in enumerate(cells) if i != lab_i and fs_num(c) is not None]
            if lab_i is None:
                continue
            raw = str(cells[lab_i]).strip()
            low = raw.lower()
            if not nums:
                roles = {i: ("open" if "opening" in t.lower() else "close") for i, t in texts
                         if "opening" in t.lower() or "closing" in t.lower()}
                hdr = roles
                continue
            if (len(nums) > 1 and nums[0][0] == lab_i + 1 and float(nums[0][1]).is_integer()
                    and 1 <= abs(nums[0][1]) < 100):
                nums = nums[1:]            # note-reference column (a small whole number right after the label)
            labc = _FS_ENUM.sub("", raw).strip().lower()
            src = "%s  row %d" % (sh, ri)
            v = [n for _, n in nums]

            def open_close():
                """(opening, closing) from the first two amounts, using Opening / Closing headings if present."""
                a, b = nums[0], nums[1]
                ra, rb = hdr.get(a[0]), hdr.get(b[0])
                if ra == "open" or rb == "close":
                    return a[1], b[1]
                if ra == "close" or rb == "open":
                    return b[1], a[1]
                return b[1], a[1]          # comparative columns: current year first
            # --- Table 5
            if re.match(r"^(total )?(revenue from operations|turnover)\b", labc) and "other income" not in labc:
                add("C5A", [v[0]], 10 if labc.startswith("total revenue") else 9, raw, src)
            if "unbilled" in labc:
                if len(nums) >= 2:
                    o, c = open_close()
                    add("C5B", [o], 9, raw + " (opening)", src)
                    add("C5H", [c], 9, raw + " (closing)", src)
                elif "opening" in labc:
                    add("C5B", [v[0]], 6, raw, src)
                else:
                    add("C5H", [v[0]], 5, raw, src)
            if "advance" in labc and re.search(r"customer|unadjusted|contract liab", labc):
                if len(nums) >= 2:
                    o, c = open_close()
                    add("C5I", [o], 9, raw + " (opening)", src)
                    add("C5C", [c], 9, raw + " (closing)", src)
                elif "opening" in labc:
                    add("C5I", [v[0]], 6, raw, src)
                else:
                    add("C5C", [v[0]], 5, raw, src)
            if re.search(r"foreign exchange|forex|exchange (fluctuation|difference)", labc):
                add("C5N", [v[0]], 8, raw, src)
            # --- Table 12
            if re.search(r"\bitc\b|input tax credit|input credit", labc):
                if re.search(r"per books", labc) and re.search(r"year|fy", labc) and "earlier" not in labc:
                    add("C12A", [v[0]], 9, raw, src)
                elif "earlier" in labc and re.search(r"year|fy", labc):
                    add("C12B", [abs(v[0])], 9, raw, src)
                elif re.search(r"next (year|fy)|subsequent", labc):
                    add("C12C", [abs(v[0])], 9, raw, src)
            # --- Table 14 (expense heads)
            if "total" not in labc:
                for ref, rx in C14_HEADS:
                    if re.search(rx, labc):
                        if len(v) >= 4:
                            add(ref, v[:4], 9, raw, src)
                        else:
                            add(ref, [v[0], None, None, None], 3, raw, src)
                        break
            # --- Table 9 (rate-wise tax)
            m = re.match(r"^(\d+(?:\.\d+)?)\s*%\s*(\(?rcm\)?)?$", labc)
            if m and len(v) >= 4:
                rt = m.group(1).rstrip("0").rstrip(".") if "." in m.group(1) else m.group(1)
                pair = C9_RATE.get(rt) or C9_RATE.get(m.group(1)) or ("C9l", None)
                ref = (pair[1] if m.group(2) else pair[0]) or "C9l"
                add(ref, [None if m.group(2) else v[0], v[1], v[2], v[3], v[4] if len(v) > 4 else 0.0], 9, raw, src)
            # --- integrity totals
            if re.match(r"^total assets\b", labc):
                integ.setdefault("assets", (v[0], raw, src))
            elif re.match(r"^total (equity and liabilities|liabilities and equity|equity & liabilities)", labc):
                integ.setdefault("liab", (v[0], raw, src))
            elif labc == "total" and len(v) >= 2 and "trial" in sh.lower():
                integ.setdefault("tb", (v[0], v[1], raw, src))
    return cands, integ


def fs_select(cands):
    """Default choice: best (highest priority, first seen) candidate per GSTR-9C line."""
    best = {}
    for c in cands:
        c["use"] = False
        b = best.get(c["ref"])
        if b is None or c["prio"] > b["prio"]:
            best[c["ref"]] = c
    for c in best.values():
        c["use"] = True


def fs_validate(app, cands, integ):
    """Compare the chosen audited-account figures with GSTR-9 / GSTR-9C. Rows: (area, check, books, g9, diff, status, hint)."""
    ch = {c["ref"]: c for c in cands if c["use"]}
    out = []

    def val(ref, c=0):
        cd = ch.get(ref)
        if cd and c < len(cd["vals"]) and cd["vals"][c] is not None:
            return cd["vals"][c]
        return app.get(ref, c)

    def row(area, check, books, g9, hint="", found=True):
        if not found:
            out.append((area, check, None, g9, None, "NOT FOUND", hint or "Not found in the uploaded accounts."))
            return
        d = books - g9
        ok = abs(d) <= FS_TOL
        out.append((area, check, books, g9, d, "OK" if ok else "DIFFERENCE", "" if ok else hint))
    # Table 5
    has5 = "C5A" in ch
    plus = sum(val(r) for r in ("C5A", "C5B", "C5C", "C5D", "C5E", "C5F", "C5M", "C5N", "C5O"))
    minus = sum(val(r) for r in ("C5G", "C5H", "C5I", "C5J", "C5K", "C5L"))
    p = plus - minus
    row("Table 5", "Turnover per accounts after adjustments (5P)  vs  GSTR-9 turnover (5N)", p, app.get("5N", 0),
        "Explain in Notes > Table 6 reasons; tax on the difference goes to Table 11A.", has5)
    row("Table 5", "Unadjusted advances at year end (5C)  vs  GSTR-9 advances taxed (Table 4F)", val("C5C"),
        app.get("4F", 0), "Advances taxed in GSTR-9 should agree to advances shown in the accounts.", "C5C" in ch)
    b7 = val("C7B") + val("C7C") + val("C7D")
    e7 = p - b7
    f7 = app.get("4N", 0) - app.get("4G", 0)
    row("Table 7", "Taxable turnover after adjustments (7E)  vs  GSTR-9 (4N - 4G)", e7, f7,
        "Explain in Notes > Table 8 reasons.", has5 and b7 != 0)
    if has5 and b7 == 0:
        out[-1] = ("Table 7", out[-1][1], None, f7, None, "NOT FOUND",
                   "Enter 7B / 7C / 7D (use 'Fill 7B-7D from GSTR-9') to complete this check.")
    # Table 9
    c9 = [c for c in ch if c.startswith("C9") and len(c) == 3]
    paid = [app.get("C9P", i) for i in range(5)]
    for i, nm in ((1, "Central tax"), (2, "State/UT tax"), (3, "Integrated tax"), (4, "Cess")):
        row("Table 9", "Rate-wise %s per books  vs  paid in GSTR-9 Table 9" % nm,
            sum((ch[r]["vals"][i] or 0.0) for r in c9), paid[i],
            "Explain in Notes > Table 10 reasons.", bool(c9))
    row("Table 9", "Taxable value of non-RCM rates per books  vs  GSTR-9 (4N - 4G)",
        sum((ch[r]["vals"][0] or 0.0) for r in c9 if not r.endswith(("b", "d", "f", "h"))), paid[0],
        "Taxable value by rate should agree to GSTR-9.", bool(c9))
    # Table 12
    d12 = val("C12A") + val("C12B") - val("C12C")
    e12 = sum(app.get("7J", i) for i in range(4))
    row("Table 12", "ITC available per books (12D)  vs  net ITC in GSTR-9 (7J)", d12, e12,
        "Explain in Notes > Table 13 reasons; ITC to be reversed goes to Table 11C.", "C12A" in ch)
    # Table 14
    c14 = [c for c in ch if c.startswith("C14") and ch[c]["vals"][2] is not None]
    r14 = sum(val(r, 2) for r, _ in C14_HEADS)
    row("Table 14", "Eligible ITC on expenses (%d heads read)  vs  net ITC in GSTR-9 (7J)" % len(c14), r14, e12,
        "Explain in Notes > Table 15 reasons.", bool(c14))
    # integrity of the accounts themselves
    if "assets" in integ and "liab" in integ:
        row("Accounts", "Balance sheet: total assets  vs  total equity and liabilities", integ["assets"][0],
            integ["liab"][0], "The balance sheet does not balance - check the upload.")
    else:
        row("Accounts", "Balance sheet: total assets  vs  total equity and liabilities", 0, 0, found=False)
    if "tb" in integ:
        row("Accounts", "Trial balance: total debit  vs  total credit", integ["tb"][0], integ["tb"][1],
            "The trial balance does not balance - check the upload.")
    else:
        row("Accounts", "Trial balance: total debit  vs  total credit", 0, 0, found=False,
            hint="No trial balance total found (optional).")
    return out


class AuditedTab(ttk.Frame):
    """Upload audited financial accounts (Excel / CSV / PDF), pick up the GSTR-9C figures and validate them."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app, self.files, self.cands, self.integ, self.rows = app, [], [], {}, []
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=6, pady=(8, 2))
        ttk.Button(bar, text="Upload audited accounts...", style="Accent.TButton", command=self.upload).pack(
            side="left", padx=3)
        ttk.Button(bar, text="Remove selected", command=self.remove).pack(side="left", padx=3)
        ttk.Button(bar, text="Clear all", command=self.clear).pack(side="left", padx=3)
        ttk.Button(bar, text="Export validation...", command=self.export).pack(side="right", padx=3)
        ttk.Button(bar, text="Fill 7B-7D from GSTR-9", command=self.fill7).pack(side="right", padx=3)
        ttk.Button(bar, text="Apply to GSTR-9C...", style="Accent.TButton", command=self.apply).pack(
            side="right", padx=3)
        ttk.Label(self, text="Upload the audited financial statements (balance sheet, profit and loss, notes, trial "
                             "balance) as Excel, CSV or PDF. Figures are read automatically, compared with GSTR-9 and "
                             "can be applied to GSTR-9C.", foreground=MUTED, wraplength=1100).pack(
            anchor="w", padx=8, pady=(0, 4))
        self.ft = ttk.Treeview(self, columns=("name", "kind", "sheets", "items"), show="headings", height=3)
        for c, t, w, a in (("name", "File", 420, "w"), ("kind", "Type", 80, "w"), ("sheets", "Sheets / pages", 120, "e"),
                           ("items", "GSTR-9C items found", 160, "e")):
            self.ft.heading(c, text=t)
            self.ft.column(c, width=w, anchor=a)
        self.ft.pack(fill="x", padx=6, pady=4)
        self.summary = ttk.Label(self, text="No audited accounts uploaded yet.", font=(FONT, 11, "bold"),
                                 foreground=SAFFRON_DK)
        self.summary.pack(anchor="w", padx=8, pady=(2, 2))
        self.nb = ttk.Notebook(self, style="Sub.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=6, pady=4)
        fv = ttk.Frame(self.nb)
        self.nb.add(fv, text="Validation against GSTR-9")
        self.vt = ttk.Treeview(fv, columns=("area", "check", "books", "g9", "diff", "status", "hint"), show="headings")
        for c, t, w, a in (("area", "Area", 70, "w"), ("check", "Check", 400, "w"), ("books", "Per accounts", 115, "e"),
                           ("g9", "Per GSTR-9", 115, "e"), ("diff", "Difference", 105, "e"),
                           ("status", "Status", 100, "w"), ("hint", "What to do", 260, "w")):
            self.vt.heading(c, text=t)
            self.vt.column(c, width=w, anchor=a, stretch=(c == "hint"))
        self.vt.tag_configure("OK", background="#E3F4E1")
        self.vt.tag_configure("DIFFERENCE", background="#FFE0B2")
        self.vt.tag_configure("NOT FOUND", background="#F1ECE6", foreground="#7A7066")
        self.hint = ttk.Label(fv, text="Select a row to see what to do.", foreground=MUTED, wraplength=1000)
        self.hint.pack(side="bottom", anchor="w", padx=8, pady=6)
        vs = ttk.Scrollbar(fv, orient="vertical", command=self.vt.yview)
        self.vt.configure(yscrollcommand=vs.set)
        self.vt.pack(side="left", fill="both", expand=True)
        vs.pack(side="left", fill="y")
        self.vt.bind("<<TreeviewSelect>>", self.show_hint)
        fe = ttk.Frame(self.nb)
        self.nb.add(fe, text="Figures read from the accounts")
        ttk.Label(fe, text="Double-click a row to include / exclude it. Only one line per GSTR-9C row is used.",
                  foreground=MUTED).pack(anchor="w", padx=6, pady=(4, 0))
        self.et = ttk.Treeview(fe, columns=("use", "label", "src", "vals", "ref"), show="headings")
        for c, t, w, a in (("use", "Use", 45, "center"), ("label", "Line in the accounts", 330, "w"),
                           ("src", "Source", 170, "w"), ("vals", "Amount(s)", 210, "e"), ("ref", "GSTR-9C line", 330, "w")):
            self.et.heading(c, text=t)
            self.et.column(c, width=w, anchor=a, stretch=(c == "ref"))
        self.et.tag_configure("off", foreground="#9A8F82")
        es = ttk.Scrollbar(fe, orient="vertical", command=self.et.yview)
        self.et.configure(yscrollcommand=es.set)
        self.et.pack(side="left", fill="both", expand=True)
        es.pack(side="left", fill="y")
        self.et.bind("<Double-1>", self.toggle)

    # ---- loading
    def upload(self):
        paths = filedialog.askopenfilenames(
            title="Select audited financial accounts",
            filetypes=[("Audited accounts", "*.xlsx *.xlsm *.xls *.csv *.tsv *.txt *.pdf"), ("All files", "*.*")])
        for p in paths:
            try:
                book = fs_rows(p)
                cands, integ = fs_extract(book)
            except Exception as e:
                messagebox.showerror(APP_NAME, "%s\n\n%s" % (os.path.basename(p), e))
                continue
            for c in cands:
                c["file"] = os.path.basename(p)
            self.files.append({"name": os.path.basename(p), "path": p, "sheets": len(book), "n": len(cands),
                               "kind": os.path.splitext(p)[1].lstrip(".").upper()})
            self.cands += cands
            for k, v in integ.items():
                self.integ.setdefault(k, v)
            if not cands:
                messagebox.showwarning(APP_NAME, "No GSTR-9C figures were recognised in %s.\n\nCheck that it contains "
                                                 "the profit and loss (revenue from operations) or the notes." %
                                       os.path.basename(p))
        fs_select(self.cands)
        self.refresh()

    def remove(self):
        sel = self.ft.selection()
        if not sel:
            return
        names = {self.ft.item(i, "values")[0] for i in sel}
        self.files = [f for f in self.files if f["name"] not in names]
        self.cands = [c for c in self.cands if c.get("file") not in names]
        self.integ = {}
        fs_select(self.cands)
        self.refresh()

    def clear(self):
        self.files, self.cands, self.integ = [], [], {}
        self.refresh()

    def toggle(self, _e=None):
        sel = self.et.selection()
        if not sel:
            return
        c = self.cands[int(sel[0])]
        if c["use"]:
            c["use"] = False
        else:
            for o in self.cands:
                if o["ref"] == c["ref"]:
                    o["use"] = False
            c["use"] = True
        self.refresh()

    # ---- display
    def refresh(self):
        self.ft.delete(*self.ft.get_children())
        for f in self.files:
            self.ft.insert("", "end", values=(f["name"], f["kind"], f["sheets"], f["n"]))
        self.et.delete(*self.et.get_children())
        for i, c in sorted(enumerate(self.cands), key=lambda t: (not t[1]["use"], t[0])):
            lab = ROWINFO[c["ref"]][1]["label"][:70] if c["ref"] in ROWINFO else c["ref"]
            vals = "  |  ".join(fmt_inr(v) for v in c["vals"] if v is not None)
            self.et.insert("", "end", iid=str(i), tags=("" if c["use"] else "off",),
                           values=("Yes" if c["use"] else "-", c["label"][:80], c["src"], vals, "%s  %s" % (c["ref"], lab)))
        self.revalidate()

    def revalidate(self):
        self.vt.delete(*self.vt.get_children())
        self.rows = fs_validate(self.app, self.cands, self.integ) if self.files else []
        for k, r in enumerate(self.rows):
            self.vt.insert("", "end", iid=str(k), tags=(r[5],), values=(r[0], r[1], fmt_inr(r[2]) if r[2] is not None else "-",
                                                          fmt_inr(r[3]) if r[3] is not None else "-",
                                                          fmt_inr(r[4]) if r[4] is not None else "-", r[5], r[6]))
        if not self.files:
            self.summary.config(text="No audited accounts uploaded yet.", foreground=SAFFRON_DK)
            return
        n = {k: sum(1 for r in self.rows if r[5] == k) for k in ("OK", "DIFFERENCE", "NOT FOUND")}
        self.summary.config(text="Result:  %d OK    %d difference(s) to explain    %d not found" % (
            n["OK"], n["DIFFERENCE"], n["NOT FOUND"]), foreground=GREEN if not n["DIFFERENCE"] else SAFFRON_DK)

    def show_hint(self, _e=None):
        sel = self.vt.selection()
        if sel:
            r = self.rows[int(sel[0])]
            self.hint.config(text="%s - %s.  %s" % (r[0], r[1].replace("  vs  ", "  vs  "), r[6] or "Agrees."))

    def check_messages(self):
        if not self.files:
            return [("INFO", "Audited accounts", "No audited accounts uploaded for GSTR-9C validation (Audited Accounts tab).")]
        rows = fs_validate(self.app, self.cands, self.integ)
        msgs = [("WARN", "Audited accounts", "%s: books %s vs GSTR-9 %s (difference %s)." % (
            r[1].split("  vs ")[0], fmt_inr(r[2]), fmt_inr(r[3]), fmt_inr(r[4]))) for r in rows if r[5] == "DIFFERENCE"]
        return msgs or [("OK", "Audited accounts", "Audited accounts agree with GSTR-9 on all checks performed.")]

    # ---- actions
    def proposals(self):
        props = []
        for c in self.cands:
            if not c["use"]:
                continue
            n = FS_NCOLS.get(re.match(r"C\d+", c["ref"]).group(0), 1)
            vals = (list(c["vals"]) + [None] * n)[:n]
            props.append((c["ref"], vals))
        return props

    def apply(self):
        props = self.proposals()
        if not props:
            messagebox.showinfo(APP_NAME, "Upload audited accounts first - no figures to apply.")
            return
        if not messagebox.askyesno(APP_NAME, "Write %d lines from the audited accounts into GSTR-9C (Tables 5, 9, 12, 14)?"
                                              "\nExisting values in those rows are overwritten." % len(props)):
            return
        self.app.apply_proposals(props, False, [f["name"] for f in self.files])
        self.revalidate()
        messagebox.showinfo(APP_NAME, "Applied. Review the GSTR-9C tabs, record reasons for differences on the Notes tab, "
                                      "then run Checks.")
        self.app.show_page("GSTR-9C")

    def fill7(self):
        g = self.app.get
        v7b = g("5D", 0) + g("5E", 0) + g("5F", 0) - g("5H", 0)
        v7c = g("5A", 0) + g("5B", 0)
        v7d = g("5C", 0)
        if not messagebox.askyesno(APP_NAME, "Fill GSTR-9C 7B (exempt / nil / non-GST) = %s, 7C (zero rated) = %s, 7D (RCM) = %s "
                                              "from GSTR-9 Table 5?" % (fmt_inr(v7b), fmt_inr(v7c), fmt_inr(v7d))):
            return
        self.app.apply_proposals([("C7B", [v7b]), ("C7C", [v7c]), ("C7D", [v7d])], False, [])
        self.revalidate()

    def export(self):
        if not self.rows:
            messagebox.showinfo(APP_NAME, "Nothing to export - upload audited accounts first.")
            return
        fy = self.app.pv["fy"].get()
        if openpyxl is not None:
            p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                             initialfile="GSTR9C_validation_%s.xlsx" % fy)
            if not p:
                return
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "GSTR-9C validation"
            ws.append(["Area", "Check", "Per accounts", "Per GSTR-9", "Difference", "Status", "What to do"])
            for c in ws[1]:
                c.font = openpyxl.styles.Font(bold=True, color="FFFFFF")
                c.fill = openpyxl.styles.PatternFill("solid", fgColor="FF9933")
            for r in self.rows:
                ws.append(list(r))
            for col, w in zip("ABCDEFG", (10, 80, 18, 18, 16, 14, 70)):
                ws.column_dimensions[col].width = w
            wb.save(p)
        else:
            p = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                             initialfile="GSTR9C_validation_%s.csv" % fy)
            if not p:
                return
            with open(p, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Area", "Check", "Per accounts", "Per GSTR-9", "Difference", "Status", "What to do"])
                w.writerows(self.rows)
        messagebox.showinfo(APP_NAME, "Saved %s" % p)

# ----------------------------------------------------------------------------
# Vibrant side panel (navigation, taxpayer card, step progress)
# ----------------------------------------------------------------------------
PAGE_INFO = {
    "Process Flow": "Your step-by-step path from portal data to filing",
    "Profile & Late Fee": "Taxpayer details, certifier and late-fee calculator",
    "Invoice Data & 8A": "Load registers and Table 8A, analyse and reconcile",
    "Monthly Data": "Month-wise totals that can fill GSTR-9",
    "GSTR-9": "Annual return - Tables 4 to 19 and the HSN summary",
    "GSTR-9C": "Reconciliation statement and audited-statement tie-out",
    "Audited Accounts": "Upload audited accounts and validate GSTR-9C against GSTR-9",
    "Notes / Reasons": "Reasons for differences and working remarks",
    "Checks": "Validation results and late-fee estimate",
}


class Sidebar(tk.Canvas):
    NAV = [("Process Flow", "1"), ("Profile & Late Fee", "2"), ("Invoice Data & 8A", "3"),
           ("Monthly Data", "4"), ("GSTR-9", "5"), ("GSTR-9C", "6"), ("Audited Accounts", "7"),
           ("Notes / Reasons", "8"), ("Checks", "9")]
    STEP = {"Profile & Late Fee": 0, "Invoice Data & 8A": 3, "GSTR-9": 4, "Checks": 5, "GSTR-9C": 6}
    TOP, BOT = (0xFF, 0xA3, 0x33), (0xD6, 0x45, 0x0C)
    W = 256
    DOT = {"done": "#2ECC71", "part": "#FFD43B", "todo": ""}

    def __init__(self, master, app):
        super().__init__(master, width=self.W, highlightthickness=0, bd=0, bg="#EC6E12")
        self.app, self.hover, self.rows, self.steps = app, -1, [], None
        self.bind("<Configure>", self._paint_bg)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(-1))
        self.bind("<Button-1>", self._click)

    # ---- helpers
    def _rrect(self, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2,
               x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _paint_bg(self, _e=None):
        self.delete("bg")
        h = max(self.winfo_height(), 600)
        for y in range(0, h, 4):
            t = y / float(h)
            col = "#%02x%02x%02x" % tuple(int(a + (b - a) * t) for a, b in zip(self.TOP, self.BOT))
            self.create_rectangle(0, y, self.W, y + 4, fill=col, outline=col, tags="bg")
        self.tag_lower("bg")
        self.redraw()

    def current(self):
        try:
            return self.app.nb.tab(self.app.nb.select(), "text")
        except Exception:
            return "Process Flow"

    def refresh(self):
        try:
            self.steps = self.app.flow_status()
        except Exception:
            self.steps = None
        self.redraw()

    # ---- drawing
    def redraw(self):
        self.delete("dyn")
        W, h = self.W, max(self.winfo_height(), 600)
        app = self.app
        # brand
        self._rrect(18, 18, 66, 66, 12, fill=NAVY, outline="white", width=2, tags="dyn")
        self.create_text(42, 42, text="9C", fill=SAFFRON_LT, font=(FONT, 16, "bold"), tags="dyn")
        self.create_text(78, 33, text="GSTR 9 & 9C", anchor="w", fill="white", font=(FONT, 16, "bold"), tags="dyn")
        self.create_text(79, 54, text="Preparation Suite", anchor="w", fill="#FFE9CF", font=(FONT, 9), tags="dyn")
        # taxpayer card
        pv = getattr(app, "pv", None)
        name = (pv["legal"].get().strip() or pv["trade"].get().strip()) if pv else ""
        gst = pv["gstin"].get().strip().upper() if pv else ""
        fy = pv["fy"].get() if pv else ""
        self._rrect(16, 88, W - 16, 178, 14, fill="#FFF4E6", outline="", tags="dyn")
        self.create_text(30, 104, text="TAXPAYER", anchor="w", fill=SAFFRON_DK, font=(FONT, 8, "bold"), tags="dyn")
        self.create_text(30, 124, text=(name[:26] + ("..." if len(name) > 26 else "")) if name else "No profile yet",
                         anchor="w", fill=NAVY, font=(FONT, 11, "bold"), tags="dyn")
        self.create_text(30, 144, text=("GSTIN  " + gst) if gst else "GSTIN  not entered", anchor="w", fill=INK,
                         font=(FONT, 9), tags="dyn")
        self.create_text(30, 162, text="Financial year  " + (fy or "-"), anchor="w", fill=MUTED, font=(FONT, 9),
                         tags="dyn")
        # navigation
        self.create_text(24, 204, text="WORKSPACE", anchor="w", fill="#FFE9CF", font=(FONT, 8, "bold"), tags="dyn")
        cur, self.rows, y = self.current(), [], 218
        for i, (title, glyph) in enumerate(self.NAV):
            y1, y2 = y, y + 38
            self.rows.append((y1, y2, title))
            active, hov = title == cur, i == self.hover
            if active:
                self._rrect(12, y1, W - 12, y2, 14, fill="white", outline="", tags="dyn")
            elif hov:
                self._rrect(12, y1, W - 12, y2, 14, fill="#FFBE70", outline="", tags="dyn")
            cy = (y1 + y2) / 2
            self.create_oval(24, cy - 14, 52, cy + 14, fill=NAVY if active else "#FFD9A8", outline="", tags="dyn")
            self.create_text(38, cy, text=glyph, fill="white" if active else "#B8410B",
                             font=(FONT, 11, "bold"), tags="dyn")
            self.create_text(64, cy, text=title, anchor="w", fill="#B8410B" if active else "white",
                             font=(FONT, 11, "bold" if active else "normal"), tags="dyn")
            st = self.steps[self.STEP[title]] if (self.steps and title in self.STEP) else None
            if st in ("done", "part"):
                self.create_oval(W - 38, cy - 6, W - 26, cy + 6, fill=self.DOT[st],
                                 outline=NAVY if active else "white", width=2, tags="dyn")
            y += 42
        # footer
        self.create_line(24, h - 74, W - 24, h - 74, fill="#FFC885", tags="dyn")
        self.create_text(24, h - 54, text="Working papers only", anchor="w", fill="white", font=(FONT, 9, "bold"),
                         tags="dyn")
        self.create_text(24, h - 36, text="Verify before filing", anchor="w", fill="#FFE9CF",
                         font=(FONT, 8), tags="dyn")
        self.create_text(24, h - 16, text="Version %s" % VERSION, anchor="w", fill="#FFE9CF", font=(FONT, 8), tags="dyn")
        self.create_text(W - 24, h - 16, text="Alt+1..9", anchor="e", fill="#FFE9CF", font=(FONT, 8), tags="dyn")

    # ---- interaction
    def _row_at(self, y):
        for i, (y1, y2, _t) in enumerate(self.rows):
            if y1 <= y <= y2:
                return i
        return -1

    def _set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self.configure(cursor="hand2" if i >= 0 else "arrow")
            self.redraw()

    def _motion(self, e):
        self._set_hover(self._row_at(e.y))

    def _click(self, e):
        i = self._row_at(e.y)
        if i >= 0:
            self.app.show_page(self.rows[i][2])

# ----------------------------------------------------------------------------
# Main application
# ----------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1400x820")
        self.minsize(1120, 720)
        self.center_window(1400, 820)
        self.V = {}
        self.hsn = {"out": [], "in": []}
        self.notes = {k: "" for k, _ in NOTE_FIELDS}
        self.imports = []
        self.path = None
        self.dirty = False
        self.exported = False
        self.check_errors = None
        self.datasets = []
        self.analysis = None
        self.excel_applied = False
        self._loading = False
        self.grids, self.hsn_grids, self.note_txt = {}, {}, {}
        self.reset_values()
        self.style_setup()
        self.make_icon()
        self.build_menu()
        self.build_ui()
        self.recalc()
        self.refresh_all()
        self.update_title()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---- window helpers
    def center_window(self, w, h):
        self.update_idletasks()
        x = max((self.winfo_screenwidth() - w) // 2, 0)
        y = max((self.winfo_screenheight() - h) // 2 - 20, 0)
        self.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def make_icon(self):
        try:
            ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "gstr_9_9c.ico")
            if sys.platform == "win32" and os.path.exists(ico):
                self.iconbitmap(ico)
                return
        except tk.TclError:
            pass
        try:
            img = tk.PhotoImage(width=32, height=32)
            img.put(NAVY, to=(0, 0, 32, 32))
            img.put(SAFFRON, to=(2, 2, 30, 11))
            img.put("#FFFFFF", to=(2, 11, 30, 21))
            img.put(GREEN, to=(2, 21, 30, 30))
            img.put(NAVY, to=(12, 12, 20, 20))
            self._icon = img
            self.iconphoto(True, img)
        except tk.TclError:
            pass

    def build_header(self, parent):
        h = tk.Canvas(parent, height=66, highlightthickness=0, bd=0, bg=SAFFRON)
        h.pack(fill="x")
        strip = tk.Canvas(parent, height=5, highlightthickness=0, bd=0)
        strip.pack(fill="x")
        self.hdr = h

        def paint(_e=None):
            w = max(h.winfo_width(), 700)
            h.delete("all")
            c1, c2 = (0xFF, 0xA3, 0x33), (0xE8, 0x7D, 0x0A)
            for x in range(0, w, 3):
                t = x / float(w)
                col = "#%02x%02x%02x" % tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))
                h.create_rectangle(x, 0, x + 3, 66, fill=col, outline=col)
            page = self.current_page()
            h.create_text(24, 24, anchor="w", text=page, fill="white", font=(FONT, 19, "bold"))
            h.create_text(25, 48, anchor="w", text=PAGE_INFO.get(page, ""), fill="#FFF3E0", font=(FONT, 10))
            h.create_rectangle(w - 118, 18, w - 18, 48, fill=NAVY, outline="")
            h.create_text(w - 68, 33, text="Version %s" % VERSION, fill="white", font=(FONT, 10, "bold"))

        def paint_strip(_e=None):
            sw = max(strip.winfo_width(), 700)
            strip.delete("all")
            third = sw / 3.0
            strip.create_rectangle(0, 0, third, 5, fill=SAFFRON, outline="")
            strip.create_rectangle(third, 0, 2 * third, 5, fill="white", outline="")
            strip.create_rectangle(2 * third, 0, sw + 1, 5, fill=GREEN, outline="")
        self.hdr_paint = paint
        h.bind("<Configure>", paint)
        strip.bind("<Configure>", paint_strip)

    def toggle_sidebar(self):
        if self.sidebar.winfo_ismapped():
            self.sidebar.pack_forget()
        else:
            self.sidebar.pack(side="left", fill="y", before=self.main)

    def current_page(self):
        try:
            return self.nb.tab(self.nb.select(), "text")
        except Exception:
            return "Process Flow"

    def show_page(self, title):
        for i in range(self.nb.index("end")):
            if self.nb.tab(i, "text") == title:
                self.nb.select(i)
                return

    def side_dirty(self):
        sb = getattr(self, "sidebar", None)
        if sb is None or getattr(self, "_side_job", None):
            return

        def go():
            self._side_job = None
            sb.refresh()
        self._side_job = self.after_idle(go)

    # ---- setup
    def style_setup(self):
        for nm in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkFixedFont"):
            try:
                tkfont.nametofont(nm).configure(family=FONT if nm != "TkFixedFont" else "Consolas", size=10)
            except tk.TclError:
                pass
        self.configure(background=CREAM)
        self.option_add("*Toplevel.background", CREAM)
        self.option_add("*Menu.activeBackground", SAFFRON)
        self.option_add("*Menu.activeForeground", "white")
        self.option_add("*Menu.background", "white")
        self.option_add("*Menu.foreground", INK)
        self.option_add("*Menu.relief", "flat")
        self.option_add("*TCombobox*Listbox.background", "white")
        self.option_add("*TCombobox*Listbox.foreground", INK)
        self.option_add("*TCombobox*Listbox.selectBackground", SAFFRON)
        self.option_add("*TCombobox*Listbox.selectForeground", "white")
        self.option_add("*Text.selectBackground", SAFFRON)
        self.option_add("*Text.selectForeground", "white")
        self.option_add("*Entry.selectBackground", SAFFRON)
        self.option_add("*Entry.selectForeground", "white")
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure(".", background=CREAM, foreground=INK, fieldbackground="white", bordercolor=BORDER,
                     lightcolor=CREAM, darkcolor=CREAM, troughcolor=SAFFRON_XL, focuscolor=SAFFRON,
                     selectbackground=SAFFRON, selectforeground="white", font=(FONT, 10))
        st.configure("TFrame", background=CREAM)
        st.configure("TLabel", background=CREAM, foreground=INK)
        st.configure("TCheckbutton", background=CREAM, foreground=INK, focuscolor=CREAM)
        st.map("TCheckbutton", background=[("active", CREAM)], indicatorcolor=[("selected", SAFFRON), ("!selected", "white")])
        st.configure("TRadiobutton", background=CREAM, foreground=INK, focuscolor=CREAM)
        st.map("TRadiobutton", background=[("active", CREAM)], indicatorcolor=[("selected", SAFFRON), ("!selected", "white")])
        st.configure("TLabelframe", background=CREAM, bordercolor=BORDER, relief="solid", borderwidth=1)
        st.configure("TLabelframe.Label", background=CREAM, foreground=SAFFRON_DK, font=(FONT, 10, "bold"))
        st.configure("TSeparator", background=BORDER)
        # buttons
        st.configure("TButton", background="white", foreground=NAVY, bordercolor=SAFFRON, lightcolor="white",
                     darkcolor="white", focuscolor="white", padding=(14, 6), relief="flat", borderwidth=1,
                     font=(FONT, 10))
        st.map("TButton", background=[("disabled", "#F1ECE6"), ("pressed", SAFFRON_DK), ("active", SAFFRON_LT)],
               foreground=[("disabled", "#A8A096"), ("pressed", "white")],
               bordercolor=[("active", SAFFRON_DK)], lightcolor=[("active", SAFFRON_LT), ("pressed", SAFFRON_DK)],
               darkcolor=[("active", SAFFRON_LT), ("pressed", SAFFRON_DK)])
        st.configure("Accent.TButton", background=SAFFRON, foreground="white", bordercolor=SAFFRON_DK,
                     lightcolor=SAFFRON, darkcolor=SAFFRON, focuscolor=SAFFRON, font=(FONT, 10, "bold"))
        st.map("Accent.TButton", background=[("disabled", "#F1ECE6"), ("pressed", "#B85F00"), ("active", SAFFRON_DK)],
               foreground=[("disabled", "#A8A096")], lightcolor=[("active", SAFFRON_DK), ("pressed", "#B85F00")],
               darkcolor=[("active", SAFFRON_DK), ("pressed", "#B85F00")])
        # inputs
        for w in ("TEntry", "TCombobox", "TSpinbox"):
            st.configure(w, fieldbackground="white", foreground=INK, bordercolor=BORDER, lightcolor="white",
                         darkcolor="white", padding=4)
            st.map(w, bordercolor=[("focus", SAFFRON)], lightcolor=[("focus", SAFFRON)], darkcolor=[("focus", SAFFRON)])
        st.configure("TCombobox", arrowcolor=SAFFRON_DK, background=SAFFRON_LT)
        st.map("TCombobox", fieldbackground=[("readonly", "white")], selectbackground=[("readonly", "white")],
               selectforeground=[("readonly", INK)])
        # notebooks (main tabs = solid saffron when selected, sub tabs = navy)
        st.configure("TNotebook", background=CREAM, borderwidth=0, tabmargins=(4, 6, 4, 0))
        st.configure("TNotebook.Tab", background=SAFFRON_LT, foreground=NAVY, padding=(18, 9), borderwidth=0,
                     font=(FONT, 10, "bold"))
        st.map("TNotebook.Tab", background=[("selected", SAFFRON), ("active", SAFFRON_MD)],
               foreground=[("selected", "white")], expand=[("selected", (0, 0, 0, 2))])
        st.layout("Main.TNotebook.Tab", [])   # tabs are hidden: the side panel does the navigation
        st.configure("Main.TNotebook", background=CREAM, borderwidth=0, tabmargins=0, padding=0)
        st.configure("Sub.TNotebook", background=CREAM, borderwidth=0, tabmargins=(2, 4, 2, 0))
        st.configure("Sub.TNotebook.Tab", background="#F6F1EA", foreground=INK, padding=(12, 6), borderwidth=0,
                     font=(FONT, 9))
        st.map("Sub.TNotebook.Tab", background=[("selected", NAVY), ("active", SAFFRON_LT)],
               foreground=[("selected", "white")])
        # tables
        st.configure("Treeview", rowheight=28, font=(FONT, 10), background="white", fieldbackground="white",
                     foreground=INK, bordercolor=BORDER, borderwidth=1)
        st.configure("Treeview.Heading", font=(FONT, 10, "bold"), background=SAFFRON, foreground="white",
                     relief="flat", padding=(8, 7), bordercolor=SAFFRON_DK, lightcolor=SAFFRON, darkcolor=SAFFRON)
        st.map("Treeview.Heading", background=[("active", SAFFRON_DK)])
        st.map("Treeview", foreground=[("selected", NAVY)] + fixed_map(st, "foreground"),
               background=[("selected", SAFFRON_MD)] + fixed_map(st, "background"))
        for o in ("Vertical", "Horizontal"):
            st.configure(o + ".TScrollbar", background=SAFFRON_MD, troughcolor=SAFFRON_XL, bordercolor=SAFFRON_XL,
                         arrowcolor=NAVY, lightcolor=SAFFRON_MD, darkcolor=SAFFRON_MD, gripcount=0)
            st.map(o + ".TScrollbar", background=[("active", SAFFRON), ("pressed", SAFFRON_DK)])
        st.configure("TPanedwindow", background=CREAM)
        st.configure("Toolbar.TFrame", background=SAFFRON_LT)
        st.configure("Status.TLabel", background=NAVY, foreground="white", padding=(12, 5), font=(FONT, 9))

    def reset_values(self):
        self.V = {}
        for s in SECTIONS:
            for r in s["rows"]:
                if r["type"] != "hdr":
                    self.V[r["ref"]] = [0.0] * len(s["cols"])

    def build_menu(self):
        m = tk.Menu(self)
        f = tk.Menu(m, tearoff=0)
        f.add_command(label="New", command=self.new_project, accelerator="Ctrl+N")
        f.add_command(label="Open...", command=self.open_project, accelerator="Ctrl+O")
        f.add_command(label="Save", command=self.save_project, accelerator="Ctrl+S")
        f.add_command(label="Save As...", command=lambda: self.save_project(True))
        f.add_separator()
        f.add_command(label="Export to Excel...", command=self.export_xlsx)
        f.add_command(label="Export HTML report...", command=self.export_html)
        f.add_separator()
        f.add_command(label="Exit", command=self.on_close)
        m.add_cascade(label="File", menu=f)
        i = tk.Menu(m, tearoff=0)
        i.add_command(label="Profile from Excel / CSV...", command=self.import_profile)
        i.add_command(label="Table values / manual entries (Excel)...", command=self.import_table_values)
        i.add_command(label="Import from PDF summaries...", command=self.open_import, accelerator="Ctrl+I")
        i.add_command(label="Invoice Excel data and Table 8A...", command=lambda: self.goto("excel"))
        i.add_command(label="Audited accounts (GSTR-9C validation)...",
                      command=lambda: (self.show_page("Audited Accounts"), self.aud_tab.upload()))
        i.add_command(label="Fill GSTR-9 from monthly data", command=self.apply_monthly)
        i.add_command(label="Import monthly data from CSV...", command=self.import_monthly_csv)
        i.add_command(label="Save monthly CSV template...", command=self.monthly_template)
        i.add_command(label="GST paid - cash / ITC by tax head (CSV / Excel)...", command=self.import_gst_paid)
        i.add_command(label="Save GST paid template...", command=self.gst_paid_template)
        m.add_cascade(label="Import", menu=i)
        v = tk.Menu(m, tearoff=0)
        for n, (pg, _g) in enumerate(Sidebar.NAV, 1):
            v.add_command(label=pg, accelerator="Alt+%d" % n, command=lambda p=pg: self.show_page(p))
        v.add_separator()
        v.add_command(label="Show / hide side panel", accelerator="Ctrl+B", command=self.toggle_sidebar)
        m.add_cascade(label="View", menu=v)
        t = tk.Menu(m, tearoff=0)
        t.add_command(label="Recalculate", command=lambda: (self.recalc(), self.refresh_all()))
        t.add_command(label="Run checks", command=self.run_checks)
        m.add_cascade(label="Tools", menu=t)
        h = tk.Menu(m, tearoff=0)
        h.add_command(label="About", command=lambda: messagebox.showinfo(
            APP_NAME, "%s v%s\n\nWorking-paper tool for GSTR-9 / GSTR-9C. Verify all figures against the GST "
                      "portal and current notifications before filing." % (APP_NAME, VERSION)))
        m.add_cascade(label="Help", menu=h)
        self.config(menu=m)
        self.bind("<Control-n>", lambda e: self.new_project())
        self.bind("<Control-o>", lambda e: self.open_project())
        self.bind("<Control-s>", lambda e: self.save_project())
        self.bind("<Control-i>", lambda e: self.open_import())
        self.bind("<Control-b>", lambda e: self.toggle_sidebar())
        for n, (pg, _g) in enumerate(Sidebar.NAV, 1):
            self.bind("<Alt-Key-%d>" % n, lambda e, p=pg: self.show_page(p))

    def build_ui(self):
        self.sidebar = Sidebar(self, self)
        self.sidebar.pack(side="left", fill="y")
        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True)
        self.main = main
        self.build_header(main)
        tb = ttk.Frame(main, style="Toolbar.TFrame", padding=(10, 6))
        tb.pack(fill="x")
        for t, c, accent in (("Import PDFs", self.open_import, True), ("Save", self.save_project, False),
                             ("Run checks", self.run_checks, True), ("Export Excel", self.export_xlsx, False),
                             ("Export HTML", self.export_html, False)):
            ttk.Button(tb, text=t, command=c, style="Accent.TButton" if accent else "TButton").pack(
                side="left", padx=(0, 8))
        self.status = ttk.Label(main, text="", anchor="w", style="Status.TLabel")
        self.status.pack(side="bottom", fill="x")
        self.nb = ttk.Notebook(main, style="Main.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=8, pady=(6, 6))
        self.flow = FlowFrame(self.nb, self)
        self.nb.add(self.flow, text="Process Flow")
        self.build_profile()
        self.inv_tab = InvoiceTab(self.nb, self)
        self.nb.add(self.inv_tab, text="Invoice Data & 8A")
        mon = ttk.Frame(self.nb)
        bar = ttk.Frame(mon)
        bar.pack(fill="x", padx=6, pady=4)
        for t, c in (("Import CSV...", self.import_monthly_csv), ("Save CSV template...", self.monthly_template),
                     ("Import GST paid...", self.import_gst_paid),
                     ("Fill GSTR-9 from monthly data", self.apply_monthly)):
            ttk.Button(bar, text=t, command=c, style="Accent.TButton" if t.startswith("Fill") else "TButton").pack(
                side="left", padx=2)
        g = SectionGrid(mon, self, SECMAP["MON"])
        g.pack(fill="both", expand=True)
        self.grids["MON"] = g
        self.nb.add(mon, text="Monthly Data")
        self.g9nb = ttk.Notebook(self.nb, style="Sub.TNotebook")
        for title, sid in G9_TABS:
            if sid == "HSN":
                fr = ttk.Frame(self.g9nb)
                sub = ttk.Notebook(fr, style="Sub.TNotebook")
                sub.pack(fill="both", expand=True)
                for key, tt in (("out", "Table 17 - HSN-wise summary of OUTWARD supplies"),
                                ("in", "Table 18 - HSN-wise summary of INWARD supplies")):
                    h = HsnGrid(sub, self, key, tt)
                    sub.add(h, text="Outward (17)" if key == "out" else "Inward (18)")
                    self.hsn_grids[key] = h
                self.g9nb.add(fr, text=title)
            else:
                g = SectionGrid(self.g9nb, self, SECMAP[sid])
                self.grids[sid] = g
                self.g9nb.add(g, text=title)
        self.nb.add(self.g9nb, text="GSTR-9")
        self.c9nb = ttk.Notebook(self.nb, style="Sub.TNotebook")
        for title, sid in C9_TABS:
            g = SectionGrid(self.c9nb, self, SECMAP[sid])
            self.grids[sid] = g
            self.c9nb.add(g, text=title)
        self.nb.add(self.c9nb, text="GSTR-9C")
        self.aud_tab = AuditedTab(self.nb, self)
        self.nb.add(self.aud_tab, text="Audited Accounts")
        self.build_notes()
        self.build_checks()
        self.nb.bind("<<NotebookTabChanged>>", self.tab_changed)

    # ---- profile tab
    def build_profile(self):
        f = ttk.Frame(self.nb, padding=12)
        self.nb.add(f, text="Profile & Late Fee")
        self.pv = {k: tk.StringVar() for k in PROFILE_KEYS}
        self.pv["fy"].set("2025-26")
        self.pv["due"].set("31/12/2026")
        a = ttk.LabelFrame(f, text="Part I - Basic details", padding=10)
        a.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        for r, (lab, k) in enumerate((("GSTIN", "gstin"), ("Legal name", "legal"), ("Trade name", "trade"),
                                      ("Financial year", "fy"))):
            ttk.Label(a, text=lab).grid(row=r, column=0, sticky="w", pady=3)
            if k == "fy":
                w = ttk.Combobox(a, textvariable=self.pv[k], width=14, state="readonly",
                                 values=["%d-%s" % (y, str(y + 1)[2:]) for y in range(2017, 2028)])
                w.bind("<<ComboboxSelected>>", self.fy_changed)
            else:
                w = ttk.Entry(a, textvariable=self.pv[k], width=44)
            w.grid(row=r, column=1, sticky="w", padx=6)
        self.ginfo = ttk.Label(a, text="", foreground="#444", wraplength=420)
        self.ginfo.grid(row=4, column=0, columnspan=2, sticky="w", pady=4)
        self.appl = ttk.Label(a, text="", foreground="#444", wraplength=420)
        self.appl.grid(row=5, column=0, columnspan=2, sticky="w")
        b = ttk.LabelFrame(f, text="Certification / preparer (GSTR-9C Part B)", padding=10)
        b.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)
        for r, (lab, k) in enumerate((("Name", "cert_name"), ("Designation", "cert_desig"),
                                      ("Membership / registration no.", "cert_memno"), ("Firm / organisation", "cert_firm"),
                                      ("Place", "cert_place"), ("Date (dd/mm/yyyy)", "cert_date"))):
            ttk.Label(b, text=lab).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Entry(b, textvariable=self.pv[k], width=36).grid(row=r, column=1, padx=6)
        c = ttk.LabelFrame(f, text="Due date and late fee (Table 19) - rates are editable defaults; "
                                   "verify against current CBIC notifications", padding=10)
        c.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=6, pady=6)
        for r, (lab, k) in enumerate((("Due date (dd/mm/yyyy)", "due"), ("Filing date (blank = today)", "filed"),
                                      ("Fee per day, CGST+SGST (blank = auto by turnover)", "perday"))):
            ttk.Label(c, text=lab).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Entry(c, textvariable=self.pv[k], width=18).grid(row=r, column=1, sticky="w", padx=6)
        self.lf = ttk.Label(c, text="", justify="left")
        self.lf.grid(row=0, column=2, rowspan=4, sticky="w", padx=20)
        ttk.Button(c, text="Copy fee to Table 19A (payable)", command=self.copy_fee).grid(row=3, column=0,
                                                                                       columnspan=2, sticky="w")
        ttk.Button(a, text="Import profile from Excel...", command=self.import_profile,
                   style="Accent.TButton").grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 0))
        for v in self.pv.values():
            v.trace_add("write", self.profile_changed)
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        self.update_derived()

    def fy_changed(self, _e=None):
        try:
            y = int(self.pv["fy"].get()[:4])
            self.pv["due"].set("31/12/%d" % (y + 1))
        except ValueError:
            pass

    def profile_changed(self, *_a):
        if not self._loading:
            self.set_dirty()
            self.update_derived()

    @property
    def profile(self):
        return {k: v.get() for k, v in self.pv.items()}

    def late_fee(self):
        t = self.get("5N", 0)
        due = parse_date(self.pv["due"].get())
        fil = parse_date(self.pv["filed"].get()) or datetime.date.today()
        if t <= 5e7:
            per, cap = 50.0, 0.0004
        elif t <= 2e8:
            per, cap = 100.0, 0.0004
        else:
            per, cap = 200.0, 0.005
        try:
            if self.pv["perday"].get().strip():
                per = parse_num(self.pv["perday"].get())
        except ValueError:
            pass
        days = max(0, (fil - due).days) if due else 0
        capamt = round(t * cap, 2)
        return {"turnover": t, "days": days, "per": per, "cap": capamt, "fee": round(min(days * per, capamt), 2),
                "filed": fil}

    def update_derived(self):
        g = self.pv["gstin"].get().strip().upper()
        if not g:
            self.ginfo.config(text="GSTIN not entered.")
        elif valid_gstin(g):
            self.ginfo.config(text="GSTIN valid.  PAN: %s   State: %s" % (g[2:12], GST_STATES.get(g[:2], g[:2])))
        else:
            self.ginfo.config(text="GSTIN is NOT valid (format or check digit).")
        t = self.get("5N", 0)
        self.appl.config(text="Turnover per Table 5N: Rs. %s.  GSTR-9 is mandatory above Rs. 2 crore aggregate "
                              "turnover and GSTR-9C above Rs. 5 crore (verify the thresholds for the year)." %
                         fmt_inr(t))
        d = self.late_fee()
        self.lf.config(text="Turnover used: Rs. %s\nDays late: %d\nFee per day: Rs. %s\nMaximum (cap): Rs. %s\n"
                            "LATE FEE: Rs. %s  (CGST %s + SGST %s)" %
                       (fmt_inr(d["turnover"]), d["days"], fmt_inr(d["per"]), fmt_inr(d["cap"]),
                        fmt_inr(d["fee"]), fmt_inr(d["fee"] / 2), fmt_inr(d["fee"] / 2)))
        if hasattr(self, "flow"):
            self.flow.draw()

    def copy_fee(self):
        d = self.late_fee()
        self.V["19A"] = [round(d["fee"] / 2, 2), round(d["fee"] / 2, 2)]
        self.set_dirty()
        self.recalc()
        self.refresh_all()

    # ---- notes / checks tabs
    def build_notes(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Notes / Reasons")
        for r, (k, lab) in enumerate(NOTE_FIELDS):
            lf = ttk.LabelFrame(f, text=lab, padding=4)
            lf.grid(row=r, column=0, sticky="nsew", pady=3)
            t = tk.Text(lf, height=4, wrap="word", font=("Segoe UI", 10))
            t.pack(fill="both", expand=True)
            t.bind("<KeyRelease>", lambda e: self.set_dirty())
            self.note_txt[k] = t
            f.rowconfigure(r, weight=1)
        f.columnconfigure(0, weight=1)

    def build_checks(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Checks")
        ttk.Button(f, text="Run checks", command=self.run_checks).pack(anchor="w", pady=4)
        self.ctree = ttk.Treeview(f, columns=("lvl", "area", "msg"), show="headings")
        for c, t, w in (("lvl", "Level", 80), ("area", "Area", 160), ("msg", "Message", 900)):
            self.ctree.heading(c, text=t)
            self.ctree.column(c, width=w, anchor="w")
        self.ctree.tag_configure("ERROR", background="#ffcdd2")
        self.ctree.tag_configure("WARN", background="#fff3cd")
        self.ctree.tag_configure("OK", background="#c8e6c9")
        self.ctree.tag_configure("INFO", background="#e3f2fd")
        self.ctree.pack(fill="both", expand=True)

    def tab_changed(self, _e=None):
        if hasattr(self, "hdr_paint"):
            self.hdr_paint()
        self.side_dirty()
        if self.nb.tab(self.nb.select(), "text") == "Audited Accounts":
            self.aud_tab.revalidate()
        if self.nb.tab(self.nb.select(), "text") == "Checks":
            self.run_checks()
        elif self.nb.tab(self.nb.select(), "text") == "Process Flow":
            self.flow.draw()

    def goto(self, target):
        if target == "import":
            self.open_import()
            return
        if target == "info":
            self.nb.select(0)
            return
        names = {"profile": "Profile & Late Fee", "g9": "GSTR-9", "c9": "GSTR-9C", "checks": "Checks",
                 "export": "Process Flow", "excel": "Invoice Data & 8A"}
        for i in range(self.nb.index("end")):
            if self.nb.tab(i, "text") == names.get(target):
                self.nb.select(i)
        if target == "export":
            self.export_xlsx() if openpyxl else self.export_html()

    # ---- values and calculation
    def get(self, ref, c=0):
        v = self.V.get(ref)
        return v[c] if v and c < len(v) else 0.0

    def set_value(self, ref, c, val):
        self.V[ref][c] = val
        self.set_dirty()
        self.recalc()
        self.refresh_all()

    def recalc(self):
        for _ in range(4):
            for s in SECTIONS:
                n = len(s["cols"])
                for r in s["rows"]:
                    f = r["f"]
                    if f is None:
                        continue
                    if callable(f):
                        vals = [f(self.get, c) for c in range(n)]
                    else:
                        vals = [sum(sg * self.get(ref, c) for sg, ref in f) for c in range(n)]
                    self.V[r["ref"]] = [round(float(x), 2) for x in vals]

    def refresh_all(self):
        self.side_dirty()
        for g in self.grids.values():
            g.refresh()
        for h in self.hsn_grids.values():
            h.refresh()
        if hasattr(self, "appl"):
            self.update_derived()

    def apply_proposals(self, props, add, names):
        for ref, vals in props:
            cur = self.V[ref]
            for i, v in enumerate(vals):
                if v is None or i >= len(cur):
                    continue
                cur[i] = round(cur[i] + v, 2) if add else round(v, 2)
        for n in names:
            if n not in self.imports:
                self.imports.append(n)
        self.set_dirty()
        self.recalc()
        self.refresh_all()

    def open_import(self):
        ImportDialog(self)

    # ---- monthly data
    def apply_monthly(self):
        if not messagebox.askyesno(APP_NAME, "Overwrite GSTR-9 rows 4A, 4B, 5A, 5D, 6A, 6B(i) and Table 9 "
                                             "'Tax Payable' with the monthly totals?\n(Tax is booked in 4B; split "
                                             "manually afterwards.)"):
            return

        def t(i):
            return self.get("MTOT", i)
        self.V["4A"][0] = t(1)
        self.V["4B"] = [t(0), t(5), t(6), t(4), t(7)]
        self.V["5D"][0] = t(2)
        self.V["5A"][0] = t(3)
        itc = [t(9), t(10), t(8), t(11)]
        self.V["6A"] = itc[:]
        self.V["6B1"] = itc[:]
        for ref, i in (("9A", 4), ("9B", 5), ("9C", 6), ("9D", 7)):
            self.V[ref][0] = t(i)
        self.set_dirty()
        self.recalc()
        self.refresh_all()

    def import_profile(self, path=None, quiet=False):
        """Load profile details from Excel / CSV - applied instantly, no confirmation."""
        if not path:
            path = filedialog.askopenfilename(title="Profile (Excel / CSV)",
                                              filetypes=[("Excel / CSV", "*.xlsx *.xlsm *.xls *.csv"), ("All", "*.*")])
        if not path:
            return None
        try:
            vals = parse_profile(path)
        except Exception as e:
            messagebox.showerror(APP_NAME, "Could not read the profile file:\n%s" % e)
            return None
        for k, v in vals.items():
            self.pv[k].set(v)
        self.update_derived()
        self.set_dirty()
        self.refresh_all()
        g = self.pv["gstin"].get().strip().upper()
        note = "" if not g else ("GSTIN valid" if valid_gstin(g) else "GSTIN NOT valid")
        self.status.config(text="  Profile loaded from %s: %d fields.  %s" % (os.path.basename(path), len(vals), note))
        if not quiet:
            self.show_page("Profile & Late Fee")
        return vals

    def import_table_values(self, path=None, overwrite=None):
        """Fill input rows from an Excel / CSV of table values. Rows that already hold data are kept unless
        overwrite is True (asked once if any would be replaced)."""
        if not path:
            path = filedialog.askopenfilename(title="Table values - Excel / CSV (Ref | Particulars | amounts)",
                                              filetypes=[("Excel / CSV", "*.xlsx *.xlsm *.xls *.csv"), ("All", "*.*")])
        if not path:
            return None
        try:
            vals = parse_table_values(path)
        except Exception as e:
            messagebox.showerror(APP_NAME, "Could not read the table values:\n%s" % e)
            return None
        busy = [r for r in vals if any(abs(x) > 0.004 for x in self.V.get(r, []))
                and any(abs(a - b) > 0.5 for a, b in zip(self.V[r], vals[r]))]
        if overwrite is None:
            overwrite = bool(busy) and messagebox.askyesno(
                APP_NAME, "%d row(s) already hold different figures (for example %s).\n\nYes = replace them with the "
                          "file's figures.\nNo = fill only empty rows and keep the existing figures." %
                          (len(busy), ", ".join(busy[:6])))
        n = k = 0
        for ref, v in vals.items():
            if ref in busy and not overwrite:
                k += 1
                continue
            cur = self.V.setdefault(ref, [0.0] * len(v))
            for i, x in enumerate(v[:len(cur)]):
                cur[i] = round(x, 2)
            n += 1
        names = os.path.basename(path)
        if names not in self.imports:
            self.imports.append(names)
        self.set_dirty()
        self.recalc()
        self.refresh_all()
        self.status.config(text="  %d rows loaded from %s (%d kept as they were)." % (n, names, k))
        return n, k

    # ---- GST paid (cash vs ITC) -> Table 9 / 19
    def import_gst_paid(self, path=None):
        if not path:
            path = filedialog.askopenfilename(title="GST paid - month-wise file (CSV / Excel)",
                                              filetypes=[("CSV / Excel", "*.csv *.xlsx *.xlsm *.xls"), ("All", "*.*")])
        if not path:
            return
        try:
            vals, info = parse_gst_paid(path)
        except Exception as e:
            messagebox.showerror(APP_NAME, "Could not read the GST paid file:\n%s" % e)
            return
        for ref, v in vals.items():
            self.V[ref] = v[:]
        lf = vals["9F"][0]
        lf_paid = vals["9F"][1]
        if lf or lf_paid:     # Table 19: late fee split equally between CGST and SGST
            self.V["19A"] = [round(lf / 2, 2), round(lf / 2, 2)]
            self.V["19B"] = [round(lf_paid / 2, 2), round(lf_paid / 2, 2)]
        self.set_dirty()
        self.recalc()
        self.refresh_all()
        tax = sum(vals[r][0] for r in ("9A", "9B", "9C", "9D"))
        cash = sum(vals[r][1] for r in ("9A", "9B", "9C", "9D"))
        itc = sum(sum(vals[r][2:]) for r in ("9A", "9B", "9C", "9D"))
        msg = ["%d rows over %d month(s) loaded into GSTR-9 Table 9 (and Table 19 late fee)." % (info["rows"], info["months"]),
               "", "Tax payable   %s" % fmt_inr(tax), "Paid in cash   %s" % fmt_inr(cash),
               "Paid via ITC   %s" % fmt_inr(itc)]
        t4 = self.get("4N", 1) + self.get("4N", 2) + self.get("4N", 3) + self.get("4N", 4)
        if t4 and abs(t4 - tax) > 1:
            msg += ["", "Note: tax in Table 4N (%s) differs from tax payable here (%s)." % (fmt_inr(t4), fmt_inr(tax))]
        if info["untied"]:
            msg += ["", "%d row(s) where payable is not equal to cash + ITC:" % len(info["untied"])] + info["untied"][:6]
        messagebox.showinfo(APP_NAME, "\n".join(msg))

    def gst_paid_template(self):
        p = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="gst_paid_template.csv",
                                         filetypes=[("CSV", "*.csv")])
        if p:
            with open(p, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows(PAID_TEMPLATE)

    def import_monthly_csv(self):
        p = filedialog.askopenfilename(filetypes=[("CSV", "*.csv"), ("All", "*.*")])
        if not p:
            return
        with open(p, newline="", encoding="utf-8-sig") as f:
            rows = [r for r in csv.reader(f) if r]
        k = 0
        for r in rows:
            name = r[0].strip().lower()
            ref = next((x for x, n in MONTHS if n.lower().startswith(name[:3]) and name[:3]), None)
            try:
                vals = [parse_num(x) for x in r[1:13]]
            except ValueError:
                continue
            if ref is None:
                continue
            self.V[ref] = (vals + [0.0] * 12)[:12]
            k += 1
        self.set_dirty()
        self.recalc()
        self.refresh_all()
        messagebox.showinfo(APP_NAME, "%d months loaded." % k)

    def monthly_template(self):
        p = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="monthly_template.csv",
                                         filetypes=[("CSV", "*.csv")])
        if p:
            with open(p, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Month"] + MON_COLS)
                for _, n in MONTHS:
                    w.writerow([n] + [0] * 12)

    # ---- checks
    def collect_checks(self):
        out = []

        def add(l, a, m):
            out.append((l, a, m))
        g = self.pv["gstin"].get().strip().upper()
        if not g:
            add("WARN", "Profile", "GSTIN not entered.")
        elif not valid_gstin(g):
            add("ERROR", "Profile", "GSTIN is not valid (format or check digit).")
        else:
            add("OK", "Profile", "GSTIN is valid.")
        if not self.pv["legal"].get().strip():
            add("WARN", "Profile", "Legal name not entered.")
        if not self.imports and not any(any(v) for r, v in self.V.items() if r in ROWINFO and
                                        ROWINFO[r][0]["id"].startswith("G9")):
            add("INFO", "Data", "No data yet - import the summary PDFs or enter figures.")
        t = self.get("5N", 0)
        add("INFO", "Applicability", "Total turnover (5N) Rs. %s. GSTR-9 mandatory above Rs. 2 cr; GSTR-9C above "
                                     "Rs. 5 cr (verify thresholds for the year)." % fmt_inr(t))
        if self.get("4N", 0) < 0:
            add("ERROR", "Table 4", "Table 4N is negative - check credit notes / amendments.")
        for i, nm in enumerate(C4):
            if abs(self.get("6J", i)) > 1:
                add("WARN", "Table 6", "6J difference between books ITC (6I) and GSTR-3B (6A) in %s: %s" %
                    (nm, fmt_inr(self.get("6J", i))))
            if self.get("7J", i) < 0:
                add("ERROR", "Table 7", "Net ITC (7J) is negative for %s." % nm)
            if abs(self.get("8D", i)) > 1:
                add("INFO", "Table 8", "8D difference between GSTR-2A/2B and books in %s: %s" %
                    (nm, fmt_inr(self.get("8D", i))))
        itc_used = sum(self.get("9T", i) for i in range(2, 6))
        net = sum(self.get("7J", i) for i in range(4))
        if itc_used > net + 1:
            add("WARN", "Table 9", "ITC used in Table 9 (%s) exceeds net ITC available 7J (%s)." %
                (fmt_inr(itc_used), fmt_inr(net)))
        for ref, col, nm in (("9A", 3, "Integrated"), ("9B", 1, "Central"), ("9C", 2, "State/UT"), ("9D", 4, "Cess")):
            d = self.get("4N", col) - self.get(ref, 0)
            if abs(d) > 1:
                add("WARN", "Table 9", "%s tax payable in Table 9 differs from tax in Table 4N by %s." %
                    (nm, fmt_inr(d)))
            gap = self.get(ref, 0) - sum(self.get(ref, i) for i in range(1, 6))
            if gap > 1:
                add("WARN", "Table 9", "%s tax: payable exceeds amount paid by %s." % (nm, fmt_inr(gap)))
        lf = self.late_fee()
        if lf["days"] > 0:
            add("WARN", "Late fee", "Return is %d days late; estimated late fee Rs. %s." % (lf["days"],
                                                                                          fmt_inr(lf["fee"])))
        nt = {k: self.note_txt[k].get("1.0", "end").strip() for k in self.note_txt}
        for ref, col, key, lab in (("C5R", 0, "turnover", "turnover (5R)"), ("C7G", 0, "taxable", "taxable value (7G)"),
                                   ("C12F", 0, "itc", "ITC (12F)"), ("C14T", 2, "expenses", "ITC on expenses (14T)")):
            v = self.get(ref, col)
            if abs(v) > 1:
                add("WARN", "GSTR-9C", "Un-reconciled %s: %s%s" % (lab, fmt_inr(v),
                                                                    "" if nt.get(key) else " - reason not recorded"))
        for i, nm in enumerate(("Taxable", "Central", "State/UT", "Integrated", "Cess")):
            v = self.get("C9U", i)
            if abs(v) > 1:
                add("WARN", "GSTR-9C", "Un-reconciled rate-wise payment (%s): %s%s" % (
                    nm, fmt_inr(v), "" if nt.get("payment") else " - reason not recorded"))
        a = self.analysis
        if a:
            for st, (n, bt, pt) in a["recon_sum"].items():
                if not n:
                    continue
                if st.startswith("In books only"):
                    add("WARN", "Table 8A recon", "%d purchase invoices (tax Rs. %s) are in books but not in 8A/2B - "
                                                  "ITC at risk / reverse." % (n, fmt_inr(bt)))
                elif st.startswith("Matched - amount"):
                    add("WARN", "Table 8A recon", "%d invoices matched but amounts differ (books Rs. %s vs 8A Rs. %s)."
                        % (n, fmt_inr(bt), fmt_inr(pt)))
                elif st.startswith("In 8A/2B only"):
                    add("INFO", "Table 8A recon", "%d invoices (tax Rs. %s) are in 8A/2B but not in books - "
                                                  "possible unclaimed ITC or missing entries." % (n, fmt_inr(pt)))
            nw = sum(1 for i in a["issues"] if i[0] == "WARN")
            if nw:
                add("INFO", "Invoice data", "%d data-quality warnings in the loaded Excel files (see Invoice Data tab)."
                    % nw)
        if self.hsn["out"]:
            d = sum(r[4] for r in self.hsn["out"]) - t
            if abs(d) > 1:
                add("INFO", "HSN", "HSN outward taxable total differs from Table 5N by %s." % fmt_inr(d))
        try:
            out.extend(self.aud_tab.check_messages())
        except Exception:
            pass
        if not any(l in ("ERROR", "WARN") for l, _, _ in out):
            add("OK", "Summary", "No errors or warnings.")
        return out

    def run_checks(self):
        res = self.collect_checks()
        self.ctree.delete(*self.ctree.get_children())
        for l, a, m in res:
            self.ctree.insert("", "end", values=(l, a, m), tags=(l,))
        self.check_errors = sum(1 for l, _, _ in res if l == "ERROR")
        self.flow.draw()
        return res

    # ---- flow status
    def own_state(self):
        g = self.pv["gstin"].get().strip().upper()
        return g[:2] if len(g) >= 2 and g[:2] in GST_STATES else ""

    def fy_range(self):
        try:
            y = int(self.pv["fy"].get()[:4])
            return datetime.date(y, 4, 1), datetime.date(y + 1, 3, 31)
        except ValueError:
            return None

    def flow_status(self):
        g = self.pv["gstin"].get().strip().upper()
        s1 = "done" if valid_gstin(g) and self.pv["legal"].get().strip() else ("part" if g else "todo")
        g9in = any(any(self.V[r]) for r, (s, row) in ROWINFO.items()
                   if s["id"].startswith("G9") and row["type"] == "inp")
        c_in = any(self.V[r][0] for r in ("C5A", "C12A"))
        s7 = "done" if c_in and abs(self.get("C5R", 0)) < 1 and abs(self.get("C12F", 0)) < 1 else (
            "part" if c_in else "todo")
        s6 = "todo" if self.check_errors is None else ("done" if self.check_errors == 0 else "part")
        s4 = "done" if self.excel_applied else ("part" if self.datasets else "todo")
        s5 = "done" if g9in and self.check_errors == 0 else ("part" if g9in else "todo")
        return [s1, "info", "done" if self.imports else "todo", s4, s5, s6, s7, "done" if self.exported else "todo"]

    # ---- project files
    def collect_state(self):
        inputs = {r: v for r, v in self.V.items() if ROWINFO[r][1]["type"] == "inp" and any(v)}
        return {"app": APP_NAME, "version": VERSION, "profile": self.profile, "inputs": inputs, "hsn": self.hsn,
                "notes": {k: t.get("1.0", "end-1c") for k, t in self.note_txt.items()}, "imports": self.imports}

    def load_state(self, d):
        self._loading = True
        self.reset_values()
        for k in self.pv:
            self.pv[k].set(d.get("profile", {}).get(k, ""))
        for r, v in d.get("inputs", {}).items():
            if r in self.V:
                self.V[r] = (list(v) + [0.0] * len(self.V[r]))[:len(self.V[r])]
        self.hsn = d.get("hsn", {"out": [], "in": []})
        for k, t in self.note_txt.items():
            t.delete("1.0", "end")
            t.insert("1.0", d.get("notes", {}).get(k, ""))
        self.imports = d.get("imports", [])
        for h in self.hsn_grids.values():
            h.app = self
        self._loading = False
        self.recalc()
        self.refresh_all()

    def new_project(self):
        if not self.confirm_discard():
            return
        self.load_state({})
        self.datasets, self.analysis, self.excel_applied = [], None, False
        self.inv_tab.clear()
        self.pv["fy"].set("2025-26")
        self.pv["due"].set("31/12/2026")
        self.path, self.exported, self.check_errors = None, False, None
        self.set_dirty(False)

    def open_project(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(filetypes=[("GSTR project", "*.gstr9.json"), ("JSON", "*.json")])
        if not p:
            return
        try:
            with open(p, encoding="utf-8") as f:
                self.load_state(json.load(f))
        except Exception as e:
            messagebox.showerror(APP_NAME, "Could not open file:\n%s" % e)
            return
        self.path = p
        self.set_dirty(False)

    def save_project(self, as_new=False):
        p = self.path
        if as_new or not p:
            p = filedialog.asksaveasfilename(defaultextension=".gstr9.json",
                                             filetypes=[("GSTR project", "*.gstr9.json")])
        if not p:
            return
        with open(p, "w", encoding="utf-8") as f:
            json.dump(self.collect_state(), f, indent=1)
        self.path = p
        self.set_dirty(False)

    def confirm_discard(self):
        if not self.dirty:
            return True
        a = messagebox.askyesnocancel(APP_NAME, "Save changes first?")
        if a is None:
            return False
        if a:
            self.save_project()
        return True

    def set_dirty(self, v=True):
        self.dirty = v
        self.update_title()

    def update_title(self):
        self.title("%s - %s%s" % (APP_NAME, os.path.basename(self.path) if self.path else "Untitled",
                                  " *" if self.dirty else ""))
        self.side_dirty()
        self.status.config(text="  GSTIN: %s    FY: %s    Imported files: %d" % (
            self.pv["gstin"].get() or "-", self.pv["fy"].get(), len(self.imports)))

    def on_close(self):
        if self.confirm_discard():
            self.destroy()

    # ---- export
    def blocks(self):
        """List of (sheet, title, cols, rows[(kind, cells)])."""
        B = [("Profile", "Profile", ["Field", "Value"],
              [("inp", [k, v]) for k, v in self.profile.items()])]
        late = self.late_fee()
        B[0][3].append(("inp", ["late fee (estimate)", fmt_inr(late["fee"])]))

        def sec_block(sheet, sid):
            s = SECMAP[sid]
            rows = []
            for r in s["rows"]:
                if r["type"] == "hdr":
                    rows.append(("hdr", ["", r["label"]] + [""] * len(s["cols"])))
                else:
                    rows.append((r["type"], [r["ref"], r["label"]] + list(self.V[r["ref"]])))
            return (sheet, s["title"], ["Ref", "Particulars"] + s["cols"], rows)
        for _, sid in G9_TABS:
            if sid != "HSN":
                B.append(sec_block("GSTR-9", sid))
        for _, sid in C9_TABS:
            B.append(sec_block("GSTR-9C", sid))
        B.append(sec_block("Monthly", "MON"))
        for key, nm in (("out", "Table 17 - HSN outward"), ("in", "Table 18 - HSN inward")):
            B.append(("HSN", nm, list(HSN_COLS), [("inp", list(r)) for r in self.hsn[key]]))
        B.append(("Notes", "Notes / reasons", ["Topic", "Text"],
                  [("inp", [lab, self.note_txt[k].get("1.0", "end-1c")]) for k, lab in NOTE_FIELDS]))
        B.append(("Checks", "Checks", ["Level", "Area", "Message"], [("inp", list(c)) for c in self.collect_checks()]))
        if self.analysis:
            B += analysis_blocks(self.analysis, self.datasets)
        return B

    def export_xlsx(self):
        if openpyxl is None:
            messagebox.showinfo(APP_NAME, "Excel export needs openpyxl:\n    pip install openpyxl\n\n"
                                          "Opening the HTML report export instead.")
            self.export_html()
            return
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                         initialfile="GSTR9_9C_%s.xlsx" % self.pv["fy"].get())
        if not p:
            return
        write_xlsx(p, self.blocks())
        self.exported = True
        self.flow.draw()
        messagebox.showinfo(APP_NAME, "Saved: %s" % p)

    def export_html(self):
        p = filedialog.asksaveasfilename(defaultextension=".html", filetypes=[("HTML", "*.html")],
                                         initialfile="GSTR9_9C_%s.html" % self.pv["fy"].get())
        if not p:
            return
        e = html.escape
        out = ["<html><head><meta charset='utf-8'><title>%s</title><style>body{font-family:Segoe UI,Arial;"
               "font-size:12px}table{border-collapse:collapse;margin:8px 0 22px}td,th{border:1px solid #999;"
               "padding:3px 6px}th{background:#dfe7f2}.h td{background:#eef2f8;font-weight:bold}.c td{font-weight:bold;"
               "background:#FFF1DE}.n{text-align:right}h2{color:#E07B00}</style></head><body><h2>%s - FY %s</h2>" % (
                   e(APP_NAME), e(APP_NAME), e(self.pv["fy"].get()))]
        last = None
        for sheet, title, cols, rows in self.blocks():
            if sheet != last:
                out.append("<h2 style='page-break-before:always'>%s</h2>" % e(sheet))
                last = sheet
            out.append("<h3>%s</h3><table><tr>%s</tr>" % (e(title), "".join("<th>%s</th>" % e(str(c)) for c in cols)))
            for kind, cells in rows:
                out.append("<tr class='%s'>%s</tr>" % ({"hdr": "h", "calc": "c"}.get(kind, ""), "".join(
                    "<td class='n'>%s</td>" % fmt_inr(v) if isinstance(v, float) else "<td>%s</td>" % e(str(v))
                    for v in cells)))
            out.append("</table>")
        out.append("</body></html>")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(out))
        self.exported = True
        self.flow.draw()
        webbrowser.open("file:///" + p.replace("\\", "/"))


def main():
    if sys.platform == "win32":  # crisp text on high-DPI Windows screens
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        try:  # own taskbar identity / grouping
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GSTR.9and9C.Preparation.1")
        except Exception:
            pass
    App().mainloop()


if __name__ == "__main__":
    main()
