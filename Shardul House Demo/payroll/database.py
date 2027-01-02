"""One SQLite file holds everything. All reading and writing is done here."""
import json
import os
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS firms(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS employees(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, designation TEXT DEFAULT '',
  joined TEXT, left_on TEXT, leave_on INTEGER DEFAULT 1, hours_on INTEGER DEFAULT 1,
  bonus_on INTEGER DEFAULT 1, opening_leave TEXT DEFAULT '0',
  details TEXT DEFAULT '{}', secret TEXT DEFAULT '', photo BLOB);
CREATE TABLE IF NOT EXISTS rates(
  employee INTEGER, year INTEGER, month INTEGER, firm INTEGER, amount TEXT,
  PRIMARY KEY(employee, year, month, firm));
CREATE TABLE IF NOT EXISTS timings(            -- employee 0 = the whole office
  employee INTEGER, from_date TEXT, start INTEGER, finish INTEGER,
  PRIMARY KEY(employee, from_date));
CREATE TABLE IF NOT EXISTS holidays(day TEXT PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS early_close(day TEXT PRIMARY KEY, finish INTEGER);
CREATE TABLE IF NOT EXISTS leave_types(name TEXT PRIMARY KEY, discretionary INTEGER);
CREATE TABLE IF NOT EXISTS attendance(
  employee INTEGER, day TEXT, time_in INTEGER, time_out INTEGER,
  leave_days TEXT DEFAULT '0', leave_type TEXT DEFAULT '',
  discretionary INTEGER DEFAULT 0, note TEXT DEFAULT '', PRIMARY KEY(employee, day));
CREATE TABLE IF NOT EXISTS decisions(          -- leave decisions for a month
  employee INTEGER, year INTEGER, month INTEGER, adjustment TEXT DEFAULT '0',
  adjustment_reason TEXT DEFAULT '', deduct TEXT, deduct_reason TEXT DEFAULT '',
  carry_negative INTEGER DEFAULT 1, PRIMARY KEY(employee, year, month));
CREATE TABLE IF NOT EXISTS amounts(            -- incentive, arrears, lic, other
  employee INTEGER, year INTEGER, month INTEGER, kind TEXT, firm INTEGER,
  amount INTEGER, PRIMARY KEY(employee, year, month, kind, firm));
CREATE TABLE IF NOT EXISTS counter(            -- shortfall leave: where the counter restarts
  employee INTEGER, year INTEGER, month INTEGER, action TEXT, closing INTEGER,
  reason TEXT DEFAULT '', PRIMARY KEY(employee, year, month));
CREATE TABLE IF NOT EXISTS locked(
  year INTEGER, month INTEGER, locked_on TEXT, PRIMARY KEY(year, month));
CREATE TABLE IF NOT EXISTS results(            -- frozen when a month is locked
  employee INTEGER, year INTEGER, month INTEGER, data TEXT,
  PRIMARY KEY(employee, year, month));
CREATE TABLE IF NOT EXISTS history(at TEXT, action TEXT, detail TEXT);
"""


def data_folder():
    if os.environ.get("PAYROLL_DATA"):
        folder = Path(os.environ["PAYROLL_DATA"])
    elif sys.platform == "win32":
        folder = Path(os.environ["LOCALAPPDATA"]) / "Payroll Simplified Demo"
    else:
        folder = Path.home() / ".payroll_simplified_demo"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.con = sqlite3.connect(str(path))
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        self.con.commit()

    def rows(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def one(self, sql, *args):
        return self.con.execute(sql, args).fetchone()

    def run(self, sql, *args):
        """One change, saved at once. Use 'with db.con:' for several together."""
        with self.con:
            return self.con.execute(sql, args)

    def get(self, key, default=None):
        row = self.one("SELECT value FROM meta WHERE key=?", key)
        return json.loads(row["value"]) if row else default

    def put(self, key, value):
        self.run("INSERT OR REPLACE INTO meta VALUES(?,?)", key, json.dumps(value))

    def log(self, action, detail=""):
        self.run("INSERT INTO history VALUES(?,?,?)",
                 datetime.now().isoformat(timespec="seconds"), action, detail)

    def first_setup(self, firms=()):
        with self.con:
            for name in firms:
                self.con.execute("INSERT OR IGNORE INTO firms(name) VALUES(?)", (name,))
            self.con.execute("INSERT OR IGNORE INTO timings VALUES(0,'2000-01-01',630,1110)")
            for name, paid in (("Leave", 0), ("Sick leave", 0),
                               ("Exam leave", 1), ("Monsoon leave", 1)):
                self.con.execute("INSERT OR IGNORE INTO leave_types VALUES(?,?)", (name, paid))

    def firms(self):
        return {r["id"]: r["name"] for r in self.rows("SELECT * FROM firms ORDER BY id")}

    def employees(self):
        return self.rows("SELECT * FROM employees ORDER BY id")

    def employee(self, emp):
        return self.one("SELECT * FROM employees WHERE id=?", emp)

    def rates(self, emp):
        found = {}
        for r in self.rows("SELECT * FROM rates WHERE employee=? ORDER BY year,month,firm", emp):
            found.setdefault((r["year"], r["month"]), {})[r["firm"]] = r["amount"]
        return found

    def is_locked(self, year, month):
        return self.one("SELECT 1 FROM locked WHERE year=? AND month=?", year, month) is not None

    def backup(self, folder, label):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
        target = folder / f"Payroll backup {label} {stamp}.db"
        copy = sqlite3.connect(str(target))
        with copy:
            self.con.backup(copy)
        copy.close()
        return target

    def restore(self, source):
        """Checks the chosen file first, then replaces all present data with it."""
        other = sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            if not other.execute("SELECT 1 FROM meta WHERE key='security'").fetchone():
                raise ValueError("This is not a Payroll Simplified backup.")
            other.backup(self.con)
        except sqlite3.DatabaseError:
            raise ValueError("This is not a Payroll Simplified backup.")
        finally:
            other.close()

    def close(self):
        self.con.close()


def to_date(text):
    return date.fromisoformat(text) if text else None
