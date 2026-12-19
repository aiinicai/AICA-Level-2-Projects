"""Local SQLite store (Python built-in, no server, no internet).
Keeps every company, financial year, input sheet, approved mapping, template, numbered version, issued file and the
tamper-evident audit trail. Every multi-step save runs in one transaction: it is saved completely or not at all."""
import hashlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from .loader import empty_pack, normalise_sheet
from .utils import current_user

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, created TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS years (id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL, fy_end TEXT NOT NULL, status TEXT DEFAULT 'Draft',
    created TEXT, updated TEXT, UNIQUE(company_id, fy_end));
CREATE TABLE IF NOT EXISTS sheets (year_id INTEGER, sheet TEXT, data TEXT, updated TEXT, PRIMARY KEY(year_id, sheet));
CREATE TABLE IF NOT EXISTS mapping_master (company_id INTEGER, gl_code TEXT, gl_name TEXT, line_code TEXT, sub_head TEXT, detail TEXT,
    updated TEXT, PRIMARY KEY(company_id, gl_code));
CREATE TABLE IF NOT EXISTS templates (kind TEXT, name TEXT, data TEXT, updated TEXT, PRIMARY KEY(kind, name));
CREATE TABLE IF NOT EXISTS versions (id INTEGER PRIMARY KEY, year_id INTEGER, label TEXT, created TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, year_id INTEGER, ts TEXT, sheet TEXT, action TEXT, details TEXT);
CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY, version_id INTEGER, year_id INTEGER, name TEXT, kind TEXT, sha256 TEXT,
    size INTEGER, created TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS review_notes (id INTEGER PRIMARY KEY, year_id INTEGER, target TEXT, text TEXT, status TEXT DEFAULT 'Open',
    raised_by TEXT, raised TEXT, reply TEXT, cleared_by TEXT, cleared TEXT);
"""
# columns added after the first release - added to older databases automatically (nothing is lost)
UPGRADES = {
    "mapping_master": {"map_id": "TEXT DEFAULT ''", "erp_group": "TEXT DEFAULT ''", "cf_class": "TEXT DEFAULT ''", "tax_class": "TEXT DEFAULT ''",
                       "status": "TEXT DEFAULT 'Approved'", "changed_by": "TEXT DEFAULT ''", "approved_by": "TEXT DEFAULT ''",
                       "approved_on": "TEXT DEFAULT ''"},
    "companies": {"deleted": "TEXT DEFAULT ''"},
    "years": {"deleted": "TEXT DEFAULT ''", "locked": "INTEGER DEFAULT 0", "lock_reason": "TEXT DEFAULT ''"},
    "versions": {"major": "INTEGER DEFAULT 0", "minor": "INTEGER DEFAULT 0", "event": "TEXT DEFAULT 'Manual'", "status": "TEXT DEFAULT ''",
                 "user": "TEXT DEFAULT ''", "stamp": "TEXT DEFAULT ''"},
    "audit": {"company_id": "INTEGER", "user": "TEXT DEFAULT ''", "before": "TEXT DEFAULT ''", "after": "TEXT DEFAULT ''",
              "hash": "TEXT DEFAULT ''"},
}
BACKUP_MAGIC = b"FSSTUDIO-BACKUP-1\n"
ENC_MAGIC = b"FSSTUDIO-ENC-1\n"


class YearLocked(Exception):
    """Raised when something tries to change a year that is marked Final (locked)."""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def df_to_json(df):
    clean = df.astype(object).where(pd.notna(df), None)
    return json.dumps({"columns": list(df.columns), "data": clean.values.tolist()}, default=str)


def df_from_json(s):
    d = json.loads(s)
    return pd.DataFrame(d["data"], columns=d["columns"])


def vlabel(major, minor):
    return f"v{int(major or 0)}.{int(minor or 0)}"


def _chain(prev, *parts):
    return hashlib.sha256((prev + "\x1f" + "\x1f".join(str(p or "") for p in parts)).encode("utf-8")).hexdigest()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.problem = ""
        if self.path.exists():
            self.problem = self.integrity()
        if not self.problem:
            with self._c() as c:
                c.executescript(SCHEMA)
                for table, cols in UPGRADES.items():
                    have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
                    for col, typ in cols.items():
                        if col not in have:
                            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
                self._number_old_versions(c)

    @contextmanager
    def _c(self):
        """Open, commit (or roll back on error) and always close - prevents file locks on Windows."""
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def integrity(self):
        """'' when the database file is healthy, otherwise a short description of the problem."""
        try:
            con = sqlite3.connect(self.path, timeout=15)
            try:
                r = con.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                con.close()
            return "" if r == "ok" else f"Database check failed: {r}"
        except sqlite3.DatabaseError as e:
            return f"The data file cannot be read ({e})"

    # ---------- companies & years (deleted items go to a recycle bin first) ----------
    def companies(self, deleted=False):
        cond = "c.deleted != ''" if deleted else "c.deleted = ''"
        with self._c() as c:
            rows = c.execute(f"""SELECT c.id, c.name, c.created, c.deleted, COUNT(y.id) AS years, MAX(y.updated) AS updated,
                                GROUP_CONCAT(y.fy_end, ', ') AS fy_list FROM companies c LEFT JOIN years y ON y.company_id = c.id AND y.deleted = ''
                                WHERE {cond} GROUP BY c.id ORDER BY c.name""").fetchall()
        return [dict(r) for r in rows]

    def create_company(self, name):
        with self._c() as c:
            cur = c.execute("INSERT INTO companies(name, created, deleted) VALUES(?, ?, '')", (name.strip(), now()))
            return cur.lastrowid

    def company_name(self, cid):
        with self._c() as c:
            r = c.execute("SELECT name FROM companies WHERE id=?", (cid,)).fetchone()
        return r["name"] if r else ""

    def all_names(self):
        with self._c() as c:
            return {r["name"] for r in c.execute("SELECT name FROM companies")}

    def rename_company(self, cid, name):
        with self._c() as c:
            c.execute("UPDATE companies SET name=? WHERE id=?", (name.strip(), cid))

    def delete_company(self, cid):
        """Move to the recycle bin (restorable)."""
        with self._c() as c:
            c.execute("UPDATE companies SET deleted=? WHERE id=?", (now(), cid))

    def restore_company(self, cid):
        with self._c() as c:
            c.execute("UPDATE companies SET deleted='' WHERE id=?", (cid,))

    def purge_company(self, cid):
        """Delete for good (only from the recycle bin)."""
        with self._c() as c:
            yids = [r["id"] for r in c.execute("SELECT id FROM years WHERE company_id=?", (cid,))]
            for y in yids:
                for t in ("sheets", "versions", "audit", "files", "review_notes"):
                    c.execute(f"DELETE FROM {t} WHERE year_id=?", (y,))
            c.execute("DELETE FROM years WHERE company_id=?", (cid,))
            c.execute("DELETE FROM mapping_master WHERE company_id=?", (cid,))
            c.execute("DELETE FROM companies WHERE id=?", (cid,))

    def years(self, cid, deleted=False):
        cond = "deleted != ''" if deleted else "deleted = ''"
        with self._c() as c:
            return [dict(r) for r in c.execute(f"SELECT * FROM years WHERE company_id=? AND {cond} ORDER BY fy_end DESC", (cid,))]

    def year(self, yid):
        with self._c() as c:
            r = c.execute("SELECT * FROM years WHERE id=?", (yid,)).fetchone()
        return dict(r) if r else {}

    def create_year(self, cid, fy_end, pack):
        with self._c() as c:
            cur = c.execute("INSERT INTO years(company_id, fy_end, created, updated, deleted) VALUES(?,?,?,?, '')", (cid, fy_end, now(), now()))
            yid = cur.lastrowid
        self.save_pack(yid, pack, force=True)
        return yid

    def set_status(self, yid, status):
        with self._c() as c:
            c.execute("UPDATE years SET status=?, updated=? WHERE id=?", (status, now(), yid))

    def set_lock(self, yid, locked, reason=""):
        with self._c() as c:
            c.execute("UPDATE years SET locked=?, lock_reason=?, updated=? WHERE id=?", (1 if locked else 0, reason, now(), yid))

    def is_locked(self, yid):
        return bool(self.year(yid).get("locked"))

    def delete_year(self, yid):
        with self._c() as c:
            c.execute("UPDATE years SET deleted=? WHERE id=?", (now(), yid))

    def restore_year(self, yid):
        with self._c() as c:
            c.execute("UPDATE years SET deleted='' WHERE id=?", (yid,))

    def purge_year(self, yid):
        with self._c() as c:
            for t in ("sheets", "versions", "audit", "files", "review_notes"):
                c.execute(f"DELETE FROM {t} WHERE year_id=?", (yid,))
            c.execute("DELETE FROM years WHERE id=?", (yid,))

    def recycle_bin(self):
        """Deleted companies and deleted years (of companies that are not deleted)."""
        with self._c() as c:
            comp = [dict(r) for r in c.execute("SELECT id, name, deleted FROM companies WHERE deleted != '' ORDER BY deleted DESC")]
            yrs = [dict(r) for r in c.execute("""SELECT y.id, y.fy_end, y.deleted, c.name FROM years y JOIN companies c ON c.id = y.company_id
                                                 WHERE y.deleted != '' AND c.deleted = '' ORDER BY y.deleted DESC""")]
        return comp, yrs

    def purge_older_than(self, days):
        cut = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        comp, yrs = self.recycle_bin()
        for c in comp:
            if c["deleted"] < cut:
                self.purge_company(c["id"])
        for y in yrs:
            if y["deleted"] < cut:
                self.purge_year(y["id"])

    # ---------- input sheets ----------
    def _guard(self, c, yid, force):
        if not force:
            r = c.execute("SELECT locked FROM years WHERE id=?", (yid,)).fetchone()
            if r and r["locked"]:
                raise YearLocked("This year is Final and locked - unlock it in Years & versions to make changes.")

    def save_sheet(self, yid, sheet, df, force=False):
        self.save_sheets(yid, {sheet: df}, force)

    def save_sheets(self, yid, sheets, force=False):
        """Several sheets in one transaction."""
        with self._c() as c:
            self._guard(c, yid, force)
            ts = now()
            for k, v in sheets.items():
                if k != "Audit_Trail":
                    c.execute("INSERT OR REPLACE INTO sheets VALUES(?,?,?,?)", (yid, k, df_to_json(v), ts))
            c.execute("UPDATE years SET updated=? WHERE id=?", (ts, yid))

    def save_pack(self, yid, pack, force=False):
        self.save_sheets(yid, pack, force)

    def load_pack(self, yid, cfg):
        pack = empty_pack(cfg, with_defaults=False)
        with self._c() as c:
            for r in c.execute("SELECT sheet, data FROM sheets WHERE year_id=?", (yid,)):
                if r["sheet"] in cfg["schema"]["sheets"]:
                    pack[r["sheet"]] = normalise_sheet(df_from_json(r["data"]), r["sheet"], cfg)
        return pack

    # ---------- approved mapping memory (per company) ----------
    def mapping_master(self, cid):
        with self._c() as c:
            rows = c.execute("SELECT gl_code, gl_name, map_id, line_code, sub_head, detail, updated FROM mapping_master WHERE company_id=? AND COALESCE(line_code, '')<>''", (cid,)).fetchall()
        return pd.DataFrame([dict(r) for r in rows], columns=["gl_code", "gl_name", "map_id", "line_code", "sub_head", "detail", "updated"]).rename(
            columns={"gl_code": "GL Code", "gl_name": "GL Name", "map_id": "Map ID", "line_code": "Line Code", "sub_head": "Sub-head", "detail": "Detail",
                     "updated": "Updated"})

    def save_mapping_master(self, cid, df, status=None, user=""):
        """Upsert GL -> map rows. Keeps the chart-of-accounts columns (group, cash flow, tax class, approval) of existing GLs.
        status: None keeps an existing GL's status (new GLs: 'Approved'); 'Pending' marks changed GLs for a checker."""
        ts = now()
        with self._c() as c:
            for _, r in df.iterrows():
                if not str(r.get("Line Code", "")).strip():
                    continue
                code = str(r["GL Code"])
                old = c.execute("SELECT map_id, status FROM mapping_master WHERE company_id=? AND gl_code=?", (cid, code)).fetchone()
                st = status if status and (old is None or str(old["map_id"]) != str(r.get("Map ID", ""))) else (old["status"] if old else "Approved")
                c.execute("INSERT INTO mapping_master(company_id, gl_code, gl_name, line_code, sub_head, detail, updated, map_id, status, changed_by) "
                          "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(company_id, gl_code) DO UPDATE SET gl_name=excluded.gl_name, "
                          "line_code=excluded.line_code, sub_head=excluded.sub_head, detail=excluded.detail, updated=excluded.updated, "
                          "map_id=excluded.map_id, status=excluded.status, changed_by=excluded.changed_by",
                          (cid, code, str(r.get("GL Name", "")), r["Line Code"], r.get("Sub-head", ""), r.get("Detail", ""), ts,
                           str(r.get("Map ID", "")), st, user))

    COA_COLS = {"gl_code": "GL Code", "gl_name": "GL Name", "erp_group": "ERP Group", "map_id": "Map ID", "line_code": "Line Code",
                "sub_head": "Sub-head", "detail": "Detail", "cf_class": "CF Class", "tax_class": "Tax Class", "status": "Status",
                "changed_by": "Changed by", "approved_by": "Approved by", "approved_on": "Approved on", "updated": "Updated"}

    def coa(self, cid):
        """The company's chart of accounts (one row per GL, mapped or not)."""
        with self._c() as c:
            rows = c.execute(f"SELECT {', '.join(self.COA_COLS)} FROM mapping_master WHERE company_id=? ORDER BY gl_code", (cid,)).fetchall()
        return pd.DataFrame([dict(r) for r in rows], columns=list(self.COA_COLS)).rename(columns=self.COA_COLS).fillna("")

    def save_coa(self, cid, df, user=""):
        """Upsert full chart rows (import, copy from another company, edits on the chart page)."""
        inv = {v: k for k, v in self.COA_COLS.items()}
        ts = now()
        with self._c() as c:
            for _, r in df.iterrows():
                code = str(r.get("GL Code", "")).strip()
                if not code:
                    continue
                vals = {inv[k]: ("" if pd.isna(v) else str(v)) for k, v in r.items() if k in inv and k != "GL Code"}
                vals.update(updated=ts, changed_by=user)
                cols = ["company_id", "gl_code"] + list(vals)
                c.execute(f"INSERT INTO mapping_master({', '.join(cols)}) VALUES({', '.join('?' * len(cols))}) ON CONFLICT(company_id, gl_code) "
                          f"DO UPDATE SET {', '.join(f'{k}=excluded.{k}' for k in vals)}", [cid, code] + list(vals.values()))

    def approve_coa(self, cid, codes, user):
        with self._c() as c:
            c.executemany("UPDATE mapping_master SET status='Approved', approved_by=?, approved_on=? WHERE company_id=? AND gl_code=?",
                          [(user, now(), cid, str(x)) for x in codes])

    def forget_mapping(self, cid, codes):
        with self._c() as c:
            c.executemany("DELETE FROM mapping_master WHERE company_id=? AND gl_code=?", [(cid, str(x)) for x in codes])

    # ---------- templates: import profiles, mapping templates, rules, layouts, settings ----------
    def templates(self, kind):
        with self._c() as c:
            return [r["name"] for r in c.execute("SELECT name FROM templates WHERE kind=? ORDER BY name", (kind,))]

    def get_template(self, kind, name):
        with self._c() as c:
            r = c.execute("SELECT data FROM templates WHERE kind=? AND name=?", (kind, name)).fetchone()
        return json.loads(r["data"]) if r else None

    def save_template(self, kind, name, data):
        with self._c() as c:
            c.execute("INSERT OR REPLACE INTO templates VALUES(?,?,?,?)", (kind, name, json.dumps(data, default=str), now()))

    def delete_template(self, kind, name):
        with self._c() as c:
            c.execute("DELETE FROM templates WHERE kind=? AND name=?", (kind, name))

    # ---------- numbered versions: v0.x drafts, v1.0 first issue, v1.x revisions, v2.0 re-issue ----------
    def _number_old_versions(self, c):
        for y in [r["year_id"] for r in c.execute("SELECT DISTINCT year_id FROM versions WHERE major=0 AND minor=0")]:
            ids = [r["id"] for r in c.execute("SELECT id FROM versions WHERE year_id=? AND major=0 AND minor=0 ORDER BY id", (y,))]
            top = c.execute("SELECT MAX(minor) FROM versions WHERE year_id=? AND major=0", (y,)).fetchone()[0] or 0
            for i, vid in enumerate(ids, start=top + 1):
                c.execute("UPDATE versions SET minor=? WHERE id=?", (i, vid))

    def latest_version(self, yid):
        with self._c() as c:
            r = c.execute("SELECT id, major, minor, created, label, event FROM versions WHERE year_id=? ORDER BY major DESC, minor DESC, id DESC LIMIT 1",
                          (yid,)).fetchone()
        return dict(r) if r else None

    def next_number(self, yid, issue=False):
        last = self.latest_version(yid)
        major, minor = (last["major"], last["minor"]) if last else (0, 0)
        return (major + 1, 0) if issue else (major, minor + 1)

    def save_version(self, yid, label, pack, event="Manual", status="", issue=False):
        major, minor = self.next_number(yid, issue)
        data = json.dumps({k: df_to_json(v) for k, v in pack.items()})
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._c() as c:
            cur = c.execute("INSERT INTO versions(year_id, label, created, data, major, minor, event, status, user, stamp) VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (yid, label, stamp, data, major, minor, event, status, current_user(), stamp))
            vid = cur.lastrowid
        return {"id": vid, "major": major, "minor": minor, "label": vlabel(major, minor), "created": stamp}

    def versions(self, yid):
        with self._c() as c:
            rows = [dict(r) for r in c.execute("""SELECT v.id, v.label, v.created, v.major, v.minor, v.event, v.status, v.user,
                        (SELECT COUNT(*) FROM files f WHERE f.version_id = v.id) AS files FROM versions v WHERE v.year_id=?
                        ORDER BY v.major DESC, v.minor DESC, v.id DESC""", (yid,))]
        for r in rows:
            r["number"] = vlabel(r["major"], r["minor"])
        return rows

    def version_pack(self, vid, cfg):
        with self._c() as c:
            r = c.execute("SELECT data FROM versions WHERE id=?", (vid,)).fetchone()
        d = json.loads(r["data"])
        pack = empty_pack(cfg, with_defaults=False)
        pack.update({k: normalise_sheet(df_from_json(v), k, cfg) for k, v in d.items() if k in cfg["schema"]["sheets"]})
        return pack

    def version_info(self, vid):
        with self._c() as c:
            r = c.execute("SELECT id, year_id, label, created, major, minor, event, status, user FROM versions WHERE id=?", (vid,)).fetchone()
        d = dict(r) if r else {}
        if d:
            d["number"] = vlabel(d["major"], d["minor"])
        return d

    def restore_version(self, vid, cfg):
        info = self.version_info(vid)
        pack = self.version_pack(vid, cfg)
        self.save_pack(info["year_id"], pack)
        return pack

    # ---------- issued / exported files kept with their version ----------
    def add_file(self, yid, vid, name, kind, data, keep_bytes=True):
        sha = hashlib.sha256(data).hexdigest()
        with self._c() as c:
            c.execute("INSERT INTO files(version_id, year_id, name, kind, sha256, size, created, data) VALUES(?,?,?,?,?,?,?,?)",
                      (vid, yid, name, kind, sha, len(data), now(), data if keep_bytes else None))
        return sha

    def files(self, yid=None, vid=None):
        q, a = ("version_id=?", (vid,)) if vid else ("year_id=?", (yid,))
        with self._c() as c:
            return [dict(r) | {"kept": r["kept"] == 1} for r in c.execute(
                f"SELECT id, version_id, name, kind, sha256, size, created, (data IS NOT NULL) AS kept FROM files WHERE {q} ORDER BY id DESC", a)]

    # ---------------------------------------------------------------- review notes (reviewer comments: open -> cleared)
    def add_note(self, yid, target, text, user):
        with self._c() as c:
            c.execute("INSERT INTO review_notes (year_id, target, text, status, raised_by, raised) VALUES (?,?,?,?,?,?)",
                      (yid, target, text, "Open", user, now()))
        self.log(yid, "Review notes", "Raise", f"{target}: {text}")

    def notes(self, yid):
        with self._c() as c:
            return [dict(r) for r in c.execute("SELECT * FROM review_notes WHERE year_id=? ORDER BY status DESC, id DESC", (yid,))]

    def set_note(self, nid, status, user, reply=""):
        with self._c() as c:
            r = c.execute("SELECT year_id, target FROM review_notes WHERE id=?", (nid,)).fetchone()
            c.execute("UPDATE review_notes SET status=?, reply=?, cleared_by=?, cleared=? WHERE id=?",
                      (status, reply, user if status == "Cleared" else "", now() if status == "Cleared" else "", nid))
        if r:
            self.log(r["year_id"], "Review notes", status, f"{r['target']}: {reply}".strip(": "))

    def open_notes(self, yid):
        with self._c() as c:
            return c.execute("SELECT COUNT(*) FROM review_notes WHERE year_id=? AND status='Open'", (yid,)).fetchone()[0]

    def file_bytes(self, fid):
        with self._c() as c:
            r = c.execute("SELECT name, data FROM files WHERE id=?", (fid,)).fetchone()
        return (r["name"], r["data"]) if r and r["data"] is not None else (None, None)

    def find_fingerprint(self, sha):
        with self._c() as c:
            r = c.execute("""SELECT f.name, f.created, v.major, v.minor, c.name AS company, y.fy_end FROM files f
                             LEFT JOIN versions v ON v.id = f.version_id LEFT JOIN years y ON y.id = f.year_id
                             LEFT JOIN companies c ON c.id = y.company_id WHERE f.sha256=?""", (sha,)).fetchone()
        return dict(r) if r else None

    # ---------- audit trail: who, when, what, before -> after; each entry chained to the previous (tamper-evident) ----------
    def log(self, yid, sheet, action, details, before="", after="", company_id=None):
        with self._c() as c:
            prev = c.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
            ts, user = now(), current_user()
            h = _chain(prev["hash"] if prev and prev["hash"] else "", ts, user, yid, sheet, action, details, before, after)
            c.execute("INSERT INTO audit(year_id, company_id, ts, user, sheet, action, details, before, after, hash) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (yid, company_id, ts, user, sheet, action, details, before, after, h))

    def audit(self, yid=None, company_id=None):
        q, a = ("year_id=?", (yid,)) if yid else (("company_id=?", (company_id,)) if company_id else ("1=1", ()))
        with self._c() as c:
            rows = c.execute(f"""SELECT ts AS "Date & time", user AS "User", sheet AS "Area", action AS "Action", details AS "Details",
                                 before AS "Before", after AS "After" FROM audit WHERE {q} ORDER BY id DESC""", a).fetchall()
        return pd.DataFrame([dict(r) for r in rows], columns=["Date & time", "User", "Area", "Action", "Details", "Before", "After"])

    def has_action(self, yid, action):
        with self._c() as c:
            return c.execute("SELECT 1 FROM audit WHERE year_id=? AND action=? LIMIT 1", (yid, action)).fetchone() is not None

    def verify_audit(self):
        """(entries checked, id of the first entry that does not match its chain or None). Entries written before chaining are skipped."""
        prev, n = "", 0
        with self._c() as c:
            for r in c.execute("SELECT * FROM audit ORDER BY id"):
                if not r["hash"]:
                    continue
                n += 1
                if _chain(prev, r["ts"], r["user"], r["year_id"], r["sheet"], r["action"], r["details"], r["before"], r["after"]) != r["hash"]:
                    return n, r["id"]
                prev = r["hash"]
        return n, None

    # ---------- whole-database backup / restore (optionally password-protected) ----------
    def backup_bytes(self, password="", meta=None):
        """A complete copy of every company, year, version, file and the audit trail."""
        tmp = Path(tempfile.mkdtemp(prefix="fsbk_"))
        try:
            copy = tmp / "fs_studio.db"
            src, dst = sqlite3.connect(self.path), sqlite3.connect(copy)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(copy, "fs_studio.db")
                z.writestr("manifest.json", json.dumps({"created": now(), "user": current_user(), "companies": len(self.companies())} | (meta or {})))
            raw = BACKUP_MAGIC + buf.getvalue()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return _encrypt(raw, password) if password else raw

    @staticmethod
    def read_backup(data, password=""):
        """(manifest dict, database bytes). Raises ValueError with a plain message when the file is not usable."""
        if data.startswith(ENC_MAGIC):
            if not password:
                raise ValueError("This backup is password-protected - enter its password.")
            data = _decrypt(data, password)
        if not data.startswith(BACKUP_MAGIC):
            raise ValueError("This is not an IndAS FS Studio backup file.")
        try:
            with zipfile.ZipFile(io.BytesIO(data[len(BACKUP_MAGIC):])) as z:
                return json.loads(z.read("manifest.json")), z.read("fs_studio.db")
        except (zipfile.BadZipFile, KeyError) as e:
            raise ValueError("The backup file is damaged and cannot be read.") from e

    def restore_backup(self, data, password="", safety_dir=None):
        """Replace the whole database with a backup. The current data is backed up to safety_dir first."""
        manifest, db_bytes = self.read_backup(data, password)
        tmp = Path(tempfile.mkdtemp(prefix="fsrs_"))
        try:
            cand = tmp / "check.db"
            cand.write_bytes(db_bytes)
            con = sqlite3.connect(cand)
            try:
                ok = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and \
                    {"companies", "years", "sheets"} <= {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                con.close()
            if not ok:
                raise ValueError("The database inside the backup failed its integrity check - nothing was changed.")
            if safety_dir and self.path.exists() and not self.problem:
                Path(safety_dir).mkdir(parents=True, exist_ok=True)
                (Path(safety_dir) / f"Before restore {datetime.now():%Y-%m-%d %H%M%S}.fsbackup").write_bytes(self.backup_bytes())
            shutil.copyfile(cand, self.path)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.__init__(self.path)  # re-open: adds any newer columns to an older backup
        return manifest


def _key(password, salt):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    import base64
    return base64.urlsafe_b64encode(Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(password.encode("utf-8")))


def _encrypt(raw, password):
    from cryptography.fernet import Fernet
    salt = os.urandom(16)
    return ENC_MAGIC + salt + Fernet(_key(password, salt)).encrypt(raw)


def _decrypt(data, password):
    from cryptography.fernet import Fernet, InvalidToken
    body = data[len(ENC_MAGIC):]
    try:
        return Fernet(_key(password, body[:16])).decrypt(body[16:])
    except InvalidToken as e:
        raise ValueError("Wrong password, or the backup file is damaged.") from e
