from __future__ import annotations

import re
from datetime import date
from typing import Iterable, Literal

from app.core.datetime_utils import financial_year, today_kolkata

DocKind = Literal["invoice", "receipt", "refund", "kot"]

# SH/2026-27/0001  or  SH/2026-27/A-0001  (station letter/code before number)
_PATTERN = re.compile(
    r"^(?P<prefix>[A-Z]+)\/(?P<fy>\d{4}-\d{2})\/(?:(?P<station>[A-Z0-9]+)-)?(?P<num>\d+)$",
    re.IGNORECASE,
)


def normalize_station_id(station: str | None) -> str:
    """Uppercase alphanumeric station code, e.g. A, B, C1. Empty = no station segment."""
    raw = re.sub(r"[^A-Za-z0-9]", "", (station or "").strip().upper())
    return raw[:8]


def parse_doc_number(number: str) -> tuple[str, str, int, str] | None:
    """Return (prefix, fy, num, station). station may be '' for legacy numbers."""
    m = _PATTERN.match((number or "").strip())
    if not m:
        return None
    return (
        m.group("prefix").upper(),
        m.group("fy"),
        int(m.group("num")),
        (m.group("station") or "").upper(),
    )


def next_number(
    existing: Iterable[str],
    *,
    prefix: str,
    kind: DocKind = "invoice",
    on_date: date | None = None,
    start_no: int = 1,
    station: str | None = None,
) -> str:
    """
    Build next doc number for Indian FY.

    Invoices (with station): PREFIX/YYYY-YY/STATION-0001  e.g. SH/2026-27/A-0001
    Receipts / refunds / invoices without station: PREFIX/YYYY-YY/0001

    Each station has its own invoice counter so offline PCs never collide.
    """
    d = on_date or today_kolkata()
    fy = financial_year(d)
    prefix = prefix.upper().strip()
    use_station = kind in ("invoice", "kot")
    st = normalize_station_id(station) if use_station else ""
    max_n = 0
    for num in existing:
        parsed = parse_doc_number(num)
        if not parsed:
            continue
        p, f, n, s = parsed
        if p != prefix or f != fy:
            continue
        if use_station:
            # Only count numbers from this station (legacy no-station ignored when st set)
            if st and s != st:
                continue
            if not st and s:
                continue
        max_n = max(max_n, n)

    if kind in ("invoice", "kot"):
        next_n = max(max_n + 1, int(start_no or 1))
    else:
        next_n = max_n + 1 if max_n > 0 else 1

    if use_station and st:
        return f"{prefix}/{fy}/{st}-{next_n:04d}"
    return f"{prefix}/{fy}/{next_n:04d}"
