"""Date helpers. Indian financial year runs April to March."""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date

MONTHS_FULL = [calendar.month_name[i] for i in range(1, 13)]
MONTHS_SHORT = [calendar.month_abbr[i] for i in range(1, 13)]
_MON_LOOKUP = {}
for _i in range(1, 13):
    _MON_LOOKUP[calendar.month_name[_i].lower()] = _i
    _MON_LOOKUP[calendar.month_abbr[_i].lower()] = _i
_MON_LOOKUP["sept"] = 9

MIN_YEAR, MAX_YEAR = 1990, 2100


def financial_year_start(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def fy_label(start_year: int, fmt: str = "YYYY-YY") -> str:
    end = start_year + 1
    if fmt == "FY YYYY-YY":
        return f"FY {start_year}-{str(end)[-2:]}"
    if fmt == "YYYY-YYYY":
        return f"{start_year}-{end}"
    return f"{start_year}-{str(end)[-2:]}"


def ay_label(fy_start_year: int, fmt: str = "AY YYYY-YY") -> str:
    """Assessment year is the year after the financial year."""
    start = fy_start_year + 1
    end = start + 1
    if fmt == "YYYY-YY":
        return f"{start}-{str(end)[-2:]}"
    if fmt == "YYYY-YYYY":
        return f"{start}-{end}"
    return f"AY {start}-{str(end)[-2:]}"


def fy_month_number(month: int) -> int:
    """April=1 ... March=12."""
    return (month - 4) % 12 + 1


def quarter(month: int) -> str:
    return f"Q{(fy_month_number(month) - 1) // 3 + 1}"


_Q_RANGE = {1: ("Apr", "Jun"), 2: ("Jul", "Sep"), 3: ("Oct", "Dec"), 4: ("Jan", "Mar")}


def quarter_label(month: int, fmt: str = "") -> str:
    """Quarter folder name. fmt is a pattern learned from the office's own folders, e.g.
    "{QQ} QUARTER {Q} ({RANGE})" -> "01 QUARTER 1 (APR-JUN)". Empty -> "Q1"."""
    q = (fy_month_number(month) - 1) // 3 + 1
    if not fmt or "{" not in fmt:
        return f"Q{q}"
    a, b = _Q_RANGE[q]
    return (fmt.replace("{QQ}", f"{q:02d}").replace("{Q}", str(q))
            .replace("{RANGE}", f"{a}-{b}".upper()).replace("{Range}", f"{a}-{b}").replace("{range}", f"{a}-{b}".lower()))


def month_label(month: int, fmt: str = "full") -> str:
    full = MONTHS_FULL[month - 1]
    if "{" in (fmt or ""):
        # pattern learned from the office's own folders, e.g. "{FN} {FULL}" -> "08 NOVEMBER"
        short = MONTHS_SHORT[month - 1]
        fn = fy_month_number(month)
        return (fmt.replace("{FN}", f"{fn:02d}").replace("{fn}", str(fn))
                .replace("{N}", f"{month:02d}").replace("{n}", str(month))
                .replace("{FULL}", full.upper()).replace("{Full}", full).replace("{full}", full.lower())
                .replace("{SHORT}", short.upper()).replace("{Short}", short).replace("{short}", short.lower()))
    if fmt == "short":
        return MONTHS_SHORT[month - 1]
    if fmt == "num_full":
        return f"{month:02d} - {full}"
    if fmt == "fy_num_full":
        return f"{fy_month_number(month):02d} - {full}"
    return full


@dataclass(frozen=True)
class DateHit:
    value: date
    start: int
    end: int
    raw: str


_P_NUM = re.compile(r"(?<![\d/\-.])(\d{1,2})\s?[/\-.]\s?(\d{1,2})\s?[/\-.]\s?(\d{4}|\d{2})(?![\d])")
_P_ISO = re.compile(r"(?<![\d])(\d{4})-(\d{2})-(\d{2})(?![\d])")
_MON_RE = "|".join(sorted(_MON_LOOKUP, key=len, reverse=True))
_P_DMY_TXT = re.compile(rf"(?<![\w])(\d{{1,2}})(?:st|nd|rd|th)?[\s\-.,]*({_MON_RE})[a-z]*\.?[\s\-.,]*(\d{{4}}|\d{{2}})(?![\d])", re.I)
_P_MDY_TXT = re.compile(rf"(?<![\w])({_MON_RE})[a-z]*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})(?![\d])", re.I)


def _mk(y: int, m: int, d: int):
    if y < 100:
        y += 2000
    if not (MIN_YEAR <= y <= MAX_YEAR):
        return None
    try:
        return date(y, m, d)
    except ValueError:
        return None


def find_dates(text: str) -> list[DateHit]:
    """Find all dates in text. Numeric dates are read day-first (Indian convention)."""
    hits: list[DateHit] = []
    for m in _P_ISO.finditer(text):
        v = _mk(int(m[1]), int(m[2]), int(m[3]))
        if v:
            hits.append(DateHit(v, m.start(), m.end(), m[0]))
    for m in _P_NUM.finditer(text):
        v = _mk(int(m[3]), int(m[2]), int(m[1]))
        if v:
            hits.append(DateHit(v, m.start(), m.end(), m[0]))
    for m in _P_DMY_TXT.finditer(text):
        v = _mk(int(m[3]), _MON_LOOKUP[m[2].lower()], int(m[1]))
        if v:
            hits.append(DateHit(v, m.start(), m.end(), m[0]))
    for m in _P_MDY_TXT.finditer(text):
        v = _mk(int(m[3]), _MON_LOOKUP[m[1].lower()], int(m[2]))
        if v:
            hits.append(DateHit(v, m.start(), m.end(), m[0]))
    hits.sort(key=lambda h: h.start)
    # drop overlaps (keep first)
    out: list[DateHit] = []
    last_end = -1
    for h in hits:
        if h.start >= last_end:
            out.append(h)
            last_end = h.end
    return out


def parse_period_month(text: str):
    """Parse month+year like 'December 2026', 'Dec-2026', '12/2026'. Returns date(year, month, 1) or None."""
    m = re.search(rf"\b({_MON_RE})[a-z]*\.?[\s\-,/]*((?:19|20)\d{{2}})\b", text, re.I)
    if m:
        return _mk(int(m[2]), _MON_LOOKUP[m[1].lower()], 1)
    m = re.search(r"\b(0?[1-9]|1[0-2])\s?[/\-]\s?((?:19|20)\d{2})\b", text)
    if m:
        return _mk(int(m[2]), int(m[1]), 1)
    return None


def last_day(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])
