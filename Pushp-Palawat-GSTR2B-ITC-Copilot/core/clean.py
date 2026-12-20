"""Normalisation of GSTINs, invoice numbers, dates, amounts and document types."""
import re
from datetime import date, datetime, timedelta

_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]{3}$")
_DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y",
                 "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%Y-%m-%d", "%Y/%m/%d")


def is_blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and value != value:
        return True
    return str(value).strip().lower() in ("", "nan", "nat", "none")


def text(value) -> str:
    if is_blank(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def normalise_gstin(value) -> str:
    return re.sub(r"[^0-9A-Z]", "", text(value).upper())


def gstin_check_digit(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        product = _CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _CHARS[(36 - total % 36) % 36]


def valid_gstin(gstin: str) -> bool:
    return bool(_GSTIN_RE.match(gstin)) and gstin_check_digit(gstin[:14]) == gstin[14]


def invoice_key(value) -> str:
    """'INV/001', 'inv-1' and 'INV 0001' all give 'INV1'."""
    groups = re.findall(r"[A-Z]+|\d+", text(value).upper())
    parts, previous_was_number = [], False
    for group in groups:
        is_number = group.isdigit()
        if is_number:
            group = group.lstrip("0") or "0"
            if previous_was_number:
                parts.append("/")  # keeps 1/23 distinct from 12/3
        parts.append(group)
        previous_was_number = is_number
    return "".join(parts)


def parse_date(value):
    """Return a date, or None if it cannot be read. Text dates are read day-first."""
    if is_blank(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        return date(1899, 12, 30) + timedelta(days=int(value)) if 20000 < value < 80000 else None
    s = str(value).strip().split(" 00:00")[0]
    if re.fullmatch(r"\d{5}(\.0+)?", s):
        return parse_date(float(s))
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_amount(value):
    """Return a float rounded to 2 places; 0 for blank; None if unreadable."""
    if is_blank(value):
        return 0.0
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    s = re.sub(r"(?i)rs\.?|inr|₹|,|\s", "", str(value))
    if s in ("", "-"):
        return 0.0
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        number = float(s)
    except ValueError:
        return None
    return round(number, 2) if number - number == 0 else None


def document_type(value) -> str:
    s = re.sub(r"[^a-z]", "", text(value).lower())
    if s in ("c", "cn", "cdn") or "credit" in s:
        return "Credit Note"
    if s in ("d", "dn") or "debit" in s:
        return "Debit Note"
    return "Invoice"


def financial_year(d) -> str:
    if d is None or d != d:
        return ""
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{(start + 1) % 100:02d}"
