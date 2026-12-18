"""Fixed Asset Register - server: database, logins, client records, attachments, backup."""
import io, json, os, re, secrets, shutil, socket, sqlite3, tempfile, threading, time, uuid, zipfile
from datetime import datetime, timedelta
from pathlib import Path

from flask import Flask, g, jsonify, request, send_file, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("FAR_DATA") or BASE / "data")
FILES = DATA / "attachments"
BACKUPS = DATA / "backups"
DB = DATA / "far.db"
for d in (DATA, FILES, BACKUPS):
    d.mkdir(parents=True, exist_ok=True)

MAX_FILE_MB = 25
ALLOWED = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".xlsx", ".xls", ".docx", ".doc", ".csv"}
INLINE = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
KINDS = ["Purchase invoice", "Payment proof", "Delivery challan", "Installation / put-to-use proof",
         "Title deed", "Insurance policy", "Sale invoice", "Other"]
ROLES = ("admin", "staff", "viewer")
ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL COLLATE NOCASE,
  pw TEXT NOT NULL, role TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS clients(id TEXT PRIMARY KEY, name TEXT, pan TEXT, state TEXT NOT NULL,
  rev INTEGER NOT NULL, updated_at TEXT, updated_by TEXT, deleted INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, client_id TEXT, rev INTEGER, state TEXT,
  saved_at TEXT, saved_by TEXT);
CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY, client_id TEXT, asset_id TEXT, kind TEXT, name TEXT,
  ext TEXT, size INTEGER, uploaded_at TEXT, uploaded_by TEXT, deleted INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_files ON files(client_id, deleted);
CREATE INDEX IF NOT EXISTS ix_hist ON history(client_id, id);
"""


def connect():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    return c


with connect() as _c:
    _c.execute("PRAGMA journal_mode=WAL")
    _c.executescript(SCHEMA)


def secret(name):
    p = DATA / name
    if not p.exists():
        p.write_text(secrets.token_hex(32))
    return p.read_text().strip()


app = Flask(__name__, static_folder=None)
app.config.update(SECRET_KEY=secret("secret.key"), SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_NAME="far_session", PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
                  MAX_CONTENT_LENGTH=2048 * 1024 * 1024)
CONTROL_TOKEN = secret("control.key")


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_):
    c = g.pop("db", None)
    if c:
        c.close()


def now():
    return datetime.now().isoformat(timespec="seconds")


class Fail(Exception):
    def __init__(self, msg, code=400):
        self.msg, self.code = msg, code


@app.errorhandler(Fail)
def on_fail(e):
    return jsonify(error=e.msg), e.code


@app.errorhandler(413)
def too_big(_):
    return jsonify(error="File is too large"), 413


def is_local():
    return request.remote_addr in ("127.0.0.1", "::1")


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    u = db().execute("SELECT * FROM users WHERE id=? AND active=1", (uid,)).fetchone()
    return u if u and u["pw"][-16:] == session.get("pv") else None


@app.before_request
def guard():
    p = request.path
    if not p.startswith("/api/") or p in ("/api/ping", "/api/me", "/api/login", "/api/setup", "/api/shutdown"):
        if request.method != "GET" and p != "/api/shutdown" and request.headers.get("X-FAR") != "1":
            raise Fail("Bad request", 403)
        return
    g.user = current_user()
    if not g.user:
        raise Fail("Please log in", 401)
    if request.method != "GET":
        if request.headers.get("X-FAR") != "1":
            raise Fail("Bad request", 403)
        if g.user["role"] == "viewer" and p not in ("/api/logout", "/api/password"):
            raise Fail("Your login is view-only", 403)


@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    if r.mimetype == "text/html":
        r.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                "img-src 'self' data: blob:; object-src 'none'; frame-ancestors 'none'")
    r.headers["Cache-Control"] = "no-store"
    return r


def need_admin():
    if g.user["role"] != "admin":
        raise Fail("Only an admin can do this", 403)


@app.get("/")
def index():
    return send_from_directory(BASE / "static", "index.html")


@app.get("/static/<path:name>")
def static_files(name):
    return send_from_directory(BASE / "static", name)


def lan_urls(port):
    ips = set()
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return [f"http://{ip}:{port}" for ip in sorted(ips) if not ip.startswith(("127.", "169.254."))]


# ---------- login and users ----------
@app.get("/api/ping")
def ping():
    return jsonify(app="FAR")


@app.get("/api/me")
def me():
    n = db().execute("SELECT COUNT(*) FROM users").fetchone()[0]
    u = current_user()
    return jsonify(setup=n == 0, local=is_local(), kinds=KINDS,
                   user=None if not u else {"id": u["id"], "username": u["username"], "role": u["role"]},
                   lan=lan_urls(app.config.get("PORT", 8765)) if u else [])


def check_new_password(pw):
    if len(pw or "") < 6:
        raise Fail("Password must be at least 6 characters")


def start_session(u):
    session.clear()
    session.permanent = True
    session["uid"], session["pv"] = u["id"], u["pw"][-16:]


@app.post("/api/setup")
def setup():
    if not is_local():
        raise Fail("Create the first admin on the server computer itself", 403)
    j = request.get_json(force=True)
    name, pw = (j.get("username") or "").strip(), j.get("password")
    if not name:
        raise Fail("Enter a user name")
    check_new_password(pw)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
            raise Fail("Setup is already done", 403)
        c.execute("INSERT INTO users(username,pw,role) VALUES(?,?,'admin')", (name, generate_password_hash(pw)))
    start_session(db().execute("SELECT * FROM users WHERE username=?", (name,)).fetchone())
    return jsonify(ok=True)


_attempts = {}


@app.post("/api/login")
def login():
    ip = request.remote_addr
    recent = [t for t in _attempts.get(ip, []) if t > time.time() - 300]
    if len(recent) >= 8:
        raise Fail("Too many wrong attempts. Wait 5 minutes.", 429)
    j = request.get_json(force=True)
    u = db().execute("SELECT * FROM users WHERE username=? AND active=1", ((j.get("username") or "").strip(),)).fetchone()
    if not u or not check_password_hash(u["pw"], j.get("password") or ""):
        _attempts[ip] = recent + [time.time()]
        raise Fail("Wrong user name or password", 401)
    _attempts.pop(ip, None)
    start_session(u)
    return jsonify(ok=True)


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.post("/api/password")
def password():
    j = request.get_json(force=True)
    if not check_password_hash(g.user["pw"], j.get("old") or ""):
        raise Fail("Current password is wrong")
    check_new_password(j.get("new"))
    with db() as c:
        c.execute("UPDATE users SET pw=? WHERE id=?", (generate_password_hash(j["new"]), g.user["id"]))
    start_session(db().execute("SELECT * FROM users WHERE id=?", (g.user["id"],)).fetchone())
    return jsonify(ok=True)


@app.get("/api/users")
def users():
    need_admin()
    return jsonify([dict(r) for r in db().execute("SELECT id,username,role,active FROM users ORDER BY username")])


@app.post("/api/users")
def add_user():
    need_admin()
    j = request.get_json(force=True)
    name, role = (j.get("username") or "").strip(), j.get("role")
    if not name or role not in ROLES:
        raise Fail("Enter a user name and role")
    check_new_password(j.get("password"))
    try:
        with db() as c:
            c.execute("INSERT INTO users(username,pw,role) VALUES(?,?,?)", (name, generate_password_hash(j["password"]), role))
    except sqlite3.IntegrityError:
        raise Fail("This user name already exists")
    return jsonify(ok=True)


@app.post("/api/users/<int:uid_>")
def edit_user(uid_):
    need_admin()
    j = request.get_json(force=True)
    u = db().execute("SELECT * FROM users WHERE id=?", (uid_,)).fetchone()
    if not u:
        raise Fail("No such user", 404)
    role = j.get("role", u["role"])
    active = 1 if j.get("active", u["active"]) else 0
    if role not in ROLES:
        raise Fail("Unknown role")
    if uid_ == g.user["id"] and (role != "admin" or not active):
        raise Fail("You cannot remove your own admin access")
    pw = u["pw"]
    if j.get("password"):
        check_new_password(j["password"])
        pw = generate_password_hash(j["password"])
    with db() as c:
        c.execute("UPDATE users SET role=?,active=?,pw=? WHERE id=?", (role, active, pw, uid_))
    if uid_ == g.user["id"]:
        session["pv"] = pw[-16:]
    return jsonify(ok=True)


# ---------- client records ----------
def clean_state(s):
    """Reject anything that is not a register file; ids are used inside page markup so keep them plain."""
    if not isinstance(s, dict) or s.get("app") != "FAR" or not isinstance(s.get("client"), dict):
        raise Fail("This is not a Fixed Asset Register client file")
    assets, blocks = s.get("assets") or [], s.get("blocks") or []
    if not isinstance(assets, list) or not isinstance(blocks, list):
        raise Fail("Client file is damaged")
    for row in assets + blocks:
        if not isinstance(row, dict) or not ID_RE.match(str(row.get("id") or "")):
            raise Fail("Client file has an invalid asset or block id")
    for b in blocks:
        try:
            b["rate"] = float(b.get("rate") or 0)
            if b["rate"].is_integer():
                b["rate"] = int(b["rate"])
        except (TypeError, ValueError):
            b["rate"] = 0
    return s


def get_client(cid, allow_deleted=False):
    r = db().execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone()
    if not r or (r["deleted"] and not allow_deleted):
        raise Fail("Client not found (it may have been deleted)", 404)
    return r


def file_list(cid):
    return [dict(r) for r in db().execute(
        "SELECT id,asset_id,kind,name,ext,size,uploaded_at,uploaded_by FROM files "
        "WHERE client_id=? AND deleted=0 ORDER BY uploaded_at", (cid,))]


def add_client(state, user):
    cid = uuid.uuid4().hex[:12]
    state = clean_state(state)
    state["savedAt"] = now()
    text = json.dumps(state, ensure_ascii=False)
    c = db()
    c.execute("INSERT INTO clients(id,name,pan,state,rev,updated_at,updated_by) VALUES(?,?,?,?,1,?,?)",
              (cid, state["client"].get("name", ""), state["client"].get("pan", ""), text, now(), user))
    c.execute("INSERT INTO history(client_id,rev,state,saved_at,saved_by) VALUES(?,1,?,?,?)", (cid, text, now(), user))
    return cid


@app.get("/api/clients")
def clients():
    deleted = 1 if request.args.get("deleted") else 0
    out = []
    for r in db().execute("SELECT * FROM clients WHERE deleted=? ORDER BY name COLLATE NOCASE", (deleted,)):
        s = json.loads(r["state"])
        n = db().execute("SELECT COUNT(*) FROM files WHERE client_id=? AND deleted=0", (r["id"],)).fetchone()[0]
        out.append({"id": r["id"], "name": r["name"], "pan": r["pan"], "status": s["client"].get("status", ""),
                    "gstin": s["client"].get("gstin", ""), "assets": len(s.get("assets") or []), "files": n,
                    "updated_at": r["updated_at"], "updated_by": r["updated_by"]})
    return jsonify(out)


@app.post("/api/clients")
def create_client():
    with db():
        cid = add_client(request.get_json(force=True).get("state"), g.user["username"])
    return jsonify(id=cid)


def payload(r):
    return {"id": r["id"], "rev": r["rev"], "state": json.loads(r["state"]), "files": file_list(r["id"]),
            "updated_by": r["updated_by"]}


@app.get("/api/clients/<cid>")
def read_client(cid):
    return jsonify(payload(get_client(cid)))


@app.get("/api/clients/<cid>/rev")
def client_rev(cid):
    r = get_client(cid)
    stamp = db().execute("SELECT COUNT(*), COALESCE(SUM(deleted),0) FROM files WHERE client_id=?", (cid,)).fetchone()
    return jsonify(rev=r["rev"], files=f"{stamp[0]}-{stamp[1]}", updated_by=r["updated_by"])


def write_state(c, cid, state, rev, user):
    text = json.dumps(state, ensure_ascii=False)
    c.execute("UPDATE clients SET name=?,pan=?,state=?,rev=?,updated_at=?,updated_by=? WHERE id=?",
              (state["client"].get("name", ""), state["client"].get("pan", ""), text, rev, now(), user, cid))
    # successive saves by one user within 10 minutes share one history entry
    last = c.execute("SELECT * FROM history WHERE client_id=? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    cutoff = (datetime.now() - timedelta(minutes=10)).isoformat(timespec="seconds")
    if last and last["saved_by"] == user and last["saved_at"] > cutoff and last["rev"] > 1:
        c.execute("UPDATE history SET rev=?,state=?,saved_at=? WHERE id=?", (rev, text, now(), last["id"]))
    else:
        c.execute("INSERT INTO history(client_id,rev,state,saved_at,saved_by) VALUES(?,?,?,?,?)", (cid, rev, text, now(), user))
    c.execute("DELETE FROM history WHERE client_id=? AND id NOT IN "
              "(SELECT id FROM history WHERE client_id=? ORDER BY id DESC LIMIT 100)", (cid, cid))


@app.put("/api/clients/<cid>")
def save_client(cid):
    j = request.get_json(force=True)
    state = clean_state(j.get("state"))
    state["savedAt"] = now()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r = get_client(cid)
        if r["rev"] != j.get("rev"):
            return jsonify(error="conflict", current=payload(r)), 409
        write_state(c, cid, state, r["rev"] + 1, g.user["username"])
    return jsonify(rev=r["rev"] + 1, savedAt=state["savedAt"])


@app.delete("/api/clients/<cid>")
def delete_client(cid):
    need_admin()
    get_client(cid)
    with db() as c:
        c.execute("UPDATE clients SET deleted=1 WHERE id=?", (cid,))
    return jsonify(ok=True)


@app.post("/api/clients/<cid>/restore")
def restore_client(cid):
    need_admin()
    get_client(cid, True)
    with db() as c:
        c.execute("UPDATE clients SET deleted=0 WHERE id=?", (cid,))
    return jsonify(ok=True)


@app.get("/api/clients/<cid>/history")
def history(cid):
    get_client(cid)
    out = []
    for r in db().execute("SELECT id,rev,saved_at,saved_by,state FROM history WHERE client_id=? ORDER BY id DESC", (cid,)):
        out.append({"id": r["id"], "saved_at": r["saved_at"], "saved_by": r["saved_by"],
                    "assets": len(json.loads(r["state"]).get("assets") or [])})
    return jsonify(out)


@app.post("/api/clients/<cid>/history/<int:hid>")
def restore_version(cid, hid):
    need_admin()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r = get_client(cid)
        h = c.execute("SELECT * FROM history WHERE id=? AND client_id=?", (hid, cid)).fetchone()
        if not h:
            raise Fail("Version not found", 404)
        state = json.loads(h["state"])
        state["savedAt"] = now()
        write_state(c, cid, state, r["rev"] + 1, g.user["username"] + " (restored)")
    return jsonify(ok=True)


# ---------- attachments ----------
def safe_name(name):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", os.path.basename(name or "file")).strip(". ")
    return name[-150:] or "file"


def file_path(client_id, fid, ext):
    return FILES / client_id / (fid + ext)


def store_file(c, cid, asset_id, kind, name, data, user):
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED:
        raise Fail(f"{name}: file type not allowed (use PDF, image, Excel, Word or CSV)")
    if not data:
        raise Fail(f"{name}: file is empty")
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise Fail(f"{name}: larger than {MAX_FILE_MB} MB")
    fid = uuid.uuid4().hex
    p = file_path(cid, fid, ext)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    c.execute("INSERT INTO files(id,client_id,asset_id,kind,name,ext,size,uploaded_at,uploaded_by) VALUES(?,?,?,?,?,?,?,?,?)",
              (fid, cid, asset_id, kind if kind in KINDS else "Other", safe_name(name), ext, len(data), now(), user))


@app.post("/api/clients/<cid>/assets/<aid>/files")
def upload(cid, aid):
    get_client(cid)
    if not ID_RE.match(aid):
        raise Fail("Invalid asset")
    got = request.files.getlist("file")
    if not got:
        raise Fail("Choose a file")
    with db() as c:
        for f in got:
            store_file(c, cid, aid, request.form.get("kind"), f.filename, f.read(), g.user["username"])
    return jsonify(files=file_list(cid))


def get_file(fid):
    r = db().execute("SELECT * FROM files WHERE id=? AND deleted=0", (fid,)).fetchone()
    if not r:
        raise Fail("Attachment not found", 404)
    get_client(r["client_id"])
    return r


@app.get("/api/files/<fid>")
def open_file(fid):
    r = get_file(fid)
    p = file_path(r["client_id"], r["id"], r["ext"])
    if not p.exists():
        raise Fail("The file is missing from the attachments folder", 404)
    return send_file(p, download_name=r["name"], as_attachment=bool(request.args.get("dl")) or r["ext"] not in INLINE)


@app.delete("/api/files/<fid>")
def delete_file(fid):
    r = get_file(fid)
    with db() as c:
        c.execute("UPDATE files SET deleted=1 WHERE id=?", (fid,))
    return jsonify(files=file_list(r["client_id"]))


# ---------- export, import, backup ----------
def send_zip(build, name):
    tmp = tempfile.SpooledTemporaryFile(max_size=50 * 1024 * 1024)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        build(z)
    tmp.seek(0)
    return send_file(tmp, as_attachment=True, download_name=name, mimetype="application/zip")


@app.get("/api/clients/<cid>/export")
def export(cid):
    r = get_client(cid)
    state = json.loads(r["state"])
    codes = {a["id"]: str(a.get("code") or a["id"]) for a in state.get("assets") or []}

    def build(z):
        z.writestr("client.json", json.dumps(state, ensure_ascii=False, indent=1))
        manifest = []
        for f in file_list(cid):
            p = file_path(cid, f["id"], f["ext"])
            if f["asset_id"] in codes and p.exists():
                arc = f"invoices/{safe_name(codes[f['asset_id']])}/{f['id'][:6]}_{f['name']}"
                z.write(p, arc)
                manifest.append({"path": arc, "asset_id": f["asset_id"], "kind": f["kind"], "name": f["name"]})
        z.writestr("attachments.json", json.dumps(manifest, ensure_ascii=False, indent=1))

    stem = re.sub(r"[^A-Za-z0-9]+", "_", r["name"] or "client").strip("_")[:60] or "client"
    return send_zip(build, f"{stem}_FAR.zip")


@app.post("/api/import")
def import_file():
    f = request.files.get("file")
    if not f:
        raise Fail("Choose a file")
    raw = f.read()
    user = g.user["username"]
    stored = []
    try:
        with db() as c:
            if raw[:2] == b"PK":
                z = zipfile.ZipFile(io.BytesIO(raw))
                cid = add_client(json.loads(z.read("client.json")), user)
                stored.append(cid)
                for m in json.loads(z.read("attachments.json")):
                    if ID_RE.match(str(m["asset_id"])):
                        if z.getinfo(m["path"]).file_size > MAX_FILE_MB * 1024 * 1024:
                            raise Fail("An attachment in this file is too large")
                        store_file(c, cid, m["asset_id"], m["kind"], m["name"], z.read(m["path"]), user)
            else:
                cid = add_client(json.loads(raw.decode("utf-8-sig")), user)
    except Fail:
        for x in stored:
            shutil.rmtree(FILES / x, ignore_errors=True)
        raise
    except Exception:
        for x in stored:
            shutil.rmtree(FILES / x, ignore_errors=True)
        raise Fail("This file could not be read as a client file")
    return jsonify(id=cid)


def snapshot_db(target):
    src, dst = connect(), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def daily_backup():
    """One database copy per day, last 30 kept. Attachment files are never removed, so they need no copy here."""
    target = BACKUPS / f"far-{datetime.now():%Y-%m-%d}.db"
    if not target.exists():
        snapshot_db(target)
    for old in sorted(BACKUPS.glob("far-*.db"))[:-30]:
        old.unlink(missing_ok=True)


def backup_loop():
    while True:
        try:
            daily_backup()
        except Exception as e:  # keep the server running if a backup fails
            print("Backup failed:", e, flush=True)
        time.sleep(3600)


@app.get("/api/backup")
def full_backup():
    need_admin()

    def build(z):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "far.db"
            snapshot_db(t)
            z.write(t, "far.db")
        for p in FILES.rglob("*"):
            if p.is_file():
                z.write(p, "attachments/" + p.relative_to(FILES).as_posix())

    return send_zip(build, f"FAR_backup_{datetime.now():%Y-%m-%d_%H%M}.zip")


@app.post("/api/shutdown")
def shutdown():
    if not is_local() or not secrets.compare_digest(request.headers.get("X-Control", ""), CONTROL_TOKEN):
        raise Fail("Not allowed", 403)
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return jsonify(ok=True)
