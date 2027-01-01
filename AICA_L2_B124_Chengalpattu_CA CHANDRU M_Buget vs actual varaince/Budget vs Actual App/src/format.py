"""Number formatting, palettes and shared labels. Pure functions, no state."""
from __future__ import annotations

import math
from typing import Literal

NumberMode = Literal["indian", "thousands", "plain"]

SIGN_RULE_TEXT = (
    "Variance = Actual - Budget. Revenue: Actual above Budget is FAVOURABLE. "
    "COGS / OpEx / Other: Actual above Budget is ADVERSE. The same rule applies to "
    "year-on-year growth. 'n/m' means not meaningful (budget or base is zero). "
    "On-target means the variance is within the tolerance band."
)

FAV, ADV, ONT = "Favourable", "Adverse", "On-target"


def is_missing(x: object) -> bool:
    if x is None:
        return True
    try:
        return bool(math.isnan(x))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def _indian_group(n: int) -> str:
    s = str(abs(n))
    if len(s) <= 3:
        out = s
    else:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        out = ",".join(parts + [tail])
    return ("-" if n < 0 else "") + out


def fmt_amount(x: float | None, mode: NumberMode = "indian", decimals: int = 1) -> str:
    """Format a currency amount. None/NaN -> 'n/m'."""
    if is_missing(x):
        return "n/m"
    v = float(x)  # type: ignore[arg-type]
    sign = "-" if v < 0 else ""
    a = abs(v)
    if mode == "indian":
        if a >= 1e7:
            return f"{sign}₹{a / 1e7:,.{max(decimals, 2)}f} Cr"
        if a >= 1e5:
            return f"{sign}₹{a / 1e5:,.{decimals}f} Lacs"
        return f"{sign}₹{_indian_group(int(round(a)))}"
    if mode == "thousands":
        return f"{sign}₹{a / 1e3:,.{decimals}f}K" if a >= 1e3 else f"{sign}₹{a:,.0f}"
    return f"{sign}₹{a:,.0f}"


def fmt_pct(x: float | None, decimals: int = 1, signed: bool = True) -> str:
    """Format a ratio (0.186 -> '+18.6%'). None/NaN -> 'n/m' (never inf)."""
    if is_missing(x) or (isinstance(x, float) and math.isinf(x)):
        return "n/m"
    v = float(x) * 100  # type: ignore[arg-type]
    return f"{v:+.{decimals}f}%" if signed else f"{v:.{decimals}f}%"


def palette(colourblind: bool = False) -> dict[str, str]:
    """Adverse / favourable / neutral colours; amber-blue alternative is colourblind safe."""
    if colourblind:
        return {ADV: "#D98200", FAV: "#1F6FB5", ONT: "#8A8F98"}
    return {ADV: "#C0392B", FAV: "#2E8B57", ONT: "#8A8F98"}


def lacs_text(x: float) -> str:
    """Short Indian text used by commentary, e.g. 420000 -> '4.2 Lacs'."""
    return fmt_amount(abs(x), "indian", 1)
