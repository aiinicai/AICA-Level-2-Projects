"""Indian-format (day-first) date parsing and report-date selection."""
from __future__ import annotations

import datetime as dt
import re
from typing import Iterable, Optional

from .models import ReportDates

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_TIME = r"(?:[ ,T]+(?:at\s+)?(?P<h>\d{1,2})[:.](?P<mi>\d{2})(?:[:.](?P<s>\d{2}))?\s*(?P<ap>[AaPp]\.?[Mm]\.?)?)?"

DATE_RES: list[re.Pattern[str]] = [
    # dd/mm/yyyy  dd-mm-yy  dd.mm.yyyy
    re.compile(r"(?<![\d/.\-])(?P<d>\d{1,2})\s?[/\-.]\s?(?P<m>\d{1,2})\s?[/\-.]\s?(?P<y>\d{4}|\d{2})(?![\d])" + _TIME),
    # dd Mon yyyy / dd-Mon-yyyy / dd Month, yyyy
    re.compile(r"(?<![\d])(?P<d>\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]+(?P<mon>" + _MON + r")\b[\s\-/.,]*(?P<y>\d{4}|\d{2})(?![\d])" + _TIME, re.I),
    # Mon dd, yyyy
    re.compile(r"\b(?P<mon>" + _MON + r")\.?\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<y>\d{4})(?![\d])" + _TIME, re.I),
    # ISO yyyy-mm-dd
    re.compile(r"(?<![\d])(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})(?![\d])" + _TIME),
]


def _year(y: str) -> int:
    n = int(y)
    if len(y) == 2:
        n += 2000 if n < 70 else 1900
    return n


def parse_date(text: str, day_first: bool = True) -> Optional[str]:
    """Return ISO date ("YYYY-MM-DD") or ISO datetime ("YYYY-MM-DDTHH:MM") for the first
    valid date found in *text*, else None."""
    for rx in DATE_RES:
        for m in rx.finditer(text):
            g = m.groupdict()
            try:
                y = _year(g["y"])
                if g.get("mon"):
                    mo = MONTHS[g["mon"].lower()[:3]]
                    d = int(g["d"])
                else:
                    a, b = int(g["d"]), int(g["m"])
                    if rx is DATE_RES[3]:      # ISO is unambiguous
                        d, mo = a, b
                    elif day_first:
                        d, mo = a, b
                        if mo > 12 >= d:      # impossible day-first, obviously month-first
                            d, mo = b, a
                    else:
                        d, mo = b, a
                date = dt.date(y, mo, d)
            except (ValueError, KeyError):
                continue
            out = date.isoformat()
            if g.get("h"):
                h, mi = int(g["h"]), int(g["mi"])
                ap = (g.get("ap") or "").replace(".", "").lower()
                if ap == "pm" and h < 12:
                    h += 12
                if ap == "am" and h == 12:
                    h = 0
                if 0 <= h < 24 and 0 <= mi < 60:
                    out += f"T{h:02d}:{mi:02d}"
            return out
    return None


def parse_pdf_metadata_date(raw: str | None) -> Optional[str]:
    """PDF dates look like D:20240115101500+05'30'."""
    if not raw:
        return None
    m = re.match(r"D?:?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?", raw.strip())
    if not m:
        return None
    y, mo, d, h, mi = (int(x) if x else None for x in m.groups())
    try:
        date = dt.date(y, mo or 1, d or 1)
    except (ValueError, TypeError):
        return None
    out = date.isoformat()
    if h is not None and mi is not None:
        out += f"T{h:02d}:{mi:02d}"
    return out


# Label patterns -> kind. Order matters (first match wins within a label span).
DATE_LABELS: list[tuple[str, re.Pattern[str]]] = [
    ("collection", re.compile(r"(?:sample|specimen|spec\.?)?\s*(?:collection|collected|sampling|drawn)\s*(?:date|on|at|time|dt\.?)?(?:\s*(?:&|and|/)\s*time)?|date\s+of\s+(?:sample\s+)?collection|collected\s*(?:on|date)?|sample\s+date", re.I)),
    ("reported", re.compile(r"report(?:ed)?\s*(?:date|on|at|dt\.?|time)?|reporting\s+date|date\s+of\s+report|authenti[cs]ated\s*(?:on|at)?|released\s*(?:on|at)?", re.I)),
    ("registered", re.compile(r"regist(?:ration|ered)\s*(?:date|on|at|dt\.?|time)?|received\s*(?:date|on|at)?|order(?:ed)?\s*(?:date|on)|accession(?:ed)?\s*(?:date|on)?", re.I)),
]
PRIORITY = ["collection", "reported", "registered", "metadata"]


def find_labelled_dates(lines: Iterable[str], day_first: bool = True) -> dict[str, str]:
    """Scan lines for 'Label : date' pairs. Handles several pairs on one line by only
    reading the text between a label and the next label."""
    found: dict[str, str] = {}
    line_list = list(lines)
    all_label_rx = re.compile("|".join(f"(?P<{k}>{rx.pattern})" for k, rx in DATE_LABELS), re.I)
    for i, line in enumerate(line_list):
        matches = list(all_label_rx.finditer(line))
        for j, m in enumerate(matches):
            kind = m.lastgroup
            if not kind or kind in found:
                continue
            end = matches[j + 1].start() if j + 1 < len(matches) else len(line)
            span = line[m.end():end]
            d = parse_date(span, day_first)
            if d is None and j + 1 == len(matches) and i + 1 < len(line_list):
                nxt = line_list[i + 1]
                if not all_label_rx.search(nxt[:25]):
                    d = parse_date(nxt[:40], day_first)
            if d:
                found[kind] = d
    return found


def choose_report_date(
    labelled: dict[str, str],
    metadata: Optional[str],
    today: Optional[dt.date] = None,
) -> ReportDates:
    """Apply the priority order and record which source won. Adds warnings."""
    rd = ReportDates(
        collection=labelled.get("collection"),
        reported=labelled.get("reported"),
        registered=labelled.get("registered"),
        metadata=metadata,
    )
    for kind in PRIORITY:
        val = getattr(rd, {"collection": "collection", "reported": "reported", "registered": "registered", "metadata": "metadata"}[kind])
        if val:
            rd.used, rd.used_source = val, kind
            break
    else:
        rd.used, rd.used_source = None, "missing"
        rd.warnings.append("No date found on the report. Please enter the report date.")
    today = today or dt.date.today()
    for label, val in (("collection", rd.collection), ("reported", rd.reported), ("registered", rd.registered)):
        if val and val[:10] > today.isoformat():
            rd.warnings.append(f"The {label} date {val[:10]} is in the future.")
    if rd.collection and rd.reported and rd.collection > rd.reported:
        rd.warnings.append("Sample collection date is later than the reporting date.")
    if rd.used_source == "metadata":
        rd.warnings.append("Date taken from the PDF file metadata (no date label found on the report).")
    return rd


def age_between(iso_a: str, iso_b: str) -> float:
    a = dt.date.fromisoformat(iso_a[:10])
    b = dt.date.fromisoformat(iso_b[:10])
    return abs((b - a).days) / 365.25
