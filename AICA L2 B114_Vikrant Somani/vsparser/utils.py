"""Small shared helpers: amounts, dates, name normalisation, hashing."""
import hashlib
import re
import datetime as dt

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

_MONEY_RE = re.compile(r"-?(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_amount(tok):
    """'1,18,000.50' -> 118000.5 ; '(500.00)' -> -500 ; 'Rs. 10' -> 10 ; else None."""
    if tok is None:
        return None
    if isinstance(tok, (int, float)):
        return float(tok)
    s = str(tok).strip()
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    s = re.sub(r"(?i)^(?:rs\.?|inr|₹)\s*", "", s).replace("₹", "").strip()
    s = re.sub(r"(?i)\s*\(?\s*(dr|cr)\.?\s*\)?$", "", s).strip()
    if s.endswith("-"):
        neg, s = True, s[:-1]
    s = s.replace(" ", "")
    if not s or not _MONEY_RE.fullmatch(s):
        return None
    v = float(s.replace(",", ""))
    return -v if neg else v


def find_amounts(line, require_decimals=False):
    """All money-looking numbers in a line, skipping percentages."""
    toks = line.split()
    out = []
    for i, t in enumerate(toks):
        t2 = t.strip(":;|")
        if not t2 or "%" in t2:
            continue
        if i + 1 < len(toks) and toks[i + 1].startswith("%"):
            continue
        if require_decimals and not re.search(r"\.\d{2}\)?$", t2):
            continue
        v = parse_amount(t2)
        if v is not None:
            out.append(v)
    return out


_DATE_NUM = re.compile(r"(?<![\d/])(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})(?![\d/])")
_DATE_MON = re.compile(r"(?<!\d)(\d{1,2})[\s\-/.]*([A-Za-z]{3,9})[\s\-/.,]*(\d{4}|\d{2})(?!\d)")
_DATE_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")


def _mk(y, m, d):
    y = int(y)
    if y < 100:
        y += 2000
    try:
        return dt.date(y, int(m), int(d)).isoformat()
    except ValueError:
        return None


def parse_date(s):
    """First recognisable date in s -> 'YYYY-MM-DD' (day-first), else None."""
    if not s:
        return None
    s = str(s)
    m = _DATE_ISO.search(s)
    if m:
        return _mk(*m.groups())
    m = _DATE_NUM.search(s)
    if m:
        return _mk(m.group(3), m.group(2), m.group(1))
    for m in _DATE_MON.finditer(s):
        mon = MONTHS.get(m.group(2)[:3].lower())
        if mon:
            r = _mk(m.group(3), mon, m.group(1))
            if r:
                return r
    return None


def find_all_dates(s):
    out = []
    for rx, order in ((_DATE_ISO, "ymd"), (_DATE_NUM, "dmy")):
        for m in rx.finditer(s):
            g = m.groups()
            out.append((m.start(), _mk(*g) if order == "ymd" else _mk(g[2], g[1], g[0])))
    for m in _DATE_MON.finditer(s):
        mon = MONTHS.get(m.group(2)[:3].lower())
        if mon:
            out.append((m.start(), _mk(m.group(3), mon, m.group(1))))
    return [d for _, d in sorted(out) if d]


def norm_inv(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper()).lstrip("0")


_SUFFIX = {"pvt", "private", "ltd", "limited", "llp", "ms", "m", "s", "co", "company", "the",
           "and", "inc", "corp", "corporation", "opc", "india"}


def norm_name(s):
    s = re.sub(r"[^a-z0-9 ]", " ", str(s or "").lower().replace("&", " and "))
    toks = [t for t in s.split() if t not in _SUFFIX]
    return " ".join(toks)


def name_similarity(a, b):
    import difflib
    na, nb = norm_name(a), norm_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    seq = difflib.SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    jac = len(ta & tb) / max(1, len(ta | tb))
    return max(seq, jac * 0.95)


def fy_bounds(today=None):
    today = today or dt.date.today()
    y = today.year if today.month >= 4 else today.year - 1
    return f"{y}-04-01", f"{y + 1}-03-31"


def money(v):
    return f"{float(v or 0):,.2f}"


def r2(v):
    return round(float(v or 0) + 1e-9, 2)
