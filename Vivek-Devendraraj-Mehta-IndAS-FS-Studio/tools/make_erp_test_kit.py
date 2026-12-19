"""Raw ERP test kit: two fictitious companies exported the way SAP and Tally really export a trial balance - title rows,
two-row headings, group and sub-total rows, leading zeros, other company codes, trailing minus signs, party ledgers,
balances on the wrong side - plus an answer key (correct mapping and the figures the statements must show).

Run: python tools/make_erp_test_kit.py [output folder]   (default: sample_data/ERP test kit)
All names, numbers, CINs and PANs are invented."""
import csv
import io
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import generate_sample_data as G  # noqa: E402
from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.forms import company_workbook  # noqa: E402

SAP = dict(kit="SAP - Sahyadri Precision Castings Limited", name="Sahyadri Precision Castings Limited", cin="U27310PN2006PLC999211",
           pan="AAKCS9921H", type="Public Limited", listed="No",
           activity="manufacture of precision ferrous and non-ferrous castings for automotive and industrial customers", inc="2006-09-21",
           unit="Crores", scale=12, code=lambda c: "00" + c + "0000", feats=("lease",), tb_format="sap",
           office="Gat No. 418, Demo Industrial Area, Chakan, Pune 410501", email="cs@sahyadricastings.demo", web="www.sahyadricastings.demo",
           people=[("Suresh Kulkarni", "Managing Director", "Managing Director", "DIN", "07770101", "Yes", "Yes"),
                   ("Meera Joshi", "Independent Director", "Independent Director", "DIN", "07770102", "Yes", "Yes"),
                   ("Nikhil Bapat", "Chief Financial Officer", "Chief Financial Officer", "PAN", "AAAPB7711C", "Yes", "No"),
                   ("Ritu Deshpande", "Company Secretary", "Company Secretary", "Membership No", "A77701", "Yes", "No")],
           auditor=("Demo Gokhale & Co", "117701W", "Anand Gokhale", "137701", "26137701BCDEFG5678"), place="Pune", sign="2026-05-20",
           segments=None, holders=[("Kulkarni Holdings Private Limited", "Yes", 0.55, 0.55), ("Suresh Kulkarni", "Yes", 0.15, 0.15),
                                   ("Demo Venture Fund I", "No", 0.20, 0.20), ("Employees and others", "No", 0.10, 0.10)], answers_no=("Q25", "Q26"))
TALLY = dict(kit="Tally - Kaveri Agro Foods Private Limited", name="Kaveri Agro Foods Private Limited", cin="U15400KA2012PTC999344",
             pan="AAHCK9934L", type="Private Limited", listed="No", activity="processing and sale of packaged rice, millets and spices",
             inc="2012-02-08", unit="Lakhs", scale=1.6, code=lambda c: c, feats=(), tb_format="drcr",
             office="No. 27, Demo Food Park, Mandya Road, Mysuru 570008", email="accounts@kaveriagro.demo", web="",
             people=[("Prakash Gowda", "Managing Director", "Managing Director", "DIN", "08880301", "Yes", "Yes"),
                     ("Lakshmi Gowda", "Director", "Director", "DIN", "08880302", "Yes", "Yes")],
             auditor=("Demo Rao & Associates", "008830S", "Shreyas Rao", "238830", ""), place="Mysuru", sign="2026-06-10", segments=None,
             holders=[("Prakash Gowda", "Yes", 0.52, 0.52), ("Lakshmi Gowda", "Yes", 0.38, 0.38), ("Others (4 shareholders)", "No", 0.10, 0.10)],
             answers_no=None)

YEARS = {"CY": ("2025-26", "1-Apr-2025", "31-Mar-2026", "2025"), "PY": ("2024-25", "1-Apr-2024", "31-Mar-2025", "2024")}
COLS = {"CY": ("Opening", "Period Dr", "Period Cr", "CY Closing"), "PY": ("PY Opening", "PY Period Dr", "PY Period Cr", "PY Closing")}
# how busy an account is: gross debits and credits = net movement + turnover x closing balance (bank accounts move a lot, PPE hardly)
TURNOVER = {"BS_CASH": 9.0, "BS_TR": 3.5, "BS_TP_MSME": 3.0, "BS_TP_OTH": 3.0, "BS_C_BORR": 2.5, "BS_C_OL": 4.0, "BS_C_OA": 2.0,
            "BS_C_OFL": 5.0, "BS_C_OFA": 1.0, "PL": 0.015}


def r2(x):
    return float(round(x, 2))


def gross(line, o, c):
    """(debits, credits) for the period: net movement plus turnover on both sides."""
    t = TURNOVER.get(line, TURNOVER["PL"] if line.startswith("PL") else 0.0) * abs(c)
    t = r2(round(t / 1000) * 1000) if t > 5000 else r2(t)
    return r2(max(c - o, 0) + t), r2(max(o - c, 0) + t)


def base_rows(spec, cfg):
    """The company built by the demo generator: every GL with both years, its line code and the correct mapping."""
    pack, py, cy, gls = G.build_company(spec, cfg)
    line = {spec["code"](g[0]): g[2] for g in gls}
    tb = pack["TB"].copy()
    tb["Line"] = tb["GL Code"].map(line)
    return pack, tb, gls


# ---------------------------------------------------------------- SAP
def sap_rows(tb, year, zeros):
    o_, d_, c_, k_ = COLS[year]
    out = []
    for _, r in tb.iterrows():
        dr, cr = gross(r["Line"], r[o_], r[k_])
        code = r["GL Code"] if zeros else r["GL Code"].lstrip("0")
        out.append(dict(code=code, name=r["GL Name"], cls=r["GL Code"].lstrip("0")[0], o=r2(r[o_]), d=dr, c=cr, k=r2(r[k_])))
    return out


def sap_s_alr(tb, spec, path):
    """S_ALR_87012277 'G/L Account Balances' exported from the ALV grid: report title block, subtotal per account class (*),
    company code total (**), a second company code (2000) that must be filtered out, 10-digit account numbers with leading zeros."""
    rows = sap_rows(tb, "CY", zeros=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    for i, t in enumerate(["G/L Account Balances", f"Company code 1000  {spec['name']}",
                           "Fiscal year 2025   Reporting periods 01 - 16   Ledger 0L", "Run date 14.05.2026   User FIN_ACCT01", ""], 1):
        ws.cell(i, 1, t).font = Font(bold=i == 1, size=12 if i == 1 else 10)
    head = ["CoCd", "G/L Acct", "G/L Acct Long Text", "Crcy", "Balance Carryforward", "Debit rept.period", "Credit report per.", "Accumulated balance"]
    hr = 7
    for j, h in enumerate(head, 1):
        c = ws.cell(hr, j, h)
        c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="D9E1F2")
    r = hr + 1
    tot, cls_tot, last = [0.0] * 4, [0.0] * 4, None

    def put(vals, code, name, cc="1000", bold=False):
        nonlocal r
        for j, v in enumerate([cc, code, name, "INR"] + vals, 1):
            c = ws.cell(r, j, v)
            if j >= 5:
                c.number_format = "#,##0.00;-#,##0.00"
            if bold:
                c.font = Font(bold=True)
        r += 1
    for x in rows:
        if last and x["cls"] != last:
            put(cls_tot, "*", "", bold=True)
            cls_tot = [0.0] * 4
        last = x["cls"]
        v = [x["o"], x["d"], x["c"], x["k"]]
        put(v, x["code"], x["name"].upper())
        cls_tot = [a + b for a, b in zip(cls_tot, v)]
        tot = [a + b for a, b in zip(tot, v)]
    put(cls_tot, "*", "", bold=True)
    put([r2(t) for t in tot], "**", "", bold=True)
    other = [("0017020000", "BANK CURRENT ACCOUNT - BRANCH", 0.0, 4250000.0, 3900000.0), ("0033010000", "INTER-UNIT CONTROL ACCOUNT", 0.0, 3900000.0, 4250000.0)]
    for code, name, o, d, c in other:
        put([o, d, c, r2(o + d - c)], code, name, cc="2000")
    put([0.0, 8150000.0, 8150000.0, 0.0], "**", "", cc="2000", bold=True)
    put([r2(t) for t in tot[:1]] + [r2(tot[1] + 8150000), r2(tot[2] + 8150000), r2(tot[3])], "***", "", cc="", bold=True)
    for j, w in enumerate([7, 13, 46, 6, 20, 20, 20, 20], 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    wb.save(path)


def sap_fiori(tb, path):
    """S/4HANA Fiori 'Trial Balance' (F0996) exported to Excel: 8-digit accounts (no leading zeros), credits shown negative."""
    rows = sap_rows(tb, "PY", zeros=False)
    df = pd.DataFrame([{"Company Code": "1000", "G/L Account": x["code"], "G/L Account Name": x["name"], "Starting Balance": x["o"],
                        "Debit Balance": x["d"], "Credit Balance": -x["c"], "Ending Balance": x["k"], "Company Code Currency": "INR"} for x in rows])
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        df.to_excel(xw, index=False, sheet_name="Trial Balance")
        ws = xw.sheets["Trial Balance"]
        for j, w in enumerate([14, 13, 44, 18, 18, 18, 18, 12], 1):
            ws.column_dimensions[get_column_letter(j)].width = w
        for row in ws.iter_rows(min_row=2, min_col=4, max_col=7):
            for c in row:
                c.number_format = "#,##0.00"


def sap_text(tb, spec, path):
    """The same CY report saved as 'local file - unconverted' text: pipes, European number format, trailing minus."""
    rows = sap_rows(tb, "CY", zeros=True)

    def de(v):
        s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return s + ("-" if v < 0 else " ")
    lines = [f"{spec['name']}", "G/L Account Balances  Fiscal year 2025  Periods 01-16", "-" * 120,
             "|CoCd|G/L Acct  |G/L Acct Long Text                         |Crcy|Balance Carryforward|Debit rept.period |Credit report per.|Accumulated balance|",
             "-" * 120]
    for x in rows:
        lines.append(f"|1000|{x['code']}|{x['name'].upper():<43}|INR |{de(x['o']):>20}|{de(x['d']):>18}|{de(x['c']):>18}|{de(x['k']):>19}|")
    lines.append("-" * 120)
    path.write_text("\n".join(lines) + "\n", encoding="cp1252")


# ---------------------------------------------------------------- Tally
TALLY_GROUP = {  # line code -> path of Tally groups (primary group first)
    "BS_PPE": ["Fixed Assets"], "BS_NC_INV": ["Investments"], "BS_C_INV": ["Investments"], "BS_NC_OFA": ["Current Assets", "Deposits (Asset)"],
    "BS_NC_OA": ["Current Assets", "Loans & Advances (Asset)"], "BS_INV": ["Current Assets", "Stock-in-Hand"], "BS_TR": ["Current Assets", "Sundry Debtors"],
    "BS_BANK": ["Current Assets", "Deposits (Asset)"], "BS_C_OFA": ["Current Assets", "Loans & Advances (Asset)"],
    "BS_C_OA": ["Current Assets", "Loans & Advances (Asset)"], "BS_ESC": ["Capital Account"], "BS_OE": ["Capital Account", "Reserves & Surplus"],
    "BS_NC_BORR": ["Loans (Liability)", "Secured Loans"], "BS_C_BORR": ["Loans (Liability)", "Bank OD A/c"],
    "BS_NC_PROV": ["Current Liabilities", "Provisions"], "BS_C_PROV": ["Current Liabilities", "Provisions"], "BS_DTL": ["Current Liabilities", "Provisions"],
    "BS_CTL": ["Current Liabilities", "Provisions"], "BS_TP_MSME": ["Current Liabilities", "Sundry Creditors", "Sundry Creditors - MSME"],
    "BS_TP_OTH": ["Current Liabilities", "Sundry Creditors"], "BS_C_OFL": ["Current Liabilities"], "BS_C_OL": ["Current Liabilities", "Duties & Taxes"],
    "BS_CONTRACT_LIAB": ["Current Liabilities"], "PL_REV": ["Sales Accounts"], "PL_OI": ["Indirect Incomes"], "PL_COMC": ["Purchase Accounts"],
    "PL_CHINV": ["Direct Expenses"], "PL_EMP": ["Indirect Expenses"], "PL_FIN": ["Indirect Expenses"], "PL_DEP": ["Indirect Expenses"],
    "PL_OTH": ["Indirect Expenses"], "PL_TAX_CUR": ["Indirect Expenses"], "PL_TAX_DEF": ["Indirect Expenses"], "PL_OCI_A": ["Indirect Expenses"],
    "PL_OCI_A_TAX": ["Indirect Expenses"],
}
TOP_ORDER = ["Capital Account", "Loans (Liability)", "Current Liabilities", "Fixed Assets", "Investments", "Current Assets", "Sales Accounts",
             "Purchase Accounts", "Direct Incomes", "Direct Expenses", "Indirect Incomes", "Indirect Expenses"]
RENAME = {"1101": "Land", "1701": "Cash", "1702": "State Bank of India - CA 3011", "1703": "HDFC Bank - CA 5020", "1801": "Fixed Deposit - SBI 1-year",
          "3001": "Equity Share Capital", "3103": "Profit & Loss A/c", "4001": "SBI Term Loan - 7741", "4002": "Vehicle Loan - HDFC",
          "5001": "SBI Cash Credit A/c", "5002": "SBI Term Loan - Current Maturities", "6001": "Sales - Local", "6002": "Sales - Interstate",
          "6003": "Sale of Scrap and Husk", "7001": "Purchase of Paddy and Raw Materials (Consumed)", "7101": "Increase / Decrease in Stock",
          "7501": "Power and Fuel", "7401": "Depreciation", "8001": "Provision for Income Tax", "8002": "Deferred Tax"}
DIRECT = {"7501": ["Direct Expenses"], "7201": ["Direct Expenses"]}  # power and wages are direct expenses in this company
PARTIES = {  # GL -> [(ledger, share of the balance)]; negative share = balance on the other side (a test)
    "1601": [("Sri Lakshmi Traders", 0.31), ("Mysore Supermarkets Pvt Ltd", 0.24), ("Annapoorna Retail LLP", -0.04), ("Bengaluru Fresh Mart", 0.27),
             ("Hassan Wholesale Stores", 0.22)],
    "1602": [("Chennai Spice Exports", 0.62), ("Coastal Foods Kerala", 0.38)],
    "5101": [("Mandya Rice Mills (MSME)", 0.55), ("Shree Packaging Industries (MSME)", 0.45)],
    "5102": [("Karnataka Agro Suppliers", 0.36), ("National Transport Co", 0.22), ("Deccan Power Solutions", 0.18), ("Green Valley Farmers Co-op", 0.28),
             ("Prime Labels and Prints", -0.04)],
    "2002": [("Input CGST", 0.4), ("Input SGST", 0.4), ("Input IGST", 0.2)],
    "5301": [("TDS Payable", 0.45), ("PF and ESI Payable", 0.35), ("Professional Tax Payable", 0.2)],
}
SPLIT_GROUP = {"2002": ["Current Liabilities", "Duties & Taxes"]}  # GST input credit sits in Duties & Taxes (a debit balance in a liability group)


def tally_ledgers(tb):
    """Ledger list: party-wise debtors and creditors, GST and statutory ledgers split, Tally names and groups."""
    out = []
    for _, r in tb.iterrows():
        g = str(r["GL Code"])
        path = SPLIT_GROUP.get(g) or DIRECT.get(g) or TALLY_GROUP.get(r["Line"], ["Current Liabilities" if r["CY Closing"] < 0 else "Current Assets"])
        if g == "3103":
            path = []  # Profit & Loss A/c is a ledger of its own at the bottom of a Tally trial balance
        if g == "5002":
            path = ["Loans (Liability)", "Secured Loans"]
        if r["Line"] == "BS_CASH":
            path = ["Current Assets", "Cash-in-Hand" if "cash" in r["GL Name"].lower() else "Bank Accounts"]
        if r["Line"] == "BS_PPE":
            path = ["Fixed Assets", r["GL Name"].split(" - ")[0]]
        name = RENAME.get(g, r["GL Name"])
        parts = PARTIES.get(g, [(name, 1.0)])
        for i, (nm, sh) in enumerate(parts):
            row = {"Ledger": nm, "Path": path, "GL": g, "Line": r["Line"]}
            for y in ("CY", "PY"):
                o_, _, _, k_ = COLS[y]
                if len(parts) == 1:
                    o, k = r[o_], r[k_]
                elif i < len(parts) - 1:
                    o, k = r2(r[o_] * sh), r2(r[k_] * sh)
                else:  # the last party takes the rounding so the parties add up to the GL exactly
                    o = r2(r[o_] - sum(r2(r[o_] * s) for _, s in parts[:-1]))
                    k = r2(r[k_] - sum(r2(r[k_] * s) for _, s in parts[:-1]))
                d, c = gross(r["Line"], o, k)
                row[y] = (r2(o), d, c, r2(k))
            out.append(row)
    return out


def tally_tree(ledgers, year):
    """Rows of a Tally 'detailed' trial balance in Tally's order: group rows (with totals) followed by their sub-groups and ledgers."""
    tree = {}
    for lg in ledgers:
        node = tree
        for p in lg["Path"]:
            node = node.setdefault(p, {})
        node.setdefault("__ledgers__", []).append(lg)

    def total(node):
        t = [0.0] * 4
        for k, v in node.items():
            if k == "__ledgers__":
                for lg in v:
                    t = [a + b for a, b in zip(t, lg[year])]
            else:
                t = [a + b for a, b in zip(t, total(v))]
        return t
    rows = []

    def walk(node, depth):
        for lg in node.get("__ledgers__", []):
            rows.append((depth, lg["Ledger"], lg[year], False))
        for k in sorted((k for k in node if k != "__ledgers__"), key=lambda k: TOP_ORDER.index(k) if k in TOP_ORDER else 99 + len(k)):
            rows.append((depth, k, [r2(x) for x in total(node[k])], True))
            walk(node[k], depth + 1)
    for k in [k for k in TOP_ORDER if k in tree] + [k for k in tree if k not in TOP_ORDER and k != "__ledgers__"]:
        rows.append((0, k, [r2(x) for x in total(tree[k])], True))
        walk(tree[k], 1)
    for lg in tree.get("__ledgers__", []):
        rows.append((0, lg["Ledger"], lg[year], False))
    return rows


def _tally_head(ws, spec, title, period, cols):
    thin = Side(style="thin", color="999999")
    ws.cell(1, 1, spec["name"]).font = Font(bold=True, size=13)
    ws.cell(2, 1, spec["office"])
    ws.cell(3, 1, f"CIN: {spec['cin']}")
    ws.cell(4, 1, title).font = Font(bold=True)
    ws.cell(5, 1, period)
    ws.cell(7, 1, "Particulars").font = Font(bold=True)
    j = 2
    for top in cols:
        ws.cell(7, j, top).font = Font(bold=True)
        ws.merge_cells(start_row=7, start_column=j, end_row=7, end_column=j + 1)
        ws.cell(7, j).alignment = Alignment(horizontal="center")
        ws.cell(8, j, "Debit").font = Font(bold=True)
        ws.cell(8, j + 1, "Credit").font = Font(bold=True)
        j += 2
    for c in range(1, j):
        ws.cell(8, c).border = Border(bottom=thin)
    ws.column_dimensions["A"].width = 46
    for c in range(2, j):
        ws.column_dimensions[get_column_letter(c)].width = 16
    return 9


def _drcr(v):
    return (r2(v), None) if v > 0.004 else ((None, r2(-v)) if v < -0.004 else (None, None))


def tally_detailed(ledgers, spec, path):
    """Tally Prime: Display More Reports > Trial Balance, Detailed (Alt+F5), Opening + Transactions + Closing, exported to Excel."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Trial Balance"
    y = YEARS["CY"]
    r = _tally_head(ws, spec, "Trial Balance", f"{y[1]} to {y[2]}", ["Opening Balance", "Transactions", "Closing Balance"])
    tot = [0.0] * 6
    for depth, name, (o, d, c, k), is_group in tally_tree(ledgers, "CY"):
        cell = ws.cell(r, 1, name)
        cell.alignment = Alignment(indent=depth * 2)
        cell.font = Font(bold=is_group, italic=not is_group)
        vals = [*_drcr(o), d or None, c or None, *_drcr(k)]
        for j, v in enumerate(vals, 2):
            if v is not None:
                ws.cell(r, j, v).number_format = "#,##,##0.00"
                ws.cell(r, j).font = Font(bold=is_group)
        if depth == 0:
            tot = [a + (b or 0) for a, b in zip(tot, vals)]
        r += 1
    ws.cell(r, 1, "Grand Total").font = Font(bold=True)
    for j, v in enumerate(tot, 2):
        ws.cell(r, j, r2(v)).number_format = "#,##,##0.00"
        ws.cell(r, j).font = Font(bold=True)
    wb.save(path)


def tally_ledgerwise(ledgers, spec, path):
    """Tally Prime: Trial Balance, Ledger-wise (F5), closing balance only, previous year - no groups, no codes."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Trial Balance"
    y = YEARS["PY"]
    r = _tally_head(ws, spec, "Trial Balance (Ledger-wise)", f"{y[1]} to {y[2]}", ["Closing Balance"])
    dr = cr = 0.0
    for lg in sorted(ledgers, key=lambda x: x["Ledger"].lower()):
        k = lg["PY"][3]
        if abs(k) < 0.005:
            continue
        ws.cell(r, 1, lg["Ledger"])
        a, b = _drcr(k)
        if a:
            ws.cell(r, 2, a).number_format = "#,##,##0.00"
            dr += a
        if b:
            ws.cell(r, 3, b).number_format = "#,##,##0.00"
            cr += b
        r += 1
    ws.cell(r, 1, "Grand Total").font = Font(bold=True)
    ws.cell(r, 2, r2(dr)).number_format = "#,##,##0.00"
    ws.cell(r, 3, r2(cr)).number_format = "#,##,##0.00"
    wb.save(path)


def tally_csv(ledgers, path):
    """Same CY data as a plain CSV export with Indian-format text amounts and Dr / Cr written after the number."""
    def ind(v):
        s = f"{abs(v):.2f}"
        whole, dec = s.split(".")
        if len(whole) > 3:
            head, tail = whole[:-3], whole[-3:]
            head = ",".join([head[max(i - 2, 0):i] for i in range(len(head), 0, -2)][::-1])
            whole = head + "," + tail
        return f"{whole}.{dec} {'Dr' if v > 0 else 'Cr'}" if abs(v) >= 0.005 else ""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Particulars", "Under", "Opening Balance", "Debit", "Credit", "Closing Balance"])
    for lg in ledgers:
        o, d, c, k = lg["CY"]
        w.writerow([lg["Ledger"], (lg["Path"] or ["Primary"])[-1], ind(o), f"{d:.2f}" if d else "", f"{c:.2f}" if c else "", ind(k)])
    path.write_text(buf.getvalue(), encoding="utf-8-sig")


# ---------------------------------------------------------------- answer key
def answer_key(spec, pack, cfg, rows, path, traps, steps, code_label):
    pack = {k: v.copy() for k, v in pack.items()}
    pack["Adjustments"] = pack["Adjustments"].iloc[0:0]  # the raw files carry no audit adjustments
    R = build(pack, cfg)
    unit = spec["unit"]
    div = cfg["settings"]["units"][unit]
    leaves = {x["id"]: x for x in cfg["master"]["leaves"]}
    mp = pack["Mapping"]
    gl_map = {str(a): (b, c) for a, b, c in zip(mp["GL Code"], mp["Map ID"], mp.get("Line Code", mp["Map ID"]))} if len(mp) else {}
    wb = Workbook()
    ws = wb.active
    ws.title = "How to test"
    ws.column_dimensions["A"].width = 120
    ws.cell(1, 1, f"{spec['name']} - test kit ({'SAP' if spec['tb_format'] == 'sap' else 'Tally'})").font = Font(bold=True, size=13)
    ws.cell(2, 1, "Fictitious company. Every figure below was produced from the same data as the files, so the app must give exactly these answers.")
    r = 4
    for t in ["STEPS"] + steps + ["", "WHAT EACH FILE TESTS (deliberate traps)"] + traps:
        c = ws.cell(r, 1, t)
        c.alignment = Alignment(wrap_text=True)
        if t in ("STEPS", "WHAT EACH FILE TESTS (deliberate traps)"):
            c.font = Font(bold=True, color="1F3A8A")
        r += 1

    ks = wb.create_sheet("Expected figures")
    ks.append([f"Figure (in {unit}, as the statements print)", "FY 2025-26", "FY 2024-25"])
    for c in ks[1]:
        c.font = Font(bold=True)
    for key in ("BS", "PL"):
        st = R.statements[key]
        for row in st["rows"]:
            if row.get("kind") in ("total", "line") and isinstance(row.get("CY"), (int, float)):
                ks.append([("    " if row["kind"] == "line" else "") + row["label"], r2(row["CY"]), r2(row.get("PY") or 0)])
    ks.append([])
    o_cy = sum(1 for x in rows)
    ks.append(["Ledgers / GL accounts after import", o_cy, ""])
    ks.append(["Closing balances net to (both years)", 0, 0])
    ks.column_dimensions["A"].width = 60
    ks.column_dimensions["B"].width = 16
    ks.column_dimensions["C"].width = 16
    for row in ks.iter_rows(min_row=2, min_col=2, max_col=3):
        for c in row:
            c.number_format = "#,##0.00"

    ms = wb.create_sheet("Correct mapping")
    ms.append([code_label, "Name in the file", "Group in the file", "Statement line (Map ID)", "Note row", "Closing FY 2025-26 (Rs)", "Closing FY 2024-25 (Rs)"])
    for c in ms[1]:
        c.font = Font(bold=True)
    for x in rows:
        mid = gl_map.get(str(x["GL"]), ("", ""))[0]
        lf = leaves.get(mid, {})
        ms.append([x["code"], x["name"], x.get("group", ""), f"{lf.get('line_code', '')} ({mid})", lf.get("row", ""), x["CY"], x["PY"]])
    for j, w in enumerate([16, 46, 30, 30, 50, 20, 20], 1):
        ms.column_dimensions[get_column_letter(j)].width = w
    for row in ms.iter_rows(min_row=2, min_col=6, max_col=7):
        for c in row:
            c.number_format = "#,##,##0.00"
    ms.freeze_panes = "C2"
    _ = div
    wb.save(path)
    return R


def main(out=None):
    cfg = load_config()
    out = Path(out) if out else ROOT / "sample_data" / "ERP test kit"
    out.mkdir(parents=True, exist_ok=True)

    # ---- SAP company
    pack, tb, gls = base_rows(SAP, cfg)
    kit = out / SAP["kit"]
    kit.mkdir(exist_ok=True)
    sap_s_alr(tb, SAP, kit / "1 SAP S_ALR_87012277 GL balances FY2025-26 (company codes 1000 and 2000).xlsx")
    sap_fiori(tb, kit / "2 SAP Fiori Trial Balance FY2024-25.xlsx")
    sap_text(tb, SAP, kit / "3 SAP local file (unconverted text) FY2025-26.txt")
    (kit / "0 Company master (optional - import via Master import template).xlsx").write_bytes(company_workbook(pack, cfg))
    rows = [{"GL": r["GL Code"], "code": r["GL Code"].lstrip("0"), "name": r["GL Name"].upper(), "group": "", "CY": r2(r["CY Closing"]),
             "PY": r2(r["PY Closing"])} for _, r in tb.iterrows()]
    steps = ["1. Start screen > Create company > 'Existing company - first time in this app'. Name 'Sahyadri Precision Castings Limited', "
             "year end 31-03-2026, unit Crores, Public Limited.",
             "2. Import data > Trial balance from ERP file > file 1 (FY 2025-26). The heading row (row 7) should be found by itself.",
             "3. Check the column tags: CoCd = Company Code, G/L Acct = GL Code, Long Text = GL Name, Balance Carryforward = Opening, "
             "Debit / Credit rept. period = Period Dr / Cr, Accumulated balance = Closing. Keep only company code 1000.",
             "4. Tick 'Remove leading zeros from GL codes' (file 2 has the same accounts without the zeros). Check > Import.",
             "5. Import file 2 as 'Previous year' (Starting / Debit / Credit / Ending Balance). Credits are negative in this file - that is fine.",
             "6. Trial balance: both years net to zero, no continuity breaks except retained earnings (last year's profit moved in - expected).",
             "7. Map TB > Run auto-mapping. Compare with the 'Correct mapping' sheet; fix the rest. Then compare the statements with 'Expected figures'.",
             "Optional: file 3 is file 1 saved as SAP 'unconverted' text (pipes, 1.234,56- numbers) - import it instead of file 1; results must be identical."]
    traps = ["File 1: five title rows above the heading; '*' account-class subtotal rows; '**' company-code totals; '***' grand total; "
             "a second company code 2000 (branch) that must be left out; 10-digit account numbers with leading zeros.",
             "File 2: Fiori layout with different column names; account numbers without leading zeros; credit movements shown as negative numbers.",
             "File 3: text file with | separators, European numbers (1.234.567,89) and minus signs after the number (1.234,56-).",
             "Both years: P&L accounts start the year at zero and last year's profit sits in retained earnings - the continuity check should explain it.",
             "Accumulated depreciation has its own accounts - the app should pair each with its gross block."]
    answer_key(SAP, pack, cfg, rows, kit / "Answer key - expected results and correct mapping.xlsx", traps, steps, "G/L account")

    # ---- Tally company
    pack, tb, gls = base_rows(TALLY, cfg)
    kit = out / TALLY["kit"]
    kit.mkdir(exist_ok=True)
    led = tally_ledgers(tb)
    tally_detailed(led, TALLY, kit / "1 Tally Prime Trial Balance 2025-26 (detailed, with groups).xlsx")
    tally_ledgerwise(led, TALLY, kit / "2 Tally Prime Trial Balance 2024-25 (ledger-wise, closing only).xlsx")
    tally_csv(led, kit / "3 Tally ledger list 2025-26 with Under column (CSV).csv")
    (kit / "0 Company master (optional - import via Master import template).xlsx").write_bytes(company_workbook(pack, cfg))
    rows = [{"GL": x["GL"], "code": "(no code - ledger name)", "name": x["Ledger"], "group": " > ".join(x["Path"]) or "Primary",
             "CY": x["CY"][3], "PY": x["PY"][3]} for x in led]
    steps = ["1. Start screen > Create company > 'Existing company - first time in this app'. Name 'Kaveri Agro Foods Private Limited', "
             "year end 31-03-2026, unit Lakhs, Private Limited.",
             "2. Import data > Trial balance from ERP file > file 1 (FY 2025-26). Heading: rows 7-8 (two-row heading: Opening / Transactions / "
             "Closing, each with Debit and Credit).",
             "3. Particulars = GL Name (Tally has no codes - the ledger name becomes the code). Check > Import.",
             "4. The group rows (Current Assets, Sundry Debtors ...) and Grand Total must NOT be imported as ledgers - only the ledgers, each "
             "with its group. Expected count is on 'Expected figures'.",
             "5. Import file 2 as 'Previous year' (ledger-wise, closing Debit / Credit only).",
             "6. Map TB > Run auto-mapping (the group names help). Compare with 'Correct mapping' and 'Expected figures'.",
             "Optional: file 3 is the same CY data as a CSV with an 'Under' (group) column and amounts written '1,23,456.00 Dr'."]
    traps = ["File 1: company name and address above the table; two-row heading with merged cells; group and sub-group rows with totals "
             "(Current Liabilities > Sundry Creditors > Sundry Creditors - MSME > parties); 'Grand Total'; Indian number format.",
             "Party ledgers: 'Annapoorna Retail LLP' (a debtor) has a CREDIT balance and 'Prime Labels and Prints' (a creditor) a DEBIT balance - "
             "the app should flag both as balances on the wrong side for reclassification.",
             "Input CGST / SGST / IGST sit in 'Duties & Taxes' (a liability group) with debit balances - they are assets.",
             "'Profit & Loss A/c' is a ledger on its own (no group): it holds the accumulated profit at the start of the year.",
             "File 2: previous year, ledger-wise, closing balance only - no groups, no opening, no movements; ledgers with nil balance left out.",
             "File 3: CSV, 'Dr' / 'Cr' written after the amount, Indian grouping (1,23,456.00)."]
    answer_key(TALLY, pack, cfg, rows, kit / "Answer key - expected results and correct mapping.xlsx", traps, steps, "Ledger")
    print("written", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
