"""Encrypted case store, users, workflow and tamper-evident audit trail."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
import uuid

from cryptography.fernet import Fernet, InvalidToken

import security as sec
import tdb_core as core

ROLES = ("admin", "reviewer", "client")
DRAFT, SUBMITTED, RETURNED, APPROVED = ("Draft", "Submitted for review",
                                        "Returned with queries", "Approved for submission")
STATUSES = [DRAFT, SUBMITTED, RETURNED, APPROVED]
CLIENT_EDITABLE = (DRAFT, RETURNED)
MAX_FAILS, LOCK_SECS = 5, 15 * 60
PKG_FORMAT = "tdbcase-1"
SERVER_KEYS = ("workflow",)   # parts of a case only the store writes

TRANSITIONS = {
    "client": {(DRAFT, SUBMITTED), (RETURNED, SUBMITTED)},
    "staff": {(DRAFT, SUBMITTED), (RETURNED, SUBMITTED), (SUBMITTED, RETURNED),
              (SUBMITTED, APPROVED), (APPROVED, RETURNED)},
}


class AuthError(Exception):
    pass


def _flat(d, p=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(_flat(v, "%s.%s" % (p, k) if p else str(k)))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            out.update(_flat(v, "%s[%d]" % (p, i)))
    else:
        out[p] = d
    return out


def review_problems(data):
    rv = data.get("review", {})
    f = rv.get("findings", [])
    probs = []
    if len(f) < len(core.REVIEW_CHECKS) or "Not checked" in f:
        probs.append("Every review check needs a finding.")
    if "Query to client" in f:
        probs.append("Open queries to the client must be cleared first.")
    if not rv.get("reviewer", "").strip():
        probs.append("Enter the reviewing CA's name.")
    return probs


class Store:
    def __init__(self, path, key):
        self.path = path
        self.key = key
        self.fernet = Fernet(key)
        self.mac_key = hmac.new(key, b"tdb-audit-chain", hashlib.sha256).digest()
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, full_name TEXT, role TEXT, pw TEXT,
            active INTEGER DEFAULT 1, failed INTEGER DEFAULT 0, locked_until REAL DEFAULT 0,
            must_change INTEGER DEFAULT 0, consent_version TEXT, consent_ts REAL, created REAL);
        CREATE TABLE IF NOT EXISTS cases (id INTEGER PRIMARY KEY, uid TEXT UNIQUE, owner TEXT, status TEXT,
            name_enc TEXT, data_enc TEXT, created REAL, updated REAL, deleted INTEGER DEFAULT 0,
            erasure_requested INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, ts REAL, username TEXT, action TEXT,
            case_id INTEGER, detail TEXT, prev TEXT, mac TEXT);
        CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT);
        """)
        self.con.commit()
        check = self.get_setting("key_check")
        if check is None:
            self.set_setting("key_check", self.enc("ok"))
        else:
            try:
                self.dec(check)
            except InvalidToken:
                raise RuntimeError("The encryption key does not match this database. "
                                   "Restore the correct recovery key (see README).")

    # ---------- encryption ----------
    def enc(self, obj):
        return self.fernet.encrypt(json.dumps(obj, ensure_ascii=False).encode("utf-8")).decode()

    def dec(self, s):
        return json.loads(self.fernet.decrypt(s.encode()))

    # ---------- settings ----------
    def get_setting(self, k, default=None):
        r = self.con.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
        return r["v"] if r else default

    def set_setting(self, k, v):
        self.con.execute("INSERT OR REPLACE INTO settings (k, v) VALUES (?,?)", (k, str(v)))
        self.con.commit()

    # ---------- audit trail ----------
    def _mac(self, prev, ts, user, action, case_id, detail):
        msg = json.dumps([prev, repr(ts), user, action, case_id, detail])
        return hmac.new(self.mac_key, msg.encode("utf-8"), hashlib.sha256).hexdigest()

    def log(self, user, action, case_id=None, detail=""):
        ts = time.time()
        r = self.con.execute("SELECT mac FROM audit ORDER BY id DESC LIMIT 1").fetchone()
        prev = r["mac"] if r else "GENESIS"
        mac = self._mac(prev, ts, user, action, case_id, detail)
        self.con.execute("INSERT INTO audit (ts, username, action, case_id, detail, prev, mac) VALUES (?,?,?,?,?,?,?)",
                         (ts, user, action, case_id, detail, prev, mac))
        self.con.commit()

    def audit_rows(self, limit=5000):
        return [dict(r) for r in self.con.execute(
            "SELECT id, ts, username, action, case_id, detail FROM audit ORDER BY id DESC LIMIT ?", (limit,))]

    def verify_audit(self):
        prev, last_id, n = "GENESIS", 0, 0
        for r in self.con.execute("SELECT * FROM audit ORDER BY id"):
            n += 1
            if r["id"] != last_id + 1:
                return False, "Entries missing before entry %d." % r["id"], n
            if r["prev"] != prev or r["mac"] != self._mac(r["prev"], r["ts"], r["username"], r["action"],
                                                          r["case_id"], r["detail"]):
                return False, "Entry %d has been altered." % r["id"], n
            prev, last_id = r["mac"], r["id"]
        return True, "All %d entries are intact." % n, n

    # ---------- users ----------
    def user_count(self):
        return self.con.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def get_user(self, username):
        r = self.con.execute("SELECT * FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
        return dict(r) if r else None

    def list_users(self):
        return [{k: r[k] for k in r.keys() if k != "pw"}
                for r in self.con.execute("SELECT * FROM users ORDER BY username")]

    def add_user(self, by, username, full_name, role, password, must_change=True):
        u = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9._-]{3,32}", u):
            raise ValueError("Username: 3 to 32 characters, letters, digits, dot, dash or underscore.")
        if role not in ROLES:
            raise ValueError("Unknown role.")
        p = sec.password_problem(password, u)
        if p:
            raise ValueError(p)
        if self.get_user(u):
            raise ValueError("That username already exists.")
        self.con.execute("INSERT INTO users (username, full_name, role, pw, must_change, created) VALUES (?,?,?,?,?,?)",
                         (u, full_name.strip(), role, sec.hash_password(password), int(must_change), time.time()))
        self.con.commit()
        self.log(by, "user created", detail="%s (%s)" % (u, role))

    def authenticate(self, username, password):
        u = username.strip().lower()
        r = self.get_user(u) if u else None
        now = time.time()
        if not r:
            self.log(u or "?", "login failed", detail="unknown username")
            raise AuthError("Invalid username or password.")
        if not r["active"]:
            self.log(u, "login refused", detail="account disabled")
            raise AuthError("This account is disabled. Contact the administrator.")
        if r["locked_until"] > now:
            raise AuthError("Account locked after repeated failures. Try again after %s."
                            % time.strftime("%H:%M", time.localtime(r["locked_until"])))
        if not sec.verify_password(password, r["pw"]):
            failed = r["failed"] + 1
            locked = now + LOCK_SECS if failed >= MAX_FAILS else 0
            self.con.execute("UPDATE users SET failed=?, locked_until=? WHERE username=?",
                             (0 if locked else failed, locked, u))
            self.con.commit()
            self.log(u, "account locked" if locked else "login failed", detail="wrong password")
            raise AuthError("Invalid username or password." + (" Account locked for 15 minutes." if locked else ""))
        self.con.execute("UPDATE users SET failed=0, locked_until=0 WHERE username=?", (u,))
        self.con.commit()
        self.log(u, "login")
        return self.get_user(u)

    def set_password(self, by, username, new, must_change=False):
        u = username.strip().lower()
        p = sec.password_problem(new, u)
        if p:
            raise ValueError(p)
        self.con.execute("UPDATE users SET pw=?, must_change=?, failed=0, locked_until=0 WHERE username=?",
                         (sec.hash_password(new), int(must_change), u))
        self.con.commit()
        self.log(by, "password changed" if by == u else "password reset", detail=u)

    def change_own_password(self, username, current, new):
        r = self.get_user(username)
        if not r or not sec.verify_password(current, r["pw"]):
            raise ValueError("Current password is wrong.")
        if current == new:
            raise ValueError("Choose a different password.")
        self.set_password(r["username"], r["username"], new, False)

    def _active_admins(self):
        return self.con.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0]

    def update_user(self, by, username, role=None, active=None, unlock=False):
        r = self.get_user(username)
        if not r:
            raise ValueError("No such user.")
        removing_admin = r["role"] == "admin" and r["active"] and (
            (role is not None and role != "admin") or active is False)
        if removing_admin and self._active_admins() <= 1:
            raise ValueError("At least one active administrator must remain.")
        changes = []
        if role is not None and role in ROLES and role != r["role"]:
            self.con.execute("UPDATE users SET role=? WHERE username=?", (role, r["username"]))
            changes.append("role %s -> %s" % (r["role"], role))
        if active is not None and bool(active) != bool(r["active"]):
            self.con.execute("UPDATE users SET active=? WHERE username=?", (int(active), r["username"]))
            changes.append("enabled" if active else "disabled")
        if unlock:
            self.con.execute("UPDATE users SET failed=0, locked_until=0 WHERE username=?", (r["username"],))
            changes.append("unlocked")
        self.con.commit()
        if changes:
            self.log(by, "user updated", detail="%s: %s" % (r["username"], ", ".join(changes)))

    def record_consent(self, username, version):
        self.con.execute("UPDATE users SET consent_version=?, consent_ts=? WHERE username=?",
                         (version, time.time(), username))
        self.con.commit()
        self.log(username, "consent given", detail="notice version " + version)

    def withdraw_consent(self, username):
        self.con.execute("UPDATE users SET consent_version=NULL, consent_ts=NULL WHERE username=?", (username,))
        self.con.execute("UPDATE cases SET erasure_requested=1 WHERE owner=? AND deleted=0", (username,))
        self.con.commit()
        self.log(username, "consent withdrawn", detail="own cases flagged for erasure")

    # ---------- cases ----------
    @staticmethod
    def is_staff(user):
        return user["role"] in ("admin", "reviewer")

    def _row(self, cid):
        r = self.con.execute("SELECT * FROM cases WHERE id=? AND deleted=0", (cid,)).fetchone()
        if not r:
            raise KeyError("Case not found.")
        return r

    def _check_visible(self, user, r):
        if not self.is_staff(user) and r["owner"] != user["username"]:
            raise PermissionError("You do not have access to this case.")

    @staticmethod
    def _meta(r):
        return {"id": r["id"], "uid": r["uid"], "owner": r["owner"], "status": r["status"], "updated": r["updated"],
                "erasure_requested": bool(r["erasure_requested"])}

    def can_edit(self, user, meta):
        if self.is_staff(user):
            return meta["status"] != APPROVED
        return meta["owner"] == user["username"] and meta["status"] in CLIENT_EDITABLE

    def can_review(self, user, meta):
        return self.is_staff(user) and meta["status"] != APPROVED

    def list_cases(self, user):
        out = []
        for r in self.con.execute("SELECT * FROM cases WHERE deleted=0 ORDER BY updated DESC"):
            if self.is_staff(user) or r["owner"] == user["username"]:
                m = self._meta(r)
                m["name"] = self.dec(r["name_enc"])
                out.append(m)
        out.sort(key=lambda m: m["name"].lower())
        return out

    def create_case(self, user, name, data=None):
        name = name.strip() or "(unnamed)"
        data = data or {"client": {"name": name}}
        now = time.time()
        cur = self.con.execute("INSERT INTO cases (uid, owner, status, name_enc, data_enc, created, updated) VALUES (?,?,?,?,?,?,?)",
                               (str(uuid.uuid4()), user["username"], DRAFT, self.enc(name), self.enc(data), now, now))
        self.con.commit()
        self.log(user["username"], "case created", cur.lastrowid)
        return cur.lastrowid

    def load_case(self, user, cid):
        r = self._row(cid)
        self._check_visible(user, r)
        self.log(user["username"], "case opened", cid)
        return self.dec(r["data_enc"]), self._meta(r)

    def save_case(self, user, cid, data):
        r = self._row(cid)
        self._check_visible(user, r)
        meta = self._meta(r)
        old = self.dec(r["data_enc"])
        data = dict(data)
        data.pop("_meta", None)
        for k in SERVER_KEYS:
            if k in old:
                data[k] = old[k]
            else:
                data.pop(k, None)
        if not self.is_staff(user):          # clients never change the CA's review
            if "review" in old:
                data["review"] = old["review"]
            else:
                data.pop("review", None)
        fo, fn = _flat(old), _flat(data)
        changed = sorted(k for k in set(fo) | set(fn) if fo.get(k) != fn.get(k))
        if not changed:
            return []
        if not self.can_edit(user, meta):
            raise PermissionError("This case cannot be changed in its present status (%s)." % meta["status"])
        name = (data.get("client", {}).get("name") or "(unnamed)").strip()
        self.con.execute("UPDATE cases SET name_enc=?, data_enc=?, updated=? WHERE id=?",
                         (self.enc(name), self.enc(data), time.time(), cid))
        self.con.commit()
        sections = sorted({k.split(".")[0].split("[")[0] for k in changed})
        detail = "%d field(s) changed in %s: %s%s" % (len(changed), ", ".join(sections), ", ".join(changed[:12]),
                                                       " ..." if len(changed) > 12 else "")
        self.log(user["username"], "case edited", cid, detail)
        return changed

    def set_status(self, user, cid, new, note=""):
        r = self._row(cid)
        self._check_visible(user, r)
        cur = r["status"]
        allowed = TRANSITIONS["staff" if self.is_staff(user) else "client"]
        if (cur, new) not in allowed:
            raise ValueError("A case cannot move from '%s' to '%s' by your role." % (cur, new))
        data = self.dec(r["data_enc"])
        if new == APPROVED:
            probs = review_problems(data)
            if probs:
                raise ValueError("Cannot approve yet:\n- " + "\n- ".join(probs))
        data.setdefault("workflow", []).append({"ts": time.time(), "by": user["username"], "from": cur,
                                                "to": new, "note": note.strip()})
        self.con.execute("UPDATE cases SET status=?, data_enc=?, updated=? WHERE id=?",
                         (new, self.enc(data), time.time(), cid))
        self.con.commit()
        self.log(user["username"], "status changed", cid,
                 "%s -> %s%s" % (cur, new, "; note recorded" if note.strip() else ""))

    def delete_case(self, user, cid):
        if user["role"] != "admin":
            raise PermissionError("Only the administrator can delete cases.")
        self._row(cid)
        self.con.execute("UPDATE cases SET deleted=1, updated=? WHERE id=?", (time.time(), cid))
        self.con.commit()
        self.log(user["username"], "case deleted", cid, "moved to deleted cases; data kept until erased")

    def erasure_candidates(self):
        out = []
        for r in self.con.execute("SELECT * FROM cases WHERE deleted=1 OR (deleted=0 AND erasure_requested=1)"):
            out.append({"id": r["id"], "name": self.dec(r["name_enc"]), "owner": r["owner"],
                        "reason": "deleted" if r["deleted"] == 1 else "erasure requested by data principal"})
        return out

    def purge_case(self, user, cid):
        if user["role"] != "admin":
            raise PermissionError("Only the administrator can erase case data.")
        r = self.con.execute("SELECT * FROM cases WHERE id=? AND (deleted=1 OR erasure_requested=1)", (cid,)).fetchone()
        if not r:
            raise ValueError("Only deleted cases or cases with an erasure request can be erased.")
        self.con.execute("UPDATE cases SET name_enc=?, data_enc=?, deleted=2, updated=? WHERE id=?",
                         (self.enc("(erased)"), self.enc({}), time.time(), cid))
        self.con.commit()
        self.con.execute("VACUUM")
        self.log(user["username"], "case erased", cid, "personal and case data permanently erased")

    def export_user_data(self, user):
        cases = []
        for r in self.con.execute("SELECT * FROM cases WHERE owner=? AND deleted=0", (user["username"],)):
            cases.append({"name": self.dec(r["name_enc"]), "status": r["status"], "data": self.dec(r["data_enc"])})
        u = self.get_user(user["username"])
        self.log(user["username"], "personal data exported", detail="%d case(s)" % len(cases))
        return {"user": {k: u[k] for k in ("username", "full_name", "role", "consent_version", "consent_ts")},
                "cases": cases, "exported_at": time.time()}

    # ---------- case packages (exchange between client and CA office) ----------
    def export_package(self, user, cid, password, path):
        if len(password) < 8:
            raise ValueError("Package password must be at least 8 characters.")
        r = self._row(cid)
        self._check_visible(user, r)
        payload = {"uid": r["uid"], "name": self.dec(r["name_enc"]), "status": r["status"],
                   "data": self.dec(r["data_enc"]), "exported_by": user["username"],
                   "exported_role": user["role"], "ts": time.time()}
        salt = secrets.token_bytes(16)
        token = Fernet(sec.derive_key(password, salt)).encrypt(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"format": PKG_FORMAT, "salt": base64.b64encode(salt).decode(), "token": token.decode()}, f)
        self.log(user["username"], "case package exported", cid)

    def import_package(self, user, path, password):
        try:
            with open(path, encoding="utf-8") as f:
                outer = json.load(f)
            if outer.get("format") != PKG_FORMAT:
                raise ValueError
            key = sec.derive_key(password, base64.b64decode(outer["salt"]))
            payload = json.loads(Fernet(key).decrypt(outer["token"].encode()))
        except InvalidToken:
            raise ValueError("Wrong password, or the file has been altered.")
        except (ValueError, KeyError, OSError, json.JSONDecodeError):
            raise ValueError("This is not a valid case package.")
        data, name, status = payload["data"], payload["name"], payload["status"]
        if status not in STATUSES:
            raise ValueError("The package has an unknown status.")
        existing = self.con.execute("SELECT * FROM cases WHERE uid=?", (payload["uid"],)).fetchone()
        if self.is_staff(user):
            # The CA office keeps its own review, history and approval; a package cannot approve itself.
            old = self.dec(existing["data_enc"]) if existing else {}
            for k in ("review",) + SERVER_KEYS:
                if k in old:
                    data[k] = old[k]
                else:
                    data.pop(k, None)
            local = existing["status"] if existing else DRAFT
            status = SUBMITTED if local in (DRAFT, RETURNED, SUBMITTED) else local
            if status != local:
                data.setdefault("workflow", []).append({"ts": time.time(), "by": user["username"], "from": local,
                                                        "to": status, "note": "Received from client package"})
        elif existing and existing["owner"] != user["username"]:
            raise PermissionError("This package belongs to a case you do not own.")
        now = time.time()
        if existing:
            self.con.execute("UPDATE cases SET name_enc=?, data_enc=?, status=?, updated=?, deleted=0 WHERE id=?",
                             (self.enc(name), self.enc(data), status, now, existing["id"]))
            cid, how = existing["id"], "updated existing case"
        else:
            cur = self.con.execute("INSERT INTO cases (uid, owner, status, name_enc, data_enc, created, updated) VALUES (?,?,?,?,?,?,?)",
                                   (payload["uid"], user["username"], status, self.enc(name), self.enc(data), now, now))
            cid, how = cur.lastrowid, "new case"
        self.con.commit()
        self.log(user["username"], "case package imported", cid, "%s; status %s; sent by %s (%s)"
                 % (how, status, payload.get("exported_by", "?"), payload.get("exported_role", "?")))
        return cid

    def backup(self, user, dest):
        target = sqlite3.connect(dest)
        with target:
            self.con.backup(target)
        target.close()
        self.log(user["username"], "database backup made")
