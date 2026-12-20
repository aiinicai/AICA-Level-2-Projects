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
STATUS_ORDER = [ST_AGREES, ST_DIFF, ST_SENT, ST_ALT, ST_NOT_SENT]
STATUS_STYLE = {            # (css class, chart colour)
    ST_AGREES: ("ok", "#15803D"),
    ST_DIFF: ("warn", "#B45309"),
    ST_SENT: ("wait", "#1D4ED8"),
    ST_ALT: ("alt", "#6D28D9"),
    ST_NOT_SENT: ("idle", "#64748B"),
}

DEFAULT_SETTINGS = {
    "client_name": "Demo Manufacturing Ltd (fictional)",
    "firm_name": "ABC & Associates, Chartered Accountants (fictional)",
    "reply_to": "confirmations@abc-associates.example",
    "as_at": "31 March 2026",
    "overdue_days": "14",
    "tolerance": "1",
    "ollama_url": "http://localhost:11434",
    "vision_model": "llama3.2-vision",
    "text_model": "llama3.2",
    "demo_today": "2026-04-30",
}

app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024   # 8 MB per upload


# ----------------------------------------------------------------- database
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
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
    ai_name TEXT, ai_balance TEXT, ai_date TEXT, ai_remarks TEXT, ai_pending INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS trail (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, party_id INTEGER, action TEXT, detail TEXT
);
"""


def init_db(reset=False):
    conn = sqlite3.connect(DB_PATH)
    if reset:
        conn.executescript("DROP TABLE IF EXISTS parties; DROP TABLE IF EXISTS trail;")
    conn.executescript(SCHEMA)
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
                    " last_reminder, reply_date, confirmed_balance, difference, note)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (row["name"], row["type"], book, row["email"], row["status"], sent_date, rem,
                     last_rem, reply_date, conf, diff, row["note"]))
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


def log(party_id, action, detail=""):
    db().execute("INSERT INTO trail(ts, party_id, action, detail) VALUES(?,?,?,?)",
                 (today().strftime("%d-%m-%Y") + datetime.now().strftime(" %H:%M"), party_id, action, detail))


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
            "days_out": days_out, "is_overdue": is_overdue, "today_text": today().strftime("%d %b %Y"),
            "ST": {"not_sent": ST_NOT_SENT, "sent": ST_SENT, "agrees": ST_AGREES, "diff": ST_DIFF, "alt": ST_ALT}}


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
    text = out.get("response", "")
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise OllamaError("The offline model did not return the fields. Enter them by hand.")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        raise OllamaError("The offline model's answer could not be read. Enter the fields by hand.")
    return {k: str(data.get(k, "") or "").strip() for k in
            ("party_name", "confirmed_balance", "balance_date", "remarks")}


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
def summary_numbers(rows):
    total = len(rows)
    by_status = {s: 0 for s in STATUS_ORDER}
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    sent = total - by_status[ST_NOT_SENT]
    replied = by_status[ST_AGREES] + by_status[ST_DIFF]
    book_total = sum(abs(r["book_balance"]) for r in rows)
    covered = sum(abs(r["book_balance"]) for r in rows
                  if r["status"] == ST_AGREES or r["status"] == ST_ALT
                  or (r["status"] == ST_DIFF and r["diff_resolved"]))
    by_type = []
    for t in ("Debtor", "Creditor", "Bank"):
        t_rows = [r for r in rows if r["ptype"] == t]
        t_total = sum(abs(r["book_balance"]) for r in t_rows)
        t_cov = sum(abs(r["book_balance"]) for r in t_rows
                    if r["status"] == ST_AGREES or r["status"] == ST_ALT
                    or (r["status"] == ST_DIFF and r["diff_resolved"]))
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
@app.route("/")
def dashboard():
    rows = db().execute("SELECT * FROM parties ORDER BY ptype, name").fetchall()
    nums = summary_numbers(rows)
    return render_template("dashboard.html", rows=rows, n=nums,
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
    if request.form.get("use_ai") == "1":
        try:
            data = read_reply_image(UPLOAD_DIR / fname)
            conn.execute("UPDATE parties SET ai_name=?, ai_balance=?, ai_date=?, ai_remarks=? WHERE id=?",
                         (data["party_name"], data["confirmed_balance"], data["balance_date"],
                          data["remarks"], pid))
            log(pid, "Offline model read the reply",
                f"Name: {data['party_name']} | Balance: {data['confirmed_balance']}")
            flash("The offline model has read the reply. Check each field against the image, then confirm.", "ok")
        except OllamaError as exc:
            flash(f"{exc} You can still type the details from the image.", "err")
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
    db().execute("UPDATE parties SET status=?, note=? WHERE id=?", (ST_ALT, work, pid))
    log(pid, "Alternative procedures recorded", work)
    db().commit()
    flash("Alternative procedures recorded for this non-response.", "ok")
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


@app.route("/uploads/<path:fname>")
def uploaded(fname):
    return send_from_directory(UPLOAD_DIR, fname)


@app.route("/summary")
def summary():
    rows = db().execute("SELECT * FROM parties ORDER BY ptype, name").fetchall()
    return render_template("summary.html", rows=rows, n=summary_numbers(rows), firm=setting("firm_name"),
                           today=today().strftime("%d %b %Y"))


@app.route("/export.csv")
def export_csv():
    rows = db().execute("SELECT * FROM parties ORDER BY ptype, name").fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Client", setting("client_name"), "As at", setting("as_at")])
    w.writerow(["Party", "Type", "Book balance", "Status", "Request sent", "Reminders", "Reply date",
                "Confirmed balance", "Difference", "Difference investigated", "Auditor note"])
    for r in rows:
        w.writerow([r["name"], r["ptype"], r["book_balance"], r["status"], r["sent_date"] or "",
                    r["reminders"] or 0, r["reply_date"] or "",
                    "" if r["confirmed_balance"] is None else r["confirmed_balance"],
                    "" if r["difference"] is None else r["difference"],
                    "Yes" if r["diff_resolved"] else ("No" if r["status"] == ST_DIFF else ""), r["note"] or ""])  # investigated
    return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=confirmation_control_sheet.csv"})


@app.route("/settings", methods=["GET", "POST"])
def settings():
    models, conn_msg = [], None
    if request.method == "POST":
        action = request.form.get("action")
        if action == "save":
            for key in DEFAULT_SETTINGS:
                val = (request.form.get(key) or "").strip()
                if val or key == "demo_today":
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
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;margin-bottom:18px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.kpi b{display:block;font-size:26px;color:var(--navy);line-height:1.2}.kpi span{color:var(--mute);font-size:13px}
.kpi.alert b{color:#B45309}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}
table{width:100%;border-collapse:collapse}th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mute);padding:8px 10px;border-bottom:2px solid var(--line)}
td{padding:9px 10px;border-bottom:1px solid #EAEFF4;vertical-align:top}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tr:hover td{background:#F8FAFC}
.pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12.5px;font-weight:600;white-space:nowrap}
.pill.ok{background:#DCFCE7;color:#14532D}.pill.warn{background:#FEF3C7;color:#713F12}.pill.wait{background:#DBEAFE;color:#1E3A8A}
.pill.alt{background:#EDE9FE;color:#4C1D95}.pill.idle{background:#E2E8F0;color:#334155}.pill.late{background:#FEE2E2;color:#7F1D1D;margin-left:6px}
.btn{display:inline-block;background:var(--teal);color:#fff;border:0;border-radius:7px;padding:9px 16px;font-size:14px;font-weight:600;cursor:pointer;font-family:inherit}
.btn:hover{background:#0B5F58;text-decoration:none}.btn.ghost{background:#fff;color:var(--navy);border:1px solid #94A3B8}.btn.ghost:hover{background:#F1F5F9}
.btn.small{padding:5px 11px;font-size:13px}
input[type=text],textarea,select{width:100%;padding:8px 10px;border:1px solid #94A3B8;border-radius:6px;font:inherit;background:#fff}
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
footer{text-align:center;color:var(--mute);font-size:12px;padding:0 0 26px}
@media(max-width:900px){.kpis{grid-template-columns:repeat(2,1fr)}.grid2,.facts{grid-template-columns:1fr}}
@media print{header nav,.demo,.noprint,footer{display:none}body{background:#fff}main{padding:0}.card{border:0;padding:0}}
"""

TEMPLATES = {
"base.html": """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="author" content="Rahul B Palande">
<title>{% block title %}Audit Confirmation Tracker{% endblock %}</title><style>""" + CSS + """</style></head><body>
<header><div><h1>Audit Confirmation Tracker</h1><div class="sub">{{ client_name }} &nbsp;|&nbsp; Balances as at {{ as_at }} &nbsp;|&nbsp; Today: {{ today_text }}</div></div>
<nav><a href="{{ url_for('dashboard') }}">Dashboard</a><a href="{{ url_for('summary') }}">Summary for file</a><a href="{{ url_for('settings') }}">Settings</a></nav></header>
<div class="demo">Demo with dummy data only. All names and amounts are fictional. Runs on this PC - nothing is sent to the cloud.</div>
<main>{% for cat, msg in get_flashed_messages(with_categories=true) %}<div class="flash {{ cat }}">{{ msg }}</div>{% endfor %}
{% block body %}{% endblock %}</main>
<footer>AICA Level 2 capstone project &nbsp;|&nbsp; The tool keeps the record; the auditor keeps the judgement.</footer></body></html>""",

"dashboard.html": """{% extends "base.html" %}{% block body %}
<div class="kpis">
 <div class="kpi"><b>{{ n.sent }} / {{ n.total }}</b><span>Requests sent</span></div>
 <div class="kpi"><b>{{ n.response_rate }}%</b><span>Response rate ({{ n.replied }} replies)</span></div>
 <div class="kpi"><b>{{ n.coverage_pct }}%</b><span>Value covered</span></div>
 <div class="kpi {{ 'alert' if n.overdue }}"><b>{{ n.overdue }}</b><span>Reminders due</span></div>
 <div class="kpi {{ 'alert' if n.open_diffs }}"><b>{{ n.open_diffs }}</b><span>Differences open</span></div>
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
<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><h3 style="margin:0">Confirmation control sheet</h3>
 <a class="btn ghost small" href="{{ url_for('export_csv') }}">Download as CSV</a></div>
<table><tr><th>Party</th><th>Type</th><th class="num">Book balance (Rs.)</th><th>Status</th><th class="num">Confirmed (Rs.)</th><th class="num">Difference (Rs.)</th><th></th></tr>
{% for r in rows %}<tr><td><a href="{{ url_for('party', pid=r.id) }}"><b>{{ r.name }}</b></a></td><td>{{ r.ptype }}</td><td class="num">{{ r.book_balance|inr }}</td>
<td><span class="pill {{ style[r.status][0] }}">{{ r.status }}</span>{% if is_overdue(r) %}<span class="pill late">{{ days_out(r) }} days - remind</span>{% endif %}
{% if r.status == ST.diff and r.diff_resolved %}<span class="mute"> investigated</span>{% endif %}</td>
<td class="num">{{ r.confirmed_balance|inr }}</td><td class="num">{% if r.difference %}{{ r.difference|inr }}{% else %}-{% endif %}</td>
<td><a class="btn ghost small" href="{{ url_for('party', pid=r.id) }}">Open</a></td></tr>{% endfor %}</table></div>
{% endblock %}""",

"party.html": """{% extends "base.html" %}{% block title %}{{ p.name }} - Confirmation{% endblock %}{% block body %}
<p class="noprint"><a href="{{ url_for('dashboard') }}">&larr; Back to dashboard</a></p>
<h2>{{ p.name }} <span class="pill {{ style[p.status][0] }}">{{ p.status }}</span>{% if is_overdue(p) %}<span class="pill late">{{ days_out(p) }} days - remind</span>{% endif %}</h2>
<div class="card"><div class="facts">
 <div><span>Type</span><b>{{ p.ptype }}</b></div><div><span>Book balance</span><b>Rs. {{ p.book_balance|inr }}</b></div>
 <div><span>Request sent</span><b>{{ p.sent_date|nice_date }}</b></div><div><span>Reminders sent</span><b>{{ p.reminders or 0 }}{% if p.last_reminder %} (last {{ p.last_reminder|nice_date }}){% endif %}</b></div>
 {% if p.confirmed_balance is not none %}<div><span>Confirmed balance</span><b>Rs. {{ p.confirmed_balance|inr }}</b></div>
 <div><span>Difference</span><b>Rs. {{ p.difference|inr }}</b></div><div><span>Reply recorded</span><b>{{ p.reply_date|nice_date }}</b></div>
 <div><span>Difference investigated</span><b>{% if p.status == ST.diff %}{{ 'Yes' if p.diff_resolved else 'Not yet' }}{% else %}-{% endif %}</b></div>{% endif %}
</div>{% if p.note %}<p style="margin:14px 0 0"><b>Auditor note:</b> {{ p.note }}</p>{% endif %}</div>

{% if p.status in (ST.not_sent, ST.sent) %}
<div class="grid2">
 <div class="card"><h3>1. {{ 'Send the request' if p.status == ST.not_sent else 'Send a reminder' }}</h3>
  <p class="mute">The letter asks the party to reply directly to the auditor.</p>
  <a class="btn" href="{{ url_for('letter', pid=p.id) }}">{{ 'Draft request letter' if p.status == ST.not_sent else 'Draft reminder letter' }}</a></div>
 <div class="card"><h3>2. Record the reply</h3>
  {% if p.status == ST.sent %}<form method="post" action="{{ url_for('upload_reply', pid=p.id) }}" enctype="multipart/form-data">
   <label for="reply">Scanned reply (PNG or JPG)</label><input type="file" id="reply" name="reply" accept=".png,.jpg,.jpeg,.webp" required>
   <label style="font-weight:400;margin-top:10px"><input type="checkbox" name="use_ai" value="1"> Let an offline model on this PC read it (optional - needs Ollama, see README)</label>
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
  {% if name_warning %}<label style="font-weight:400"><input type="checkbox" name="override" value="1"> I have confirmed this reply belongs to {{ p.name }}</label>{% endif %}
  <button class="btn" type="submit">I have checked - record this reply</button></form></div></div>
{% endif %}

{% if p.status == ST.diff and not p.diff_resolved %}
<div class="card"><h3>Investigate the difference of Rs. {{ p.difference|inr }}</h3>
 <p class="mute">Investigate whether the difference indicates a misstatement, or is a timing or clerical item such as cash or goods in transit (SA 505, para 14).</p>
 <form method="post" action="{{ url_for('resolve_difference', pid=p.id) }}"><label for="reason">Result: cause of the difference, evidence seen, and whether it indicates a misstatement</label>
 <textarea id="reason" name="reason" required>{{ p.note }}</textarea><p style="margin:12px 0 0"><button class="btn" type="submit">Record investigation result</button></p></form></div>
{% endif %}

{% if p.status == ST.sent %}
<div class="card"><h3>No reply after reminders?</h3>
 <p class="mute">For a non-response, the auditor performs alternative audit procedures - for example later receipts or payments, invoices and delivery records.</p>
 <form method="post" action="{{ url_for('alternative', pid=p.id) }}"><label for="work">Alternative procedures performed and result</label>
 <textarea id="work" name="work" required></textarea><p style="margin:12px 0 0"><button class="btn ghost" type="submit">Record alternative procedures</button></p></form></div>
{% endif %}

<div class="card"><h3>Audit trail</h3>{% if trail %}<table><tr><th style="width:150px">When</th><th style="width:260px">Action</th><th>Detail</th></tr>
{% for t in trail %}<tr><td>{{ t.ts }}</td><td>{{ t.action }}</td><td>{{ t.detail }}</td></tr>{% endfor %}</table>{% else %}<p class="mute" style="margin:0">No actions recorded yet in this session.</p>{% endif %}</div>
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
<tr><td>Still awaiting reply (reminders due)</td><td class="num">{{ n.by_status[ST.sent] }} ({{ n.overdue }})</td></tr>
<tr><td>Value selected (Rs.)</td><td class="num">{{ n.book_total|inr }}</td></tr>
<tr><td>Value covered (Rs.)</td><td class="num">{{ n.covered|inr }} ({{ n.coverage_pct }}%)</td></tr></table></div>
<div class="card"><h3>Items needing the auditor's attention</h3>
<table><tr><th>Party</th><th>Status</th><th class="num">Book (Rs.)</th><th class="num">Difference (Rs.)</th><th>Note</th></tr>
{% for r in rows if r.status in (ST.sent, ST.not_sent) or (r.status == ST.diff and not r.diff_resolved) %}
<tr><td>{{ r.name }}</td><td>{{ r.status }}</td><td class="num">{{ r.book_balance|inr }}</td><td class="num">{% if r.difference %}{{ r.difference|inr }}{% else %}-{% endif %}</td><td>{{ r.note }}</td></tr>
{% else %}<tr><td colspan="5">Nothing open.</td></tr>{% endfor %}</table>
<p class="mute" style="margin-bottom:0">This summary supports the auditor's own evaluation of the confirmation results. It is not a conclusion.</p></div>
<div class="card"><p style="margin:0">Prepared by: ____________________ &nbsp;&nbsp; Reviewed by: ____________________ &nbsp;&nbsp; Date: ____________</p></div>
{% endblock %}""",

"settings.html": """{% extends "base.html" %}{% block title %}Settings{% endblock %}{% block body %}
<h2>Settings</h2>
<form method="post"><div class="grid2">
<div class="card"><h3>Engagement</h3>
 <label>Client name</label><input type="text" name="client_name" value="{{ s.client_name }}">
 <label>Audit firm name (shown on letters)</label><input type="text" name="firm_name" value="{{ s.firm_name }}">
 <label>Auditor's address for replies (shown on letters)</label><input type="text" name="reply_to" value="{{ s.reply_to }}">
 <label>Balances as at</label><input type="text" name="as_at" value="{{ s.as_at }}">
 <label>Remind after how many days without a reply</label><input type="text" name="overdue_days" value="{{ s.overdue_days }}">
 <label>Ignore differences up to (Rs.)</label><input type="text" name="tolerance" value="{{ s.tolerance }}">
 <label>Demo date, YYYY-MM-DD (leave blank to use the real date)</label><input type="text" name="demo_today" value="{{ s.demo_today }}"></div>
<div class="card"><h3>Offline model (Ollama on this PC)</h3>
 <label>Ollama address</label><input type="text" name="ollama_url" value="{{ s.ollama_url }}">
 <label>Vision model (reads scanned replies)</label><input type="text" name="vision_model" value="{{ s.vision_model }}">
 <label>Text model (polishes letters)</label><input type="text" name="text_model" value="{{ s.text_model }}">
 {% if conn_msg %}<div class="flash {{ conn_msg[0] }}" style="margin-top:12px">{{ conn_msg[1] }}</div>{% endif %}
 {% if models %}<p class="mute">Models on this PC: {{ models|join(', ') }}</p>{% endif %}
 <p style="margin:12px 0 0"><button class="btn ghost" name="action" value="test" type="submit">Test connection</button></p></div></div>
<button class="btn" name="action" value="save" type="submit">Save settings</button>
<button class="btn ghost" name="action" value="reset" type="submit" onclick="return confirm('Restore the demo data? Changes made in this session will be removed.')">Restore demo data</button>
</form>{% endblock %}""",
}
app.jinja_loader = DictLoader(TEMPLATES)


if __name__ == "__main__":
    init_db()
    Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    print("\nAudit Confirmation Tracker is running at http://127.0.0.1:5000  (press Ctrl+C to stop)\n")
    app.run(host="127.0.0.1", port=5000, debug=False)
