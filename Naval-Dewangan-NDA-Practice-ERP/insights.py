"""Alerts, client 360 view with a health score, practice MIS, activity log and backup."""
import io
import json
import re
import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path

from flask import Blueprint, jsonify, send_file

import db
import duedates
import registers
import rules
from billing import all_invoices, ageing, unbilled
from compliance import filings, soon
from core import (FIRM_DEFAULT, Problem, admin_required, amount, body, clean, firm, get_client, is_proprietor,
                  login_required, note, workbook)

bp = Blueprint("insights", __name__)


@bp.get("/api/alerts")
@login_required
def alerts():
    """Everything that needs somebody this week, from every module."""
    today, week, out = date.today().isoformat(), soon(), []

    def add(kind, page, client, text, due, late):
        out.append({"kind": kind, "page": page, "client": client, "text": text, "due": due, "late": bool(late)})
    for f in filings("f.status NOT IN ('Filed','Not applicable') AND f.due<=?", (week,)):
        add("Filing", "filings", f["client"], f"{f['service']}, {f['period_label']}: {f['status'].lower()}", f["due"], f["late"])
    for n in registers.entries("notices", "x.status IN ('Open','Reply drafted') AND x.reply_by<=?", (soon(10),)):
        add("Notice", "notices", n["client"], f"{n['law']} notice {n['ref_no']}: reply due", n["reply_by"], n["late"])
    for u in registers.entries("udin", "COALESCE(x.udin,'')=''"):
        add("UDIN", "udin", u["client"], f"{u['document']}: UDIN not generated, {u['state'].lower()}", u["last_date"], u["last_date"] < today)
    for d in registers.entries("dsc", "x.valid_to<=?", (soon(30),)):
        add("DSC", "dsc", d["client"], f"DSC of {d['holder']}: {d['state'].lower()}", d["valid_to"], d["state"] == "Expired")
    for d in registers.entries("documents", "x.status='Pending' AND x.needed_by<?", (today,)):
        add("Document", "documents", d["client"], f"{d['item']} not received", d["needed_by"], True)
    for x in registers.entries("leads", "x.stage NOT IN ('Won','Lost') AND x.follow_up<=?", (today,)):
        add("Lead", "leads", x["name"], f"Follow up ({x['stage'].lower()})", x["follow_up"], x["follow_up"] < today)
    return jsonify(sorted(out, key=lambda a: a["due"]))


def health(late_filings, late_tasks, pending_docs, open_notices, exceptions, old_fees):
    """100 less fixed marks for each weak area. Every deduction is shown, so the score can be explained."""
    parts = [("Overdue filings", late_filings, 12, 36), ("Overdue tasks", late_tasks, 5, 15), ("Documents overdue", pending_docs, 3, 12),
             ("Open notices", open_notices, 8, 16), ("Compliance check areas with exceptions", exceptions, 4, 12),
             ("Invoices unpaid over 60 days", old_fees, 5, 9)]
    reasons = [{"reason": name, "count": n, "marks": min(n * each, cap)} for name, n, each, cap in parts if n]
    score = 100 - sum(r["marks"] for r in reasons)
    return {"score": score, "band": "Good" if score >= 80 else "Watch" if score >= 60 else "At risk", "reasons": reasons}


def client_facts(cid, proprietor=True):
    """The fee line of the score uses billing data, so only the proprietor's view includes it."""
    today = date.today().isoformat()
    f = filings("f.client_id=?", (cid,))
    t = db.query("SELECT * FROM tasks WHERE client_id=? ORDER BY (status='Done'), due_date", (cid,))
    d = registers.entries("documents", "x.client_id=?", (cid,))
    n = registers.entries("notices", "x.client_id=?", (cid,))
    runs = db.query("SELECT kind,as_on,result FROM runs WHERE id IN (SELECT MAX(id) FROM runs WHERE client_id=? GROUP BY kind)", (cid,))
    checks = [{"area": rules.TITLES[r["kind"]], "as_on": r["as_on"], "exceptions": json.loads(r["result"])["exceptions"],
               "note": json.loads(r["result"])["note"]} for r in runs]
    inv = all_invoices("i.client_id=?", (cid,)) if proprietor else []
    score = health(sum(x["late"] for x in f), sum(x["status"] != "Done" and x["due_date"] < today for x in t), sum(x["late"] for x in d),
                   sum(x["status"] in ("Open", "Reply drafted") for x in n), sum(c["exceptions"] > 0 for c in checks),
                   sum(i["due"] > 0 and i["age"] > 60 for i in inv))
    return {"filings": f, "tasks": t, "documents": d, "notices": n, "checks": checks, "invoices": inv, "health": score}


@bp.get("/api/clients/<int:cid>/360")
@login_required
def client_360(cid):
    proprietor = is_proprietor()
    return jsonify(client=get_client(cid), **client_facts(cid, proprietor),
                   hours=db.one("SELECT COALESCE(SUM(hours),0) h FROM timesheets WHERE client_id=?", (cid,))["h"])


def months_back(n):
    today = date.today()
    return [f"{y}-{m:02d}" for y, m in (duedates.shift(today.year, today.month, -k) for k in range(n - 1, -1, -1))]


def mis():
    today, fy = date.today(), duedates.fy_of(date.today())
    start = date(fy, 4, 1).isoformat()
    inv = all_invoices()
    issued = [i for i in inv if i["status"] == "Issued"]
    receipts = db.query("SELECT date,amount,tds FROM receipts")
    trend = [{"month": m, "label": duedates.label(m), "billed": round(sum(i["taxable"] for i in issued if i["date"][:7] == m), 2),
              "collected": round(sum(r["amount"] for r in receipts if r["date"][:7] == m), 2)} for m in months_back(6)]
    done = db.query("SELECT code,due,filed_on FROM filings WHERE status='Filed' AND filed_on IS NOT NULL AND due>=?", (start,))
    by_module = {}
    for f in done:
        b = by_module.setdefault(duedates.SERVICES[f["code"]][1], {"module": duedates.SERVICES[f["code"]][1], "filed": 0, "on_time": 0})
        b["filed"] += 1
        b["on_time"] += f["filed_on"] <= f["due"]
    since = (today - timedelta(days=29)).isoformat()
    team = db.query("""SELECT u.name, COALESCE(SUM(t.hours),0) AS hours, COALESCE(SUM(CASE WHEN t.billable='Yes' THEN t.hours END),0) AS billable
                       FROM users u LEFT JOIN timesheets t ON t.user_id=u.id AND t.date>=? GROUP BY u.id ORDER BY hours DESC, u.name""", (since,))
    cost = {r["client_id"]: r for r in db.query("""SELECT t.client_id, SUM(t.hours) AS hours, SUM(t.hours*COALESCE(u.cost_rate,0)) AS cost FROM timesheets t
                                                   LEFT JOIN users u ON u.id=t.user_id WHERE t.date>=? GROUP BY t.client_id""", (start,))}
    clients = []
    for c in db.query("SELECT id,name FROM clients WHERE status='Active' ORDER BY name"):
        fees = round(sum(i["taxable"] for i in issued if i["client_id"] == c["id"] and i["date"] >= start), 2)
        k = cost.get(c["id"], {"hours": 0, "cost": 0})
        clients.append({"client": c["name"], "fees": fees, "hours": k["hours"], "cost": round(k["cost"], 2), "margin": round(fees - k["cost"], 2),
                        "outstanding": round(sum(i["due"] for i in issued if i["client_id"] == c["id"]), 2), **client_facts(c["id"])["health"]})
    clients.sort(key=lambda x: x["margin"])
    return {"fy": duedates.label(f"FY{fy}"), "trend": trend, "modules": list(by_module.values()), "team": team, "clients": clients,
            "billed": round(sum(i["taxable"] for i in issued if i["date"] >= start), 2),
            "collected": round(sum(r["amount"] for r in receipts if r["date"] >= start), 2),
            "outstanding": round(sum(i["due"] for i in issued), 2), "unbilled": round(sum(u["amount"] for u in unbilled()[1]), 2),
            "on_time": round(100 * sum(f["filed_on"] <= f["due"] for f in done) / len(done)) if done else None}


@bp.get("/api/mis")
@admin_required
def mis_page():
    return jsonify(mis())


@bp.get("/api/mis/export")
@admin_required
def mis_export():
    m, aged = mis(), ageing(all_invoices())
    keys = ["client", "0-30 days", "31-60 days", "61-90 days", "Over 90 days", "total"]
    return workbook([
        ("Summary", ["Measure", "Value"], [["Year", m["fy"]], ["Fees billed (before GST)", m["billed"]], ["Collected", m["collected"]],
                                          ["Outstanding", m["outstanding"]], ["Filed but not billed", m["unbilled"]], ["Filed on time %", m["on_time"]]]),
        ("Six-month trend", ["Month", "Billed", "Collected"], [[t["label"], t["billed"], t["collected"]] for t in m["trend"]]),
        ("Clients", ["Client", "Fees", "Hours", "Cost of time", "Margin", "Outstanding", "Health score"],
         [[c["client"], c["fees"], c["hours"], c["cost"], c["margin"], c["outstanding"], c["score"]] for c in m["clients"]]),
        ("Team, last 30 days", ["Person", "Hours", "Billable hours"], [[t["name"], t["hours"], t["billable"]] for t in m["team"]]),
        ("Ageing", [k.capitalize() for k in keys], [[a[k] for k in keys] for a in aged])], "Practice_MIS.xlsx")


@bp.get("/api/activity")
@admin_required
def activity():
    return jsonify(db.query("SELECT * FROM activity ORDER BY id DESC LIMIT 200"))


@bp.get("/api/firm")
@login_required
def get_firm():
    return jsonify(firm())


@bp.put("/api/firm")
@admin_required
def set_firm():
    d = body()
    v = {k: clean(d.get(k), 300) for k in FIRM_DEFAULT}
    v["gstin"] = v["gstin"].upper()
    if not v["name"]:
        raise Problem("Firm name is required.")
    if v["gstin"] and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", v["gstin"]):
        raise Problem("GSTIN format is wrong.")
    if amount(v["gst_rate"], "GST rate") > 40:
        raise Problem("GST rate looks wrong.")
    db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('firm',?)", (json.dumps(v),))
    note("Firm profile changed")
    return jsonify(ok=True)


@bp.put("/api/team/<int:uid>/rate")
@admin_required
def set_rate(uid):
    db.execute("UPDATE users SET cost_rate=? WHERE id=?", (amount(body().get("rate"), "Cost per hour"), uid))
    note("Cost per hour changed")
    return jsonify(ok=True)


@bp.get("/api/backup")
@admin_required
def backup():
    """A consistent copy of the database, taken while the app is running."""
    path = Path(tempfile.mkdtemp()) / "practice_backup.db"
    src, dst = sqlite3.connect(db.DB_PATH), sqlite3.connect(path)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    data = path.read_bytes()
    path.unlink()
    path.parent.rmdir()
    return send_file(io.BytesIO(data), as_attachment=True, download_name=f"practice_backup_{date.today():%Y%m%d}.db")
