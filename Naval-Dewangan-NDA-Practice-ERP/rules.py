"""Compliance rules. Pure Python: same input always gives the same answer."""
import calendar
import re
from datetime import date, datetime, timedelta

SCHEMA = {
    "books": ["gstin", "party", "invoice_no", "invoice_date", "taxable_value", "igst", "cgst", "sgst"],
    "gstr2b": ["gstin", "party", "invoice_no", "invoice_date", "taxable_value", "igst", "cgst", "sgst"],
    "msme": ["vendor", "category", "trader", "invoice_no", "acceptance_date", "agreed_days", "amount", "payment_date"],
    "cash": ["date", "party", "type", "mode", "amount", "transporter"],
    "tds": ["deductee", "nature", "tds_amount", "deductible_date", "deduction_date", "deposit_date"],
}
OPTIONAL = {"trader", "transporter", "mode", "party", "agreed_days"}
SHEETS = {"books": "Purchase Register", "gstr2b": "GSTR-2B", "msme": "MSME Payables",
          "cash": "Cash Transactions", "tds": "TDS Register"}


class DataError(ValueError):
    """A problem in the uploaded data, safe to show to the user."""


def to_date(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        try:
            return date(1899, 12, 30) + timedelta(days=round(value))
        except (OverflowError, ValueError):
            raise DataError(f"Unreadable date: {value}")
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise DataError(f"Unreadable date: {text!r} (use DD-MM-YYYY)")


def to_num(value):
    if value in (None, ""):
        return 0.0
    try:
        number = float(value) if isinstance(value, (int, float)) else float(re.sub(r"[₹,\s]", "", str(value)))
    except ValueError:
        raise DataError(f"Unreadable amount: {value!r}")
    if number != number or abs(number) == float("inf"):
        raise DataError(f"Unreadable amount: {value!r}")
    return number


def text(value):
    return "" if value is None else str(value).strip()


def is_yes(value):
    return text(value).lower() in ("y", "yes", "true", "1")


def dmy(d):
    return d.strftime("%d-%m-%Y") if d else ""


# ---------- 1. Purchase register vs GSTR-2B ----------
def norm_invoice(value):
    s = re.sub(r"[^A-Z0-9]", "", text(value).upper())
    return re.sub(r"(^|[A-Z])0+(?=\d)", r"\1", s)


def recon_2b(books, gstr, tolerance=1.0):
    def prep(r):
        return {"gstin": text(r.get("gstin")).upper(), "party": text(r.get("party")), "inv": text(r.get("invoice_no")),
                "taxable": to_num(r.get("taxable_value")),
                "tax": round(sum(to_num(r.get(k)) for k in ("igst", "cgst", "sgst")), 2)}

    b_rows, g_rows = [prep(r) for r in books], [prep(r) for r in gstr]
    used, seen, out, pending, index = set(), set(), [], [], {}
    for i, g in enumerate(g_rows):
        index.setdefault((g["gstin"], norm_invoice(g["inv"])), []).append(i)

    def row(b, g, status, action):
        first = b or g
        return {"gstin": first["gstin"], "party": (b and b["party"]) or (g and g["party"]) or "",
                "inv_books": b["inv"] if b else "", "inv_2b": g["inv"] if g else "",
                "tax_books": b["tax"] if b else None, "tax_2b": g["tax"] if g else None,
                "status": status, "action": action}

    def close(b, g):
        return abs(b["tax"] - g["tax"]) <= tolerance and abs(b["taxable"] - g["taxable"]) <= tolerance

    for b in b_rows:
        key = (b["gstin"], norm_invoice(b["inv"]))
        if key in seen:
            out.append(row(b, None, "Duplicate in books", "Reverse the second entry; claim ITC once only"))
            continue
        seen.add(key)
        match = next((i for i in index.get(key, []) if i not in used), None)
        if match is None:
            pending.append(b)
            continue
        used.add(match)
        g = g_rows[match]
        if close(b, g):
            out.append(row(b, g, "Matched", "Claim ITC"))
        else:
            out.append(row(b, g, "Value mismatch", "Check invoice; get supplier to amend, or correct books"))
    by_gstin = {}
    for i, g in enumerate(g_rows):
        by_gstin.setdefault(g["gstin"], []).append(i)
    for b in pending:
        match = next((i for i in by_gstin.get(b["gstin"], []) if i not in used and close(b, g_rows[i])), None)
        if match is None:
            out.append(row(b, None, "Not in 2B", "Hold ITC; follow up with supplier to file GSTR-1"))
        else:
            used.add(match)
            out.append(row(b, g_rows[match], "Probable match", "Invoice number differs: verify with the bill"))
    out += [row(None, g, "Not in books", "Check whether the purchase is unrecorded or not yours")
            for i, g in enumerate(g_rows) if i not in used]
    return out


# ---------- 2. MSME 45-day ----------
# RBI Bank Rate by effective date. Add a line here when RBI changes it.
BANK_RATES = [(date(2025, 2, 7), 6.50), (date(2025, 4, 9), 6.25), (date(2025, 6, 6), 5.75),
              (date(2025, 12, 5), 5.50), (date(2026, 10, 7), 5.75), (date(2026, 12, 4), 6.25)]


def bank_rate(d):
    rate = BANK_RATES[0][1]
    for start, value in BANK_RATES:
        if d >= start:
            rate = value
    return rate


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def msme_interest(amount, due, end):
    """Compound interest with monthly rests at 3 x Bank Rate, from the day after the due date."""
    start = due + timedelta(days=1)
    balance, accrued, months, d = amount, 0.0, 1, start
    next_rest = add_months(start, 1)
    while d <= end:
        if d >= next_rest:
            balance, accrued = balance + accrued, 0.0
            months += 1
            next_rest = add_months(start, months)
        accrued += balance * 3 * bank_rate(d) / 100 / 365
        d += timedelta(days=1)
    return round(balance + accrued - amount, 2)


def msme(rows, as_on, year_end):
    out = []
    for r in rows:
        accepted, paid = to_date(r.get("acceptance_date")), to_date(r.get("payment_date"))
        amount, category = to_num(r.get("amount")), text(r.get("category"))
        o = {"vendor": text(r.get("vendor")), "inv": text(r.get("invoice_no")), "category": category,
             "amount": amount, "due": "", "paid": dmy(paid), "delay": 0, "interest": 0.0, "disallow": 0.0}
        if not accepted:
            out.append({**o, "status": "Check data", "action": "Acceptance date is missing"})
            continue
        if accepted > as_on:
            continue
        if accepted < date(2000, 1, 1):
            raise DataError(f"Acceptance date looks wrong: {dmy(accepted)}")
        if category.lower() not in ("micro", "small"):
            out.append({**o, "status": "Not covered", "action": "Medium and non-MSME suppliers are outside the 45-day rule"})
            continue
        if is_yes(r.get("trader")):
            out.append({**o, "status": "Not covered", "action": "Trader: 45-day disallowance is not applied"})
            continue
        agreed = to_num(r.get("agreed_days"))
        due = accepted + timedelta(days=int(min(agreed, 45)) if agreed > 0 else 15)
        settled = paid if paid and paid <= as_on else None
        end = settled or as_on
        delay = max(0, (end - due).days)
        o.update(due=dmy(due), paid=dmy(settled), delay=delay,
                 interest=msme_interest(amount, due, end) if delay else 0.0)
        if not delay:
            o["status"] = "Paid in time" if settled else "Not yet due"
            o["action"] = "No action" if settled else "Pay on or before the due date"
        elif not settled or settled > year_end:
            o["disallow"] = amount
            if as_on <= year_end:
                o.update(status="Overdue", action="Pay on or before year end to keep the deduction")
            else:
                o.update(status="Disallowed", action="Add back; deduct in the year of actual payment")
        else:
            o.update(status="Paid late", action="Deduction safe; interest still payable and not deductible")
        out.append(o)
    return out


# ---------- 3. Cash transaction limits ----------
CASH = {
    "payment": (lambda t: t > 10000, "above ₹10,000 per person per day", "36(4) [old 40A(3)]", "Expense disallowed"),
    "transporter": (lambda t: t > 35000, "above ₹35,000 (goods transporter)", "36(6) [old 40A(3) and (3A) provisos]", "Expense disallowed"),
    "receipt": (lambda t: t >= 200000, "₹2,00,000 or more", "186 [old 269ST]", "Penalty equal to the amount received"),
    "loan_accepted": (lambda t: t >= 20000, "₹20,000 or more", "185 [old 269SS]", "Penalty equal to the loan or deposit"),
    "loan_repaid": (lambda t: t >= 20000, "₹20,000 or more", "188 [old 269T]", "Penalty equal to the amount repaid"),
}


def cash_scan(rows):
    groups, bad = {}, []
    for r in rows:
        if (text(r.get("mode")) or "cash").lower() != "cash":
            continue
        d, amount, party = to_date(r.get("date")), to_num(r.get("amount")), text(r.get("party"))
        kind = re.sub(r"[\s-]+", "_", text(r.get("type")).lower())
        if kind == "payment" and is_yes(r.get("transporter")):
            kind = "transporter"
        if not d or kind not in CASH:
            bad.append({"date": dmy(d), "party": party, "type": text(r.get("type")), "count": 1, "amount": amount,
                        "limit": "", "sec": "", "effect": "", "status": "Check data"})
            continue
        g = groups.setdefault((d, party.lower(), kind), {"d": d, "party": party, "type": kind, "count": 0, "amount": 0.0})
        g["count"] += 1
        g["amount"] = round(g["amount"] + amount, 2)
    out = []
    for g in groups.values():
        test, limit, section, effect = CASH[g["type"]]
        hit = test(g["amount"])
        d = g.pop("d")
        out.append({"date": dmy(d), "_sort": (not hit, d), **g, "limit": limit, "sec": section,
                    "effect": effect if hit else "", "status": "Violation" if hit else "Within limit"})
    out.sort(key=lambda x: x.pop("_sort"))
    return out + bad


# ---------- 4. TDS interest ----------
def months_touched(a, b):
    return (b.year - a.year) * 12 + b.month - a.month + 1


def deposit_due(deducted):
    if deducted.month == 3:
        return date(deducted.year, 4, 30)
    return add_months(deducted.replace(day=1), 1).replace(day=7)


def tds(rows, as_on):
    out = []
    for r in rows:
        able, deducted = to_date(r.get("deductible_date")), to_date(r.get("deduction_date"))
        deposited, amount = to_date(r.get("deposit_date")), to_num(r.get("tds_amount"))
        o = {"party": text(r.get("deductee")), "nature": text(r.get("nature")), "amount": amount,
             "deducted": dmy(deducted), "due": "", "deposited": dmy(deposited), "i1": 0.0, "i2": 0.0, "total": 0.0}
        if not able:
            out.append({**o, "status": "Check data", "action": "Deductible date is missing"})
            continue
        end1 = deducted or as_on
        if end1 > able:
            o["i1"] = round(amount * 0.01 * months_touched(able, end1), 2)
        due = None
        if deducted:
            due = deposit_due(deducted)
            o["due"] = dmy(due)
            end2 = deposited or as_on
            if end2 > due:
                o["i2"] = round(amount * 0.015 * months_touched(deducted, end2), 2)
        o["total"] = round(o["i1"] + o["i2"], 2)
        if not deducted:
            o.update(status="Not deducted" if o["total"] else "Pending", action="Deduct and deposit now")
        elif not deposited:
            late = as_on > due
            o.update(status="Not deposited" if late else "Not yet due",
                     action="Deposit with interest immediately" if late else "Deposit by the due date")
        elif o["total"]:
            o.update(status="Delayed", action="Pay interest by challan before filing the statement")
        else:
            o.update(status="In time", action="No action")
        out.append(o)
    return out


# ---------- Run one check and summarise it ----------
def inr(n):
    n = int(round(n or 0))
    s, sign = str(abs(n)), "-" if n < 0 else ""
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
        s = f"{head},{tail}"
    return f"{sign}₹{s}"


TITLES = {"gst": "GST input tax credit", "msme": "MSME payments", "cash": "Cash transactions", "tds": "TDS compliance"}
NEEDS = {"gst": ["books", "gstr2b"], "msme": ["msme"], "cash": ["cash"], "tds": ["tds"]}


def run_check(kind, data, as_on, year_end, tolerance=1.0):
    """Returns rows, summary cards, one observation, one action and the exception count."""
    if kind == "gst":
        rows = recon_2b(data["books"], data["gstr2b"], tolerance)
        matched = sum(x["tax_2b"] for x in rows if x["status"] == "Matched")
        risk = sum(x["tax_books"] for x in rows if x["status"] in ("Not in 2B", "Duplicate in books"))
        risk += sum(max(0, x["tax_books"] - x["tax_2b"]) for x in rows if x["status"] == "Value mismatch")
        exceptions = sum(x["status"] != "Matched" for x in rows)
        cards = [["ITC matched", inr(matched), "ok"], ["ITC at risk", inr(risk), "bad"], ["Lines needing action", exceptions, "warn"]]
        exposure = risk
        note = f"ITC of {inr(risk)} is not supported by GSTR-2B or is booked twice. {exceptions} lines need action."
        action = "Follow up with suppliers before filing GSTR-3B."
    elif kind == "msme":
        rows = msme(data["msme"], as_on, year_end)
        disallow, interest = sum(x["disallow"] for x in rows), sum(x["interest"] for x in rows)
        exceptions = sum(x["delay"] > 0 for x in rows)
        cards = [["Deduction at risk" if as_on <= year_end else "Amount disallowed", inr(disallow), "bad"],
                 ["MSMED interest to date", inr(interest), "warn"], ["Bills past due date", exceptions, "warn"]]
        exposure = disallow
        note = (f"{exceptions} bill(s) to micro and small suppliers crossed the due date. "
                f"Deduction affected: {inr(disallow)}. Interest under the MSMED Act: {inr(interest)}.")
        action = (f"Clear overdue bills on or before {dmy(year_end)}." if disallow and as_on <= year_end
                  else "Review the payment cycle for MSME suppliers.")
    elif kind == "cash":
        rows = cash_scan(data["cash"])
        bad = [x for x in rows if x["status"] == "Violation"]
        expense = sum(x["amount"] for x in bad if x["type"] in ("payment", "transporter"))
        penalty = sum(x["amount"] for x in bad) - expense
        exceptions = len(bad)
        cards = [["Breaches found", exceptions, "bad"], ["Expense disallowance", inr(expense), "warn"],
                 ["Amount exposed to penalty", inr(penalty), "bad"]]
        exposure = expense + penalty
        note = (f"{exceptions} breach(es) of cash limits. Expense at risk: {inr(expense)}. "
                f"Receipts and loans exposed to penalty: {inr(penalty)}.")
        action = "Move these parties to banking channels; document any permitted exception." if bad else "No action."
    elif kind == "tds":
        rows = tds(data["tds"], as_on)
        interest = sum(x["total"] for x in rows)
        exceptions = sum(x["total"] > 0 for x in rows)
        unpaid = sum(x["amount"] for x in rows if x["status"] in ("Not deposited", "Not deducted"))
        cards = [["Interest payable", inr(interest), "bad"], ["Entries in default", exceptions, "warn"],
                 ["TDS still to be paid", inr(unpaid), "bad"]]
        exposure = interest
        note = f"Interest of {inr(interest)} on {exceptions} entry(ies). TDS of {inr(unpaid)} is still to be deducted or deposited."
        action = "Pay the tax and interest before filing the quarterly statement." if interest else "No action."
    else:
        raise DataError("Unknown check")
    return {"rows": rows, "cards": cards, "note": note, "action": action,
            "exceptions": exceptions, "exposure": round(exposure, 2)}
