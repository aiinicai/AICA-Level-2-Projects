"""Period detection and financial-year helpers.

Periods are represented as the first day of the month (``datetime.date``).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional, Sequence

import pandas as pd

MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "SEPT": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_MON_ALT = (
    "JANUARY|FEBRUARY|MARCH|APRIL|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER|"
    "SEPT|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC"
)
# Apr26, Apr-26, April 2026, APR_2026, apr'26
_NAME_YEAR = re.compile(rf"(?<![A-Z])({_MON_ALT})[\s_\-\.']*((?:19|20)\d{{2}}|\d{{2}})(?!\d)")
# 2026-Apr, 2026_April
_YEAR_NAME = re.compile(rf"(?<!\d)((?:19|20)\d{{2}})[\s_\-\.']*({_MON_ALT})(?![A-Z])")
# 2026_04, 2026-04, 202604
_YEAR_NUM = re.compile(r"(?<!\d)((?:19|20)\d{2})[\s_\-\.]?(0[1-9]|1[0-2])(?!\d)")
# 04-2026, 04_2026
_NUM_YEAR = re.compile(r"(?<!\d)(0?[1-9]|1[0-2])[\s_\-\.]((?:19|20)\d{2})(?!\d)")

EXCEL_EPOCH = datetime(1899, 12, 30)
SERIAL_MIN, SERIAL_MAX = 18_000, 80_000  # 1949 .. 2119


@dataclass
class PeriodGuess:
    """Result of period detection for one source."""

    period: Optional[date]
    source: Optional[str]  # "column" | "filename" | "sheet" | None
    detail: str = ""
    alternatives: dict[str, Optional[date]] = field(default_factory=dict)

    @property
    def conflict(self) -> bool:
        vals = {v for v in self.alternatives.values() if v is not None}
        return len(vals) > 1


def month_start(d: date | datetime) -> date:
    """First day of the month of ``d``."""
    return date(d.year, d.month, 1)


def _year(y: str) -> int:
    v = int(y)
    return v + 2000 if v < 100 else v


def _month_from_name(name: str) -> int:
    return MONTHS[name.upper()[:4] if name.upper().startswith("SEPT") else name.upper()[:3]]


def period_from_text(text: str) -> Optional[date]:
    """Detect a month/year in free text such as a file or sheet name."""
    if not text:
        return None
    t = text.upper()
    t = re.sub(r"\.(XLSX|XLSM|XLS|CSV)$", "", t)
    for rx, kind in ((_NAME_YEAR, "ny"), (_YEAR_NAME, "yn"), (_YEAR_NUM, "yN"), (_NUM_YEAR, "Ny")):
        m = rx.search(t)
        if not m:
            continue
        a, b = m.group(1), m.group(2)
        try:
            if kind == "ny":
                return date(_year(b), _month_from_name(a), 1)
            if kind == "yn":
                return date(_year(a), _month_from_name(b), 1)
            if kind == "yN":
                return date(int(a), int(b), 1)
            return date(int(b), int(a), 1)
        except (KeyError, ValueError):
            continue
    return None


def to_datetime_value(v: Any) -> Optional[datetime]:
    """Convert a single cell (date, Excel serial, or text) to a datetime."""
    if v is None:
        return None
    if isinstance(v, float) and pd.isna(v):
        return None
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.to_pydatetime()
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        if SERIAL_MIN <= float(v) <= SERIAL_MAX:
            return EXCEL_EPOCH + timedelta(days=float(v))
        return None
    s = str(v).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{5}(\.0+)?", s) and SERIAL_MIN <= float(s) <= SERIAL_MAX:
        return EXCEL_EPOCH + timedelta(days=float(s))
    p = period_from_text(s)
    if p and not re.search(r"\d{1,2}[\-/\.]\d{1,2}[\-/\.]\d{2,4}", s):
        return datetime(p.year, p.month, 1)
    try:
        ts = pd.to_datetime(s, dayfirst=True, errors="coerce")
    except (ValueError, TypeError):
        return None
    return None if pd.isna(ts) else ts.to_pydatetime()


def period_from_values(values: Iterable[Any]) -> tuple[Optional[date], float]:
    """Most common month among values and its share (0..1)."""
    months: Counter[date] = Counter()
    n = 0
    for v in values:
        dt = to_datetime_value(v)
        if dt is None:
            continue
        n += 1
        months[month_start(dt)] += 1
    if not months:
        return None, 0.0
    p, c = months.most_common(1)[0]
    return p, c / n


def detect_period(
    month_values: Optional[Sequence[Any]], filename: str, sheet: str, prefer_sheet: bool = False
) -> PeriodGuess:
    """Detect the period.

    One sheet per file: Month column, then file name, then sheet name.
    Several sheets from one workbook (``prefer_sheet``): Month column, then sheet
    name, then file name - the file name is shared by every sheet, so it is only
    a last resort and is not counted as a disagreement when the sheet name has a month.
    """
    alts: dict[str, Optional[date]] = {}
    col_p, share = (None, 0.0)
    if month_values is not None:
        col_p, share = period_from_values(month_values)
        alts["column"] = col_p
    file_p, sheet_p = period_from_text(filename), period_from_text(sheet)
    if prefer_sheet:
        alts["sheet"] = sheet_p
        if sheet_p is None:
            alts["filename"] = file_p
        order = (("sheet", sheet_p, f"Sheet name '{sheet}'"), ("filename", file_p, f"File name '{filename}'"))
    else:
        alts["filename"], alts["sheet"] = file_p, sheet_p
        order = (("filename", file_p, f"File name '{filename}'"), ("sheet", sheet_p, f"Sheet name '{sheet}'"))
    if col_p is not None:
        detail = f"Month column ({share:.0%} of rows)"
        return PeriodGuess(col_p, "column", detail, alts)
    for src, p, detail in order:
        if p is not None:
            return PeriodGuess(p, src, detail, alts)
    return PeriodGuess(None, None, "Not detected - please set the period", alts)


# --------------------------------------------------------------------- FY helpers

def fy_start_year(p: date, fy_start_month: int = 4) -> int:
    """Calendar year in which the financial year containing ``p`` starts."""
    return p.year if p.month >= fy_start_month else p.year - 1


def fy_label(p: date, fy_start_month: int = 4) -> str:
    """'FY 2026-27' for April 2026 with an April start."""
    y = fy_start_year(p, fy_start_month)
    if fy_start_month == 1:
        return f"FY {y}"
    return f"FY {y}-{str(y + 1)[-2:]}"


def fy_month_index(p: date, fy_start_month: int = 4) -> int:
    """1-based month number within the FY (April = 1 with an April start)."""
    return (p.month - fy_start_month) % 12 + 1


def fy_quarter(p: date, fy_start_month: int = 4) -> str:
    """'Q1'..'Q4' within the financial year."""
    return f"Q{(fy_month_index(p, fy_start_month) - 1) // 3 + 1}"


def fy_half(p: date, fy_start_month: int = 4) -> str:
    """'H1' or 'H2' within the financial year."""
    return "H1" if fy_month_index(p, fy_start_month) <= 6 else "H2"


def period_label(p: Optional[date]) -> str:
    """'Apr-26' style label."""
    return p.strftime("%b-%y") if p else "?"


def add_months(p: date, n: int) -> date:
    """Shift a month-start date by ``n`` months."""
    m = p.month - 1 + n
    return date(p.year + m // 12, m % 12 + 1, 1)


def period_issues(periods: Sequence[Optional[date]]) -> dict[str, list[date]]:
    """Duplicate and missing months among confirmed periods."""
    known = [p for p in periods if p is not None]
    counts = Counter(known)
    dups = sorted(p for p, c in counts.items() if c > 1)
    missing: list[date] = []
    if known:
        cur, end = min(known), max(known)
        while cur <= end:
            if cur not in counts:
                missing.append(cur)
            cur = add_months(cur, 1)
    return {"duplicates": dups, "missing": missing}
