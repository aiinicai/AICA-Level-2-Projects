"""Small GST helpers shared by the app and the dummy-data maker."""
import re

CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")


def gstin_check_char(first14):
    """The 15th character of a GSTIN is calculated from the first 14."""
    total = 0
    for i, ch in enumerate(first14):
        product = CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return CHARS[(36 - total % 36) % 36]


def gstin_is_valid(gstin):
    return bool(GSTIN_RE.fullmatch(gstin or "")) and gstin_check_char(gstin[:14]) == gstin[14]


def normalise_invoice_no(number):
    """INV-001, INV/1 and inv 0001 all become INV|1."""
    parts = re.findall(r"[A-Z]+|\d+", str(number).upper())
    return "|".join(p.lstrip("0") or "0" if p.isdigit() else p for p in parts)


def indian_format(x):
    sign = "-" if x < 0 else ""
    whole, dec = f"{abs(x):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    while head:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    return f"{sign}{tail}.{dec}"
