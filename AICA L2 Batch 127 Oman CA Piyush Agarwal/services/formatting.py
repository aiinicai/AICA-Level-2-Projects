"""Small display helpers shared by the services and the templates."""

from datetime import date, datetime


def booking_ref(booking_id):
    """1 -> 'TB-0001'."""
    return f"TB-{int(booking_id):04d}"


def parse_booking_ref(ref):
    """'TB-0001' -> 1. Raises ValueError for anything else."""
    ref = (ref or "").strip().upper()
    if not ref.startswith("TB-") or not ref[3:].isdigit():
        raise ValueError(f"Not a booking reference: {ref!r}")
    return int(ref[3:])


def display_date(value):
    """'2026-11-29' -> '29 Nov 2026'. Unknown formats are returned unchanged."""
    if isinstance(value, (date, datetime)):
        return value.strftime("%d %b %Y")
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except (TypeError, ValueError):
        return value


def display_datetime(value):
    """'2026-11-26 09:15:00' -> '26 Nov 2026 09:15'."""
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S").strftime(
            "%d %b %Y %H:%M"
        )
    except (TypeError, ValueError):
        return value


def dash_if_blank(value):
    """Blank optional fields are shown as a dash."""
    return value if value not in (None, "") else "-"
