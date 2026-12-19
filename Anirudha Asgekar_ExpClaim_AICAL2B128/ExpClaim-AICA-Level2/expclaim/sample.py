"""Create a demo data folder with sample masters, statements, receipts and a UPI screenshot.

    python -m expclaim.sample --data ./demo-data      (login password: demo1234)

All names, numbers and GSTINs are fictitious. The sample firm GSTIN passes the check-digit test.
"""
import argparse
import csv
import io
from pathlib import Path

from openpyxl import Workbook
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A5
from reportlab.pdfgen import canvas

from . import db, storage
from .config import paths
from .importers import parse, service
from .util import hash_password, now_iso

FIRM_GSTIN = "27AAPFU0939F1ZV"        # fictitious but checksum-valid, Maharashtra (27)
CLIENT_GSTIN = "27AABCU9603R1ZN"


def make_gstin(stem14: str) -> str:
    """Append the correct check digit to 14 characters (used to build valid sample GSTINs)."""
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    for i, ch in enumerate(stem14):
        v = chars.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return stem14 + chars[(36 - total % 36) % 36]


BANK_ROWS = [  # date, narration, ref, withdrawal, deposit
    ("01/11/2026", "UPI/631512345671/RAJ FUELS/rajfuels@okaxis/Fuel", "631512345671", "2500.00", ""),
    ("03/11/2026", "UPI/631512345672/CAFE MOCHA PUNE/cafemocha@ybl/Lunch", "631512345672", "840.00", ""),
    ("05/11/2026", "NEFT CR SALARY ABC & CO", "N305261234", "", "150000.00"),
    ("07/11/2026", "UPI/631512345673/SHREE STATIONERS/shreestat@okicici/Stationery", "631512345673", "1180.00", ""),
    ("10/11/2026", "CREDIT CARD PAYMENT HDFC XX4321", "CC1011", "18500.00", ""),
    ("12/11/2026", "FASTAG RECHARGE ICICI MH12AB1234", "FT1211", "2000.00", ""),
    ("15/11/2026", "UPI/631512345674/RAJ FUELS/rajfuels@okaxis/Fuel client visit", "631512345674", "3000.00", ""),
    ("18/11/2026", "UPI/631512345675/BIGBASKET/bigbasket@hdfcbank/Groceries", "631512345675", "2350.50", ""),
    ("22/11/2026", "UPI/631512345676/BLUE DART/bluedart@okaxis/Courier", "631512345676", "295.00", ""),
    ("28/11/2026", "UPI/631512345677/OLA CABS/ola@ybl/Cab", "631512345677", "612.00", ""),
]
CARD_ROWS = [  # date, description, amount, Dr/Cr
    ("02-Nov-2026", "HOTEL SAHYADRI NASHIK", "6490.00", "Dr"),
    ("09-Nov-2026", "MAKEMYTRIP FLIGHT PNQ-BOM", "4875.00", "Dr"),
    ("10-Nov-2026", "PAYMENT RECEIVED - THANK YOU", "18500.00", "Cr"),
    ("16-Nov-2026", "AMAZON SHOPPING", "1299.00", "Dr"),
    ("19-Nov-2026", "MCA ROC FEES", "600.00", "Dr"),
]
FASTAG_ROWS = [  # date, description, ref, debit, credit
    ("12/11/2026", "RECHARGE", "R1", "", "2000.00"),
    ("15/11/2026", "TOLL KHED SHIVAPUR PLAZA", "T1", "125.00", ""),
    ("15/11/2026", "TOLL KHED SHIVAPUR PLAZA", "T2", "125.00", ""),
    ("20/11/2026", "TOLL VASHI PLAZA", "T3", "45.00", ""),
]


def bank_csv() -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Statement of account - SAMPLE BANK"])
    w.writerow(["Account: XXXXXXXX5678"])
    w.writerow([])
    w.writerow(["Date", "Narration", "Chq/Ref No", "Withdrawal Amt", "Deposit Amt"])
    w.writerows(BANK_ROWS)
    return buf.getvalue().encode()


def card_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["HDFC Bank Credit Card Statement (sample)"])
    ws.append(["Transaction Date", "Description", "Amount", "Dr/Cr"])
    for r in CARD_ROWS:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def fastag_csv() -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Transaction Date", "Description", "Transaction ID", "Debit", "Credit"])
    w.writerows(FASTAG_ROWS)
    return buf.getvalue().encode()


def receipt_pdf(title: str, lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A5)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, 540, title)
    c.setFont("Helvetica", 10)
    for i, ln in enumerate(lines):
        c.drawString(40, 510 - i * 16, ln)
    c.save()
    return buf.getvalue()


def upi_png(ref: str, amount: str, payee: str, when: str) -> bytes:
    img = Image.new("RGB", (480, 360), "white")
    d = ImageDraw.Draw(img)
    for i, t in enumerate(["Payment successful", f"Rs. {amount}", f"Paid to {payee}", when,
                           f"UPI transaction ID: {ref}"]):
        d.text((30, 40 + i * 50), t, fill="black")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def seed(data_dir: Path, password: str = "demo1234") -> dict:
    p = paths(data_dir)
    con = db.init_db(p["db"])
    db.set_setting(con, "password_hash", hash_password(password, iterations=50_000))
    db.set_setting(con, "claimant_name", "A. Sample")
    db.set_setting(con, "claimant_designation", "Partner")
    con.execute("UPDATE firm SET name=?, gstin=?, approver=? WHERE id=1",
                ("Sample & Associates, Chartered Accountants", FIRM_GSTIN, "Managing Partner"))
    bank = con.execute("INSERT INTO bank_accounts (bank, branch, holder, account_no, ifsc, acct_type) "
                       "VALUES ('Sample Bank','Pune Camp','A. Sample','001234565678','SMPL0000123','Savings')").lastrowid
    db.set_setting(con, "payout_account_id", str(bank))
    card = con.execute("INSERT INTO cards (issuer, last4, statement_day, pay_bank_account_id) "
                       "VALUES ('HDFC Bank','4321',20,?)", (bank,)).lastrowid
    con.execute("INSERT INTO upi_ids (vpa, bank_account_id) VALUES ('asample@oksbi', ?)", (bank,))
    tag = con.execute("INSERT INTO fastags (issuer, vehicle_no) VALUES ('ICICI Bank','MH12AB1234')").lastrowid
    client = con.execute("INSERT INTO clients (name, gstin, location) VALUES ('Unique Textiles Pvt Ltd', ?, 'Nashik')",
                         (CLIENT_GSTIN,)).lastrowid
    con.execute("UPDATE categories SET line_limit=500000 WHERE name='Hotel / Lodging'")   # Rs 5,000 per line
    con.commit()

    results = {}
    for stype, sid, data, name in (("bank", bank, bank_csv(), "bank_nov2026.csv"),
                                   ("card", card, card_xlsx(), "card_nov2026.xlsx"),
                                   ("fastag", tag, fastag_csv(), "fastag_nov2026.csv")):
        att, _ = storage.store_file(con, p["files"], data, name, "statement")
        rows = parse.read_statement(data, name)
        pf, pt = ("2026-10-21", "2026-11-20") if stype == "card" else (None, None)
        results[stype] = service.import_rows(con, stype, sid, rows, att, name, pf, pt)

    # UPI screenshot for the cafe payment (typed fields, as OCR may not be installed)
    shot = upi_png("631512345672", "840.00", "CAFE MOCHA PUNE", "03 Nov 2026")
    att, _ = storage.store_file(con, p["files"], shot, "upi_cafe.png", "upi_screenshot", "2026-11-03")
    cap = con.execute("INSERT INTO upi_captures (attachment_id, upi_ref, amount, txn_date, payee, created_at) "
                      "VALUES (?,?,?,?,?,?)", (att, "631512345672", 84000, "2026-11-03", "CAFE MOCHA PUNE", now_iso())).lastrowid
    service.match_capture(con, cap)

    cat = {r["name"]: r["id"] for r in con.execute("SELECT id, name FROM categories")}

    def tag_line(payee_like, fp, category, client_id=None, rech=0, purpose="", gst=0, gstin=None, receipt=None):
        t = con.execute("SELECT id, txn_date FROM transactions WHERE payee LIKE ? OR narration LIKE ? ORDER BY id",
                        (f"%{payee_like}%", f"%{payee_like}%")).fetchall()
        for row in t:
            con.execute("UPDATE transactions SET firm_personal=?, category_id=?, client_id=?, rechargeable=?, purpose=?, "
                        "gst_amount=?, invoice_gstin=?, review_status='reviewed' WHERE id=?",
                        (fp, cat[category], client_id, rech, purpose, gst, gstin, row["id"]))
            if receipt:
                a, _ = storage.store_file(con, p["files"], receipt, f"receipt_{row['id']}.pdf", "receipt", row["txn_date"])
                con.execute("INSERT OR IGNORE INTO txn_attachments (txn_id, attachment_id) VALUES (?,?)", (row["id"], a))
        con.commit()

    tag_line("HOTEL SAHYADRI", "Firm", "Hotel / Lodging", client, 1, "Stock audit at client site", 69540, FIRM_GSTIN,
             receipt_pdf("Hotel Sahyadri, Nashik", ["Tax invoice", f"Bill to GSTIN {FIRM_GSTIN}",
                                                     "Room 1 night  5,795.00", "CGST 6% 347.70  SGST 6% 347.70",
                                                     "Total  6,490.40 (rounded 6,490.00)"]))
    tag_line("MAKEMYTRIP", "Firm", "Travel - Air/Rail", None, 0, "ICAI seminar Mumbai", 23214, FIRM_GSTIN,
             receipt_pdf("MakeMyTrip e-ticket", ["PNQ-BOM 09 Nov 2026", f"GSTIN {FIRM_GSTIN}", "Total 4,875.00"]))
    tag_line("CAFE MOCHA", "Firm", "Food and Beverages", client, 0, "Working lunch with client CFO", 4000, FIRM_GSTIN)
    tag_line("SHREE STATIONERS", "Firm", "Stationery and Printing", None, 0, "Audit files", 18000, FIRM_GSTIN,
             receipt_pdf("Shree Stationers", ["Tax invoice", f"GSTIN of buyer {FIRM_GSTIN}", "Total 1,180.00"]))
    tag_line("RAJ FUELS/rajfuels@okaxis/Fuel client", "Firm", "Fuel", client, 1, "Visit to Nashik plant")
    tag_line("BIGBASKET", "Personal", "Groceries")
    tag_line("TOLL", "Firm", "Toll", client, 1, "Nashik plant visit")
    con.close()
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="./demo-data")
    args = ap.parse_args()
    target = Path(args.data).resolve()
    if (target / "expclaim.sqlite3").exists():
        raise SystemExit(f"{target} already has a database; choose an empty folder.")
    print(seed(target))
    print(f"Demo data created in {target}. Run: EXPCLAIM_DATA={target} python -m expclaim  (password demo1234)")


if __name__ == "__main__":
    main()
