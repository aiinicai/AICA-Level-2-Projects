"""Statutory due-date master. Pure Python: give a service and a period, get the normal due date.

Extensions are not written here. The proprietor records them in the app with the notification number.
Income-tax form numbers follow the Income-tax Rules, 2026 (Form 138 = old 24Q, Form 140 = old 26Q).
"""
import calendar
import re
from datetime import date

# code: name, module, frequency, normal due date in words, needs the proprietor's review
SERVICES = {
    "GSTR1": ("GSTR-1 (monthly)", "GST", "monthly", "11th of next month", True),
    "GSTR3B": ("GSTR-3B (monthly)", "GST", "monthly", "20th of next month", True),
    "GSTR1Q": ("GSTR-1 (QRMP)", "GST", "quarterly", "13th after the quarter", True),
    "GSTR3BQ": ("GSTR-3B (QRMP)", "GST", "quarterly", "22nd after the quarter (24th in some states)", True),
    "PMT06": ("PMT-06 (QRMP payment)", "GST", "monthly_q", "25th of next month, first two months of a quarter", False),
    "CMP08": ("CMP-08 (composition)", "GST", "quarterly", "18th after the quarter", True),
    "GSTR9": ("GSTR-9 annual return", "GST", "yearly", "31 December after the year", True),
    "TDSPAY": ("TDS payment", "TDS", "monthly", "7th of next month; March by 30 April", False),
    "TDSRET": ("TDS statement (138 / 140)", "TDS", "quarterly", "31 Jul, 31 Oct, 31 Jan, 31 May", True),
    "PFESI": ("PF and ESI", "Payroll", "monthly", "15th of next month", False),
    "ADVTAX": ("Advance tax instalment", "Income Tax", "advtax", "15 Jun, 15 Sep, 15 Dec, 15 Mar", False),
    "ITR": ("Income-tax return", "Income Tax", "yearly", "31 Jul / 31 Aug / 31 Oct by type of client", True),
    "TAXAUDIT": ("Tax audit report", "Audit", "yearly", "30 September after the year", True),
    "AOC4": ("ROC: AOC-4", "ROC", "yearly", "30 October (AGM on 30 September)", True),
    "MGT7": ("ROC: MGT-7 / 7A", "ROC", "yearly", "29 November (AGM on 30 September)", True),
    "LLP11": ("LLP Form 11", "ROC", "yearly", "30 May after the year", True),
    "LLP8": ("LLP Form 8", "ROC", "yearly", "30 October after the year", True),
}
YEARLY = {"GSTR9": (12, 31), "TAXAUDIT": (9, 30), "AOC4": (10, 30), "MGT7": (11, 29), "LLP11": (5, 30), "LLP8": (10, 30)}
NEXT_MONTH = {"GSTR1": 11, "GSTR3B": 20, "GSTR1Q": 13, "GSTR3BQ": 22, "PMT06": 25, "CMP08": 18, "PFESI": 15}


def shift(y, m, k):
    t = y * 12 + m - 1 + k
    return t // 12, t % 12 + 1


def fy_of(d):
    """Start year of the financial year that holds date d."""
    return d.year if d.month > 3 else d.year - 1


def periods(code, fy):
    freq = SERVICES[code][2]
    if freq in ("monthly", "monthly_q"):
        months = [shift(fy, 4, k) for k in range(12) if freq == "monthly" or k % 3 != 2]
        return [f"{y}-{m:02d}" for y, m in months]
    if freq in ("quarterly", "advtax"):
        return [f"FY{fy}-Q{q}" for q in (1, 2, 3, 4)]
    return [f"FY{fy}"]


def label(period):
    if re.fullmatch(r"\d{4}-\d{2}", period):
        return date(int(period[:4]), int(period[5:]), 1).strftime("%b %Y")
    fy = int(period[2:6])
    span = f"{fy}-{(fy + 1) % 100:02d}"
    return f"{period[7:]} {span}" if "-Q" in period else f"FY {span}"


def due(code, period, entity_type="", tax_audit=False):
    """Normal due date before any extension."""
    if re.fullmatch(r"\d{4}-\d{2}", period):
        y, m = int(period[:4]), int(period[5:])
    else:
        fy = int(period[2:6])
        q = int(period[-1]) if "-Q" in period else 4
        if code == "ADVTAX":
            return [date(fy, 6, 15), date(fy, 9, 15), date(fy, 12, 15), date(fy + 1, 3, 15)][q - 1]
        y, m = shift(fy, 3, q * 3)
    if code in YEARLY:
        return date(y, *YEARLY[code])
    if code == "ITR":
        if tax_audit or entity_type == "Company":
            return date(y, 10, 31)
        return date(y, 7, 31) if entity_type in ("Individual", "HUF") else date(y, 8, 31)
    ny, nm = shift(y, m, 1)
    if code == "TDSPAY":
        return date(ny, 4, 30) if m == 3 else date(ny, nm, 7)
    if code == "TDSRET":
        return date(ny, 5, 31) if m == 3 else date(ny, nm, calendar.monthrange(ny, nm)[1])
    return date(ny, nm, NEXT_MONTH[code])


def falling_in(code, month, entity_type="", tax_audit=False):
    """(period, due date) pairs whose normal due date falls in month 'YYYY-MM'."""
    fy = fy_of(date(int(month[:4]), int(month[5:]), 1))
    for p in periods(code, fy - 1) + periods(code, fy):
        d = due(code, p, entity_type, tax_audit)
        if d.strftime("%Y-%m") == month:
            yield p, d


# ---------- Advance tax ----------
def months_from_april(year, paid_on):
    return max(0, (paid_on.year - year) * 12 + paid_on.month - 4 + 1)


def advance_tax(fy, tax, credits, paid, balance_paid_on):
    """Instalments and interest under sections 425 and 424, Income-tax Act 2025 [old 234C and 234B].

    tax = estimated tax for the year, credits = TDS and TCS, paid = amounts paid in each of the four windows.
    Regular taxpayers only: not for presumptive cases, capital gains or other income that arises late in the year.
    """
    net = max(0.0, tax - credits)
    liable = net >= 10000
    rows, total, running = [], 0.0, 0.0
    plan = [(date(fy, 6, 15), 15, 12, 3), (date(fy, 9, 15), 45, 36, 3), (date(fy, 12, 15), 75, 75, 3), (date(fy + 1, 3, 15), 100, 100, 1)]
    for (d, percent, safe, months), amt in zip(plan, paid):
        running += amt
        target = net * percent / 100
        short = max(0.0, target - running) if liable else 0.0
        charge = 0.0 if running >= net * safe / 100 else (short // 100 * 100) * 0.01 * months
        total += charge
        rows.append({"due": d.isoformat(), "percent": percent, "target": round(target, 2), "paid": round(running, 2),
                     "short": round(short, 2), "interest": round(charge, 2)})
    gap = net - running
    months = months_from_april(fy + 1, balance_paid_on)
    b = (gap // 100 * 100) * 0.01 * months if liable and running < net * 0.9 and gap > 0 else 0.0
    return {"net": round(net, 2), "liable": liable, "rows": rows, "deferment": round(total, 2), "default": round(b, 2),
            "months": months, "balance": round(max(0.0, gap), 2)}
