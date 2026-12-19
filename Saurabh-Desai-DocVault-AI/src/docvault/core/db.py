"""Local SQLite database: connections, transactions and versioned schema migrations.

Notes
-----
* Foreign keys are enforced; WAL journaling is used for concurrent readers.
* Each thread receives its own connection; writers serialise through SQLite locking.
* The database is NOT encrypted at rest. It may contain confidential metadata and, when
  full-text indexing is explicitly enabled, extracted document text.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from ..util import now_iso

SCHEMA_VERSION = 1

SCHEMA_V1 = r"""
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS registered_folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    path TEXT NOT NULL UNIQUE COLLATE NOCASE,
    recursive INTEGER NOT NULL DEFAULT 1,
    monitoring_enabled INTEGER NOT NULL DEFAULT 1,
    mode TEXT NOT NULL DEFAULT 'audit_only' CHECK (mode IN ('audit_only','auto_organise')),
    destination TEXT,
    excluded_paths TEXT DEFAULT '[]',
    notify INTEGER NOT NULL DEFAULT 1,
    reconcile_minutes INTEGER NOT NULL DEFAULT 30,
    status TEXT NOT NULL DEFAULT 'registered',
    baseline_established INTEGER NOT NULL DEFAULT 0,
    last_available_at TEXT,
    last_reconciled_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    aliases TEXT DEFAULT '[]',
    pan TEXT,
    gstin TEXT,
    tan TEXT,
    notes TEXT,
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS checklist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER REFERENCES clients(id) ON DELETE CASCADE,
    financial_year TEXT,
    category TEXT NOT NULL,
    description TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_folder TEXT NOT NULL,
    options TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    files_scanned INTEGER DEFAULT 0,
    total_size INTEGER DEFAULT 0,
    duplicates INTEGER DEFAULT 0,
    findings INTEGER DEFAULT 0,
    user TEXT
);

CREATE TABLE IF NOT EXISTS duplicate_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256 TEXT NOT NULL UNIQUE,
    file_count INTEGER NOT NULL,
    total_size INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    current_path TEXT NOT NULL COLLATE NOCASE,
    filename TEXT NOT NULL,
    extension TEXT,
    size INTEGER,
    sha256 TEXT,
    fs_created TEXT,
    fs_modified TEXT,
    mtime_ns INTEGER,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    root_folder TEXT,
    relative_path TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    supported INTEGER NOT NULL DEFAULT 1,
    category TEXT DEFAULT 'Unclassified',
    confidence REAL,
    classification_method TEXT,
    extraction_status TEXT,
    password_protected INTEGER NOT NULL DEFAULT 0,
    doc_date TEXT,
    financial_year TEXT,
    assessment_year TEXT,
    client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL,
    client_name TEXT,
    duplicate_group_id INTEGER REFERENCES duplicate_groups(id) ON DELETE SET NULL,
    processing_status TEXT,
    exception_status TEXT DEFAULT 'none',
    review_status TEXT DEFAULT 'not_required',
    review_reason TEXT,
    last_audit_session INTEGER REFERENCES audit_sessions(id) ON DELETE SET NULL,
    organised INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_documents_active_path ON documents(current_path) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS ix_documents_sha ON documents(sha256);
CREATE INDEX IF NOT EXISTS ix_documents_root ON documents(root_folder);
CREATE INDEX IF NOT EXISTS ix_documents_category ON documents(category);
CREATE INDEX IF NOT EXISTS ix_documents_review ON documents(review_status);

CREATE TABLE IF NOT EXISTS document_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    sha256 TEXT,
    size INTEGER,
    fs_modified TEXT,
    path TEXT,
    event TEXT NOT NULL,
    detected_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_versions_doc ON document_versions(document_id);

CREATE TABLE IF NOT EXISTS document_metadata (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    field TEXT NOT NULL,
    value TEXT,
    source TEXT,
    note TEXT,
    extracted_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_metadata_doc ON document_metadata(document_id);

CREATE TABLE IF NOT EXISTS audit_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER REFERENCES audit_sessions(id) ON DELETE CASCADE,
    document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
    path TEXT,
    finding_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'review' CHECK (severity IN ('info','review','exception')),
    details TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    resolution_note TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_findings_session ON audit_findings(session_id);
CREATE INDEX IF NOT EXISTS ix_findings_status ON audit_findings(status);

CREATE TABLE IF NOT EXISTS organisation_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    destination TEXT NOT NULL,
    hierarchy TEXT NOT NULL,
    naming_template TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'copy' CHECK (mode IN ('copy','move')),
    duplicate_policy TEXT NOT NULL DEFAULT 'leave',
    status TEXT NOT NULL DEFAULT 'draft',
    origin TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL,
    approved_at TEXT,
    approved_by TEXT,
    executed_at TEXT,
    summary TEXT
);

CREATE TABLE IF NOT EXISTS organisation_operations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL REFERENCES organisation_plans(id) ON DELETE CASCADE,
    document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
    source_path TEXT NOT NULL,
    proposed_path TEXT,
    final_path TEXT,
    action TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed',
    note TEXT,
    include INTEGER NOT NULL DEFAULT 1,
    user_edited INTEGER NOT NULL DEFAULT 0,
    source_hash TEXT,
    dest_hash TEXT,
    error TEXT,
    executed_at TEXT,
    undone_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_ops_plan ON organisation_operations(plan_id);

CREATE TABLE IF NOT EXISTS monitoring_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id INTEGER REFERENCES registered_folders(id) ON DELETE SET NULL,
    event_type TEXT NOT NULL,
    path TEXT,
    old_path TEXT,
    document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
    sha256 TEXT,
    previous_sha256 TEXT,
    details TEXT,
    is_alert INTEGER NOT NULL DEFAULT 0,
    acknowledged INTEGER NOT NULL DEFAULT 0,
    acknowledged_at TEXT,
    acknowledged_by TEXT,
    detected_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_events_time ON monitoring_events(detected_at);
CREATE INDEX IF NOT EXISTS ix_events_alert ON monitoring_events(is_alert, acknowledged);

CREATE TABLE IF NOT EXISTS exceptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    reference TEXT,
    message TEXT NOT NULL,
    details TEXT,
    severity TEXT NOT NULL DEFAULT 'exception',
    status TEXT NOT NULL DEFAULT 'open',
    resolution_note TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS classification_corrections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
    previous_category TEXT,
    new_category TEXT NOT NULL,
    previous_method TEXT,
    previous_score REAL,
    action TEXT NOT NULL DEFAULT 'corrected',
    user TEXT,
    corrected_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS training_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
    text TEXT NOT NULL,
    label TEXT NOT NULL,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    first_model_version INTEGER
);
CREATE INDEX IF NOT EXISTS ix_samples_label ON training_samples(label);

CREATE TABLE IF NOT EXISTS model_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_label TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('candidate','active','retired','rejected')),
    algorithm TEXT NOT NULL,
    n_samples INTEGER,
    n_train INTEGER,
    n_test INTEGER,
    metrics TEXT,
    comparison TEXT,
    categories TEXT,
    model_file TEXT NOT NULL,
    model_sha256 TEXT,
    created_at TEXT NOT NULL,
    activated_at TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS processing_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
    step TEXT NOT NULL,
    result TEXT,
    details TEXT,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_history_doc ON processing_history(document_id);

CREATE TABLE IF NOT EXISTS backup_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'manual',
    encrypted INTEGER NOT NULL,
    size INTEGER,
    sha256 TEXT,
    activity_marker INTEGER,
    status TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0,
    verified_at TEXT,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    timestamp TEXT NOT NULL,
    event_type TEXT NOT NULL,
    reference TEXT,
    user TEXT,
    previous_value TEXT,
    new_value TEXT,
    result TEXT,
    details TEXT,
    prev_hash TEXT NOT NULL,
    record_hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_activity_time ON activity_log(timestamp);
CREATE TRIGGER IF NOT EXISTS trg_activity_no_update BEFORE UPDATE ON activity_log
BEGIN SELECT RAISE(ABORT, 'activity_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_activity_no_delete BEFORE DELETE ON activity_log
BEGIN SELECT RAISE(ABORT, 'activity_log is append-only'); END;
"""

FTS_SQL = "CREATE VIRTUAL TABLE IF NOT EXISTS doc_fts USING fts5(document_id UNINDEXED, filename, content)"
FTS_FALLBACK_SQL = "CREATE TABLE IF NOT EXISTS doc_fts (document_id TEXT, filename TEXT, content TEXT)"

MIGRATIONS = {1: SCHEMA_V1}


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._all: list[sqlite3.Connection] = []
        self._all_lock = threading.Lock()
        self.fts_available = False
        self.migrate()

    # -- connections -----------------------------------------------------------------
    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(str(self.path), timeout=30, isolation_level=None, check_same_thread=False)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys = ON")
            c.execute("PRAGMA busy_timeout = 30000")
            c.execute("PRAGMA journal_mode = WAL")
            c.execute("PRAGMA synchronous = NORMAL")
            self._local.conn = c
            self._local.depth = 0
            with self._all_lock:
                self._all.append(c)
        return c

    def close_all(self) -> None:
        with self._all_lock:
            for c in self._all:
                try:
                    c.close()
                except Exception:
                    pass
            self._all.clear()
        self._local = threading.local()

    @contextmanager
    def transaction(self):
        c = self.conn()
        depth = getattr(self._local, "depth", 0)
        if depth == 0:
            c.execute("BEGIN IMMEDIATE")
        self._local.depth = depth + 1
        try:
            yield c
        except BaseException:
            self._local.depth = depth
            if depth == 0:
                c.execute("ROLLBACK")
            raise
        else:
            self._local.depth = depth
            if depth == 0:
                c.execute("COMMIT")

    # -- helpers -----------------------------------------------------------------------
    def execute(self, sql: str, params=()) -> sqlite3.Cursor:
        return self.conn().execute(sql, params)

    def query(self, sql: str, params=()) -> list[sqlite3.Row]:
        return self.conn().execute(sql, params).fetchall()

    def one(self, sql: str, params=()):
        return self.conn().execute(sql, params).fetchone()

    def scalar(self, sql: str, params=(), default=None):
        row = self.conn().execute(sql, params).fetchone()
        if row is None or row[0] is None:
            return default
        return row[0]

    # -- schema ------------------------------------------------------------------------
    def schema_version(self) -> int:
        c = self.conn()
        c.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT)")
        return self.scalar("SELECT MAX(version) FROM schema_version", default=0)

    def migrate(self) -> None:
        current = self.schema_version()
        if current > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {current} is newer than this application supports ({SCHEMA_VERSION}).")
        c = self.conn()
        for version in range(current + 1, SCHEMA_VERSION + 1):
            c.executescript("BEGIN;\n" + MIGRATIONS[version] + "\nCOMMIT;")
            c.execute("INSERT INTO schema_version(version, applied_at) VALUES (?, ?)", (version, now_iso()))
        try:
            c.execute(FTS_SQL)
            exists = self.one("SELECT sql FROM sqlite_master WHERE name='doc_fts'")
            self.fts_available = bool(exists and "fts5" in (exists[0] or "").lower())
        except sqlite3.OperationalError:
            c.execute(FTS_FALLBACK_SQL)
            self.fts_available = False

    def integrity_check(self) -> str:
        return self.scalar("PRAGMA integrity_check", default="unknown")
