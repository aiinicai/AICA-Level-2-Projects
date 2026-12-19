"""Fee billing: GST invoices, receipts with TDS, outstanding and ageing. Proprietor only."""
import json
import re
from datetime import date

from flask import Blueprint, jsonify

import db
import duedates
from core import Problem, admin_required, amount, body, clean, current_user, firm, get_client, iso, note

bp = Blueprint("billing", __name__)
SAC = {"GST": "998231", "TDS": "998231", "Income Tax": "998231", "Audit": "998221", "ROC": "998231", "Payroll": "998223"}
BUCKETS = ["0-30 days", "31-60 days", "61-90 days", "Over 90 days"]
ONES = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen "
        "Seventeen Eighteen Nineteen").split()
TENS = "x x Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def words(n):
    """Whole number in Indian words."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f" {ONES[n % 10]}" if n % 10 else "")
    for size, name in ((10000000, "Crore"), (100000, "Lakh"), (1000, "Thousand"), (100, "Hundred")):
        if n >= size:
            return f"{words(n // size)} {name}" + (f" {words(n % size)}" if n % size else "")


def rupees(value):
    paise = round(value * 100)
    text = f"Rupees {words(paise // 100)}"
    return text + (f" and {words(paise % 100)} Paise only" if paise % 100 else " only")


def gst(taxable, firm_gstin, pos, rate):
    """CGST and SGST inside the firm's state, IGST outside. No tax if the firm has no GSTIN."""
    if not firm_gstin:
        return 0.0, 0.0, 0.0
    if pos == firm_gstin[:2]:
        half = round(taxable * rate / 200, 2)
        return half, half, 0.0
    return 0.0, 0.0, round(taxable * rate / 100, 2)


def read_lines(data):
    lines = []
    for x in data.get("lines") or []:
        text, value = clean(x.get("description"), 300), amount(x.get("amount"), "Fee")
        if text and value:
            lines.append({"description": text, "sac": clean(x.get("sac"), 8) or "998231", "amount": value})
    if not lines:
        raise Problem("Enter at least one line with a description and an amount.")
    return lines


def save_draft(client, lines, pos="", iid=None, inv_date=None):
    f = firm()
    pos = pos or (client["gstin"] or f["gstin"] or "22")[:2]
    if not re.fullmatch(r"\d\d", pos):
        raise Problem("Place of supply is the two-digit state code.")
    taxable = round(sum(x["amount"] for x in lines), 2)
    c, s, i = gst(taxable, f["gstin"], pos, float(f["gst_rate"] or 0))
    v = {"client_id": client["id"], "date": (inv_date or date.today()).isoformat(), "pos": pos, "lines": json.dumps(lines),
         "taxable": taxable, "cgst": c, "sgst": s, "igst": i, "total": round(taxable + c + s + i, 2)}
    if iid:
        db.execute(f"UPDATE invoices SET {','.join(k + '=?' for k in v)} WHERE id=?", [*v.values(), iid])
        return iid
    return db.execute(f"INSERT INTO invoices({','.join(v)}) VALUES({','.join('?' * len(v))})", list(v.values()))


def get_invoice(iid):
    inv = db.one("SELECT i.*, c.name AS client, c.gstin, c.city, c.phone, c.email, c.contact_person, c.notes AS cnotes "
                 "FROM invoices i JOIN clients c ON c.id=i.client_id WHERE i.id=?", (iid,))
    if not inv:
        raise Problem("Invoice not found.", 404)
    return inv


def all_invoices(where="1=1", args=()):
    today, rows = date.today(), db.query(f"""SELECT i.*, c.name AS client, c.phone, c.email, c.contact_person,
        COALESCE((SELECT SUM(amount+tds) FROM receipts r WHERE r.invoice_id=i.id),0) AS settled
        FROM invoices i JOIN clients c ON c.id=i.client_id WHERE {where} ORDER BY i.date DESC, i.id DESC""", args)
    for r in rows:
        r["lines"] = json.loads(r["lines"])
        r["due"] = round(r["total"] - r["settled"], 2) if r["status"] == "Issued" else 0.0
        r["age"] = (today - date.fromisoformat(r["date"])).days
        r["state"] = r["status"] if r["status"] != "Issued" else "Paid" if r["due"] <= 0 else "Part paid" if r["settled"] else "Unpaid"
        r["bucket"] = BUCKETS[0 if r["age"] <= 30 else 1 if r["age"] <= 60 else 2 if r["age"] <= 90 else 3]
    return rows


def ageing(rows):
    out = {}
    for r in rows:
        if r["due"] > 0:
            o = out.setdefault(r["client"], {"client": r["client"], "phone": r["phone"], "email": r["email"],
                                             "contact_person": r["contact_person"], **{b: 0.0 for b in BUCKETS}, "total": 0.0})
            o[r["bucket"]] = round(o[r["bucket"]] + r["due"], 2)
            o["total"] = round(o["total"] + r["due"], 2)
    return sorted(out.values(), key=lambda x: -x["total"])


def unbilled():
    rows = db.query("""SELECT f.id,f.client_id,f.code,f.period,c.name AS client,s.fee FROM filings f JOIN clients c ON c.id=f.client_id
                       JOIN client_services s ON s.client_id=f.client_id AND s.code=f.code
                       WHERE f.status='Filed' AND f.invoice_id IS NULL AND s.fee>0 ORDER BY c.name,f.due""")
    out = {}
    for r in rows:
        o = out.setdefault(r["client_id"], {"client_id": r["client_id"], "client": r["client"], "count": 0, "amount": 0.0})
        o["count"] += 1
        o["amount"] += r["fee"]
    return rows, list(out.values())


@bp.get("/api/billing")
@admin_required
def overview():
    rows = all_invoices()
    receipts = db.query("""SELECT r.*, i.no, c.name AS client FROM receipts r JOIN invoices i ON i.id=r.invoice_id
                           JOIN clients c ON c.id=i.client_id ORDER BY r.date DESC, r.id DESC""")
    return jsonify(invoices=rows, ageing=ageing(rows), buckets=BUCKETS, receipts=receipts, unbilled=unbilled()[1])


@bp.post("/api/invoices")
@admin_required
def add_invoice():
    d = body()
    client = get_client(d.get("client_id"))
    iid = save_draft(client, read_lines(d), clean(d.get("pos")), inv_date=iso(d.get("date"), "Invoice date"))
    note(f"Draft invoice for {client['name']}")
    return jsonify(id=iid)


@bp.put("/api/invoices/<int:iid>")
@admin_required
def edit_invoice(iid):
    inv, d = get_invoice(iid), body()
    if inv["status"] != "Draft":
        raise Problem("An issued invoice cannot be changed. Cancel it and make a new one.")
    save_draft(get_client(inv["client_id"]), read_lines(d), clean(d.get("pos")), iid, iso(d.get("date"), "Invoice date"))
    note(f"Edited draft invoice for {inv['client']}")
    return jsonify(ok=True)


@bp.post("/api/invoices/from-work")
@admin_required
def from_work():
    """One draft invoice for all filed and unbilled work of a client."""
    client = get_client(body().get("client_id"))
    items = [r for r in unbilled()[0] if r["client_id"] == client["id"]]
    if not items:
        raise Problem("No filed and unbilled work for this client.")
    lines = [{"description": f"{duedates.SERVICES[r['code']][0]}, {duedates.label(r['period'])}",
              "sac": SAC[duedates.SERVICES[r["code"]][1]], "amount": r["fee"]} for r in items]
    iid = save_draft(client, lines)
    with db.connect() as con:
        con.executemany("UPDATE filings SET invoice_id=? WHERE id=?", [(iid, r["id"]) for r in items])
    note(f"Draft invoice from {len(items)} filing(s) of {client['name']}")
    return jsonify(id=iid)


def issue(iid):
    """Numbers are given only here, one after the other for the year, so drafts leave no gaps."""
    inv = get_invoice(iid)
    if inv["status"] != "Draft":
        raise Problem("This invoice is already issued or cancelled.")
    d = date.fromisoformat(inv["date"])
    if d > date.today():
        raise Problem("The invoice date cannot be in the future.")
    fy = duedates.fy_of(d)
    prefix = ("DEMO" if (inv["cnotes"] or "").startswith("Demo data") else "NDA") + f"/{fy % 100:02d}-{(fy + 1) % 100:02d}/"
    with db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        last, last_date = con.execute("SELECT MAX(CAST(substr(no,?) AS INTEGER)), MAX(date) FROM invoices WHERE no LIKE ?",
                                      (len(prefix) + 1, prefix + "%")).fetchone()
        if last_date and inv["date"] < last_date:
            raise Problem(f"The last invoice is dated {last_date}. Use that date or a later one.")
        no = f"{prefix}{(last or 0) + 1:03d}"
        con.execute("UPDATE invoices SET no=?, status='Issued' WHERE id=? AND status='Draft'", (no, iid))
    return no


@bp.post("/api/invoices/<int:iid>/issue")
@admin_required
def issue_invoice(iid):
    no = issue(iid)
    note(f"Issued invoice {no}")
    return jsonify(no=no)


@bp.post("/api/invoices/<int:iid>/cancel")
@admin_required
def cancel_invoice(iid):
    inv, reason = get_invoice(iid), clean(body().get("reason"), 300)
    if inv["status"] == "Cancelled":
        raise Problem("This invoice is already cancelled.")
    if db.one("SELECT 1 FROM receipts WHERE invoice_id=?", (iid,)):
        raise Problem("A receipt is recorded against this invoice. Remove the receipt first.")
    if inv["status"] == "Issued" and not reason:
        raise Problem("Write the reason for cancelling.")
    with db.connect() as con:
        con.execute("UPDATE filings SET invoice_id=NULL WHERE invoice_id=?", (iid,))
        if inv["status"] == "Draft":
            con.execute("DELETE FROM invoices WHERE id=?", (iid,))
        else:
            con.execute("UPDATE invoices SET status='Cancelled', cancel_reason=? WHERE id=?", (reason, iid))
    note(f"Cancelled invoice {inv['no'] or '(draft)'} of {inv['client']}")
    return jsonify(ok=True)


@bp.get("/api/invoices/<int:iid>")
@admin_required
def one_invoice(iid):
    inv = get_invoice(iid)
    inv.pop("cnotes")
    inv["lines"] = json.loads(inv["lines"])
    inv["words"] = rupees(inv["total"])
    return jsonify(invoice=inv, firm=firm())


@bp.post("/api/receipts")
@admin_required
def add_receipt():
    d = body()
    inv = next(iter(all_invoices("i.id=?", (d.get("invoice_id"),))), None)
    if not inv or inv["status"] != "Issued":
        raise Problem("Choose an issued invoice.")
    got, tds, on = amount(d.get("amount"), "Amount"), amount(d.get("tds"), "TDS"), iso(d.get("date"), "Receipt date")
    if not got + tds:
        raise Problem("Enter the amount received.")
    if on > date.today():
        raise Problem("The receipt date cannot be in the future.")
    if on.isoformat() < inv["date"]:
        raise Problem("The receipt date is before the invoice date.")
    if round(got + tds, 2) > inv["due"]:
        raise Problem(f"Only ₹{inv['due']:,.2f} is outstanding on this invoice.")
    db.execute("INSERT INTO receipts(invoice_id,date,amount,tds,mode,ref,added_by) VALUES(?,?,?,?,?,?,?)",
               (inv["id"], on.isoformat(), got, tds, clean(d.get("mode"), 30), clean(d.get("ref"), 80), current_user()["name"]))
    note(f"Receipt of {got:.2f} and TDS {tds:.2f} against {inv['no']}")
    return jsonify(ok=True)


@bp.delete("/api/receipts/<int:rid>")
@admin_required
def delete_receipt(rid):
    r = db.one("SELECT r.*, i.no FROM receipts r JOIN invoices i ON i.id=r.invoice_id WHERE r.id=?", (rid,))
    if not r:
        raise Problem("Receipt not found.", 404)
    db.execute("DELETE FROM receipts WHERE id=?", (rid,))
    note(f"Removed receipt of {r['amount']:.2f} against {r['no']}")
    return jsonify(ok=True)
