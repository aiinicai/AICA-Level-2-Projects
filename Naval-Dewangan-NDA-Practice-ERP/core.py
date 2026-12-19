"""Shared helpers: sign-in guards, input cleaning, Excel output, firm profile and the activity log."""
import io
import json
from functools import wraps

from flask import g, request, send_file, session
from openpyxl import Workbook

import db
import rules

# Sample details only. The proprietor replaces them in the app under Settings > Firm profile.
FIRM_DEFAULT = {"name": "Naval Dewangan & Associates", "frn": "", "address": "101, Sample Tower, Raipur 492001 (sample address)",
                "email": "office@example.com", "phone": "+91 50000 00000", "gstin": "22AAAAN0000A1Z5",
                "bank": "Sample Bank, A/c 000000000000, IFSC SMPL0000000", "gst_rate": "18"}


class Problem(Exception):
    """A message that is safe to show to the user."""
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def current_user():
    uid = session.get("uid")
    return db.one("SELECT id,username,name,role FROM users WHERE id=?", (uid,)) if uid else None


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user():
            raise Problem("Please sign in.", 401)
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            raise Problem("Please sign in.", 401)
        if user["role"] != "admin":
            raise Problem("Only the proprietor can do this.", 403)
        return f(*args, **kwargs)
    return wrapper


def is_proprietor():
    return current_user()["role"] == "admin"


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise Problem("Invalid request.")
    return data


def clean(value, limit=500):
    return "" if value is None else str(value).strip()[:limit]


def iso(value, label):
    d = rules.to_date(value)
    if not d:
        raise Problem(f"{label} is required.")
    return d


def amount(value, label, minimum=0):
    n = round(rules.to_num(value), 2)
    if n < minimum:
        raise Problem(f"{label} cannot be less than {minimum}.")
    return n


def get_client(cid):
    client = db.one("SELECT * FROM clients WHERE id=?", (cid,))
    if not client:
        raise Problem("Choose a client.")
    return client


def note(text):
    """Describe this request for the activity log; written once the request succeeds."""
    g.note = text


def firm():
    row = db.one("SELECT value FROM settings WHERE key='firm'")
    return {**FIRM_DEFAULT, **(json.loads(row["value"]) if row else {})}


def workbook(sheets, filename):
    wb = Workbook()
    wb.remove(wb.active)
    for title, header, rows in sheets:
        ws = wb.create_sheet(title[:31])
        ws.append(header)
        for r in rows:
            ws.append(r)
        for line in ws.iter_rows():
            for cell in line:
                if cell.data_type == "f":  # never let imported text act as a formula
                    cell.data_type = "s"
        for column in ws.columns:
            ws.column_dimensions[column[0].column_letter].width = 20
        ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(out, as_attachment=True, download_name=filename,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
