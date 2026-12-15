"""Small helpers for exact rupee arithmetic."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PAISE = Decimal("0.01")
RUPEE = Decimal("1")


def q2(value: Decimal) -> Decimal:
    """Round to paise, half up."""
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


def q0(value: Decimal) -> Decimal:
    """Round to whole rupees, half up (EPFO examples show Rs 2,082.50 as Rs 2,083)."""
    return value.quantize(RUPEE, rounding=ROUND_HALF_UP)


def to_decimal(value: object) -> Decimal:
    """Convert a cell value such as 12000, '12,000', 'Rs 12,000.50' or '' to Decimal."""
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        if value != value:  # NaN
            return Decimal("0")
        return Decimal(str(value))
    if isinstance(value, int):
        return Decimal(value)
    text = str(value).strip()
    for token in ("₹", "Rs.", "Rs", "INR", ",", " "):
        text = text.replace(token, "")
    if text in ("", "-", "nan", "None"):
        return Decimal("0")
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"'{value}' is not a number") from exc
