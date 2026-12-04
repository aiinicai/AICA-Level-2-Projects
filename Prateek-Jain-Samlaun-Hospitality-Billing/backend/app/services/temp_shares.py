"""Opaque, short-lived public share links (WhatsApp PDF).

URLs look like /s/{token} — no invoice number, unguessable random token, 1-hour TTL.
"""
from __future__ import annotations

import json
import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.paths import data_dir

_LOCK = threading.Lock()
DEFAULT_TTL_HOURS = 1


def _shares_file():
    return data_dir() / "temp_shares.json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load() -> dict[str, Any]:
    path = _shares_file()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data: dict[str, Any]) -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    _shares_file().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _purge(data: dict[str, Any]) -> dict[str, Any]:
    now = _now()
    kept: dict[str, Any] = {}
    for token, row in data.items():
        try:
            exp = datetime.fromisoformat(str(row.get("exp") or ""))
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp > now:
                kept[token] = row
        except Exception:
            continue
    return kept


def create_temp_share(invoice_no: str, ttl_hours: float = DEFAULT_TTL_HOURS) -> str:
    """Create an unguessable share token for invoice_no. Returns the token string."""
    inv = (invoice_no or "").strip()
    if not inv:
        raise ValueError("invoice_no required")
    token = secrets.token_urlsafe(32)  # ~43 chars, no invoice structure
    exp = _now() + timedelta(hours=max(0.1, float(ttl_hours)))
    with _LOCK:
        data = _purge(_load())
        data[token] = {"invoice_no": inv, "exp": exp.isoformat()}
        _save(data)
    return token


def resolve_temp_share(token: str) -> Optional[str]:
    """Return invoice_no if token is valid and not expired, else None."""
    t = (token or "").strip()
    if not t or len(t) < 16:
        return None
    with _LOCK:
        raw = _load()
        data = _purge(raw)
        if len(data) != len(raw):
            _save(data)
        row = data.get(t)
        if not row:
            return None
        return str(row.get("invoice_no") or "").strip() or None
