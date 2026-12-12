"""Number formatting helpers (Indian digit grouping, lakhs/crores)."""

from __future__ import annotations

import math
from typing import Any, Literal

Unit = Literal["Rs", "Lakhs", "Crores"]
_DIV = {"Rs": 1.0, "Lakhs": 1e5, "Crores": 1e7}


def group_indian(int_part: str) -> str:
    """'1234567' -> '12,34,567'."""
    if len(int_part) <= 3:
        return int_part
    head, tail = int_part[:-3], int_part[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def inr(value: Any, decimals: int = 0, unit: Unit = "Rs", blank: str = "") -> str:
    """Format a number with Indian grouping, optionally in lakhs or crores."""
    if value is None:
        return blank
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(v):
        return blank
    v /= _DIV[unit]
    if unit != "Rs" and decimals == 0:
        decimals = 2
    neg = v < 0
    s = f"{abs(v):.{decimals}f}"
    ip, _, dp = s.partition(".")
    out = group_indian(ip) + (f".{dp}" if dp else "")
    return f"-{out}" if neg else out


UNIT_SUFFIX = {"Rs": "", "Lakhs": " L", "Crores": " Cr"}


def money(value: Any, unit: Unit = "Rs", blank: str = "not in file") -> str:
    """'Rs 31.89 L' style amount for cards and sentences."""
    s = inr(value, unit=unit)
    return f"Rs {s}{UNIT_SUFFIX[unit]}" if s else blank


def scale(value: Any, unit: Unit = "Rs") -> float:
    """Number divided into the display unit (for chart axes)."""
    try:
        return float(value) / _DIV[unit]
    except (TypeError, ValueError):
        return math.nan


def pct(value: Any, decimals: int = 1) -> str:
    """Format a ratio as a percentage string."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return ""
    if math.isnan(v) or math.isinf(v):
        return "n/a"
    return f"{v * 100:.{decimals}f}%"
