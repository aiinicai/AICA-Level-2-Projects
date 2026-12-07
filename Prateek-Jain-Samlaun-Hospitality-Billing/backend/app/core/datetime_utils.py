from datetime import date, datetime, time, timezone, timedelta
from functools import lru_cache


@lru_cache
def _kolkata():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("Asia/Kolkata")
    except Exception:
        # Windows without tzdata: fixed offset IST
        return timezone(timedelta(hours=5, minutes=30), name="IST")


KOLKATA = None  # use _kolkata()


def now_kolkata() -> datetime:
    return datetime.now(_kolkata())


def today_kolkata() -> date:
    return now_kolkata().date()


def format_date(d: date | datetime | None) -> str:
    if d is None:
        return ""
    if isinstance(d, datetime):
        d = d.astimezone(_kolkata()).date()
    return d.strftime("%d-%m-%Y")


def format_time(t: time | datetime | None) -> str:
    if t is None:
        return ""
    if isinstance(t, datetime):
        t = t.astimezone(_kolkata()).time()
    return t.strftime("%H:%M:%S")


def parse_date(s: str) -> date | None:
    if not s:
        return None
    s = s.strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def financial_year(d: date | None = None) -> str:
    """Indian FY label e.g. 2026-27 for dates from 1 Apr 2026 to 31 Mar 2027."""
    d = d or today_kolkata()
    if d.month >= 4:
        start = d.year
    else:
        start = d.year - 1
    end = (start + 1) % 100
    return f"{start}-{end:02d}"


def fy_start(d: date | None = None) -> date:
    d = d or today_kolkata()
    year = d.year if d.month >= 4 else d.year - 1
    return date(year, 4, 1)


def fy_end(d: date | None = None) -> date:
    start = fy_start(d)
    return date(start.year + 1, 3, 31)
