"""Per-client SQLite store: documents, Tally ledger master, learned mappings, GSTR-2B, audit log."""
import json
import os
import sqlite3
import time

from .utils import norm_inv

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT, name TEXT, sha256 TEXT UNIQUE, kind TEXT,
  status TEXT DEFAULT 'new', approved INTEGER DEFAULT 0, exported INTEGER DEFAULT 0, method TEXT,
  data TEXT, issues TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS ledgers(name TEXT PRIMARY KEY, parent TEXT, gstin TEXT, state TEXT, reg_type TEXT, alias TEXT);
CREATE TABLE IF NOT EXISTS mappings(kind TEXT, key TEXT, ledger TEXT, PRIMARY KEY(kind,key));
CREATE TABLE IF NOT EXISTS gstr2b(ctin TEXT, trade_name TEXT, inv_no TEXT, inv_date TEXT, taxable REAL,
  igst REAL, cgst REAL, sgst REAL, cess REAL, total REAL, itc TEXT, period TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, action TEXT, detail TEXT);
"""


class DB:
    def __init__(self, folder):
        self.path = os.path.join(folder, "client.db")
        self.cx = sqlite3.connect(self.path)
        self.cx.row_factory = sqlite3.Row
        self.cx.executescript(SCHEMA)
        self.cx.commit()

    # ---------- docs
    def add_doc(self, path, name, sha, kind):
        try:
            cur = self.cx.execute("INSERT INTO docs(path,name,sha256,kind,created,updated) VALUES(?,?,?,?,?,?)",
                                  (path, name, sha, kind, time.time(), time.time()))
            self.cx.commit()
            return cur.lastrowid, True
        except sqlite3.IntegrityError:
            r = self.cx.execute("SELECT id FROM docs WHERE sha256=?", (sha,)).fetchone()
            return r["id"], False

    def save_doc(self, doc_id, **kw):
        sets, vals = [], []
        for k, v in kw.items():
            if k in ("data", "issues"):
                v = json.dumps(v)
            sets.append(f"{k}=?")
            vals.append(v)
        sets.append("updated=?")
        vals += [time.time(), doc_id]
        self.cx.execute(f"UPDATE docs SET {','.join(sets)} WHERE id=?", vals)
        self.cx.commit()

    def get_doc(self, doc_id):
        r = self.cx.execute("SELECT * FROM docs WHERE id=?", (doc_id,)).fetchone()
        return self._doc(r)

    def list_docs(self, kind=None, approved_only=False):
        q, a = "SELECT * FROM docs", []
        cond = []
        if kind:
            cond.append("kind=?")
            a.append(kind)
        if approved_only:
            cond.append("approved=1")
        if cond:
            q += " WHERE " + " AND ".join(cond)
        return [self._doc(r) for r in self.cx.execute(q + " ORDER BY id", a)]

    def delete_doc(self, doc_id):
        self.cx.execute("DELETE FROM docs WHERE id=?", (doc_id,))
        self.cx.commit()

    @staticmethod
    def _doc(r):
        if r is None:
            return None
        d = dict(r)
        d["data"] = json.loads(d["data"]) if d.get("data") else {}
        d["issues"] = json.loads(d["issues"]) if d.get("issues") else []
        return d

    def find_duplicate_invoices(self, gstin, inv_no, exclude_id=None):
        out = []
        if not inv_no:
            return out
        n = norm_inv(inv_no)
        for r in self.cx.execute("SELECT id,name,data FROM docs WHERE kind='invoice'"):
            if exclude_id and r["id"] == exclude_id:
                continue
            try:
                d = json.loads(r["data"] or "{}")
            except Exception:
                continue
            if norm_inv(d.get("invoice_no")) == n and (d.get("supplier_gstin") or "") == (gstin or ""):
                out.append({"id": r["id"], "name": r["name"]})
        return out

    # ---------- ledgers & mappings
    def replace_ledgers(self, rows):
        self.cx.execute("DELETE FROM ledgers")
        self.cx.executemany("INSERT OR REPLACE INTO ledgers VALUES(?,?,?,?,?,?)",
                            [(r["name"], r.get("parent", ""), r.get("gstin", ""), r.get("state", ""),
                              r.get("reg_type", ""), r.get("alias", "")) for r in rows])
        self.cx.commit()

    def ledgers(self):
        return [dict(r) for r in self.cx.execute("SELECT * FROM ledgers ORDER BY name")]

    def set_mapping(self, kind, key, ledger):
        if not key or not ledger:
            return
        self.cx.execute("INSERT OR REPLACE INTO mappings VALUES(?,?,?)", (kind, key, ledger))
        self.cx.commit()

    def get_mapping(self, kind, key):
        r = self.cx.execute("SELECT ledger FROM mappings WHERE kind=? AND key=?", (kind, key)).fetchone()
        return r["ledger"] if r else None

    def mappings(self, kind=None):
        q = "SELECT * FROM mappings" + (" WHERE kind=?" if kind else "") + " ORDER BY kind,key"
        return [dict(r) for r in self.cx.execute(q, ([kind] if kind else []))]

    def del_mapping(self, kind, key):
        self.cx.execute("DELETE FROM mappings WHERE kind=? AND key=?", (kind, key))
        self.cx.commit()

    # ---------- gstr2b
    def replace_2b(self, rows):
        self.cx.execute("DELETE FROM gstr2b")
        self.cx.executemany("INSERT INTO gstr2b VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                            [(r["ctin"], r["trade_name"], r["inv_no"], r["inv_date"], r["taxable"], r["igst"],
                              r["cgst"], r["sgst"], r["cess"], r["total"], r.get("itc", ""), r.get("period", ""))
                             for r in rows])
        self.cx.commit()

    def rows_2b(self):
        return [dict(r) for r in self.cx.execute("SELECT * FROM gstr2b")]

    # ---------- audit
    def log(self, action, detail=""):
        self.cx.execute("INSERT INTO audit(ts,action,detail) VALUES(?,?,?)", (time.time(), action, detail))
        self.cx.commit()

    def audit(self, limit=500):
        return [dict(r) for r in self.cx.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))]
