"""Exact Decimal arithmetic, Indian currency formatting, and unit scaling."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

ZERO = Decimal("0.00")
TWO_PLACES = Decimal("0.01")

UNIT_DIVISORS: dict[str, Decimal] = {
    "Rupees": Decimal("1"),
    "Thousands": Decimal("1000"),
    "Lakhs": Decimal("100000"),
    "Crores": Decimal("10000000"),
}

UNIT_LABELS: dict[str, str] = {
    "Rupees": "(Amount in Rs.)",
    "Thousands": "(Amount in Rs. Thousands)",
    "Lakhs": "(Amount in Rs. Lakhs)",
    "Crores": "(Amount in Rs. Crores)",
}


def to_decimal(value: Any, default: Decimal = ZERO) -> Decimal:
    """Safely convert any numeric/string input to exact Decimal."""
    if value is None:
        return default
    if isinstance(value, Decimal):
        return value if value.is_finite() else default
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        # Convert via str to avoid binary float representation artifacts
        if value != value:  # NaN
            return default
        return Decimal(str(value))
    s = str(value).strip()
    if not s or s.lower() in {"nan", "none", "null", "-", "--", "nil"}:
        return default
    # Handle accounting parentheses e.g. (1,234.50)
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    s = s.replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    try:
        d = Decimal(s)
        if not d.is_finite():
            return default
        return -d if negative else d
    except (InvalidOperation, ValueError):
        return default


def round_amt(amount: Decimal, places: Decimal = TWO_PLACES) -> Decimal:
    """Round Decimal using standard commercial ROUND_HALF_UP."""
    return amount.quantize(places, rounding=ROUND_HALF_UP)


def scale_amount(amount: Decimal, unit: str = "Rupees", decimals: int = 2) -> Decimal:
    """Scale a Rupee Decimal amount into Rupees / Thousands / Lakhs / Crores."""
    divisor = UNIT_DIVISORS.get(unit, Decimal("1"))
    q = Decimal("1") if decimals == 0 else Decimal("1." + "0" * decimals).normalize()
    if decimals == 2:
        q = TWO_PLACES
    elif decimals > 0:
        q = Decimal("0." + "0" * (decimals - 1) + "1")
    return (amount / divisor).quantize(q, rounding=ROUND_HALF_UP)


def format_indian_number(
    amount: Decimal | int | str,
    decimals: int = 2,
    unit: str = "Rupees",
    show_zero_as_dash: bool = False,
    negative_parens: bool = True,
) -> str:
    """Format Decimal in Indian numbering system (e.g., 12,34,567.89 or (12,34,567.89))."""
    d = scale_amount(to_decimal(amount), unit=unit, decimals=decimals)
    if d == Decimal("0") and show_zero_as_dash:
        return "-"
    is_neg = d < 0
    d = abs(d)
    s = f"{d:.{decimals}f}"
    if "." in s:
        int_part, dec_part = s.split(".")
        dec_str = f".{dec_part}"
    else:
        int_part = s
        dec_str = ""

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        groups.reverse()
        grouped = ",".join(groups) + "," + last3

    formatted = f"{grouped}{dec_str}"
    if is_neg:
        return f"({formatted})" if negative_parens else f"-{formatted}"
    return formatted
