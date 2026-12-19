"""SQLite access: connections, schema init, integrity checks, helpers."""
from __future__ import annotations
import sqlite3, contextlib, json, datetime
from pathlib import Path
from .config import resource_path

SCHEMA_VERSION = 1


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=60, isolation_level=None)  # explicit transactions
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=60000")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    sql = resource_path("cafm/schema.sql").read_text(encoding="utf-8")
    conn.executescript(sql)
    conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))


@contextlib.contextmanager
def tx(conn: sqlite3.Connection):
    """Transaction scope: commit on success, rollback on error."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def integrity_report(conn: sqlite3.Connection) -> dict:
    """Validate database consistency; returns {'ok': bool, 'problems': [...]}."""
    problems = []
    r = conn.execute("PRAGMA integrity_check").fetchone()[0]
    if r != "ok":
        problems.append(f"integrity_check: {r}")
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    if fk:
        problems.append(f"{len(fk)} foreign-key violations")
    n = conn.execute("SELECT COUNT(*) FROM dup_members m LEFT JOIN files f ON f.id=m.file_id WHERE f.id IS NULL").fetchone()[0]
    if n:
        problems.append(f"{n} duplicate-group members point to missing files")
    n = conn.execute("SELECT COUNT(*) FROM ops_log WHERE status='pending'").fetchone()[0]
    if n:
        problems.append(f"{n} file operations were interrupted (will be reconciled on start)")
    return {"ok": not problems, "problems": problems}


def audit(conn, action: str, detail: str = "", actor: str = "user") -> None:
    conn.execute("INSERT INTO audit(actor,action,detail) VALUES(?,?,?)", (actor, action, detail))


def now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def jdump(o) -> str:
    return json.dumps(o, ensure_ascii=False, default=str)


def jload(s, default=None):
    try:
        return json.loads(s) if s else (default if default is not None else {})
    except Exception:
        return default if default is not None else {}


def open_db(cfg) -> sqlite3.Connection:
    conn = connect(cfg["database_path"])
    init_db(conn)
    return conn
