"""Payslip generation (PDF). Data is saved at run time in payslips.json; PDFs are made
only from an approved run."""
import datetime as dt
import re
from decimal import Decimal as D
from pathlib import Path
from xml.sax.saxutils import escape

PRETTY = {"basic": "Basic Pay", "da": "Dearness Allowance", "hra": "HRA", "special_allowance": "Special Allowance",
          "conveyance": "Conveyance"}
ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
        "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def inr(x):
    d = D(str(x))
    neg, s = d < 0, f"{abs(d):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        head, tail, groups = whole[:-3], whole[-3:], []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return ("-" if neg else "") + whole + "." + frac


def _below_100(n):
    return ONES[n] if n < 20 else (TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else ""))


def _below_1000(n):
    out = []
    if n >= 100:
        out.append(ONES[n // 100] + " Hundred")
        n %= 100
    if n:
        out.append(_below_100(n))
    return " ".join(out)


def rupees_in_words(amount):
    amount = D(str(amount))
    n = int(amount)
    paise = int(((amount - n) * 100).to_integral_value())
    if n == 0 and paise == 0:
        return "Rupees Zero Only"
    parts = []
    for div, name in ((10_000_000, "Crore"), (100_000, "Lakh"), (1000, "Thousand")):
        if n >= div:
            parts.append(_below_100(n // div) + " " + name)
            n %= div
    if n:
        parts.append(_below_1000(n))
    text = "Rupees " + " ".join(parts) if parts else "Rupees Zero"
    if paise:
        text += " and " + _below_100(paise) + " Paise"
    return text + " Only"


def build_payslip_data(results, masters, mp, month):
    """Plain-data (JSON-safe) description of every payslip in a run."""
    def lab(c):
        return mp.get(c) or PRETTY.get(c) or c.replace("_", " ").title()

    emps = []
    for r in results:
        m = masters[r["code"]]
        earn = [{"head": lab(h), "full": str(r["full"][h]), "earned": str(e)}
                for h, e in r["earned"].items() if r["full"][h] > 0 or e > 0]
        ded = []
        if r["epf"]["epf_emp"] > 0:
            ded.append(("Provident Fund (EPF)", r["epf"]["epf_emp"]))
        if r["esic"]["emp"] > 0:
            ded.append(("ESIC", r["esic"]["emp"]))
        if r["pt"] > 0:
            ded.append(("Professional Tax", r["pt"]))
        if r["tds"] > 0:
            ded.append(("Income Tax (TDS)", r["tds"]))
        for c, v in r["ded_detail"].items():
            if v > 0:
                ded.append((lab(c), v))
        emps.append({
            "code": r["code"], "name": r["name"], "doj": m["doj"].strftime("%d-%m-%Y") if m["doj"] else "",
            "dob": m["dob"].strftime("%d-%m-%Y") if m.get("dob") else "",
            "designation": m.get("designation", ""), "pan": m["pan"], "uan": m["uan"], "esic_ip": m["esic_ip"], "bank_account": m["bank_account"],
            "ifsc": m["ifsc"], "days_in_month": str(r["dim"]), "paid_days": str(r["paid"]), "ncp_days": str(r["ncp"]),
            "earnings": earn, "deductions": [{"head": h, "amount": str(a)} for h, a in ded],
            "full_gross": str(sum(r["full"].values(), D(0))), "gross": str(r["gross"]), "total_ded": str(r["total_ded"]),
            "net": str(r["net"]),
            "employer_epf": str(r["epf"]["eps"] + r["epf"]["epf_er_diff"]), "employer_esic": str(r["esic"]["er"]),
        })
    return {"month": month, "employees": emps}


def _mask(acct):
    return ("X" * max(len(acct) - 4, 0) + acct[-4:]) if acct else ""


def _story(e, month, company, address):
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    navy = colors.HexColor("#14233c")
    st = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=16, leading=19, textColor=navy)
    sm = ParagraphStyle("s", fontName="Helvetica", fontSize=8.5, leading=11, textColor=colors.HexColor("#555555"))
    h2 = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=12, leading=15, alignment=1, textColor=navy)
    cell = ParagraphStyle("c", fontName="Helvetica", fontSize=9, leading=11)
    cellb = ParagraphStyle("cb", parent=cell, fontName="Helvetica-Bold")
    y, mo = int(month[:4]), int(month[5:])
    label = dt.date(y, mo, 1).strftime("%B %Y")
    s = [Paragraph(escape(company or "Company"), st)]
    if address:
        s.append(Paragraph(escape(address), sm))
    s += [Spacer(1, 4 * mm), Paragraph(f"PAYSLIP FOR {label.upper()}", h2), Spacer(1, 4 * mm)]
    info = [
        ["Employee code", e["code"], "Employee name", e["name"]],
        ["Designation", e.get("designation") or "-", "Date of joining", e["doj"] or "-"],
        ["PAN", e["pan"] or "-", "Date of birth", e.get("dob") or "-"],
        ["UAN", e["uan"] or "-", "ESIC IP no.", e["esic_ip"] or "-"],
        ["Bank account", _mask(e["bank_account"]) or "-", "Days in month / paid", f"{e['days_in_month']} / {e['paid_days']}"],
    ]
    info = [[Paragraph(escape(str(c)), cellb if i in (0, 2) else cell) for i, c in enumerate(row)] for row in info]
    t = Table(info, colWidths=[34 * mm, 56 * mm, 38 * mm, 52 * mm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#9aa3b2")),
                           ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d5dae3")),
                           ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f5f9")),
                           ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f3f5f9")),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    s += [t, Spacer(1, 5 * mm)]
    earn, ded = e["earnings"], e["deductions"]
    n = max(len(earn), len(ded), 1)
    rows = [["Earnings", "Full month", "Earned", "Deductions", "Amount"]]
    for i in range(n):
        a = earn[i] if i < len(earn) else None
        b = ded[i] if i < len(ded) else None
        rows.append([a["head"] if a else "", inr(a["full"]) if a else "", inr(a["earned"]) if a else "",
                     b["head"] if b else "", inr(b["amount"]) if b else ""])
    rows.append(["Gross earnings", inr(e["full_gross"]), inr(e["gross"]), "Total deductions", inr(e["total_ded"])])
    t = Table(rows, colWidths=[46 * mm, 26 * mm, 26 * mm, 52 * mm, 30 * mm])
    last = len(rows) - 1
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTNAME", (0, last), (-1, last), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (-1, 0), navy), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, last), (-1, last), colors.HexColor("#eef2f9")),
        ("ALIGN", (1, 0), (2, -1), "RIGHT"), ("ALIGN", (4, 0), (4, -1), "RIGHT"),
        ("LINEAFTER", (2, 0), (2, -1), 0.6, colors.HexColor("#9aa3b2")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#9aa3b2")),
        ("LINEBELOW", (0, 1), (-1, last - 1), 0.25, colors.HexColor("#e3e7ee")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    s += [t, Spacer(1, 5 * mm)]
    net = [[Paragraph("NET PAY", cellb), Paragraph(f"<b>Rs. {inr(e['net'])}</b>", ParagraphStyle(
        "n", parent=cell, fontSize=12, leading=15, alignment=2))],
           [Paragraph("In words", cell), Paragraph(escape(rupees_in_words(e["net"])), ParagraphStyle(
               "w", parent=cell, alignment=2))]]
    t = Table(net, colWidths=[40 * mm, 140 * mm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.9, navy), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8f0ff")),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    s.append(t)
    if D(e["employer_epf"]) > 0 or D(e["employer_esic"]) > 0:
        s += [Spacer(1, 4 * mm), Paragraph(
            f"Employer contributions (not deducted from salary): EPF/EPS Rs. {inr(e['employer_epf'])}, "
            f"ESIC Rs. {inr(e['employer_esic'])}", sm)]
    s += [Spacer(1, 10 * mm), Paragraph("This is a computer-generated payslip and does not require a signature.", sm)]
    return s


def make_pdfs(data, company, address, out_dir):
    """Write one PDF per employee and one combined PDF. Returns (list of files, combined path)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, SimpleDocTemplate
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    month = data["month"]
    kw = dict(pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
              title=f"Payslip {month}")
    files, combined = [], []
    for e in data["employees"]:
        safe = re.sub(r"[^A-Za-z0-9]+", "_", f"{e['code']}_{e['name']}").strip("_")
        f = out / f"Payslip_{safe}_{month}.pdf"
        SimpleDocTemplate(str(f), **kw).build(_story(e, month, company, address))
        files.append(f)
        combined += _story(e, month, company, address) + [PageBreak()]
    allf = out / f"All_Payslips_{month}.pdf"
    if combined:
        SimpleDocTemplate(str(allf), **kw).build(combined[:-1])
    return files, allf
