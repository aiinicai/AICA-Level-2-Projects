"""Demo pack for the AICA Level 2 video: ABC & Associates, clients XYZ Pvt Ltd and PQR Ltd, November 2026.

    python -m expclaim.demo_aica --docs ./demo-aica/documents --data ./demo-aica/data-ready
    python -m expclaim.demo_aica --docs ./demo-aica/documents --data ./demo-aica/data-start --stage masters

Stages:  masters  = firm, clients, bank, credit card, FASTag, categories only (import live in the video)
         imported = + bank, credit card and FASTag statements and 5 UPI screenshots imported (all pending review)
         reviewed = + bank and FASTag lines tagged, with GST details and invoices, and confirmed; credit card lines
                    stay PENDING REVIEW for tagging on camera (default)

Every document is marked SAMPLE. All names, account numbers, GSTINs and references are fictitious;
GSTINs carry a valid check digit only so that the app accepts them.
"""
import argparse
import csv
import io
from pathlib import Path

from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import db, demo_invoices, storage
from .config import paths
from .importers import parse, service, upi
from .sample import make_gstin
from .util import hash_password, inr, now_iso, to_paise

FIRM = "ABC & Associates, Chartered Accountants"
FIRM_GSTIN = make_gstin("27AAAFA1234B1Z")
CLIENTS = {"XYZ": ("XYZ Pvt Ltd", make_gstin("27AAACX5678C1Z"), "Nashik"),
           "PQR": ("PQR Ltd", make_gstin("27AAACP9012D1Z"), "Mumbai")}
CLAIMANT, DESIGNATION, APPROVER = "Demo Partner", "Partner", "Managing Partner, ABC & Associates"
BANK = {"bank": "Demo Bank Ltd", "branch": "Pune Camp", "holder": "Demo Partner", "account_no": "009876545678",
        "ifsc": "DEMO0001234", "acct_type": "Savings"}
FASTAG = {"issuer": "Demo Bank FASTag", "vehicle_no": "MH12AB1234"}
APP_PASSWORD = "Demo@12345"
PDF_PASSWORD = "ABC2026"          # typed at upload in the video; never stored by the app
CARD_PASSWORD = "DEMO4321"        # credit card statement PDF password (typed at upload)
CARD = {"issuer": "Demo Bank Credit Card", "last4": "4321", "statement_day": 30}
CARD_PERIOD = ("2026-10-31", "2026-11-30")     # statement dated 30-11-2026; covers all of November
# key, date, transaction details, reference, amount, Dr/Cr. Left PENDING REVIEW for tagging on camera.
CARD_LINES = [
    ("cc_pay", "31/10/2026", "PAYMENT RECEIVED - THANK YOU", "CCP3110260001", "6250.00", "Cr"),
    ("cc_din", "07/11/2026", "SPICE TREE RESTAURANT PUNE", "CC0711260031", "1840.00", "Dr"),
    ("cc_soft", "09/11/2026", "LEDGERLY SOFTWARE PVT LTD BENGALURU", "CC0911260112", "5900.00", "Dr"),
    ("cc_cab", "14/11/2026", "METRO CABS MUMBAI", "CC1411260208", "1180.00", "Dr"),
    ("cc_elec", "16/11/2026", "ONLINE MART ELECTRONICS", "CC1611260377", "2999.00", "Dr"),
    ("cc_sem", "21/11/2026", "TAX FORUM PUNE LLP SEMINAR", "CC2111260415", "2360.00", "Dr"),
    ("cc_diag", "27/11/2026", "CITY HEALTH DIAGNOSTICS", "CC2711260502", "1500.00", "Dr"),
]
# Suggested tagging to perform on camera: key -> Firm/Personal, category, client, recharge, purpose
CARD_SUGGESTED = {
    "cc_din": ("Personal", "Food and Beverages", None, 0, "Family dinner"),
    "cc_soft": ("Firm", "Software and Subscriptions", None, 0, "Audit documentation software, annual licence"),
    "cc_cab": ("Firm", "Rent-a-cab / Taxi", "PQR", 1, "Local travel for PQR audit closing meeting"),
    "cc_elec": ("Personal", "Shopping", None, 0, "Headphones"),
    "cc_sem": ("Firm", "Professional Development", None, 0, "GST audit seminar"),
    "cc_diag": ("Personal", "Medical", None, 0, "Health check-up"),
}
EXTRA_CATEGORIES = [("Software and Subscriptions", "Firm"), ("Professional Development", "Firm")]
SAMPLE = "SAMPLE - FICTITIOUS DATA FOR DEMONSTRATION ONLY"

# key, date, narration, reference, amount, group, upi screenshot?
BANK_LINES = [
    ("groc", "02/11/2026", "UPI/633012345605/FRESH MART SUPERMARKET/freshmart@okhdfc/Groceries", "633012345605", "2345.60", "Personal", True),
    ("fuel", "03/11/2026", "UPI/633012345601/SHREE BALAJI PETROLEUM/sbpetro@okaxis/Fuel", "633012345601", "2800.00", "Firm", True),
    ("stat", "06/11/2026", "UPI/633012345602/OM STATIONERY MART/omstationery@ybl/Files", "633012345602", "1770.00", "Firm", True),
    ("elec", "08/11/2026", "BBPS/MSEDCL ELECTRICITY BILL/CONS 170012345678", "BBPS081126001", "1980.00", "Personal", False),
    ("food", "10/11/2026", "UPI/633012345603/HOTEL PANCHAVATI RESTAURANT/panchavati@okicici/Lunch", "633012345603", "1450.00", "Firm", True),
    ("medi", "12/11/2026", "UPI/633012345606/WELLNESS PHARMACY/wellness@oksbi/Medicines", "633012345606", "865.00", "Personal", False),
    ("cour", "14/11/2026", "UPI/633012345604/SWIFT COURIER SERVICES/swiftcourier@ybl/Courier", "633012345604", "590.00", "Firm", True),
    ("mobi", "18/11/2026", "UPI/633012345607/QUICKPAY RECHARGE/quickpay@okaxis/Mobile", "633012345607", "299.00", "Personal", False),
    ("roc", "20/11/2026", "NETBANKING/MCA21 ROC FEES/SRN AB1234567/XYZ PVT LTD", "IB201126778", "600.00", "Firm", False),
    ("shop", "25/11/2026", "UPI/633012345608/CITY FASHION STORE/cityfashion@okhdfc/Clothes", "633012345608", "3499.00", "Personal", False),
]
OPENING = 5000000                                     # paise

FASTAG_LINES = [  # date, description, transaction id, debit, credit
    ("01/11/2026", "RECHARGE VIA DEMO BANK NETBANKING", "FTR0111001", "", "1000.00"),
    ("03/11/2026", "TOLL CHALAKWADI PLAZA NH60 PUNE-NASHIK", "FTX0311001", "85.00", ""),
    ("03/11/2026", "TOLL CHALAKWADI PLAZA NH60 NASHIK-PUNE", "FTX0311002", "85.00", ""),
    ("14/11/2026", "TOLL KHALAPUR PLAZA MUMBAI-PUNE EXPWY", "FTX1411001", "320.00", ""),
    ("14/11/2026", "TOLL VASHI PLAZA SION-PANVEL", "FTX1411002", "45.00", ""),
]

# key -> category, client, rechargeable, purpose, gst (Rs; loader uses the value computed from the invoice),
#        invoice gstin, invoice no, pure agent
TAGS = {
    "fuel": ("Fuel", "XYZ", 1, "Statutory audit visit - XYZ Nashik plant", "0", None, "SBP/2611/0457", "no"),
    "stat": ("Stationery and Printing", None, 0, "Printer toner for office", "270.00", "FIRM", "OSM/26-27/0812", None),
    "food": ("Food and Beverages", "PQR", 0, "Working lunch with PQR CFO - audit planning", "69.06", "FIRM", "HP/26-27/1123", None),
    "cour": ("Courier and Postage", "PQR", 1, "Dispatch of signed audit report to PQR Mumbai", "90.00", "FIRM", "SCS/MUM/7781", None),
    "roc": ("Government Fees", "XYZ", 1, "ROC fee for XYZ Pvt Ltd form AOC-4", "0", None, "SRN AB1234567", "yes"),
    "groc": ("Groceries", None, 0, "Household groceries", "0", None, None, None),
    "elec": ("Utilities", None, 0, "Home electricity bill", "0", None, None, None),
    "medi": ("Medical", None, 0, "Medicines", "0", None, None, None),
    "mobi": ("Mobile and Internet", None, 0, "Personal mobile recharge", "0", None, None, None),
    "shop": ("Shopping", None, 0, "Clothes", "0", None, None, None),
}
TOLL_TAGS = {"CHALAKWADI": ("XYZ", "Statutory audit visit - XYZ Nashik plant"),
             "KHALAPUR": ("PQR", "Audit closing meeting at PQR Mumbai"),
             "VASHI": ("PQR", "Audit closing meeting at PQR Mumbai")}

# ---------------- document builders ----------------
def _font(size, bold=False):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "arialbd.ttf" if bold else "arial.ttf"]
    for n in names:
        for base in ("", "/usr/share/fonts/truetype/dejavu/", "C:/Windows/Fonts/"):
            try:
                return ImageFont.truetype(base + n, size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def upi_screenshot(amount: str, payee: str, vpa: str, when: str, ref: str) -> bytes:
    """A generic, unbranded UPI 'payment successful' screen (720 x 1280)."""
    W, H = 720, 1280
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 90], fill="#1f3b5b")
    d.text((30, 28), "UPI payment (sample app)", fill="white", font=_font(30, True))
    d.ellipse([W / 2 - 70, 150, W / 2 + 70, 290], fill="#1e8e3e")
    d.line([(W / 2 - 35, 222), (W / 2 - 8, 250), (W / 2 + 40, 190)], fill="white", width=12)
    d.text((W / 2, 340), "Payment successful", fill="#1b1b1b", font=_font(40, True), anchor="mm")
    d.text((W / 2, 430), f"₹{inr(to_paise(amount), symbol=False)}", fill="#1b1b1b", font=_font(64, True), anchor="mm")
    rows = [("Paid to", payee), ("UPI ID", vpa), ("Date", when), ("From", "Demo Bank Ltd XX5678"),
            ("UPI transaction ID", ref)]
    y = 540
    for label, val in rows:
        d.text((50, y), label, fill="#666666", font=_font(26))
        d.text((50, y + 36), val, fill="#1b1b1b", font=_font(32, True))
        d.line([(50, y + 90), (W - 50, y + 90)], fill="#dddddd", width=2)
        y += 110
    d.rectangle([0, H - 70, W, H], fill="#fff4e5")
    d.text((W / 2, H - 35), "SAMPLE - FICTITIOUS - FOR DEMO ONLY", fill="#a05a00", font=_font(24, True), anchor="mm")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _pdf(story, pagesize=A4) -> bytes:
    buf = io.BytesIO()

    def footer(c, doc):
        c.setFont("Helvetica-Bold", 8)
        c.setFillColor(colors.HexColor("#a05a00"))
        c.drawCentredString(doc.pagesize[0] / 2, 8 * mm, SAMPLE)
    SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm,
                      bottomMargin=16 * mm).build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=14, leading=18)
TXT = ParagraphStyle("t", fontName="Helvetica", fontSize=9, leading=12)
CELL = ParagraphStyle("c", fontName="Helvetica", fontSize=8, leading=10)


def bank_statement_rows():
    bal, rows = OPENING, []
    for key, dt, narr, ref, amt, grp, _ in BANK_LINES:
        bal -= to_paise(amt)
        rows.append((dt, narr, ref, amt, "", inr(bal, symbol=False)))
    return rows, bal


def bank_statement_pdf(password: str | None = PDF_PASSWORD) -> bytes:
    rows, closing = bank_statement_rows()
    head = [Paragraph("Demo Bank Ltd (fictitious) - Statement of Account", H1), Spacer(1, 3 * mm),
            Paragraph(f"Account holder: {BANK['holder']}<br/>Account no.: {BANK['account_no']}   IFSC: {BANK['ifsc']}"
                      f"   Branch: {BANK['branch']}<br/>Period: 01-11-2026 to 30-11-2026   "
                      f"Opening balance: {inr(OPENING, symbol=False)}   Closing balance: {inr(closing, symbol=False)}", TXT),
            Spacer(1, 4 * mm)]
    data = [["Date", "Narration", "Chq/Ref No", "Withdrawal Amt", "Deposit Amt", "Balance"]]
    data += [[r[0], Paragraph(r[1], CELL), r[2], r[3], r[4], r[5]] for r in rows]
    t = Table(data, colWidths=[19 * mm, 70 * mm, 26 * mm, 24 * mm, 21 * mm, 22 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
                           ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    raw = _pdf(head + [t])
    if not password:
        return raw
    w = PdfWriter()
    for p in PdfReader(io.BytesIO(raw)).pages:
        w.add_page(p)
    w.encrypt(user_password=password, algorithm="AES-128")
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def bank_statement_xlsx() -> bytes:
    rows, closing = bank_statement_rows()
    wb = Workbook()
    ws = wb.active
    ws.title = "Statement"
    ws.append(["Demo Bank Ltd (fictitious) - Statement of Account", "", "", "", "", SAMPLE])
    ws.append([f"A/c {BANK['account_no']}  IFSC {BANK['ifsc']}  Period 01-11-2026 to 30-11-2026"])
    ws.append([])
    ws.append(["Date", "Narration", "Chq/Ref No", "Withdrawal Amt", "Deposit Amt", "Balance"])
    for r in rows:
        ws.append(list(r))
    for col, w in zip("ABCDEF", (12, 70, 16, 15, 13, 14)):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def fastag_pdf() -> bytes:
    bal, data = 15000, [["Transaction Date", "Description", "Transaction ID", "Debit", "Credit", "Balance"]]
    for dt, desc, ref, dr, cr in FASTAG_LINES:
        bal += to_paise(cr or "0") - to_paise(dr or "0")
        data.append([dt, Paragraph(desc, CELL), ref, dr, cr, inr(bal, symbol=False)])
    t = Table(data, colWidths=[26 * mm, 66 * mm, 26 * mm, 18 * mm, 18 * mm, 22 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
                           ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("ALIGN", (3, 1), (-1, -1), "RIGHT")]))
    return _pdf([Paragraph("Demo Bank FASTag (fictitious) - Tag Statement", H1), Spacer(1, 3 * mm),
                 Paragraph(f"Vehicle: {FASTAG['vehicle_no']}   Tag holder: {BANK['holder']}   "
                           "Period: 01-11-2026 to 30-11-2026   Opening balance: 150.00", TXT), Spacer(1, 4 * mm), t])


def fastag_csv() -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Transaction Date", "Description", "Transaction ID", "Debit", "Credit"])
    w.writerows(FASTAG_LINES)
    return buf.getvalue().encode()


SHOT_TIMES = ["9:42 am", "10:15 am", "11:28 am", "1:36 pm", "4:05 pm"]


def card_statement_pdf(password: str | None = CARD_PASSWORD) -> bytes:
    dr = sum(to_paise(a) for *_, a, d in CARD_LINES if d == "Dr")
    cr = sum(to_paise(a) for *_, a, d in CARD_LINES if d == "Cr")
    opening = cr                                   # previous bill, paid in full on 31-10-2026
    due = opening - cr + dr
    summary = Table([["Statement date", "Payment due date", "Total amount due (Rs)", "Minimum amount due (Rs)"],
                     ["30-11-2026", "20-12-2026", inr(due, symbol=False), inr(due * 5 // 100 // 100 * 100 + 100, symbol=False)],
                     ["Previous balance", "Payments / credits", "Purchases / debits", "Credit limit"],
                     [inr(opening, symbol=False), inr(cr, symbol=False), inr(dr, symbol=False), "2,00,000.00"]],
                    colWidths=[45 * mm, 45 * mm, 45 * mm, 45 * mm])
    summary.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                                 ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
                                 ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#e8edf3")),
                                 ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold")]))
    data = [["Date", "Transaction Details", "Reference No", "Amount (Rs)", "Dr/Cr"]]
    data += [[dt, Paragraph(det, CELL), ref, amt, d] for _, dt, det, ref, amt, d in CARD_LINES]
    t = Table(data, colWidths=[24 * mm, 76 * mm, 34 * mm, 28 * mm, 16 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
                           ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("ALIGN", (3, 1), (3, -1), "RIGHT")]))
    raw = _pdf([Paragraph("Demo Bank Credit Card (fictitious) - Card Statement", H1), Spacer(1, 3 * mm),
                Paragraph(f"Card holder: {BANK['holder']}   Card no.: XXXX XXXX XXXX {CARD['last4']}   "
                          "Statement period: 31-10-2026 to 30-11-2026", TXT), Spacer(1, 3 * mm), summary,
                Spacer(1, 5 * mm), t])
    if not password:
        return raw
    w = PdfWriter()
    for pg in PdfReader(io.BytesIO(raw)).pages:
        w.add_page(pg)
    w.encrypt(user_password=password, algorithm="AES-128")
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def card_statement_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Card statement"
    ws.append(["Demo Bank Credit Card (fictitious)", "", "", "", SAMPLE])
    ws.append([f"Card XXXX XXXX XXXX {CARD['last4']}  Statement date 30-11-2026  Period 31-10-2026 to 30-11-2026"])
    ws.append([])
    ws.append(["Date", "Transaction Details", "Reference No", "Amount (Rs)", "Dr/Cr"])
    for _, dt, det, ref, amt, d in CARD_LINES:
        ws.append([dt, det, ref, amt, d])
    for col, w in zip("ABCDE", (12, 45, 18, 14, 8)):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def screenshot_specs():
    out = []
    for key, dt, narr, ref, amt, grp, shot in BANK_LINES:
        if shot:
            parts = narr.split("/")
            d, m, y = dt.split("/")
            out.append((key, f"upi_{key}_{ref}.png", amt, parts[2], parts[3],
                        f"{d} Nov {y}, {SHOT_TIMES[len(out)]}", ref))
    return out


def build_documents(docs: Path) -> dict:
    """Write all sample documents; returns {name: path}."""
    files = {
        "bank_pdf": docs / "1_bank_statement" / "DemoBank_statement_Nov2026_password_ABC2026.pdf",
        "bank_xlsx": docs / "1_bank_statement" / "DemoBank_statement_Nov2026.xlsx",
        "card_pdf": docs / "2_credit_card_statement" / "DemoBank_CreditCard_statement_Nov2026_password_DEMO4321.pdf",
        "card_xlsx": docs / "2_credit_card_statement" / "DemoBank_CreditCard_statement_Nov2026.xlsx",
        "fastag_pdf": docs / "4_fastag_statement" / "DemoBank_FASTag_statement_Nov2026.pdf",
        "fastag_csv": docs / "4_fastag_statement" / "DemoBank_FASTag_statement_Nov2026.csv",
    }
    for f in files.values():
        f.parent.mkdir(parents=True, exist_ok=True)
    files["bank_pdf"].write_bytes(bank_statement_pdf())
    files["bank_xlsx"].write_bytes(bank_statement_xlsx())
    files["card_pdf"].write_bytes(card_statement_pdf())
    files["card_xlsx"].write_bytes(card_statement_xlsx())
    files["fastag_pdf"].write_bytes(fastag_pdf())
    files["fastag_csv"].write_bytes(fastag_csv())
    (docs / "3_upi_screenshots").mkdir(parents=True, exist_ok=True)
    for key, name, amt, payee, vpa, when, ref in screenshot_specs():
        p = docs / "3_upi_screenshots" / name
        p.write_bytes(upi_screenshot(amt, payee, vpa, when, ref))
        files[f"upi_{key}"] = p
    (docs / "5_supporting_invoices").mkdir(parents=True, exist_ok=True)
    for key in demo_invoices.DOCUMENTS:
        name, pdf_bytes, _ = demo_invoices.build(key)
        p = docs / "5_supporting_invoices" / name
        p.write_bytes(pdf_bytes)
        files[f"inv_{key}"] = p
    return files


# ---------------- loading into the app ----------------
def doc_gst(key) -> int:
    """GST on the supporting document, computed from the document itself (0 when none)."""
    return demo_invoices.build(key)[2] if key in demo_invoices.DOCUMENTS else 0


def doc_no(key):
    spec = demo_invoices.DOCUMENTS.get(key, (None, None, None, {}))[3]
    return spec.get("no") or spec.get("srn")


def load(data_dir: Path, files: dict, stage: str = "reviewed") -> dict:
    p = paths(data_dir)
    con = db.init_db(p["db"])
    db.set_setting(con, "password_hash", hash_password(APP_PASSWORD))
    db.set_setting(con, "claimant_name", CLAIMANT)
    db.set_setting(con, "claimant_designation", DESIGNATION)
    con.execute("UPDATE firm SET name=?, gstin=?, approver=? WHERE id=1", (FIRM, FIRM_GSTIN, APPROVER))
    bank = con.execute("INSERT INTO bank_accounts (bank, branch, holder, account_no, ifsc, acct_type) "
                       "VALUES (:bank,:branch,:holder,:account_no,:ifsc,:acct_type)", BANK).lastrowid
    db.set_setting(con, "payout_account_id", str(bank))
    con.execute("INSERT INTO upi_ids (vpa, bank_account_id) VALUES ('demopartner@okdemo', ?)", (bank,))
    tag = con.execute("INSERT INTO fastags (issuer, vehicle_no) VALUES (:issuer,:vehicle_no)", FASTAG).lastrowid
    card = con.execute("INSERT INTO cards (issuer, last4, statement_day, pay_bank_account_id) "
                       "VALUES (?,?,?,?)", (CARD["issuer"], CARD["last4"], CARD["statement_day"], bank)).lastrowid
    con.executemany("INSERT OR IGNORE INTO categories (name, scope) VALUES (?,?)", EXTRA_CATEGORIES)
    db.set_setting(con, "show_backlog", "0")          # backlog section hidden in the demo
    client_ids = {k: con.execute("INSERT INTO clients (name, gstin, location) VALUES (?,?,?)", v).lastrowid
                  for k, v in CLIENTS.items()}
    con.execute("UPDATE categories SET line_limit=100000 WHERE name='Food and Beverages'")   # Rs 1,000 per line
    con.commit()
    result = {"stage": stage}
    if stage == "masters":
        con.close()
        return result

    # statements through the real import path (the PDF password is used in memory only)
    for stype, sid, key, pw, period in (("bank", bank, "bank_pdf", PDF_PASSWORD, ("2026-11-01", "2026-11-30")),
                                        ("card", card, "card_pdf", CARD_PASSWORD, CARD_PERIOD),
                                        ("fastag", tag, "fastag_pdf", None, ("2026-11-01", "2026-11-30"))):
        data = files[key].read_bytes()
        att, _ = storage.store_file(con, p["files"], data, files[key].name, "statement", period[1])
        rows = parse.read_statement(data, files[key].name, pw)
        result[stype] = service.import_rows(con, stype, sid, rows, att, files[key].name, *period)

    # UPI screenshots: OCR when Tesseract is installed, else the typed values
    ocr = upi.ocr_available()
    result["ocr_used"] = ocr
    result["upi_matched"] = 0
    for key, name, amt, payee, vpa, when, ref in screenshot_specs():
        data = files[f"upi_{key}"].read_bytes()
        text = upi.ocr_image(data) if ocr else ""
        f = upi.parse_upi_text(text) if ocr else {"upi_ref": ref, "amount": to_paise(amt), "txn_date": None, "payee": payee}
        att, _ = storage.store_file(con, p["files"], data, name, "upi_screenshot", f["txn_date"])
        cid = con.execute("INSERT INTO upi_captures (attachment_id, upi_ref, amount, txn_date, payee, ocr_text, created_at) "
                          "VALUES (?,?,?,?,?,?,?)", (att, f["upi_ref"], f["amount"], f["txn_date"], f["payee"], text,
                                                     now_iso())).lastrowid
        con.commit()
        result["upi_matched"] += 1 if service.match_capture(con, cid) else 0
    if stage == "imported":
        con.close()
        return result

    cat = {r["name"]: r["id"] for r in con.execute("SELECT id, name FROM categories")}
    for key, dt, narr, ref, amt, grp, _ in BANK_LINES:
        c, client, rech, purpose, gst, gstin, inv, pure = TAGS[key]
        t = con.execute("SELECT id, txn_date FROM transactions WHERE source_type='bank' AND narration=?", (narr,)).fetchone()
        con.execute("UPDATE transactions SET firm_personal=?, category_id=?, client_id=?, rechargeable=?, purpose=?, "
                    "gst_amount=?, invoice_gstin=?, invoice_no=?, pure_agent=?, review_status='reviewed' WHERE id=?",
                    (grp, cat[c], client_ids.get(client), rech, purpose, doc_gst(key),
                     FIRM_GSTIN if gstin == "FIRM" else None, doc_no(key) or inv, pure, t["id"]))
        if f"inv_{key}" in files:
            a, _ = storage.store_file(con, p["files"], files[f"inv_{key}"].read_bytes(), files[f"inv_{key}"].name,
                                      "receipt", t["txn_date"])
            con.execute("INSERT OR IGNORE INTO txn_attachments (txn_id, attachment_id) VALUES (?,?)", (t["id"], a))
    for t in con.execute("SELECT id, narration FROM transactions WHERE source_type='fastag' AND kind='expense'").fetchall():
        client, purpose = next(v for k, v in TOLL_TAGS.items() if k in t["narration"])
        con.execute("UPDATE transactions SET firm_personal='Firm', category_id=?, client_id=?, rechargeable=1, purpose=?, "
                    "pure_agent='no', review_status='reviewed' WHERE id=?",
                    (cat["Toll"], client_ids[client], purpose, t["id"]))
    con.execute("UPDATE transactions SET review_status='reviewed' WHERE kind='transfer' AND source_type<>'card'")
    # credit card lines are deliberately left pending review for the video
    con.commit()
    con.close()
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docs", default="./demo-aica/documents")
    ap.add_argument("--data", default="./demo-aica/data-ready")
    ap.add_argument("--stage", choices=["masters", "imported", "reviewed"], default="reviewed")
    a = ap.parse_args()
    data = Path(a.data).resolve()
    if (data / "expclaim.sqlite3").exists():
        raise SystemExit(f"{data} already has a database; choose an empty folder.")
    files = build_documents(Path(a.docs).resolve())
    print(load(data, files, a.stage))
    print(f"Run: python -m expclaim --data \"{data}\"   (app password {APP_PASSWORD}; "
          f"bank PDF password {PDF_PASSWORD}; card PDF password {CARD_PASSWORD})")


if __name__ == "__main__":
    main()
