"""NDA Practice ERP: proprietary tool of Naval Dewangan & Associates, Chartered Accountants.
Made by CA Naval Dewangan.

Run:  python app.py              (this computer only)
      python app.py --network    (also reachable from the office network)
"""
import csv
import io
import json
import os
import re
import secrets
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from datetime import date, datetime, timedelta, timezone

from flask import Flask, g, jsonify, request, send_file, send_from_directory, session
from openpyxl import load_workbook
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import billing
import compliance
import db
import drafting
import insights
import registers
import rules
import samples
from core import Problem, admin_required, body, clean, current_user, firm, get_client, iso, login_required, note, workbook

db.init()
key_file = db.DATA_DIR / "secret.key"
if not key_file.exists():
    key_file.write_text(secrets.token_hex(32))

app = Flask(__name__, static_folder="static")
app.config.update(SECRET_KEY=key_file.read_text(), MAX_CONTENT_LENGTH=5 * 1024 * 1024,
                  SESSION_COOKIE_NAME="nda_practice_erp_demo",  # separate from any other Flask app on this computer
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                  SESSION_COOKIE_SECURE=os.environ.get("NDA_HTTPS") == "1",
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=12))
app.json.sort_keys = False
for module in (compliance, billing, registers, insights, drafting):
    app.register_blueprint(module.bp)

CLIENT_FIELDS = ["name", "entity_type", "pan", "gstin", "contact_person", "phone", "email", "city",
                 "services", "assigned_to", "tax_audit", "status", "notes"]
TASK_FIELDS = ["client_id", "title", "category", "assigned_to", "due_date", "priority", "status", "notes"]
STATUSES = ["Pending", "In progress", "Waiting on client", "Done"]
MAX_ROWS = 5000
failed_logins = {}


@app.errorhandler(Problem)
def on_problem(e):
    return jsonify(error=str(e)), e.code


@app.errorhandler(rules.DataError)
def on_data_error(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(Exception)
def on_error(e):
    if isinstance(e, HTTPException):
        return jsonify(error=e.description), e.code
    app.logger.exception("Unexpected error")
    return jsonify(error="Something went wrong. See the black server window for details."), 500


@app.before_request
def csrf_guard():
    # Writes must come from our own page: browsers cannot add this header cross-site.
    if request.method not in ("GET", "HEAD") and request.headers.get("X-Requested-With") != "nda":
        return jsonify(error="Request refused."), 403


def log_activity(response):
    """One line for every change that succeeded: who, what and when."""
    if request.method == "GET" or response.status_code >= 400 or not session.get("uid"):
        return
    user = current_user()
    text = g.get("note") or f"{request.method} {request.path.removeprefix('/api/')}"
    db.execute("INSERT INTO activity(person,action) VALUES(?,?)", (user["name"] if user else "", text))


@app.after_request
def headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        log_activity(response)
    return response


# ---------- Pages and sign-in ----------
@app.get("/")
def index():
    return send_from_directory("static", "index.html")


def can_set_up():
    local = request.remote_addr in ("127.0.0.1", "::1") and "X-Forwarded-For" not in request.headers
    return local or bool(os.environ.get("NDA_SETUP_CODE"))


@app.get("/api/session")
def get_session():
    needs_setup = not db.one("SELECT 1 FROM users")
    return jsonify(user=current_user(), needs_setup=needs_setup, can_set_up=can_set_up(),
                   needs_code=bool(os.environ.get("NDA_SETUP_CODE")), firm=firm())


def create_user(data, role):
    username, name, password = clean(data.get("username"), 40), clean(data.get("name"), 80), str(data.get("password") or "")
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,40}", username):
        raise Problem("Username: 3 or more letters, numbers, dot, dash or underscore.")
    if not name:
        raise Problem("Enter the person's name.")
    if len(password) < 8:
        raise Problem("Password must have at least 8 characters.")
    try:
        return db.execute("INSERT INTO users(username,name,password_hash,role) VALUES(?,?,?,?)",
                          (username, name, generate_password_hash(password), role))
    except sqlite3.IntegrityError:
        raise Problem("That username already exists.")


@app.post("/api/setup")
def setup():
    data = body()
    if db.one("SELECT 1 FROM users"):
        raise Problem("Setup is already complete.", 403)
    if not can_set_up():
        raise Problem("Create the first account on the server computer itself.", 403)
    code = os.environ.get("NDA_SETUP_CODE")
    if code and not secrets.compare_digest(str(data.get("code") or "").encode(), code.encode()):
        raise Problem("Wrong setup code.", 403)
    session["uid"] = create_user(data, "admin")
    return jsonify(ok=True)


@app.post("/api/login")
def login():
    data = body()
    ip = request.remote_addr
    count, since = failed_logins.get(ip, (0, 0))
    if count >= 5 and time.time() - since < 60:
        raise Problem("Too many attempts. Wait one minute.", 429)
    user = db.one("SELECT * FROM users WHERE username=?", (clean(data.get("username")),))
    if not user or not check_password_hash(user["password_hash"], str(data.get("password") or "")):
        failed_logins[ip] = (count + 1 if time.time() - since < 60 else 1, time.time())
        raise Problem("Wrong username or password.", 401)
    failed_logins.pop(ip, None)
    session.clear()
    session.permanent = True
    session["uid"] = user["id"]
    return jsonify(ok=True)


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/team")
@login_required
def team():
    cost = ",cost_rate" if current_user()["role"] == "admin" else ""
    return jsonify(db.query(f"SELECT id,username,name,role{cost} FROM users ORDER BY name"))


@app.post("/api/team")
@admin_required
def add_member():
    data = body()
    create_user(data, "admin" if data.get("role") == "admin" else "staff")
    return jsonify(ok=True)


# The proprietor is stored with the role "admin" (full rights).
@app.put("/api/team/<int:uid>")
@admin_required
def change_role(uid):
    role = body().get("role")
    if role not in ("admin", "staff"):
        raise Problem("Unknown role.")
    if uid == current_user()["id"]:
        raise Problem("You cannot change your own role.")
    db.execute("UPDATE users SET role=? WHERE id=?", (role, uid))
    return jsonify(ok=True)


@app.delete("/api/team/<int:uid>")
@admin_required
def remove_member(uid):
    if db.one("SELECT 1 FROM users WHERE id=? AND role='staff'", (uid,)):
        db.execute("UPDATE timesheets SET user_id=NULL WHERE user_id=?", (uid,))  # the time record stays under the person's name
        db.execute("DELETE FROM users WHERE id=?", (uid,))
    return jsonify(ok=True)


# ---------- Client master ----------
def client_values(data):
    v = {f: clean(data.get(f)) for f in CLIENT_FIELDS}
    v["pan"], v["gstin"] = v["pan"].upper(), v["gstin"].upper()
    v["tax_audit"] = "Yes" if v["tax_audit"].lower() == "yes" else "No"
    v["status"] = "Inactive" if v["status"].lower() == "inactive" else "Active"
    if not v["name"]:
        raise Problem("Client name is required.")
    if v["pan"] and not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", v["pan"]):
        raise Problem(f"{v['name']}: PAN format is wrong (example ABCDE1234F).")
    if v["gstin"] and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", v["gstin"]):
        raise Problem(f"{v['name']}: GSTIN format is wrong.")
    if v["pan"] and v["gstin"] and v["gstin"][2:12] != v["pan"]:
        raise Problem(f"{v['name']}: PAN does not match the GSTIN.")
    return v


def insert_client(v):
    try:
        return db.execute(f"INSERT INTO clients({','.join(v)}) VALUES({','.join('?' * len(v))})", list(v.values()))
    except sqlite3.IntegrityError:
        raise Problem(f"{v['name']} is already in the client master.")


@app.get("/api/clients")
@login_required
def list_clients():
    return jsonify(db.query("""SELECT c.*, (SELECT COUNT(*) FROM tasks t WHERE t.client_id=c.id AND t.status<>'Done') AS open_tasks
                               FROM clients c ORDER BY c.name"""))


@app.post("/api/clients")
@login_required
def add_client():
    v = client_values(body())
    note(f"Client added: {v['name']}")
    return jsonify(id=insert_client(v))


@app.put("/api/clients/<int:cid>")
@login_required
def edit_client(cid):
    v = client_values(body())
    try:
        db.execute(f"UPDATE clients SET {','.join(f + '=?' for f in v)} WHERE id=?", [*v.values(), cid])
    except sqlite3.IntegrityError:
        raise Problem("Another client already has this name.")
    return jsonify(ok=True)


@app.delete("/api/clients/<int:cid>")
@admin_required
def delete_client(cid):
    client = get_client(cid)
    if db.one("SELECT 1 FROM invoices WHERE client_id=? AND status<>'Draft'", (cid,)):
        raise Problem("This client has issued invoices. Mark the client Inactive instead.")
    note(f"Client deleted: {client['name']}")
    db.execute("DELETE FROM clients WHERE id=?", (cid,))
    return jsonify(ok=True)


# ---------- Spreadsheet reading and writing ----------
def read_upload(sheet_name, f=None):
    """Rows of the uploaded .xlsx or .csv as dicts with normalised headings."""
    f = f or request.files.get("file")
    if not f or not f.filename:
        raise Problem("Choose a file.")
    raw = f.read()
    name = f.filename.lower()
    if name.endswith(".csv"):
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw.decode("cp1252", errors="replace")
        table = list(csv.reader(io.StringIO(content)))
    elif name.endswith(".xlsx"):
        try:
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception:
            raise Problem("This Excel file could not be opened.")
        ws = wb[sheet_name] if sheet_name in wb.sheetnames else wb.worksheets[0]
        table = []
        for row in ws.iter_rows(values_only=True):
            table.append(list(row))
            if len(table) > MAX_ROWS + 1:
                break
        wb.close()
    else:
        raise Problem("Upload an .xlsx or .csv file.")
    if len(table) > MAX_ROWS + 1:
        raise Problem(f"The file has more than {MAX_ROWS} rows. Split it into smaller files.")
    if not table:
        raise Problem("The file is empty.")
    head = [re.sub(r"[^a-z0-9]+", "_", str(h or "").strip().lower()).strip("_") for h in table[0]]
    rows = [dict(zip(head, r)) for r in table[1:] if any(c not in (None, "") for c in r)]
    if not rows:
        raise Problem("The file has no data rows.")
    return head, rows


@app.get("/api/template")
@login_required
def template():
    sheets = [("Clients", CLIENT_FIELDS, [])]
    sheets += [(rules.SHEETS[k], rules.SCHEMA[k], [[r[c] for c in rules.SCHEMA[k]] for r in samples.sample(k)])
               for k in rules.SCHEMA]
    return workbook(sheets, "Input_Template.xlsx")


@app.post("/api/clients/import")
@login_required
def import_clients():
    head, rows = read_upload("Clients")
    if "name" not in head:
        raise Problem("The sheet needs a column called name.")
    added, skipped = 0, []
    for r in rows:
        try:
            insert_client(client_values(r))
            added += 1
        except Problem as e:
            skipped.append(str(e))
    return jsonify(added=added, skipped=skipped[:20])


@app.get("/api/export")
@login_required
def export_all():
    clients = db.query("SELECT * FROM clients ORDER BY name")
    tasks = db.query("SELECT c.name AS client,t.* FROM tasks t JOIN clients c ON c.id=t.client_id ORDER BY t.due_date")
    cols = ["client", "title", "category", "assigned_to", "due_date", "priority", "status", "source", "notes"]
    return workbook([("Clients", CLIENT_FIELDS, [[c[f] for f in CLIENT_FIELDS] for c in clients]),
                     ("Tasks", cols, [[t[f] for f in cols] for t in tasks])], "Practice_Data.xlsx")


# ---------- Task manager ----------
def task_values(data):
    v = {f: clean(data.get(f), 2000) for f in TASK_FIELDS}
    if not v["client_id"].isdigit() or not db.one("SELECT 1 FROM clients WHERE id=?", (int(v["client_id"]),)):
        raise Problem("Choose a client.")
    if not v["title"]:
        raise Problem("Task title is required.")
    v["due_date"] = iso(v["due_date"], "Due date").isoformat()
    if v["status"] not in STATUSES:
        v["status"] = "Pending"
    if v["priority"] not in ("High", "Medium", "Low"):
        v["priority"] = "Medium"
    return v


def all_tasks():
    return db.query("""SELECT t.*, c.name AS client, c.phone, c.email, c.contact_person FROM tasks t
                       JOIN clients c ON c.id=t.client_id ORDER BY (t.status='Done'), t.due_date, t.id""")


@app.get("/api/tasks")
@login_required
def list_tasks():
    return jsonify(all_tasks())


@app.post("/api/tasks")
@login_required
def add_task():
    v = task_values(body())
    v["assigned_by"] = current_user()["name"]
    note(f"Task added: {v['title']}")
    db.execute(f"INSERT INTO tasks({','.join(v)}) VALUES({','.join('?' * len(v))})", list(v.values()))
    return jsonify(ok=True)


@app.put("/api/tasks/<int:tid>")
@login_required
def edit_task(tid):
    v = task_values(body())
    done = datetime.now().isoformat(timespec="seconds") if v["status"] == "Done" else None
    note(f"Task '{v['title']}' saved as {v['status']}")
    db.execute(f"UPDATE tasks SET {','.join(f + '=?' for f in v)}, completed_at=? WHERE id=?", [*v.values(), done, tid])
    return jsonify(ok=True)


@app.delete("/api/tasks/<int:tid>")
@login_required
def delete_task(tid):
    db.execute("DELETE FROM tasks WHERE id=?", (tid,))
    return jsonify(ok=True)


# ---------- Compliance checks ----------
def save_run(cid, kind, data, as_on, year_end, tolerance):
    result = rules.run_check(kind, data, as_on, year_end, tolerance)
    db.execute("INSERT INTO runs(client_id,kind,as_on,year_end,result,run_by) VALUES(?,?,?,?,?,?)",
               (cid, kind, as_on.isoformat(), year_end.isoformat(), json.dumps(result), current_user()["name"]))
    return result


def latest_runs(cid=None):
    sql = "SELECT * FROM runs WHERE id IN (SELECT MAX(id) FROM runs GROUP BY client_id,kind)"
    rows = db.query(sql + (" AND client_id=?" if cid else ""), (cid,) if cid else ())
    for r in rows:
        r["result"] = json.loads(r["result"])
    return sorted(rows, key=lambda r: list(rules.TITLES).index(r["kind"]))


@app.post("/api/checks/<kind>")
@login_required
def run(kind):
    if kind not in rules.NEEDS:
        raise Problem("Unknown check.", 404)
    form = request.form
    client = get_client(form.get("client_id", type=int))
    as_on, year_end = iso(form.get("as_on"), "As-on date"), iso(form.get("year_end"), "Year end")
    data = {}
    for key in rules.NEEDS[kind]:
        # one workbook can hold all sheets: each key reads its own sheet
        part = request.files.get(key)
        if not part:
            raise Problem(f"Choose the {rules.SHEETS[key]} file.")
        data[key] = read_part(part, key)
    tolerance = rules.to_num(form.get("tolerance") or 1)
    return jsonify(save_run(client["id"], kind, data, as_on, year_end, tolerance))


def read_part(part, key):
    head, rows = read_upload(rules.SHEETS[key], part)
    missing = [c for c in rules.SCHEMA[key] if c not in head and c not in rules.OPTIONAL]
    if missing:
        raise Problem(f"{rules.SHEETS[key]}: missing columns {', '.join(missing)}.")
    return rows


@app.get("/api/checks/<int:cid>")
@login_required
def results(cid):
    return jsonify(client=get_client(cid), runs=latest_runs(cid))


@app.post("/api/checks/<int:cid>/tasks")
@login_required
def tasks_from_checks(cid):
    client = get_client(cid)
    made = updated = 0
    for r in latest_runs(cid):
        res = r["result"]
        if not res["exceptions"]:
            continue
        title = f"Resolve exceptions: {rules.TITLES[r['kind']]}"
        notes = f"As on {rules.dmy(rules.to_date(r['as_on']))}. {res['note']} Action: {res['action']}"
        existing = db.one("SELECT id FROM tasks WHERE client_id=? AND title=? AND source='Check' AND status<>'Done'", (cid, title))
        if existing:
            db.execute("UPDATE tasks SET notes=? WHERE id=?", (notes, existing["id"]))
            updated += 1
        else:
            category = {"gst": "GST", "tds": "TDS"}.get(r["kind"], "Income Tax")
            db.execute("""INSERT INTO tasks(client_id,title,category,assigned_to,assigned_by,due_date,priority,notes,source)
                          VALUES(?,?,?,?,?,?,'High',?,'Check')""",
                       (cid, title, category, client["assigned_to"], current_user()["name"], (date.today() + timedelta(days=7)).isoformat(), notes))
            made += 1
    return jsonify(created=made, updated=updated)


@app.get("/api/checks/<int:cid>/export")
@login_required
def export_checks(cid):
    client, runs = get_client(cid), latest_runs(cid)
    if not runs:
        raise Problem("Run a check first.")
    sheets = [("Summary", ["Area", "As on", "Observation", "Action"],
               [[rules.TITLES[r["kind"]], r["as_on"], r["result"]["note"], r["result"]["action"]] for r in runs])]
    for r in runs:
        rows = r["result"]["rows"]
        if rows:
            head = list(rows[0])
            sheets.append((rules.TITLES[r["kind"]], head, [[x.get(h) for h in head] for x in rows]))
    safe = re.sub(r"[^A-Za-z0-9]+", "_", client["name"]).strip("_") or "Client"
    return workbook(sheets, f"Compliance_Report_{safe}.xlsx")


@app.post("/api/demo")
@admin_required
def load_demo():
    """Fictitious employees, clients, tasks and check results. Earlier demo data is replaced; real data is untouched."""
    import demo
    me = current_user()
    db.execute("DELETE FROM clients WHERE notes LIKE 'Demo data%' OR name LIKE '%(fictitious)'")
    db.execute("DELETE FROM leads WHERE notes LIKE 'Demo data%'")
    password = demo.password()
    for name, username in demo.EMPLOYEES:
        old = db.one("SELECT id,role FROM users WHERE username=?", (username,))
        if old and old["role"] == "staff":
            db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(password), old["id"]))
        elif not old:
            create_user({"username": username, "name": name, "password": password}, "staff")
    proprietors = [u["name"] for u in db.query("SELECT name FROM users WHERE role='admin' ORDER BY id")] or [me["name"]]
    staff = [n for n, _ in demo.EMPLOYEES]
    ids = []
    for i, (name, kind, person, city, services, handler) in enumerate(demo.CLIENTS):
        pan, gstin = demo.identifiers(i, name, kind)
        ids.append(insert_client(client_values({"name": name, "entity_type": kind, "contact_person": person, "city": city,
                                                "services": services, "assigned_to": staff[handler], "tax_audit": demo.tax_audit(kind), "pan": pan, "gstin": gstin,
                                                "notes": demo.NOTE, **demo.contact(i)})))
    today = date.today()
    for c, title, cat, emp, proprietor, days, status, priority, remark in demo.TASKS:
        done = datetime.now().isoformat(timespec="seconds") if status == "Done" else None
        db.execute("""INSERT INTO tasks(client_id,title,category,assigned_to,assigned_by,due_date,status,priority,notes,completed_at)
                      VALUES(?,?,?,?,?,?,?,?,?,?)""",
                   (ids[c], title, cat, staff[emp], proprietors[proprietor % len(proprietors)], (today + timedelta(days=days)).isoformat(),
                    status, priority, remark, done))
    year_end = date(today.year + (today.month > 3), 3, 31)
    for c, kind, factor in demo.RUNS:
        data = {k: demo.scaled(samples.sample(k), factor) for k in rules.NEEDS[kind]}
        save_run(ids[c], kind, data, today, year_end, 1.0)
    demo.load_office(ids, staff, proprietors, me)
    note("Demo data loaded")
    return jsonify(ok=True, password=password, users=[u for _, u in demo.EMPLOYEES], clients=len(ids))


# ---------- Dashboard and integrations ----------
@app.get("/api/dashboard")
@login_required
def dashboard():
    today, week = date.today().isoformat(), (date.today() + timedelta(days=7)).isoformat()
    open_tasks = [t for t in all_tasks() if t["status"] != "Done"]
    workload = {}
    for t in open_tasks:
        who = t["assigned_to"] or "Unassigned"
        w = workload.setdefault(who, {"who": who, "open": 0, "overdue": 0})
        w["open"] += 1
        w["overdue"] += t["due_date"] < today
    names = {c["id"]: c["name"] for c in db.query("SELECT id,name FROM clients")}
    exposure = [{"client": names[r["client_id"]], "area": rules.TITLES[r["kind"]], "amount": rules.inr(r["result"]["exposure"]),
                 "exceptions": r["result"]["exceptions"], "as_on": r["as_on"]}
                for r in latest_runs() if r["result"]["exceptions"]]
    return jsonify(clients=db.one("SELECT COUNT(*) n FROM clients WHERE status='Active'")["n"],
                   open=len(open_tasks), overdue=sum(t["due_date"] < today for t in open_tasks),
                   week=sum(today <= t["due_date"] <= week for t in open_tasks),
                   due=[t for t in open_tasks if t["due_date"] <= week][:10],
                   workload=list(workload.values()), exposure=exposure)


def ics_text(value):
    return re.sub(r"\r?\n|\r", " ", str(value or "")).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")


@app.get("/api/calendar.ics")
@login_required
def calendar_file():
    """Open tasks as all-day events for Google Calendar or Outlook."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Naval Dewangan and Associates//NDA Practice ERP//EN"]
    for t in all_tasks():
        if t["status"] == "Done":
            continue
        start = date.fromisoformat(t["due_date"])
        lines += ["BEGIN:VEVENT", f"UID:task-{t['id']}@nda-practice-erp", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{start + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{ics_text(t['client'] + ' - ' + t['title'])}",
                  f"DESCRIPTION:{ics_text(t['notes'])}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    data = io.BytesIO(("\r\n".join(lines) + "\r\n").encode("utf-8"))
    return send_file(data, as_attachment=True, download_name="Practice_Tasks.ics", mimetype="text/calendar")


@app.post("/api/token")
@admin_required
def new_token():
    token = secrets.token_urlsafe(32)
    db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('api_token',?)", (generate_password_hash(token),))
    return jsonify(token=token)


@app.get("/api/v1/tasks")
def api_tasks():
    """Read-only feed for an ERP or other system. Header: Authorization: Bearer <token>."""
    stored = db.one("SELECT value FROM settings WHERE key='api_token'")
    given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not stored or not given or not check_password_hash(stored["value"], given):
        raise Problem("Invalid API token.", 401)
    keys = ["id", "client", "title", "category", "assigned_to", "due_date", "priority", "status"]
    return jsonify([{k: t[k] for k in keys} for t in all_tasks()])


def lan_address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    from waitress import serve
    network = "--network" in sys.argv or os.environ.get("NDA_NETWORK") == "1"
    port = int(os.environ.get("PORT", 8000))
    host = "0.0.0.0" if network else "127.0.0.1"
    local = f"http://localhost:{port}"
    print(f"\n  NDA Practice ERP is running\n  Proprietary tool of Naval Dewangan & Associates\n  This computer : {local}")
    if network and lan_address():
        print(f"  Office network: http://{lan_address()}:{port}")
    print(f"  Database file : {db.DB_PATH}\n  Keep this window open. Press Ctrl+C to stop.\n")
    if "--no-browser" not in sys.argv and not os.environ.get("NDA_NETWORK"):
        threading.Timer(1.5, webbrowser.open, [local]).start()
    serve(app, host=host, port=port, threads=8)


if __name__ == "__main__":
    main()
