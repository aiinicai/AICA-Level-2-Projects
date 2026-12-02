import os
import sqlite3

DB_PATH = os.environ.get("FAMILYTASKS_DB", os.path.join(os.path.dirname(__file__), "..", "familytasks.db"))

COMPLETIONS_DDL = """
CREATE TABLE IF NOT EXISTS completions (
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('yes','no','pending')),
    updated_by TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    marked_at TEXT NOT NULL,
    PRIMARY KEY (task_id, day)
);
"""

NOTIF_DDL = """
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('remind','snooze','missed','test','digest')),
    task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
    day TEXT,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    owner TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    read INTEGER NOT NULL DEFAULT 0
);
"""

REMINDER_DDL = NOTIF_DDL + """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reminder_log (
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    day TEXT NOT NULL, kind TEXT NOT NULL,
    PRIMARY KEY (task_id, day, kind)
);
CREATE TABLE IF NOT EXISTS snoozes (
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    day TEXT NOT NULL, until TEXT NOT NULL, fired INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (task_id, day)
);
CREATE TABLE IF NOT EXISTS push_subs (
    endpoint TEXT PRIMARY KEY, p256dh TEXT NOT NULL, auth TEXT NOT NULL,
    member_ids TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
"""

FEEDBACK_DDL = """
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER REFERENCES members(id) ON DELETE SET NULL,
    kind TEXT NOT NULL CHECK (kind IN ('bug','idea','question')),
    text TEXT NOT NULL,
    screen TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','done')),
    created_at TEXT NOT NULL
);
"""

AUTH_DDL = """
CREATE TABLE IF NOT EXISTS pins (
    member_id INTEGER PRIMARY KEY REFERENCES members(id) ON DELETE CASCADE,
    salt TEXT NOT NULL, hash TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    phone TEXT DEFAULT '',
    gender TEXT NOT NULL DEFAULT 'Other',
    age INTEGER,
    role TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    session TEXT NOT NULL CHECK (session IN ('morning','afternoon','evening')),
    time TEXT DEFAULT '',            -- HH:MM optional
    must_do INTEGER NOT NULL DEFAULT 1,
    freq_type TEXT NOT NULL DEFAULT 'daily',
    freq_interval INTEGER DEFAULT 1,
    freq_unit TEXT DEFAULT 'days',
    freq_days TEXT DEFAULT '',
    start_date TEXT NOT NULL,
    end_date TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    remind_before INTEGER              -- minutes before the task; NULL = family default, -1 = no reminder
);
""" + COMPLETIONS_DDL + REMINDER_DDL


def connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")      # wait instead of failing when two phones write at once
    return conn


def init(path: str | None = None) -> None:
    conn = connect(path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")     # readers no longer block writers
        conn.executescript(SCHEMA)
        conn.executescript(FEEDBACK_DDL)
        conn.executescript(AUTH_DDL)
        # Upgrade a database created by the first version (no updated_by / note columns).
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(completions)")]
        if "updated_by" not in cols:
            conn.executescript(
                "ALTER TABLE completions RENAME TO completions_old;"
                + COMPLETIONS_DDL
                + "INSERT INTO completions(task_id,day,status,marked_at) "
                  "SELECT task_id,day,status,marked_at FROM completions_old;"
                  "DROP TABLE completions_old;"
            )
        tcols = [r["name"] for r in conn.execute("PRAGMA table_info(tasks)")]
        if "remind_before" not in tcols:
            conn.execute("ALTER TABLE tasks ADD COLUMN remind_before INTEGER")
        mcols = [r["name"] for r in conn.execute("PRAGMA table_info(members)")]
        for col, ddl in (("gender", "TEXT NOT NULL DEFAULT 'Other'"), ("age", "INTEGER"), ("role", "TEXT NOT NULL DEFAULT ''")):
            if col not in mcols:
                conn.execute(f"ALTER TABLE members ADD COLUMN {col} {ddl}")
        if "phone" not in mcols:
            conn.execute("ALTER TABLE members ADD COLUMN phone TEXT DEFAULT ''")
        # Upgrade: notifications of kind 'digest' (daily "send the lists" reminder) were added in step 6.
        row = conn.execute("SELECT sql FROM sqlite_master WHERE name='notifications'").fetchone()
        if row and "'digest'" not in row["sql"]:
            conn.executescript(
                "ALTER TABLE notifications RENAME TO notifications_old;"
                + NOTIF_DDL
                + "INSERT INTO notifications(id,member_id,kind,task_id,day,title,body,owner,created_at,read) "
                  "SELECT id,member_id,kind,task_id,day,title,body,owner,created_at,read FROM notifications_old;"
                  "DROP TABLE notifications_old;"
            )
        conn.commit()
    finally:
        conn.close()
