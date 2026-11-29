"""SQLite storage layer for Your Presence."""
import os
import secrets
import sqlite3
import sys

FROZEN = getattr(sys, "frozen", False)  # running as the packaged YourPresence.exe


def _writable(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write-test")
        with open(probe, "w") as fh:
            fh.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


if FROZEN:
    # Pages/styles are unpacked to a temp folder; data lives next to the exe (or in AppData if that is read-only).
    BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    DATA_DIR = os.path.join(os.path.dirname(sys.executable), "YourPresence_data")
    if not _writable(DATA_DIR):
        DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "YourPresence")
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = os.path.join(BASE_DIR, "instance")
DB_PATH = os.environ.get("YP_DB", os.path.join(DATA_DIR, "your_presence.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_code      TEXT UNIQUE NOT NULL,
    name          TEXT NOT NULL,
    email         TEXT,
    phone         TEXT UNIQUE,
    department    TEXT,
    designation   TEXT,
    role          TEXT NOT NULL DEFAULT 'employee',   -- 'employee' | 'admin'
    active        INTEGER NOT NULL DEFAULT 1,
    password_hash TEXT NOT NULL,
    joined_on     TEXT
);

CREATE TABLE IF NOT EXISTS attendance (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id     INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    day        TEXT NOT NULL,                -- ISO date YYYY-MM-DD
    type       TEXT NOT NULL,                -- WFO | WFH | SL | LV | HOL
    note       TEXT,
    marked_at  TEXT NOT NULL,                -- ISO datetime
    marked_by  TEXT NOT NULL DEFAULT 'self', -- 'self' | 'admin'
    UNIQUE(emp_id, day)
);

CREATE INDEX IF NOT EXISTS ix_att_day ON attendance(day);
CREATE INDEX IF NOT EXISTS ix_att_emp_day ON attendance(emp_id, day);
"""


def connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)


def get_secret_key():
    """Persist a random secret key so sessions survive restarts."""
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "secret.key")
    if not os.path.exists(path):
        with open(path, "w") as fh:
            fh.write(secrets.token_hex(32))
    with open(path) as fh:
        return fh.read().strip()
