"""Optional local persistence (SQLite) so uploaded files, forecast overrides, FY+1 scenarios and report items
survive a restart. One small file on this computer: storage/workspace.db. No server, no network.

Everything here is best effort: if the file cannot be read or written the app carries on in memory.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
from pathlib import Path

log = logging.getLogger("bva.store")

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (kind TEXT PRIMARY KEY, name TEXT NOT NULL, content BLOB NOT NULL,
    sheet TEXT, mapping TEXT, sample INTEGER NOT NULL DEFAULT 0, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
"""


def default_path(root: Path) -> Path | None:
    """storage/workspace.db next to the app; BVA_DB overrides it; BVA_DB=off disables saving."""
    env = os.environ.get("BVA_DB", "").strip()
    if env.lower() in ("off", "none", "0", "false"):
        return None
    return Path(env) if env else Path(root) / "storage" / "workspace.db"


class Store:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.ok = True
        self._run(lambda c: c.executescript(SCHEMA))

    def _run(self, fn):  # type: ignore[no-untyped-def]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(self.path, timeout=10)
            try:
                with con:
                    return fn(con)
            finally:
                con.close()
        except (sqlite3.Error, OSError) as exc:
            if self.ok:
                log.warning("Saving is switched off: %s", exc)
            self.ok = False
            return None

    # ----------------------------------------------------------------- files
    def save_files(self, rows: list[dict]) -> None:
        def go(c: sqlite3.Connection) -> None:
            c.execute("DELETE FROM files")
            c.executemany("INSERT INTO files (kind, name, content, sheet, mapping, sample) VALUES (?,?,?,?,?,?)",
                          [(r["kind"], r["name"], r["content"], r.get("sheet"), json.dumps(r.get("mapping") or {}), int(bool(r.get("sample")))) for r in rows])
        self._run(go)

    def load_files(self) -> list[dict]:
        rows = self._run(lambda c: c.execute("SELECT kind, name, content, sheet, mapping, sample FROM files").fetchall()) or []
        return [{"kind": k, "name": n, "content": bytes(b), "sheet": s, "mapping": json.loads(m or "{}"), "sample": bool(sm)} for k, n, b, s, m, sm in rows]

    # ----------------------------------------------------------------- small state values
    def put(self, key: str, value: object) -> None:
        self._run(lambda c: c.execute("INSERT INTO state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, saved_at=CURRENT_TIMESTAMP",
                                      (key, json.dumps(value))))

    def get(self, key: str, default: object = None) -> object:
        row = self._run(lambda c: c.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone())
        if not row:
            return default
        try:
            return json.loads(row[0])
        except ValueError:
            return default

    def delete(self, *keys: str) -> None:
        self._run(lambda c: [c.execute("DELETE FROM state WHERE key=?", (k,)) for k in keys])

    # ----------------------------------------------------------------- activity log (append-only; kept when data is cleared)
    def log_event(self, ts: str, event: str, detail: dict) -> None:
        self._run(lambda c: c.execute("INSERT INTO audit_log (ts, event, detail) VALUES (?,?,?)", (ts, event, json.dumps(detail, default=str))))

    def load_log(self, limit: int = 500) -> list[dict]:
        rows = self._run(lambda c: c.execute("SELECT id, ts, event, detail FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()) or []
        out = []
        for i, ts, ev, d in rows:
            try:
                det = json.loads(d)
            except ValueError:
                det = {}
            out.append({"id": i, "ts": ts, "event": ev, "detail": det})
        return out

    def wipe(self) -> None:
        self._run(lambda c: (c.execute("DELETE FROM files"), c.execute("DELETE FROM state")))
