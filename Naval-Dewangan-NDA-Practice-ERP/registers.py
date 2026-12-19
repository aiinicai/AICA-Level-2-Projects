"""Office registers that share one engine: leads, documents, notices, UDIN, DSC and timesheets."""
import re
from datetime import date, timedelta

from flask import Blueprint, jsonify

import db
from core import Problem, admin_required, amount, body, clean, current_user, get_client, iso, login_required, note

bp = Blueprint("registers", __name__)
# field: (type, required[, choices]); types are text, long, date, num, choice, client
REGISTERS = {
    "leads": {"title": "Lead", "order": "x.follow_up", "fields": {
        "name": ("text", True), "contact_person": ("text", False), "phone": ("text", False), "email": ("text", False),
        "services": ("text", False), "est_fee": ("num", False), "source": ("text", False),
        "stage": ("choice", True, ["New", "Contacted", "Proposal sent", "Won", "Lost"]),
        "follow_up": ("date", False), "owner": ("text", False), "notes": ("long", False)}},
    "documents": {"title": "Document request", "order": "x.needed_by", "fields": {
        "client_id": ("client", True), "item": ("text", True), "purpose": ("text", False), "needed_by": ("date", True),
        "status": ("choice", True, ["Pending", "Received", "Not required"]), "received_on": ("date", False), "notes": ("long", False)}},
    "notices": {"title": "Notice", "order": "x.reply_by", "fields": {
        "client_id": ("client", True), "law": ("choice", True, ["Income Tax", "GST", "TDS", "ROC", "Other"]),
        "section": ("text", False), "ref_no": ("text", True), "notice_date": ("date", True), "reply_by": ("date", True),
        "hearing_on": ("date", False), "demand": ("num", False), "assigned_to": ("text", False),
        "status": ("choice", True, ["Open", "Reply drafted", "Replied", "Closed"]), "notes": ("long", False)}},
    "udin": {"title": "UDIN entry", "order": "x.signed_on DESC", "fields": {
        "client_id": ("client", True), "document": ("text", True), "signed_by": ("text", True), "signed_on": ("date", True),
        "udin": ("text", False), "generated_on": ("date", False), "notes": ("long", False)}},
    "dsc": {"title": "DSC", "order": "x.valid_to", "fields": {
        "client_id": ("client", True), "holder": ("text", True), "valid_to": ("date", True),
        "custody": ("choice", True, ["In office", "With client"]), "location": ("text", False), "notes": ("long", False)}},
    "timesheets": {"title": "Time entry", "order": "x.date DESC, x.id DESC", "fields": {
        "client_id": ("client", True), "date": ("date", True), "hours": ("num", True), "work": ("text", True),
        "billable": ("choice", True, ["Yes", "No"])}},
}
CHECKLISTS = {
    "GST monthly": ["Sales register", "Purchase register", "Credit and debit notes", "Bank statement", "E-way bill report"],
    "TDS quarterly": ["Deductee list with PAN", "TDS challans", "Rent, contract and professional bills", "Salary register"],
    "Tax audit": ["Trial balance", "Fixed asset additions with bills", "Stock statement", "Loan confirmations", "Cash book",
                  "MSME supplier list", "Related party details"],
    "Income-tax return": ["Form 130 (old Form 16)", "AIS and TIS", "Bank interest certificates", "Capital gains statement",
                          "Investment and insurance proofs"],
}


def spec(name):
    if name not in REGISTERS:
        raise Problem("Unknown register.", 404)
    return REGISTERS[name]


def udin_deadline(signed):
    """60 days with the signing day and the generation day both counted (ICAI FAQ)."""
    return signed + timedelta(days=59)


def decorate(name, r):
    today = date.today()
    if name == "udin":
        last = udin_deadline(date.fromisoformat(r["signed_on"]))
        r["last_date"], left = last.isoformat(), (last - today).days
        if r["udin"]:
            r["state"] = "Generated"
        else:
            r["state"] = "Time over" if left < 0 else f"{left + 1} day(s) left"
        r["alert"] = not r["udin"]
    elif name == "dsc":
        left = (date.fromisoformat(r["valid_to"]) - today).days
        r["state"] = "Expired" if left < 0 else "Expiring soon" if left <= 30 else "Valid"
    elif name == "notices":
        r["late"] = r["status"] in ("Open", "Reply drafted") and r["reply_by"] < today.isoformat()
    elif name == "documents":
        r["late"] = r["status"] == "Pending" and r["needed_by"] < today.isoformat()
    return r


def entries(name, where="1=1", args=()):
    s = spec(name)
    if "client_id" in s["fields"]:
        sql = f"""SELECT x.*, c.name AS client, c.phone, c.email, c.contact_person FROM {name} x
                  JOIN clients c ON c.id=x.client_id WHERE {where} ORDER BY {s['order']}"""
    else:
        sql = f"SELECT x.* FROM {name} x WHERE {where} ORDER BY {s['order']}"
    return [decorate(name, r) for r in db.query(sql, args)]


def read(name, data):
    v = {}
    for field, kind in spec(name)["fields"].items():
        label, raw = field.replace("_", " ").capitalize(), data.get(field)
        if kind[0] == "client":
            v[field] = get_client(raw)["id"]
        elif kind[0] == "date":
            v[field] = iso(raw, label).isoformat() if raw or kind[1] else None
        elif kind[0] == "num":
            v[field] = amount(raw, label)
        elif kind[0] == "choice":
            v[field] = raw or kind[2][0]
            if v[field] not in kind[2]:
                raise Problem(f"{label}: choose from the list.")
        else:
            v[field] = clean(raw, 3000 if kind[0] == "long" else 300)
            if kind[1] and not v[field]:
                raise Problem(f"{label} is required.")
    check(name, v)
    return v


def check(name, v):
    today = date.today().isoformat()
    if name == "documents":
        v["received_on"] = (v["received_on"] or today) if v["status"] == "Received" else None
    elif name == "notices" and v["reply_by"] < v["notice_date"]:
        raise Problem("The reply date is before the notice date.")
    elif name == "timesheets":
        if not 0 < v["hours"] <= 16:
            raise Problem("Hours must be more than 0 and up to 16.")
        if v["date"] > today:
            raise Problem("Time cannot be entered for a future date.")
    elif name == "udin":
        if v["signed_on"] > today:
            raise Problem("The signing date cannot be in the future.")
        v["udin"] = v["udin"].upper().replace(" ", "")
        if v["udin"]:
            if not re.fullmatch(r"\d{8}[A-Z0-9]{10}", v["udin"]):
                raise Problem("A UDIN has 18 characters: year (2), membership number (6), then 10 letters and digits.")
            v["generated_on"] = v["generated_on"] or today
            made = date.fromisoformat(v["generated_on"])
            if v["generated_on"] < v["signed_on"] or v["generated_on"] > today:
                raise Problem("The UDIN date must be between the signing date and today.")
            if v["udin"][:2] != f"{made.year % 100:02d}":
                raise Problem("The first two digits of the UDIN do not match the year it was generated.")
            if made > udin_deadline(date.fromisoformat(v["signed_on"])):
                raise Problem("The UDIN is dated after the 60-day limit. Please check both dates.")
        else:
            v["generated_on"] = None


@bp.get("/api/reg/<name>")
@login_required
def list_entries(name):
    me = current_user()
    if name == "timesheets" and me["role"] != "admin":
        return jsonify(entries(name, "x.user_id=?", (me["id"],)))
    return jsonify(entries(name))


@bp.post("/api/reg/<name>")
@login_required
def add_entry(name):
    v, me = read(name, body()), current_user()
    if name == "timesheets":
        v.update(user_id=me["id"], person=me["name"])
    rid = db.execute(f"INSERT INTO {name}({','.join(v)}) VALUES({','.join('?' * len(v))})", list(v.values()))
    note(f"{spec(name)['title']} added: {v.get('name') or v.get('item') or v.get('ref_no') or v.get('document') or v.get('holder') or v.get('work')}")
    return jsonify(id=rid)


def own_or_proprietor(name, rid):
    spec(name)
    row, me = db.one(f"SELECT * FROM {name} WHERE id=?", (rid,)), current_user()
    if not row:
        raise Problem("This entry no longer exists.", 404)
    if name == "timesheets" and me["role"] != "admin" and row["user_id"] != me["id"]:
        raise Problem("You can change only your own time.", 403)
    return row


@bp.put("/api/reg/<name>/<int:rid>")
@login_required
def edit_entry(name, rid):
    row = own_or_proprietor(name, rid)
    v = read(name, {**row, **body()})
    db.execute(f"UPDATE {name} SET {','.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), rid])
    note(f"{spec(name)['title']} changed (no. {rid})")
    return jsonify(ok=True)


@bp.delete("/api/reg/<name>/<int:rid>")
@login_required
def delete_entry(name, rid):
    own_or_proprietor(name, rid)
    if name != "timesheets" and current_user()["role"] != "admin":
        raise Problem("Only the proprietor can delete this.", 403)
    db.execute(f"DELETE FROM {name} WHERE id=?", (rid,))
    note(f"{spec(name)['title']} deleted (no. {rid})")
    return jsonify(ok=True)


@bp.get("/api/checklists")
@login_required
def checklists():
    return jsonify(CHECKLISTS)


@bp.post("/api/checklists")
@login_required
def apply_checklist():
    d = body()
    client, name, by = get_client(d.get("client_id")), d.get("checklist"), iso(d.get("needed_by"), "Needed by").isoformat()
    if name not in CHECKLISTS:
        raise Problem("Choose a checklist.")
    made = 0
    for item in CHECKLISTS[name]:
        if not db.one("SELECT 1 FROM documents WHERE client_id=? AND item=? AND purpose=? AND status='Pending'", (client["id"], item, name)):
            db.execute("INSERT INTO documents(client_id,item,purpose,needed_by) VALUES(?,?,?,?)", (client["id"], item, name, by))
            made += 1
    note(f"{name} checklist sent to {client['name']}: {made} item(s)")
    return jsonify(created=made)


@bp.post("/api/leads/<int:lid>/convert")
@admin_required
def convert_lead(lid):
    lead = own_or_proprietor("leads", lid)
    if lead["client_id"]:
        raise Problem("This lead is already a client.")
    if db.one("SELECT 1 FROM clients WHERE name=?", (lead["name"],)):
        raise Problem("A client with this name already exists.")
    marker = lead["notes"] if lead["notes"].startswith("Demo data") else ""
    cid = db.execute("INSERT INTO clients(name,contact_person,phone,email,services,assigned_to,notes) VALUES(?,?,?,?,?,?,?)",
                     (lead["name"], lead["contact_person"], lead["phone"], lead["email"], lead["services"], lead["owner"], marker))
    db.execute("UPDATE leads SET stage='Won', client_id=? WHERE id=?", (cid, lid))
    note(f"Lead converted to client: {lead['name']}")
    return jsonify(id=cid)
