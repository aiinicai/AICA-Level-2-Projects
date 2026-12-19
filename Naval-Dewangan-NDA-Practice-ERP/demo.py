"""Fictitious demonstration data. Every name, number and e-mail here is invented."""
import re
import secrets
from datetime import date, timedelta

EMPLOYEES = [("Priya Sharma", "priya"), ("Rohit Verma", "rohit"), ("Ananya Iyer", "ananya"),
             ("Vikram Singh Rathore", "vikram"), ("Sneha Patil", "sneha"), ("Arjun Mehta", "arjun"),
             ("Kavita Nair", "kavita"), ("Imran Qureshi", "imran")]

# name, constitution, contact person, city, services, handled by (employee index)
CLIENTS = [
    ("Shree Balaji Steel Industries Pvt Ltd (Demo)", "Company", "Mr Ramesh Agarwal", "Raipur", "Audit, GST, TDS", 0),
    ("Chhattisgarh Agro Foods LLP (Demo)", "LLP", "Mrs Sunita Jain", "Bilaspur", "GST, MSME, Income Tax", 5),
    ("Mahamaya Traders (Demo)", "Proprietorship", "Mr Deepak Soni", "Raipur", "GST, Stock audit", 5),
    ("Raipur Medico Distributors (Demo)", "Partnership", "Mr Sanjay Tiwari", "Raipur", "GST, Income Tax", 7),
    ("Sai Krupa Constructions Pvt Ltd (Demo)", "Company", "Mr Prakash Naik", "Raipur", "Audit, GST, TDS", 3),
    ("Bhilai Precision Tools Pvt Ltd (Demo)", "Company", "Mr Harpreet Chawla", "Bhilai", "Audit, TDS, MSME", 4),
    ("Dr Anita Deshmukh (Demo)", "Individual", "Dr Anita Deshmukh", "Raipur", "Income Tax", 1),
    ("Hariom Rice Mills (Demo)", "Partnership", "Mr Gopal Sahu", "Dhamtari", "GST, Audit", 4),
    ("Kosa Silk Handlooms (Demo)", "Proprietorship", "Mrs Meena Patel", "Champa", "GST, Income Tax", 2),
    ("Tirupati Infra Developers LLP (Demo)", "LLP", "Mr Rajiv Pandey", "Raipur", "Audit, RERA, GST", 7),
    ("Narmada Logistics Pvt Ltd (Demo)", "Company", "Mr Imtiyaz Khan", "Raipur", "GST, TDS, Audit", 1),
    ("Gayatri Education Society (Demo)", "Society", "Mrs Lata Verma", "Durg", "Audit, Payroll, Trust matters", 6),
    ("Aarav Digital Solutions Pvt Ltd (Demo)", "Company", "Mr Karan Bhatia", "Raipur", "GST, TDS, Virtual CFO", 2),
    ("Jai Ambe Jewellers (Demo)", "Proprietorship", "Mr Mukesh Soni", "Raipur", "GST, Cash audit", 6),
    ("Vindhya Pharma Pvt Ltd (Demo)", "Company", "Mr Alok Mishra", "Korba", "Audit, TDS, GST", 0),
]

# client index, title, category, employee index, proprietor index, due in days, status, priority, note
TASKS = [
    (0, "File GSTR-1 for November", "GST", 0, 0, 2, "In progress", "High", "Sales register received; HSN summary pending."),
    (0, "File GSTR-3B for November", "GST", 0, 0, 11, "Pending", "High", "Start after the 2B reconciliation is cleared."),
    (10, "Deposit TDS for November", "TDS", 1, 1, -2, "Pending", "High", "Challan not yet generated. Check interest."),
    (12, "Advance tax third instalment working", "Income Tax", 2, 1, 6, "In progress", "High", "Profit estimate to be updated to November."),
    (4, "Reconcile GSTR-2B with purchase register", "GST", 3, 0, 3, "In progress", "High", "Duplicate entries and missing supplier filings to be chased."),
    (5, "Collect bank statements and ledgers for audit", "Audit", 4, 0, -4, "Waiting on client", "Medium", "Client promised the files twice; escalate."),
    (1, "MSME payables ageing review", "Income Tax", 5, 1, 8, "Pending", "Medium", "Check 45-day position before year end."),
    (13, "Cash transaction scrutiny, October and November", "Audit", 6, 0, 5, "Pending", "High", "Look at same-day cash receipts and payments."),
    (9, "Quarterly RERA update", "Other", 7, 1, -1, "Pending", "High", "Upload Form 3 and bank certificate."),
    (14, "Collect data for Form 140, third quarter", "TDS", 1, 1, 14, "Pending", "Medium", "Vendor PANs to be verified."),
    (6, "Revised return review, AY 2026-27", "Income Tax", 1, 0, 22, "In progress", "Medium", "Salary and rent income to be matched with AIS."),
    (7, "Update fixed asset register", "Audit", 4, 0, 15, "Pending", "Low", "Two additions pending invoices."),
    (8, "GST registration amendment", "GST", 2, 1, 9, "Waiting on client", "Medium", "Address proof awaited."),
    (11, "PF and ESI payment for November", "Other", 6, 1, 6, "Pending", "Medium", "Confirm headcount changes."),
    (2, "Stock audit working paper", "Audit", 5, 0, 12, "Pending", "Medium", "Physical count scheduled with the client."),
    (3, "Bank reconciliation for November", "Audit", 7, 1, -6, "Done", "Medium", "Completed and reviewed."),
    (1, "GSTR-9 working for FY 2025-26", "GST", 5, 0, 22, "Pending", "High", "Annual return due 31 December."),
    (12, "Form 140 second quarter acknowledgement", "TDS", 2, 1, -30, "Done", "Low", "Filed and acknowledgement saved."),
    (13, "Reply to GST notice", "GST", 3, 0, 4, "In progress", "High", "Draft reply ready for the proprietor's review."),
]

# client index, check, scale applied to the amounts of the sample data
RUNS = [(0, "gst", 1.0), (0, "tds", 1.0), (1, "msme", 1.2), (13, "cash", 1.2), (13, "gst", 0.8),
        (10, "tds", 1.5), (10, "cash", 1.0), (4, "gst", 1.5), (4, "msme", 0.9),
        (5, "msme", 1.0), (5, "tds", 0.7), (9, "cash", 1.5)]
AMOUNTS = ("taxable_value", "igst", "cgst", "sgst", "amount", "tds_amount")
ENTITY = {"Company": "C", "LLP": "F", "Partnership": "F", "Proprietorship": "P", "Individual": "P", "Society": "A"}
NOTE = "Demo data (fictitious)"


def password():
    return secrets.token_hex(3) + "-Demo9"


def identifiers(i, name, kind):
    letters = re.sub(r"[^A-Z]", "", name.upper())
    # serial 0000 is never allotted, so no real taxpayer can have these numbers
    pan = f"{letters[:3]}{ENTITY[kind]}{letters[3]}0000{chr(65 + i)}"
    gstin = "" if kind == "Individual" else f"22{pan}1Z5"
    return pan, gstin


def contact(i):
    return {"phone": f"50000 00{i + 1:03d}", "email": f"accounts{i + 1}@example.com"}


def scaled(rows, factor):
    return [{k: round(v * factor) if k in AMOUNTS and isinstance(v, (int, float)) else v for k, v in r.items()} for r in rows]


# ---------- Office modules ----------
SERVICES = {"Company": ["GSTR1", "GSTR3B", "TDSPAY", "TDSRET", "PFESI", "ADVTAX", "GSTR9", "TAXAUDIT", "ITR", "AOC4", "MGT7"],
            "LLP": ["GSTR1", "GSTR3B", "TDSPAY", "TDSRET", "ADVTAX", "GSTR9", "TAXAUDIT", "ITR", "LLP8", "LLP11"],
            "Partnership": ["GSTR1", "GSTR3B", "TDSPAY", "ADVTAX", "GSTR9", "TAXAUDIT", "ITR"],
            "Proprietorship": ["GSTR1Q", "GSTR3BQ", "PMT06", "ADVTAX", "ITR"], "Individual": ["ADVTAX", "ITR"],
            "Society": ["TDSPAY", "TDSRET", "PFESI"]}
FEES = {"GSTR1": 1500, "GSTR3B": 2000, "GSTR1Q": 2500, "GSTR3BQ": 3000, "PMT06": 500, "GSTR9": 12000, "TDSPAY": 750, "TDSRET": 4000,
        "PFESI": 1500, "ADVTAX": 2000, "ITR": 10000, "TAXAUDIT": 40000, "AOC4": 6000, "MGT7": 6000, "LLP8": 5000, "LLP11": 4000}
COST = [450, 400, 400, 500, 350, 350, 300, 450]  # cost per hour of each employee
# name, contact, services, fee, source, stage, follow-up in days, owner index
LEADS = [("Suryoday Solar Systems (Demo)", "Mr Nitin Rao", "GST, Audit", 180000, "Reference", "Proposal sent", -1, 0),
         ("Blue Lotus Hospitality (Demo)", "Ms Farah Ali", "GST, Payroll", 96000, "Website", "Contacted", 2, 2),
         ("Green Valley Nursery (Demo)", "Mr Dinesh Kurre", "Income Tax", 15000, "Walk-in", "New", 0, 5),
         ("Metro Auto Parts (Demo)", "Mr Salim Shaikh", "GST, TDS", 72000, "Reference", "New", 4, 7),
         ("Pragati Coaching Centre (Demo)", "Mrs Nisha Dubey", "Income Tax, TDS", 48000, "LinkedIn", "Lost", None, 1)]
# client index, document, purpose, needed in days, received
DOCUMENTS = [(0, "Purchase register", "GST monthly", -3, False), (0, "Bank statement", "GST monthly", -3, False), (0, "Sales register", "GST monthly", -3, True),
             (5, "Stock statement", "Tax audit", -8, False), (5, "Loan confirmations", "Tax audit", -8, False), (8, "Address proof", "GST amendment", 3, False),
             (12, "TDS challans", "TDS quarterly", 6, False), (14, "Deductee list with PAN", "TDS quarterly", 9, False), (3, "Bank statement", "GST monthly", -5, True)]
# client index, law, section, reference, issued days ago, reply in days, demand, employee index, status, note
NOTICES = [(13, "GST", "61", "DEMO/ASMT10/0001", 20, 4, 184000, 3, "Reply drafted", "Difference between GSTR-1 and GSTR-3B for two months. Invoice-wise working is ready."),
           (9, "Income Tax", "142(1), 1961 Act", "DEMO/ITBA/0002", 12, 9, 0, 7, "Open", "Details of unsecured loans called for."),
           (10, "TDS", "200A, 1961 Act", "DEMO/TDS/0003", 35, -3, 26500, 1, "Open", "Short deduction shown for two deductees. PAN correction needed."),
           (4, "GST", "73", "DEMO/DRC01/0004", 90, -50, 95000, 3, "Closed", "Dropped after reply.")]
# client index, document, signed days ago, generated (days after signing) or None
UDINS = [(0, "Tax audit report, FY 2025-26", 95, 2), (5, "Statutory audit report, FY 2025-26", 88, 0), (9, "Form 3 certificate (RERA)", 41, None),
         (12, "Net worth certificate", 12, 1), (4, "Turnover certificate", 55, None)]
# client index, holder, valid for days, custody, location
DSCS = [(0, "Mr Ramesh Agarwal", 212, "In office", "Box A-1"), (4, "Mr Prakash Naik", 18, "In office", "Box A-4"), (5, "Mr Harpreet Chawla", -6, "With client", ""),
        (10, "Mr Imtiyaz Khan", 340, "In office", "Box B-2"), (14, "Mr Alok Mishra", 75, "With client", "")]
WORK = ["GST return working", "Ledger scrutiny", "Client call", "TDS working", "Audit vouching", "Bank reconciliation"]


def tax_audit(kind):
    return "Yes" if kind in ("Company", "LLP", "Partnership") else "No"


def load_office(ids, staff, proprietors, me):
    """Fill the office modules for the demo clients. The same invented pattern is used on every load."""
    import billing
    import db
    import duedates
    from compliance import generate

    today = date.today()

    def day(n):
        return (today + timedelta(days=n)).isoformat()

    people = {u["name"]: u["id"] for u in db.query("SELECT id,name FROM users")}
    for person, cost in zip(staff, COST):
        db.execute("UPDATE users SET cost_rate=? WHERE name=? AND role='staff'", (cost, person))
    for i, (cid, c) in enumerate(zip(ids, CLIENTS)):
        for code in SERVICES[c[1]]:
            db.execute("INSERT INTO client_services VALUES(?,?,?)", (cid, code, FEES[code] * (1 + i % 3 * 0.25)))
    for k in range(-3, 2):
        y, m = duedates.shift(today.year, today.month, k)
        generate(f"{y}-{m:02d}", only=ids)
    marks = ",".join("?" * len(ids))
    rows = db.query(f"SELECT * FROM filings WHERE client_id IN ({marks}) ORDER BY due,client_id,code", ids)
    for n, f in enumerate(rows):
        due, review, boss = date.fromisoformat(f["due"]), duedates.SERVICES[f["code"]][4], proprietors[n % len(proprietors)]
        gap, v = (due - today).days, None
        if gap < -20 or (gap < 0 and n % 9):
            filed = min(due + timedelta(days=3 if n % 8 == 0 else -(n % 4)), today)
            v = ("Filed", f["assigned_to"], boss if review else None, f"DEMO{n + 1:06d}", filed.isoformat())
        elif gap <= 12 and review and n % 3 == 0:
            v = ("Ready for review", f["assigned_to"], None, None, None)
        elif gap <= 12 and n % 3 == 1:
            v = ("In progress", None, None, None, None)
        elif gap < 0 or (gap <= 12 and n % 5 == 0):
            v = ("Waiting for client", None, None, None, None)
        if v:
            db.execute("UPDATE filings SET status=?,prepared_by=?,reviewed_by=?,ack_no=?,filed_on=? WHERE id=?", (*v, f["id"]))
    for name, person, services, fee, source, stage, days, owner in LEADS:
        db.execute("INSERT INTO leads(name,contact_person,phone,email,services,est_fee,source,stage,follow_up,owner,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (name, person, "50000 00900", "lead@example.com", services, fee, source, stage, None if days is None else day(days), staff[owner], NOTE))
    for c, item, purpose, days, got in DOCUMENTS:
        db.execute("INSERT INTO documents(client_id,item,purpose,needed_by,status,received_on) VALUES(?,?,?,?,?,?)",
                   (ids[c], item, purpose, day(days), "Received" if got else "Pending", day(days - 1) if got else None))
    for c, law, sec, ref, ago, left, demand, emp, status, text in NOTICES:
        db.execute("INSERT INTO notices(client_id,law,section,ref_no,notice_date,reply_by,demand,assigned_to,status,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (ids[c], law, sec, ref, day(-ago), day(left), demand, staff[emp], status, text))
    for n, (c, text, ago, after) in enumerate(UDINS):
        made = None if after is None else today - timedelta(days=ago - after)
        number = "" if made is None else f"{made.year % 100:02d}000000DEMO{n + 1:06d}"
        db.execute("INSERT INTO udin(client_id,document,signed_by,signed_on,udin,generated_on) VALUES(?,?,?,?,?,?)",
                   (ids[c], text, proprietors[n % len(proprietors)], day(-ago), number, made and made.isoformat()))
    for c, holder, days, custody, place in DSCS:
        db.execute("INSERT INTO dsc(client_id,holder,valid_to,custody,location) VALUES(?,?,?,?,?)", (ids[c], holder, day(days), custody, place))
    for back in range(28):
        d = today - timedelta(days=back)
        if d.weekday() == 6:
            continue
        for e, person in enumerate(staff):
            if (back * 3 + e) % (5 + e) == 0:
                continue  # a day without time entries
            mine = [i for i, c in enumerate(CLIENTS) if c[5] == e]
            for part in range(2):
                db.execute("INSERT INTO timesheets(user_id,person,client_id,date,hours,work,billable) VALUES(?,?,?,?,?,?,?)",
                           (people[person], person, ids[mine[(back + part) % len(mine)]], d.isoformat(), 2.5 + (back + e + part) % 4 * 0.5,
                            WORK[(back + e + part) % len(WORK)], "No" if (back + e + part) % 6 == 0 else "Yes"))
    load_bills(ids, today, billing, db)


def load_bills(ids, today, billing, db):
    """Retainer invoices over five months and invoices from filed work; some paid, some not."""
    plan = []
    for ago in (135, 100, 70, 40):
        for i, cid in enumerate(ids):
            if (i + ago) % 3 != 1:
                plan.append((ago, i, cid))
    for ago, i, cid in plan:
        client = db.one("SELECT * FROM clients WHERE id=?", (cid,))
        d = today - timedelta(days=ago)
        iid = billing.save_draft(client, [{"description": f"Professional fees, {d:%B %Y}", "sac": "998231", "amount": 12000 + i % 5 * 4500}], inv_date=d)
        billing.issue(iid)
        if (i * 7 + ago) % 5 and not (ago < 60 and i % 2):
            inv = db.one("SELECT taxable,total FROM invoices WHERE id=?", (iid,))
            tds = round(inv["taxable"] * 0.1, 2)
            share = 0.5 if (i + ago) % 7 == 0 else 1
            db.execute("INSERT INTO receipts(invoice_id,date,amount,tds,mode,ref,added_by) VALUES(?,?,?,?,?,?,?)",
                       (iid, (d + timedelta(days=12 + i)).isoformat(), round(inv["total"] * share - tds * share, 2), round(tds * share, 2),
                        "Bank transfer", f"DEMOREF{iid}", "Demo"))
