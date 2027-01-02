"""Salary slips in PDF: one slip for each firm that pays the employee."""
import json
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .database import to_date
from .security import masked
from .service import KINDS, Problem, month_name

NAVY, GOLD, GREY, PALE = (HexColor(c) for c in ("#14294B", "#D9A441", "#4A5A75", "#F3F5F9"))
ONES = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen "
        "Sixteen Seventeen Eighteen Nineteen").split()
TENS = "x x Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def in_words(n):
    """Indian system: 123456 is One Lakh Twenty Three Thousand Four Hundred Fifty Six."""
    if n < 0:
        return "Minus " + in_words(-n)
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    for size, name in ((10_000_000, "Crore"), (100_000, "Lakh"), (1000, "Thousand"), (100, "Hundred")):
        if n >= size:
            rest = n % size
            return f"{in_words(n // size)} {name}" + (" " + in_words(rest) if rest else "")


def rupees(value):
    sign, text = ("-" if value < 0 else ""), str(abs(int(value)))
    head, tail = text[:-3], text[-3:]
    while len(head) > 2:
        head, tail = head[:-2], head[-2:] + "," + tail
    return sign + (head + "," if head else "") + tail


def slips_for(payroll, employee, year, month):
    """One dictionary for each firm with a payment."""
    emp = employee["id"]
    x, a = payroll.result(emp, year, month), payroll.amounts(emp, year, month)
    found = []
    for firm, name in payroll.db.firms().items():
        lines = [(f"Salary for {float(x['pay_days']):g} of {x['month_days']} days", x["salary"].get(firm, 0)),
                 (f"Unused leave paid in cash, {float(x['encash_days']):g} days", x["encashment"].get(firm, 0))]
        lines += [(KINDS[k], a[k].get(firm, 0)) for k in ("arrears", "incentive", "lic", "other", "short")]
        lines = [(t, v) for t, v in lines if v]
        if lines:
            found.append(dict(firm=name, lines=lines, total=sum(v for _, v in lines),
                              rate=int(float(x["rate"].get(firm, 0))), result=x))
    return found


def fit(text, font, size, width):
    while stringWidth(text, font, size) > width and size > 6:
        size -= 0.5
    return size


def draw(c, top, payroll, e, slip, year, month, logo):
    """One slip fills half an A4 page."""
    left, right = 16 * mm, A4[0] - 16 * mm
    wide, x, y = right - left, slip["result"], top - 12 * mm
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", fit(slip["firm"], "Helvetica-Bold", 16, wide - 20 * mm))
    c.drawString(left, y, slip["firm"])
    c.drawImage(logo, right - 12 * mm, y - 5 * mm, 12 * mm, 12 * mm, mask="auto")
    c.setFillColor(GREY)
    c.setFont("Helvetica", 10.5)
    c.drawString(left, y - 6 * mm, f"Salary slip for {month_name(year, month)}")
    y -= 10 * mm
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.4)
    c.line(left, y, right, y)

    secret, more = payroll.secret(e["id"]), json.loads(e["details"])
    unpaid = x["unpaid"]
    facts = [("Employee", e["name"]), ("Designation", e["designation"]),
             ("Joining date", f"{to_date(e['joined']):%d-%m-%Y}" if e["joined"] else ""),
             ("PAN", masked(secret.get("pan")).replace("•", "x")),
             ("Bank account", masked(secret.get("bank_account")).replace("•", "x")),
             ("Mobile", more.get("mobile", "")),
             ("Monthly salary", f"Rs. {rupees(slip['rate'])}" if slip["rate"] else ""),
             ("Unpaid leave", f"{float(unpaid):g} days" if unpaid else "Nil"),
             ("Leave balance", f"{float(x['next_opening']):g} days" if e["leave_on"] else "")]
    facts = [f for f in facts if f[1]]
    y -= 6.5 * mm
    half = wide / 2
    for i, (key, value) in enumerate(facts):
        at, line = left + (i % 2) * half, y - (i // 2) * 5.6 * mm
        c.setFont("Helvetica", 9)
        c.setFillColor(GREY)
        c.drawString(at, line, key)
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", fit(value, "Helvetica-Bold", 9.5, half - 32 * mm))
        c.drawString(at + 28 * mm, line, value)
    y -= ((len(facts) + 1) // 2) * 5.6 * mm + 1 * mm

    c.setFillColor(NAVY)
    c.rect(left, y - 6.5 * mm, wide, 6.5 * mm, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(left + 3 * mm, y - 4.5 * mm, "Particulars")
    c.drawRightString(right - 3 * mm, y - 4.5 * mm, "Amount (Rs.)")
    y -= 6.5 * mm
    for i, (text, amount) in enumerate(slip["lines"]):
        if i % 2:
            c.setFillColor(PALE)
            c.rect(left, y - 6 * mm, wide, 6 * mm, stroke=0, fill=1)
        c.setFillColor(NAVY)
        c.setFont("Helvetica", 9.5)
        c.drawString(left + 3 * mm, y - 4.2 * mm, text)
        c.drawRightString(right - 3 * mm, y - 4.2 * mm, rupees(amount))
        y -= 6 * mm
    c.setStrokeColor(NAVY)
    c.setLineWidth(0.8)
    c.line(left, y, right, y)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(left + 3 * mm, y - 5 * mm, "Total paid")
    c.drawRightString(right - 3 * mm, y - 5 * mm, rupees(slip["total"]))
    c.line(left, y - 7 * mm, right, y - 7 * mm)
    words = f"Rupees {in_words(slip['total'])} only"
    c.setFont("Helvetica-Oblique", fit(words, "Helvetica-Oblique", 9, wide))
    c.setFillColor(GREY)
    c.drawString(left, y - 11.5 * mm, words)

    base = top - A4[1] / 2 + 9 * mm
    c.setFont("Helvetica", 9)
    c.setFillColor(NAVY)
    c.drawRightString(right, base + 15 * mm, f"For {slip['firm']}")
    c.drawRightString(right, base, "Authorised signatory")
    c.drawString(left, base, "Employee's signature")
    c.setFillColor(GREY)
    c.setFont("Helvetica", 7)
    c.drawCentredString(A4[0] / 2, base, "Shardul House  |  Payroll Simplified")


def make_slips(payroll, year, month, path, logo, only=None):
    """All slips in one PDF, two to a page; each employee starts on a new page."""
    if not payroll.db.is_locked(year, month):
        raise Problem(f"Please lock {month_name(year, month)} first. Slips are made from final figures only.")
    staff = [e for e in payroll.staff(year, month) if only in (None, e["id"])]
    if not any(slips_for(payroll, e, year, month) for e in staff):
        raise Problem("There is no payment in this month to make a slip for.")
    c = Canvas(path if hasattr(path, "write") else str(path), pagesize=A4)
    c.setTitle(f"Salary slips {month_name(year, month)}")
    c.setAuthor("Shardul House")
    count = 0
    for e in staff:
        slips = slips_for(payroll, e, year, month)
        for i, slip in enumerate(slips):
            draw(c, A4[1] if i % 2 == 0 else A4[1] / 2, payroll, e, slip, year, month, logo)
            count += 1
            if i % 2 == 0 and i + 1 < len(slips):
                c.setStrokeColor(GREY)
                c.setLineWidth(0.4)
                c.setDash(2, 3)
                c.line(8 * mm, A4[1] / 2, A4[0] - 8 * mm, A4[1] / 2)
                c.setDash()
            if i % 2 or i + 1 == len(slips):
                c.showPage()
    c.save()
    return count


def separate_slips(payroll, year, month, folder, logo):
    """One PDF for each employee, for sending individually."""
    made = []
    for e in payroll.staff(year, month):
        if slips_for(payroll, e, year, month):
            safe = "".join(ch for ch in e["name"] if ch.isalnum() or ch in " ._-").strip()
            path = Path(folder) / f"Salary slip {safe} {month_name(year, month)}.pdf"
            make_slips(payroll, year, month, path, logo, e["id"])
            made.append(path)
    return made
