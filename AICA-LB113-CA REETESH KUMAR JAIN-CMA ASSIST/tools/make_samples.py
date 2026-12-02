"""
Generates DUMMY audited financial statements (PDF) for demo/testing.
All names and figures are fictitious.

    python tools/make_samples.py
"""
import os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = os.path.join(os.path.dirname(__file__), "..", "sample_data")


def inr(lakhs):
    """Rs. lakhs -> Indian formatted rupees string."""
    v = round(lakhs * 100000)
    neg = v < 0
    s = str(abs(v))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return f"({s})" if neg else s


BASE = {  # Rs. lakhs - XYZ Traders Private Limited (dummy). Reserves and cash are derived.
    2023: dict(sales=380, oi=2, purch=330, inv=50, emp=14, fin=6, dep=3, oth=22, div=0, cap=20, ltb=10, ltp=2,
               stb=48, tp=30, ocl=8, ppe=30, ltla=3, tr=55, stla=6),
    2024: dict(sales=452, oi=2.5, purch=392, inv=58, emp=16, fin=7, dep=3.5, oth=28, div=2, cap=20, ltb=7, ltp=2.5,
               stb=50, tp=38, ocl=9, ppe=28, ltla=3, tr=68, stla=6.5),
    2025: dict(sales=540, oi=3, purch=474, inv=68, emp=19, fin=8, dep=4, oth=36, div=2, cap=20, ltb=4, ltp=3,
               stb=50, tp=52, ocl=12, ppe=26, ltla=3, tr=79, stla=7),
}
OPENING_INV, RESERVES_2022 = 44, 15.25


def build():
    data, prev_inv, res = {}, OPENING_INV, RESERVES_2022
    for yr in sorted(BASE):
        d = dict(BASE[yr])
        d["chg"] = prev_inv - d["inv"]
        exp = d["purch"] + d["chg"] + d["emp"] + d["fin"] + d["dep"] + d["oth"]
        pbt = d["sales"] + d["oi"] - exp
        d["stp"] = round(pbt * 0.25, 4)
        res = res + pbt * 0.75 - d["div"]
        d["res"] = res
        liab = d["cap"] + d["res"] + d["ltb"] + d["ltp"] + d["stb"] + d["tp"] + d["ocl"] + d["stp"]
        d["cash"] = liab - (d["ppe"] + d["ltla"] + d["inv"] + d["tr"] + d["stla"])
        assert d["cash"] > 0, (yr, d["cash"])
        data[yr] = d
        prev_inv = d["inv"]
    return data


DATA = build()


def pl(d):
    exp = d["purch"] + d["chg"] + d["emp"] + d["fin"] + d["dep"] + d["oth"]
    pbt = d["sales"] + d["oi"] - exp
    tax = pbt * 0.25
    return exp, pbt, tax, pbt - tax


def schedule3_pdf(year):
    cur, prev = DATA[year], DATA[year - 1]
    path = os.path.join(OUT, f"XYZ_Traders_Audited_FY{year - 1}-{str(year)[-2:]}.pdf")
    c = canvas.Canvas(path, pagesize=A4)
    W, H = A4

    def page_header(title):
        c.setFont("Helvetica-Bold", 12)
        c.drawCentredString(W / 2, H - 50, "XYZ TRADERS PRIVATE LIMITED")
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(W / 2, H - 68, title)
        c.setFont("Helvetica", 9)
        c.drawRightString(W - 50, H - 86, "(Amount in Rs.)")
        c.setFont("Helvetica-Bold", 9)
        c.drawString(50, H - 104, "Particulars")
        c.drawString(300, H - 104, "Note")
        c.drawRightString(440, H - 104, f"31st March, {year}")
        c.drawRightString(W - 50, H - 104, f"31st March, {year - 1}")
        return H - 124

    def row(y, label, note, a, b, bold=False):
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 9)
        c.drawString(50, y, label)
        if note:
            c.drawString(305, y, str(note))
        if a is not None:
            c.drawRightString(440, y, inr(a))
            c.drawRightString(W - 50, y, inr(b))
        return y - 15

    # Auditor's report page
    c.setFont("Helvetica-Bold", 12)
    c.drawCentredString(W / 2, H - 60, "INDEPENDENT AUDITOR'S REPORT")
    c.setFont("Helvetica", 9)
    text = [
        "To the Members of XYZ Traders Private Limited",
        "Opinion",
        f"We have audited the financial statements of XYZ Traders Private Limited, which comprise the Balance Sheet as at "
        f"31st March, {year},",
        "the Statement of Profit and Loss for the year then ended, and notes to the financial statements.",
        "In our opinion, the financial statements give a true and fair view in conformity with the accounting principles",
        "generally accepted in India.",
    ]
    if year == 2025:
        text += [
            "Emphasis of Matter",
            "We draw attention to Note 25 regarding a demand of Rs. 6,40,000 raised by the GST department, which the Company",
            "has contested before the appellate authority. Our opinion is not modified in respect of this matter.",
        ]
    text += ["For PQR & Associates, Chartered Accountants (dummy)", "Place: Pune"]
    y = H - 90
    for t in text:
        c.drawString(50, y, t)
        y -= 14
    c.showPage()

    # Balance sheet
    y = page_header(f"Balance Sheet as at 31st March, {year}")
    y = row(y, "I. EQUITY AND LIABILITIES", None, None, None, True)
    y = row(y, "(1) Shareholders' Funds", None, None, None, True)
    y = row(y, "(a) Share Capital", 2, cur["cap"], prev["cap"])
    y = row(y, "(b) Reserves and Surplus", 3, cur["res"], prev["res"])
    y = row(y, "(2) Non-Current Liabilities", None, None, None, True)
    y = row(y, "(a) Long-term borrowings", 4, cur["ltb"], prev["ltb"])
    y = row(y, "(b) Long-term provisions", 5, cur["ltp"], prev["ltp"])
    y = row(y, "(3) Current Liabilities", None, None, None, True)
    y = row(y, "(a) Short-term borrowings", 6, cur["stb"], prev["stb"])
    y = row(y, "(b) Trade payables", 7, cur["tp"], prev["tp"])
    y = row(y, "(c) Other current liabilities", 8, cur["ocl"], prev["ocl"])
    y = row(y, "(d) Short-term provisions", 9, cur["stp"], prev["stp"])
    tl = lambda d: d["cap"] + d["res"] + d["ltb"] + d["ltp"] + d["stb"] + d["tp"] + d["ocl"] + d["stp"]
    y = row(y, "TOTAL", None, tl(cur), tl(prev), True)
    y -= 6
    y = row(y, "II. ASSETS", None, None, None, True)
    y = row(y, "(1) Non-current assets", None, None, None, True)
    y = row(y, "(a) Property, Plant and Equipment", 10, cur["ppe"], prev["ppe"])
    y = row(y, "(b) Long-term loans and advances", 11, cur["ltla"], prev["ltla"])
    y = row(y, "(2) Current assets", None, None, None, True)
    y = row(y, "(a) Inventories", 12, cur["inv"], prev["inv"])
    y = row(y, "(b) Trade receivables", 13, cur["tr"], prev["tr"])
    y = row(y, "(c) Cash and cash equivalents", 14, cur["cash"], prev["cash"])
    y = row(y, "(d) Short-term loans and advances", 15, cur["stla"], prev["stla"])
    ta = lambda d: d["ppe"] + d["ltla"] + d["inv"] + d["tr"] + d["cash"] + d["stla"]
    y = row(y, "TOTAL", None, ta(cur), ta(prev), True)
    c.showPage()

    # P&L
    ec, pc, tc, patc = pl(cur)
    ep, pp, tp_, patp = pl(prev)
    y = page_header(f"Statement of Profit and Loss for the year ended 31st March, {year}")
    y = row(y, "I. Revenue from operations", 16, cur["sales"], prev["sales"])
    y = row(y, "II. Other income", 17, cur["oi"], prev["oi"])
    y = row(y, "III. Total Income (I + II)", None, cur["sales"] + cur["oi"], prev["sales"] + prev["oi"], True)
    y = row(y, "IV. Expenses:", None, None, None, True)
    y = row(y, "Purchases of Stock-in-Trade", 18, cur["purch"], prev["purch"])
    y = row(y, "Changes in inventories of stock-in-trade", 19, cur["chg"], prev["chg"])
    y = row(y, "Employee benefits expense", 20, cur["emp"], prev["emp"])
    y = row(y, "Finance costs", 21, cur["fin"], prev["fin"])
    y = row(y, "Depreciation and amortization expense", 10, cur["dep"], prev["dep"])
    y = row(y, "Other expenses", 22, cur["oth"], prev["oth"])
    y = row(y, "Total expenses", None, ec, ep, True)
    y = row(y, "V. Profit before tax", None, pc, pp, True)
    y = row(y, "VI. Tax expense: Current tax", None, tc, tp_)
    y = row(y, "VII. Profit for the year", None, patc, patp, True)
    c.showPage()
    c.save()
    return path


def tformat_pdf():
    """Proprietorship T-format accounts (single year) - dummy."""
    path = os.path.join(OUT, "Sharma_Enterprises_TFormat_FY2024-25.pdf")
    c = canvas.Canvas(path, pagesize=A4)
    W, H = A4
    c.setFont("Helvetica-Bold", 12)
    c.drawCentredString(W / 2, H - 50, "SHARMA ENTERPRISES (Prop. R. Sharma) - DUMMY")
    c.drawCentredString(W / 2, H - 66, "Trading and Profit & Loss Account for the year ended 31.03.2025")
    lines = [
        ("To Opening Stock", 1800000, "By Sales", 21000000),
        ("To Purchases", 16500000, "By Closing Stock", 2200000),
        ("To Freight Inward", 300000, "", None),
        ("To Gross Profit c/d", 4600000, "", None),
        ("To Salaries", 1100000, "By Gross Profit b/d", 4600000),
        ("To Rent", 360000, "By Discount Received", 50000),
        ("To Electricity", 90000, "", None),
        ("To Interest on CC", 520000, "", None),
        ("To Depreciation", 150000, "", None),
        ("To Travelling Expenses", 120000, "", None),
        ("To Telephone", 40000, "", None),
        ("To Net Profit", 2270000, "", None),
    ]
    y = H - 100
    c.setFont("Helvetica", 9)
    for l1, a1, l2, a2 in lines:
        c.drawString(40, y, l1)
        c.drawRightString(280, y, inr(a1 / 1e5))
        if l2:
            c.drawString(310, y, l2)
            c.drawRightString(W - 40, y, inr(a2 / 1e5))
        y -= 14
    y -= 20
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(W / 2, y, "Balance Sheet as at 31.03.2025")
    y -= 20
    c.setFont("Helvetica", 9)
    bs = [
        ("Capital Account", 6500000, "Fixed Assets", 1350000),
        ("Unsecured Loans", 500000, "Closing Stock", 2200000),
        ("Cash Credit from SBI", 4500000, "Sundry Debtors", 3800000),
        ("Sundry Creditors", 1600000, "Cash in Hand", 150000),
        ("Duties and Taxes", 200000, "Balance with Banks", 450000),
        ("", None, "Loans and Advances", 1600000),
        ("", None, "Security Deposits", 3750000),
    ]
    for l1, a1, l2, a2 in bs:
        if l1:
            c.drawString(40, y, l1)
            c.drawRightString(280, y, inr(a1 / 1e5))
        c.drawString(310, y, l2)
        c.drawRightString(W - 40, y, inr(a2 / 1e5))
        y -= 14
    c.showPage()
    c.save()
    return path


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for yr in (2024, 2025):
        print(schedule3_pdf(yr))
    print(tformat_pdf())
