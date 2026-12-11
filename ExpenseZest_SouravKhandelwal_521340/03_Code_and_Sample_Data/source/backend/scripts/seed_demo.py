"""Load a FICTITIOUS demo organization for trying ExpenseZest. Never run this on a live database.

Usage:  python scripts/seed_demo.py

Creates "Northwind Advisory (Demo)" with two offices, the sample policy, demo users, realistic sample
receipts (read by the local AI exactly as uploads are), claims in every status, and trains the models.
All demo accounts share the password in DEMO_PASSWORD below. Names are invented.
"""
from __future__ import annotations

import hashlib
import io
import json
import random
import sys
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reportlab.lib.pagesizes import A5  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402
from sqlalchemy import select  # noqa: E402

from expensezest.ai import risk, service, type_model  # noqa: E402
from expensezest.config import ATTACH_DIR  # noqa: E402
from expensezest.db import SessionLocal  # noqa: E402
from expensezest.duplicates import normalize_invoice  # noqa: E402
from expensezest.models import Attachment, Branch, ExpenseType, LineItem, Report, User  # noqa: E402
from expensezest.reference_data import seed_reference  # noqa: E402
from expensezest.security import hash_password  # noqa: E402
from expensezest.settings_store import set_setting  # noqa: E402
from expensezest.workflow import ap_decide, manager_decide, mark_downloaded, reevaluate, submit  # noqa: E402

DEMO_PASSWORD = "Demo-Expense-2026"
ORG = "Northwind Advisory (Demo)"
random.seed(7)

PEOPLE = [
    # username, name, branch, roles, director, short-term, manager ('self' allowed), cost centre
    ("demo.admin", "Demo Administrator", "North Office", "employee,admin", False, False, "anil.verma", "Admin"),
    ("anil.verma", "Anil Verma", "North Office", "employee", True, False, "self", "Directors North"),
    ("meera.iyer", "Meera Iyer", "South Office", "employee", True, False, "anil.verma", "Directors South"),
    ("rohan.kapoor", "Rohan Kapoor", "North Office", "employee", False, False, "anil.verma", "Deal Team North"),
    ("kavya.nair", "Kavya Nair", "South Office", "employee", False, True, "meera.iyer", "Deal Team South"),
    ("vikram.rao", "Vikram Rao", "South Office", "employee", False, False, "meera.iyer", "Deal Team South"),
    ("sanjay.gupta", "Sanjay Gupta", "North Office", "employee,ap", False, False, "anil.verma", "Finance"),
]

DEMO_LEDGERS = {
    "Meals": "Staff Welfare", "Mobile data plan": "Telecom Expenses", "Telecom calls": "Telecom Expenses",
    "Broadband (Internet)": "IT Reimbursements", "Broadband installation": "IT Reimbursements",
    "Airfare": "Travel Expenses", "Lodging": "Travel Expenses", "Team dinner": "Staff Welfare",
    "Stationery": "Printing and Stationery", "Cab/Taxi": "Conveyance", "Tolls": "Conveyance",
    "Parking": "Conveyance", "Headset": "IT Reimbursements", "Mobile handset": "IT Reimbursements",
    "Other": "Miscellaneous Expenses",
}

# Receipt templates per expense type: vendor and body lines (amount and date are filled in)
RECEIPTS = {
    "Meals": [("Spice Route Kitchen", ["Table 7  Covers 2", "Paneer tikka, dal, rotis", "CGST 2.5% SGST 2.5%"]),
              ("Cafe Arabica", ["Cappuccino x2, sandwich", "Dine in"]),
              ("Swiggy Food Order", ["Restaurant: Biryani House", "Delivery fee included"])],
    "Mobile data plan": [("Airtel Prepaid", ["Unlimited data pack 2GB/day", "Recharge successful"]),
                         ("Jio Postpaid Bill", ["Mobile plan rental", "Data usage 38 GB"])],
    "Broadband (Internet)": [("ACT Fibernet", ["Broadband plan 500 Mbps unlimited", "Billing cycle monthly"]),
                             ("Airtel Xstream Fiber", ["Internet plan 300 Mbps", "WiFi router rental"])],
    "Airfare": [("IndiGo Airlines", ["E-ticket  PNR QX12AB", "DEL to BOM  Economy", "Departure 07:15"]),
                ("Air India", ["Boarding pass  Economy class", "BLR to DEL", "Baggage 15 kg"])],
    "Lodging": [("Hotel Marine Residency", ["Room charges 1 night", "Check-in 14 Oct  Check out 15 Oct",
                                             "Guest folio"])],
    "Cab/Taxi": [("Uber Trip Receipt", ["Trip from airport to office", "Distance 18.4 km", "Driver rating 4.9"]),
                 ("Ola Cabs", ["Ride invoice", "Pickup: Andheri  Drop: BKC", "12 km"])],
    "Parking": [("City Centre Mall Parking", ["Vehicle no KA01 AB 1234", "Entry time 09:12 Exit time 18:40",
                                               "4-wheeler"])],
    "Stationery": [("Office Mart Stationery", ["A4 paper ream x2", "Pens, markers, stapler"])],
    "Team dinner": [("The Grill Banquet", ["Team dinner, 9 covers", "Group booking"])],
    "Headset": [("Jabra Store", ["Jabra Evolve2 headset with mic", "Warranty 2 years"])],
    "Mobile handset": [("iStore Electronics", ["iPhone 16 128GB smartphone", "IMEI 35693811223344"])],
    "Tolls": [("NHAI FASTag Toll Plaza", ["Expressway toll", "Car/Jeep/Van single journey"])],
}


def receipt_pdf(vendor: str, lines: list[str], inv: str, d: date, amount: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A5)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(36, 540, vendor)
    c.setFont("Helvetica", 10)
    y = 512
    body = [f"Invoice No: {inv}", f"Date: {d:%d-%b-%Y}"] + lines + \
           [f"Grand Total Rs. {Decimal(amount):,.2f}", "DEMO DOCUMENT - NOT A REAL RECEIPT"]
    for text in body:
        c.drawString(36, y, text)
        y -= 16
    c.save()
    return buf.getvalue()


def store(db, user_id: int, kind: str, name: str, data: bytes) -> Attachment:
    stored = f"demo/{uuid.uuid4().hex}.pdf"
    path = ATTACH_DIR / stored
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    att = Attachment(stored_name=stored, original_name=name, content_type="application/pdf", size=len(data),
                     sha256=hashlib.sha256(data).hexdigest(), kind=kind, uploaded_by_id=user_id)
    db.add(att)
    db.flush()
    return att


def add_line(db, report: Report, type_name: str, d: date, inv: str, amount: str, purpose: str,
             extra: dict | None = None, approval: bool = False, receipt_amount: str | None = None) -> LineItem:
    """receipt_amount lets a demo employee claim more than the receipt shows (feeds the risk model)."""
    et = db.scalar(select(ExpenseType).where(ExpenseType.name == type_name))
    vendor, body = random.choice(RECEIPTS.get(type_name, [("Vendor", [type_name])]))
    att = store(db, report.employee_id, "receipt", f"{vendor.lower().replace(' ', '_')}_{inv}.pdf",
                receipt_pdf(vendor, body, inv, d, receipt_amount or amount))
    analysis = service.analyze_attachment(db, att)
    preds = analysis["predictions"]
    amt = Decimal(amount)
    line = LineItem(report_id=report.id, expense_type_id=et.id, expense_type=et, expense_date=d,
                    invoice_number=inv, invoice_norm=normalize_invoice(inv), invoice_date=d, currency="INR",
                    amount=amt, amount_base=amt, purpose=purpose, extra_json=json.dumps(extra or {}),
                    attachment_id=att.id, attachment=att, created_at=datetime.now(),
                    receipt_text=analysis["text"], predicted_type_id=preds[0]["type_id"] if preds else None,
                    predicted_confidence=preds[0]["confidence"] if preds else None,
                    predicted_fields_json=json.dumps(analysis["fields"]))
    if approval:
        email = store(db, report.employee_id, "approval", f"approval_{inv}.pdf",
                      receipt_pdf("Manager approval email", ["Approved policy exception"], inv, d, amount))
        line.exception_attachment_id = email.id
        line.exception_attachment = email
    db.add(line)
    report.lines.append(line)
    db.flush()
    return line


def new_report(db, user: User, title: str) -> Report:
    r = Report(employee_id=user.id, employee=user, branch_id=user.branch_id, title=title, created_at=datetime.now())
    db.add(r)
    db.flush()
    return r


def main() -> None:
    db = SessionLocal()
    try:
        if db.scalar(select(User.id).limit(1)) is not None:
            print("This database already has users. Demo data is only loaded into an empty installation.")
            return
        set_setting(db, "org.name", ORG)
        set_setting(db, "org.short_name", "Northwind")
        set_setting(db, "org.base_currency", "INR")
        set_setting(db, "org.currencies", "INR,USD")
        set_setting(db, "org.locale", "en-IN")
        set_setting(db, "setup.complete", "1")
        seed_reference(db)
        db.add_all([
            Branch(name="North Office", tally_company=f"{ORG} (North)", voucher_type="Journal North",
                   inter_branch_ledger="North Office Branch", is_payment_branch=True),
            Branch(name="South Office", tally_company=f"{ORG} (South)", voucher_type="Journal South",
                   inter_branch_ledger="South Office Branch"),
        ])
        for et in db.scalars(select(ExpenseType)):
            et.ledger_name = DEMO_LEDGERS.get(et.name, "Miscellaneous Expenses")
        et_by = {t.name: t for t in db.scalars(select(ExpenseType))}
        et_by["Mobile data plan"].bill_suffix = et_by["Telecom calls"].bill_suffix = "telecom"
        et_by["Broadband (Internet)"].bill_suffix = "internet"
        db.flush()
        branches = {b.name: b for b in db.scalars(select(Branch))}
        users: dict[str, User] = {}
        for username, name, branch, roles, director, short, _mgr, cc in PEOPLE:
            u = User(username=username, full_name=name, email=f"{username}@example.com", roles=roles,
                     password_hash=hash_password(DEMO_PASSWORD), must_change_password=False,
                     branch_id=branches[branch].id, is_director=director, is_short_term=short, cost_centre=cc)
            db.add(u)
            users[username] = u
        db.flush()
        for username, *rest in PEOPLE:
            mgr = rest[5]
            users[username].manager_id = users[username].id if mgr == "self" else users[mgr].id
        db.flush()
        for u in users.values():
            db.refresh(u)
        anil, meera, rohan, kavya, vikram, sanjay = (users[k] for k in (
            "anil.verma", "meera.iyer", "rohan.kapoor", "kavya.nair", "vikram.rao", "sanjay.gupta"))

        # --- History: past quarters, approved and exported (gives the models something to learn from)
        seq = 1000
        for emp, approver in ((rohan, anil), (kavya, meera), (vikram, meera)):
            for m in (5, 6, 7, 8):
                r = new_report(db, emp, f"Expenses {date(2026, m, 1):%B %Y}")
                for tname, amt, purpose, extra in (
                        ("Mobile data plan", "249", "Monthly mobile data", None),
                        ("Cab/Taxi", str(random.randint(300, 1400)), "Client meeting travel", None),
                        ("Meals", str(random.randint(400, 1900)), "Working meal with client", None),
                        ("Broadband (Internet)", "1180", "Home broadband for work", {"bandwidth_mbps": "500"})):
                    seq += 1
                    # Vikram tends to claim more than his receipts show, and to round up
                    claimed = str(int(Decimal(amt) * Decimal("1.25") // 100 * 100)) \
                        if emp is vikram and tname in ("Cab/Taxi", "Meals") else amt
                    add_line(db, r, tname, date(2026, m, random.randint(2, 26)), f"INV-{seq}", claimed, purpose,
                             extra, receipt_amount=amt)
                reevaluate(db, r)
                submit(db, r, emp)
                r.submitted_at = datetime(2026, m + 1, 3, 10, 0)  # submitted on time, early the next month
                if emp is vikram and m in (6, 8):
                    manager_decide(db, r, approver, False, "Claimed amounts do not match the receipts.")
                    continue
                manager_decide(db, r, approver, True, "")
                batch = ap_decide(db, r, sanjay, True, "")
                mark_downloaded(db, batch, sanjay, batch.files[0]["name"])

        # --- Current claims in every stage
        r1 = new_report(db, kavya, "Client visit Mumbai, October 2026")
        add_line(db, r1, "Airfare", date(2026, 10, 14), "6E-QX12AB", "6840", "Flight to Mumbai for client meeting",
                 {"flight_scope": "Domestic", "flight_duration": "Under 6 hours", "travel_class": "Economy"})
        add_line(db, r1, "Lodging", date(2026, 10, 14), "HMR-20441", "7200", "One night near client office")
        add_line(db, r1, "Cab/Taxi", date(2026, 10, 14), "UB-55102", "1850", "Airport to client office")
        reevaluate(db, r1)
        submit(db, r1, kavya)
        manager_decide(db, r1, meera, True, "")
        ap_decide(db, r1, sanjay, True, "")  # approved, export ready to download

        r2 = new_report(db, anil, "Mobile handset replacement")
        add_line(db, r2, "Mobile handset", date(2026, 11, 20), "IST-HS-40021", "52000",
                 "Replacement of damaged phone", {"invoice_in_own_name": "Yes"}, approval=True)
        reevaluate(db, r2)
        submit(db, r2, anil)  # Director: straight to AP

        r3 = new_report(db, vikram, "Client dinners, November 2026")
        add_line(db, r3, "Meals", date(2026, 11, 6), "INV-7781", "2400", "Dinner with prospective client",
                 receipt_amount="1840")
        add_line(db, r3, "Cab/Taxi", date(2026, 11, 6), "INV-7782", "1500", "Travel to dinner venue",
                 receipt_amount="1120")
        reevaluate(db, r3)
        submit(db, r3, vikram)  # pending Manager, high risk

        r4 = new_report(db, meera, "Broadband November 2026")
        add_line(db, r4, "Broadband (Internet)", date(2026, 11, 2), "JIO-BB-11872", "1400", "Home broadband",
                 {"bandwidth_mbps": "200"}, approval=True)
        reevaluate(db, r4)
        submit(db, r4, meera)  # pending Manager

        r5 = new_report(db, kavya, "Team dinner October 2026")
        add_line(db, r5, "Team dinner", date(2026, 10, 30), "BAR-7781", "8600", "Team dinner after deal closing")
        reevaluate(db, r5)
        submit(db, r5, kavya)
        manager_decide(db, r5, meera, False, "Please attach the itemised bill and list the attendees.")

        r6 = new_report(db, rohan, "Parking November 2026")
        add_line(db, r6, "Parking", date(2026, 11, 28), "PRK-NOV-889", "9500", "Office parking, November",
                 {"vehicle_type": "4-wheeler"})
        reevaluate(db, r6)  # draft with an exception

        db.flush()
        t = type_model.train(db)
        rk = risk.train_risk_model(db)
        db.commit()
        print(f"Demo organization '{ORG}' loaded.")
        print("Demo users:", ", ".join(u for u, *_ in PEOPLE))
        print("All demo users share the password defined as DEMO_PASSWORD in scripts/seed_demo.py.")
        print(f"Expense-type model: {t.status}, {t.samples} samples, accuracy {t.accuracy}")
        print(f"Risk model: {rk.status}. {rk.notes}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
