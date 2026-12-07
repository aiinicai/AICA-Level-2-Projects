"""Date formatting utilities (DD-MM-YYYY standard)."""
from datetime import date, datetime
import re
from typing import Any


def format_date_dmy(value: Any) -> str:
    """Convert ISO/slash date strings (e.g. YYYY-MM-DD, DD/MM/YYYY) to DD-MM-YYYY."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d-%m-%Y %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%d-%m-%Y")

    s = str(value).strip()
    if not s:
        return ""

    # Match YYYY-MM-DD HH:MM:SS or YYYY-MM-DD
    m_iso_dt = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})\s+(\d{1,2}:\d{2}(?::\d{2})?)$", s)
    if m_iso_dt:
        y, mo, d, t = m_iso_dt.groups()
        return f"{int(d):02d}-{int(mo):02d}-{y} {t}"

    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", s)
    if m_iso:
        y, mo, d = m_iso.groups()
        return f"{int(d):02d}-{int(mo):02d}-{y}"

    # Match DD/MM/YYYY -> DD-MM-YYYY
    m_dmy_slash = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", s)
    if m_dmy_slash:
        d, mo, y = m_dmy_slash.groups()
        return f"{int(d):02d}-{int(mo):02d}-{y}"

    return s
