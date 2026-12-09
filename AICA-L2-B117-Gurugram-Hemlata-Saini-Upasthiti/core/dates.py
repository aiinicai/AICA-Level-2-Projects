"""Date helpers. Dates are shown as DD-MM-YYYY and read in many formats."""
import datetime
import re

from dateutil import parser as du_parser

EXCEL_EPOCH = datetime.date(1899, 12, 30)


def parse_date(value):
    """
    Turn an Excel cell or text into a date. Returns None for blanks.
    Raises ValueError with a readable message if the text is not a date.
    Day comes first: 05-06-2026 is 5 June 2026.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, (int, float)):
        if 20000 < value < 80000:                 # Excel serial number
            return EXCEL_EPOCH + datetime.timedelta(days=int(value))
        raise ValueError(f"'{value}' is not a date")
    s = str(value).replace("\xa0", " ").strip()
    if not s or s in {"-", "NA", "N/A", "#NAME?"}:
        return None
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", s, flags=re.I)
    iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)          # 2018-04-09 is year-month-day
    if iso:
        try:
            return datetime.date(*map(int, iso.groups()))
        except ValueError:
            raise ValueError(f"'{value}' is not a valid date.")
    try:
        return du_parser.parse(s, dayfirst=True, fuzzy=False).date()
    except (ValueError, OverflowError):
        raise ValueError(f"'{value}' is not a date. Use DD-MM-YYYY, e.g. 16-04-2018.")


def fmt(d) -> str:
    return d.strftime("%d-%m-%Y") if d else ""


def fy_of(day: datetime.date, start_month: int = 4) -> int:
    """Financial year start year: 15-12-2026 → 2026 (FY 2026-27)."""
    return day.year if day.month >= start_month else day.year - 1


def fy_label(start_year: int) -> str:
    return f"FY {start_year}-{str(start_year + 1)[-2:]}"
