"""Find structured fields in receipt text: amount, currency, dates, invoice number, vendor."""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

CURRENCY_MARKERS = [
    (re.compile(r"₹|\bRs\.?(?=\s*\d)|\bINR\b", re.I), "INR"),
    (re.compile(r"\bUSD\b|US\$|\$(?=\s*\d)", re.I), "USD"),
    (re.compile(r"€|\bEUR\b", re.I), "EUR"),
    (re.compile(r"£|\bGBP\b", re.I), "GBP"),
    (re.compile(r"\bAED\b|\bDhs?\b", re.I), "AED"),
    (re.compile(r"\bSGD\b|S\$", re.I), "SGD"),
]

AMOUNT_RE = re.compile(
    r"(?<![\d/.-])(\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+\.\d{1,2}|\d{2,7})(?![\d/%]|\s*(?:mbps|gb|kg|km|%))",
    re.I)
TOTAL_KEYWORDS = [
    (re.compile(r"grand\s*total|total\s*amount\s*(?:paid|payable|due)?|amount\s*payable|net\s*payable|"
                r"amount\s*due|balance\s*due|total\s*paid|net\s*amount|total\s*\(?(?:incl|inr|rs|usd)", re.I), 3),
    (re.compile(r"\btotal\b|\bamount\b|\bpaid\b|\bfare\b", re.I), 1),
]
NOT_TOTAL = re.compile(r"sub\s*-?\s*total|discount|savings|tax\b|gst|cgst|sgst|igst|vat|round\s*off|tip|change\b",
                       re.I)

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b"), "dmy_or_mdy"),
    (re.compile(r"\b(\d{1,2})[\s-]*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s,'-]*(\d{2,4})\b", re.I),
     "d_mon_y"),
    (re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b", re.I),
     "mon_d_y"),
]
DATE_HINT = re.compile(r"date|dated|dt\b|issued|billed|bill\s*date|invoice\s*date", re.I)
INVOICE_RE = re.compile(
    r"\b(?:invoice|inv|bill|receipt|order|txn|transaction|booking|pnr|ticket|folio|confirmation)[ \t]*"
    r"(?:no\.?|number|num|#|id|ref(?:erence)?)?[ \t]*[:#.\-]?[ \t]*([A-Z0-9][A-Z0-9\-/]{2,30})", re.I)
INVOICE_STOP = {"date", "dated", "number", "details", "amount", "total", "summary", "copy", "for", "to"}


def _to_dec(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def _year(y: int) -> int:
    return y + 2000 if y < 100 else y


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(_year(y), m, d)
    except ValueError:
        return None


def find_dates(text: str, month_first: bool = False) -> list[tuple[date, bool]]:
    """Return (date, near_a_date_label) in reading order, limited to plausible receipt dates."""
    out: list[tuple[date, bool]] = []
    today = date.today()
    lo = today - timedelta(days=3 * 365)
    for line in text.splitlines():
        hint = bool(DATE_HINT.search(line))
        for rx, kind in DATE_PATTERNS:
            for m in rx.finditer(line):
                g = m.groups()
                d = None
                if kind == "ymd":
                    d = _safe_date(int(g[0]), int(g[1]), int(g[2]))
                elif kind == "dmy_or_mdy":
                    a, b, y = int(g[0]), int(g[1]), int(g[2])
                    d = _safe_date(y, a, b) if month_first else _safe_date(y, b, a)
                    if d is None:
                        d = _safe_date(y, b, a) if month_first else _safe_date(y, a, b)
                elif kind == "d_mon_y":
                    d = _safe_date(int(g[2]), MONTHS[g[1][:3].lower()], int(g[0]))
                elif kind == "mon_d_y":
                    d = _safe_date(int(g[2]), MONTHS[g[0][:3].lower()], int(g[1]))
                if d and lo <= d <= today + timedelta(days=1):
                    out.append((d, hint))
    return out


def find_amount(text: str) -> Decimal | None:
    best: tuple[int, int, Decimal] | None = None  # (priority, line index, value)
    all_values: list[Decimal] = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        values = []
        for m in AMOUNT_RE.finditer(line):
            v = _to_dec(m.group(1))
            if v is None or v <= 0:
                continue
            # skip things that look like years or long reference numbers
            if "." not in m.group(1) and "," not in m.group(1) and (1990 <= v <= 2100 or v > 999999):
                continue
            values.append(v)
        all_values += values
        if not values:
            continue
        if NOT_TOTAL.search(line) and not re.search(r"grand\s*total|total\s*amount", line, re.I):
            continue
        for rx, prio in TOTAL_KEYWORDS:
            if rx.search(line):
                cand = (prio, i, max(values))
                if best is None or cand[:2] > best[:2]:
                    best = cand
                break
        else:
            # value on the line after a "Total" label (common in OCR output)
            if i > 0 and re.search(r"total|amount\s*(due|payable)", lines[i - 1], re.I) \
                    and not AMOUNT_RE.search(lines[i - 1]):
                cand = (2, i, max(values))
                if best is None or cand[:2] > best[:2]:
                    best = cand
    if best:
        return best[2].quantize(Decimal("0.01"))
    decimals = [v for v in all_values if v != v.to_integral_value()]
    pool = decimals or all_values
    return max(pool).quantize(Decimal("0.01")) if pool else None


def find_currency(text: str, default: str) -> str:
    counts = {}
    for rx, code in CURRENCY_MARKERS:
        n = len(rx.findall(text))
        if n:
            counts[code] = n
    return max(counts, key=counts.get) if counts else default


def find_invoice_number(text: str) -> str:
    for line in text.splitlines():
        for m in INVOICE_RE.finditer(line):
            cand = m.group(1).strip("-/.")
            if cand.lower() in INVOICE_STOP or not re.search(r"\d", cand) or len(cand) < 3:
                continue
            if re.fullmatch(r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}", cand):  # a date, not a number
                continue
            return cand[:60]
    return ""


def find_vendor(text: str) -> str:
    for line in text.splitlines()[:6]:
        s = line.strip()
        if len(s) < 3 or not re.search(r"[A-Za-z]{3}", s):
            continue
        if re.search(r"invoice|receipt|tax|bill\b|gstin|date|page", s, re.I):
            continue
        return s[:80]
    return ""


def extract_fields(text: str, *, base_currency: str = "INR", locale: str = "en-IN") -> dict:
    month_first = locale.lower().endswith("-us")
    dates = find_dates(text, month_first=month_first)
    hinted = [d for d, h in dates if h]
    chosen = hinted[0] if hinted else (dates[0][0] if dates else None)
    amount = find_amount(text)
    return {
        "amount": str(amount) if amount is not None else None,
        "currency": find_currency(text, base_currency),
        "invoice_date": chosen.isoformat() if chosen else None,
        "expense_date": chosen.isoformat() if chosen else None,
        "invoice_number": find_invoice_number(text) or None,
        "vendor": find_vendor(text) or None,
    }


def extract_type_fields(text: str, fields: list[dict]) -> dict:
    """Suggest values for an expense type's extra fields from the receipt text."""
    out = {}
    low = text.lower()
    for f in fields:
        key, ftype = f.get("key", ""), f.get("type")
        if ftype in ("select", "yesno"):
            for opt in f.get("options") or []:
                if opt.lower() in low and opt.lower() not in ("yes", "no"):
                    out[key] = opt
                    break
        elif ftype == "number" and ("mbps" in key or "bandwidth" in key):
            m = re.search(r"(\d{2,5})\s*mbps", low)
            if m:
                out[key] = m.group(1)
    if any(f.get("key") == "flight_scope" for f in fields) and "flight_scope" not in out:
        if re.search(r"international|\b(?:dxb|lhr|jfk|sin|sfo|cdg|fra)\b", low):
            out["flight_scope"] = "International"
        elif re.search(r"\b(?:del|bom|blr|maa|ccu|hyd|goi|pnq|amd)\b.*\b(?:del|bom|blr|maa|ccu|hyd|goi|pnq|amd)\b", low):
            out["flight_scope"] = "Domestic"
    return out
