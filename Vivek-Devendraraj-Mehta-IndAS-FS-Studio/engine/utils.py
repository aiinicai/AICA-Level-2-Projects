"""Shared helpers: rounding (matches Excel ROUND), Indian number format, safe text placeholders, dates."""
import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

import pandas as pd


def rnd(x, d=2):
    """Round half away from zero, identical to Excel ROUND."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return 0.0
    q = Decimal(1).scaleb(-d)
    return float(Decimal(str(float(x))).quantize(q, rounding=ROUND_HALF_UP))


def num(x):
    try:
        if x is None or (isinstance(x, float) and pd.isna(x)) or str(x).strip() == "":
            return 0.0
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def _group_indian(int_str):
    if len(int_str) <= 3:
        return int_str
    head, tail = int_str[:-3], int_str[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


GROUPING = {"v": "indian"}  # set from settings 'number_grouping' when the configuration loads


def fmt(x, d=2, grouping=None, blank_zero=True, brackets=True):
    """Format a number: Indian (or international) grouping, negatives in brackets, zero as '-'."""
    grouping = grouping or GROUPING["v"]
    if x is None or isinstance(x, str):
        return x or ""
    v = rnd(x, d)
    if blank_zero and abs(v) < 10 ** (-d) / 2:
        return "-"
    s = f"{abs(v):.{d}f}"
    ip, _, dp = s.partition(".")
    ip = _group_indian(ip) if grouping == "indian" else f"{int(ip):,}"
    out = ip + ("." + dp if dp else "")
    if v < 0:
        return f"({out})" if brackets else f"-{out}"
    return out


class _SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def fill(text, ctx):
    """Replace {placeholders}; unknown ones are left untouched."""
    if not isinstance(text, str):
        return "" if text is None or (isinstance(text, float) and pd.isna(text)) else str(text)
    try:
        return text.format_map(_SafeDict(ctx))
    except (ValueError, IndexError):
        return re.sub(r"\{(\w+)\}", lambda m: str(ctx.get(m.group(1), m.group(0))), text)


def to_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if v is None or str(v).strip() in ("", "nan", "NaT", "None"):
        return None
    try:
        d = pd.to_datetime(str(v), dayfirst=False)
        return None if pd.isna(d) else d.date()
    except (ValueError, TypeError):
        return None


def long_date(v):
    d = to_date(v)
    return f"{d.day} {d.strftime('%B %Y')}" if d else str(v or "")


def clean_str(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def current_user():
    """Windows / Mac / Linux log-in name of the person using this PC (recorded in the audit trail - no sign-in needed)."""
    import getpass
    try:
        return getpass.getuser() or "user"
    except Exception:  # noqa: BLE001
        return "user"


_BAD_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_filename(name, limit=150):
    """Remove characters Windows does not allow in file names; keep the rest (letters of any language, digits, spaces, . _ - ( ))."""
    s = _BAD_FILE_CHARS.sub("-", str(name).replace('"', "'")).strip().rstrip(".")
    s = re.sub(r"\s{2,}", " ", s)
    stem, dot, ext = s.rpartition(".") if "." in s[-6:] else (s, "", "")
    stem = stem[: limit - len(ext) - 1].rstrip(" .-") or "file"
    return f"{stem}{dot}{ext}"


def file_name(pattern, tokens, ext):
    """Build an output file name from the pattern in settings, e.g. '{company} - {document} {fy} - {version} - {date} {time}'."""
    try:
        name = pattern.format(**tokens)
    except (KeyError, IndexError, ValueError):
        name = " - ".join(str(v) for v in tokens.values() if v)
    name = re.sub(r"(\s*-\s*){2,}", " - ", name).strip(" -")
    return safe_filename(f"{name}.{ext}")


def excel_safe(v):
    """Text that Excel could treat as a formula (=, +, -, @ at the start) is stored as plain text."""
    if isinstance(v, str) and v[:1] in ("=", "+", "@") and not v[1:2].isdigit():
        return "'" + v
    return v
