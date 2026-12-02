"""Outputs for Module 4 - provisional financial statements compiled from ITR (Section 44AD)."""
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment

from .excel_writer import Sheet, form_ii, form_iii, flags_sheet, cover, BOX, NAVY
from .word_writer import _doc, _table, _para, _cover, _flags_section, _rich, NAVY as WNAVY, RED
from .heads import derive
from .branding import PREPARER

TITLE = "PROVISIONAL FINANCIAL STATEMENTS"
SUBTITLE = "Compiled from Income-tax Returns filed u/s 44AD - Unaudited"


def _pl_rows(r):
    ys = r["years"]
    g = lambda k: [y[k] for y in ys]
    return [
        ("TRADING ACCOUNT", None),
        ("Turnover - received by bank / digital", g("digital")),
        ("Turnover - received in cash / other mode", g("cash_receipts")),
        ("Total turnover (as per ITR)", g("sales"), "total"),
        ("Opening stock", g("stock_open")),
        ("Add: Purchases (derived)", g("purchases")),
        ("Less: Closing stock (as per ITR)", g("stock_close")),
        ("Materials / goods consumed", g("materials"), "total"),
        ("Direct wages", g("direct_wages")),
        ("Power & fuel", g("power")),
        ("Other direct expenses", g("other_direct")),
        ("Cost of sales", g("cogs"), "total"),
        ("GROSS PROFIT", g("gp"), "total"),
        ("Gross profit %", g("gp_pct_used"), None, "0.00"),
        ("PROFIT & LOSS ACCOUNT", None),
        ("Other income (balancing)", g("other_income")),
        ("Salaries & staff expenses", g("salaries")),
        ("Rent", g("rent")),
        ("Administrative, selling & other expenses", g("admin")),
        ("Interest on CC / OD", g("interest_cc")),
        ("Interest on term / vehicle loans", g("interest_tl")),
        ("Depreciation", g("depreciation")),
        ("NET PROFIT (= presumptive income as per ITR)", g("net_profit"), "total"),
        ("Net profit %", [y["net_profit"] / y["sales"] * 100 for y in ys], None, "0.00"),
    ]


def _bs_rows(r):
    ys, st = r["years"], r["statements"]
    col = lambda k: [x[k] for x in st]
    return [
        ("LIABILITIES", None),
        ("Capital account (see capital account)", [y["closing_capital"] for y in ys]),
        ("Secured loans", None),
        ("    Term / vehicle loans", col("term_loans")),
        ("    Cash credit / overdraft", col("bank_borrowings_wc")),
        ("Total secured loans", [x["term_loans"] + x["bank_borrowings_wc"] for x in st], "total"),
        ("Unsecured loans", col("unsecured_loans"), "total"),
        ("Current liabilities", None),
        ("    Sundry creditors", col("creditors")),
        ("    Advances received / other liabilities", col("other_current_liab")),
        ("TOTAL LIABILITIES", [derive(x)["total_liabilities"] for x in st], "total"),
        ("ASSETS", None),
        ("Fixed assets (net) - see schedule", col("net_fixed_assets")),
        ("Investments", col("investments")),
        ("Deposits & debtors over 6 months", col("other_nca")),
        ("Current assets", None),
        ("    Closing stock", col("inventory")),
        ("    Sundry debtors (up to 6 months)", col("receivables")),
        ("    Cash in hand", [y["cash"] for y in ys]),
        ("    Balance with banks", [y["bank"] for y in ys]),
        ("    Loans, advances & other current assets", col("other_current_assets")),
        ("TOTAL ASSETS", [derive(x)["total_assets"] for x in st], "total"),
    ]


def _cap_rows(r):
    ys = r["years"]
    return [
        ("Opening capital", [y["opening_capital"] for y in ys]),
        ("Add: Net profit for the year", [y["net_profit"] for y in ys]),
        ("Add: Fresh capital introduced", [y["capital_introduced"] for y in ys]),
        ("Less: Drawings", [y["drawings"] for y in ys]),
        ("Closing capital", [y["closing_capital"] for y in ys], "total"),
    ]


FA_HEAD = ["Asset", "Rate %", "Opening WDV", "Additions (180 days or more)", "Additions (less than 180 days)",
           "Deletions", "Total", "Dep. @ full rate", "Dep. @ half rate", "Total depreciation", "Closing WDV", "Note"]


def _fa_sheet(wb, r):
    """Separate schedule of fixed assets and depreciation, one block per year, with live formulas."""
    sh = Sheet(wb, "Fixed Assets & Dep", "SCHEDULE OF FIXED ASSETS AND DEPRECIATION (WDV - INCOME-TAX RATES)",
               "Rs. in lakhs | Full rate on opening + additions used 180 days or more - deletions; half rate on "
               "additions used less than 180 days")
    ws = sh.ws
    widths = [30, 8, 13, 15, 15, 11, 13, 13, 13, 14, 13, 34]
    for j, w in enumerate(widths):
        ws.column_dimensions[chr(65 + j)].width = w
    num = '#,##0.00;[Red](#,##0.00);"-"'
    summary = []
    for idx, y in enumerate(r["years"]):
        ws.cell(row=sh.r, column=1, value=y["fy"]).font = Font(bold=True, size=11, color=NAVY)
        sh.r += 1
        sh.header(FA_HEAD)
        first = sh.r
        if y["fa_rows"]:
            for a in y["fa_rows"]:
                rr = sh.r
                vals = [a.get("asset", ""), float(a.get("rate") or 0), float(a.get("opening") or 0),
                        float(a.get("add_full") or 0), float(a.get("add_half") or 0), float(a.get("deletions") or 0),
                        f"=C{rr}+D{rr}+E{rr}-F{rr}", f"=MAX(0,C{rr}+D{rr}-F{rr})*B{rr}/100",
                        f"=MAX(0,E{rr}-MAX(0,F{rr}-C{rr}-D{rr}))*B{rr}/200", f"=H{rr}+I{rr}", f"=G{rr}-J{rr}",
                        "brought forward from last year" if a.get("carried") else ""]
                for j, v in enumerate(vals):
                    c = ws.cell(row=rr, column=1 + j, value=v)
                    c.border = BOX
                    if 1 <= j <= 10:
                        c.number_format = num if j != 1 else "0.00"
                sh.r += 1
            last = sh.r - 1
            ws.cell(row=sh.r, column=1, value="Total").font = Font(bold=True)
            for j in range(2, 11):
                col = chr(65 + j)
                c = ws.cell(row=sh.r, column=1 + j, value=f"=SUM({col}{first}:{col}{last})")
                c.number_format = num
                c.font = Font(bold=True)
                c.border = BOX
            sh.r += 2
        else:
            rr = sh.r
            vals = ["Fixed assets as per ITR (no schedule)", "", "", "", "", "", "", "", "", y["depreciation"],
                    r["statements"][idx]["net_fixed_assets"], y["dep_basis"]]
            for j, v in enumerate(vals):
                c = ws.cell(row=rr, column=1 + j, value=v)
                c.border = BOX
                if isinstance(v, float):
                    c.number_format = num
            sh.r += 2
        summary.append((y["fy"], y["depreciation"], r["statements"][idx]["net_fixed_assets"]))
    ws.cell(row=sh.r, column=1, value="Summary").font = Font(bold=True, size=11, color=NAVY)
    sh.r += 1
    sh.header(["Year", "Depreciation to P&L", "Closing WDV to Balance Sheet"])
    for fy, dep, clo in summary:
        sh.row(fy, [dep, clo])
    ws.freeze_panes = None


def write_44ad_excel(path, r):
    g = r["general"]
    labels = r["labels"]
    wb = Workbook()
    s = cover(wb, f"{TITLE}: {g['assessee_name']}", [
        ("Assessee", g["assessee_name"]), ("Constitution", g["constitution"]), ("Proprietor / partners", g["proprietor"]),
        ("Nature of business", g["activity"]), ("Years", ", ".join(labels)),
        ("Basis", SUBTITLE),
        ("Balancing figure method", g["balancing"]),
    ])
    s.ws.title = "Summary"

    def table_sheet(title, heading, rows, sub="Rs. in lakhs"):
        sh = Sheet(wb, title, heading, sub)
        sh.header(["Particulars"] + labels, [52] + [16] * len(labels))
        for row in rows:
            label, vals = row[0], row[1]
            style = row[2] if len(row) > 2 else None
            fmt = row[3] if len(row) > 3 else '#,##0.00;[Red](#,##0.00);"-"'
            if vals is None:
                sh.row(label, [""] * len(labels), "section")
            else:
                sh.row(label, vals, style, fmt=fmt)
        return sh

    table_sheet("Trading & P&L", "TRADING AND PROFIT & LOSS ACCOUNT (PROVISIONAL)", _pl_rows(r))
    bs = table_sheet("Balance Sheet", "BALANCE SHEET (PROVISIONAL)", _bs_rows(r))
    bs.row("Check: assets - liabilities (must be 0)", [derive(x)["bs_difference"] for x in r["statements"]], "total")
    for y in r["years"]:
        if y["balancing_head"]:
            bs.note(f"{y['fy']}: includes balancing figure Rs. {y['balancing_amt']:.2f} lakhs in {y['balancing_head']}.",
                    "C00000")
    cap = table_sheet("Capital Account", "CAPITAL ACCOUNT", _cap_rows(r))
    for y in r["years"]:
        cap.note(f"{y['fy']}: {y['cap_note']}.")

    _fa_sheet(wb, r)
    sh = Sheet(wb, "Sch - Investments", "SCHEDULE OF INVESTMENTS", "Rs. in lakhs - as informed by the assessee")
    sh.header(["Year", "Particulars", "Non-current / Current", "Amount"], [12, 40, 20, 14])
    for y in r["years"]:
        for a in y["inv_rows"]:
            sh.row(y["fy"], [a.get("particulars", ""), a.get("kind", ""), float(a.get("amount") or 0)])
    sh = Sheet(wb, "Sch - Current Assets", "SCHEDULE OF CURRENT ASSETS, DEPOSITS & ADVANCES",
               "Rs. in lakhs - as informed by the assessee")
    sh.header(["Year", "Particulars", "Category", "Amount"], [12, 40, 26, 14])
    for y in r["years"]:
        for a in y["ca_rows"]:
            sh.row(y["fy"], [a.get("particulars", ""), a.get("category", ""), float(a.get("amount") or 0)])

    # reconciliation
    sh = Sheet(wb, "ITR Reconciliation", "RECONCILIATION WITH INCOME-TAX RETURN",
               "Figures disclosed in the ITR are locked; any difference must be zero")
    sh.header(["Year", "Item", "As per ITR", "As per statements", "Difference"], [12, 40, 15, 17, 14])
    for y in r["years"]:
        for item, itr, stmt in y["recon"]:
            sh.row(y["fy"], [item, itr, stmt, round(stmt - itr, 2)])

    # assumptions
    sh = Sheet(wb, "Assumptions", "BASIS OF PREPARATION AND ASSUMPTIONS")
    sh.header(["Assumption", "Value"], [60, 40])
    items = [
        ("Gross profit % (general)", g["gp_pct"]),
        ("Cost of sales split - materials / wages / power / other %",
         f"{g['cogs_materials']} / {g['cogs_wages']} / {g['cogs_power']} / {g['cogs_other']}"),
        ("Indirect expense split - salaries / rent / admin & others %",
         f"{g['ind_salaries']} / {g['ind_rent']} / {g['ind_admin']}"),
        ("Balancing figure", g["balancing"]),
    ] + [(f"{y['fy']}: GP % applied", round(y["gp_pct_used"], 2)) for y in r["years"]] + \
        [(f"{y['fy']}: depreciation", y["dep_basis"]) for y in r["years"]]
    for k, v in items:
        a = sh.ws.cell(row=sh.r, column=1, value=k)
        b = sh.ws.cell(row=sh.r, column=2, value=v)
        a.border = b.border = BOX
        sh.r += 1

    kinds = ["Provisional"] * len(labels)
    form_ii(wb, labels, kinds, r["statements"], opening_stocks=[r["years"][0]["stock_open"]])
    form_iii(wb, labels, kinds, r["statements"])
    flags_sheet(wb, r["flags"])
    wb.save(path)
    return path


def _t_accounts(d, y, g):
    """Trading and P&L account in the traditional two-sided format for one year."""
    def side(items):
        return [(k, v) for k, v in items if abs(v) > 0.00005]
    dr = side([("To Opening stock", y["stock_open"]), ("To Purchases", y["purchases"]),
               ("To Direct wages", y["direct_wages"]), ("To Power & fuel", y["power"]),
               ("To Other direct expenses", y["other_direct"]), ("To Gross profit c/d", y["gp"])])
    cr = side([("By Sales / turnover", y["sales"]), ("By Closing stock", y["stock_close"])])
    dr2 = side([("To Salaries & staff expenses", y["salaries"]), ("To Rent", y["rent"]),
                ("To Administrative, selling & other expenses", y["admin"]),
                ("To Interest on CC / OD", y["interest_cc"]), ("To Interest on term / vehicle loans", y["interest_tl"]),
                ("To Depreciation", y["depreciation"]), ("To Net profit transferred to capital account",
                                                          y["net_profit"])])
    cr2 = side([("By Gross profit b/d", y["gp"]), ("By Other income", y["other_income"])])
    _para(d, f"Trading and Profit & Loss Account for {y['fy']}", bold=True, color=WNAVY)
    rows = []
    for k, (left, right) in enumerate(((dr, cr), (dr2, cr2))):
        if k == 1:
            rows.append(["PROFIT AND LOSS ACCOUNT", "", "", ""])
        n = max(len(left), len(right))
        for i in range(n):
            a = left[i] if i < len(left) else ("", "")
            b = right[i] if i < len(right) else ("", "")
            rows.append([a[0], a[1] if a[1] != "" else "", b[0], b[1] if b[1] != "" else ""])
        rows.append(["Total", sum(v for _, v in left), "Total", sum(v for _, v in right)])
    _table(d, ["Particulars (Dr.)", "Rs. lakhs", "Particulars (Cr.)", "Rs. lakhs"], rows)


def write_44ad_word(path, r, firm=""):
    g = r["general"]
    labels = r["labels"]
    last = r["years"][-1]["fy"]
    d = _doc()
    _cover(d, TITLE, g["assessee_name"], [SUBTITLE, f"Years: {', '.join(labels)}", g["activity"]])

    d.add_heading("Compilation Report", level=1)
    _para(d, f"To,\n{g['proprietor'] or g['assessee_name']}\n{g['assessee_name']}")
    for t in (
        f"At your request, we have compiled the accompanying provisional financial statements of {g['assessee_name']}, "
        f"comprising the Balance Sheet and the Trading and Profit & Loss Account for {', '.join(labels)}, the capital "
        f"account, schedules and notes.",
        "The statements are based on the turnover, presumptive income and financial particulars disclosed in the "
        "income-tax returns filed under section 44AD of the Income-tax Act, 1961, and on the information about fixed "
        "assets, investments, current assets, loans and interest furnished by you. You have stated that regular books "
        "of account are not maintained.",
        "The break-up of cost of sales and expenses is estimated using the gross profit ratio and expense ratios set "
        "out in the notes. The turnover, net profit, stock, debtors, creditors and cash & bank balances agree with the "
        "income-tax returns.",
        "We have applied accounting expertise to collect, classify and summarise this information. We have not audited "
        "or reviewed these statements and accordingly do not express an audit opinion or a review conclusion on them. "
        "They are intended for submission to the bank in support of the credit proposal and may not be suitable for "
        "other purposes.",
    ):
        d.add_paragraph(t)
    firm = firm or PREPARER["firm"]
    _para(d, (f"For {firm}, Chartered Accountants\n\n" if firm else "") +
             f"{PREPARER['name']}\nChartered Accountant, M. No. {PREPARER['membership_no']}\n"
             f"UDIN: [______]\nPlace: [______]    Date: {date.today():%d-%m-%Y}")
    d.add_page_break()

    yrs = [l.replace("FY ", "") for l in labels]

    def tbl(rows):
        out = []
        for row in rows:
            if row[1] is None:
                out.append([row[0].upper()] + [""] * len(yrs))
            elif any(abs(v or 0) > 0.0001 for v in row[1]) or len(row) > 2:
                out.append([row[0]] + list(row[1]))
        _table(d, ["Rs. lakhs"] + yrs, out)

    d.add_heading(f"Balance Sheet (provisional)", level=1)
    tbl(_bs_rows(r))
    d.add_heading("Trading and Profit & Loss Account (provisional)", level=1)
    for y in r["years"]:
        _t_accounts(d, y, g)
    _para(d, "Comparative statement", bold=True)
    tbl(_pl_rows(r))
    d.add_heading("Capital Account", level=1)
    tbl(_cap_rows(r))

    d.add_heading("Schedule of Fixed Assets and Depreciation", level=1)
    _para(d, "Written down value method at income-tax rates: full rate on opening WDV plus additions used for 180 "
             "days or more (less deletions); half rate on additions used for less than 180 days.", size=9, italic=True)
    for idx, y in enumerate(r["years"]):
        _para(d, y["fy"], bold=True, color=WNAVY)
        if y["fa_rows"]:
            rows = [[a.get("asset", "") + (" (b/f)" if a.get("carried") else ""), f"{float(a.get('rate') or 0):g}%",
                     float(a.get("opening") or 0), float(a.get("add_full") or 0), float(a.get("add_half") or 0),
                     float(a.get("deletions") or 0), a["dep"], a["closing"]] for a in y["fa_rows"]]
            tot = ["Total", ""] + [sum(rw[k] for rw in rows) for k in range(2, 8)]
            _table(d, ["Asset", "Rate", "Opening WDV", "Add 180+ days", "Add <180 days", "Deletions",
                       "Depreciation", "Closing WDV"], rows + [tot], bold_last=True)
        else:
            _para(d, f"No asset-wise schedule furnished: fixed assets Rs. "
                     f"{r['statements'][idx]['net_fixed_assets']:.2f} lakhs as per ITR; depreciation "
                     f"Rs. {y['depreciation']:.2f} lakhs ({y['dep_basis']}).", size=10)

    d.add_heading("Other Schedules", level=1)
    inv = [[y["fy"], a.get("particulars", ""), a.get("kind", ""), float(a.get("amount") or 0)]
           for y in r["years"] for a in y["inv_rows"]]
    if inv:
        _para(d, "A. Investments", bold=True)
        _table(d, ["Year", "Particulars", "Type", "Amount"], inv)
    ca = [[y["fy"], a.get("particulars", ""), a.get("category", ""), float(a.get("amount") or 0)]
          for y in r["years"] for a in y["ca_rows"]]
    if ca:
        _para(d, "B. Current assets, deposits & advances", bold=True)
        _table(d, ["Year", "Particulars", "Category", "Amount"], ca)

    d.add_heading("Notes and Assumptions", level=1)
    notes = [
        "The assessee offers business income under the presumptive scheme of section 44AD and does not maintain "
        "regular books of account; these statements are compiled, not audited.",
        f"Turnover, net profit, closing stock, sundry debtors, sundry creditors and cash & bank balances are as "
        f"disclosed in the income-tax returns (see reconciliation).",
        f"Gross profit is estimated at {g['gp_pct']}% of turnover for a {g['activity_type'].lower()}; the expenses "
        f"between gross profit and the declared net profit are allocated as salaries {g['ind_salaries']}%, rent "
        f"{g['ind_rent']}% and administrative, selling & other expenses {g['ind_admin']}%. Actual interest is taken "
        f"from the bank statements.",
        "Where purchases are not furnished by the assessee, they are derived as goods consumed plus closing stock "
        "less opening stock.",
        "Income tax on the presumptive income is the personal liability of the proprietor / partners and is "
        "not provided in these statements.",
    ]
    for y in r["years"]:
        notes.append(f"{y['fy']}: depreciation - {y['dep_basis']}; capital - {y['cap_note']}.")
        notes.append(f"{y['fy']}: trading account - {y['gp_basis']}.")
        if y["gp_raised"]:
            notes.append(f"{y['fy']}: the assumed GP did not cover the declared profit, interest and depreciation; "
                         f"GP of {y['gp_pct_used']:.2f}% has been applied.")
        if y["debtors_over6"]:
            notes.append(f"{y['fy']}: debtors outstanding over six months Rs. {y['debtors_over6']:.2f} lakhs are "
                         "shown under non-current assets.")
    for n in notes:
        d.add_paragraph(n, style="List Number")

    d.add_heading("Reconciliation with Income-tax Return", level=1)
    _table(d, ["Year", "Item", "As per ITR", "As per statements", "Difference"],
           [[y["fy"], it, a, b, b - a] for y in r["years"] for it, a, b in y["recon"]])

    d.add_heading("Observations for the CA (not for submission)", level=1)
    _flags_section(d, r["flags"])
    _para(d, "Remove this page before issuing the statements.", italic=True, size=9, color=RED)
    d.save(path)
    return path
