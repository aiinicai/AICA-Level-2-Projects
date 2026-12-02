"""
CMA data workbook (Forms II-VI, ratios and module-specific sheets).
Subtotals in Forms II and III are live Excel formulas so the banker / CA
can change an input and see the effect.
"""
from datetime import date
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as L

from .heads import derive, mpbf, funds_flow, RATIO_ROWS, HEAD_LABEL
from .branding import prepared_by

NAVY = "1F3864"
HDR_FILL = PatternFill("solid", fgColor=NAVY)
SUB_FILL = PatternFill("solid", fgColor="D9E1F2")
TOT_FILL = PatternFill("solid", fgColor="F2F2F2")
ACT_FILL = PatternFill("solid", fgColor="E2EFDA")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
NUM = '#,##0.00;[Red](#,##0.00);"-"'
FLAG_COLORS = {"HIGH": "C00000", "MEDIUM": "C65911", "LOW": "806000", "INFO": "2F5597", "OK": "375623"}


class Sheet:
    def __init__(self, wb, title, heading, subtitle=None, first=False):
        self.ws = wb.active if first else wb.create_sheet(title)
        self.ws.title = title
        self.ws["A1"] = heading
        self.ws["A1"].font = Font(bold=True, size=13, color=NAVY)
        if subtitle:
            self.ws["A2"] = subtitle
            self.ws["A2"].font = Font(italic=True, size=9, color="595959")
        self.r = 4
        self.ws.sheet_view.showGridLines = False

    def header(self, cols, widths=None):
        for j, c in enumerate(cols):
            cell = self.ws.cell(row=self.r, column=1 + j, value=c)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = HDR_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = BOX
        self.ws.row_dimensions[self.r].height = 30
        if widths:
            for j, w in enumerate(widths):
                self.ws.column_dimensions[L(1 + j)].width = w
        self.r += 1

    def row(self, label, values, style=None, fmt=NUM, sno=None):
        ws = self.ws
        off = 1
        if sno is not None:
            ws.cell(row=self.r, column=1, value=sno).border = BOX
            off = 2
        lc = ws.cell(row=self.r, column=off, value=label)
        lc.border = BOX
        for j, v in enumerate(values):
            c = ws.cell(row=self.r, column=off + 1 + j, value=v)
            c.number_format = fmt
            c.border = BOX
            c.alignment = Alignment(horizontal="right")
            if style == "total":
                c.font = Font(bold=True)
                c.fill = TOT_FILL
        if style == "total":
            lc.font = Font(bold=True)
            lc.fill = TOT_FILL
        elif style == "section":
            lc.font = Font(bold=True, color=NAVY)
            for j in range(len(values) + 1):
                ws.cell(row=self.r, column=off + j).fill = SUB_FILL
        self.r += 1
        return self.r - 1

    def blank(self, n=1):
        self.r += n

    def note(self, text, color="595959", bold=False):
        c = self.ws.cell(row=self.r, column=1, value=text)
        c.font = Font(italic=not bold, bold=bold, size=9, color=color)
        self.r += 1


def _year_header(labels, kinds):
    return [f"{l}\n{k}" for l, k in zip(labels, kinds)]


def form_ii(wb, labels, kinds, st, opening_stocks=None):
    """opening_stocks: optional opening stock of the FIRST year (list with one value) - later years use the
    previous year's closing stock. Purchases are shown as consumption + closing stock - opening stock."""
    s = Sheet(wb, "Form II - Operating", "FORM II - OPERATING STATEMENT", "Rs. in lakhs")
    s.header(["S.No", "Particulars"] + _year_header(labels, kinds), [6, 48] + [15] * len(labels))
    n = len(st)
    cols = [L(3 + j) for j in range(n)]
    v = lambda k: [x.get(k, 0) for x in st]
    rows = {}
    rows["sales"] = s.row("Net Sales", v("sales"), sno=1)
    rows["oi"] = s.row("Other Income", v("other_income"), sno=2)
    rows["ti"] = s.row("Total Income (1+2)", [f"={c}{rows['sales']}+{c}{rows['oi']}" for c in cols], "total", sno=3)
    s.row("Cost of Sales / Direct Costs", [""] * n, "section")
    opening = []
    for j in range(n):
        if j > 0:
            opening.append(st[j - 1].get("inventory", 0))
        elif opening_stocks and opening_stocks[0] is not None:
            opening.append(opening_stocks[0])
        else:
            opening.append(None)
    purchases = [(x.get("raw_material", 0) + x.get("inventory", 0) - o) if o is not None else ""
                 for x, o in zip(st, opening)]
    rows["os"] = s.row("Opening stock", [o if o is not None else "" for o in opening], sno="4a(i)")
    rows["pu"] = s.row("Add: Purchases", purchases, sno="4a(ii)")
    rows["cs"] = s.row("Less: Closing stock", v("inventory"), sno="4a(iii)")
    rows["rm"] = s.row("Raw Material / Purchases Consumed",
                       [f"={c}{rows['os']}+{c}{rows['pu']}-{c}{rows['cs']}" if opening[j] is not None
                        else st[j].get("raw_material", 0) for j, c in enumerate(cols)], sno="4a")
    rows["pf"] = s.row("Power & Fuel", v("power_fuel"), sno="4b")
    rows["wg"] = s.row("Wages & Salaries", v("wages"), sno="4c")
    rows["om"] = s.row("Other Direct Expenses", v("other_mfg_exp"), sno="4d")
    rows["dc"] = s.row("Total Direct Cost", [f"=SUM({c}{rows['rm']}:{c}{rows['om']})" for c in cols], "total", sno=5)
    rows["ad"] = s.row("Administrative, Selling & Other Expenses", v("admin_selling_exp"), sno=6)
    rows["pbdit"] = s.row("PBDIT (3-5-6)", [f"={c}{rows['ti']}-{c}{rows['dc']}-{c}{rows['ad']}" for c in cols],
                          "total", sno=7)
    rows["dep"] = s.row("Depreciation & Amortisation", v("depreciation"), sno=8)
    rows["pbit"] = s.row("PBIT (7-8)", [f"={c}{rows['pbdit']}-{c}{rows['dep']}" for c in cols], "total", sno=9)
    rows["int"] = s.row("Interest & Finance Charges", v("interest"), sno=10)
    rows["pbt"] = s.row("Profit Before Tax (9-10)", [f"={c}{rows['pbit']}-{c}{rows['int']}" for c in cols],
                        "total", sno=11)
    rows["tax"] = s.row("Provision for Tax", v("tax"), sno=12)
    rows["pat"] = s.row("Net Profit After Tax (11-12)", [f"={c}{rows['pbt']}-{c}{rows['tax']}" for c in cols],
                        "total", sno=13)
    s.row("Cash Accruals (PAT + Depreciation)", [f"={c}{rows['pat']}+{c}{rows['dep']}" for c in cols],
          "total", sno=14)
    s.row("PBDIT Margin %", [f"=IF({c}{rows['sales']}=0,0,{c}{rows['pbdit']}/{c}{rows['sales']}*100)" for c in cols],
          sno=15)
    s.row("PAT Margin %", [f"=IF({c}{rows['sales']}=0,0,{c}{rows['pat']}/{c}{rows['sales']}*100)" for c in cols],
          sno=16)
    s.row("Sales Growth %", [""] + [f"=IF({cols[j - 1]}{rows['sales']}=0,0,({c}{rows['sales']}/"
                                    f"{cols[j - 1]}{rows['sales']}-1)*100)" for j, c in enumerate(cols) if j > 0],
          sno=17)
    _shade_actuals(s.ws, kinds, 3, 5, s.r - 1)
    s.ws.freeze_panes = "C5"


def form_iii(wb, labels, kinds, st):
    s = Sheet(wb, "Form III - Balance Sheet", "FORM III - ANALYSIS OF BALANCE SHEET", "Rs. in lakhs")
    s.header(["S.No", "Particulars"] + _year_header(labels, kinds), [6, 48] + [15] * len(labels))
    n = len(st)
    cols = [L(3 + j) for j in range(n)]
    v = lambda k: [x.get(k, 0) for x in st]
    R = {}
    s.row("LIABILITIES", [""] * n, "section")
    s.row("Current Liabilities", [""] * n, "section")
    R["bank"] = s.row("Short-term Bank Borrowings (CC / OD)", v("bank_borrowings_wc"), sno=1)
    R["cred"] = s.row("Sundry Creditors (Trade)", v("creditors"), sno=2)
    R["cm"] = s.row("Instalments of Term Loans due within 1 year", v("current_maturities"), sno=3)
    R["ocl"] = s.row("Other Current Liabilities & Provisions", v("other_current_liab"), sno=4)
    R["tcl"] = s.row("Total Current Liabilities", [f"=SUM({c}{R['bank']}:{c}{R['ocl']})" for c in cols], "total", sno=5)
    s.row("Term Liabilities", [""] * n, "section")
    R["tl"] = s.row("Term Loans (excl. current maturities)", v("term_loans"), sno=6)
    R["usl"] = s.row("Unsecured Loans (Promoters / Quasi-equity)", v("unsecured_loans"), sno=7)
    R["olt"] = s.row("Other Long-term Liabilities", v("other_lt_liab"), sno=8)
    R["ttl"] = s.row("Total Term Liabilities", [f"=SUM({c}{R['tl']}:{c}{R['olt']})" for c in cols], "total", sno=9)
    R["tol"] = s.row("Total Outside Liabilities (5+9)", [f"={c}{R['tcl']}+{c}{R['ttl']}" for c in cols], "total", sno=10)
    s.row("Net Worth", [""] * n, "section")
    R["cap"] = s.row("Share / Partners' / Proprietor's Capital", v("share_capital"), sno=11)
    R["res"] = s.row("Reserves & Surplus", v("reserves"), sno=12)
    R["tnw"] = s.row("Tangible Net Worth (11+12)", [f"={c}{R['cap']}+{c}{R['res']}" for c in cols], "total", sno=13)
    R["tlb"] = s.row("TOTAL LIABILITIES (10+13)", [f"={c}{R['tol']}+{c}{R['tnw']}" for c in cols], "total", sno=14)
    s.blank()
    s.row("ASSETS", [""] * n, "section")
    s.row("Current Assets", [""] * n, "section")
    R["cash"] = s.row("Cash & Bank Balances", v("cash_bank"), sno=15)
    R["rec"] = s.row("Receivables (Sundry Debtors)", v("receivables"), sno=16)
    R["inv"] = s.row("Inventory", v("inventory"), sno=17)
    R["oca"] = s.row("Other Current Assets / Loans & Advances", v("other_current_assets"), sno=18)
    R["tca"] = s.row("Total Current Assets", [f"=SUM({c}{R['cash']}:{c}{R['oca']})" for c in cols], "total", sno=19)
    R["nfa"] = s.row("Net Fixed Assets", v("net_fixed_assets"), sno=20)
    R["invt"] = s.row("Investments", v("investments"), sno=21)
    R["onca"] = s.row("Other Non-current Assets", v("other_nca"), sno=22)
    R["ta"] = s.row("TOTAL ASSETS", [f"={c}{R['tca']}+SUM({c}{R['nfa']}:{c}{R['onca']})" for c in cols], "total", sno=23)
    s.blank()
    s.row("Check: Total Assets - Total Liabilities (should be 0)",
          [f"=ROUND({c}{R['ta']}-{c}{R['tlb']},2)" for c in cols], "total")
    s.row("Net Working Capital (19-5)", [f"={c}{R['tca']}-{c}{R['tcl']}" for c in cols], "total")
    s.row("Current Ratio (19/5)", [f"=IF({c}{R['tcl']}=0,0,{c}{R['tca']}/{c}{R['tcl']})" for c in cols])
    s.row("TOL / TNW (10/13)", [f"=IF({c}{R['tnw']}=0,0,{c}{R['tol']}/{c}{R['tnw']})" for c in cols])
    _shade_actuals(s.ws, kinds, 3, 5, s.r - 1)
    s.ws.freeze_panes = "C5"


def form_iv(wb, labels, kinds, st):
    s = Sheet(wb, "Form IV - CA & CL", "FORM IV - COMPARATIVE STATEMENT OF CURRENT ASSETS & CURRENT LIABILITIES",
              "Rs. in lakhs; holding levels in days")
    s.header(["S.No", "Particulars"] + _year_header(labels, kinds), [6, 48] + [15] * len(labels))
    ds = [derive(x) for x in st]
    v = lambda k: [x.get(k, 0) for x in st]
    dd = lambda k: [d[k] or 0 for d in ds]
    s.row("CURRENT ASSETS", [""] * len(st), "section")
    s.row("Inventory - amount", v("inventory"), sno=1)
    s.row("   holding (days of direct cost)", dd("inventory_days"), fmt="0", sno="")
    s.row("Receivables - amount", v("receivables"), sno=2)
    s.row("   collection period (days of sales)", dd("debtor_days"), fmt="0", sno="")
    s.row("Cash & Bank", v("cash_bank"), sno=3)
    s.row("Other Current Assets", v("other_current_assets"), sno=4)
    s.row("Total Current Assets", [d["tca"] for d in ds], "total", sno=5)
    s.row("CURRENT LIABILITIES (other than bank borrowings)", [""] * len(st), "section")
    s.row("Sundry Creditors - amount", v("creditors"), sno=6)
    s.row("   payment period (days of purchases)", dd("creditor_days"), fmt="0", sno="")
    s.row("Instalments of Term Loans due within 1 year", v("current_maturities"), sno=7)
    s.row("Other Current Liabilities", v("other_current_liab"), sno=8)
    s.row("Total Other Current Liabilities (OCL)", [d["ocl"] for d in ds], "total", sno=9)
    _shade_actuals(s.ws, kinds, 3, 5, s.r - 1)


def form_v(wb, labels, kinds, st, turnover=None):
    s = Sheet(wb, "Form V - MPBF", "FORM V - COMPUTATION OF MAXIMUM PERMISSIBLE BANK FINANCE (MPBF)",
              "Second Method of Lending (Tandon Committee); Rs. in lakhs")
    s.header(["S.No", "Particulars"] + _year_header(labels, kinds), [6, 60] + [15] * len(labels))
    ms = [mpbf(x) for x in st]
    g = lambda k: [m[k] for m in ms]
    s.row("Total Current Assets", g("tca"), sno=1)
    s.row("Other Current Liabilities (other than bank borrowings)", g("ocl"), sno=2)
    s.row("Working Capital Gap (1-2)", g("wcg"), "total", sno=3)
    s.row("Minimum stipulated NWC (25% of total current assets)", g("min_nwc"), sno=4)
    s.row("Actual / Projected NWC", g("actual_nwc"), sno=5)
    s.row("Item 3 minus Item 4", g("item7"), sno=6)
    s.row("Item 3 minus Item 5", g("item8"), sno=7)
    s.row("Maximum Permissible Bank Finance (lower of 6 and 7)", g("mpbf"), "total", sno=8)
    s.row("Bank borrowings as per balance sheet", [x.get("bank_borrowings_wc", 0) for x in st], sno=9)
    s.row("Excess borrowing / (shortfall in NWC)", g("excess_borrowing"), sno=10)
    _shade_actuals(s.ws, kinds, 3, 5, s.r - 1)
    if turnover:
        s.blank()
        s.note("TURNOVER METHOD (Nayak Committee) - on projected turnover", NAVY, True)
        s.header(["S.No", "Particulars", "Rs. lakhs"])
        s.row("Projected turnover", [turnover["projected_sales"]], sno=1)
        s.row("Working capital requirement (25% of turnover)", [turnover["wc_requirement"]], sno=2)
        s.row("Minimum margin (5% of turnover)", [turnover["min_margin"]], sno=3)
        s.row("Actual / projected NWC", [turnover["actual_nwc"]], sno=4)
        s.row("Item 2 minus Item 3 (20% of turnover)", [turnover["twenty_pct"]], sno=5)
        s.row("Item 2 minus Item 4", [turnover["req_less_nwc"]], sno=6)
        s.row("Permissible bank finance (lower of 5 and 6)", [turnover["eligible"]], "total", sno=7)
        s.note("RBI: working capital limits of MSE units up to Rs. 5 crore are computed on minimum 20% of "
               "projected turnover (Nayak Committee); where the borrower's NWC exceeds 5%, banks reduce the "
               "limit to 25% of turnover less NWC.")


def form_vi(wb, labels, kinds, st):
    if len(st) < 2:
        return
    s = Sheet(wb, "Form VI - Funds Flow", "FORM VI - FUNDS FLOW STATEMENT", "Rs. in lakhs")
    hdr = labels[1:]
    s.header(["S.No", "Particulars"] + _year_header(hdr, kinds[1:]), [6, 50] + [15] * len(hdr))
    ffs = [funds_flow(st[i - 1], st[i]) for i in range(1, len(st))]
    keys_src = list(dict.fromkeys(k for f in ffs for k in f["sources"]))
    keys_use = list(dict.fromkeys(k for f in ffs for k in f["uses"]))
    s.row("LONG-TERM SOURCES", [""] * len(ffs), "section")
    for i, k in enumerate(keys_src, 1):
        s.row(k, [f["sources"].get(k, 0) for f in ffs], sno=f"S{i}")
    s.row("Total Long-term Sources", [sum(f["sources"].values()) for f in ffs], "total")
    s.row("LONG-TERM USES", [""] * len(ffs), "section")
    for i, k in enumerate(keys_use, 1):
        s.row(k, [f["uses"].get(k, 0) for f in ffs], sno=f"U{i}")
    s.row("Total Long-term Uses", [sum(f["uses"].values()) for f in ffs], "total")
    s.row("Long-term Surplus / (Deficit)", [f["lt_surplus"] for f in ffs], "total")
    s.row("Increase / (Decrease) in Current Assets", [f["increase_tca"] for f in ffs])
    s.row("Increase / (Decrease) in Current Liabilities other than bank", [f["increase_ocl"] for f in ffs])
    s.row("Increase / (Decrease) in Bank Borrowings", [f["increase_bank"] for f in ffs])
    s.row("Increase / (Decrease) in NWC", [f["increase_nwc"] for f in ffs], "total")
    s.note("A long-term deficit financed by short-term funds indicates possible diversion of working capital.")


def ratios(wb, labels, kinds, st, extra_rows=None):
    s = Sheet(wb, "Key Ratios", "KEY FINANCIAL RATIOS")
    s.header(["Ratio"] + _year_header(labels, kinds), [46] + [15] * len(labels))
    ds = [derive(x) for x in st]
    for key, label, pat in RATIO_ROWS:
        s.row(label, [d[key] if d[key] is not None else "-" for d in ds], fmt="0.00")
    for label, vals in (extra_rows or []):
        s.row(label, vals, fmt="0.00")
    s.blank()
    s.note("Benchmarks commonly used by banks: Current ratio >= 1.33, TOL/TNW <= 3-4, DSCR >= 1.25 (average), "
           "Interest coverage >= 2.")


def flags_sheet(wb, flags, title="Red Flags & Observations"):
    s = Sheet(wb, "Red Flags", title.upper(), "Automated checks against common bank benchmarks - "
                                               "to be reviewed by the CA / banker")
    s.header(["Severity", "Observation"], [12, 120])
    for sev, msg in flags:
        c1 = s.ws.cell(row=s.r, column=1, value=sev)
        c1.font = Font(bold=True, color=FLAG_COLORS.get(sev, "000000"))
        c2 = s.ws.cell(row=s.r, column=2, value=msg)
        c2.alignment = Alignment(wrap_text=True, vertical="top")
        c1.border = c2.border = BOX
        s.r += 1


def _shade_actuals(ws, kinds, first_col, first_row, last_row):
    for j, k in enumerate(kinds):
        if k == "Audited":
            ws.cell(row=first_row - 1, column=first_col + j).fill = PatternFill("solid", fgColor="375623")


def cover(wb, title, lines):
    s = Sheet(wb, "Summary", title, f"{prepared_by()} | CMA Assist | {date.today():%d-%b-%Y} | "
                                    "all amounts Rs. lakhs",
              first=True)
    s.ws.column_dimensions["A"].width = 48
    s.ws.column_dimensions["B"].width = 40
    for label, val in lines:
        if val is None:
            s.blank()
            s.note(label, NAVY, True)
            continue
        a = s.ws.cell(row=s.r, column=1, value=label)
        b = s.ws.cell(row=s.r, column=2, value=val)
        a.border = b.border = BOX
        if isinstance(val, float):
            b.number_format = "#,##0.00"
        b.alignment = Alignment(horizontal="right")
        s.r += 1
    s.blank()
    s.note("DISCLAIMER: Computer-generated draft based on the inputs and assumptions supplied. Figures and "
           "conclusions must be reviewed by a Chartered Accountant before submission to any bank.", "C00000")
    return s


# ------------------------------------------------------------------ public
def write_project_excel(path, r):
    p = r["inputs"]
    wb = Workbook()
    kinds = ["Projected"] * len(r["years"])
    cover(wb, f"PROJECT REPORT - CMA DATA: {p['business_name']}", [
        ("Business", p["business_name"]), ("Constitution", p["constitution"]), ("Activity", p["activity"]),
        ("Location", p["location"]),
        ("KEY RESULTS", None),
        ("Total project cost", round(r["project_cost"], 2)), ("Term loan", round(r["term_loan"], 2)),
        ("Promoter's contribution", round(r["promoter"], 2)),
        ("Average DSCR", round(r["avg_dscr"], 2) if r["avg_dscr"] else "-"),
        ("Minimum DSCR", round(r["min_dscr"], 2) if r["min_dscr"] else "-"),
        ("Project IRR (%)", round(r["irr"] * 100, 2) if r["irr"] is not None else "-"),
        (f"NPV @ {p['discount_rate']}% ", round(r["npv"], 2)),
        ("Payback period (years)", round(r["payback"], 2) if r["payback"] else "Beyond projection period"),
        ("Break-even (year 3, % of operating sales)",
         round(r["extra"][min(2, len(r['extra']) - 1)]["bep_pct"], 2)),
    ])
    # project cost and means
    s = Sheet(wb, "Cost & Means", "COST OF PROJECT AND MEANS OF FINANCE", "Rs. in lakhs")
    s.header(["Cost of Project", "Amount", "% of total"], [46, 16, 12])
    for k, v in r["cost_table"]:
        s.row(k, [v, v / r["project_cost"] * 100])
    s.row("TOTAL PROJECT COST", [r["project_cost"], 100], "total")
    s.blank()
    s.header(["Means of Finance", "Amount", "% of total"])
    for k, v in r["means_table"]:
        s.row(k, [v, v / r["project_cost"] * 100])
    s.row("TOTAL MEANS OF FINANCE", [r["project_cost"], 100], "total")
    s.blank()
    s.note("Margin money for working capital = 25% (or chosen margin) of the year-1 working capital gap.")

    # assumptions
    s = Sheet(wb, "Assumptions", "KEY ASSUMPTIONS")
    s.header(["Assumption", "Value"], [56, 30])
    from .project import PROJECT_FIELDS
    for group, fields in PROJECT_FIELDS:
        s.row(group, [""], "section")
        for key, label, _ in fields:
            c = s.ws.cell(row=s.r, column=1, value=label)
            d = s.ws.cell(row=s.r, column=2, value=p.get(key))
            c.border = d.border = BOX
            s.r += 1

    form_ii(wb, r["years"], kinds, r["statements"], opening_stocks=[0.0])
    form_iii(wb, r["years"], kinds, r["statements"])
    form_iv(wb, r["years"], kinds, r["statements"])
    form_v(wb, r["years"], kinds, r["statements"])
    form_vi(wb, r["years"], kinds, r["statements"])

    # DSCR & BEP
    s = Sheet(wb, "DSCR & BEP", "DEBT SERVICE COVERAGE RATIO AND BREAK-EVEN ANALYSIS", "Rs. in lakhs")
    s.header(["Particulars"] + r["years"], [46] + [14] * len(r["years"]))
    ex = r["extra"]
    s.row("Net profit after tax", [e["pat"] for e in ex])
    s.row("Add: Depreciation & amortisation", [e["dep"] + e["prelim_wo"] for e in ex])
    s.row("Add: Interest on term loan", [e["int_tl"] for e in ex])
    s.row("(A) Funds available for debt service", [e["pat"] + e["dep"] + e["prelim_wo"] + e["int_tl"] for e in ex],
          "total")
    s.row("Interest on term loan", [e["int_tl"] for e in ex])
    s.row("Principal repayment", [e["principal"] for e in ex])
    s.row("(B) Total debt service", [e["int_tl"] + e["principal"] for e in ex], "total")
    s.row("DSCR (A / B)", [e["dscr"] if e["dscr"] is not None else "-" for e in ex], "total", fmt="0.00")
    s.note(f"Average DSCR over repayment period: {r['avg_dscr']:.2f}" if r["avg_dscr"] else "Average DSCR: -",
           NAVY, True)
    s.blank()
    s.header(["Break-even analysis"] + r["years"])
    s.row("Capacity utilisation %", [e["utilisation"] for e in ex], fmt="0.0")
    s.row("Sales", [x["sales"] for x in r["statements"]])
    s.row("Variable costs", [e["variable_cost"] for e in ex])
    s.row("Contribution", [e["contribution"] for e in ex], "total")
    s.row("Fixed costs (incl. depreciation & interest)", [e["fixed_cost"] for e in ex])
    s.row("Break-even - % of operating sales", [e["bep_pct"] for e in ex], "total", fmt="0.00")
    s.row("Break-even - % of installed capacity", [e["bep_capacity"] for e in ex], fmt="0.00")
    s.row("Break-even sales (Rs. lakhs)", [e["bep_sales"] for e in ex])
    s.row("Cash break-even - % of operating sales", [e["cash_bep_pct"] for e in ex], fmt="0.00")

    # loan schedule
    s = Sheet(wb, "TL Repayment", "TERM LOAN REPAYMENT SCHEDULE",
              f"Rs. {r['term_loan']:.2f} lakhs @ {p['tl_rate']}% p.a., {p['tenure_years']} years incl. "
              f"{p['moratorium_months']} months moratorium; equal monthly principal")
    s.header(["Year", "Opening", "Interest", "Principal", "Closing"], [12, 15, 15, 15, 15])
    for row_ in r["schedule"]:
        s.row(f"Year {row_['year']}", [row_["opening"], row_["interest"], row_["principal"], row_["closing"]])
    s.row("TOTAL", ["", sum(x["interest"] for x in r["schedule"]), sum(x["principal"] for x in r["schedule"]), ""],
          "total")

    # depreciation
    s = Sheet(wb, "Depreciation", "DEPRECIATION SCHEDULE (WDV)", "Rs. in lakhs")
    blocks = ["Building", "Plant & Machinery", "Other assets"]
    s.header(["Year"] + [f"Dep - {b}" for b in blocks] + ["Total"] + [f"WDV - {b}" for b in blocks],
             [10] + [15] * 7)
    for d in r["dep_rows"]:
        s.row(f"Year {d['year']}", [d[b] for b in blocks] + [d["total"]] + [d[f"wdv_{b}"] for b in blocks])

    # IRR
    s = Sheet(wb, "IRR & Payback", "PROJECT IRR, NPV AND PAYBACK", "Rs. in lakhs")
    s.header(["Year", "Cash flow"], [20, 16])
    for i, cf in enumerate(r["cashflows"]):
        s.row("Year 0 (investment)" if i == 0 else f"Year {i}", [cf])
    s.note("Cash flow = PAT + depreciation + post-tax term-loan interest; final year includes residual value of "
           "fixed assets and release of working capital margin.")
    s.blank()
    s.row("Project IRR %", [r["irr"] * 100 if r["irr"] is not None else "-"], "total", fmt="0.00")
    s.row(f"NPV @ {p['discount_rate']}%", [r["npv"]], "total")
    s.row("Payback period (years)", [r["payback"] if r["payback"] else "-"], "total", fmt="0.00")

    ratios(wb, r["years"], kinds, r["statements"],
           [("DSCR (times)", [e["dscr"] if e["dscr"] is not None else "-" for e in r["extra"]])])
    flags_sheet(wb, r["flags"])
    wb.save(path)
    return path


def write_cc_excel(path, r, extraction=None):
    p = r["inputs"]
    wb = Workbook()
    cover(wb, f"CC RENEWAL / ENHANCEMENT - CMA DATA: {p['borrower_name']}", [
        ("Borrower", p["borrower_name"]), ("Constitution", p["constitution"]), ("Activity", p["activity"]),
        ("Bank / Branch", p["bank_name"] or "-"),
        ("ASSESSMENT", None),
        ("Existing CC limit", r["existing"]), ("Limit requested", r["requested"]),
        (f"Projected turnover ({r['labels'][-1]})", round(r["statements"][-1]["sales"], 2)),
        ("Eligible - Turnover method", round(r["turnover"]["eligible"], 2)),
        ("Eligible - MPBF Method II", round(r["mpbf"]["mpbf"], 2)),
        ("Method applied", r["method_used"]),
        ("Basis", r.get("method_note") or "As selected by the user"),
        ("RECOMMENDED LIMIT", r["recommended"]),
        ("Present drawing power", round(r["dp"]["total_dp"], 2) if r["dp"]["provided"] else "Not provided"),
    ])
    form_ii(wb, r["labels"], r["kinds"], r["statements"])
    form_iii(wb, r["labels"], r["kinds"], r["statements"])
    form_iv(wb, r["labels"], r["kinds"], r["statements"])
    form_v(wb, r["labels"], r["kinds"], r["statements"], r["turnover"])
    form_vi(wb, r["labels"], r["kinds"], r["statements"])
    ratios(wb, r["labels"], r["kinds"], r["statements"])

    dp = r["dp"]
    s = Sheet(wb, "Drawing Power", "DRAWING POWER CALCULATION", "Based on latest stock & book-debt statement; Rs. lakhs")
    s.header(["S.No", "Particulars", "Amount"], [6, 54, 16])
    s.row("Stock (paid + unpaid)", [dp["stock"]], sno=1)
    s.row("Less: Sundry creditors for goods", [dp["creditors"]], sno=2)
    s.row("Paid stock (1-2)", [dp["paid_stock"]], "total", sno=3)
    s.row(f"Less: Margin @ {p['stock_margin_pct']}%", [dp["paid_stock"] - dp["stock_dp"]], sno=4)
    s.row("DP on stock (3-4)", [dp["stock_dp"]], "total", sno=5)
    s.row("Eligible book debts (up to 90 days)", [dp["debtors_eligible"]], sno=6)
    s.row(f"Less: Margin @ {p['debtor_margin_pct']}%", [dp["debtors_eligible"] - dp["debtor_dp"]], sno=7)
    s.row("DP on book debts (6-7)", [dp["debtor_dp"]], "total", sno=8)
    s.row("TOTAL DRAWING POWER (5+8)", [dp["total_dp"]], "total", sno=9)
    s.row("Sanctioned / recommended limit", [dp["sanctioned"]], sno=10)
    s.row("Available for drawal (lower of 9 and 10)", [dp["available"]], "total", sno=11)
    s.row("Book debts above 90 days (excluded)", [dp["debtors_excluded"]], sno=12)

    flags_sheet(wb, r["flags"])
    if extraction:
        s = Sheet(wb, "Extraction Log", "EXTRACTION LOG - AUDITED REPORTS",
                  "Lines mapped to CMA heads and lines not mapped (review these)")
        s.header(["CMA head", "Source line", "Current yr", "Previous yr"], [34, 60, 14, 14])
        for h, lbl, c, pv in extraction.get("matched", []):
            s.row(HEAD_LABEL.get(h, h), [lbl, c if c is not None else "", pv if pv is not None else ""])
        s.blank()
        s.note("Lines NOT mapped (check whether any should be included):", "C00000", True)
        for u in extraction.get("unmapped", []):
            s.note(u, "000000")
    wb.save(path)
    return path
