"""SQLite storage. The database file is created automatically."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.environ.get("NDA_DATA_DIR") or
                (Path(os.environ["LOCALAPPDATA"]) / "NDAPracticeSuite" if os.environ.get("LOCALAPPDATA")
                 else Path.home() / ".nda_practice_suite"))
DB_PATH = DATA_DIR / "practice.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL,
  password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','staff')));
CREATE TABLE IF NOT EXISTS clients(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, entity_type TEXT, pan TEXT, gstin TEXT,
  contact_person TEXT, phone TEXT, email TEXT, city TEXT, services TEXT, assigned_to TEXT,
  status TEXT NOT NULL DEFAULT 'Active', notes TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  title TEXT NOT NULL, category TEXT, assigned_to TEXT, assigned_by TEXT, due_date TEXT, priority TEXT DEFAULT 'Medium',
  status TEXT NOT NULL DEFAULT 'Pending', notes TEXT, source TEXT DEFAULT 'Manual',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP, completed_at TEXT);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, as_on TEXT NOT NULL, year_end TEXT NOT NULL, result TEXT NOT NULL,
  run_by TEXT, created_at TEXT DEFAULT (datetime('now','localtime')));
CREATE TABLE IF NOT EXISTS client_services(
  client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, code TEXT NOT NULL, fee REAL NOT NULL DEFAULT 0,
  PRIMARY KEY(client_id, code));
CREATE TABLE IF NOT EXISTS filings(
  id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, code TEXT NOT NULL, period TEXT NOT NULL,
  base_due TEXT NOT NULL, due TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Not started', assigned_to TEXT, prepared_by TEXT,
  reviewed_by TEXT, ack_no TEXT, filed_on TEXT, remark TEXT, invoice_id INTEGER, UNIQUE(client_id, code, period));
CREATE TABLE IF NOT EXISTS extensions(
  code TEXT NOT NULL, period TEXT NOT NULL, base_due TEXT NOT NULL, due TEXT NOT NULL, notification TEXT NOT NULL, added_by TEXT,
  PRIMARY KEY(code, period, base_due));
CREATE TABLE IF NOT EXISTS invoices(
  id INTEGER PRIMARY KEY, no TEXT UNIQUE, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, date TEXT NOT NULL,
  pos TEXT, lines TEXT NOT NULL, taxable REAL, cgst REAL, sgst REAL, igst REAL, total REAL,
  status TEXT NOT NULL DEFAULT 'Draft', cancel_reason TEXT);
CREATE TABLE IF NOT EXISTS receipts(
  id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE, date TEXT NOT NULL,
  amount REAL NOT NULL, tds REAL NOT NULL DEFAULT 0, mode TEXT, ref TEXT, added_by TEXT);
CREATE TABLE IF NOT EXISTS leads(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, contact_person TEXT, phone TEXT, email TEXT, services TEXT, est_fee REAL, source TEXT,
  stage TEXT NOT NULL DEFAULT 'New', follow_up TEXT, owner TEXT, notes TEXT, client_id INTEGER);
CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, item TEXT NOT NULL, purpose TEXT,
  needed_by TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending', received_on TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS notices(
  id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, law TEXT, section TEXT, ref_no TEXT,
  notice_date TEXT, reply_by TEXT, hearing_on TEXT, demand REAL, assigned_to TEXT, status TEXT NOT NULL DEFAULT 'Open', notes TEXT);
CREATE TABLE IF NOT EXISTS udin(
  id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, document TEXT, signed_by TEXT,
  signed_on TEXT, udin TEXT, generated_on TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS dsc(
  id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, holder TEXT, valid_to TEXT,
  custody TEXT, location TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS timesheets(
  id INTEGER PRIMARY KEY, user_id INTEGER, person TEXT, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  date TEXT NOT NULL, hours REAL NOT NULL, work TEXT, billable TEXT NOT NULL DEFAULT 'Yes');
CREATE TABLE IF NOT EXISTS activity(
  id INTEGER PRIMARY KEY, at TEXT DEFAULT (datetime('now','localtime')), person TEXT, action TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

ADDED = [("tasks", "assigned_by", "TEXT"), ("clients", "tax_audit", "TEXT DEFAULT 'No'"), ("users", "cost_rate", "REAL NOT NULL DEFAULT 0")]


@contextmanager
def connect():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        con.executescript(SCHEMA)
        for table, column, kind in ADDED:  # databases made by an earlier version get the newer columns
            if column not in [r[1] for r in con.execute(f"PRAGMA table_info({table})")]:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")


def query(sql, args=()):
    with connect() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def one(sql, args=()):
    rows = query(sql, args)
    return rows[0] if rows else None


def execute(sql, args=()):
    with connect() as con:
        return con.execute(sql, args).lastrowid
