"""SQLite storage: schema, migrations and small helpers.

One database file is shared by the recorder agent (one per logged-in user)
and the Windows service. WAL mode lets them write concurrently.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 8

# Event types written by Stage 1 (kept here so later stages share one list).
EVENT_TYPES = (
    "agent_start", "agent_stop", "agent_note", "interruption", "time_gap",
    "app_switch", "screenshot", "screenshot_skipped",
    "click", "key_summary",
    "idle_start", "idle_end", "locked", "unlocked",
)

_MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        hostname TEXT NOT NULL,
        windows_session_id INTEGER,
        started_at REAL NOT NULL,
        ended_at REAL,
        last_heartbeat REAL NOT NULL,
        end_reason TEXT,
        agent_version TEXT NOT NULL,
        config_hash TEXT
    );
    CREATE INDEX idx_sessions_open ON sessions(username, ended_at);

    CREATE TABLE app_segments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        app_name TEXT NOT NULL,
        window_title TEXT NOT NULL,
        excluded INTEGER NOT NULL DEFAULT 0,
        start_ts REAL NOT NULL,
        end_ts REAL NOT NULL,
        click_count INTEGER NOT NULL DEFAULT 0,
        key_count INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX idx_segments_start ON app_segments(start_ts);
    CREATE INDEX idx_segments_session ON app_segments(session_id, start_ts);

    CREATE TABLE events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        segment_id INTEGER REFERENCES app_segments(id) ON DELETE SET NULL,
        ts REAL NOT NULL,
        type TEXT NOT NULL,
        app_name TEXT,
        window_title TEXT,
        detail TEXT
    );
    CREATE INDEX idx_events_session_ts ON events(session_id, ts);
    CREATE INDEX idx_events_ts ON events(ts);

    CREATE TABLE screenshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        event_id INTEGER REFERENCES events(id) ON DELETE SET NULL,
        ts REAL NOT NULL,
        file_path TEXT NOT NULL,
        width INTEGER NOT NULL,
        height INTEGER NOT NULL,
        size_bytes INTEGER NOT NULL,
        trigger TEXT NOT NULL
    );
    CREATE INDEX idx_screenshots_ts ON screenshots(ts);

    CREATE TABLE alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts REAL NOT NULL,
        severity TEXT NOT NULL CHECK (severity IN ('info','warning','critical')),
        kind TEXT NOT NULL,
        message TEXT NOT NULL,
        username TEXT,
        acknowledged INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX idx_alerts_ts ON alerts(ts);

    CREATE TABLE audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts REAL NOT NULL,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        detail TEXT
    );

    CREATE TABLE kv (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at REAL NOT NULL
    );
    """,
    2: """
    ALTER TABLE app_segments ADD COLUMN url_domain TEXT;
    ALTER TABLE screenshots ADD COLUMN ocr_terms TEXT;

    CREATE TABLE process_types (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        signature TEXT,
        source TEXT NOT NULL DEFAULT 'auto' CHECK (source IN ('auto','admin')),
        created_at REAL NOT NULL
    );
    CREATE UNIQUE INDEX idx_process_types_sig ON process_types(signature)
        WHERE signature IS NOT NULL AND source = 'auto';

    CREATE TABLE process_instances (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        day TEXT NOT NULL,
        process_type_id INTEGER NOT NULL REFERENCES process_types(id),
        start_ts REAL NOT NULL,
        end_ts REAL NOT NULL,
        active_sec REAL NOT NULL,
        interrupted_sec REAL NOT NULL DEFAULT 0,
        switches INTEGER NOT NULL DEFAULT 0,
        contexts TEXT NOT NULL,
        confidence REAL NOT NULL,
        reason TEXT NOT NULL,
        label_source TEXT NOT NULL DEFAULT 'auto' CHECK (label_source IN ('auto','rule'))
    );
    CREATE INDEX idx_instances_day ON process_instances(day, username);

    CREATE TABLE process_instance_segments (
        segment_id INTEGER PRIMARY KEY REFERENCES app_segments(id) ON DELETE CASCADE,
        instance_id INTEGER NOT NULL REFERENCES process_instances(id) ON DELETE CASCADE
    );
    CREATE INDEX idx_pis_instance ON process_instance_segments(instance_id);

    CREATE TABLE process_rules (
        context_key TEXT PRIMARY KEY,
        process_type_id INTEGER NOT NULL REFERENCES process_types(id),
        created_by TEXT NOT NULL,
        created_at REAL NOT NULL
    );
    """,
    3: """
    CREATE TABLE process_docs (
        process_type_id INTEGER PRIMARY KEY REFERENCES process_types(id) ON DELETE CASCADE,
        objective TEXT, inputs TEXT, outputs TEXT, business_rules TEXT, decisions TEXT,
        exceptions TEXT, expected_results TEXT, approvals TEXT,
        updated_by TEXT NOT NULL,
        updated_at REAL NOT NULL
    );
    """,
    4: """
    CREATE TABLE employee_profiles (
        username TEXT PRIMARY KEY COLLATE NOCASE,
        display_name TEXT, role TEXT, department TEXT,
        updated_by TEXT NOT NULL, updated_at REAL NOT NULL
    );
    CREATE TABLE quality_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL COLLATE NOCASE,
        process_type_id INTEGER REFERENCES process_types(id) ON DELETE SET NULL,
        period_start TEXT NOT NULL, period_end TEXT NOT NULL,
        items_checked INTEGER NOT NULL CHECK (items_checked >= 0),
        errors_found INTEGER NOT NULL CHECK (errors_found >= 0),
        rework_items INTEGER NOT NULL DEFAULT 0 CHECK (rework_items >= 0),
        note TEXT, entered_by TEXT NOT NULL, entered_at REAL NOT NULL
    );
    CREATE INDEX idx_quality_user ON quality_records(username, period_start);
    CREATE TABLE assessment_contests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL COLLATE NOCASE,
        period_kind TEXT NOT NULL, period_start TEXT NOT NULL,
        subject TEXT NOT NULL, comment TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','upheld','adjusted','withdrawn')),
        created_by TEXT NOT NULL, created_at REAL NOT NULL,
        resolved_by TEXT, resolved_at REAL, resolution_note TEXT
    );
    CREATE INDEX idx_contests_user ON assessment_contests(username, period_start);
    CREATE TABLE performance_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL COLLATE NOCASE,
        period_kind TEXT NOT NULL, period_start TEXT NOT NULL, period_end TEXT NOT NULL,
        generated_by TEXT NOT NULL, generated_at REAL NOT NULL,
        summary TEXT NOT NULL, files TEXT
    );
    """,
    5: """
    CREATE TABLE screen_samples (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        segment_id INTEGER REFERENCES app_segments(id) ON DELETE SET NULL,
        ts REAL NOT NULL,
        terms TEXT NOT NULL
    );
    CREATE INDEX idx_screen_samples ON screen_samples(session_id, ts);
    ALTER TABLE process_types ADD COLUMN status TEXT NOT NULL DEFAULT 'auto';
    ALTER TABLE process_types ADD COLUMN app TEXT;
    ALTER TABLE process_types ADD COLUMN profile TEXT;
    ALTER TABLE process_instances ADD COLUMN terms TEXT;
    ALTER TABLE process_instances ADD COLUMN states TEXT;
    CREATE TABLE process_instance_segments_new (
        segment_id INTEGER NOT NULL REFERENCES app_segments(id) ON DELETE CASCADE,
        instance_id INTEGER NOT NULL REFERENCES process_instances(id) ON DELETE CASCADE,
        weight REAL NOT NULL DEFAULT 1.0,
        PRIMARY KEY (segment_id, instance_id)
    );
    INSERT INTO process_instance_segments_new(segment_id, instance_id, weight)
        SELECT segment_id, instance_id, 1.0 FROM process_instance_segments;
    DROP TABLE process_instance_segments;
    ALTER TABLE process_instance_segments_new RENAME TO process_instance_segments;
    CREATE INDEX idx_pis_instance ON process_instance_segments(instance_id);
    CREATE TABLE process_type_seeds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        process_type_id INTEGER NOT NULL REFERENCES process_types(id) ON DELETE CASCADE,
        app TEXT NOT NULL, terms TEXT NOT NULL,
        created_by TEXT NOT NULL, created_at REAL NOT NULL
    );
    CREATE INDEX idx_seeds_type ON process_type_seeds(process_type_id);
    """,
    6: """
    CREATE TABLE suggestion_decisions (
        process_type_id INTEGER NOT NULL REFERENCES process_types(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('accepted','rejected','deferred')),
        note TEXT, decided_by TEXT NOT NULL, decided_at REAL NOT NULL,
        PRIMARY KEY (process_type_id, kind)
    );
    CREATE TABLE workflows (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        description TEXT, process_type_id INTEGER REFERENCES process_types(id) ON DELETE SET NULL,
        app TEXT NOT NULL, script TEXT NOT NULL, data_path TEXT, max_rows INTEGER NOT NULL DEFAULT 200,
        status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approved','disabled')),
        version INTEGER NOT NULL DEFAULT 1,
        created_by TEXT NOT NULL, created_at REAL NOT NULL, updated_by TEXT, updated_at REAL,
        approved_by TEXT, approved_at REAL, approved_hash TEXT
    );
    CREATE TABLE workflow_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workflow_id INTEGER NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        version INTEGER NOT NULL, mode TEXT NOT NULL CHECK (mode IN ('dry','live')),
        started_by TEXT NOT NULL, started_at REAL NOT NULL, ended_at REAL,
        status TEXT NOT NULL DEFAULT 'running', rows_total INTEGER, rows_done INTEGER DEFAULT 0,
        message TEXT
    );
    CREATE TABLE workflow_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id INTEGER NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
        ts REAL NOT NULL, row_no INTEGER, step_no INTEGER, action TEXT NOT NULL, result TEXT NOT NULL, detail TEXT
    );
    CREATE INDEX idx_wlog_run ON workflow_log(run_id, id);
    """,
    7: """
    CREATE TABLE ui_actions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL REFERENCES sessions(id),
        segment_id INTEGER, ts REAL NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('click','field')),
        control_type TEXT NOT NULL, label TEXT NOT NULL
    );
    CREATE INDEX idx_ui_actions_session_ts ON ui_actions(session_id, ts);
    """,
    8: """
    ALTER TABLE workflow_runs ADD COLUMN trigger_kind TEXT NOT NULL DEFAULT 'manual';
    ALTER TABLE workflow_runs ADD COLUMN source_file TEXT;
    CREATE TABLE workflow_schedules (
        workflow_id INTEGER PRIMARY KEY REFERENCES workflows(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK (kind IN ('daily','interval','inbox')),
        at_time TEXT, every_min INTEGER, inbox_dir TEXT,
        unattended INTEGER NOT NULL DEFAULT 0,
        standing_hash TEXT, standing_by TEXT, standing_at REAL,
        enabled INTEGER NOT NULL DEFAULT 1,
        task_name TEXT, created_by TEXT NOT NULL, created_at REAL NOT NULL
    );
    """,
}


def connect(db_file: Path | str) -> sqlite3.Connection:
    """Open a connection with the settings every part of the app relies on."""
    conn = sqlite3.connect(str(db_file), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def init_db(db_file: Path | str) -> sqlite3.Connection:
    """Create or upgrade the database. Safe to call repeatedly."""
    Path(db_file).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_file)
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
    row = conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
    current = row["v"] or 0
    if current > SCHEMA_VERSION:
        conn.close()
        raise RuntimeError(
            f"Database schema version {current} is newer than this program "
            f"supports ({SCHEMA_VERSION}). Install the newer program version.")
    for version in range(current + 1, SCHEMA_VERSION + 1):
        conn.executescript("BEGIN;" + _MIGRATIONS[version]
                           + f"INSERT INTO schema_version(version) VALUES ({version});"
                           "COMMIT;")
    return conn


# ---------------------------------------------------------------------------
def dumps(detail: dict[str, Any] | None) -> str | None:
    if not detail:
        return None
    return json.dumps(detail, ensure_ascii=False, separators=(",", ":"))


def insert_event(conn: sqlite3.Connection, session_id: int, ts: float, etype: str,
                 app_name: str | None = None, window_title: str | None = None,
                 detail: dict[str, Any] | None = None,
                 segment_id: int | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO events(session_id, segment_id, ts, type, app_name, window_title, detail)"
        " VALUES (?,?,?,?,?,?,?)",
        (session_id, segment_id, ts, etype, app_name, window_title, dumps(detail)))
    return int(cur.lastrowid)


def add_alert(conn: sqlite3.Connection, severity: str, kind: str, message: str,
              username: str | None = None, ts: float | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO alerts(ts, severity, kind, message, username) VALUES (?,?,?,?,?)",
        (ts if ts is not None else time.time(), severity, kind, message, username))
    conn.commit()
    return int(cur.lastrowid)


def kv_set(conn: sqlite3.Connection, key: str, value: str, ts: float | None = None) -> None:
    conn.execute(
        "INSERT INTO kv(key, value, updated_at) VALUES (?,?,?)"
        " ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, value, ts if ts is not None else time.time()))
    conn.commit()


def kv_get(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None
