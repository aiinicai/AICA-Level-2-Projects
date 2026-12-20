"""SQLite connection management and schema for MailMate AI.

All access goes through ``get_connection()``, which opens a short-lived
connection with foreign keys enabled, commits on success and rolls back on
error. Short-lived connections are safe with Streamlit's threaded reruns.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

import config

SCHEMA_VERSION = 1

TABLES: tuple[str, ...] = ("tasks", "reminders", "email_metadata", "ai_analysis", "app_settings")

SCHEMA_SQL = """
-- Cached Gmail message metadata (populated from Phase 4)
CREATE TABLE IF NOT EXISTS email_metadata (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    gmail_message_id TEXT    NOT NULL UNIQUE CHECK (length(trim(gmail_message_id)) > 0),
    gmail_thread_id  TEXT,
    sender           TEXT,
    recipients       TEXT,
    subject          TEXT,
    snippet          TEXT,
    received_at      TEXT    CHECK (received_at IS NULL OR datetime(received_at) IS NOT NULL),
    labels           TEXT,
    is_read          INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_email_thread   ON email_metadata (gmail_thread_id);
CREATE INDEX IF NOT EXISTS idx_email_received ON email_metadata (received_at);

-- Tasks (Phase 2)
CREATE TABLE IF NOT EXISTS tasks (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    description      TEXT    NOT NULL CHECK (length(trim(description)) BETWEEN 1 AND 500),
    source_email_id  INTEGER REFERENCES email_metadata (id) ON DELETE SET NULL,
    source_email_ref TEXT    CHECK (source_email_ref IS NULL OR length(source_email_ref) <= 300),
    created_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    due_date         TEXT    CHECK (due_date IS NULL OR date(due_date) IS due_date),
    priority         TEXT    NOT NULL DEFAULT 'Medium' CHECK (priority IN ('High', 'Medium', 'Low')),
    status           TEXT    NOT NULL DEFAULT 'Pending'
                             CHECK (status IN ('Pending', 'In Progress', 'Completed')),
    category         TEXT    NOT NULL DEFAULT 'General',
    assigned_to      TEXT    NOT NULL DEFAULT '',
    notes            TEXT    NOT NULL DEFAULT '' CHECK (length(notes) <= 5000),
    completed_at     TEXT,
    CHECK ((status = 'Completed') = (completed_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_tasks_status       ON tasks (status);
CREATE INDEX IF NOT EXISTS idx_tasks_due_date     ON tasks (due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_priority     ON tasks (priority);
CREATE INDEX IF NOT EXISTS idx_tasks_source_email ON tasks (source_email_id);

-- Reminders (populated from Phase 6)
CREATE TABLE IF NOT EXISTS reminders (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id      INTEGER REFERENCES tasks (id) ON DELETE CASCADE,
    title        TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    message      TEXT    NOT NULL DEFAULT '',
    remind_at    TEXT    NOT NULL CHECK (datetime(remind_at) IS NOT NULL),
    status       TEXT    NOT NULL DEFAULT 'Scheduled'
                         CHECK (status IN ('Scheduled', 'Sent', 'Acknowledged', 'Cancelled')),
    recurrence   TEXT    NOT NULL DEFAULT 'none',
    delivered_at TEXT,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_reminders_due  ON reminders (status, remind_at);
CREATE INDEX IF NOT EXISTS idx_reminders_task ON reminders (task_id);

-- AI analysis results for emails (populated from Phase 3/5)
CREATE TABLE IF NOT EXISTS ai_analysis (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id      INTEGER NOT NULL REFERENCES email_metadata (id) ON DELETE CASCADE,
    analysis_type TEXT    NOT NULL
                          CHECK (analysis_type IN ('classification', 'summary', 'reply_draft', 'task_extraction')),
    model_name    TEXT,
    result_json   TEXT    NOT NULL CHECK (json_valid(result_json)),
    confidence    REAL    CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_ai_email ON ai_analysis (email_id, analysis_type);

-- Key/value application settings
CREATE TABLE IF NOT EXISTS app_settings (
    key        TEXT PRIMARY KEY CHECK (length(trim(key)) > 0),
    value      TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""

_READY_PATHS: set[Path] = set()


def now_iso() -> str:
    """Current local time as 'YYYY-MM-DD HH:MM:SS' (matches SQLite defaults)."""
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def get_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve the database file path (explicit path, else DATABASE_PATH from config)."""
    if db_path is None:
        return config.get_database_path()
    path = Path(db_path).expanduser()
    return path if path.is_absolute() else config.BASE_DIR / path


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    path = get_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("TDS", ("tds", "26as", "24q", "26q", "27q", "form 16")),
    ("Income Tax", ("income tax", "itr", "advance tax", "assessment", "143(", "148", "ais")),
    ("GST", ("gst", "gstr", "eway", "e-way", "igst", "cgst", "sgst")),
    ("MCA", ("mca", "roc", "aoc-4", "mgt-7", "dir-3", "din", "incorporation")),
    ("FEMA", ("fema", "fc-gpr", "fla", "odi", "fdi", "rbi")),
    ("Audit", ("audit", "caro", "3cd", "3ca", "3cb", "statutory audit", "internal audit")),
    ("Accounting", ("accounting", "balance sheet", "trial balance", "reconciliation", "ledger", "invoice")),
)


def _backfill_task_categories(conn: sqlite3.Connection) -> None:
    """One-time keyword categorization for existing tasks created before categories existed."""
    done = conn.execute(
        "SELECT value FROM app_settings WHERE key = 'categories_backfilled_v1'"
    ).fetchone()
    if done is not None:
        return
    rows = conn.execute("SELECT id, description, notes, source_email_ref FROM tasks WHERE category = 'General'").fetchall()
    for row in rows:
        haystack = f"{row['description']} {row['notes']} {row['source_email_ref'] or ''}".lower()
        for cat, keywords in _CATEGORY_KEYWORDS:
            if any(kw in haystack for kw in keywords):
                conn.execute("UPDATE tasks SET category = ? WHERE id = ?", (cat, row["id"]))
                break
    conn.execute(
        "INSERT OR REPLACE INTO app_settings (key, value, updated_at) VALUES ('categories_backfilled_v1', '1', ?)",
        (now_iso(),),
    )


def init_db(db_path: str | Path | None = None) -> Path:
    """Create all tables and indexes if they do not exist (idempotent)."""
    path = get_db_path(db_path)
    with get_connection(path) as conn:
        conn.executescript(SCHEMA_SQL)
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
        if "category" not in cols:
            conn.execute("ALTER TABLE tasks ADD COLUMN category TEXT NOT NULL DEFAULT 'General'")
        if "assigned_to" not in cols:
            conn.execute("ALTER TABLE tasks ADD COLUMN assigned_to TEXT NOT NULL DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_category ON tasks (category)")
        rem_cols = {row["name"] for row in conn.execute("PRAGMA table_info(reminders)").fetchall()}
        if "recurrence" not in rem_cols:
            conn.execute("ALTER TABLE reminders ADD COLUMN recurrence TEXT NOT NULL DEFAULT 'none'")
        _backfill_task_categories(conn)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version < SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    _READY_PATHS.add(path)
    return path


def ensure_db(db_path: str | Path | None = None) -> Path:
    """Initialise the database once per process (re-initialises if the file disappears)."""
    path = get_db_path(db_path)
    if path in _READY_PATHS and path.exists():
        return path
    return init_db(path)


# ---------------------------------------------------------------------------
# Application settings (key/value)
# ---------------------------------------------------------------------------
def get_setting(key: str, default: str | None = None, db_path: str | Path | None = None) -> str | None:
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return default if row is None or row["value"] is None else row["value"]


def set_setting(key: str, value: str | None, db_path: str | Path | None = None) -> None:
    if not key or not key.strip():
        raise ValueError("Setting key cannot be blank.")
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key.strip(), value, now_iso()),
        )


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------
def get_database_info(db_path: str | Path | None = None) -> dict:
    """Return path, size, schema version and row counts for status displays."""
    path = ensure_db(db_path)
    with get_connection(path) as conn:
        counts = {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES}
        schema_version = conn.execute("PRAGMA user_version").fetchone()[0]
        integrity = conn.execute("PRAGMA quick_check").fetchone()[0]
    try:
        display_path = str(path.relative_to(config.BASE_DIR))
    except ValueError:
        display_path = str(path)
    return {
        "path": path,
        "display_path": display_path,
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "schema_version": schema_version,
        "sqlite_version": sqlite3.sqlite_version,
        "integrity": integrity,
        "counts": counts,
    }


def backup_database(
    backup_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    *,
    prefix: str = "mailmate_backup",
) -> Path:
    """Create a consistent online SQLite backup using sqlite3.Connection.backup()."""
    src_path = ensure_db(db_path)
    target_dir = Path(backup_dir) if backup_dir is not None else config.get_backup_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_path = target_dir / f"{prefix}_{stamp}.db"
    counter = 1
    while dest_path.exists():
        dest_path = target_dir / f"{prefix}_{stamp}_{counter}.db"
        counter += 1

    src_conn = sqlite3.connect(src_path, timeout=10)
    dest_conn = sqlite3.connect(dest_path, timeout=10)
    try:
        src_conn.backup(dest_conn)
        dest_conn.commit()
    finally:
        dest_conn.close()
        src_conn.close()
    return dest_path


def validate_sqlite_backup(candidate_path: str | Path) -> dict:
    """Verify a backup file is a valid MailMate SQLite DB containing required tables."""
    path = Path(candidate_path)
    if not path.exists() or path.stat().st_size < 100:
        raise ValueError("Backup file is missing or empty.")
    with path.open("rb") as fh:
        header = fh.read(16)
    if header != b"SQLite format 3\x00":
        raise ValueError("Selected file is not a valid SQLite 3 database.")

    conn = sqlite3.connect(path, timeout=10)
    try:
        integrity = conn.execute("PRAGMA quick_check").fetchone()[0]
        if integrity != "ok":
            raise ValueError(f"Backup failed SQLite integrity check: {integrity}")
        found = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        missing = [tbl for tbl in TABLES if tbl not in found]
        if missing:
            raise ValueError(f"Backup is missing required MailMate tables: {', '.join(missing)}")
        counts = {tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0] for tbl in TABLES}
        return {"ok": True, "integrity": integrity, "counts": counts}
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Invalid SQLite database file: {exc}") from exc
    finally:
        conn.close()


def restore_database(
    source_path: str | Path,
    db_path: str | Path | None = None,
    *,
    create_safety_backup: bool = True,
) -> Path:
    """Validate a backup file and atomically restore it over the active database."""
    src_path = Path(source_path)
    validate_sqlite_backup(src_path)
    dest_path = get_db_path(db_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    if create_safety_backup and dest_path.exists() and dest_path.stat().st_size > 0:
        backup_database(
            backup_dir=dest_path.parent / "backups",
            db_path=dest_path,
            prefix="pre_restore_safety",
        )

    src_conn = sqlite3.connect(src_path, timeout=10)
    dest_conn = sqlite3.connect(dest_path, timeout=10)
    try:
        src_conn.backup(dest_conn)
        dest_conn.commit()
    finally:
        dest_conn.close()
        src_conn.close()

    _READY_PATHS.discard(dest_path)
    return ensure_db(dest_path)


def get_dashboard_email_metrics(db_path: str | Path | None = None, limit_recent: int = 6) -> dict:
    """Return total/unread/urgent/awaiting-response email counts and recently processed emails."""
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        total_emails = conn.execute("SELECT COUNT(*) FROM email_metadata").fetchone()[0]
        unread_emails = conn.execute("SELECT COUNT(*) FROM email_metadata WHERE is_read = 0").fetchone()[0]
        analysis_rows = conn.execute(
            """
            SELECT a.id, a.email_id, a.analysis_type, a.model_name, a.result_json, a.created_at,
                   e.gmail_message_id, e.sender, e.subject, e.is_read
            FROM ai_analysis a
            JOIN email_metadata e ON e.id = a.email_id
            ORDER BY a.id DESC
            """
        ).fetchall()

    latest_by_email: dict[int, dict] = {}
    urgent_ids: set[int] = set()
    awaiting_ids: set[int] = set()

    for row in analysis_rows:
        email_pk = int(row["email_id"])
        try:
            payload = json.loads(row["result_json"])
        except ValueError:
            payload = {}

        priority = str(payload.get("priority") or "").strip().lower()
        classification = str(payload.get("classification") or payload.get("category") or "").strip().lower()
        resp_req = payload.get("response_required")
        is_suspicious = bool(payload.get("is_suspicious"))

        if priority in {"high", "urgent"} or classification == "urgent":
            urgent_ids.add(email_pk)
        if not is_suspicious and (resp_req is True or str(resp_req).strip().lower() in {"yes", "true", "required"}):
            awaiting_ids.add(email_pk)

        if email_pk not in latest_by_email:
            latest_by_email[email_pk] = {
                "email_id": email_pk,
                "gmail_message_id": row["gmail_message_id"],
                "subject": row["subject"] or "(No subject)",
                "sender": row["sender"] or "(Unknown sender)",
                "analysis_type": row["analysis_type"],
                "model_name": row["model_name"] or "",
                "classification": payload.get("classification") or payload.get("category") or "",
                "priority": payload.get("priority") or "",
                "response_required": resp_req,
                "summary": payload.get("summary") or payload.get("overview") or "",
                "created_at": row["created_at"],
                "is_unread": not bool(row["is_read"]),
            }

    return {
        "total_emails": int(total_emails),
        "unread_emails": int(unread_emails),
        "urgent_emails": len(urgent_ids),
        "awaiting_response": len(awaiting_ids),
        "recently_processed": list(latest_by_email.values())[:limit_recent],
    }
