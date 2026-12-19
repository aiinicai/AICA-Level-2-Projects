"""SQLite schema and connection helpers.

All money is stored as INTEGER paise to avoid floating-point rounding.
Dates are ISO strings (YYYY-MM-DD).
"""
import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS settings (            -- key/value: password hash, claimant, backup folder
    key TEXT PRIMARY KEY, value TEXT
);

CREATE TABLE IF NOT EXISTS bank_accounts (
    id INTEGER PRIMARY KEY, bank TEXT NOT NULL, branch TEXT, holder TEXT NOT NULL,
    account_no TEXT NOT NULL, ifsc TEXT, acct_type TEXT, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY, issuer TEXT NOT NULL,
    last4 TEXT NOT NULL CHECK (length(last4) = 4),
    statement_day INTEGER NOT NULL CHECK (statement_day BETWEEN 1 AND 31),
    pay_bank_account_id INTEGER REFERENCES bank_accounts(id), active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS upi_ids (
    id INTEGER PRIMARY KEY, vpa TEXT NOT NULL UNIQUE,
    bank_account_id INTEGER NOT NULL REFERENCES bank_accounts(id), active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS fastags (
    id INTEGER PRIMARY KEY, issuer TEXT NOT NULL, vehicle_no TEXT NOT NULL, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS firm (
    id INTEGER PRIMARY KEY CHECK (id = 1), name TEXT, gstin TEXT, approver TEXT
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, gstin TEXT, location TEXT, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
    scope TEXT NOT NULL CHECK (scope IN ('Firm','Personal','Both')),
    gst_treatment TEXT NOT NULL DEFAULT 'normal'
        CHECK (gst_treatment IN ('normal','blocked_17_5','non_gst')),
    block_note TEXT,                 -- e.g. 'S.17(5)(b)(i) food and beverages'
    line_limit INTEGER,              -- paise; lines above this go to the exceptions list
    is_fuel INTEGER DEFAULT 0, is_toll INTEGER DEFAULT 0, active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS attachments (        -- files stored unchanged, named by SHA-256
    id INTEGER PRIMARY KEY, sha256 TEXT NOT NULL UNIQUE, stored_path TEXT NOT NULL,
    original_name TEXT, mime TEXT, kind TEXT NOT NULL CHECK (kind IN ('receipt','upi_screenshot','statement')),
    size INTEGER, doc_date TEXT, uploaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY, source_type TEXT NOT NULL CHECK (source_type IN ('bank','card','fastag')),
    source_id INTEGER NOT NULL, attachment_id INTEGER REFERENCES attachments(id),
    original_name TEXT, period_from TEXT, period_to TEXT,
    rows_read INTEGER, rows_added INTEGER, rows_skipped INTEGER, imported_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY,
    source_type TEXT NOT NULL CHECK (source_type IN ('bank','card','fastag')),
    source_id INTEGER NOT NULL, import_id INTEGER REFERENCES imports(id),
    txn_date TEXT NOT NULL, narration TEXT, reference TEXT, upi_ref TEXT, payee TEXT,
    amount INTEGER NOT NULL CHECK (amount >= 0),
    direction TEXT NOT NULL CHECK (direction IN ('debit','credit')),
    kind TEXT NOT NULL DEFAULT 'expense' CHECK (kind IN ('expense','transfer','income','refund')),
    dedupe_key TEXT NOT NULL UNIQUE,
    review_status TEXT NOT NULL DEFAULT 'pending' CHECK (review_status IN ('pending','reviewed')),
    firm_personal TEXT CHECK (firm_personal IN ('Firm','Personal')),
    category_id INTEGER REFERENCES categories(id),
    client_id INTEGER REFERENCES clients(id),
    rechargeable INTEGER DEFAULT 0,             -- to be billed to the client
    purpose TEXT,
    gst_amount INTEGER DEFAULT 0, invoice_gstin TEXT, invoice_no TEXT,
    pure_agent TEXT CHECK (pure_agent IN ('yes','no')),   -- Rule 33 decision, NULL = undecided
    late_decision TEXT CHECK (late_decision IN ('not_claimed','personal')),  -- locked-month arrivals
    late_note TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_txn_date ON transactions(txn_date);
CREATE INDEX IF NOT EXISTS ix_txn_upi ON transactions(upi_ref);

CREATE TABLE IF NOT EXISTS txn_attachments (
    txn_id INTEGER NOT NULL REFERENCES transactions(id),
    attachment_id INTEGER NOT NULL REFERENCES attachments(id),
    PRIMARY KEY (txn_id, attachment_id)
);

CREATE TABLE IF NOT EXISTS upi_captures (       -- data read (OCR or typed) from a UPI screenshot
    id INTEGER PRIMARY KEY, attachment_id INTEGER NOT NULL UNIQUE REFERENCES attachments(id),
    upi_ref TEXT, amount INTEGER, txn_date TEXT, payee TEXT, ocr_text TEXT, ocr_note TEXT,
    matched_txn_id INTEGER REFERENCES transactions(id), created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS month_locks (
    ym TEXT PRIMARY KEY, locked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY, claim_no TEXT NOT NULL UNIQUE, ym TEXT NOT NULL,
    parent_claim_id INTEGER REFERENCES claims(id), addendum_no INTEGER DEFAULT 0,
    total INTEGER NOT NULL, firm_cost INTEGER NOT NULL, client_recharge INTEGER NOT NULL,
    advance INTEGER NOT NULL DEFAULT 0, net INTEGER NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claim_lines (
    claim_id INTEGER NOT NULL REFERENCES claims(id),
    txn_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id),   -- UNIQUE: a line is claimed once only
    serial_no INTEGER NOT NULL,
    PRIMARY KEY (claim_id, serial_no)
);

CREATE TABLE IF NOT EXISTS report_log (
    id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, report_type TEXT NOT NULL,
    ym TEXT, claim_no TEXT, total INTEGER, file_path TEXT NOT NULL, note TEXT
);
"""

DEFAULT_CATEGORIES = [
    # name, scope, gst_treatment, block_note, is_fuel, is_toll
    ("Travel - Local Conveyance", "Firm", "normal", None, 0, 0),
    ("Travel - Air/Rail", "Firm", "normal", None, 0, 0),
    ("Rent-a-cab / Taxi", "Firm", "blocked_17_5", "S.17(5)(b)(i) rent-a-cab", 0, 0),
    ("Food and Beverages", "Both", "blocked_17_5", "S.17(5)(b)(i) food and beverages", 0, 0),
    ("Hotel / Lodging", "Firm", "normal", None, 0, 0),
    ("Fuel", "Both", "non_gst", "Petrol/diesel outside GST (Art. 279A; levy not yet notified)", 1, 0),
    ("Toll", "Both", "non_gst", "Toll exempt: Notfn 12/2017-CT(R)", 0, 1),
    ("Stationery and Printing", "Firm", "normal", None, 0, 0),
    ("Courier and Postage", "Firm", "normal", None, 0, 0),
    ("Mobile and Internet", "Both", "normal", None, 0, 0),
    ("Government Fees", "Firm", "non_gst", "Statutory fees", 0, 0),
    ("Groceries", "Personal", "normal", None, 0, 0),
    ("Medical", "Personal", "normal", None, 0, 0),
    ("Utilities", "Personal", "normal", None, 0, 0),
    ("Shopping", "Personal", "normal", None, 0, 0),
]


def connect(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(db_path, detect_types=0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = connect(db_path)
    con.executescript(SCHEMA)
    _migrate(con)
    con.execute("INSERT OR IGNORE INTO firm (id) VALUES (1)")
    if con.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
        con.executemany(
            "INSERT INTO categories (name, scope, gst_treatment, block_note, is_fuel, is_toll) VALUES (?,?,?,?,?,?)",
            DEFAULT_CATEGORIES)
    con.commit()
    return con


def _migrate(con):
    """Add columns introduced after a database was first created."""
    cols = {r["name"] for r in con.execute("PRAGMA table_info(upi_captures)")}
    if "ocr_note" not in cols:
        con.execute("ALTER TABLE upi_captures ADD COLUMN ocr_note TEXT")


def get_setting(con, key, default=None):
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(con, key, value):
    con.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    con.commit()
