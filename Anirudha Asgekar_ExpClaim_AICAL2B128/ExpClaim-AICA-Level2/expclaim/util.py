"""Small pure helpers: money, Indian number format, GSTIN check, masking, months, password hashing."""
import base64
import calendar
import hashlib
import hmac
import os
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .config import PBKDF2_ITERATIONS


# ---------- money (stored as integer paise) ----------
def to_paise(value) -> int:
    """Parse '1,23,456.78', '₹ 500', '500.5 Dr' or a number into paise. Raises ValueError."""
    if value is None:
        raise ValueError("empty amount")
    if isinstance(value, (int, float, Decimal)):
        d = Decimal(str(value))
    else:
        s = re.sub(r"(?i)(rs\.?|inr|₹|dr|cr|\s|,)", "", str(value))
        if s in ("", "-"):
            raise ValueError("empty amount")
        try:
            d = Decimal(s)
        except InvalidOperation as exc:
            raise ValueError(f"bad amount: {value!r}") from exc
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def inr(paise, symbol=True) -> str:
    """Format paise in Indian grouping: 12345678 -> '₹1,23,456.78'."""
    if paise is None:
        return ""
    neg = paise < 0
    rupees, ps = divmod(abs(int(paise)), 100)
    s = str(rupees)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    out = f"{'₹' if symbol else ''}{s}.{ps:02d}"
    return f"-{out}" if neg else out


_ONES = ["", *("One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen "
                 "Fifteen Sixteen Seventeen Eighteen Nineteen").split()]
_TENS = ["", "", *"Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()]


def _two(n):
    return _ONES[n] if n < 20 else (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else ""))


def _three(n):
    h, r = divmod(n, 100)
    parts = ([_ONES[h] + " Hundred"] if h else []) + ([_two(r)] if r else [])
    return " ".join(parts)


def amount_in_words(paise) -> str:
    """Indian system words: 12345678 -> 'Rupees One Lakh Twenty Three Thousand ... and Seventy Eight Paise Only'."""
    rupees, ps = divmod(abs(int(paise)), 100)
    if rupees == 0:
        words = "Zero"
    else:
        parts = []
        crore, rupees = divmod(rupees, 10_000_000)
        lakh, rupees = divmod(rupees, 100_000)
        thousand, rest = divmod(rupees, 1000)
        if crore:
            parts.append((amount_in_words(crore * 100)[7:-5] if crore > 99 else _two(crore)) + " Crore")
        if lakh:
            parts.append(_two(lakh) + " Lakh")
        if thousand:
            parts.append(_two(thousand) + " Thousand")
        if rest:
            parts.append(_three(rest))
        words = " ".join(parts)
    out = f"Rupees {words}"
    if ps:
        out += f" and {_two(ps)} Paise"
    return out + " Only"


# ---------- GSTIN ----------
_GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_valid(gstin: str) -> bool:
    """Format plus check-digit (mod 36) validation of a 15-character GSTIN."""
    if not gstin:
        return False
    g = gstin.strip().upper()
    if not _GSTIN_RE.match(g):
        return False
    total = 0
    for i, ch in enumerate(g[:14]):
        v = _CHARS.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return _CHARS[(36 - total % 36) % 36] == g[14]


# ---------- masking ----------
def mask_account(no: str) -> str:
    no = (no or "").strip()
    return ("X" * max(len(no) - 4, 0)) + no[-4:] if len(no) > 4 else no


# ---------- months ----------
def ym(y: int, m: int) -> str:
    return f"{y:04d}-{m:02d}"


def parse_ym(s: str) -> tuple[int, int]:
    y, m = s.split("-")
    return int(y), int(m)


def month_bounds(y: int, m: int) -> tuple[str, str]:
    return date(y, m, 1).isoformat(), date(y, m, calendar.monthrange(y, m)[1]).isoformat()


def add_months(y: int, m: int, n: int) -> tuple[int, int]:
    idx = y * 12 + (m - 1) + n
    return idx // 12, idx % 12 + 1


def month_range(start: tuple, end: tuple):
    y, m = start
    while (y, m) <= end:
        yield y, m
        y, m = add_months(y, m, 1)


def clamp_day(y: int, m: int, d: int) -> date:
    return date(y, m, min(d, calendar.monthrange(y, m)[1]))


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%Y",
                 "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%d %b %y", "%d %B %Y", "%b %d, %Y",
                 "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d %b %Y, %I:%M %p")


def parse_date(value) -> str:
    """Parse common Indian statement date formats (day first) to ISO. Raises ValueError."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    s = re.sub(r"\s+", " ", str(value or "").strip())
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date: {value!r}")


# ---------- password ----------
def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_b64, hash_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iters))
        return hmac.compare_digest(dk, base64.b64decode(hash_b64))
    except (ValueError, AttributeError):
        return False


def norm_text(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())
