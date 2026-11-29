"""Parse supplier-invoice text into fields and run control checks against vendor master, DoA and VAT policy."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

NUM = r"-?\d[\d,]*\.\d{1,3}"
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def _n(s: str) -> float:
    return float(s.replace(",", ""))


def _date(s: str):
    s = re.sub(r"(?<=[-/ ])([A-Za-z0-9]{3})(?=[-/ ])", lambda m: m.group(1).replace("0", "o").replace("1", "l") if not m.group(1).isdigit() else m.group(1), s.strip())
    for fmt in ("%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y"):
        try:
            return pd.to_datetime(s, format=fmt)
        except Exception:
            continue
    try:
        return pd.to_datetime(s, dayfirst=True)
    except Exception:
        return pd.NaT


@dataclass
class Invoice:
    vendor: str = ""
    vat_reg: str = ""
    number: str = ""
    date: pd.Timestamp = pd.NaT
    due: pd.Timestamp = pd.NaT
    subtotal: float | None = None
    vat: float | None = None
    total: float | None = None
    vat_rate_text: str = ""
    bank: str = ""
    iban: str = ""
    items: list[dict] = field(default_factory=list)
    source: str = ""
    engine: str = ""
    confidence: float | None = None

    def fields(self) -> dict:
        return {"Vendor": self.vendor, "VAT reg no": self.vat_reg or "-", "Invoice no": self.number,
                "Invoice date": None if pd.isna(self.date) else self.date.date(), "Due date": None if pd.isna(self.due) else self.due.date(),
                "Sub-total": self.subtotal, "VAT": self.vat, "Total": self.total, "Bank": self.bank, "IBAN": self.iban}


def parse_invoice(text: str, source: str = "", engine: str = "", confidence: float | None = None) -> Invoice:
    inv = Invoice(source=source, engine=engine, confidence=confidence)
    text = re.sub(r"\.{2,}", "  ", text)                 # OCR often turns table rules into runs of dots
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    flat = "\n".join(lines)
    skip = re.compile(r"invoice|bill to|date|due|vat|description|total|sub-total|bank|iban|qty|page", re.I)
    for l in lines[:8]:
        if not skip.search(l) and not re.search(r"\d{3,}", l):
            inv.vendor = l; break
    m = re.search(r"VAT\s*Reg(?:istration)?\.?\s*(?:No\.?|Number)?\s*[:.]?\s*([A-Z]{0,2}\d{6,})", flat, re.I)
    inv.vat_reg = m.group(1) if m else ""
    m = re.search(r"Invoice\s*(?:No\.?|Number|#)\s*[:.]?\s*([A-Z0-9][A-Z0-9\-/]{2,})", flat, re.I)
    inv.number = m.group(1) if m else ""
    m = re.search(r"Invoice\W{0,3}Date\W{0,3}(\d{1,2}[-/ ][A-Za-z0-9]{1,9}[-/ ]\d{2,4})", flat, re.I)
    inv.date = _date(m.group(1)) if m else pd.NaT
    m = re.search(r"Due\W{0,3}Date\W{0,3}(\d{1,2}[-/ ][A-Za-z0-9]{1,9}[-/ ]\d{2,4})", flat, re.I)
    inv.due = _date(m.group(1)) if m else pd.NaT
    m = re.search(r"Sub[\s-]*total\D{0,12}(" + NUM + ")", flat, re.I)
    inv.subtotal = _n(m.group(1)) if m else None
    m = re.search(r"VAT\s*(\d+(?:\.\d+)?\s*%)?\s*[:\-]?\s*(" + NUM + ")", flat.split("Sub-total")[-1] if "Sub-total" in flat else flat, re.I)
    if m:
        inv.vat_rate_text = (m.group(1) or "").strip()
        inv.vat = _n(m.group(2))
    m = re.search(r"(?<![-\w])TOTAL[^\n\d-]{0,18}(" + NUM + ")", flat, re.I)
    inv.total = _n(m.group(1)) if m else None
    m = re.search(r"Bank\s*[:.]?\s*([A-Za-z ()&]+?)(?:\s{2,}|\s+IBAN|$)", flat, re.I | re.M)
    inv.bank = m.group(1).strip() if m else ""
    m = re.search(r"IBAN\s*[:.]?\s*([A-Z]{2}\d{2}(?:\s?[A-Z0-9]{3,5}){3,8})", flat, re.I)
    inv.iban = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    for l in lines:                                   # item rows: <description> <qty> <unit price> <amount>
        mm = re.match(r"^(?P<d>[A-Za-z][\w\s\-\.\(\)/&]+?)\s+(?P<q>\d+(?:\.\d+)?)\s+(?P<p>" + NUM + r")\s+(?P<a>" + NUM + r")\s*$", l)
        if mm and not re.match(r"(sub|total|vat)", mm["d"], re.I):
            inv.items.append({"Description": mm["d"].strip(), "Qty": float(mm["q"]), "Unit price": _n(mm["p"]), "Amount": _n(mm["a"])})
    if inv.subtotal is None and inv.items:
        inv.subtotal = round(sum(i["Amount"] for i in inv.items), 3)
    return inv


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def validate_invoice(inv: Invoice, vendors: pd.DataFrame | None, known_numbers: set[tuple[str, str]] | None, kb=None,
                     vendor_banks: dict | None = None) -> pd.DataFrame:
    """Return a findings table: Severity (High/Medium/Low/OK), Check, Finding, Policy reference."""
    th = (lambda k, d: kb.threshold(k, d)) if kb else (lambda k, d: d)
    cite = (lambda k: kb.cite(k)) if kb else (lambda k: "")
    out = []
    add = lambda sev, chk, msg, ref="": out.append({"Severity": sev, "Check": chk, "Finding": msg, "Policy reference": ref})

    # 1 vendor master
    approved = False
    if vendors is not None and len(vendors):
        names = {_norm(v): v for v in vendors["Vendor"]}
        approved = _norm(inv.vendor) in names
        if approved:
            add("OK", "Vendor master", f"'{inv.vendor}' is an approved vendor.")
        else:
            add("High", "Vendor master", f"'{inv.vendor}' is NOT in the approved vendor master - block payment pending onboarding checks.", "[POL-05 - 1. Vendor onboarding]")
    # 2 VAT registration
    if not inv.vat_reg:
        add("High", "VAT registration", "No supplier VAT registration number on the invoice - input VAT is not recoverable.", "[POL-07]")
    else:
        add("OK", "VAT registration", f"VAT reg no {inv.vat_reg} present.")
    # 3 arithmetic and VAT rate
    rate = th("vat_rate_standard", 5.0) / 100
    tol = th("invoice_arithmetic_tolerance", 0.5)
    if inv.subtotal is not None and inv.vat is not None and inv.total is not None:
        exp_vat = round(inv.subtotal * rate, 3)
        if abs(inv.vat - exp_vat) > tol:
            add("High", "VAT calculation", f"VAT charged OMR {inv.vat:,.3f} but {rate:.0%} of the sub-total is OMR {exp_vat:,.3f} (difference {inv.vat - exp_vat:+,.3f}).", cite("vat_rate_standard"))
        else:
            add("OK", "VAT calculation", f"VAT of OMR {inv.vat:,.3f} agrees with {rate:.0%} of sub-total.")
        if abs(inv.subtotal + inv.vat - inv.total) > tol:
            add("High", "Footing", f"Sub-total + VAT = {inv.subtotal + inv.vat:,.3f} but the invoice total is {inv.total:,.3f}.", cite("invoice_arithmetic_tolerance"))
    else:
        add("Medium", "Extraction", "Could not read sub-total / VAT / total reliably - manual review needed.")
    if inv.items and inv.subtotal is not None:
        s = sum(i["Amount"] for i in inv.items)
        if abs(s - inv.subtotal) > tol:
            if inv.engine in ("rapidocr", "tesseract"):
                add("Low", "Line items", f"OCR read only part of the item table ({s:,.3f} of {inv.subtotal:,.3f}); header totals are consistent - verify lines against the image.")
            else:
                add("Medium", "Line items", f"Line items add to {s:,.3f} but the sub-total is {inv.subtotal:,.3f}.")
        for i in inv.items:
            if abs(i["Qty"] * i["Unit price"] - i["Amount"]) > tol:
                add("Medium", "Line items", f"'{i['Description']}': {i['Qty']:g} x {i['Unit price']:,.3f} <> {i['Amount']:,.3f}.")
    # 4 duplicates
    if known_numbers is not None and inv.number:
        if (_norm(inv.vendor), _norm(inv.number)) in known_numbers:
            add("High", "Duplicate", f"Invoice {inv.number} from {inv.vendor} has already been processed - possible duplicate payment.", "[POL-05 - 2. Invoice checking]")
        else:
            add("OK", "Duplicate", "No earlier invoice with the same vendor and number.")
    # 5 DoA
    if inv.total is not None:
        lim = [("Department head", th("doa_department_head_limit", 5000)), ("Finance Manager", th("doa_finance_manager_limit", 15000)),
               ("CFO", th("doa_cfo_limit", 50000)), ("CEO", th("doa_ceo_limit", 150000))]
        who = next((n for n, l in lim if inv.total <= l), "Board of Directors")
        sev = "OK" if who in ("Department head", "Finance Manager") else "Medium" if who == "CFO" else "High"
        add(sev, "Delegation of authority", f"Total OMR {inv.total:,.3f} requires approval by: {who}.", cite("doa_cfo_limit"))
    # 6 dates
    if not pd.isna(inv.date) and not pd.isna(inv.due):
        add("OK" if inv.due >= inv.date else "Medium", "Dates", f"Credit period {(inv.due - inv.date).days} days." if inv.due >= inv.date else "Due date is before invoice date.")
    # 7 bank details vs master
    if vendor_banks and inv.iban and approved:
        known = vendor_banks.get(_norm(inv.vendor))
        if known and _norm(known) != _norm(inv.iban):
            add("High", "Bank details", "IBAN differs from the bank account on the vendor master - possible payment-diversion fraud.", "[POL-05 - 1. Vendor onboarding]")
    elif inv.iban and not approved:
        add("Medium", "Bank details", f"Bank account {inv.iban} is unverified (vendor not in master).", "[POL-05 - 1. Vendor onboarding]")
    return pd.DataFrame(out)
