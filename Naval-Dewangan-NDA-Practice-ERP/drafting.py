"""Drafting desk. Letters are put together on this server from the office records and fixed templates.

No AI service and no other outside service is used. Nothing typed or recorded here leaves the server.
"""
import json

from flask import Blueprint, jsonify

import db
import registers
from compliance import filings
from core import Problem, body, clean, firm, get_client, login_required, note
from rules import TITLES, dmy, inr, to_date

bp = Blueprint("drafting", __name__)
KINDS = {"notice": "Reply to a notice", "documents": "Reminder for pending documents", "findings": "Compliance findings for the client",
         "status": "Monthly status update to the client"}
# law: whom the reply is addressed to, and the papers usually attached
OFFICES = {"Income Tax": ("The Assessing Officer\nIncome-tax Department", ["Computation of income", "Audited accounts and tax audit report", "Ledger extracts and bank statements relied on"]),
           "GST": ("The Proper Officer\nGoods and Services Tax Department", ["GSTR-1 and GSTR-3B for the period", "Reconciliation statement", "Invoice-wise working"]),
           "TDS": ("The Assessing Officer (TDS)\nIncome-tax Department", ["TDS statement and its acknowledgement", "Challan details", "Deductee-wise working with PAN"]),
           "ROC": ("The Registrar of Companies", ["Copies of the forms filed and challans", "Board resolution, where needed"]),
           "Other": ("The Officer concerned", ["Papers relied on"])}


def day(value):
    return dmy(to_date(value))


def points(text):
    """One numbered point for each line the office has written."""
    rows = [x.strip(" -\t") for x in text.splitlines() if x.strip(" -\t")]
    return rows or ["[TO CONFIRM: explanation on facts]"]


def notice_reply(client, data, extra, f):
    n = next(iter(registers.entries("notices", "x.id=? AND x.client_id=?", (data.get("notice_id"), client["id"]))), None)
    if not n:
        raise Problem("Choose a notice. Add it in the Notices register first.")
    to, papers = OFFICES[n["law"]]
    ids = [f"{k}: {v}" for k, v in (("PAN", client["pan"]), ("GSTIN", client["gstin"])) if v]
    under = f" under section {n['section']}" if n["section"] else ""
    facts = points("\n".join(x for x in (n["notes"], extra) if x))
    demand = f"\n   The amount mentioned in the notice is {inr(n['demand'])}. [TO CONFIRM: accepted, disputed or already paid]" if n["demand"] else ""
    return (f"Reply to notice {n['ref_no']}", f"""To,
{to}
[TO CONFIRM: ward, circle or range, and address]

Subject: Reply to notice{under}, reference {n['ref_no']} dated {day(n['notice_date'])}
{client['name']}{chr(10) + ', '.join(ids) if ids else ''}

Respected Sir or Madam,

We write on behalf of our client named above, with reference to the notice. The reply is due by {day(n['reply_by'])}.

1. Background
   [TO CONFIRM: period covered and nature of business]{demand}

2. Submissions on facts
""" + "\n".join(f"   2.{i} {x}" for i, x in enumerate(facts, 1)) + """

3. Submissions on law
   [TO CONFIRM: provisions relied on]

4. Papers attached
""" + "\n".join(f"   4.{i} {x}" for i, x in enumerate(papers, 1)) + f"""

5. Request
   We request you to take this reply on record and to drop the proposed action. If any further detail is needed, please give us an opportunity of being heard before an order is passed.

Yours faithfully,

For {f['name']}
Chartered Accountants

[TO CONFIRM: name of the proprietor, membership number and letter of authority]""")


def letter(client, f, text):
    return f"Dear {client['contact_person'] or 'Sir or Madam'},\n\n{text}\n\nRegards,\n{f['name']}\n{f['phone']}"


def document_reminder(client, data, extra, f):
    rows = registers.entries("documents", "x.client_id=? AND x.status='Pending'", (client["id"],))
    if not rows:
        raise Problem("No documents are pending from this client.")
    items = "\n".join(f"{i}. {r['item']}{' for ' + r['purpose'] if r['purpose'] else ''}, needed by {day(r['needed_by'])}" for i, r in enumerate(rows, 1))
    return (f"Documents needed: {client['name']}", letter(client, f, "To complete your work on time, we still need these documents:\n\n" + items
            + "\n\nIf you have already sent any of them, please tell us and we will correct our record." + (f"\n\n{extra}" if extra else "")))


def findings(client, data, extra, f):
    runs = db.query("SELECT kind,as_on,result FROM runs WHERE id IN (SELECT MAX(id) FROM runs WHERE client_id=? GROUP BY kind)", (client["id"],))
    if not runs:
        raise Problem("Run a compliance check for this client first.")
    parts = []
    for i, r in enumerate(runs, 1):
        res = json.loads(r["result"])
        parts.append(f"{i}. {TITLES[r['kind']]} (as on {day(r['as_on'])})\n   {res['note']}\n   What to do: {res['action']}")
    return (f"Compliance review: {client['name']}", letter(client, f, "We have reviewed your records. Our findings are below.\n\n" + "\n\n".join(parts)
            + (f"\n\n{extra}" if extra else "") + "\n\nThese findings are based on the data you gave us. Please call us to settle the next steps."))


def status_update(client, data, extra, f):
    rows = filings("f.client_id=? AND f.due>=date('now','localtime','-45 day') AND f.due<=date('now','localtime','+20 day')", (client["id"],))
    rows = [r for r in rows if r["status"] != "Not applicable"]
    if not rows:
        raise Problem("No filings are recorded for this client in this period.")
    done = [f"- {r['service']}, {r['period_label']}: filed on {day(r['filed_on'])}, reference {r['ack_no']}" for r in rows if r["status"] == "Filed"]
    left = [f"- {r['service']}, {r['period_label']}: due {day(r['due'])}{' (overdue)' if r['late'] else ''}"
            + (", waiting for details from you" if r["status"] == "Waiting for client" else "") for r in rows if r["status"] != "Filed"]
    text = "Here is the position of your filings.\n"
    if done:
        text += "\nCompleted\n" + "\n".join(done) + "\n"
    if left:
        text += "\nPending\n" + "\n".join(left) + "\n"
    if extra:
        text += f"\n{extra}\n"
    return f"Status of filings: {client['name']}", letter(client, f, text.rstrip())


MAKERS = {"notice": notice_reply, "documents": document_reminder, "findings": findings, "status": status_update}


@bp.get("/api/drafts")
@login_required
def kinds():
    return jsonify(KINDS)


@bp.post("/api/drafts")
@login_required
def make():
    d = body()
    client = get_client(d.get("client_id"))
    if d.get("kind") not in MAKERS:
        raise Problem("Choose what to draft.")
    subject, text = MAKERS[d["kind"]](client, d, clean(d.get("extra"), 6000), firm())
    note(f"Draft prepared for {client['name']}: {KINDS[d['kind']]}")
    return jsonify(subject=subject, text=text, to_confirm=text.count("[TO CONFIRM"))
