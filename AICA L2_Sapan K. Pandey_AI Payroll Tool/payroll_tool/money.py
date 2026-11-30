"""Decimal helpers. All money maths in this tool uses Decimal, never float."""
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING, InvalidOperation

D = Decimal
ZERO = D("0")


def to_dec(v, default=ZERO):
    """Convert a cell value to Decimal. Blank -> default. Raises ValueError on junk."""
    if v is None:
        return default
    if isinstance(v, bool):
        raise ValueError("boolean is not a number")
    if isinstance(v, Decimal):
        d = v
    elif isinstance(v, int):
        d = D(v)
    elif isinstance(v, float):
        d = D(repr(v))
    else:
        s = str(v).strip().replace(",", "")
        if s in ("", "-"):
            return default
        try:
            d = D(s)
        except InvalidOperation:
            raise ValueError(f"not a number: {v!r}")
    if not d.is_finite():
        raise ValueError(f"not a finite number: {v!r}")
    return d


def rnd(x, places=0):
    """Round half-up to `places` decimals."""
    return x.quantize(D(1).scaleb(-places), ROUND_HALF_UP)


def ceil_rupee(x):
    """Round up to the next whole rupee (ESIC rule)."""
    return x.quantize(D(1), ROUND_CEILING)


def fmt2(x):
    return f"{rnd(x, 2):.2f}"
