"""
db.py - local SQLite store for the Form 146 filing app.

Tables
  users        staff and CA users, each with a hashed PIN (role 'staff' or 'ca')
  ca_profile   the accountant's fixed verification details and portal login id (one row)
  clients      remitters (client master), incl. default bank / AD and the client's portal login id (PAN)
  remittees    foreign payees, one set per client (repeat vendors)
  forms        one row per Form 146; CA-entered remittance/taxability/TDS data kept as JSON
  audit_log    who did what to which form, and when

Passwords for the e-filing portal and DSC are never stored anywhere. Only login ids are.
"""
import datetime as _dt
import hashlib
import json
import os
import secrets
import sqlite3

SCHEMA_VERSION = 2

STATUSES = ("Draft", "Ready for review", "Approved", "Uploaded", "Filed")

CLIENT_FIELDS = [
    "code", "name", "address", "pan", "status", "residential_status", "tan", "email", "phone",
    "bank_ifsc", "bank_name", "bank_branch", "bank_bsr", "ad_same", "ad_name", "itdrein",
    "portal_login", "notes",
    # v2: the person who signs the client's Form 145 (read from a filed 145)
    "signatory_name", "signatory_pan", "signatory_capacity",
]
REMITTEE_FIELDS = [
    "name", "pan", "tin", "country", "address", "principal_place_of_business", "email", "phone",
    "trc_no", "trc_from", "trc_to", "form41_date", "dtaa", "notes",
    # v2: TRC date (valid-from defaults to it), Form 41 number and the stored TRC / Form 41 files
    "trc_date", "form41_no", "trc_file", "form41_file",
]
# v2 columns added to existing databases (column, type)
_V2_COLUMNS = {
    "clients": [("signatory_name", "TEXT"), ("signatory_pan", "TEXT"), ("signatory_capacity", "TEXT")],
    "remittees": [("trc_date", "TEXT"), ("form41_no", "TEXT"), ("trc_file", "TEXT"), ("form41_file", "TEXT")],
    "forms": [("redo_of", "INTEGER"), ("redo_reason", "TEXT"), ("udin_pdf", "TEXT"), ("udin_checked", "TEXT"),
              ("batch_id", "INTEGER"), ("done_at", "TEXT"),
              ("billed_at", "TEXT"),           # v5: client billed for this certificate (blank = unbilled)
              # v5.1: a filing closed without completion ("not completed") or rejected on the portal ("rejected")
              ("closed_at", "TEXT"), ("closed_kind", "TEXT"), ("closed_reason", "TEXT")],
}
# v2 (19-12-2026): the CA's address in the portal's own boxes, with the PIN-list codes the portal checks
CA_ADDRESS_FIELDS = ["addr_line1", "addr_line2", "pin", "post_office", "post_office_cd", "locality", "locality_cd",
                     "district", "district_cd", "state", "state_cd"]
_V2_COLUMNS["ca_profile"] = [(f, "TEXT") for f in CA_ADDRESS_FIELDS]
CA_FIELDS = ["name", "pan", "mrn", "firm", "frn", "address", "place", "portal_login", "download_root"] + CA_ADDRESS_FIELDS

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, role TEXT NOT NULL CHECK (role IN ('staff','ca')),
    salt TEXT NOT NULL, pin_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS ca_profile (id INTEGER PRIMARY KEY CHECK (id = 1), {", ".join(f + " TEXT" for f in CA_FIELDS)});
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY, {", ".join(f + " TEXT" for f in CLIENT_FIELDS)},
    created_at TEXT, updated_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS ux_clients_pan ON clients(pan);
CREATE TABLE IF NOT EXISTS remittees (
    id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    {", ".join(f + " TEXT" for f in REMITTEE_FIELDS)}, created_at TEXT, updated_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS ux_remittee ON remittees(client_id, name);
CREATE TABLE IF NOT EXISTS forms (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    remittee_id INTEGER NOT NULL REFERENCES remittees(id),
    status TEXT NOT NULL DEFAULT 'Draft',
    data TEXT NOT NULL,              -- JSON: remittance, taxability_act, dtaa_relief, dtaa, tds, udin, flags
    source TEXT,                     -- 'entry' | 'import:json' | 'import:pdf'
    created_by INTEGER, created_at TEXT,
    approved_by INTEGER, approved_at TEXT,
    uploaded_at TEXT, ack_no TEXT, filed_on TEXT, form145_ack TEXT, udin TEXT,
    folder TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, user_id INTEGER, form_id INTEGER, action TEXT NOT NULL, detail TEXT);
CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, user_id INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS batch_forms (
    batch_id INTEGER NOT NULL REFERENCES batches(id), form_id INTEGER NOT NULL REFERENCES forms(id),
    PRIMARY KEY (batch_id, form_id));
"""


def now():
    return _dt.datetime.now().replace(microsecond=0).isoformat(sep=" ")


def _hash_pin(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 200_000).hex()


class PermissionDenied(Exception):
    pass


class DB:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(_SCHEMA)
        self._migrate()
        self.con.execute("INSERT OR REPLACE INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        self.con.commit()
        self.user = None  # dict of the logged-in user

    def _migrate(self):
        """Add v2 columns to a v1 database. Nothing is dropped or rewritten."""
        for table, cols in _V2_COLUMNS.items():
            have = {r[1] for r in self.con.execute(f"PRAGMA table_info({table})")}
            for col, typ in cols:
                if col not in have:
                    self.con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
        # v5.3: a filing closed in box 3 by v5.1 kept the status Uploaded; it is Filed (logged once, per form)
        for (fid,) in self.con.execute("SELECT id FROM forms WHERE done_at IS NOT NULL AND status='Uploaded' "
                                       "AND closed_at IS NULL").fetchall():
            self.con.execute("UPDATE forms SET status='Filed' WHERE id=?", (fid,))
            self.con.execute("INSERT INTO audit_log (at, user_id, form_id, action, detail) VALUES (?,?,?,?,?)",
                             (now(), None, fid, "status: Filed", "filing was closed; status corrected by v5.3"))

    # ---------------- users -------------------------------------------------
    def has_users(self):
        return self.con.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0

    def add_user(self, name, role, pin):
        if self.has_users():
            self._require_ca()
        if len(pin) < 4:
            raise ValueError("PIN must be at least 4 characters.")
        salt = secrets.token_hex(16)
        cur = self.con.execute("INSERT INTO users (name, role, salt, pin_hash) VALUES (?,?,?,?)",
                               (name.strip(), role, salt, _hash_pin(pin, salt)))
        self.con.commit()
        self.log("user added", detail=f"{name} ({role})")
        return cur.lastrowid

    def login(self, name, pin):
        r = self.con.execute("SELECT * FROM users WHERE name=? AND active=1", (name.strip(),)).fetchone()
        if not r or _hash_pin(pin, r["salt"]) != r["pin_hash"]:
            return None
        self.user = {"id": r["id"], "name": r["name"], "role": r["role"]}
        self.log("login")
        return self.user

    def users(self):
        return [dict(r) for r in self.con.execute("SELECT id, name, role, active FROM users ORDER BY name")]

    def is_ca(self):
        return bool(self.user and self.user["role"] == "ca")

    def _require_ca(self):
        if not self.is_ca():
            raise PermissionDenied("Only the CA can do this.")

    def _require_user(self):
        if not self.user:
            raise PermissionDenied("Log in first.")

    # ---------------- audit -------------------------------------------------
    def log(self, action, form_id=None, detail=""):
        self.con.execute("INSERT INTO audit_log (at, user_id, form_id, action, detail) VALUES (?,?,?,?,?)",
                         (now(), self.user["id"] if self.user else None, form_id, action, detail))
        self.con.commit()

    def history(self, form_id):
        return [dict(r) for r in self.con.execute(
            "SELECT a.at, u.name AS user, a.action, a.detail FROM audit_log a LEFT JOIN users u ON u.id=a.user_id "
            "WHERE a.form_id=? ORDER BY a.id", (form_id,))]

    # ---------------- CA profile -------------------------------------------
    def ca_profile(self):
        r = self.con.execute("SELECT * FROM ca_profile WHERE id=1").fetchone()
        return {f: (r[f] if r else "") or "" for f in CA_FIELDS}

    def save_ca_profile(self, data):
        self._require_ca()
        vals = [str(data.get(f, "") or "").strip() for f in CA_FIELDS]
        self.con.execute(f"INSERT OR REPLACE INTO ca_profile (id, {', '.join(CA_FIELDS)}) VALUES (1, {', '.join('?' * len(CA_FIELDS))})", vals)
        self.con.commit()
        self.log("CA profile saved")

    # ---------------- clients ----------------------------------------------
    def clients(self, search=""):
        q = f"%{search.strip()}%"
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM clients WHERE name LIKE ? OR pan LIKE ? OR code LIKE ? ORDER BY name", (q, q, q))]

    def client(self, cid):
        r = self.con.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone()
        return dict(r) if r else None

    def client_by_pan(self, pan):
        r = self.con.execute("SELECT * FROM clients WHERE pan=?", ((pan or "").strip().upper(),)).fetchone()
        return dict(r) if r else None

    def save_client(self, data, cid=None):
        self._require_user()
        old = self.client(cid) if cid else {}
        d = {f: str((data[f] if f in data else (old or {}).get(f, "")) or "").strip() for f in CLIENT_FIELDS}
        d["pan"] = d["pan"].upper()
        if not d["portal_login"]:
            d["portal_login"] = d["pan"]
        if cid:
            self.con.execute(f"UPDATE clients SET {', '.join(f + '=?' for f in CLIENT_FIELDS)}, updated_at=? WHERE id=?",
                             [d[f] for f in CLIENT_FIELDS] + [now(), cid])
            self.log("client updated", detail=d["name"])
        else:
            cur = self.con.execute(
                f"INSERT INTO clients ({', '.join(CLIENT_FIELDS)}, created_at, updated_at) VALUES ({', '.join('?' * (len(CLIENT_FIELDS) + 2))})",
                [d[f] for f in CLIENT_FIELDS] + [now(), now()])
            cid = cur.lastrowid
            self.log("client added", detail=d["name"])
        self.con.commit()
        return cid

    # ---------------- remittees --------------------------------------------
    def remittees(self, client_id):
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM remittees WHERE client_id=? ORDER BY name", (client_id,))]

    def remittee(self, rid):
        r = self.con.execute("SELECT * FROM remittees WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def find_remittee(self, client_id, name):
        r = self.con.execute("SELECT * FROM remittees WHERE client_id=? AND UPPER(TRIM(name))=UPPER(TRIM(?))",
                             (client_id, name or "")).fetchone()
        return dict(r) if r else None

    def save_remittee(self, client_id, data, rid=None):
        self._require_user()
        old = self.remittee(rid) if rid else {}
        d = {f: str((data[f] if f in data else (old or {}).get(f, "")) or "").strip() for f in REMITTEE_FIELDS}
        if d["trc_date"] and not d["trc_from"]:
            d["trc_from"] = d["trc_date"]      # valid from = TRC date unless the user says otherwise
        if rid:
            self.con.execute(f"UPDATE remittees SET {', '.join(f + '=?' for f in REMITTEE_FIELDS)}, updated_at=? WHERE id=?",
                             [d[f] for f in REMITTEE_FIELDS] + [now(), rid])
            self.log("remittee updated", detail=d["name"])
        else:
            cur = self.con.execute(
                f"INSERT INTO remittees (client_id, {', '.join(REMITTEE_FIELDS)}, created_at, updated_at) "
                f"VALUES (?, {', '.join('?' * (len(REMITTEE_FIELDS) + 2))})",
                [client_id] + [d[f] for f in REMITTEE_FIELDS] + [now(), now()])
            rid = cur.lastrowid
            self.log("remittee added", detail=d["name"])
        self.con.commit()
        return rid

    # ---------------- forms ------------------------------------------------
    def forms(self, status=None, client_id=None):
        q = ("SELECT f.*, c.name AS client_name, c.pan AS client_pan, r.name AS remittee_name "
             "FROM forms f JOIN clients c ON c.id=f.client_id JOIN remittees r ON r.id=f.remittee_id WHERE 1=1")
        args = []
        if status:
            q += " AND f.status=?"
            args.append(status)
        if client_id:
            q += " AND f.client_id=?"
            args.append(client_id)
        out = []
        for r in self.con.execute(q + " ORDER BY f.id DESC", args):
            d = dict(r)
            d["data"] = json.loads(d["data"])
            out.append(d)
        return out

    def form(self, fid):
        r = self.con.execute("SELECT * FROM forms WHERE id=?", (fid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["data"] = json.loads(d["data"])
        return d

    def last_form_for_remittee(self, remittee_id, exclude=None, completed=False):
        """The newest form for this remittee. v5.1: never the form being edited (exclude); with completed=True only
        a completed or filed one (Approved, Uploaded, Filed; not one rejected on the portal), which is what
        "Fill from last filing" copies from."""
        q, args = "SELECT id FROM forms WHERE remittee_id=?", [remittee_id]
        if exclude:
            q += " AND id<>?"
            args.append(exclude)
        if completed:
            q += " AND status IN ('Approved', 'Uploaded', 'Filed') AND COALESCE(closed_kind, '')<>'rejected'"
        r = self.con.execute(q + " ORDER BY id DESC LIMIT 1", args).fetchone()
        return self.form(r["id"]) if r else None

    def save_form(self, client_id, remittee_id, data, fid=None, source="entry", status=None):
        """Create or update a form. Any edit to an Approved form sends it back to Draft."""
        self._require_user()
        blob = json.dumps(data, ensure_ascii=False)
        if fid:
            old = self.form(fid)
            filed = old["status"] in ("Uploaded", "Filed")
            if filed and not self.is_ca():
                raise PermissionDenied("This form has been filed. Staff can view it or use it as a template, "
                                       "but only the CA can change it.")
            new_status = status or ("Draft" if old["status"] == "Approved" else old["status"])
            self.con.execute("UPDATE forms SET client_id=?, remittee_id=?, data=?, status=?, approved_by=CASE WHEN ?='Approved' THEN approved_by END, "
                             "approved_at=CASE WHEN ?='Approved' THEN approved_at END, updated_at=? WHERE id=?",
                             (client_id, remittee_id, blob, new_status, new_status, new_status, now(), fid))
            self.con.commit()
            self.log("form edited", fid, "EDITED AFTER FILING" if filed else
                     ("approval withdrawn by edit" if old["status"] == "Approved" else ""))
        else:
            cur = self.con.execute(
                "INSERT INTO forms (client_id, remittee_id, status, data, source, created_by, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (client_id, remittee_id, status or "Draft", blob, source, self.user["id"], now(), now()))
            fid = cur.lastrowid
            self.con.commit()
            self.log("form created", fid, source)
        return fid

    def set_proposed_date(self, fid, iso_date):
        """v5 (Russ, 20 Dec 2026): when the UDIN is generated, the CA may move item 22 (proposed date of remittance)
        and nothing else. The form stays Approved; the old and new dates are logged."""
        self._require_ca()
        f = self.form(fid)
        if not f:
            return
        if f["status"] not in ("Approved", "Draft", "Ready for review"):
            raise PermissionDenied("This form has been uploaded or filed. Use Redo to file it again with a new date.")
        old = (f["data"].get("remittance") or {}).get("proposed_date", "")
        f["data"].setdefault("remittance", {})["proposed_date"] = iso_date
        self.con.execute("UPDATE forms SET data=?, updated_at=? WHERE id=?",
                         (json.dumps(f["data"], ensure_ascii=False), now(), fid))
        self.con.commit()
        self.log("proposed date of remittance changed", fid,
                 f"{old or '-'} -> {iso_date} (at UDIN; form stays {f['status']})")

    def set_billed(self, fid, billed):
        """v5: mark a done form billed / unbilled (CA only, logged)."""
        self._require_ca()
        self.con.execute("UPDATE forms SET billed_at=?, updated_at=? WHERE id=?", (now() if billed else None, now(), fid))
        self.con.commit()
        self.log("billed" if billed else "marked unbilled", fid)

    def can_edit(self, fid):
        f = self.form(fid)
        if f and f.get("closed_at"):            # v5.1: a closed filing is kept as it was; start a new 146 from it
            return False
        return bool(f) and (self.is_ca() or f["status"] not in ("Uploaded", "Filed"))

    def close_form(self, fid, kind, reason):
        """v5.1 (Russ, 20 Dec 2026): CA only. kind "not completed" (no Form 145 came: the client did not remit) or
        "rejected" (rejected on the portal; its UDIN is spent). The form, its folder and files are kept."""
        self._require_ca()
        if kind not in ("not completed", "rejected"):
            raise ValueError(kind)
        if not (reason or "").strip():
            raise ValueError("Give a reason for closing this filing.")
        f = self.form(fid)
        if not f:
            raise ValueError(f"Form #{fid} not found.")
        if f.get("closed_at"):
            raise ValueError(f"Form #{fid} is already closed.")
        self.con.execute("UPDATE forms SET closed_at=?, closed_kind=?, closed_reason=?, updated_at=? WHERE id=?",
                         (now(), kind, reason.strip(), now(), fid))
        self.con.commit()
        self.log(f"closed: {kind}", fid, f"status was {f['status']}; reason: {reason.strip()}")

    def reopen_form(self, fid):
        """v5.1: undo a close made by mistake (CA only, logged)."""
        self._require_ca()
        self.con.execute("UPDATE forms SET closed_at=NULL, closed_kind=NULL, closed_reason=NULL, updated_at=? "
                         "WHERE id=?", (now(), fid))
        self.con.commit()
        self.log("reopened", fid)

    def not_uploaded(self, f):
        """v5.3: a form that has not gone to the portal (no JSON written for upload, no ack, not Uploaded or Filed)."""
        return bool(f) and not (f.get("batch_id") or f.get("ack_no") or f["status"] in ("Uploaded", "Filed"))

    def can_delete(self, fid):
        """v5.3 (Russ): the CA can delete any form; staff only a form they made that was never approved."""
        f = self.form(fid)
        if not f or not self.user:
            return False
        if self.is_ca():
            return True
        return (f.get("created_by") == self.user["id"] and f["status"] in ("Draft", "Ready for review")
                and not f.get("approved_at") and self.not_uploaded(f))

    def delete_form(self, fid, reason=""):
        """v2: CA only, with the reason in the audit log. v5.3: staff may delete a form they made that was never
        approved; a form not yet uploaded needs no reason."""
        f = self.form(fid)
        if not f:
            return
        if not self.can_delete(fid):
            raise PermissionDenied("Only the CA can delete this form. Staff can delete only a form they made that "
                                   "was never approved.")
        self.con.execute("DELETE FROM batch_forms WHERE form_id=?", (fid,))   # v5.1: an uploaded form can be deleted
        self.con.execute("DELETE FROM forms WHERE id=?", (fid,))
        self.con.commit()
        self.log("form deleted", fid, f"status was {f['status']}; reason: {reason or '-'}")

    def delete_remittee(self, rid):
        self._require_ca()
        if self.con.execute("SELECT COUNT(*) FROM forms WHERE remittee_id=?", (rid,)).fetchone()[0]:
            raise PermissionDenied("This remittee has forms. Delete the forms first.")
        self.con.execute("DELETE FROM remittees WHERE id=?", (rid,))
        self.con.commit()
        self.log("remittee deleted", detail=str(rid))

    def delete_client(self, cid):
        self._require_ca()
        if self.con.execute("SELECT COUNT(*) FROM forms WHERE client_id=?", (cid,)).fetchone()[0]:
            raise PermissionDenied("This client has forms. Delete the forms first.")
        self.con.execute("DELETE FROM clients WHERE id=?", (cid,))
        self.con.commit()
        self.log("client deleted", detail=str(cid))

    def set_status(self, fid, status, detail=""):
        if status not in STATUSES:
            raise ValueError(status)
        self._require_user()
        if status in ("Approved", "Uploaded", "Filed"):
            self._require_ca()
        if status == "Approved":
            self.con.execute("UPDATE forms SET status=?, approved_by=?, approved_at=?, updated_at=? WHERE id=?",
                             (status, self.user["id"], now(), now(), fid))
        else:
            self.con.execute("UPDATE forms SET status=?, updated_at=? WHERE id=?", (status, now(), fid))
        self.con.commit()
        self.log(f"status: {status}", fid, detail)

    def record_filing(self, fid, ack_no=None, filed_on=None, form145_ack=None, udin=None, folder=None,
                      udin_pdf=None, udin_checked=None, done_at=None):
        self._require_ca()
        sets, args = [], []
        for col, v in (("ack_no", ack_no), ("filed_on", filed_on), ("form145_ack", form145_ack), ("udin", udin),
                       ("folder", folder), ("udin_pdf", udin_pdf), ("udin_checked", udin_checked), ("done_at", done_at)):
            if v is not None:
                sets.append(f"{col}=?")
                args.append(v)
        if not sets:
            return
        self.con.execute(f"UPDATE forms SET {', '.join(sets)}, updated_at=? WHERE id=?", args + [now(), fid])
        self.con.commit()
        self.log("filing details", fid, ", ".join(f"{s.split('=')[0]}={a}" for s, a in zip(sets, args)))

    # ---------------- v2: upload batches ------------------------------------
    def create_batch(self, form_ids, note=""):
        """Remember one upload run. A form belongs to the latest batch it was uploaded in."""
        self._require_ca()
        cur = self.con.execute("INSERT INTO batches (at, user_id, note) VALUES (?,?,?)", (now(), self.user["id"], note))
        bid = cur.lastrowid
        for fid in form_ids:
            self.con.execute("INSERT OR IGNORE INTO batch_forms VALUES (?,?)", (bid, fid))
            self.con.execute("UPDATE forms SET batch_id=? WHERE id=?", (bid, fid))
        self.con.commit()
        self.log("batch created", detail=f"batch {bid}: forms {', '.join(map(str, form_ids))}")
        return bid

    def batches(self):
        return [dict(r) for r in self.con.execute(
            "SELECT b.id, b.at, b.note, u.name AS user, COUNT(bf.form_id) AS n FROM batches b "
            "LEFT JOIN users u ON u.id=b.user_id LEFT JOIN batch_forms bf ON bf.batch_id=b.id "
            "GROUP BY b.id ORDER BY b.id DESC")]

    def batch_form_ids(self, bid):
        return [r[0] for r in self.con.execute("SELECT form_id FROM batch_forms WHERE batch_id=? ORDER BY form_id", (bid,))]

    # ---------------- v2: redo a filed form ---------------------------------
    def redo_form(self, fid, reason=None):
        """v5.1 "New 146 from this": copy a form into a new Draft for the same transaction. Everything that repeats
        is kept; the UDIN, certificate date, acks, proposed date of remittance, invoices and every amount (with the
        tax and TDS worked out from them) are left blank, because the exchange rate moves. The old form and its
        files stay as they are."""
        import copy as _copy
        self._require_user()
        old = self.form(fid)
        if not old:
            raise ValueError(f"Form #{fid} not found.")
        # v5.3 Duplicate (Russ): no reason for an ordinary copy; a closed form's copy is a re-issue for that reason
        reason = (reason or "").strip() or (old.get("closed_reason") or "").strip()
        from . import model
        data = model.new_from_last(_copy.deepcopy(old["data"]))
        data.pop("ack_no", None)
        new = self.save_form(old["client_id"], old["remittee_id"], data, source=f"duplicate of #{fid}")
        self.con.execute("UPDATE forms SET redo_of=?, redo_reason=? WHERE id=?", (fid, reason, new))
        self.con.commit()
        self.log("duplicated", fid, f"new form #{new}" + (f": {reason}" if reason else ""))
        self.log("created as duplicate", new, f"of #{fid}" + (f": {reason}" if reason else ""))
        return new

    def form_by_ack(self, ack):
        r = self.con.execute("SELECT id FROM forms WHERE ack_no=? ORDER BY id DESC LIMIT 1", ((ack or "").strip(),)).fetchone()
        return self.form(r["id"]) if r else None
