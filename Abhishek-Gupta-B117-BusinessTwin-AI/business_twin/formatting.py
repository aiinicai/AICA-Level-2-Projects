"""Number formatting shared by the app and director report."""
from math import isfinite

TEAL, NAVY, RED, AMBER = "#087F79", "#112640", "#B42318", "#8A4B08"
SLATE, GREEN, CANVAS = "#526276", "#166534", "#F4F7FA"
UNITS = {"INR": 1, "Lakh": 100_000, "Crore": 10_000_000}


def indian(value, unit="INR"):
    if value is None or not isfinite(value):
        return "—"
    number = abs(value) / UNITS[unit]
    whole, _, decimal = f"{number:.{0 if unit == 'INR' else 2}f}".partition(".")
    parts = [whole[-3:]]
    prefix = whole[:-3]
    while prefix:
        parts.insert(0, prefix[-2:])
        prefix = prefix[:-2]
    return ("−" if value < 0 else "") + "₹" + ",".join(parts) + (
        f".{decimal} {unit.lower()}" if decimal else "")
