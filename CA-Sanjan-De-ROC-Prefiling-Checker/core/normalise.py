"""
Normalisation helpers so values from forms, deeds and OCR text can be compared.

  parse_amount("Rs. 1,30,00,000.00/-")     -> 130000000.0
  parse_amount("Rs. 12.00Cr")              -> 120000000.0
  words_to_amount("Rupees Fourteen Crore") -> 140000000
  parse_date("8th June 2026")              -> date(2026, 6, 8)
  norm_name("M/s Sarat Chatterjee & Co. Pvt. Ltd.") -> "SARAT CHATTERJEE AND CO PRIVATE LIMITED"
"""
from __future__ import annotations

import re
from datetime import date, datetime

try:
    from rapidfuzz import fuzz as _fuzz
except ImportError:          # pragma: no cover - fallback keeps the app working
    _fuzz = None
    import difflib

# ----------------------------------------------------------------- amounts
_UNIT = {
    "crore": 1e7, "crores": 1e7, "cr": 1e7, "crs": 1e7,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "lacks": 1e5, "l": 1e5,
    "million": 1e6, "mn": 1e6, "millions": 1e6,
    "billion": 1e9, "bn": 1e9,
    "thousand": 1e3, "k": 1e3,
}
_AMT_RX = re.compile(
    r"(?:rs\.?|inr|₹)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(crores?|crs?|lakhs?|lacs?|lacks|million|mn|billion|bn|thousand)?\b",
    re.I)


def parse_amount(text: str | None) -> float | None:
    """First amount in `text`, honouring Indian units (Cr / Lakh)."""
    if not text:
        return None
    t = text.replace("O", "0") if re.fullmatch(r"[\d,O.]+", text.strip()) else text
    m = _AMT_RX.search(t)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    return num * _UNIT.get(unit, 1)


def all_amounts(text: str, min_value: float = 1000) -> list[float]:
    out = []
    for m in _AMT_RX.finditer(text or ""):
        try:
            v = float(m.group(1).replace(",", "")) * _UNIT.get((m.group(2) or "").lower(), 1)
        except ValueError:
            continue
        if v >= min_value:
            out.append(v)
    return out


_ONES = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SCALES = {"hundred": 100, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
           "million": 1e6, "crore": 1e7, "crores": 1e7, "billion": 1e9}


def words_to_amount(text: str | None) -> float | None:
    """'Rupees One Hundred And Thirty Million only' -> 130000000."""
    if not text:
        return None
    toks = re.findall(r"[a-z]+", text.lower().replace("-", " "))
    total = current = 0.0
    seen = False
    for t in toks:
        if t in _ONES:
            current += _ONES[t]; seen = True
        elif t in _TENS:
            current += _TENS[t]; seen = True
        elif t == "hundred":
            current = (current or 1) * 100; seen = True
        elif t in _SCALES:
            scale = _SCALES[t]
            # Indian / international scales: fold the running group into the total
            total += (current or 1) * scale
            current = 0; seen = True
        elif t in ("and", "rupees", "rupee", "rs", "only", "inr", "paise"):
            continue
    return total + current if seen else None


def fmt_inr(v: float | None) -> str:
    """130000000 -> '₹13,00,00,000'"""
    if v is None:
        return "-"
    neg, v = v < 0, abs(round(v))
    s = str(int(v))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = head + "," + tail
    return ("-" if neg else "") + "₹" + s


# ------------------------------------------------------------------- dates
_MONTHS = {m: i + 1 for i, m in enumerate(
    "january february march april may june july august september october november december".split())}
_MONTHS.update({k[:3]: v for k, v in list(_MONTHS.items())})
_MONTHS["sept"] = 9


def parse_date(text: str | None) -> date | None:
    if not text:
        return None
    t = text.strip()
    m = re.search(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b", t)
    if m:
        d, mo, y = map(int, m.groups())
        try:
            return date(y, mo, d)
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s.]+(?:day[\s.,]+of[\s.]+)?([A-Za-z]+)[,.\s]+(\d{4})\b", t)
    if m and m.group(2).lower() in _MONTHS:
        try:
            return date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
        except ValueError:
            return None
    m = re.search(r"\b([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", t)
    if m and m.group(1).lower() in _MONTHS:
        try:
            return date(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))
        except ValueError:
            return None
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        return date(*map(int, m.groups()))
    return None


def fmt_date(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "-"


# ------------------------------------------------------------------- names
_NAME_SUBS = [
    (r"\bM\s*[/I1]\s*S\.?\s+", ""),        # M/s (OCR often reads "Mis")
    (r"&", " AND "),
    (r"\bPVT\b\.?", "PRIVATE"),
    (r"\bPRIV\b\.?", "PRIVATE"),
    (r"\bLTD\b\.?", "LIMITED"),
    (r"\bCO\b\.?", "CO"),
    (r"\bCORPN\b\.?", "CORPORATION"),
    (r"\bTHE\s+", ""),
]


def norm_name(text: str | None) -> str:
    if not text:
        return ""
    t = text.upper()
    for rx, rep in _NAME_SUBS:
        t = re.sub(rx, rep, t)
    t = re.sub(r"[^A-Z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def similarity(a: str, b: str) -> float:
    """0-100 similarity of two names after normalisation."""
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return 0.0
    if _fuzz:
        return float(_fuzz.token_sort_ratio(a, b))
    return 100.0 * difflib.SequenceMatcher(None, " ".join(sorted(a.split())), " ".join(sorted(b.split()))).ratio()


def same_amount(a: float | None, b: float | None, tol: float = 1.0) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol


def days_between(a: date | None, b: date | None) -> int | None:
    return (b - a).days if a and b else None


def today() -> date:
    return datetime.now().date()


_W1 = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen "
       "Sixteen Seventeen Eighteen Nineteen").split()
_W10 = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def _two(n: int) -> str:
    return _W1[n] if n < 20 else _W10[n // 10] + ("" if n % 10 == 0 else " " + _W1[n % 10])


def _three(n: int) -> str:
    h, r = divmod(n, 100)
    return " ".join(x for x in [(_W1[h] + " Hundred") if h else "", _two(r) if r else ""] if x)


def amount_in_words(v: float | None) -> str:
    """12345678 -> 'Rupees One Crore Twenty Three Lakh Forty Five Thousand Six Hundred Seventy Eight only'"""
    if v is None:
        return ""
    n = int(round(v))
    if n == 0:
        return "Rupees Zero only"
    parts = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append((amount_in_words(crore).replace("Rupees ", "").replace(" only", "") if crore > 99 else _two(crore)) + " Crore")
    if lakh:
        parts.append(_two(lakh) + " Lakh")
    if thousand:
        parts.append(_two(thousand) + " Thousand")
    if n:
        parts.append(_three(n))
    return "Rupees " + " ".join(parts) + " only"
