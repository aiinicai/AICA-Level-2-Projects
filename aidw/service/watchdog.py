"""Portable watchdog logic used by the Windows service (testable on any OS)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from ..db import add_alert

OK = "ok"
NO_AGENT = "no_agent"
STALE = "stale"


@dataclass
class Health:
    status: str
    last_heartbeat: float | None = None


def check_agent(conn: sqlite3.Connection, username: str, now: float,
                stale_after: float) -> Health:
    """Is a recorder agent for `username` alive (open session, fresh heartbeat)?"""
    row = conn.execute(
        "SELECT last_heartbeat FROM sessions WHERE ended_at IS NULL "
        "AND username = ? COLLATE NOCASE ORDER BY id DESC LIMIT 1", (username,)).fetchone()
    if row is None:
        return Health(NO_AGENT)
    if now - row["last_heartbeat"] > stale_after:
        return Health(STALE, row["last_heartbeat"])
    return Health(OK, row["last_heartbeat"])


def raise_alert_once(conn: sqlite3.Connection, severity: str, kind: str, message: str,
                     username: str | None, now: float, dedupe_sec: float = 600) -> bool:
    """Create an alert unless the same kind for the same user was raised recently."""
    recent = conn.execute(
        "SELECT 1 FROM alerts WHERE kind=? AND COALESCE(username,'')=COALESCE(?,'') "
        "AND ts > ? LIMIT 1", (kind, username, now - dedupe_sec)).fetchone()
    if recent:
        return False
    add_alert(conn, severity, kind, message, username, ts=now)
    return True
