"""SQLite database connection manager and schema initializer."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config import DB_PATH, ensure_runtime_dirs, get_schema_path


class DatabaseManager:
    """Manages pooled SQLite connections, PRAGMA settings, and schema migrations."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        ensure_runtime_dirs()
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._pragmas_initialized = False
        self.initialize_schema()

    def connect(self) -> sqlite3.Connection:
        """Return this thread's configured SQLite connection (reused for speed)."""
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.execute("SELECT 1")
                return conn
            except sqlite3.Error:
                self._local.conn = None

        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 15000;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA cache_size = -16000;")
        if not self._pragmas_initialized:
            conn.execute("PRAGMA journal_mode = WAL;")
            self._pragmas_initialized = True
        self._local.conn = conn
        if not hasattr(self._local, "tx_depth"):
            self._local.tx_depth = 0
        return conn

    def close(self) -> None:
        """Close the current thread's cached SQLite connection, if open."""
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            finally:
                self._local.conn = None
                self._local.tx_depth = 0

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Context manager supporting nested atomic read/write transactions on one connection."""
        conn = self.connect()
        depth = int(getattr(self._local, "tx_depth", 0))
        self._local.tx_depth = depth + 1
        try:
            yield conn
            if depth == 0:
                conn.commit()
        except Exception:
            if depth == 0:
                conn.rollback()
            raise
        finally:
            self._local.tx_depth = depth

    def initialize_schema(self) -> None:
        """Execute DDL statements from schema.sql and run lightweight column migrations."""
        schema_file = get_schema_path()
        ddl = schema_file.read_text(encoding="utf-8")
        with self.transaction() as conn:
            conn.executescript(ddl)
            self._apply_migrations(conn)

    def _apply_migrations(self, conn: sqlite3.Connection) -> None:
        """Safely add newer columns to pre-existing SQLite databases."""
        client_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(clients)").fetchall()
        }
        if "tally_last_synced_at" not in client_cols:
            conn.execute(
                "ALTER TABLE clients ADD COLUMN tally_last_synced_at TEXT NOT NULL DEFAULT ''"
            )
        if "gross_turnover" not in client_cols:
            conn.execute(
                "ALTER TABLE clients ADD COLUMN gross_turnover REAL NOT NULL DEFAULT 0.0"
            )

        inv_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(invoices)").fetchall()
        }
        if "format_name" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN format_name TEXT NOT NULL DEFAULT ''"
            )
        if "is_duplicate" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN is_duplicate INTEGER NOT NULL DEFAULT 0"
            )
        if "duplicate_reason" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN duplicate_reason TEXT NOT NULL DEFAULT ''"
            )
        if "duplicate_of_id" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN duplicate_of_id INTEGER"
            )
        if "duplicate_decision" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN duplicate_decision TEXT NOT NULL DEFAULT 'NONE'"
            )
        if "source_path" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN source_path TEXT NOT NULL DEFAULT ''"
            )
        if "page_number" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN page_number INTEGER NOT NULL DEFAULT 0"
            )
        if "raw_text" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN raw_text TEXT NOT NULL DEFAULT ''"
            )
        if "cgst_rate" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN cgst_rate REAL NOT NULL DEFAULT 0.0"
            )
        if "sgst_rate" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN sgst_rate REAL NOT NULL DEFAULT 0.0"
            )
        if "igst_rate" not in inv_cols:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN igst_rate REAL NOT NULL DEFAULT 0.0"
            )
