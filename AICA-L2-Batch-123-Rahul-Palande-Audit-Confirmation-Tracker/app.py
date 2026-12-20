"""
Audit Confirmation Tracker
--------------------------
AICA Level 2 capstone project - Rahul B Palande (Batch 123)

A small local web app that helps an audit team track balance confirmation
requests (external confirmations, SA 505): who was asked, who replied,
whether the reply agrees with the books, and who needs a reminder.

- Runs fully on this PC (http://127.0.0.1:5000). Nothing is sent to the cloud.
- An offline LLM (through Ollama) reads scanned replies and polishes letters.
- A person always confirms what the AI read before it is recorded.
- All data in this project is DUMMY data. Do not load client data.

Run:  python app.py
"""

import base64
import csv
import io
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Timer

from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, send_from_directory, url_for)
from jinja2 import DictLoader
from werkzeug.utils import secure_filename

__author__ = "Rahul B Palande"
__credits__ = ["CA Rahul B Palande"]
__project__ = "AICA Level 2 - Batch 123 - Capstone project"

CREDIT_LINE = "AICA Level 2 \u00b7 Batch 123 \u00b7 Capstone project by CA Rahul B Palande"
# Provenance marker. Decodes to the project credit; also stored in the database settings.
_PV = "QUlDQSBMZXZlbCAyIC0gQmF0Y2ggMTIzIC0gQ2Fwc3RvbmUgcHJvamVjdCBvZiBDQSBSYWh1bCBCIFBhbGFuZGU="

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "tracker.db"
UPLOAD_DIR = BASE_DIR / "uploads"
SAMPLE_CSV = BASE_DIR / "sample_data.csv"
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}

# Status values (kept as plain words so the CSV export is readable)
ST_NOT_SENT = "Not sent"
ST_SENT = "Awaiting reply"
ST_AGREES = "Reply - agrees"
ST_DIFF = "Reply - difference"
ST_ALT = "No reply - alternative procedures"
ST_REFUSED = "Management refused - alternative procedures"
STATUS_ORDER = [ST_AGREES, ST_DIFF, ST_SENT, ST_ALT, ST_REFUSED, ST_NOT_SENT]
FINAL_STATES = (ST_AGREES, ST_DIFF, ST_ALT, ST_REFUSED)
STATUS_STYLE = {            # (css class, chart colour)
    ST_AGREES: ("ok", "#15803D"),
    ST_DIFF: ("warn", "#B45309"),
    ST_SENT: ("wait", "#1D4ED8"),
    ST_ALT: ("alt", "#6D28D9"),
    ST_REFUSED: ("ref", "#BE185D"),
    ST_NOT_SENT: ("idle", "#64748B"),
}

DEFAULT_SETTINGS = {
    "client_name": "Demo Manufacturing Ltd (fictional)",
    "firm_name": "ABC & Associates, Chartered Accountants (fictional)",
    "reply_to": "confirmations@abc-associates.example",
    "user_name": "Rahul B Palande",
    "as_at": "31 March 2026",
    "overdue_days": "14",
    "tolerance": "1",
    "ai_reader": "none",
    "gemini_key": "",
    "gemini_model": "gemini-3.6-flash",
    "ollama_url": "http://localhost:11434",
    "vision_model": "llama3.2-vision",
    "text_model": "llama3.2",
    "demo_today": "2026-04-30",
}

app = Flask(__name__)


def _provenance():
    return base64.b64decode(_PV).decode("utf-8")
app.secret_key = os.urandom(24)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024   # 8 MB per upload


# ----------------------------------------------------------------- database
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=30)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS parties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, ptype TEXT NOT NULL, book_balance REAL NOT NULL,
    email TEXT, status TEXT NOT NULL, sent_date TEXT, reminders INTEGER DEFAULT 0,
    last_reminder TEXT, reply_file TEXT, reply_date TEXT,
    confirmed_balance REAL, difference REAL, diff_resolved INTEGER DEFAULT 0,
    note TEXT DEFAULT '',
    ai_name TEXT, ai_balance TEXT, ai_date TEXT, ai_remarks TEXT, ai_pending INTEGER DEFAULT 0,
    contact_check TEXT DEFAULT '', escalate INTEGER DEFAULT 0, escalate_note TEXT DEFAULT '',
    reviewed_by TEXT DEFAULT '', reviewed_on TEXT DEFAULT '', review_note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS trail (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, party_id INTEGER, action TEXT, detail TEXT,
    who TEXT DEFAULT ''
);
"""


def init_db(reset=False):
    conn = sqlite3.connect(DB_PATH, timeout=30)
    if reset:
        conn.executescript("DROP TABLE IF EXISTS parties; DROP TABLE IF EXISTS trail;")
    conn.executescript(SCHEMA)
    # Older databases: add any column that is missing, without touching existing data.
    for table, cols in (("parties", {"contact_check": "TEXT DEFAULT ''", "escalate": "INTEGER DEFAULT 0",
                                     "escalate_note": "TEXT DEFAULT ''", "reviewed_by": "TEXT DEFAULT ''",
                                     "reviewed_on": "TEXT DEFAULT ''", "review_note": "TEXT DEFAULT ''"}),
                        ("trail", {"who": "TEXT DEFAULT ''"})):
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col, decl in cols.items():
            if col not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES('_pv', ?)", (_PV,))
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
    if conn.execute("SELECT COUNT(*) FROM parties").fetchone()[0] == 0 and SAMPLE_CSV.exists():
        row = conn.execute("SELECT value FROM settings WHERE key='demo_today'").fetchone()
        try:
            today = datetime.strptime(row[0], "%Y-%m-%d").date()
        except (TypeError, ValueError):
            today = date.today()
        with open(SAMPLE_CSV, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):  # noqa
                sent = row["sent_days_ago"].strip()
                sent_date = (today - timedelta(days=int(sent))).isoformat() if sent else None
                rem = int(row["reminders"] or 0)
                last_rem = (today - timedelta(days=3)).isoformat() if rem else None
                book = float(row["book_balance"])
                conf = float(row["confirmed_balance"]) if row["confirmed_balance"].strip() else None
                diff = round(book - conf, 2) if conf is not None else None
                reply_date = (today - timedelta(days=5)).isoformat() if conf is not None else None
                conn.execute(
                    "INSERT INTO parties(name, ptype, book_balance, email, status, sent_date, reminders,"
                    " last_reminder, reply_date, confirmed_balance, difference, note, contact_check)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (row["name"], row["type"], book, row["email"], row["status"], sent_date, rem,
                     last_rem, reply_date, conf, diff, row["note"],
                     "Email matched to the party master and a recent invoice (demo)"))
    conn.commit()
    conn.close()
    UPLOAD_DIR.mkdir(exist_ok=True)


def setting(key):
    row = db().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else DEFAULT_SETTINGS.get(key, "")


def setting_num(key, fallback):
    try:
        return float(setting(key))
    except (TypeError, ValueError):
        return fallback


def today():
    """Today's date. For a repeatable demo, Settings can fix a demo date."""
    try:
        return datetime.strptime(setting("demo_today"), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return date.today()


def log(party_id, action, detail="", who=None):
    """Append-only audit trail (SA 230 para 9): what was done, when, and by whom."""
    db().execute("INSERT INTO trail(ts, party_id, action, detail, who) VALUES(?,?,?,?,?)",
                 (today().strftime("%d-%m-%Y") + datetime.now().strftime(" %H:%M"), party_id, action, detail,
                  who if who is not None else (setting("user_name") or "Not named")))


def get_party(pid):
    row = db().execute("SELECT * FROM parties WHERE id=?", (pid,)).fetchone()
    if row is None:
        abort(404)
    return row


# ------------------------------------------------------------------ helpers
def inr(value):
    """Format a number the Indian way: 12,34,567.00"""
    if value is None:
        return "-"
    neg = value < 0
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return ("-" if neg else "") + whole + "." + frac


def nice_date(iso):
    if not iso:
        return "-"
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return iso


def parse_amount(text):
    """Turn 'Rs. 12,34,567.50 Dr' into 1234567.5. Returns None if no number."""
    if text is None:
        return None
    cleaned = re.sub(r"[^\d.\-]", "", str(text).replace(",", ""))
    if cleaned.count(".") > 1:                      # e.g. 'Rs.1234.50' leaves a stray dot
        first, _, rest = cleaned.partition(".")
        cleaned = (first + rest) if first in ("", "-") else cleaned
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def norm_name(name):
    name = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    drop = {"pvt", "private", "ltd", "limited", "llp", "co", "company", "m", "s", "ms", "the", "and"}
    return " ".join(w for w in name.split() if w not in drop)


def names_match(a, b):
    na, nb = norm_name(a), norm_name(b)
    if not na or not nb:
        return False
    return na == nb or na in nb or nb in na


def days_out(p):
    if p["status"] != ST_SENT or not p["sent_date"]:
        return None
    last = p["last_reminder"] or p["sent_date"]
    return (today() - datetime.strptime(last, "%Y-%m-%d").date()).days


def is_overdue(p):
    d = days_out(p)
    return d is not None and d >= setting_num("overdue_days", 14)


app.jinja_env.filters["inr"] = inr
app.jinja_env.filters["nice_date"] = nice_date


@app.context_processor
def inject_common():
    return {"style": STATUS_STYLE, "client_name": setting("client_name"), "as_at": setting("as_at"),
            "days_out": days_out, "is_overdue": is_overdue, "today_text": today().strftime("%d %b %Y"), "next_step": next_step, "ai_reader": setting("ai_reader"), "ai_label": ai_reader_label(),
            "ST": {"not_sent": ST_NOT_SENT, "sent": ST_SENT, "agrees": ST_AGREES, "diff": ST_DIFF, "alt": ST_ALT,
                   "refused": ST_REFUSED}, "FINAL": FINAL_STATES, "credit_line": CREDIT_LINE,
            "user_name": setting("user_name")}


# ------------------------------------------------------------- offline LLM
class OllamaError(Exception):
    pass


def ollama(path, payload=None, timeout=240):
    url = setting("ollama_url").rstrip("/") + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "ignore")[:200]
        raise OllamaError(f"The offline model returned an error ({exc.code}). {body}")
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        raise OllamaError("Could not reach the offline model. Start Ollama and check Settings.")
    except json.JSONDecodeError:
        raise OllamaError("The offline model gave an unreadable answer.")


VISION_PROMPT = """You are an audit assistant reading a scanned balance confirmation reply.
Read the letter in the image and return ONLY a JSON object with these keys:
  "party_name": the name of the party that SIGNED / SENT the reply (from the letterhead or signature),
  "confirmed_balance": the balance the party confirms, digits only, no commas or currency (e.g. 1234567.50),
  "balance_date": the date the balance is confirmed as at, as written in the letter,
  "remarks": any difference, dispute or comment the party mentions, in one short sentence ("" if none).
Rules: copy what is written; never guess. If a value is not visible, use "" for it."""


def read_reply_image(file_path):
    img_b64 = base64.b64encode(Path(file_path).read_bytes()).decode()
    out = ollama("/api/generate", {"model": setting("vision_model"), "prompt": VISION_PROMPT,
                                   "images": [img_b64], "stream": False, "format": "json",
                                   "options": {"temperature": 0}})
    return parse_reader_json(out.get("response", ""))


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


def gemini_text(resp):
    """Pull the model's text out of an Interactions API response."""
    texts = []
    for step in resp.get("steps") or []:
        if step.get("type") == "model_output":
            for item in step.get("content") or []:
                if item.get("type") == "text" and item.get("text"):
                    texts.append(item["text"])
    for item in resp.get("outputs") or []:                      # older response shape
        if isinstance(item, dict) and item.get("text"):
            texts.append(item["text"])
    return "\n".join(texts)


def read_with_gemini(file_path):
    raw = setting("gemini_key") or os.environ.get("GEMINI_API_KEY", "")
    key = "".join(ch for ch in raw if ch.isascii() and ch.isprintable() and not ch.isspace())
    if raw.strip() and key != raw.strip():
        raise OllamaError("The saved API key contains hidden or invalid characters. In Settings, clear the key, "
                          "copy it again with the Copy button in Google AI Studio, and paste it.")
    if not key:
        raise OllamaError("No Google AI Studio API key. Add it in Settings.")
    ext = Path(file_path).suffix.lower().lstrip(".")
    mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}.get(ext, "image/png")
    body = {"model": setting("gemini_model"), "store": False,
            "input": [{"type": "text", "text": VISION_PROMPT},
                      {"type": "image", "data": base64.b64encode(Path(file_path).read_bytes()).decode(),
                       "mime_type": mime}]}
    url = os.environ.get("ACT_GEMINI_URL", GEMINI_URL)
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    resp = None
    for attempt in range(3):                        # Google advises retrying 429 / 5xx with backoff
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                resp = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 503, 504) and attempt < 2:
                time.sleep(3 * (attempt + 1))       # wait 3 s, then 6 s
                continue
            if exc.code == 503:
                raise OllamaError("Google's AI service is busy right now (503) - this is on Google's side, not the "
                                  "tool. Wait a minute and try again.")
            if exc.code == 429:
                raise OllamaError("Google's free-tier limit was reached (429). Wait a minute and try again.")
            hint = " Check the API key and model name in Settings." if exc.code in (400, 401, 403, 404) else ""
            raise OllamaError(f"Google AI Studio returned an error ({exc.code}).{hint}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            raise OllamaError("Could not reach Google AI Studio. Check the internet connection.")
        except json.JSONDecodeError:
            raise OllamaError("Google AI Studio gave an unreadable answer.")
    return parse_reader_json(gemini_text(resp))


def parse_reader_json(text):
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        raise OllamaError("The AI did not return the fields. Enter them by hand.")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        raise OllamaError("The AI's answer could not be read. Enter the fields by hand.")
    return {k: str(data.get(k, "") or "").strip() for k in
            ("party_name", "confirmed_balance", "balance_date", "remarks")}


def write_error_log(where, exc):
    """Append a technical error record next to app.py (never includes the API key)."""
    import traceback
    try:
        with open(BASE_DIR / "error_log.txt", "a", encoding="utf-8") as fh:
            fh.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n")
            fh.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except OSError:
        pass


def ai_reader_label():
    return {"gemini": "Google AI Studio (cloud - dummy data only)",
            "ollama": "Offline model on this PC (Ollama)"}.get(setting("ai_reader"), "")


def read_reply(file_path):
    reader = setting("ai_reader")
    if reader == "gemini":
        return read_with_gemini(file_path)
    if reader == "ollama":
        return read_reply_image(file_path)
    raise OllamaError("No AI reader is switched on. Choose one in Settings.")


def polish_letter(text):
    prompt = ("Rewrite this audit confirmation letter so it is polite, clear and professional. "
              "Keep every name, amount and date exactly the same. Do not add new facts. "
              "Return only the letter.\n\n" + text)
    out = ollama("/api/generate", {"model": setting("text_model"), "prompt": prompt, "stream": False,
                                   "options": {"temperature": 0.2}})
    result = (out.get("response") or "").strip()
    if not result:
        raise OllamaError("The offline model returned an empty letter.")
    return result


# ------------------------------------------------------------------ letters
def build_letter(p):
    firm, client, as_at = setting("firm_name"), setting("client_name"), setting("as_at")
    amount = inr(p["book_balance"])
    side = {"Debtor": "due FROM you to the company", "Creditor": "due TO you from the company",
            "Bank": "in the company's account with you"}.get(p["ptype"], "as per the company's books")
    reply_to = setting("reply_to")
    if p["status"] == ST_NOT_SENT:
        subject = f"Balance confirmation as at {as_at} - {client}"
        opening = (f"We are the statutory auditors of {client}. As part of our audit, we request you to "
                   f"confirm the balance shown below directly to us.")
    else:
        n = (p["reminders"] or 0) + 1
        subject = f"Reminder {n}: balance confirmation as at {as_at} - {client}"
        opening = (f"We refer to our balance confirmation request sent on {nice_date(p['sent_date'])}. "
                   f"We have not yet received your reply and request you to respond at the earliest.")
    body = (f"To,\n{p['name']}\n\nDear Sir / Madam,\n\n{opening}\n\n"
            f"Balance as per the books of {client} as at {as_at}: Rs. {amount} ({side}).\n\n"
            f"Please send your reply DIRECTLY to us, the auditors, at {reply_to} - not to the company:\n"
            "  1. If the balance agrees with your records, please confirm it.\n"
            "  2. If it does not agree, please state the balance as per your records with details of the difference.\n\n"
            f"{client} has authorised you to give this information to us (see the authorisation below). "
            "Your reply will be used only for audit purposes.\n\n"
            f"Thank you,\n{firm}\n\n"
            "-----\n"
            f"Authorisation by {client}: we authorise you to confirm the above balance directly to our auditors.\n"
            f"For {client}\nAuthorised signatory: ____________________")
    return subject, body


# ---------------------------------------------------------------- dashboard
def is_covered(r):
    return r["status"] in (ST_AGREES, ST_ALT, ST_REFUSED) or (r["status"] == ST_DIFF and r["diff_resolved"])


def review_ready(r):
    return r["status"] in FINAL_STATES and not (r["status"] == ST_DIFF and not r["diff_resolved"])


def next_step(r):
    """The one thing to do next on this item (shown on the dashboard and the party page)."""
    if r["status"] == ST_NOT_SENT:
        return ("Check contact details", "todo") if not (r["contact_check"] or "").strip() else ("Send the request", "todo")
    if r["status"] == ST_SENT:
        return ("Send a reminder", "todo") if is_overdue(r) else ("Wait for the reply", "wait")
    if r["status"] == ST_DIFF and not r["diff_resolved"]:
        return ("Investigate the difference", "todo")
    if r["escalate"] and not r["reviewed_by"]:
        return ("Escalate, then review", "todo")
    if review_ready(r) and not r["reviewed_by"]:
        return ("Reviewer sign-off", "todo")
    return ("Done", "done")


FILTERS = {
    "reminders": ("Reminders due", lambda r: is_overdue(r)),
    "diffs": ("Differences to investigate", lambda r: r["status"] == ST_DIFF and not r["diff_resolved"]),
    "review": ("Ready for reviewer sign-off", lambda r: review_ready(r) and not r["reviewed_by"]),
    "escalate": ("Escalations (SA 505 paras 9 and 13)", lambda r: bool(r["escalate"])),
    "contacts": ("Contact details not checked", lambda r: not (r["contact_check"] or "").strip()),
    "notsent": ("Requests not yet sent", lambda r: r["status"] == ST_NOT_SENT),
}


def summary_numbers(rows):
    total = len(rows)
    by_status = {s: 0 for s in STATUS_ORDER}
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    sent = total - by_status[ST_NOT_SENT]
    replied = by_status[ST_AGREES] + by_status[ST_DIFF]
    book_total = sum(abs(r["book_balance"]) for r in rows)
    covered = sum(abs(r["book_balance"]) for r in rows if is_covered(r))
    by_type = []
    for t in ("Debtor", "Creditor", "Bank"):
        t_rows = [r for r in rows if r["ptype"] == t]
        t_total = sum(abs(r["book_balance"]) for r in t_rows)
        t_cov = sum(abs(r["book_balance"]) for r in t_rows if is_covered(r))
        if t_rows:
            by_type.append({"type": t + "s", "count": len(t_rows), "total": t_total, "covered": t_cov,
                            "pct": round(100 * t_cov / t_total) if t_total else 0})
    return {
        "total": total, "sent": sent, "replied": replied, "by_status": by_status,
        "response_rate": round(100 * replied / sent) if sent else 0,
        "overdue": sum(1 for r in rows if is_overdue(r)),
        "open_diffs": sum(1 for r in rows if r["status"] == ST_DIFF and not r["diff_resolved"]),
        "book_total": book_total, "covered": covered,
        "coverage_pct": round(100 * covered / book_total) if book_total else 0,
        "by_type": by_type,
        "reviewed": sum(1 for r in rows if r["reviewed_by"]),
        "to_review": sum(1 for r in rows if review_ready(r) and not r["reviewed_by"]),
        "escalations": sum(1 for r in rows if r["escalate"]),
        "contacts_unchecked": sum(1 for r in rows if not (r["contact_check"] or "").strip()),
    }


def donut_segments(by_status, total):
    """Return SVG circle segments (stroke-dasharray) for the status donut."""
    circ = 2 * 3.14159265 * 54
    segs, offset = [], 0.0
    for s in STATUS_ORDER:
        n = by_status.get(s, 0)
        if not n or not total:
            continue
        length = circ * n / total
        segs.append({"colour": STATUS_STYLE[s][1], "dash": f"{length:.2f} {circ - length:.2f}",
                     "offset": f"{-offset:.2f}", "label": s, "count": n})
        offset += length
    return segs


# -------------------------------------------------------------------- pages
@app.errorhandler(500)
def server_error(err):
    write_error_log("Page " + request.path, getattr(err, "original_exception", None) or err)
    return ("<div style='font-family:Segoe UI,Arial,sans-serif;max-width:640px;margin:60px auto;color:#0F172A'>"
            "<h2>Something went wrong on this page</h2><p>Your data is safe. The technical details are saved in "
            "<b>error_log.txt</b> in the project folder.</p><p><a href='/'>Back to the dashboard</a></p></div>"), 500


@app.after_request
def _headers(resp):
    resp.headers["X-Project"] = _provenance()
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/guide")
def guide():
    return render_template("guide.html")


@app.route("/")
def dashboard():
    all_rows = db().execute("SELECT * FROM parties ORDER BY ptype, name").fetchall()
    nums = summary_numbers(all_rows)
    f = request.args.get("f", "")
    rows = [r for r in all_rows if FILTERS[f][1](r)] if f in FILTERS else all_rows
    queue = [(k, label, sum(1 for r in all_rows if test(r))) for k, (label, test) in FILTERS.items()]
    return render_template("dashboard.html", rows=rows, n=nums, queue=queue, f=f,
                           f_label=FILTERS[f][0] if f in FILTERS else "",
                           segs=donut_segments(nums["by_status"], nums["total"]),
                           status_order=STATUS_ORDER)


@app.route("/party/<int:pid>")
def party(pid):
    p = get_party(pid)
    trail = db().execute("SELECT * FROM trail WHERE party_id=? ORDER BY id DESC", (pid,)).fetchall()
    name_warning = bool(p["ai_pending"] and p["ai_name"] and not names_match(p["ai_name"], p["name"]))
    return render_template("party.html", p=p, trail=trail, name_warning=name_warning,
                           tolerance=setting_num("tolerance", 1))


@app.route("/party/<int:pid>/upload", methods=["POST"])
def upload_reply(pid):
    p = get_party(pid)
    file = request.files.get("reply")
    if not file or not file.filename:
        flash("Choose the scanned reply first (PNG or JPG).", "err")
        return redirect(url_for("party", pid=pid))
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        flash("Only image files are accepted: PNG, JPG or WEBP.", "err")
        return redirect(url_for("party", pid=pid))
    fname = f"party{pid}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{secure_filename(file.filename)}"
    file.save(UPLOAD_DIR / fname)
    conn = db()
    conn.execute("UPDATE parties SET reply_file=?, ai_pending=1, ai_name='', ai_balance='', ai_date='',"
                 " ai_remarks='' WHERE id=?", (fname, pid))
    log(pid, "Reply uploaded", file.filename)
    if request.form.get("use_ai") == "1" and setting("ai_reader") == "gemini" \
            and request.form.get("dummy_ok") != "1":
        conn.commit()
        flash("Not sent to Google AI Studio: tick the box confirming the scan holds dummy data only. "
              "You can still type the details from the image.", "err")
        return redirect(url_for("party", pid=pid))
    conn.commit()                                   # release the database before waiting for the AI
    if request.form.get("use_ai") == "1":
        try:
            data = read_reply(UPLOAD_DIR / fname)
            conn.execute("UPDATE parties SET ai_name=?, ai_balance=?, ai_date=?, ai_remarks=? WHERE id=?",
                         (data["party_name"], data["confirmed_balance"], data["balance_date"],
                          data["remarks"], pid))
            log(pid, "AI read the reply - " + ai_reader_label(),
                f"Name: {data['party_name']} | Balance: {data['confirmed_balance']}")
            flash("The AI has read the reply. Check each field against the image, then confirm.", "ok")
        except OllamaError as exc:
            flash(f"{exc} You can still type the details from the image.", "err")
        except Exception as exc:                       # never show a crash page for an AI problem
            write_error_log("AI reader", exc)
            flash(f"The AI reader stopped with an unexpected problem ({type(exc).__name__}). Details are in "
                  "error_log.txt in the project folder. You can still type the details from the image.", "err")
    else:
        flash("Reply saved. Type the details from the image, then confirm.", "ok")
    conn.commit()
    return redirect(url_for("party", pid=p["id"]))


@app.route("/party/<int:pid>/confirm", methods=["POST"])
def confirm_reply(pid):
    p = get_party(pid)
    amount = parse_amount(request.form.get("confirmed_balance"))
    if amount is None:
        flash("Enter the confirmed balance as a number.", "err")
        return redirect(url_for("party", pid=pid))
    if request.form.get("direct_ok") != "1":
        flash("Not recorded: confirm the reply came directly from the confirming party (SA 505 para 10). "
              "If you have doubts about its reliability, obtain further evidence first.", "err")
        return redirect(url_for("party", pid=pid))
    reply_from = (request.form.get("reply_from") or "").strip()
    reply_date_text = (request.form.get("balance_date") or "").strip()
    remarks_in = (request.form.get("remarks") or "").strip()
    if reply_from and not names_match(reply_from, p["name"]) and request.form.get("override") != "1":
        db().execute("UPDATE parties SET ai_name=?, ai_balance=?, ai_date=?, ai_remarks=? WHERE id=?",
                     (reply_from, request.form.get("confirmed_balance") or "", reply_date_text, remarks_in, pid))
        log(pid, "Name check stopped the reply", f"Reply from: {reply_from}")
        db().commit()
        flash("Not recorded: the reply seems to come from a different party. Check it, then tick the box "
              "if it really belongs to this party.", "err")
        return redirect(url_for("party", pid=pid))
    diff = round(p["book_balance"] - amount, 2)
    status = ST_AGREES if abs(diff) <= setting_num("tolerance", 1) else ST_DIFF
    remarks = remarks_in
    db().execute("UPDATE parties SET status=?, confirmed_balance=?, difference=?, diff_resolved=0,"
                 " reply_date=?, note=?, ai_pending=0 WHERE id=?",
                 (status, amount, diff, today().isoformat(), remarks, pid))
    log(pid, "Reply confirmed by auditor", f"From: {reply_from or '-'} | Confirmed Rs. {inr(amount)} | Difference Rs. {inr(diff)} | {status}")
    db().commit()
    flash("Recorded: " + ("the reply agrees with the books." if status == ST_AGREES
                          else f"difference of Rs. {inr(diff)} - investigate and note the reason."), "ok")
    return redirect(url_for("party", pid=pid))


@app.route("/party/<int:pid>/resolve", methods=["POST"])
def resolve_difference(pid):
    p = get_party(pid)
    reason = (request.form.get("reason") or "").strip()
    if p["status"] != ST_DIFF or not reason:
        flash("Record the result of your investigation before closing it.", "err")
        return redirect(url_for("party", pid=pid))
    db().execute("UPDATE parties SET diff_resolved=1, note=? WHERE id=?", (reason, pid))
    log(pid, "Difference investigated", reason)
    db().commit()
    flash("Investigation result recorded.", "ok")
    return redirect(url_for("party", pid=pid))


@app.route("/party/<int:pid>/alternative", methods=["POST"])
def alternative(pid):
    p = get_party(pid)
    work = (request.form.get("work") or "").strip()
    if p["status"] != ST_SENT or not work:
        flash("Describe the alternative procedures performed.", "err")
        return redirect(url_for("party", pid=pid))
    esc = 1 if request.form.get("necessary") == "1" else 0
    esc_note = "Positive confirmation was necessary - consider the effect on the opinion (SA 505 para 13, SA 705)" if esc else ""
    db().execute("UPDATE parties SET status=?, note=?, escalate=?, escalate_note=? WHERE id=?",
                 (ST_ALT, work, esc, esc_note, pid))
    log(pid, "Alternative procedures recorded", work + (" || " + esc_note if esc else ""))
    db().commit()
    flash("Alternative procedures recorded for this non-response.", "ok")
    return redirect(url_for("party", pid=pid))


@app.route("/party/<int:pid>/refused", methods=["POST"])
def refused(pid):
    """SA 505 paras 8-9: management refuses to allow a confirmation request."""
    p = get_party(pid)
    f = {k: (request.form.get(k) or "").strip() for k in ("reasons", "evaluation", "work")}
    if p["status"] not in (ST_NOT_SENT, ST_SENT) or not all(f.values()):
        flash("Record management's reasons, your evaluation of them, and the alternative procedures.", "err")
        return redirect(url_for("party", pid=pid))
    esc = 1 if request.form.get("unreasonable") == "1" else 0
    esc_note = ("Refusal unreasonable or alternative evidence not obtained - communicate with those charged with "
                "governance (SA 260) and consider the opinion (SA 705)") if esc else ""
    note = f"Management's reasons: {f['reasons']} | Evaluation: {f['evaluation']} | Alternative procedures: {f['work']}"
    db().execute("UPDATE parties SET status=?, note=?, escalate=?, escalate_note=? WHERE id=?",
                 (ST_REFUSED, note, esc, esc_note, pid))
    log(pid, "Management refused the request", note + (" || " + esc_note if esc else ""))
    db().commit()
    flash("Management refusal recorded (SA 505 paras 8-9).", "ok")
    return redirect(url_for("party", pid=pid))


@app.route("/party/<int:pid>/contact", methods=["POST"])
def contact_check(pid):
    """SA 505 para A6: test the validity of addresses before sending."""
    p = get_party(pid)
    how = (request.form.get("how") or "").strip()
    if len(how) < 5:
        flash("Describe how the contact details were checked.", "err")
        return redirect(url_for("party", pid=pid))
    db().execute("UPDATE parties SET contact_check=? WHERE id=?", (how, pid))
    log(pid, "Contact details checked", how)
    db().commit()
    flash("Contact check recorded.", "ok")
    return redirect(url_for("party", pid=pid))


@app.route("/party/<int:pid>/review", methods=["POST"])
def review(pid):
    """SA 230 para 9(c): who reviewed the work, when, and the extent of the review."""
    p = get_party(pid)
    reviewer = (request.form.get("reviewer") or "").strip()
    extent = (request.form.get("extent") or "").strip()
    if not review_ready(p) or p["reviewed_by"]:
        flash("This item is not ready for review, or is already reviewed.", "err")
        return redirect(url_for("party", pid=pid))
    if not reviewer or not extent:
        flash("Enter the reviewer's name and what was reviewed.", "err")
        return redirect(url_for("party", pid=pid))
    if reviewer.lower() == (setting("user_name") or "").strip().lower():
        flash("The reviewer must be a different person from the preparer.", "err")
        return redirect(url_for("party", pid=pid))
    db().execute("UPDATE parties SET reviewed_by=?, reviewed_on=?, review_note=? WHERE id=?",
                 (reviewer, today().isoformat(), extent, pid))
    log(pid, "Reviewed", f"Extent: {extent}", who=reviewer)
    db().commit()
    flash("Review signed off.", "ok")
    return redirect(url_for("party", pid=pid))


@app.route("/party/<int:pid>/reopen", methods=["POST"])
def reopen(pid):
    """Undo a recorded result. Nothing is deleted: the old values and the reason go to the audit trail."""
    p = get_party(pid)
    reason = (request.form.get("reason") or "").strip()
    if p["status"] not in FINAL_STATES or len(reason) < 5:
        flash("Give a reason (at least a few words) before reopening.", "err")
        return redirect(url_for("party", pid=pid))
    before = (f"Was: {p['status']} | Confirmed Rs. {inr(p['confirmed_balance'])} | Difference Rs. {inr(p['difference'])}"
              f" | Investigated: {'Yes' if p['diff_resolved'] else 'No'} | Note: {p['note'] or '-'}"
              f" | Scan: {p['reply_file'] or '-'}"
              f" | Reviewed by: {p['reviewed_by'] or '-'} {p['reviewed_on'] or ''}")
    db().execute("UPDATE parties SET status=?, confirmed_balance=NULL, difference=NULL, diff_resolved=0,"
                 " reply_date=NULL, note='', ai_pending=0, escalate=0, escalate_note='', reviewed_by='', reviewed_on='',"
                 " review_note='' WHERE id=?", (ST_SENT if p["sent_date"] else ST_NOT_SENT, pid))
    log(pid, "Result reopened", f"Reason: {reason} || {before}")
    db().commit()
    flash("Reopened. The earlier result and your reason are kept in the audit trail.", "ok")
    return redirect(url_for("party", pid=pid))


@app.route("/party/<int:pid>/letter", methods=["GET", "POST"])
def letter(pid):
    p = get_party(pid)
    if p["status"] not in (ST_NOT_SENT, ST_SENT):
        flash("A reply is already recorded for this party, so no letter is needed.", "err")
        return redirect(url_for("party", pid=pid))
    subject, body = build_letter(p)
    polished = False
    if request.method == "POST":
        try:
            body = polish_letter(request.form.get("body") or body)
            polished = True
            flash("Polished by the offline model. Check names, amounts and dates before sending.", "ok")
        except OllamaError as exc:
            flash(str(exc) + " The standard letter is shown.", "err")
    return render_template("letter.html", p=p, subject=subject, body=body, polished=polished)


def mark_sent(p):
    day = today().isoformat()
    if p["status"] == ST_NOT_SENT:
        db().execute("UPDATE parties SET status=?, sent_date=? WHERE id=?", (ST_SENT, day, p["id"]))
        log(p["id"], "Confirmation request sent")
    else:
        db().execute("UPDATE parties SET reminders=reminders+1, last_reminder=? WHERE id=?", (day, p["id"]))
        log(p["id"], f"Reminder {(p['reminders'] or 0) + 1} sent")


@app.route("/party/<int:pid>/sent", methods=["POST"])
def letter_sent(pid):
    p = get_party(pid)
    if p["status"] in (ST_NOT_SENT, ST_SENT):
        mark_sent(p)
        db().commit()
        flash("Marked as sent today.", "ok")
    return redirect(url_for("party", pid=pid))


@app.route("/letters", methods=["GET", "POST"])
def batch_letters():
    rows = db().execute("SELECT * FROM parties WHERE status=? ORDER BY ptype, name", (ST_NOT_SENT,)).fetchall()
    if request.method == "POST":
        for r in rows:
            mark_sent(r)
        db().commit()
        flash(f"{len(rows)} request(s) marked as sent today.", "ok")
        return redirect(url_for("dashboard"))
    letters = [(r, *build_letter(r)) for r in rows]
    return render_template("letters.html", letters=letters)


@app.route("/uploads/<path:fname>")
def uploaded(fname):
    return send_from_directory(UPLOAD_DIR, fname)


@app.route("/summary")
def summary():
    rows = db().execute("SELECT * FROM parties ORDER BY ptype, name").fetchall()
    return render_template("summary.html", rows=rows, n=summary_numbers(rows), firm=setting("firm_name"),
                           today=today().strftime("%d %b %Y"))


@app.route("/trail")
def full_trail():
    rows = db().execute("SELECT t.*, p.name AS pname FROM trail t LEFT JOIN parties p ON p.id = t.party_id "
                        "ORDER BY t.id DESC").fetchall()
    return render_template("trail.html", rows=rows)


@app.route("/export.csv")
def export_csv():
    rows = db().execute("SELECT * FROM parties ORDER BY ptype, name").fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Client", setting("client_name"), "As at", setting("as_at")])
    w.writerow(["Party", "Type", "Book balance", "Status", "Request sent", "Reminders", "Reply date",
                "Confirmed balance", "Difference", "Difference investigated", "Auditor note", "Contact check",
                "Escalation (SA 505 paras 9/13)", "Reviewed by", "Reviewed on", "Review extent"])
    for r in rows:
        w.writerow([r["name"], r["ptype"], r["book_balance"], r["status"], r["sent_date"] or "",
                    r["reminders"] or 0, r["reply_date"] or "",
                    "" if r["confirmed_balance"] is None else r["confirmed_balance"],
                    "" if r["difference"] is None else r["difference"],
                    "Yes" if r["diff_resolved"] else ("No" if r["status"] == ST_DIFF else ""), r["note"] or "",
                    r["contact_check"] or "", r["escalate_note"] or "", r["reviewed_by"] or "",
                    r["reviewed_on"] or "", r["review_note"] or ""])
    return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=confirmation_control_sheet.csv"})


IMPORT_COLS = ["Party", "Type", "Book balance", "Email"]


@app.route("/import", methods=["GET", "POST"])
def import_parties():
    errors, preview = [], []
    if request.method == "POST":
        file = request.files.get("csvfile")
        if not file or not file.filename.lower().endswith(".csv"):
            errors.append("Choose a .csv file (in Excel: File > Save As > CSV UTF-8).")
        else:
            text = file.read().decode("utf-8-sig", "replace")
            reader = csv.DictReader(io.StringIO(text))
            missing = [c for c in IMPORT_COLS if c not in (reader.fieldnames or [])]
            if missing:
                errors.append("Missing column(s): " + ", ".join(missing) + ". Use the template.")
            else:
                for i, row in enumerate(reader, start=2):
                    name = (row.get("Party") or "").strip()
                    ptype = (row.get("Type") or "").strip().title()
                    bal = parse_amount(row.get("Book balance"))
                    if not name and not (row.get("Book balance") or "").strip():
                        continue
                    if not name:
                        errors.append(f"Row {i}: party name is blank.")
                    if ptype not in ("Debtor", "Creditor", "Bank"):
                        errors.append(f"Row {i}: type must be Debtor, Creditor or Bank.")
                    if bal is None:
                        errors.append(f"Row {i}: book balance is not a number.")
                    preview.append((name, ptype, bal, (row.get("Email") or "").strip()))
                if not preview and not errors:
                    errors.append("The file has no rows.")
                names = [x[0].lower() for x in preview]
                dups = sorted({n for n in names if n and names.count(n) > 1})
                if dups:
                    errors.append("Duplicate party names: " + ", ".join(dups) + ".")
        if not errors:
            conn = db()
            conn.execute("DELETE FROM parties")
            for name, ptype, bal, email in preview:
                conn.execute("INSERT INTO parties(name, ptype, book_balance, email, status) VALUES(?,?,?,?,?)",
                             (name, ptype, bal, email, ST_NOT_SENT))
            log(None, "Party list imported", f"{len(preview)} parties from {file.filename}")
            conn.commit()
            flash(f"{len(preview)} parties imported. Next: draft the request letters.", "ok")
            return redirect(url_for("dashboard"))
    return render_template("import.html", errors=errors)


@app.route("/import/template.csv")
def import_template():
    sample = "Party,Type,Book balance,Email\nExample Traders,Debtor,125000,accounts@example-traders.example\n"
    return Response("\ufeff" + sample, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=party_list_template.csv"})


@app.route("/settings", methods=["GET", "POST"])
def settings():
    models, conn_msg = [], None
    if request.method == "POST":
        action = request.form.get("action")
        if action == "save":
            for key in DEFAULT_SETTINGS:
                if key not in request.form and not (key == "gemini_key" and request.form.get("clear_key") == "1"):
                    continue                      # only change fields that were on the form
                val = (request.form.get(key) or "").strip()
                if key == "gemini_key" and request.form.get("clear_key") == "1":
                    val = ""
                elif key == "gemini_key" and not val:
                    continue
                if key == "gemini_key":
                    val = "".join(val.split())        # drop spaces or line breaks picked up while copying
                    val = val.strip("\"'“”‘’")    # and stray quote marks
                if val or key in ("demo_today", "gemini_key", "user_name"):
                    db().execute("INSERT INTO settings(key, value) VALUES(?, ?) "
                                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, val))
            db().commit()
            flash("Settings saved.", "ok")
            return redirect(url_for("settings"))
        if action == "test":
            try:
                models = [m.get("name", "") for m in ollama("/api/tags", timeout=8).get("models", [])]
                conn_msg = ("ok", f"Connected. {len(models)} model(s) found on this PC.")
            except OllamaError as exc:
                conn_msg = ("err", str(exc))
        if action == "reset":
            close_db(None)
            init_db(reset=True)
            for f in UPLOAD_DIR.glob("party*"):
                f.unlink(missing_ok=True)
            flash("Demo data restored.", "ok")
            return redirect(url_for("dashboard"))
    current = {k: setting(k) for k in DEFAULT_SETTINGS}
    current["gemini_key_set"] = bool(current.pop("gemini_key"))
    return render_template("settings.html", s=current, models=models, conn_msg=conn_msg)


# ------------------------------------------------- API for workflow tools (n8n)
@app.route("/api/pending")
def api_pending():
    """Overdue confirmations with a ready reminder letter. Used by the n8n workflow."""
    rows = db().execute("SELECT * FROM parties WHERE status=?", (ST_SENT,)).fetchall()
    items = []
    for r in rows:
        if is_overdue(r):
            subject, body = build_letter(r)
            items.append({"id": r["id"], "party": r["name"], "email": r["email"], "days_waiting": days_out(r),
                          "reminders_sent": r["reminders"] or 0, "subject": subject, "body": body})
    return jsonify(items)


@app.route("/api/mark_reminded/<int:pid>", methods=["POST"])
def api_mark_reminded(pid):
    p = get_party(pid)
    if p["status"] != ST_SENT:
        return jsonify({"ok": False, "message": "No reminder needed for this party."}), 409
    mark_sent(p)
    db().commit()
    return jsonify({"ok": True, "party": p["name"], "reminders_sent": (p["reminders"] or 0) + 1})


# ---------------------------------------------------------------- templates
CSS = """
:root{--navy:#0F2A43;--teal:#0F766E;--bg:#F4F6F9;--line:#D9E0E8;--ink:#0F172A;--mute:#55657A}
*{box-sizing:border-box}body{margin:0;font-family:Segoe UI,Calibri,Arial,sans-serif;background:var(--bg);color:var(--ink);font-size:15px;line-height:1.45}
a{color:var(--teal);text-decoration:none}a:hover{text-decoration:underline}
header{background:var(--navy);color:#fff;padding:14px 28px;display:flex;align-items:center;gap:24px;flex-wrap:wrap}
header h1{font-size:19px;margin:0;font-weight:600}header .sub{color:#B8C7D9;font-size:13px}
nav{margin-left:auto;display:flex;gap:18px}nav a{color:#E2E8F0;font-weight:600;font-size:14px}
.demo{background:#FEF3C7;color:#713F12;text-align:center;font-size:13px;padding:6px 12px;border-bottom:1px solid #FDE68A}
main{max-width:1180px;margin:0 auto;padding:22px 28px 50px}
h2{font-size:20px;margin:4px 0 14px;color:var(--navy)}h3{font-size:15px;margin:0 0 10px;color:var(--navy)}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:18px}
.kpis{display:grid;grid-template-columns:repeat(6,1fr);gap:14px;margin-bottom:18px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.kpi b{display:block;font-size:26px;color:var(--navy);line-height:1.2}.kpi span{color:var(--mute);font-size:13px}
.kpi.alert b{color:#B45309}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}
table{width:100%;border-collapse:collapse}th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mute);padding:8px 10px;border-bottom:2px solid var(--line)}
td{padding:9px 10px;border-bottom:1px solid #EAEFF4;vertical-align:top}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tr:hover td{background:#F8FAFC}
.pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12.5px;font-weight:600;white-space:nowrap}
.pill.ok{background:#DCFCE7;color:#14532D}.pill.warn{background:#FEF3C7;color:#713F12}.pill.wait{background:#DBEAFE;color:#1E3A8A}
.pill.alt{background:#EDE9FE;color:#4C1D95}.pill.ref{background:#FCE7F3;color:#831843}.pill.idle{background:#E2E8F0;color:#334155}.pill.late{background:#FEE2E2;color:#7F1D1D;margin-left:6px}
.btn{display:inline-block;background:var(--teal);color:#fff;border:0;border-radius:7px;padding:9px 16px;font-size:14px;font-weight:600;cursor:pointer;font-family:inherit}
.btn:hover{background:#0B5F58;text-decoration:none}.btn.ghost{background:#fff;color:var(--navy);border:1px solid #94A3B8}.btn.ghost:hover{background:#F1F5F9}
.btn.small{padding:5px 11px;font-size:13px}
input[type=text],input[type=password],textarea,select{width:100%;padding:8px 10px;border:1px solid #64748B;border-radius:6px;font:inherit;background:#fff}
textarea{min-height:90px}label{display:block;font-weight:600;font-size:13px;margin:10px 0 4px}
.flash{padding:10px 14px;border-radius:8px;margin-bottom:14px;font-weight:600}.flash.ok{background:#DCFCE7;color:#14532D}.flash.err{background:#FEE2E2;color:#7F1D1D}
.mute{color:var(--mute);font-size:13px}.legend{list-style:none;margin:0;padding:0}.legend li{display:flex;align-items:center;gap:8px;margin:6px 0;font-size:14px}
.dot{width:12px;height:12px;border-radius:3px;display:inline-block}
.bar{background:#E2E8F0;border-radius:6px;height:14px;overflow:hidden}.bar i{display:block;height:100%;background:var(--teal)}
.facts{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.facts div{background:#F8FAFC;border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.facts span{display:block;color:var(--mute);font-size:12px}.facts b{font-size:16px}
.reply-img{max-width:100%;border:1px solid var(--line);border-radius:8px}
.warnbox{background:#FEE2E2;border:1px solid #FCA5A5;color:#7F1D1D;padding:10px 14px;border-radius:8px;font-weight:600;margin-bottom:12px}
.infobox{background:#EFF6FF;border:1px solid #BFDBFE;color:#1E3A8A;padding:10px 14px;border-radius:8px;margin-bottom:12px;font-size:14px}
pre.letter{white-space:pre-wrap;font-family:inherit;background:#F8FAFC;border:1px solid var(--line);border-radius:8px;padding:16px;margin:0}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,summary:focus-visible{outline:3px solid #B45309;outline-offset:2px}
.steps{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}.steps a{display:block;background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px;color:var(--ink)}
.steps a:hover{border-color:var(--teal);text-decoration:none}.steps a.on{border:2px solid var(--teal)}.steps b{display:block;font-size:22px;color:var(--navy)}.steps span{font-size:13px;color:var(--mute)}
.steps a.hot b{color:#B45309}
.next{display:inline-block;font-size:13px;font-weight:600}.next.todo{color:#B45309}.next.wait{color:#1E3A8A}.next.done{color:#15803D}
details.more{background:#fff;border:1px solid var(--line);border-radius:10px;margin-bottom:18px}
details.more>summary{cursor:pointer;padding:14px 20px;font-weight:600;color:var(--navy);list-style:none}
details.more>summary::before{content:"+ ";color:var(--teal)}details.more[open]>summary::before{content:"- "}
details.more .inner{padding:0 20px 16px}details.more .card{border:0;padding:6px 0;margin:0}
.nextbar{background:#ECFDF5;border:1px solid #A7F3D0;color:#064E3B;border-radius:8px;padding:10px 14px;margin-bottom:14px;font-weight:600}
.guide h3{margin-top:4px}.guide table td,.guide table th{font-size:14px}.toc a{margin-right:14px;font-weight:600}
@media(max-width:900px){.steps{grid-template-columns:repeat(2,1fr)}}
footer{text-align:center;color:var(--mute);font-size:12px;padding:0 0 26px}
@media(max-width:900px){.kpis{grid-template-columns:repeat(2,1fr)}.grid2,.facts{grid-template-columns:1fr}}
@media print{header nav,.demo,.noprint,footer{display:none}body{background:#fff}main{padding:0}.card{border:0;padding:0}}
"""

TEMPLATES = {
"base.html": """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="author" content="Rahul B Palande">
<title>{% block title %}Audit Confirmation Tracker{% endblock %}</title><!-- AICA Level 2 | Batch 123 | Capstone project of CA Rahul B Palande --><style>""" + CSS + """</style></head><body>
<header><div><h1>Audit Confirmation Tracker</h1><div class="sub">{{ client_name }} &nbsp;|&nbsp; Balances as at {{ as_at }} &nbsp;|&nbsp; Today: {{ today_text }}</div></div>
<nav><a href="{{ url_for('dashboard') }}">Dashboard</a><a href="{{ url_for('summary') }}">Summary for file</a><a href="{{ url_for('full_trail') }}">Audit trail</a><a href="{{ url_for('guide') }}">Guide</a><a href="{{ url_for('settings') }}">Settings</a></nav></header>
<div class="demo">Demo with dummy data only. All names and amounts are fictional. Runs on this PC{% if ai_reader == 'gemini' %} - scans go to Google AI Studio only when you confirm they hold dummy data{% else %} - nothing is sent to the cloud{% endif %}.</div>
<main>{% if not user_name %}<div class="flash err">Enter your name in Settings, so the audit trail records who did the work (SA 230).</div>{% endif %}{% for cat, msg in get_flashed_messages(with_categories=true) %}<div class="flash {{ cat }}">{{ msg }}</div>{% endfor %}
{% block body %}{% endblock %}</main>
<footer>{{ credit_line }} &nbsp;|&nbsp; <a href="{{ url_for('about') }}">About and disclaimer</a><br>The tool keeps the record; the auditor keeps the judgement.</footer></body></html>""",

"dashboard.html": """{% extends "base.html" %}{% block body %}
<div class="kpis">
 <div class="kpi"><b>{{ n.sent }} / {{ n.total }}</b><span>Requests sent</span></div>
 <div class="kpi"><b>{{ n.response_rate }}%</b><span>Response rate ({{ n.replied }} replies)</span></div>
 <div class="kpi"><b>{{ n.coverage_pct }}%</b><span>Value covered</span></div>
 <div class="kpi {{ 'alert' if n.overdue }}"><b>{{ n.overdue }}</b><span>Reminders due</span></div>
 <div class="kpi {{ 'alert' if n.open_diffs }}"><b>{{ n.open_diffs }}</b><span>Differences open</span></div>
 <div class="kpi {{ 'alert' if n.to_review }}"><b>{{ n.to_review }}</b><span>Ready for review</span></div>
</div>
<div class="grid2">
 <div class="card"><h3>Where each request stands</h3>
  <div style="display:flex;gap:26px;align-items:center;flex-wrap:wrap">
  <svg width="150" height="150" viewBox="0 0 140 140" role="img" aria-label="Status of confirmation requests">
   <circle cx="70" cy="70" r="54" fill="none" stroke="#E2E8F0" stroke-width="20"/>
   {% for s in segs %}<circle cx="70" cy="70" r="54" fill="none" stroke="{{ s.colour }}" stroke-width="20"
     stroke-dasharray="{{ s.dash }}" stroke-dashoffset="{{ s.offset }}" transform="rotate(-90 70 70)"><title>{{ s.label }}: {{ s.count }}</title></circle>{% endfor %}
   <text x="70" y="68" text-anchor="middle" font-size="24" font-weight="700" fill="#0F2A43">{{ n.total }}</text>
   <text x="70" y="86" text-anchor="middle" font-size="11" fill="#55657A">requests</text></svg>
  <ul class="legend">{% for s in status_order %}<li><span class="dot" style="background:{{ style[s][1] }}"></span>{{ s }} <b>&nbsp;{{ n.by_status[s] }}</b></li>{% endfor %}</ul></div></div>
 <div class="card"><h3>Value covered, by type</h3>
  {% for t in n.by_type %}<div style="margin-bottom:14px"><div style="display:flex;justify-content:space-between;font-size:14px"><span><b>{{ t.type }}</b> ({{ t.count }})</span><span>{{ t.pct }}% of Rs. {{ t.total|inr }}</span></div>
  <div class="bar"><i style="width:{{ t.pct }}%"></i></div></div>{% endfor %}
  <p class="mute" style="margin:0">Covered = reply agrees, difference investigated, or alternative procedures done.</p></div>
</div>
<h3>Work queue - click to see the items</h3>
<div class="steps" style="margin-bottom:18px">{% for k, label, cnt in queue %}<a href="{{ url_for('dashboard', f=k) }}" class="{{ 'on' if f == k }} {{ 'hot' if cnt }}"><b>{{ cnt }}</b><span>{{ label }}</span></a>{% endfor %}</div>
<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;gap:8px;flex-wrap:wrap"><h3 style="margin:0">Confirmation control sheet{% if f_label %} - {{ f_label }} ({{ rows|length }}) <a class="mute" href="{{ url_for('dashboard') }}">show all</a>{% endif %}</h3>
 <div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn ghost small" href="{{ url_for('import_parties') }}">Import party list</a>
 {% if n.by_status[ST.not_sent] %}<a class="btn small" href="{{ url_for('batch_letters') }}">Draft all requests ({{ n.by_status[ST.not_sent] }})</a>{% endif %}
 <a class="btn ghost small" href="{{ url_for('export_csv') }}">Download as CSV</a></div></div>
<table><tr><th>Party</th><th>Type</th><th class="num">Book balance (Rs.)</th><th>Status</th><th class="num">Confirmed (Rs.)</th><th class="num">Difference (Rs.)</th><th>Next step</th><th></th></tr>
{% for r in rows %}<tr><td><a href="{{ url_for('party', pid=r.id) }}"><b>{{ r.name }}</b></a></td><td>{{ r.ptype }}</td><td class="num">{{ r.book_balance|inr }}</td>
<td><span class="pill {{ style[r.status][0] }}">{{ r.status }}</span>{% if r.escalate %}<span class="pill late">escalate</span>{% endif %}{% if r.reviewed_by %}<span class="mute"> reviewed</span>{% endif %}{% if is_overdue(r) %}<span class="pill late">{{ days_out(r) }} days - remind</span>{% endif %}
{% if r.status == ST.diff and r.diff_resolved %}<span class="mute"> investigated</span>{% endif %}</td>
<td class="num">{{ r.confirmed_balance|inr }}</td><td class="num">{% if r.difference %}{{ r.difference|inr }}{% else %}-{% endif %}</td>
{% set ns = next_step(r) %}<td><span class="next {{ ns[1] }}">{{ ns[0] }}</span></td>
<td><a class="btn ghost small" href="{{ url_for('party', pid=r.id) }}">Open</a></td></tr>{% else %}<tr><td colspan="8">Nothing here. <a href="{{ url_for('dashboard') }}">Show all</a></td></tr>{% endfor %}</table></div>
{% endblock %}""",

"party.html": """{% extends "base.html" %}{% block title %}{{ p.name }} - Confirmation{% endblock %}{% block body %}
<p class="noprint"><a href="{{ url_for('dashboard') }}">&larr; Back to dashboard</a></p>
<h2>{{ p.name }} <span class="pill {{ style[p.status][0] }}">{{ p.status }}</span>{% if is_overdue(p) %}<span class="pill late">{{ days_out(p) }} days - remind</span>{% endif %}</h2>
{% set ns = next_step(p) %}<div class="nextbar">Next step: {{ ns[0] }}</div>
<div class="card"><div class="facts">
 <div><span>Type</span><b>{{ p.ptype }}</b></div><div><span>Book balance</span><b>Rs. {{ p.book_balance|inr }}</b></div>
 <div><span>Request sent</span><b>{{ p.sent_date|nice_date }}</b></div><div><span>Reminders sent</span><b>{{ p.reminders or 0 }}{% if p.last_reminder %} (last {{ p.last_reminder|nice_date }}){% endif %}</b></div>
 {% if p.confirmed_balance is not none %}<div><span>Confirmed balance</span><b>Rs. {{ p.confirmed_balance|inr }}</b></div>
 <div><span>Difference</span><b>Rs. {{ p.difference|inr }}</b></div><div><span>Reply recorded</span><b>{{ p.reply_date|nice_date }}</b></div>
 <div><span>Difference investigated</span><b>{% if p.status == ST.diff %}{{ 'Yes' if p.diff_resolved else 'Not yet' }}{% else %}-{% endif %}</b></div>{% endif %}
 <div><span>Contact details checked</span><b>{{ 'Yes' if p.contact_check else 'Not yet' }}</b></div>
 <div><span>Reviewed</span><b>{% if p.reviewed_by %}{{ p.reviewed_by }}, {{ p.reviewed_on|nice_date }}{% else %}Not yet{% endif %}</b></div>
</div>{% if p.contact_check %}<p class="mute" style="margin:12px 0 0">Contact check: {{ p.contact_check }}</p>{% endif %}
{% if p.escalate %}<div class="warnbox" style="margin:12px 0 0">{{ p.escalate_note }}</div>{% endif %}{% if p.note %}<p style="margin:14px 0 0"><b>Auditor note:</b> {{ p.note }}</p>{% endif %}</div>

{% if p.status in (ST.not_sent, ST.sent) %}
<div class="grid2">
 <div class="card"><h3>1. {{ 'Send the request' if p.status == ST.not_sent else 'Send a reminder' }}</h3>
  <p class="mute">The letter asks the party to reply directly to the auditor.</p>
  <a class="btn" href="{{ url_for('letter', pid=p.id) }}">{{ 'Draft request letter' if p.status == ST.not_sent else 'Draft reminder letter' }}</a></div>
 <div class="card"><h3>2. Record the reply</h3>
  {% if p.status == ST.sent %}<form method="post" action="{{ url_for('upload_reply', pid=p.id) }}" enctype="multipart/form-data">
   <label for="reply">Scanned reply (PNG or JPG)</label><input type="file" id="reply" name="reply" accept=".png,.jpg,.jpeg,.webp" required>
   {% if ai_label %}<label style="font-weight:400;margin-top:10px"><input type="checkbox" name="use_ai" value="1" checked> Read it with AI: {{ ai_label }}</label>
   {% if ai_reader == 'gemini' %}<label style="font-weight:400"><input type="checkbox" name="dummy_ok" value="1"> I confirm this scan holds dummy data only - no client, personal or confidential data</label>{% endif %}
   {% else %}<p class="mute" style="margin:8px 0 0">AI reading is off. Switch it on in Settings, or type the details after upload.</p>{% endif %}
   <p style="margin:12px 0 0"><button class="btn" type="submit">Upload reply</button></p></form>
  {% else %}<p class="mute">Send the request first.</p>{% endif %}</div>
</div>{% endif %}

{% if p.ai_pending and p.reply_file %}
<div class="card"><h3>Check the reply before it is recorded</h3>
 <div class="infobox">{% if p.ai_balance or p.ai_name %}Check each field against the image before recording.{% else %}Type the details from the scan, or paste what an AI tool read from it (see PROMPTS.md). Then check each field against the image.{% endif %} Nothing is recorded until you confirm.</div>
 {% if name_warning %}<div class="warnbox">Name check: the reply appears to be from "{{ p.ai_name }}", but this request was sent to "{{ p.name }}". Make sure the reply belongs to this party.</div>{% endif %}
 <div class="grid2"><div><img class="reply-img" src="{{ url_for('uploaded', fname=p.reply_file) }}" alt="Scanned reply"></div>
 <form method="post" action="{{ url_for('confirm_reply', pid=p.id) }}">
  <label for="rf">Reply received from (party name on the letter)</label><input type="text" id="rf" name="reply_from" value="{{ p.ai_name }}">
  <label for="cb">Balance confirmed by the party (Rs.)</label><input type="text" id="cb" name="confirmed_balance" value="{{ p.ai_balance }}" required>
  <label for="bd">Balance date in the reply</label><input type="text" id="bd" name="balance_date" value="{{ p.ai_date }}">
  <label for="rm">Remarks from the party / auditor note</label><textarea id="rm" name="remarks">{{ p.ai_remarks }}</textarea>
  <p class="mute">Book balance: Rs. {{ p.book_balance|inr }}. A difference above Rs. {{ tolerance|inr }} is flagged.</p>
  <label style="font-weight:400"><input type="checkbox" name="direct_ok" value="1"> The reply came directly from the confirming party to us - sender and source checked, no doubts about its reliability (SA 505 para 10)</label>
  {% if name_warning %}<label style="font-weight:400"><input type="checkbox" name="override" value="1"> I have confirmed this reply belongs to {{ p.name }}</label>{% endif %}
  <button class="btn" type="submit">I have checked - record this reply</button></form></div></div>
{% endif %}

{% if p.status == ST.diff and not p.diff_resolved %}
<div class="card"><h3>Investigate the difference of Rs. {{ p.difference|inr }}</h3>
 <p class="mute">Investigate whether the difference indicates a misstatement, or is a timing or clerical item such as cash or goods in transit (SA 505, para 14).</p>
 <form method="post" action="{{ url_for('resolve_difference', pid=p.id) }}"><label for="reason">Result: cause of the difference, evidence seen, and whether it indicates a misstatement</label>
 <textarea id="reason" name="reason" required>{{ p.note }}</textarea><p style="margin:12px 0 0"><button class="btn" type="submit">Record investigation result</button></p></form></div>
{% endif %}

{% if p.status in (ST.not_sent, ST.sent) and not p.contact_check %}
<div class="card"><h3>Check the contact details before sending (SA 505, para A6)</h3>
 <form method="post" action="{{ url_for('contact_check', pid=p.id) }}"><label for="hw">How were the address and email checked?</label>
 <input type="text" id="hw" name="how" required minlength="5" placeholder="e.g. Matched to the vendor master, a recent invoice and the party's website">
 <p style="margin:12px 0 0"><button class="btn ghost" type="submit">Record contact check</button></p></form></div>
{% endif %}
{% if p.status in (ST.not_sent, ST.sent) %}
<details class="more"><summary>Management refused to let you send this request? (SA 505, paras 8-9)</summary><div class="inner">
<div class="card">
 <form method="post" action="{{ url_for('refused', pid=p.id) }}">
 <label for="rs">Management's reasons</label><input type="text" id="rs" name="reasons" required>
 <label for="ev">Your evaluation: are the reasons valid and reasonable, and the evidence for that</label><input type="text" id="ev" name="evaluation" required>
 <label for="ap">Alternative audit procedures performed and result</label><textarea id="ap" name="work" required></textarea>
 <label style="font-weight:400"><input type="checkbox" name="unreasonable" value="1"> The refusal is unreasonable, or the alternative procedures did not give relevant and reliable evidence (communicate with those charged with governance - SA 260; consider SA 705)</label>
 <p style="margin:12px 0 0"><button class="btn ghost" type="submit">Record management refusal</button></p></form></div></div></details>
{% endif %}
{% if p.status == ST.sent %}
<details class="more"><summary>No reply after reminders? Record alternative procedures (SA 505, para 12)</summary><div class="inner">
<div class="card">
 <p class="mute">For a non-response, the auditor performs alternative audit procedures - for example later receipts or payments, invoices and delivery records.</p>
 <form method="post" action="{{ url_for('alternative', pid=p.id) }}"><label for="work">Alternative procedures performed and result</label>
 <textarea id="work" name="work" required></textarea>
 <label style="font-weight:400"><input type="checkbox" name="necessary" value="1"> A response to this positive confirmation was necessary for sufficient appropriate evidence (SA 505 para 13 - consider SA 705)</label>
 <p style="margin:12px 0 0"><button class="btn ghost" type="submit">Record alternative procedures</button></p></form></div></div></details>
{% endif %}

{% if p.status in FINAL and not (p.status == ST.diff and not p.diff_resolved) and not p.reviewed_by %}
<div class="card"><h3>Reviewer sign-off (SA 230, para 9)</h3>
 <form method="post" action="{{ url_for('review', pid=p.id) }}">
 <label for="rv">Reviewer's name (must differ from the preparer{% if user_name %}, {{ user_name }}{% endif %})</label><input type="text" id="rv" name="reviewer" required>
 <label for="ex">What was reviewed</label><input type="text" id="ex" name="extent" required placeholder="e.g. Reply, scan, difference investigation and conclusion">
 <p style="margin:12px 0 0"><button class="btn" type="submit">Sign off review</button></p></form></div>
{% endif %}
{% if p.status in FINAL %}
<details class="more noprint"><summary>Reopen this result (recorded wrongly?)</summary><div class="inner">
<div class="card">
 <p class="mute">Use this if the result was recorded wrongly. Nothing is deleted: the earlier result and your reason stay in the audit trail.</p>
 <form method="post" action="{{ url_for('reopen', pid=p.id) }}"><label for="rr">Reason for reopening</label>
 <input type="text" id="rr" name="reason" required minlength="5">
 <p style="margin:12px 0 0"><button class="btn ghost" type="submit" onclick="return confirm('Reopen this result? It goes back to Awaiting reply.')">Reopen result</button></p></form></div></div></details>
{% endif %}
<div class="card"><h3>Audit trail</h3>{% if trail %}<table><tr><th style="width:140px">When</th><th style="width:150px">Who</th><th style="width:230px">Action</th><th>Detail</th></tr>
{% for t in trail %}<tr><td>{{ t.ts }}</td><td>{{ t.who or '-' }}</td><td>{{ t.action }}</td><td>{{ t.detail }}</td></tr>{% endfor %}</table>{% else %}<p class="mute" style="margin:0">No actions recorded yet in this session.</p>{% endif %}</div>
{% endblock %}""",

"letter.html": """{% extends "base.html" %}{% block title %}Letter - {{ p.name }}{% endblock %}{% block body %}
<p class="noprint"><a href="{{ url_for('party', pid=p.id) }}">&larr; Back to {{ p.name }}</a></p>
<h2>{{ subject }}</h2>
<div class="card"><p class="mute noprint">To: {{ p.email }} {% if polished %}&nbsp;|&nbsp; Polished by the offline model - check names, amounts and dates.{% endif %}</p>
<pre class="letter" id="letter">{{ body }}</pre>
<div class="noprint" style="display:flex;gap:10px;flex-wrap:wrap;margin-top:14px">
 <form method="post" action="{{ url_for('letter_sent', pid=p.id) }}"><button class="btn" type="submit">Mark as sent today</button></form>
 <button class="btn ghost" onclick="navigator.clipboard.writeText(document.getElementById('letter').innerText);this.innerText='Copied'">Copy letter</button>
 <button class="btn ghost" onclick="window.print()">Print</button>
 <form method="post"><input type="hidden" name="body" value="{{ body }}"><button class="btn ghost" type="submit">Polish with offline model</button></form>
</div></div>{% endblock %}""",

"summary.html": """{% extends "base.html" %}{% block title %}Summary for file{% endblock %}{% block body %}
<div style="display:flex;justify-content:space-between;align-items:center"><h2>External confirmations - summary for the audit file</h2>
<button class="btn ghost noprint" onclick="window.print()">Print / save as PDF</button></div>
<div class="card"><p style="margin-top:0"><b>Client:</b> {{ client_name }} &nbsp;|&nbsp; <b>Balances as at:</b> {{ as_at }} &nbsp;|&nbsp; <b>Prepared on:</b> {{ today }}<br><b>Auditor:</b> {{ firm }}</p>
<table><tr><th>Measure</th><th class="num">Result</th></tr>
<tr><td>Parties selected for confirmation</td><td class="num">{{ n.total }}</td></tr>
<tr><td>Requests sent</td><td class="num">{{ n.sent }}</td></tr>
<tr><td>Replies received (response rate)</td><td class="num">{{ n.replied }} ({{ n.response_rate }}%)</td></tr>
<tr><td>Replies that agree with the books</td><td class="num">{{ n.by_status[ST.agrees] }}</td></tr>
<tr><td>Replies with a difference (investigation still open)</td><td class="num">{{ n.by_status[ST.diff] }} ({{ n.open_diffs }})</td></tr>
<tr><td>Non-responses covered by alternative procedures</td><td class="num">{{ n.by_status[ST.alt] }}</td></tr>
<tr><td>Requests refused by management (alternative procedures done)</td><td class="num">{{ n.by_status[ST.refused] }}</td></tr>
<tr><td>Items to escalate (SA 505 paras 9 and 13)</td><td class="num">{{ n.escalations }}</td></tr>
<tr><td>Contact details not yet checked</td><td class="num">{{ n.contacts_unchecked }}</td></tr>
<tr><td>Items reviewed (still to review)</td><td class="num">{{ n.reviewed }} ({{ n.to_review }})</td></tr>
<tr><td>Still awaiting reply (reminders due)</td><td class="num">{{ n.by_status[ST.sent] }} ({{ n.overdue }})</td></tr>
<tr><td>Value selected (Rs.)</td><td class="num">{{ n.book_total|inr }}</td></tr>
<tr><td>Value covered (Rs.)</td><td class="num">{{ n.covered|inr }} ({{ n.coverage_pct }}%)</td></tr></table></div>
<div class="card"><h3>Items needing the auditor's attention</h3>
<table><tr><th>Party</th><th>Status</th><th class="num">Book (Rs.)</th><th class="num">Difference (Rs.)</th><th>Note</th></tr>
{% for r in rows if r.status in (ST.sent, ST.not_sent) or (r.status == ST.diff and not r.diff_resolved) or r.escalate %}
<tr><td>{{ r.name }}</td><td>{{ r.status }}</td><td class="num">{{ r.book_balance|inr }}</td><td class="num">{% if r.difference %}{{ r.difference|inr }}{% else %}-{% endif %}</td><td>{{ r.escalate_note or r.note }}</td></tr>
{% else %}<tr><td colspan="5">Nothing open.</td></tr>{% endfor %}</table>
<p class="mute" style="margin-bottom:0">This summary supports the auditor's own evaluation of the confirmation results. It is not a conclusion.</p></div>
<div class="card"><p style="margin:0">Prepared by: <b>{{ user_name or '____________________' }}</b> &nbsp;&nbsp; Reviewed by: ____________________ &nbsp;&nbsp; Date of review: ____________</p>
<p class="mute" style="margin:8px 0 0">Item-level reviews are recorded in the audit trail. Assemble this summary, the control sheet and the audit trail in the audit file (SA 230).</p></div>
{% endblock %}""",

"settings.html": """{% extends "base.html" %}{% block title %}Settings{% endblock %}{% block body %}
<h2>Settings</h2>
<form method="post"><div class="grid2">
<div class="card"><h3>Engagement</h3>
 <label>Your name (recorded in the audit trail - SA 230)</label><input type="text" name="user_name" value="{{ s.user_name }}">
 <label>Client name</label><input type="text" name="client_name" value="{{ s.client_name }}">
 <label>Audit firm name (shown on letters)</label><input type="text" name="firm_name" value="{{ s.firm_name }}">
 <label>Auditor's address for replies (shown on letters)</label><input type="text" name="reply_to" value="{{ s.reply_to }}">
 <label>Balances as at</label><input type="text" name="as_at" value="{{ s.as_at }}">
 <label>Remind after how many days without a reply</label><input type="text" name="overdue_days" value="{{ s.overdue_days }}">
 <label>Ignore differences up to (Rs.)</label><input type="text" name="tolerance" value="{{ s.tolerance }}">
 <label>Demo date, YYYY-MM-DD (leave blank to use the real date)</label><input type="text" name="demo_today" value="{{ s.demo_today }}"></div>
<div class="card"><h3>AI reader for scanned replies</h3>
 <label for="ar">Who reads the scans</label><select id="ar" name="ai_reader">
  <option value="none" {{ 'selected' if s.ai_reader == 'none' }}>Nobody - I type the details</option>
  <option value="gemini" {{ 'selected' if s.ai_reader == 'gemini' }}>Google AI Studio (cloud) - dummy data only</option>
  <option value="ollama" {{ 'selected' if s.ai_reader == 'ollama' }}>Offline model on this PC (Ollama)</option></select>
 <label for="gk">Google AI Studio API key {% if s.gemini_key_set %}(saved - leave blank to keep){% endif %}</label><input type="password" id="gk" name="gemini_key" autocomplete="off" placeholder="Paste key from aistudio.google.com">
 {% if s.gemini_key_set %}<label style="font-weight:400"><input type="checkbox" name="clear_key" value="1"> Remove the saved key</label>{% endif %}
 <label for="gm">Google model name</label><input type="text" id="gm" name="gemini_model" value="{{ s.gemini_model }}">
 <p class="mute">The key is kept only in this PC's database (tracker.db), never in the project files. Google's terms for the free tier say not to send sensitive, confidential or personal information - so use dummy data only.</p></div>
<div class="card"><h3>Offline model (Ollama on this PC)</h3>
 <label>Ollama address</label><input type="text" name="ollama_url" value="{{ s.ollama_url }}">
 <label>Vision model (reads scanned replies)</label><input type="text" name="vision_model" value="{{ s.vision_model }}">
 <label>Text model (polishes letters)</label><input type="text" name="text_model" value="{{ s.text_model }}">
 {% if conn_msg %}<div class="flash {{ conn_msg[0] }}" style="margin-top:12px">{{ conn_msg[1] }}</div>{% endif %}
 {% if models %}<p class="mute">Models on this PC: {{ models|join(', ') }}</p>{% endif %}
 <p style="margin:12px 0 0"><button class="btn ghost" name="action" value="test" type="submit">Test connection</button></p></div></div>
<button class="btn" name="action" value="save" type="submit">Save settings</button>
<button class="btn ghost" name="action" value="reset" type="submit" onclick="return confirm('Restore the demo data? This clears everything, including the audit trail. Demo use only.')">Restore demo data (clears all, demo only)</button>
</form>{% endblock %}""",
}

TEMPLATES["letters.html"] = """{% extends "base.html" %}{% block title %}Draft all requests{% endblock %}{% block body %}
<div class="noprint" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap"><h2>Confirmation requests to send ({{ letters|length }})</h2>
<div style="display:flex;gap:10px"><button class="btn ghost" onclick="window.print()">Print all</button>
<form method="post"><button class="btn" type="submit" onclick="return confirm('Mark all {{ letters|length }} requests as sent today?')">Mark all as sent today</button></form></div></div>
<p class="mute noprint">Each letter goes on its own page when printed. Send them yourself, so replies come straight to you.</p>
{% for r, subject, body in letters %}<div class="card" style="page-break-after:always"><p class="mute">To: {{ r.email }}</p>{% if not r.contact_check %}<div class="warnbox noprint">Contact details not yet checked (SA 505 para A6). Check them on the party page before sending.</div>{% endif %}<h3>{{ subject }}</h3><pre class="letter">{{ body }}</pre></div>
{% else %}<div class="card">No requests left to send.</div>{% endfor %}{% endblock %}"""

TEMPLATES["import.html"] = """{% extends "base.html" %}{% block title %}Import party list{% endblock %}{% block body %}
<h2>Import your party list</h2>
<div class="card"><p style="margin-top:0">Load the debtors, creditors and banks selected for confirmation from a CSV file with four columns: <b>Party, Type, Book balance, Email</b>. Type must be Debtor, Creditor or Bank.</p>
<p><a class="btn ghost small" href="{{ url_for('import_template') }}">Download the template</a></p>
<div class="warnbox">Importing replaces the current list. The audit trail is kept. For this demo, use dummy data only.</div>
{% if errors %}<div class="flash err">{% for e in errors %}{{ e }}<br>{% endfor %}Nothing was imported.</div>{% endif %}
<form method="post" enctype="multipart/form-data"><label for="cf">CSV file</label><input type="file" id="cf" name="csvfile" accept=".csv" required>
<p style="margin:12px 0 0"><button class="btn" type="submit" onclick="return confirm('Replace the current party list?')">Import</button></p></form></div>{% endblock %}"""

TEMPLATES["trail.html"] = """{% extends "base.html" %}{% block title %}Audit trail{% endblock %}{% block body %}
<div style="display:flex;justify-content:space-between;align-items:center"><h2>Audit trail - every action, newest first</h2><button class="btn ghost noprint" onclick="window.print()">Print</button></div>
<div class="card"><p class="mute" style="margin-top:0">Entries cannot be edited or deleted in the tool. Reopened results keep their earlier values here.</p>
<table><tr><th style="width:130px">When</th><th style="width:130px">Who</th><th style="width:190px">Party</th><th style="width:190px">Action</th><th>Detail</th></tr>
{% for t in rows %}<tr><td>{{ t.ts }}</td><td>{{ t.who or '-' }}</td><td>{{ t.pname or ('-' if t.party_id is none else 'Earlier list') }}</td><td>{{ t.action }}</td><td>{{ t.detail }}</td></tr>
{% else %}<tr><td colspan="5">No actions yet.</td></tr>{% endfor %}</table></div>{% endblock %}"""
TEMPLATES["guide.html"] = """{% extends "base.html" %}{% block title %}Guide{% endblock %}{% block body %}
<div class="guide"><h2>Guide - how to use the tool</h2>
<p class="toc noprint"><a href="#start">Quick start</a><a href="#status">Statuses</a><a href="#item">Working an item</a><a href="#ai">AI and data safety</a><a href="#sa505">SA 505</a><a href="#sa230">SA 230</a><a href="#help">Help</a></p>

<div class="card" id="start"><h3>1. Quick start - one engagement, start to finish</h3><ol style="margin:0;padding-left:20px;line-height:1.7">
<li><b>Settings:</b> enter your name (it goes into the audit trail), the client, the balance date and the auditor's reply address.</li>
<li><b>Import party list</b> (dashboard): the debtors, creditors and banks selected for confirmation. Use the template.</li>
<li><b>Check contact details</b> for each party and record how you checked them.</li>
<li><b>Draft all requests</b>, get the company's authorised signatory to sign, send them yourself, then <b>Mark all as sent today</b>.</li>
<li><b>Work queue:</b> send reminders when flagged. When a reply arrives, open the party and <b>upload the scan</b>.</li>
<li><b>Check and record</b> each reply. Investigate every difference. For non-responses, record alternative procedures.</li>
<li><b>Reviewer sign-off</b> on each finished item. Then print <b>Summary for file</b>, download the CSV and print the <b>Audit trail</b> for the audit file.</li></ol></div>

<div class="card" id="status"><h3>2. What each status means</h3><table><tr><th>Status</th><th>Meaning</th><th>What to do</th></tr>
<tr><td><span class="pill idle">Not sent</span></td><td>Selected, request not yet sent</td><td>Check contact details, then send</td></tr>
<tr><td><span class="pill wait">Awaiting reply</span></td><td>Request sent, no reply yet</td><td>Remind when flagged; upload the reply when it comes</td></tr>
<tr><td><span class="pill ok">Reply - agrees</span></td><td>Party confirms the book balance</td><td>Reviewer sign-off</td></tr>
<tr><td><span class="pill warn">Reply - difference</span></td><td>Party's balance differs from the books</td><td>Investigate and record the result, then review</td></tr>
<tr><td><span class="pill alt">No reply - alternative procedures</span></td><td>No reply; other evidence obtained</td><td>Review; flag if a reply was essential</td></tr>
<tr><td><span class="pill ref">Management refused - alternative procedures</span></td><td>Client did not allow the request</td><td>Evaluate reasons; escalate if unreasonable; review</td></tr></table>
<p class="mute" style="margin-bottom:0">"Value covered" counts replies that agree, differences investigated, and items closed with alternative procedures.</p></div>

<div class="card" id="item"><h3>3. Working one item (the party page)</h3><ol style="margin:0;padding-left:20px;line-height:1.7">
<li>The green bar at the top always shows the <b>next step</b>.</li>
<li><b>Upload reply:</b> choose the scan. If AI reading is on, the AI fills the fields.</li>
<li><b>Check:</b> compare every field with the scan on the left. Tick that the reply came directly from the party. Record.</li>
<li><b>Name check:</b> if the reply is from another party, the tool stops. Tick the extra box only if you have confirmed it belongs here.</li>
<li><b>Difference:</b> record the cause, the evidence seen and whether it is a misstatement.</li>
<li><b>Less common actions</b> sit in the folded sections: management refused, no reply, reopen a result.</li>
<li><b>Reopen</b> needs a reason. Nothing is deleted; the earlier result stays in the audit trail.</li></ol></div>

<div class="card" id="ai"><h3>4. AI reader and data safety</h3><ul style="margin:0;padding-left:20px;line-height:1.7">
<li><b>Google AI Studio</b> (Settings): for dummy data only. The tool will not send a scan until you confirm it holds dummy data. Google's free-tier terms say not to send sensitive, confidential or personal information.</li>
<li><b>Offline model</b> (Ollama on this PC): the option for real client data, subject to your firm's approval.</li>
<li><b>Nobody:</b> type the details yourself. Everything else works the same.</li>
<li>AI can misread a poor scan. A person always checks before anything is recorded.</li></ul></div>

<div class="card" id="sa505"><h3>5. SA 505, External Confirmations - key requirements</h3>
<table><tr><th style="width:80px">Para</th><th>In plain words</th><th>Where in the tool</th></tr>
<tr><td>7</td><td>The auditor keeps control of the requests: what to confirm, with whom, how the request is designed (replies come straight to the auditor) and sending follow-ups.</td><td>Import, letters with the auditor's reply address, reminders</td></tr>
<tr><td>A4</td><td>Management's authorisation can encourage parties to reply.</td><td>Authorisation block on every letter</td></tr>
<tr><td>A6</td><td>Check that requests are properly addressed, for some or all addresses.</td><td>Record contact check</td></tr>
<tr><td>8-9</td><td>If management refuses: ask why, test the reasons, do alternative procedures. If unreasonable or no evidence: tell those charged with governance (SA 260) and consider the opinion (SA 705).</td><td>Management refused (folded section)</td></tr>
<tr><td>10-11</td><td>Doubts about a reply's reliability need more evidence; an unreliable reply affects risk, including fraud risk.</td><td>Direct-reply tick, name check</td></tr>
<tr><td>12</td><td>Every non-response needs alternative audit procedures.</td><td>No reply (folded section)</td></tr>
<tr><td>13</td><td>If a reply was essential and none came, consider the opinion (SA 705).</td><td>Flag on the no-reply form</td></tr>
<tr><td>14</td><td>Investigate every exception to see if it is a misstatement.</td><td>Investigate the difference</td></tr>
<tr><td>15</td><td>Negative confirmations give less persuasive evidence and are allowed alone only in limited cases.</td><td>Not used - positive requests only</td></tr>
<tr><td>16</td><td>Evaluate whether the results give relevant and reliable evidence.</td><td>Summary for file (the judgement is yours)</td></tr></table></div>

<div class="card" id="sa230"><h3>6. SA 230, Audit Documentation - key requirements</h3>
<table><tr><th style="width:80px">Para</th><th>In plain words</th><th>Where in the tool</th></tr>
<tr><td>8</td><td>An experienced auditor with no link to the audit should understand what was done, the evidence and the conclusions.</td><td>Party page: request, scan, figures, investigation, conclusion</td></tr>
<tr><td>9(a)</td><td>Record what identifies the items tested.</td><td>Party, type, balance, dates, stored scan</td></tr>
<tr><td>9(b)</td><td>Record who did the work and when.</td><td>Audit trail: when and who on every entry</td></tr>
<tr><td>9(c)</td><td>Record who reviewed it, when and how far.</td><td>Reviewer sign-off (must differ from the preparer)</td></tr>
<tr><td>10</td><td>Record discussions of significant matters: what, when and with whom.</td><td>Refusal, escalation and investigation notes</td></tr>
<tr><td>14-16</td><td>Assemble the file on time; do not delete documentation afterwards; record the reasons for later changes, and when and by whom.</td><td>Trail cannot be edited; reopen needs a reason; export summary, CSV and trail to the firm's file</td></tr></table>
<p class="mute" style="margin-bottom:0">Plain-language summaries only. Read the full SA 505 and SA 230 issued by ICAI before relying on them.</p></div>

<div class="card" id="help"><h3>7. Help</h3><table><tr><th>If you see</th><th>Do this</th></tr>
<tr><td>"No Google AI Studio API key"</td><td>Settings > AI reader > paste the key > Save settings.</td></tr>
<tr><td>"Google AI Studio returned an error (400/403/404)"</td><td>Check the key, and the model name against Google's current model list; update it in Settings.</td></tr>
<tr><td>"Could not reach ..."</td><td>Check the internet, or type the details by hand.</td></tr>
<tr><td>"Not recorded: confirm the reply came directly ..."</td><td>Tick the direct-reply box after checking the sender.</td></tr>
<tr><td>Numbers on screen look odd for the demo</td><td>Settings > Demo date 2026-04-30 > Save. Settings > Restore demo data starts again (demo only - it clears the trail).</td></tr>
<tr><td>Back up your work</td><td>Close the app and copy tracker.db and the uploads folder.</td></tr></table></div>
</div>{% endblock %}"""

TEMPLATES["about.html"] = """{% extends "base.html" %}{% block title %}About and disclaimer{% endblock %}{% block body %}
<h2>About and disclaimer</h2>
<div class="card"><h3>About</h3><p style="margin-top:0">Audit Confirmation Tracker - {{ credit_line }}.</p>
<p>It supports an audit team in running external confirmations under SA 505 and keeping the record under SA 230. See README.md for how each paragraph is supported.</p></div>
<div class="card"><h3>Disclaimer</h3><ul style="margin:0;padding-left:20px">
<li>An educational project built for a course assessment. It is not professional advice and not a certified audit tool.</li>
<li>It supports the auditor's work; it does not perform the audit or replace professional judgement, the Standards on Auditing or the firm's methodology.</li>
<li>All names, addresses and amounts in the demo are fictional. Any resemblance to a real business is a coincidence.</li>
<li>AI can misread documents. Every AI result must be checked by a person before it is recorded.</li>
<li>Do not send client, personal or confidential data to any cloud AI service. Real client data needs the firm's approval and an offline set-up.</li>
<li>Not issued, reviewed or endorsed by The Institute of Chartered Accountants of India.</li>
<li>Provided as is, without warranty. Google AI Studio, Gemini, Ollama, n8n and Flask are the property of their owners.</li></ul></div>{% endblock %}"""

app.jinja_loader = DictLoader(TEMPLATES)


if __name__ == "__main__":
    init_db()
    Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    print("\nAudit Confirmation Tracker is running at http://127.0.0.1:5000  (press Ctrl+C to stop)\n")
    app.run(host="127.0.0.1", port=5000, debug=False)
