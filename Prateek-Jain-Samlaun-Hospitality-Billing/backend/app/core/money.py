from decimal import Decimal, ROUND_HALF_UP
from typing import Union

TWOPLACES = Decimal("0.01")
RUPEE = Decimal("1")


def D(value: Union[str, int, float, Decimal, None]) -> Decimal:
    """Safe Decimal from any common input. Never use float math for money."""
    if value is None or value == "":
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        # avoid binary float artefacts by going through str
        return Decimal(str(value))
    return Decimal(str(value).replace(",", "").strip() or "0")


def round2(value: Union[str, int, float, Decimal]) -> Decimal:
    return D(value).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def round_rupee(value: Union[str, int, float, Decimal]) -> Decimal:
    return D(value).quantize(RUPEE, rounding=ROUND_HALF_UP)


def money_str(value: Union[str, int, float, Decimal]) -> str:
    return f"{round2(value):.2f}"


def format_inr(value: Union[str, int, float, Decimal]) -> str:
    """Indian grouping: ₹1,23,456.00"""
    n = round2(value)
    sign = "-" if n < 0 else ""
    n = abs(n)
    whole, frac = f"{n:.2f}".split(".")
    if len(whole) <= 3:
        grouped = whole
    else:
        last3 = whole[-3:]
        rest = whole[:-3]
        parts = []
        while rest:
            parts.append(rest[-2:])
            rest = rest[:-2]
        grouped = ",".join(reversed(parts)) + "," + last3
    return f"{sign}₹{grouped}.{frac}"


ONES = [
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two_digits(n: int) -> str:
    if n < 20:
        return ONES[n]
    return (TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")).strip()


def _three_digits(n: int) -> str:
    h = n // 100
    rest = n % 100
    parts = []
    if h:
        parts.append(ONES[h] + " Hundred")
    if rest:
        parts.append(_two_digits(rest))
    return " ".join(parts)


def amount_in_words(value: Union[str, int, float, Decimal]) -> str:
    """Indian system: Crore / Lakh / Thousand. Paise included when non-zero."""
    n = round2(value)
    if n < 0:
        return "Minus " + amount_in_words(-n)
    whole = int(n)
    paise = int((n - whole) * 100)

    if whole == 0:
        words = "Zero"
    else:
        crore = whole // 10000000
        whole %= 10000000
        lakh = whole // 100000
        whole %= 100000
        thousand = whole // 1000
        whole %= 1000
        parts = []
        if crore:
            parts.append(_two_digits(crore) + " Crore")
        if lakh:
            parts.append(_two_digits(lakh) + " Lakh")
        if thousand:
            parts.append(_two_digits(thousand) + " Thousand")
        if whole:
            parts.append(_three_digits(whole))
        words = " ".join(parts)

    result = f"Rupees {words}"
    if paise:
        result += f" and {_two_digits(paise)} Paise"
    return result + " Only"
