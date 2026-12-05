"""SQLite access: migrations, settings, audit log, backup/restore."""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from utils.paths import db_path as default_db_path, default_backup_dir, resource_dir, user_config_dir

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    """Thin thread-safe wrapper. One connection per thread (SQLite objects are not shareable)."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self.migrate()

    # ---- connection -------------------------------------------------
    @property
    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(str(self.path), timeout=30)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=FULL")
            self._local.conn = c
        return c

    def close(self):
        c = getattr(self._local, "conn", None)
        if c is not None:
            c.close()
            self._local.conn = None

    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        cur = self.conn.execute(sql, tuple(params))
        self.conn.commit()
        return cur

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, tuple(params)).fetchall()

    def one(self, sql: str, params: Iterable[Any] = ()):
        return self.conn.execute(sql, tuple(params)).fetchone()

    def insert(self, table: str, **values) -> int:
        cols = ",".join(values)
        qs = ",".join("?" for _ in values)
        cur = self.execute(f"INSERT INTO {table} ({cols}) VALUES ({qs})", values.values())
        return int(cur.lastrowid)

    def update(self, table: str, row_id: int, **values) -> None:
        sets = ",".join(f"{k}=?" for k in values)
        self.execute(f"UPDATE {table} SET {sets} WHERE id=?", (*values.values(), row_id))

    # ---- migrations -------------------------------------------------
    def migrate(self) -> int:
        c = self.conn
        c.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
        c.commit()
        cur = c.execute("SELECT COALESCE(MAX(version),0) FROM schema_version").fetchone()[0]
        for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
            ver = int(f.name.split("_")[0])
            if ver <= cur:
                continue
            c.executescript("BEGIN;\n" + f.read_text(encoding="utf-8") +
                            f"\nINSERT INTO schema_version(version, applied_at) VALUES ({ver}, '{now_iso()}');\nCOMMIT;")
            cur = ver
        return cur

    def schema_version(self) -> int:
        return int(self.one("SELECT COALESCE(MAX(version),0) v FROM schema_version")["v"])

    def integrity_ok(self) -> bool:
        return self.one("PRAGMA integrity_check")[0] == "ok"

    # ---- settings ---------------------------------------------------
    def get_setting(self, key: str, default: Any = None) -> Any:
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        if r is None:
            return default
        return json.loads(r["value"])

    def set_setting(self, key: str, value: Any) -> None:
        self.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (key, json.dumps(value)))

    # ---- audit ------------------------------------------------------
    def audit(self, action: str, entity: str = "", entity_id: Any = "", old: Any = None, new: Any = None, detail: str = "") -> None:
        self.execute(
            "INSERT INTO audit_log(ts,action,entity,entity_id,old_value,new_value,detail) VALUES(?,?,?,?,?,?,?)",
            (now_iso(), action, entity, str(entity_id),
             None if old is None else json.dumps(old, default=str),
             None if new is None else json.dumps(new, default=str), detail))

    # ---- backup / restore ------------------------------------------
    def backup(self, dest_dir: Path | str | None = None, keep: int = 0) -> Path:
        dest = Path(dest_dir) if dest_dir else default_backup_dir()
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / f"smartfiling_{datetime.now():%Y%m%d_%H%M%S}.db"
        src = self.conn
        bk = sqlite3.connect(str(target))
        try:
            src.backup(bk)
        finally:
            bk.close()
        # old backups are never deleted
        return target

    def restore(self, backup_file: Path | str) -> None:
        """Replace the live database with a backup. A safety copy of the current DB is kept alongside."""
        backup_file = Path(backup_file)
        probe = sqlite3.connect(str(backup_file))
        try:
            ok = probe.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            probe.close()
        if not ok:
            raise ValueError("Backup file failed the integrity check; nothing was changed.")
        self.close()
        safety = self.path.with_suffix(f".before_restore_{datetime.now():%Y%m%d_%H%M%S}.db")
        if self.path.exists():
            shutil.copy2(self.path, safety)
        for ext in ("-wal", "-shm"):
            p = Path(str(self.path) + ext)
            if p.exists():
                p.rename(Path(str(safety) + ext))    # kept with the safety copy, never deleted
        shutil.copy2(backup_file, self.path)
        self.migrate()


# ---- layered JSON config (bundled default, optional user override) -----------
def load_rules(name: str) -> dict:
    """Load config/<name>; a copy in the user data folder (if present) wins."""
    user = user_config_dir() / name
    base = resource_dir() / "config" / name
    p = user if user.exists() else base
    return json.loads(p.read_text(encoding="utf-8"))


def save_user_rules(name: str, data: dict) -> None:
    (user_config_dir() / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def reset_user_rules(name: str) -> None:
    p = user_config_dir() / name
    if p.exists():   # kept under another name, never deleted
        p.rename(p.with_name(f"{p.stem}.replaced_{datetime.now():%Y%m%d_%H%M%S_%f}{p.suffix}"))


def load_settings(db: Database) -> dict:
    defaults = json.loads((resource_dir() / "config" / "default_settings.json").read_text(encoding="utf-8"))
    for k in list(defaults):
        v = db.get_setting(k, None)
        if v is not None:
            defaults[k] = v
    return defaults
