"""Statutory filings: services per client, work generation, maker-checker review and due-date extensions."""
import re
from datetime import date, timedelta

from flask import Blueprint, jsonify, request

import db
import duedates
from core import (Problem, admin_required, amount, body, clean, current_user, get_client, is_proprietor, iso,
                  login_required, note)

bp = Blueprint("compliance", __name__)
STATES = ["Not started", "Waiting for client", "In progress", "Ready for review", "Filed", "Not applicable"]
CLOSED = ("Filed", "Not applicable")


@bp.get("/api/services")
@login_required
def services():
    return jsonify([{"code": c, "name": s[0], "module": s[1], "due": s[3], "review": s[4]} for c, s in duedates.SERVICES.items()])


@bp.get("/api/clients/<int:cid>/services")
@login_required
def client_services(cid):
    rows = db.query("SELECT code,fee FROM client_services WHERE client_id=?", (cid,))
    if not is_proprietor():
        for r in rows:
            r["fee"] = None
    return jsonify(rows)


@bp.put("/api/clients/<int:cid>/services")
@admin_required
def set_services(cid):
    client, wanted = get_client(cid), {}
    for s in body().get("services") or []:
        if not isinstance(s, dict) or s.get("code") not in duedates.SERVICES:
            raise Problem("Unknown service.")
        wanted[s["code"]] = amount(s.get("fee"), "Fee")
    with db.connect() as con:
        con.execute("DELETE FROM client_services WHERE client_id=?", (cid,))
        con.executemany("INSERT INTO client_services(client_id,code,fee) VALUES(?,?,?)", [(cid, c, f) for c, f in wanted.items()])
    note(f"Set {len(wanted)} service(s) for {client['name']}")
    return jsonify(ok=True)


def effective_due(code, period, base):
    row = db.one("SELECT due FROM extensions WHERE code=? AND period=? AND base_due=?", (code, period, base))
    return row["due"] if row else base


def generate(month, only=None):
    """Create the work items whose normal due date falls in the month. Running it twice adds nothing."""
    made = 0
    rows = db.query("""SELECT s.client_id,s.code,c.entity_type,c.tax_audit,c.assigned_to FROM client_services s
                       JOIN clients c ON c.id=s.client_id WHERE c.status='Active'""")
    for r in rows:
        if only is not None and r["client_id"] not in only:
            continue
        for period, d in duedates.falling_in(r["code"], month, r["entity_type"] or "", r["tax_audit"] == "Yes"):
            base = d.isoformat()
            with db.connect() as con:
                made += con.execute("""INSERT OR IGNORE INTO filings(client_id,code,period,base_due,due,assigned_to) VALUES(?,?,?,?,?,?)""",
                                    (r["client_id"], r["code"], period, base, effective_due(r["code"], period, base), r["assigned_to"])).rowcount
    return made


def month_arg(value):
    value = clean(value) or date.today().strftime("%Y-%m")
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", value):
        raise Problem("Choose a month.")
    return value


def view(r):
    s = duedates.SERVICES[r["code"]]
    r.update(service=s[0], module=s[1], review=s[4], period_label=duedates.label(r["period"]),
             late=r["status"] not in CLOSED and r["due"] < date.today().isoformat())
    return r


def filings(where="1=1", args=()):
    return [view(r) for r in db.query(f"""SELECT f.*, c.name AS client, c.phone, c.email, c.contact_person FROM filings f
                                          JOIN clients c ON c.id=f.client_id WHERE {where} ORDER BY f.due, c.name, f.code""", args)]


@bp.get("/api/filings")
@login_required
def list_filings():
    month = month_arg(request.args.get("month"))
    return jsonify(month=month, rows=filings("substr(f.due,1,7)=? OR (f.due<? AND f.status NOT IN ('Filed','Not applicable'))", (month, month)))


@bp.post("/api/filings/generate")
@login_required
def generate_month():
    month = month_arg(body().get("month"))
    made = generate(month)
    note(f"Created {made} filing(s) due in {month}")
    return jsonify(created=made)


@bp.put("/api/filings/<int:fid>")
@login_required
def update_filing(fid):
    data, me = body(), current_user()
    old = db.one("SELECT f.*, c.name AS client FROM filings f JOIN clients c ON c.id=f.client_id WHERE f.id=?", (fid,))
    if not old:
        raise Problem("This filing no longer exists.", 404)
    service = duedates.SERVICES[old["code"]]
    status = data.get("status") or old["status"]
    if status not in STATES:
        raise Problem("Unknown status.")
    v = {"status": status, "assigned_to": clean(data.get("assigned_to", old["assigned_to"])),
         "ack_no": clean(data.get("ack_no", old["ack_no"]), 60), "remark": clean(data.get("remark", old["remark"]), 1000),
         "prepared_by": old["prepared_by"], "reviewed_by": old["reviewed_by"], "filed_on": old["filed_on"]}
    if old["status"] == "Filed" and status != "Filed":
        if me["role"] != "admin":
            raise Problem("Only the proprietor can reopen a filed return.", 403)
        if old["invoice_id"]:
            raise Problem("This filing is already billed. Cancel the invoice first.")
        v.update(filed_on=None, reviewed_by=None)
    if status == "Ready for review" and old["status"] != "Ready for review":
        v["prepared_by"] = me["name"]
    if old["status"] == "Ready for review" and status == "In progress" and not v["remark"]:
        raise Problem("Write what has to be corrected before sending it back.")
    if status == "Filed" and old["status"] != "Filed":
        if service[4]:
            if old["status"] != "Ready for review":
                raise Problem("This return must be marked Ready for review first.")
            if me["role"] != "admin":
                raise Problem("The proprietor has to review and file this return.", 403)
        if not v["ack_no"]:
            raise Problem("Enter the acknowledgement or challan number.")
        filed = iso(data.get("filed_on") or date.today().isoformat(), "Filing date")
        if filed > date.today():
            raise Problem("The filing date cannot be in the future.")
        v["filed_on"] = filed.isoformat()
        v["prepared_by"] = v["prepared_by"] or me["name"]
        v["reviewed_by"] = me["name"] if service[4] else None
    db.execute(f"UPDATE filings SET {','.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), fid])
    note(f"{old['client']}: {service[0]} {duedates.label(old['period'])} set to {status}")
    return jsonify(ok=True)


@bp.get("/api/extensions")
@login_required
def list_extensions():
    rows = db.query("SELECT * FROM extensions ORDER BY due DESC")
    for r in rows:
        r.update(service=duedates.SERVICES[r["code"]][0], period_label=duedates.label(r["period"]))
    return jsonify(rows)


@bp.post("/api/extensions")
@admin_required
def extend():
    """Move the due date once; every open filing with that normal due date follows."""
    data = body()
    f = db.one("SELECT * FROM filings WHERE id=?", (data.get("filing_id"),))
    if not f:
        raise Problem("Choose a filing.")
    new, ref = iso(data.get("due"), "New due date").isoformat(), clean(data.get("notification"), 200)
    if not ref:
        raise Problem("Enter the notification or circular number.")
    if new < f["base_due"]:
        raise Problem("The new date is before the normal due date.")
    with db.connect() as con:
        con.execute("INSERT OR REPLACE INTO extensions(code,period,base_due,due,notification,added_by) VALUES(?,?,?,?,?,?)",
                    (f["code"], f["period"], f["base_due"], new, ref, current_user()["name"]))
        moved = con.execute("UPDATE filings SET due=? WHERE code=? AND period=? AND base_due=? AND status NOT IN ('Filed','Not applicable')",
                            (new, f["code"], f["period"], f["base_due"])).rowcount
    note(f"Due date of {duedates.SERVICES[f['code']][0]} {duedates.label(f['period'])} moved to {new} ({ref})")
    return jsonify(moved=moved)


@bp.post("/api/advance-tax")
@login_required
def advance_tax():
    d = body()
    year = int(amount(d.get("fy"), "Year"))
    if not 2026 <= year <= 2099:
        raise Problem("Choose a tax year from 2026-27 onwards. Earlier years follow the 1961 Act.")
    paid = [amount(d.get(f"paid{i}"), "Amount paid") for i in (1, 2, 3, 4)]
    on = iso(d.get("balance_on"), "Date of paying the balance")
    return jsonify(duedates.advance_tax(year, amount(d.get("tax"), "Estimated tax"), amount(d.get("credits"), "TDS and TCS"), paid, on))


def soon(days=7):
    return (date.today() + timedelta(days=days)).isoformat()
