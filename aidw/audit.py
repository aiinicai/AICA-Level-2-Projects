"""Audit log: who did what to the monitoring system (configuration, purges...)."""
from __future__ import annotations

import sqlite3
import time
from typing import Any

from .db import dumps


def log_action(conn: sqlite3.Connection, actor: str, action: str,
               detail: dict[str, Any] | None = None) -> None:
    conn.execute(
        "INSERT INTO audit_log(ts, actor, action, detail) VALUES (?,?,?,?)",
        (time.time(), actor, action, dumps(detail)))
    conn.commit()
