"""Chronological, hash-chained application activity log.

Each record stores the SHA-256 of its own content plus the previous record's hash, so
later alteration of a stored record can be detected by :func:`verify_chain`. Database
triggers block UPDATE/DELETE through the application. This is *tamper-evident* subject to
limitations (anyone with direct write access to the database file can rebuild the whole
chain); it is not tamper-proof, not a digital signature and not a blockchain.

The ``user`` field records the operating-system account under which DocVault AI runs. It
cannot identify who physically modified a monitored file.
"""
from __future__ import annotations

import hashlib
import json

from ..util import current_user, mask_text, new_id, now_iso


def _record_hash(fields: list) -> str:
    payload = json.dumps(fields, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _fmt(v):
    if v is None:
        return None
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str)
    return str(v)


def log_event(db, event_type: str, reference: str = "", previous=None, new=None,
              result: str = "success", details: str = "", user: str | None = None,
              mask: bool = True) -> str:
    user = user or current_user()
    previous, new, details = _fmt(previous), _fmt(new), _fmt(details) or ""
    if mask:
        previous, new, details = mask_text(previous), mask_text(new), mask_text(details)
    reference = _fmt(reference) or ""
    with db.transaction() as c:
        row = c.execute("SELECT record_hash FROM activity_log ORDER BY id DESC LIMIT 1").fetchone()
        prev_hash = row[0] if row else "GENESIS"
        event_id, ts = new_id(), now_iso()
        fields = [event_id, ts, event_type, reference, user, previous, new, result, details, prev_hash]
        rh = _record_hash(fields)
        c.execute(
            "INSERT INTO activity_log(event_id, timestamp, event_type, reference, user, previous_value,"
            " new_value, result, details, prev_hash, record_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (*fields, rh))
    return event_id


def verify_chain(db) -> dict:
    """Recompute the chain. Returns {'ok', 'checked', 'first_invalid_id', 'message'}."""
    prev = "GENESIS"
    checked = 0
    for r in db.query("SELECT * FROM activity_log ORDER BY id"):
        fields = [r["event_id"], r["timestamp"], r["event_type"], r["reference"], r["user"],
                  r["previous_value"], r["new_value"], r["result"], r["details"], r["prev_hash"]]
        if r["prev_hash"] != prev or _record_hash(fields) != r["record_hash"]:
            return {"ok": False, "checked": checked, "first_invalid_id": r["id"],
                    "message": f"Chain mismatch detected at activity record #{r['id']}."}
        prev = r["record_hash"]
        checked += 1
    return {"ok": True, "checked": checked, "first_invalid_id": None,
            "message": f"{checked} activity records verified; no chain inconsistency detected."}


def record_exception(db, source: str, message: str, reference: str = "", details: str = "",
                     severity: str = "exception") -> int:
    cur = db.execute(
        "INSERT INTO exceptions(source, reference, message, details, severity, created_at) VALUES (?,?,?,?,?,?)",
        (source, reference, mask_text(message), mask_text(details), severity, now_iso()))
    return cur.lastrowid


def activity_marker(db) -> int:
    return db.scalar("SELECT MAX(id) FROM activity_log", default=0)
