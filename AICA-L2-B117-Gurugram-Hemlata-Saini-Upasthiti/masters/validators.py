"""
Checks for Indian tax IDs, e-mail, mobile numbers and small text clean-ups.
Each validate_* function raises ValidationError with a plain-English message.
"""
import re

from django.core.exceptions import ValidationError

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
TAN_RE = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
CIN_RE = re.compile(r"^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$")
EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def clean_text(value) -> str:
    """Strip non-breaking spaces, tabs and repeated spaces (common in Excel copies)."""
    if value is None:
        return ""
    s = str(value).replace("\xa0", " ").replace("​", "").replace("\t", " ")
    return re.sub(r" {2,}", " ", s).strip()


def name_key(value) -> str:
    """Lower-case, punctuation-free form of a name, used for matching."""
    s = clean_text(value).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def validate_pan(value):
    if value and not PAN_RE.match(value):
        raise ValidationError(f"'{value}' is not a valid PAN. Format: 5 letters, 4 digits, 1 letter (e.g. AABCZ2590A).")


def gstin_checksum_ok(gstin: str) -> bool:
    """The 15th character of a GSTIN is a check digit worked out from the first 14."""
    total = 0
    for i, ch in enumerate(gstin[:14]):
        n = GST_CHARS.index(ch) * (2 if i % 2 else 1)
        total += n // 36 + n % 36
    return GST_CHARS[(36 - total % 36) % 36] == gstin[14]


def validate_gstin(value):
    if not value:
        return
    if not GSTIN_RE.match(value):
        raise ValidationError(f"'{value}' is not a valid GSTIN. Format: 2-digit state code + PAN + 3 characters (e.g. 06AABCZ2590A1ZL).")
    if not gstin_checksum_ok(value):
        raise ValidationError(f"GSTIN '{value}' fails the check-digit test. Please re-check it for a typing mistake.")


def check_pan_matches_gstin(pan, gstin):
    if pan and gstin and len(gstin) >= 12 and gstin[2:12] != pan:
        raise ValidationError({"gstin": f"PAN inside the GSTIN ({gstin[2:12]}) does not match the PAN ({pan})."})


def validate_tan(value):
    if value and not TAN_RE.match(value):
        raise ValidationError(f"'{value}' is not a valid TAN. Format: 4 letters, 5 digits, 1 letter.")


def validate_cin(value):
    if value and not CIN_RE.match(value):
        raise ValidationError(f"'{value}' is not a valid CIN (21 characters, e.g. U72900HR2018PTC012345).")


def validate_email_list(value):
    """One or more e-mail addresses separated by commas or semicolons."""
    if not value:
        return
    for part in re.split(r"[;,]", value):
        part = part.strip()
        if part and not EMAIL_RE.match(part):
            raise ValidationError(f"'{part}' is not a valid e-mail address.")


def normalise_mobile(value) -> str:
    """Turn '+91 99905 27930', '099905-27930' or 9990527930.0 into '9990527930'."""
    s = clean_text(value)
    if s.endswith(".0"):
        s = s[:-2]
    digits = re.sub(r"\D", "", s)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if digits else s


def validate_mobile(value):
    if value and not re.match(r"^[6-9][0-9]{9}$", value):
        raise ValidationError(f"'{value}' is not a valid 10-digit Indian mobile number.")
