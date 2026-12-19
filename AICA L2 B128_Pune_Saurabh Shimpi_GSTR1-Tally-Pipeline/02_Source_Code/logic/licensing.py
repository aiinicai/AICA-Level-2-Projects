"""Shared cryptographic licensing, 24-key non-repeat generator, and password hashing."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import struct
from collections import deque
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

_LICENSE_SECRET = b"AICA_L2_GSTR1_TALLY_PIPELINE::OFFLINE_LICENSE_HMAC_SECRET::2026"
_LICENSE_DOMAIN = b"|GSTR1_TALLY_V1"
_EPOCH_DATE = date(2025, 1, 1)
_KEY_PREFIX = "GSTR"
_KEY_VERSION = 1
NON_REPEAT_WINDOW = 24

# 32 unambiguous uppercase symbols (excludes 0, O, 1, I) -> 5 bits per character
_B32_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_B32_INDEX = {ch: idx for idx, ch in enumerate(_B32_ALPHABET)}

PLAN_SPECS: dict[str, tuple[int, str, int]] = {
    "TRIAL": (1, "TRIAL (30 Days)", 30),
    "STANDARD": (2, "STANDARD (1 Year)", 365),
    "PRO": (3, "PRO (1 Year)", 365),
    "LIFETIME": (4, "LIFETIME (No Expiry)", 0),
}
_CODE_TO_PLAN: dict[int, tuple[str, str]] = {
    code: (key, label) for key, (code, label, _days) in PLAN_SPECS.items()
}


@dataclass(slots=True)
class LicenseValidationResult:
    valid: bool
    status: str  # VALID | EXPIRED | INVALID
    reason: str
    normalized_key: str = ""
    plan_code: str = ""
    plan_name: str = ""
    issued_date: str = ""
    expiry_date: str = ""
    days_remaining: int | None = None


def _b32_encode_15bytes(data: bytes) -> str:
    if len(data) != 15:
        raise ValueError("Expected exactly 15 payload bytes")
    val = int.from_bytes(data, "big")
    chars = []
    for shift in range(115, -1, -5):
        chars.append(_B32_ALPHABET[(val >> shift) & 0x1F])
    return "".join(chars)


def _b32_decode_24chars(token: str) -> bytes:
    if len(token) != 24:
        raise ValueError("Invalid key length")
    val = 0
    for ch in token:
        if ch not in _B32_INDEX:
            raise ValueError(f"Unsupported character '{ch}' in license key")
        val = (val << 5) | _B32_INDEX[ch]
    return val.to_bytes(15, "big")


def normalize_license_key(raw_key: str) -> str:
    """Clean whitespace/hyphens and format into canonical GSTR-XXXXXX-XXXXXX-XXXXXX-XXXXXX."""
    cleaned = "".join(ch for ch in (raw_key or "").upper().strip() if ch.isalnum())
    if cleaned.startswith(_KEY_PREFIX) and len(cleaned) == 28:
        body = cleaned[4:]
    elif len(cleaned) == 24:
        body = cleaned
    else:
        return (raw_key or "").upper().strip()
    groups = [body[i : i + 6] for i in range(0, 24, 6)]
    return f"{_KEY_PREFIX}-" + "-".join(groups)


def _sign_payload(payload_9: bytes) -> bytes:
    return hmac.new(_LICENSE_SECRET, payload_9 + _LICENSE_DOMAIN, hashlib.sha256).digest()[:6]


def build_license_key_from_parts(
    plan: str = "STANDARD",
    validity_days: int | None = None,
    issue_date: date | None = None,
    nonce_bytes: bytes | None = None,
) -> str:
    plan_key = (plan or "STANDARD").upper().strip()
    if plan_key not in PLAN_SPECS:
        raise ValueError(f"Unknown license plan: {plan}")
    plan_num, _label, default_days = PLAN_SPECS[plan_key]
    days = default_days if validity_days is None else max(0, min(65535, int(validity_days)))
    if plan_key == "LIFETIME":
        days = 0

    issued = issue_date or date.today()
    issue_day = max(0, min(65535, (issued - _EPOCH_DATE).days))
    nonce = nonce_bytes if (nonce_bytes is not None and len(nonce_bytes) == 4) else secrets.token_bytes(4)
    ver_plan = (_KEY_VERSION << 4) | (plan_num & 0x0F)
    payload_9 = struct.pack(">BHH4s", ver_plan, days, issue_day, nonce)
    tag_6 = _sign_payload(payload_9)
    encoded = _b32_encode_15bytes(payload_9 + tag_6)
    groups = [encoded[i : i + 6] for i in range(0, 24, 6)]
    return f"{_KEY_PREFIX}-" + "-".join(groups)


def generate_unique_license_key(
    plan: str = "STANDARD",
    validity_days: int | None = None,
    recent_keys: Iterable[str] = (),
    exclude_keys: Iterable[str] = (),
    issue_date: date | None = None,
    candidate_nonces: Iterable[bytes] | None = None,
) -> str:
    """Generate a signed license key guaranteed not to repeat the previous 24 (or any excluded) keys."""
    recent_window = deque((normalize_license_key(k) for k in recent_keys), maxlen=NON_REPEAT_WINDOW)
    forbidden = set(recent_window) | {normalize_license_key(k) for k in exclude_keys}

    nonce_iter = iter(candidate_nonces) if candidate_nonces is not None else None
    for _ in range(1000):
        nonce = None
        if nonce_iter is not None:
            try:
                nonce = next(nonce_iter)
            except StopIteration:
                nonce_iter = None
        candidate = build_license_key_from_parts(
            plan=plan,
            validity_days=validity_days,
            issue_date=issue_date,
            nonce_bytes=nonce,
        )
        if candidate not in forbidden:
            return candidate
    raise RuntimeError("Exhausted attempts to generate a non-repeating license key.")


def validate_license_key(raw_key: str, check_date: date | None = None) -> LicenseValidationResult:
    """Cryptographically verify a license key and check expiry."""
    normalized = normalize_license_key(raw_key)
    cleaned = "".join(ch for ch in normalized if ch.isalnum())
    if not cleaned.startswith(_KEY_PREFIX) or len(cleaned) != 28:
        return LicenseValidationResult(
            valid=False,
            status="INVALID",
            reason="License key must match format GSTR-XXXXXX-XXXXXX-XXXXXX-XXXXXX.",
            normalized_key=normalized,
        )
    body = cleaned[4:]
    try:
        raw_15 = _b32_decode_24chars(body)
    except ValueError as exc:
        return LicenseValidationResult(
            valid=False,
            status="INVALID",
            reason=str(exc),
            normalized_key=normalized,
        )

    payload_9, tag_6 = raw_15[:9], raw_15[9:]
    if not hmac.compare_digest(tag_6, _sign_payload(payload_9)):
        return LicenseValidationResult(
            valid=False,
            status="INVALID",
            reason="Invalid license key signature.",
            normalized_key=normalized,
        )

    ver_plan, days_valid, issue_day, _nonce = struct.unpack(">BHH4s", payload_9)
    version = (ver_plan >> 4) & 0x0F
    plan_num = ver_plan & 0x0F
    if version != _KEY_VERSION or plan_num not in _CODE_TO_PLAN:
        return LicenseValidationResult(
            valid=False,
            status="INVALID",
            reason="Unsupported license key version or plan.",
            normalized_key=normalized,
        )

    plan_code, plan_name = _CODE_TO_PLAN[plan_num]
    issued = _EPOCH_DATE + timedelta(days=int(issue_day))
    today = check_date or date.today()

    if days_valid == 0:
        return LicenseValidationResult(
            valid=True,
            status="VALID",
            reason="Active Lifetime License.",
            normalized_key=normalized,
            plan_code=plan_code,
            plan_name=plan_name,
            issued_date=issued.isoformat(),
            expiry_date="LIFETIME",
            days_remaining=None,
        )

    expiry = issued + timedelta(days=int(days_valid))
    remaining = (expiry - today).days
    if remaining < 0:
        return LicenseValidationResult(
            valid=False,
            status="EXPIRED",
            reason=f"License expired on {expiry.strftime('%d-%m-%Y')}.",
            normalized_key=normalized,
            plan_code=plan_code,
            plan_name=plan_name,
            issued_date=issued.isoformat(),
            expiry_date=expiry.isoformat(),
            days_remaining=remaining,
        )

    return LicenseValidationResult(
        valid=True,
        status="VALID",
        reason=f"Active ({remaining} day(s) remaining).",
        normalized_key=normalized,
        plan_code=plan_code,
        plan_name=plan_name,
        issued_date=issued.isoformat(),
        expiry_date=expiry.isoformat(),
        days_remaining=remaining,
    )


def mask_license_key(key: str) -> str:
    norm = normalize_license_key(key)
    parts = norm.split("-")
    if len(parts) == 5:
        return f"{parts[0]}-{parts[1]}-******-******-{parts[4]}"
    return norm


# --- Password Hashing (PBKDF2-HMAC-SHA256) ---

_PBKDF2_ITERATIONS = 120_000


def hash_password(password: str, salt_hex: str | None = None) -> str:
    if not password:
        raise ValueError("Password cannot be empty")
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iters = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
    return hmac.compare_digest(actual, expected)
