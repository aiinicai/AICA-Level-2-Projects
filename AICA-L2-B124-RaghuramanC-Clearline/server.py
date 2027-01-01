"""Run the compliance workspace with Python 3.10 or newer."""
import argparse
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from getpass import getpass
from hashlib import pbkdf2_hmac, sha256
from hmac import compare_digest
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import sqlite3
from tempfile import TemporaryDirectory
from threading import Lock
from time import time
from urllib.parse import urlsplit, parse_qs
import webbrowser

ROOT = Path(__file__).resolve().parent
ROLES = ('administrator', 'manager', 'employee')
STATUSES = ["In Progress", "Closed"]
PRIORITIES = ["High", "Medium", "Low"]
PROGRAMS = ["SEZ", "STPI", "FTWZ"]
CLIENT_TYPES = ["SEZ", "STPI", "FTWZ"]
CATEGORIES = sorted(("EDF", "EDF CONDONATION", "LOA", "BLUT", "EDF CANCELLATION", "DTAP",
                     "MPR", "QPR", "SOFTEX",
                     "APR", "FLA", "DIRECTOR CHANGE", "EDPMS", "GST", "EXIT", "IEC AMENDMENT",
                     "NSTPI REGN", "POST APPROVAL", "OTHERS"))
SESSION_SECONDS = 8 * 60 * 60
PEOPLE = ["Ananya Rao", "Vikram Shah", "Meera Nair", "Rohan Desai", "Priya Menon",
          "Arjun Patel", "Neha Iyer", "Karthik Rao", "Divya Shah", "Amit Joshi",
          "Sneha Kapoor", "Nikhil Mehta", "Kavya Sharma", "Rahul Das", "Aditi Jain",
          "Sanjay Kumar", "Isha Gupta", "Varun Sethi", "Pooja Sen", "Dev Malhotra",
          "Riya Bose", "Aditya Singh", "Naina Roy", "Manish Verma", "Tara Bhat"]
CLIENTS = ("Aster Exports", "Northstar Systems", "Meridian Services", "Bluecrest Technologies",
           "Cedarline Logistics", "Saffron Digital", "Silverleaf Components", "Orchid Analytics",
           "Cobalt Engineering", "Riverstone Solutions")
SAMPLES = [
    ("Reconcile export invoice register", "SEZ", 0, -4, 1, 0),
    ("Review monthly compliance evidence", "STPI", 2, -1, 2, 0),
    ("Compile unit performance data", "SEZ", 1, 0, 1, 1),
    ("Verify pending inward remittances", "STPI", 3, 1, 0, 0),
    ("Update fixed asset movement register", "SEZ", 4, 2, 1, 1),
    ("Prepare export documentation pack", "STPI", 0, 3, 2, 1),
    ("Validate vendor declaration records", "SEZ", 5, 5, 0, 2),
    ("Archive approved submission evidence", "STPI", 1, 6, 3, 2),
    ("Review open reconciliation queries", "SEZ", 6, 8, 1, 1),
    ("Confirm document handover", "STPI", 7, 9, 3, 1),
]


def initialize(path, demo):
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE IF NOT EXISTS people (
                id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
                program TEXT NOT NULL, owner INTEGER REFERENCES people(id),
                due TEXT NOT NULL, status TEXT NOT NULL, priority TEXT NOT NULL,
                notes TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('manager', 'employee')),
                person INTEGER UNIQUE REFERENCES people(id), salt BLOB NOT NULL,
                password BLOB NOT NULL, temporary INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token BLOB PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(id),
                expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS action_notes (
                id INTEGER PRIMARY KEY, action INTEGER NOT NULL REFERENCES actions(id) ON DELETE CASCADE,
                author TEXT NOT NULL, created_at TEXT NOT NULL, body TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS action_notes_action ON action_notes(action, id);
            CREATE TABLE IF NOT EXISTS invitations (
                person INTEGER PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                role TEXT NOT NULL CHECK(role IN ('manager','employee')),
                code_hash BLOB NOT NULL, expires INTEGER NOT NULL,
                issued_by TEXT NOT NULL, issued_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS auth_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL,
                event TEXT NOT NULL, outcome TEXT NOT NULL,
                account_id INTEGER, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL,
                operation TEXT NOT NULL, record_type TEXT NOT NULL, record_id INTEGER,
                before_json TEXT, after_json TEXT, created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS action_owner_status ON actions(owner,status);
            CREATE INDEX IF NOT EXISTS auth_events_time ON auth_events(created_at);
            CREATE INDEX IF NOT EXISTS audit_record ON audit_events(record_type,record_id,id);
            CREATE TABLE IF NOT EXISTS password_resets (
                account INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
                requested_at TEXT NOT NULL, code_hash BLOB, expires INTEGER,
                issued_by TEXT, issued_at TEXT
            );
        """)
        db.execute("BEGIN IMMEDIATE")
        columns = {column[1] for column in db.execute("PRAGMA table_info(actions)")}
        if "revision" not in columns:
            db.execute("ALTER TABLE actions ADD COLUMN revision INTEGER NOT NULL DEFAULT 0")
        if "client" not in columns:
            db.execute("ALTER TABLE actions ADD COLUMN client INTEGER REFERENCES clients(id)")
        if "category" not in columns:
            db.execute("ALTER TABLE actions ADD COLUMN category TEXT NOT NULL DEFAULT ''")
        client_columns = {column[1] for column in db.execute("PRAGMA table_info(clients)")}
        if "type" not in client_columns:
            db.execute("ALTER TABLE clients ADD COLUMN type TEXT NOT NULL DEFAULT ''")
        if "location" not in client_columns:
            db.execute("ALTER TABLE clients ADD COLUMN location TEXT NOT NULL DEFAULT ''")
        person_columns = {column[1] for column in db.execute("PRAGMA table_info(people)")}
        if "email" not in person_columns:
            db.execute("ALTER TABLE people ADD COLUMN email TEXT COLLATE NOCASE")
        account_columns = {column[1] for column in db.execute("PRAGMA table_info(accounts)")}
        if "display_name" not in account_columns:
            db.execute("ALTER TABLE accounts ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")
        # v2.2 stored administrators as 'manager'. Migrate both role tables atomically,
        # preserving primary keys, invitation hashes, sessions and password resets.
        if "is_setup_admin" not in account_columns:
            db.execute("""CREATE TABLE accounts_v23 (
                id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('administrator','manager','employee')),
                person INTEGER UNIQUE REFERENCES people(id), salt BLOB NOT NULL,
                password BLOB NOT NULL, temporary INTEGER NOT NULL DEFAULT 0,
                display_name TEXT NOT NULL DEFAULT '',
                is_setup_admin INTEGER NOT NULL DEFAULT 0
            )""")
            db.execute("""INSERT INTO accounts_v23
                SELECT id,username,CASE role WHEN 'manager' THEN 'administrator' ELSE 'employee' END,
                       person,salt,password,temporary,display_name,CASE WHEN person IS NULL THEN 1 ELSE 0 END FROM accounts""")
            db.execute("DROP TABLE accounts")
            db.execute("ALTER TABLE accounts_v23 RENAME TO accounts")
            db.execute("""CREATE TABLE invitations_v23 (
                person INTEGER PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                role TEXT NOT NULL CHECK(role IN ('administrator','manager','employee')),
                code_hash BLOB NOT NULL, expires INTEGER NOT NULL,
                issued_by TEXT NOT NULL, issued_at TEXT NOT NULL
            )""")
            db.execute("""INSERT INTO invitations_v23 SELECT person,email,
                CASE role WHEN 'manager' THEN 'administrator' ELSE 'employee' END,
                code_hash,expires,issued_by,issued_at FROM invitations""")
            db.execute("DROP TABLE invitations")
            db.execute("ALTER TABLE invitations_v23 RENAME TO invitations")
        audit_columns = {column[1] for column in db.execute("PRAGMA table_info(audit_events)")}
        if "actor_name" not in audit_columns:
            db.execute("ALTER TABLE audit_events ADD COLUMN actor_name TEXT NOT NULL DEFAULT ''")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS people_email_unique ON people(email) WHERE email IS NOT NULL")
        # Preserve existing IDs; infer email only from an existing authorised email, never invent one.
        for person in db.execute("""SELECT people.id, COALESCE(invitations.email,accounts.username) AS login
                                    FROM people LEFT JOIN invitations ON invitations.person=people.id
                                    LEFT JOIN accounts ON accounts.person=people.id WHERE people.email IS NULL""").fetchall():
            try:
                email = email_for(person["login"])
                db.execute("UPDATE people SET email=? WHERE id=?", (email, person["id"]))
            except (ValueError, sqlite3.IntegrityError):
                pass  # Administrator must supply a real email for legacy records.
        ensure_setup_people(db)
        # Convert all known former statuses in place and record the migration, once.
        for row in db.execute("SELECT id,status FROM actions WHERE status IN ('Open','To do','In progress','In review','Done')").fetchall():
            before = task_snapshot(db, row["id"])
            status = "Closed" if row["status"] == "Done" else "In Progress"
            db.execute("UPDATE actions SET status=?,revision=revision+1 WHERE id=?", (status,row["id"]))
            audit_event(db, "System migration", "status_migration", "action", row["id"], before, task_snapshot(db,row["id"]))
        if demo and not db.execute("SELECT 1 FROM settings WHERE key='sample_clients_v2'").fetchone():
            db.executemany("INSERT OR IGNORE INTO clients(name) VALUES (?)", [(name,) for name in CLIENTS])
            db.execute("INSERT INTO settings(key,value) VALUES ('sample_clients_v2','1')")
        if demo and not db.execute("SELECT 1 FROM settings WHERE key='sample_client_details'").fetchone():
            locations = ["Mumbai", "Bengaluru", "Chennai", "Hyderabad", "Pune"]
            db.executemany("UPDATE clients SET type=?, location=? WHERE name=? AND type='' AND location=''",
                           [(CLIENT_TYPES[i % len(CLIENT_TYPES)], locations[i % len(locations)], name)
                            for i, name in enumerate(CLIENTS)])
            db.execute("INSERT INTO settings(key,value) VALUES ('sample_client_details','1')")
        if demo and not db.execute("SELECT 1 FROM people LIMIT 1").fetchone():
            db.executemany("INSERT INTO people(name,email) VALUES (?,?)",
                           ((name, f"staff{i+1}@example.test") for i, name in enumerate(PEOPLE)))
            client_ids = dict(db.execute("SELECT name,id FROM clients"))
            db.executemany(
                "INSERT INTO actions(title,program,owner,due,status,priority,notes,client,category) VALUES (?,?,?,?,?,?,?,?,?)",
                [(title, program, owner + 1, (date.today() + timedelta(days=offset)).isoformat(),
                  ["In Progress", "In Progress", "In Progress", "Closed"][status], PRIORITIES[priority], "",
                  client_ids.get(CLIENTS[index]), CATEGORIES[index])
                 for index, (title, program, owner, offset, status, priority) in enumerate(SAMPLES)],
            )


def ensure_setup_people(db):
    """Give every valid-email setup administrator a normal assignment owner ID."""
    for account_id, username, display_name in db.execute(
        "SELECT id,username,display_name FROM accounts WHERE is_setup_admin=1 AND person IS NULL"
    ).fetchall():
        try:
            email = email_for(username)
        except ValueError:
            continue  # Legacy non-email setup login remains disabled.
        if db.execute("SELECT 1 FROM people WHERE email=?", (email,)).fetchone():
            raise ValueError("Setup administrator email conflicts with an existing team member; contact support before migration.")
        name = display_name or email
        if db.execute("SELECT 1 FROM people WHERE name=?", (name,)).fetchone():
            name = f"{name} ({email})"
        suffix = 1
        base = name
        while db.execute("SELECT 1 FROM people WHERE name=?", (name,)).fetchone():
            suffix += 1
            name = f"{base} #{suffix}"
        person = db.execute("INSERT INTO people(name,email) VALUES (?,?)", (name,email)).lastrowid
        db.execute("UPDATE accounts SET person=? WHERE id=?", (person,account_id))


def username_for(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9@._+-]{1,119}", value.strip()):
        raise ValueError("Enter a valid username or work email.")
    return value.strip().lower()


def email_for(value):
    email = username_for(value)
    if not re.fullmatch(r"[a-z0-9][a-z0-9._+-]*@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}", email):
        raise ValueError("Enter a valid work email address.")
    return email


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def auth_event(db, email, event, outcome, account_id=None):
    db.execute("INSERT INTO auth_events(email,event,outcome,account_id,created_at) VALUES (?,?,?,?,?)",
               (email, event, outcome, account_id, timestamp()))


def audit_event(db, actor, operation, record_type, record_id=None, before=None, after=None):
    display = db.execute("""SELECT COALESCE(people.name,NULLIF(accounts.display_name,''),accounts.username)
        FROM accounts LEFT JOIN people ON people.id=accounts.person WHERE accounts.username=?""", (actor,)).fetchone()
    db.execute("""INSERT INTO audit_events(actor,operation,record_type,record_id,before_json,after_json,created_at,actor_name)
                  VALUES (?,?,?,?,?,?,?,?)""",
               (actor, operation, record_type, record_id,
                json.dumps(before, ensure_ascii=False) if before is not None else None,
                json.dumps(after, ensure_ascii=False) if after is not None else None, timestamp(),
                display[0] if display else actor))


def task_snapshot(db, action_id):
    row = db.execute("""SELECT actions.*,people.name AS owner_name,clients.name AS client_name
                        FROM actions LEFT JOIN people ON people.id=actions.owner
                        LEFT JOIN clients ON clients.id=actions.client WHERE actions.id=?""", (action_id,)).fetchone()
    return dict(row) if row else None


def task_history(db, action_id):
    """Convert persisted changes into readable, immutable task timeline entries."""
    labels = {"title":"Title", "program":"Program", "owner":"Assigned to", "due":"Due date",
              "status":"Status", "priority":"Criticality", "client":"Client", "category":"Category"}
    def label_value(snapshot, key):
        value = snapshot.get(key)
        if key in ("owner", "client"):
            if value is None:
                return "Unassigned" if key == "owner" else "No client"
            historical = snapshot.get(key+"_name")
            if historical:
                return historical
            table = "people" if key == "owner" else "clients"
            row = db.execute(f"SELECT name FROM {table} WHERE id=?", (value,)).fetchone()
            return row[0] if row else f"Former {key} #{value}"
        return str(value) if value not in (None, "") else "—"
    timeline = []
    for event in db.execute("""SELECT * FROM audit_events WHERE record_type='action' AND record_id=? ORDER BY id DESC""", (action_id,)):
        before = json.loads(event["before_json"]) if event["before_json"] else {}
        after = json.loads(event["after_json"]) if event["after_json"] else {}
        changes = []
        for field, label in labels.items():
            if field in after and before.get(field) != after.get(field):
                changes.append({"field": label, "from": label_value(before, field) if before else "—",
                                "to": label_value(after, field)})
        if after.get("added_note"):
            changes.append({"field": "Note added", "from": "", "to": after["added_note"]})
        timeline.append({"id": event["id"], "actor": event["actor"],
                         "actor_name": event["actor_name"] or event["actor"],
                         "created_at": event["created_at"], "operation": event["operation"], "changes": changes})
    return timeline


def password_digest(password, salt):
    return pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def password_fields(password):
    if not isinstance(password, str) or not 15 <= len(password) <= 128:
        raise ValueError("Use a password with 15 to 128 characters.")
    salt = secrets.token_bytes(16)
    return salt, password_digest(password, salt)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def reply(self, code, content, mime="application/json", cookie=None):
        raw = json.dumps(content).encode() if mime == "application/json" else content
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def connect(self):
        db = sqlite3.connect(self.server.database)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return closing(db)

    def session_key(self):
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            token = cookies.get("clearline_session")
        except CookieError:
            return None
        if token and re.fullmatch(r"[A-Za-z0-9_-]{43}", token.value):
            return sha256(token.value.encode()).digest()
        return None

    def account(self, db):
        if self.server.demo:
            return {"id": 0, "username": "demo-admin@example.test", "name": "Demo administrator", "role": "administrator", "person": None, "is_setup_admin": 0,
                    "temporary": 0}
        return db.execute(
            """SELECT accounts.id, username, accounts.person, salt, password, temporary,
                      COALESCE(people.name,NULLIF(accounts.display_name,''),accounts.username) AS name,
                      accounts.role,accounts.is_setup_admin
               FROM accounts JOIN sessions ON sessions.account = accounts.id
               LEFT JOIN people ON people.id=accounts.person
               WHERE instr(accounts.username,'@')>0 AND sessions.token = ? AND sessions.expires > ?
                 AND NOT EXISTS (SELECT 1 FROM invitations WHERE invitations.person=accounts.person)""",
            (self.session_key(), int(time())),
        ).fetchone()

    def session_cookie(self, token="", age=0):
        secure = "; Secure" if self.server.shared else ""
        return f"clearline_session={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict{secure}"

    def allow_attempt(self, name, kind):
        now = int(time())
        key = (kind, name)
        global_key = (kind, None)
        with self.server.login_lock:
            attempts = self.server.login_attempts
            for old in list(attempts):
                if attempts[old][0] <= now:
                    del attempts[old]
            expires, count = attempts.get(key, (now + 300, 0))
            global_expires, global_count = attempts.get(global_key, (now + 60, 0))
            if count >= 8 or global_count >= 90:
                return False
            attempts[key] = (expires, count + 1)
            attempts[global_key] = (global_expires, global_count + 1)
            return True

    def sign_in(self, db, data):
        try:
            username = email_for(data.get("username"))
        except ValueError:
            username = ""
        password = data.get("password")
        if not isinstance(password, str) or len(password) > 128:
            password = ""
        if not self.allow_attempt(username, "login"):
            auth_event(db, username, "sign_in", "rate_limited")
            return 429, {"error": "Too many sign-in attempts. Try again in a few minutes."}, None
        account = db.execute("""SELECT * FROM accounts WHERE username=?
            AND NOT EXISTS (SELECT 1 FROM invitations WHERE invitations.person=accounts.person)""", (username,)).fetchone()
        digest = password_digest(password, account["salt"] if account else self.server.dummy_salt)
        if not account or not compare_digest(digest, account["password"]):
            auth_event(db, username, "sign_in", "failed")
            return 401, {"error": "Email or password is incorrect, or the account is not activated."}, None
        with self.server.login_lock:
            self.server.login_attempts.pop(("login", username), None)
        result = self.start_session(db, account)
        auth_event(db, username, "sign_in", "success" if result[0] == 200 else "failed", account["id"])
        return result

    def sign_up(self, db, data):
        try:
            email = email_for(data.get("username"))
        except ValueError:
            email = ""
        if not self.allow_attempt(email, "signup"):
            auth_event(db, email, "sign_up", "rate_limited")
            return 429, {"error": "Too many registration attempts. Try again in a few minutes."}, None
        # The single-use invitation and password write are one transaction.
        db.execute("BEGIN IMMEDIATE")
        invitation = db.execute("SELECT * FROM invitations WHERE email=?", (email,)).fetchone()
        code = data.get("code")
        valid_code = isinstance(code, str) and len(code) <= 128
        if (not invitation or invitation["expires"] <= int(time()) or not valid_code or
            not compare_digest(sha256(code.strip().encode()).digest(), invitation["code_hash"])):
            auth_event(db, email, "sign_up", "failed")
            return 403, {"error": "Registration requires a valid email and invitation code issued by your administrator."}, None
        try:
            password = data.get("password")
            if password != data.get("confirm"):
                raise ValueError("Passwords do not match.")
            salt, digest = password_fields(password)
        except ValueError as error:
            auth_event(db, email, "sign_up", "failed")
            return 400, {"error": str(error)}, None
        existing = db.execute("SELECT id FROM accounts WHERE person=?", (invitation["person"],)).fetchone()
        if existing:
            account_id = existing["id"]
            db.execute("UPDATE accounts SET username=?,role=?,salt=?,password=?,temporary=0 WHERE id=?",
                       (email, invitation["role"], salt, digest, account_id))
            db.execute("DELETE FROM sessions WHERE account=?", (account_id,))
        else:
            account_id = db.execute("INSERT INTO accounts(username,role,person,salt,password) VALUES (?,?,?,?,?)",
                                    (email, invitation["role"], invitation["person"], salt, digest)).lastrowid
        db.execute("DELETE FROM invitations WHERE person=?", (invitation["person"],))
        db.execute("DELETE FROM password_resets WHERE account=?", (account_id,))
        auth_event(db, email, "sign_up", "success", account_id)
        return 200, {"ok": True}, None

    def request_password_reset(self, db, data):
        # Identical response for known and unknown emails avoids disclosing the user directory.
        try:
            email = email_for(data.get("username"))
        except ValueError:
            email = ""
        if not self.allow_attempt(email, "reset_request"):
            auth_event(db, email, "password_reset_request", "rate_limited")
            return 429, {"error": "Too many requests. Try again later."}, None
        db.execute("BEGIN IMMEDIATE")
        account = db.execute("""SELECT id FROM accounts WHERE username=? AND
                NOT EXISTS(SELECT 1 FROM invitations WHERE invitations.person=accounts.person)""", (email,)).fetchone()
        if account:
            db.execute("""INSERT INTO password_resets(account,requested_at) VALUES (?,?)
                          ON CONFLICT(account) DO UPDATE SET requested_at=excluded.requested_at""",
                       (account["id"], timestamp()))
        auth_event(db, email, "password_reset_request", "received", account["id"] if account else None)
        return 200, {"ok": True}, None

    def issue_reset_code(self, db, data, issuer):
        email = email_for(data.get("username"))
        target = db.execute("""SELECT id FROM accounts WHERE username=? AND
                NOT EXISTS(SELECT 1 FROM invitations WHERE invitations.person=accounts.person)""", (email,)).fetchone()
        if not target or target["id"] == issuer["id"]:
            raise ValueError("Choose an active account other than your own.")
        code = secrets.token_urlsafe(24)
        db.execute("""INSERT INTO password_resets(account,requested_at,code_hash,expires,issued_by,issued_at)
                      VALUES (?,?,?,?,?,?) ON CONFLICT(account) DO UPDATE SET code_hash=excluded.code_hash,
                      expires=excluded.expires,issued_by=excluded.issued_by,issued_at=excluded.issued_at""",
                   (target["id"],timestamp(),sha256(code.encode()).digest(),int(time())+30*60,issuer["username"],timestamp()))
        auth_event(db, email, "password_reset_code_issued", "success", target["id"])
        audit_event(db, issuer["username"], "issue_password_reset_code", "account", target["id"], after={"email":email})
        return code

    def reset_password(self, db, data):
        try:
            email = email_for(data.get("username"))
        except ValueError:
            email = ""
        if not self.allow_attempt(email, "password_reset"):
            auth_event(db, email, "password_reset", "rate_limited")
            return 429, {"error": "Too many attempts. Try again later."}, None
        db.execute("BEGIN IMMEDIATE")
        reset = db.execute("""SELECT accounts.id,password_resets.code_hash,password_resets.expires
                    FROM accounts JOIN password_resets ON password_resets.account=accounts.id
                    WHERE accounts.username=? AND NOT EXISTS(SELECT 1 FROM invitations WHERE invitations.person=accounts.person)""", (email,)).fetchone()
        code = data.get("code")
        if (not reset or not reset["code_hash"] or not reset["expires"] or reset["expires"] <= int(time())
            or not isinstance(code,str) or len(code)>128
            or not compare_digest(sha256(code.strip().encode()).digest(),reset["code_hash"])):
            auth_event(db,email,"password_reset","failed")
            return 403, {"error":"Invalid or expired reset code. Ask your administrator for a new code."}, None
        try:
            password=data.get("password")
            if password != data.get("confirm"):
                raise ValueError("Passwords do not match.")
            salt,digest=password_fields(password)
        except ValueError as error:
            auth_event(db,email,"password_reset","failed",reset["id"])
            return 400, {"error":str(error)}, None
        db.execute("UPDATE accounts SET salt=?,password=?,temporary=0 WHERE id=?", (salt,digest,reset["id"]))
        db.execute("DELETE FROM sessions WHERE account=?", (reset["id"],))
        db.execute("DELETE FROM password_resets WHERE account=?", (reset["id"],))
        auth_event(db,email,"password_reset","success",reset["id"])
        return 200, {"ok":True}, None

    def start_session(self, db, account):
        now = int(time())
        db.execute("DELETE FROM sessions WHERE expires <= ? OR token = ?", (now, self.session_key()))
        token = secrets.token_urlsafe(32)
        result = db.execute(
            """INSERT INTO sessions SELECT ?, id, ? FROM accounts
               WHERE id = ? AND password = ?
                 AND NOT EXISTS (SELECT 1 FROM invitations WHERE invitations.person=accounts.person)""",
            (sha256(token.encode()).digest(), now + SESSION_SECONDS, account["id"], account["password"]),
        )
        if not result.rowcount:
            return 401, {"error": "The password changed. Sign in again."}, None
        return 200, {"ok": True}, self.session_cookie(token, SESSION_SECONDS)

    def do_GET(self):
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                  "/style.css": ("style.css", "text/css; charset=utf-8"),
                  "/PLUS1.jpg": ("PLUS1.jpg", "image/jpeg")}
        if self.path in assets:
            filename, mime = assets[self.path]
            self.reply(200, (ROOT / filename).read_bytes(), mime)
        elif self.path == "/api/workspace":
            with self.connect() as db:
                db.execute("BEGIN")
                account = self.account(db)
                if account is None:
                    self.reply(401, {"error": "Sign in to open the workspace.", "pilot": self.server.pilot})
                    return
                user = {key: account[key] for key in ("username", "name", "role", "temporary", "person", "is_setup_admin")}
                if account["temporary"]:
                    self.reply(200, {"user": user, "demo": False})
                    return
                actions = db.execute("SELECT * FROM actions ORDER BY due, id")
                clients = db.execute("SELECT * FROM clients ORDER BY name")
                notes = db.execute("SELECT * FROM action_notes ORDER BY id")
                if account["role"] == "administrator":
                    people = db.execute("""SELECT people.*, COALESCE(people.email,invitations.email,accounts.username) AS username,
                                           CASE WHEN password_resets.account IS NOT NULL AND (password_resets.expires IS NULL OR password_resets.expires<=strftime('%s','now')+0) THEN 1 ELSE 0 END AS reset_requested,
                                           CASE WHEN password_resets.expires>strftime('%s','now')+0 THEN 1 ELSE 0 END AS reset_issued,
                                           COALESCE(invitations.role,accounts.role,'employee') AS role,
                                           COALESCE(accounts.is_setup_admin,0) AS is_setup_admin,
                                           CASE WHEN invitations.person IS NOT NULL THEN 'Invited'
                                                WHEN people.email IS NULL THEN 'Email required'
                                                WHEN accounts.id IS NOT NULL AND accounts.username=people.email THEN 'Active'
                                                ELSE 'Not registered' END AS account_status
                                           FROM people LEFT JOIN accounts ON accounts.person = people.id
                                           LEFT JOIN invitations ON invitations.person = people.id
                                           LEFT JOIN password_resets ON password_resets.account=accounts.id ORDER BY people.name""")
                else:
                    # Shared task register; do not send account emails or authentication details.
                    people = db.execute("SELECT id,name FROM people ORDER BY name")
                actions = [dict(row) for row in actions]
                history = {}
                for note in notes:
                    history.setdefault(note["action"], []).append(dict(note))
                for action in actions:
                    action["history"] = history.get(action["id"], [])
                    action["task_id"] = f"ACT-{action['id']:03d}"
                people = [dict(row) for row in people]
                clients = [dict(row) for row in clients]
                setup_accounts = []
                if account["role"] == "administrator" and not self.server.demo:
                    setup_accounts = [dict(row) for row in db.execute(
                        """SELECT accounts.id,username,COALESCE(NULLIF(display_name,''),username) AS name,
                        CASE WHEN password_resets.account IS NOT NULL AND (password_resets.expires IS NULL OR password_resets.expires<=strftime('%s','now')+0) THEN 1 ELSE 0 END AS reset_requested
                        FROM accounts LEFT JOIN password_resets ON password_resets.account=accounts.id
                        WHERE person IS NULL AND accounts.id<>? ORDER BY username""",
                        (account["id"],),
                    )]
                # Every roster member, including setup administrators, can receive assignments.
                assignable_people = [dict(row) for row in db.execute("SELECT id,name FROM people ORDER BY name")]
                assignable_clients = [dict(row) for row in db.execute("SELECT id,name FROM clients ORDER BY name")]
                setting = db.execute("SELECT value FROM settings WHERE key='workspace_name'").fetchone()
            self.reply(200, dict(actions=actions, people=people, demo=self.server.demo, user=user,
                                 clients=clients, setupAccounts=setup_accounts, categories=CATEGORIES,
                                 assignablePeople=assignable_people, assignableClients=assignable_clients,
                                 clientTypes=CLIENT_TYPES, statuses=STATUSES,
                                 workspaceName=setting["value"] if setting else "Compliance team",
                                 today=date.today().isoformat()))
        elif urlsplit(self.path).path == "/api/task-history":
            try:
                action_id = int(parse_qs(urlsplit(self.path).query).get("id", [""])[0])
                if not 0 < action_id < 2**63:
                    raise ValueError()
            except ValueError:
                self.reply(400, {"error":"Invalid task ID."})
                return
            with self.connect() as db:
                db.execute("BEGIN")
                account = self.account(db)
                if not account or account["temporary"]:
                    self.reply(401, {"error":"Sign in to view task history."})
                    return
                action = db.execute("SELECT owner,status FROM actions WHERE id=?", (action_id,)).fetchone()
                if not action:
                    self.reply(404, {"error":"Task history is not available."})
                    return
                self.reply(200, {"events":task_history(db, action_id)})
        elif self.path == "/api/audit":
            with self.connect() as db:
                account = self.account(db)
                if not account or account["temporary"] or account["role"] != "administrator":
                    self.reply(403, {"error": "Administrator access required."})
                    return
                self.reply(200, {"auth": [dict(row) for row in db.execute("SELECT * FROM auth_events ORDER BY id DESC LIMIT 500")],
                                 "changes": [dict(row) for row in db.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT 500")]})
        else:
            self.reply(404, {"error": "Page not found."})

    def do_POST(self):
        try:
            if self.headers.get("Origin") != self.server.origin:
                self.reply(403, {"error": "Open the workspace at its configured address."})
                return
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Expected a JSON request.")
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 32768:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Invalid request.")
            with self.connect() as db, db:
                result = self.write_request(db, data)
            code, body, cookie = result
            self.reply(code, body, cookie=cookie)
        except ValueError as error:
            self.reply(400, {"error": str(error)})
        except sqlite3.IntegrityError:
            self.reply(409, {"error": "The name or email is already in use, or the selected record is unavailable."})
        except sqlite3.OperationalError:
            self.reply(503, {"error": "The database is temporarily unavailable. Please retry."})

    def write_request(self, db, data):
        if self.path == "/api/pilot-login" and self.server.pilot:
            username = data.get("username")
            if username not in ("pilot-admin@example.test", "staff2@example.test", "staff1@example.test"):
                raise ValueError("Choose a test role.")
            account = db.execute("SELECT * FROM accounts WHERE username=?", (username,)).fetchone()
            if account:
                result = self.start_session(db, account)
                auth_event(db, username, "sign_in", "success" if result[0] == 200 else "failed", account["id"])
                return result
            return 404, {"error": "That test account is unavailable. Restart the standalone test."}, None
        if self.path == "/api/login" and not self.server.demo:
            return self.sign_in(db, data)
        if self.path == "/api/signup" and not self.server.demo:
            return self.sign_up(db, data)
        if self.path == "/api/forgot-password" and not self.server.demo:
            return self.request_password_reset(db, data)
        if self.path == "/api/reset-password" and not self.server.demo:
            return self.reset_password(db, data)
        db.execute("BEGIN IMMEDIATE")
        account = self.account(db)
        if not account:
            return 401, {"error": "Your session ended. Sign in again."}, None
        if self.path == "/api/logout" and not self.server.demo:
            auth_event(db, account["username"], "sign_out", "success", account["id"])
            db.execute("DELETE FROM sessions WHERE token=?", (self.session_key(),))
            return 200, {"ok": True}, self.session_cookie()
        if self.path == "/api/password" and not self.server.demo:
            current = self.field(data, "current password", 128, trim=False)
            if not compare_digest(password_digest(current, account["salt"]), account["password"]):
                return 400, {"error": "Current password is incorrect."}, None
            password = data.get("password")
            if password == current:
                raise ValueError("Choose a different password.")
            salt, digest = password_fields(password)
            db.execute("UPDATE accounts SET salt=?, password=?, temporary=0 WHERE id=?", (salt, digest, account["id"]))
            db.execute("DELETE FROM password_resets WHERE account=?", (account["id"],))
            auth_event(db, account["username"], "password_change", "success", account["id"])
            db.execute("DELETE FROM sessions WHERE account=?", (account["id"],))
            return 200, {"ok": True}, self.session_cookie()
        if account["temporary"]:
            return 403, {"error": "Change your temporary password before opening the workspace."}, None
        administrator = account["role"] == "administrator"
        result = {"ok": True}
        if self.path == "/api/profile" and administrator and account["is_setup_admin"] and not self.server.demo:
            name=self.field(data,"name",80)
            db.execute("UPDATE accounts SET display_name=? WHERE id=?", (name, account["id"]))
            db.execute("UPDATE people SET name=? WHERE id=?", (name, account["person"]))
            audit_event(db,account["username"],"update_profile","account",account["id"],{"name":account["name"]},{"name":name})
        elif self.path == "/api/people" and administrator:
            name = self.field(data, "name", 80)
            email = email_for(data.get("email"))
            if db.execute("SELECT 1 FROM people WHERE email=?", (email,)).fetchone() or db.execute("SELECT 1 FROM accounts WHERE username=?", (email,)).fetchone() or db.execute("SELECT 1 FROM invitations WHERE email=?", (email,)).fetchone():
                raise ValueError("This email is already authorised or registered.")
            member_id = db.execute("INSERT INTO people(name,email) VALUES (?,?)", (name,email)).lastrowid
            audit_event(db, account["username"], "create", "employee", member_id, after={"name": name,"email":email})
            result["person"] = member_id
            if not self.server.demo:
                result["invitationCode"] = self.issue_account(db, {"person":member_id,"username":email,"role":data.get("role","employee")}, account)
        elif self.path == "/api/issue-reset" and administrator and not self.server.demo:
            result["resetCode"] = self.issue_reset_code(db,data,account)
        elif self.path == "/api/role" and administrator and not self.server.demo:
            person, role = data.get("person"), data.get("role")
            if type(person) is not int or role not in ROLES:
                raise ValueError("Choose a team member and a valid role.")
            target = db.execute("""SELECT id,role,is_setup_admin FROM accounts WHERE person=?
                AND NOT EXISTS (SELECT 1 FROM invitations WHERE invitations.person=accounts.person)""", (person,)).fetchone()
            if not target or target["id"] == account["id"] or target["is_setup_admin"]:
                raise ValueError("Choose another registered non-setup team member.")
            db.execute("UPDATE accounts SET role=? WHERE id=?", (role,target["id"]))
            db.execute("DELETE FROM sessions WHERE account=?", (target["id"],))
            audit_event(db, account["username"], "role_change", "employee", person,
                        {"role":target["role"]}, {"role":role})
        elif self.path == "/api/accounts" and administrator and not self.server.demo:
            result["invitationCode"] = self.issue_account(db, data, account)
        elif self.path == "/api/clients" and administrator:
            name = self.field(data, "name", 120)
            location = self.field(data, "location", 120)
            client_type = data.get("type")
            if client_type not in CLIENT_TYPES:
                raise ValueError("Choose SEZ, STPI, or FTWZ as the client type.")
            client_id = data.get("id")
            if client_id is None:
                client_id = db.execute("INSERT INTO clients(name,type,location) VALUES (?,?,?)", (name, client_type, location)).lastrowid
                audit_event(db, account["username"], "create", "client", client_id, after={"name": name, "type": client_type, "location": location})
            elif type(client_id) is int and 0 < client_id < 2**63:
                previous = db.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone()
                updated = db.execute("UPDATE clients SET name=?,type=?,location=? WHERE id=?",
                                     (name, client_type, location, client_id))
                if not updated.rowcount:
                    raise ValueError("This client is no longer available.")
                audit_event(db, account["username"], "update", "client", client_id, dict(previous),
                            {"name": name, "type": client_type, "location": location})
            else:
                raise ValueError("Choose a client to edit.")
        elif self.path == "/api/settings" and administrator:
            name = self.field(data, "workspace name", 80)
            previous = db.execute("SELECT value FROM settings WHERE key='workspace_name'").fetchone()
            db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('workspace_name',?)", (name,))
            audit_event(db, account["username"], "update", "settings", before={"name": previous[0]} if previous else None, after={"name": name})
        elif self.path == "/api/delete" and administrator:
            self.delete_record(db, data, account)
        elif self.path == "/api/actions":
            if administrator or account["role"] == "manager" or data.get("id") is None:
                if data.get("id") is None and not administrator and (data.get("status") == "Closed" or not account["person"]):
                    raise ValueError("Create the action as In Progress, then the assigned user can close it.")
                result["id"] = self.save_action(db, data, account["username"])
            else:
                # Existing tasks can be edited only by the current owner, while open.
                result["id"] = self.update_assigned_action(db, data, account["person"], account["username"])
            result["task_id"] = f"ACT-{result['id']:03d}"
        else:
            return 403, {"error": "You don't have permission to make that change."}, None
        return 200, result, None

    def delete_record(self, db, data, account):
        record_id, kind = data.get("id"), data.get("kind")
        if type(record_id) is not int or not 0 < record_id < 2**63:
            raise ValueError("Choose a record to delete.")
        previous = None
        if kind == "action":
            previous = task_snapshot(db, record_id)
            result = db.execute("DELETE FROM actions WHERE id=? AND revision=?", (record_id, self.revision(data)))
        elif kind == "client":
            row = db.execute("SELECT * FROM clients WHERE id=?", (record_id,)).fetchone()
            previous = dict(row) if row else None
            linked = [task_snapshot(db,r[0]) for r in db.execute("SELECT id FROM actions WHERE client=?", (record_id,))]
            db.execute("UPDATE actions SET client=NULL, revision=revision+1 WHERE client=?", (record_id,))
            for task in linked:
                audit_event(db, account["username"], "unlink_client", "action", task["id"], task, task_snapshot(db, task["id"]))
            result = db.execute("DELETE FROM clients WHERE id=?", (record_id,))
        elif kind == "person":
            row = db.execute("SELECT id,name FROM people WHERE id=?", (record_id,)).fetchone()
            previous = dict(row) if row else None
            login = db.execute("SELECT id FROM accounts WHERE person=?", (record_id,)).fetchone()
            if login:
                if login["id"] == account["id"]:
                    raise ValueError("You cannot delete your own account.")
                db.execute("DELETE FROM sessions WHERE account=?", (login["id"],))
                db.execute("DELETE FROM password_resets WHERE account=?", (login["id"],))
                db.execute("DELETE FROM accounts WHERE id=?", (login["id"],))
            db.execute("DELETE FROM invitations WHERE person=?", (record_id,))
            linked = [task_snapshot(db,r[0]) for r in db.execute("SELECT id FROM actions WHERE owner=?", (record_id,))]
            db.execute("UPDATE actions SET owner=NULL, revision=revision+1 WHERE owner=?", (record_id,))
            for task in linked:
                audit_event(db, account["username"], "unlink_owner", "action", task["id"], task, task_snapshot(db, task["id"]))
            result = db.execute("DELETE FROM people WHERE id=?", (record_id,))
        elif kind == "account" and record_id != account["id"]:
            db.execute("DELETE FROM sessions WHERE account=? AND EXISTS (SELECT 1 FROM accounts WHERE id=? AND person IS NULL)",
                       (record_id, record_id))
            db.execute("DELETE FROM password_resets WHERE account=? AND EXISTS(SELECT 1 FROM accounts WHERE id=? AND person IS NULL)", (record_id,record_id))
            result = db.execute("DELETE FROM accounts WHERE id=? AND person IS NULL", (record_id,))
        else:
            raise ValueError("This record cannot be deleted.")
        if not result.rowcount:
            raise ValueError("The record changed or is unavailable. Refresh and try again.")
        audit_event(db, account["username"], "delete", kind, record_id, before=previous)

    def issue_account(self, db, data, current_account):
        person = data.get("person")
        if type(person) is not int or not db.execute("SELECT 1 FROM people WHERE id=?", (person,)).fetchone():
            raise ValueError("Choose a team member.")
        email = email_for(data.get("username"))
        existing = db.execute("SELECT id,role,username,is_setup_admin FROM accounts WHERE person=?", (person,)).fetchone()
        if existing and existing["id"] == current_account["id"]:
            raise ValueError("Use Change password to update your own login.")
        if existing and existing["is_setup_admin"]:
            raise ValueError("Use password recovery for setup administrators.")
        pending = db.execute("SELECT role FROM invitations WHERE person=?", (person,)).fetchone()
        role = data.get("role", pending["role"] if pending else existing["role"] if existing else "employee")
        if role not in ROLES:
            raise ValueError("Choose Administrator, Power user or User.")
        if db.execute("SELECT 1 FROM accounts WHERE username=? AND (person IS NULL OR person<>?)", (email, person)).fetchone():
            raise ValueError("This email is already registered to another user.")
        if db.execute("SELECT 1 FROM invitations WHERE email=? AND person<>?", (email, person)).fetchone() or db.execute("SELECT 1 FROM people WHERE email=? AND id<>?", (email,person)).fetchone():
            raise ValueError("This email is already authorised for another user.")
        db.execute("UPDATE people SET email=? WHERE id=?", (email,person))
        code = secrets.token_urlsafe(24)
        db.execute("""INSERT INTO invitations(person,email,role,code_hash,expires,issued_by,issued_at) VALUES (?,?,?,?,?,?,?)
                    ON CONFLICT(person) DO UPDATE SET email=excluded.email,role=excluded.role,code_hash=excluded.code_hash,
                    expires=excluded.expires,issued_by=excluded.issued_by,issued_at=excluded.issued_at""",
                   (person, email, role, sha256(code.encode()).digest(), int(time())+7*86400,
                    current_account["username"], timestamp()))
        if existing:
            db.execute("DELETE FROM sessions WHERE account=?", (existing["id"],))
            db.execute("DELETE FROM password_resets WHERE account=?", (existing["id"],))
        auth_event(db, email, "invitation_issued", "success")
        audit_event(db, current_account["username"], "invite", "employee", person, after={"email": email, "role": role})
        return code

    @staticmethod
    def field(data, key, limit, required=True, trim=True):
        value = data.get(key, "")
        if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
            raise ValueError(f"Enter a valid {key} (up to {limit} characters).")
        return value.strip() if trim else value

    @staticmethod
    def revision(data):
        revision = data.get("revision")
        if type(revision) is not int or not 0 <= revision < 2**63:
            raise ValueError("Refresh the workspace before saving this action.")
        return revision

    def append_note(self, db, action_id, author, note):
        if note:
            db.execute("INSERT INTO action_notes(action,author,created_at,body) VALUES (?,?,?,?)",
                       (action_id, author, datetime.now(timezone.utc).isoformat(timespec="seconds"), note))

    def update_assigned_action(self, db, data, person, author):
        action_id = data.get("id")
        if type(action_id) is not int or not 0 < action_id < 2**63 or not person:
            raise ValueError("Choose one of your assigned actions.")
        previous = task_snapshot(db, action_id)
        if not previous or previous["owner"] != person or previous["status"] == "Closed":
            raise ValueError("This open assignment is unavailable to you.")
        # Staff may edit or reassign their own pending task only.
        owner = data.get("owner", person)
        if owner is None or (owner != person and data.get("status") == "Closed"):
            raise ValueError("Select an owner and reassign separately from closing the task.")
        editable = {key: data.get(key, previous[key]) for key in ("title", "program", "due", "status", "priority", "client", "category")}
        editable.update(id=action_id, owner=owner, revision=data.get("revision"), note=data.get("note", ""))
        return self.save_action(db, editable, author)

    def save_action(self, db, data, author):
        title = self.field(data, "title", 180)
        creating = data.get("id") is None
        note = self.field(data, "note", 4000, required=creating)
        due = self.field(data, "due", 10)
        try:
            if date.fromisoformat(due).isoformat() != due:
                raise ValueError()
        except ValueError:
            raise ValueError("Enter a valid due date.") from None
        program, status, priority = (data.get(key) for key in ("program", "status", "priority"))
        if program not in PROGRAMS or status not in STATUSES or priority not in PRIORITIES:
            raise ValueError("Choose a program, status and priority.")
        owner, action_id, client = data.get("owner"), data.get("id"), data.get("client")
        if creating and (owner is None or client is None):
            raise ValueError("Select an owner and a client for the new action.")
        for value in (owner, action_id, client):
            if value is not None and (type(value) is not int or not 0 < value < 2**63):
                raise ValueError("Invalid action or owner.")
        category = data.get("category")
        if category not in CATEGORIES:
            raise ValueError("Choose a task category.")
        if owner is not None and not db.execute("SELECT 1 FROM people WHERE id=?", (owner,)).fetchone():
            raise ValueError("Choose an available owner.")
        if client is not None and not db.execute("SELECT 1 FROM clients WHERE id=?", (client,)).fetchone():
            raise ValueError("Choose an available client.")
        previous = task_snapshot(db, action_id) if action_id is not None else None
        values = (title, program, owner, due, status, priority, client, category)
        if action_id is None:
            created = db.execute(
                "INSERT INTO actions(title,program,owner,due,status,priority,client,category,notes) VALUES (?,?,?,?,?,?,?,?,'')",
                values,
            )
            action_id = created.lastrowid
        else:
            result = db.execute(
                """UPDATE actions SET title=?,program=?,owner=?,due=?,status=?,priority=?,client=?,category=?,revision=revision+1
                   WHERE id=? AND revision=?""",
                (*values, action_id, self.revision(data)),
            )
            if not result.rowcount:
                raise ValueError("This action changed or is unavailable. Refresh the workspace and try again.")
        self.append_note(db, action_id, author, note)
        after = task_snapshot(db, action_id)
        if note:
            after["added_note"] = note
        audit_event(db, author, "create" if creating else "update", "action", action_id, previous, after)
        return action_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="Open a workspace with fictional sample data.")
    mode.add_argument("--pilot", action="store_true", help="Try all three roles locally with temporary sample data.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--database", type=Path, help="Live local database path (outside cloud-sync folders).")
    parser.add_argument("--open", action="store_true", help="Open the workspace in your browser.")
    parser.add_argument("--shared-url", help="Public HTTPS origin of the reverse proxy, such as https://clearline.example.com")
    parser.add_argument("--administrator", metavar="EMAIL", help="Create or reset an administrator account, then exit.")
    parser.add_argument("--setup-admin", action="store_true", help="Interactively create or reset an administrator account.")
    args = parser.parse_args()
    if args.pilot and (args.administrator or args.setup_admin or args.shared_url):
        parser.error("--pilot runs locally with its own generated test accounts.")
    pilot = TemporaryDirectory() if args.pilot else None
    if args.database and (args.demo or args.pilot):
        parser.error("--database can only be used in live mode.")
    database = args.database.resolve() if args.database else ROOT / ("demo.sqlite3" if args.demo else "workspace.sqlite3")
    database.parent.mkdir(parents=True, exist_ok=True)
    if pilot:
        database = Path(pilot.name) / "pilot.sqlite3"
    initialize(database, args.demo or args.pilot)
    if args.administrator or args.setup_admin:
        if args.demo:
            parser.error("Account setup is available in the live workspace.")
        try:
            username = email_for(args.administrator or input("Administrator work email: "))
            display_name = input("Administrator full name: ").strip()
            if not display_name or len(display_name)>80:
                raise ValueError("Enter a full name of up to 80 characters.")
            password = getpass("Administrator password (minimum 15 characters): ")
            if password != getpass("Confirm password: "):
                raise ValueError("Passwords do not match.")
            salt, digest = password_fields(password)
            with closing(sqlite3.connect(database)) as db, db:
                account = db.execute("SELECT id, person, is_setup_admin FROM accounts WHERE username=?", (username,)).fetchone()
                if not account and (db.execute("SELECT 1 FROM invitations WHERE email=?", (username,)).fetchone() or db.execute("SELECT 1 FROM people WHERE email=?", (username,)).fetchone()):
                    raise ValueError("That email belongs to a team member.")
                if account and not account[2]:
                    raise ValueError("That username belongs to a team member. Use a separate setup account.")
                if account:
                    db.execute("UPDATE accounts SET salt=?, password=?, display_name=?,temporary=0 WHERE id=?", (salt, digest, display_name, account[0]))
                    if account[1] is not None:
                        db.execute("UPDATE people SET name=? WHERE id=?", (display_name,account[1]))
                    db.execute("DELETE FROM sessions WHERE account=?", (account[0],))
                    db.execute("DELETE FROM password_resets WHERE account=?", (account[0],))
                else:
                    db.execute("INSERT INTO accounts(username,role,salt,password,display_name,is_setup_admin) VALUES (?,'administrator',?,?,?,1)",
                               (username, salt, digest, display_name))
                ensure_setup_people(db)
                auth_event(db, username, "administrator_setup", "success")
        except ValueError as error:
            parser.error(str(error))
        print(f"Administrator account ready: {username}")
        raise SystemExit(0)
    if args.shared_url:
        url = urlsplit(args.shared_url)
        if args.demo or url.scheme != "https" or not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
            parser.error("--shared-url requires a live workspace and an HTTPS origin without a trailing slash.")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.database, server.demo, server.pilot = database, args.demo, args.pilot
        server.shared = bool(args.shared_url)
        server.origin = args.shared_url or f"http://127.0.0.1:{server.server_port}"
        server.login_lock = Lock()
        server.login_attempts = {}
        server.dummy_salt = secrets.token_bytes(16)
        print(f"Compliance workspace: {server.origin}", flush=True)
        if pilot:
            with closing(sqlite3.connect(database)) as db, db:
                accounts = [("pilot-admin@example.test", "administrator", None, "Pilot Administrator"), ("staff2@example.test", "manager", 2, PEOPLE[1]), ("staff1@example.test", "employee", 1, PEOPLE[0])]
                for username, role, person, name in accounts:
                    password = secrets.token_urlsafe(18)
                    db.execute("INSERT INTO accounts(username,role,person,salt,password,display_name,is_setup_admin) VALUES (?,?,?,?,?,?,?)",
                               (username, role, person, *password_fields(password),name,int(person is None)))
                    print(f"{username}: {password}", flush=True)
                ensure_setup_people(db)
            print("Pilot data is temporary. Close this window to end the pilot.", flush=True)
        if args.open:
            webbrowser.open(server.origin)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
