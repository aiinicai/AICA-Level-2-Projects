"""Small shared helpers: timestamps, identifiers, masking, formatting."""
from __future__ import annotations

import datetime as _dt
import getpass
import os
import re
import uuid


def now_iso() -> str:
    """Local timestamp with offset, second precision."""
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def ts_to_iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    try:
        return _dt.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")
    except (OverflowError, OSError, ValueError):
        return None


def new_id() -> str:
    return uuid.uuid4().hex


def current_user() -> str:
    """Operating-system account under which the application runs (not proof of who changed a file)."""
    try:
        user = getpass.getuser()
    except Exception:  # pragma: no cover - extremely rare
        user = os.environ.get("USERNAME", "unknown")
    domain = os.environ.get("USERDOMAIN")
    return f"{domain}\\{user}" if domain else user


def human_size(n: int | float | None) -> str:
    if n is None:
        return "-"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


_ID_PATTERN = re.compile(r"\b(?:\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]|[A-Z]{5}\d{4}[A-Z]|[A-Z]{4}\d{5}[A-Z])\b")


def mask_identifier(value: str | None) -> str:
    """Mask a PAN/GSTIN/TAN-style identifier, keeping the first two and last two characters."""
    if not value:
        return ""
    v = str(value)
    if len(v) <= 4:
        return "*" * len(v)
    return v[:2] + "*" * (len(v) - 4) + v[-2:]


def mask_text(text: str | None) -> str:
    """Mask any identifier-like tokens appearing inside free text (used for logs and views)."""
    if not text:
        return text or ""
    return _ID_PATTERN.sub(lambda m: mask_identifier(m.group(0)), str(text))


FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def safe_cell(value):
    """Neutralise spreadsheet formula injection for untrusted text values."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value
