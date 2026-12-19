"""Demonstration Mode: synthetic, clearly watermarked sample documents in a sandboxed folder.

All names, identifiers and amounts are FICTIONAL. Identifiers begin with 'ZZZ' and are
format-valid test values only. No real client or government-issued document is included.
Reset and simulation functions only operate inside the designated sample directory, which
is identified by a marker file.
"""
from __future__ import annotations

import io
import json
import os
import shutil
from pathlib import Path

from ..util import now_iso
from .audit_log import log_event
from .metadata import gstin_check_char
from .pathsafe import is_within

WATERMARK = "SAMPLE – EDUCATIONAL PURPOSE ONLY"
MARKER = ".docvault_sample_root"
DEMO_REPO = "DemoRepository"
DEMO_DEST = "DemoOrganised"


def _gstin(pan: str, state: str = "27") -> str:
    first = f"{state}{pan}1Z"
    return first + gstin_check_char(first)


CLIENTS = [
    {"name": "Aarav Textiles Private Limited", "aliases": ["Aarav Textiles", "Aarav Textiles Pvt Ltd"], "pan": "ZZZCA0001Q"},
    {"name": "Meera Kulkarni", "aliases": ["Mrs. Meera Kulkarni"], "pan": "ZZZPK0002R"},
    {"name": "Sahyadri Agro Traders LLP", "aliases": ["Sahyadri Agro Traders", "Sahyadri Agro"], "pan": "ZZZFS0003T"},
    {"name": "Nimbus Software Solutions Private Limited", "aliases": ["Nimbus Software Solutions", "Nimbus Software"],
     "pan": "ZZZCN0004U"},
]
for _c in CLIENTS:
    _c["gstin"] = _gstin(_c["pan"])


def _pdf(lines: list[str], title: str) -> bytes:
    from reportlab.lib.colors import Color, HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, invariant=1)
    c.setTitle(title)
    w, h = A4
    c.saveState()
    c.setFillColor(Color(0.85, 0.1, 0.1, alpha=0.18))
    c.setFont("Helvetica-Bold", 34)
    c.translate(w / 2, h / 2)
    c.rotate(35)
    c.drawCentredString(0, 0, "SAMPLE - EDUCATIONAL PURPOSE ONLY")
    c.restoreState()
    c.setFillColor(HexColor("#B00020"))
    c.setFont("Helvetica-Bold", 9)
    c.drawString(40, h - 30, "SAMPLE - EDUCATIONAL PURPOSE ONLY - FICTIONAL DATA (DocVault AI demonstration)")
    c.setFillColor(HexColor("#000000"))
    c.setFont("Helvetica-Bold", 15)
    c.drawString(40, h - 60, title)
    c.setFont("Helvetica", 10)
    y = h - 90
    for line in lines:
        if y < 50:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = h - 50
        c.drawString(40, y, line)
        y -= 15
    c.showPage()
    c.save()
    return buf.getvalue()


def _docx(lines: list[str], title: str) -> bytes:
    import docx
    d = docx.Document()
    d.core_properties.title = title
    d.core_properties.author = "DocVault AI sample generator"
    from datetime import datetime
    d.core_properties.created = datetime(2024, 4, 1)
    d.core_properties.modified = datetime(2024, 4, 1)
    d.add_paragraph(WATERMARK)
    d.add_heading(title, level=1)
    for l in lines:
        d.add_paragraph(l)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _xlsx(rows: list[list], title: str) -> bytes:
    from datetime import datetime
    from openpyxl import Workbook
    wb = Workbook()
    wb.properties.creator = "DocVault AI sample generator"
    wb.properties.created = datetime(2024, 4, 1)
    wb.properties.modified = datetime(2024, 4, 1)
    ws = wb.active
    ws.title = "Sheet1"
    ws.append([WATERMARK])
    ws.append([title])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _png(lines: list[str]) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1100, 700), "white")
    dr = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"), 26)
        wm = ImageFont.truetype(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arialbd.ttf"), 30)
    except OSError:
        font = wm = ImageFont.load_default()
    dr.text((30, 20), "SAMPLE - EDUCATIONAL PURPOSE ONLY", fill=(180, 0, 30), font=wm)
    y = 80
    for l in lines:
        dr.text((30, y), l, fill=(0, 0, 0), font=font)
        y += 38
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _protected_pdf(lines, title) -> bytes:
    from pypdf import PdfReader, PdfWriter
    r = PdfReader(io.BytesIO(_pdf(lines, title)))
    w = PdfWriter()
    for p in r.pages:
        w.add_page(p)
    w.encrypt(user_password="sample-password", owner_password="sample-owner", algorithm="AES-128")
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def sample_files() -> list[tuple[str, str, object]]:
    """(relative path, kind, content) – kind: pdf/docx/xlsx/csv/txt/png/raw/protected/copy."""
    A, M, S, N = CLIENTS
    files = [
        ("Aarav/GST/GSTR3B_Mar2024.pdf", "pdf", ("Form GSTR-3B (Sample)", [
            f"GSTIN: {A['gstin']}", f"Legal name of the registered person: {A['name']}", "Return Period: March 2024",
            "Financial Year 2023-24", "3.1 Details of outward supplies and inward supplies liable to reverse charge",
            "Outward taxable supplies: Rs. 18,45,000", "4. Eligible Input Tax Credit: Rs. 2,10,400",
            "Tax payable - IGST: 45,000 CGST: 1,20,000 SGST: 1,20,000", "ARN: AA2704240012345 Date of filing: 18/04/2024"])),
        ("Aarav/GST/gstr1 feb.pdf", "pdf", ("Form GSTR-1 (Sample)", [
            f"GSTIN: {A['gstin']}", f"Legal name: {A['name']}", "Tax Period: February 2024",
            "Details of outward supplies of goods or services", "B2B invoices: 42 Total taxable value: Rs. 15,30,250",
            "Filed on 10/03/2024 ARN: AA2703240098765"])),
        ("Aarav/Sales/INV-2023-24-0147.pdf", "pdf", ("TAX INVOICE (Sample)", [
            f"Supplier: {A['name']}  GSTIN: {A['gstin']}", "Invoice No: AT/2023-24/0147", "Invoice Date: 12/02/2024",
            "Billed To: Riverstone Builders (fictional)", "Place of supply: Maharashtra (27)",
            "HSN 5208  Cotton fabric 1,200 m @ Rs. 210", "Taxable value: Rs. 2,52,000  CGST 2.5%: 6,300  SGST 2.5%: 6,300",
            "Total invoice value: Rs. 2,64,600"])),
        ("Aarav/Sales/credit note 12.pdf", "pdf", ("CREDIT NOTE (Sample)", [
            f"Issued by: {A['name']}  GSTIN: {A['gstin']}", "Credit Note No: CN/2023-24/012", "Date: 05/03/2024",
            "Against original Tax Invoice No AT/2023-24/0147", "Reason: sales return of damaged goods",
            "Taxable value reduced: Rs. 21,000  GST reversed: Rs. 1,050"])),
        ("Aarav/Purchase/DebitNote_DN-2023-24-004.docx", "docx", ("DEBIT NOTE (Sample)", [
            f"Issued by {A['name']} to Lotus Hardware Traders (fictional)", "Debit Note No: DN/2023-24/004",
            "Date: 22/01/2024", "Reference: Invoice LH/2023-24/889", "Reason: price revision - short billing",
            "Additional taxable value Rs. 8,000; Additional GST Rs. 1,440"])),
        ("Aarav/Bank/Aarav_BankStatement_FY2023-24.xlsx", "xlsx", ("Statement of Account (Sample)", [
            ["Bank", "Sample National Bank (fictional)"], ["Account holder", A["name"]], ["Account number", "XXXXXX4821"],
            ["Period", "01/04/2023 to 31/03/2024"], ["Opening balance", 412500], [],
            ["Date", "Narration", "Withdrawal", "Deposit", "Balance"],
            ["05/04/2023", "NEFT from Riverstone Builders", "", 250000, 662500],
            ["12/04/2023", "GST payment challan", 95000, "", 567500],
            ["31/03/2024", "Interest credited", "", 3120, 570620], ["Closing balance", "", "", "", 570620]])),
        ("Aarav/Accounts/Financials FY23-24 final.pdf", "pdf", ("Financial Statements (Sample)", [
            f"{A['name']}", "Balance Sheet as at 31st March 2024", "Financial Year 2023-24",
            "Equity and liabilities: Share capital Rs. 10,00,000; Reserves and surplus Rs. 48,20,000",
            "Statement of Profit and Loss for the year ended 31 March 2024",
            "Revenue from operations Rs. 2,14,50,000; Profit before tax Rs. 18,40,000",
            "Notes to the financial statements - significant accounting policies"])),
        ("Aarav/Accounts/TaxAudit_3CA_3CD_FY2023-24.pdf", "pdf", ("Form No. 3CA / 3CD (Sample)", [
            "Tax audit report under section 44AB of the Income-tax Act, 1961", f"Name of assessee: {A['name']}",
            f"PAN: {A['pan']}", "Previous year: Financial Year 2023-24", "Assessment Year 2024-25",
            "Particulars in Form 3CD are true and correct. Report dated 25/09/2024"])),
        ("Aarav/GST/RegistrationCertificate.pdf", "pdf", ("Form GST REG-06 Registration Certificate (Sample)", [
            f"Registration Number: {A['gstin']}", f"Legal Name: {A['name']}",
            "Constitution of Business: Private Limited Company", "Date of Liability: 01/07/2017",
            "Address of principal place of business: Bhiwandi, Maharashtra (fictional)"])),
        ("Aarav/Notices/ASMT10_notice.pdf", "pdf", ("Form GST ASMT-10 (Sample)", [
            f"GSTIN: {A['gstin']}", f"Name: {A['name']}", "Notice for intimating discrepancies in the return after scrutiny",
            "Tax period: Financial Year 2022-23", "Reference No: ZD2706240011223 Dated: 14/06/2024",
            "You are directed to explain the discrepancies in Form ASMT-11 within 30 days."])),
        ("Aarav/Legal/Certificate_of_Incorporation.pdf", "pdf", ("Certificate of Incorporation (Sample)", [
            f"I hereby certify that {A['name']} is incorporated on 12/05/2016 under the Companies Act, 2013",
            "and that the company is limited by shares.", "Corporate Identity Number (CIN): U17000MH2016PTC999999 (fictional)",
            "Given under my hand at Mumbai. Registrar of Companies (sample)."])),
        ("Meera/ITR/ITR-V_AY2024-25.pdf", "pdf", ("INDIAN INCOME TAX RETURN ACKNOWLEDGEMENT - ITR-V (Sample)", [
            "Assessment Year 2024-25", f"Name: {M['name']}", f"PAN: {M['pan']}", "Form number: ITR-1",
            "Acknowledgement Number: 512345678901234", "e-Filing date: 28/07/2024",
            "Total income: Rs. 9,84,500  Taxes paid: Rs. 62,300", "e-Verification status: verified (Aadhaar OTP)"])),
        ("Meera/ITR/Computation_AY2024-25.pdf", "pdf", ("Computation of Total Income (Sample)", [
            f"Name of the Assessee: {M['name']}", f"PAN: {M['pan']}", "Assessment Year 2024-25 (Financial Year 2023-24)",
            "Return of income in Form ITR-1", "Income from salary: Rs. 9,20,000; Income from other sources: Rs. 64,500",
            "Gross total income: Rs. 9,84,500; Deductions under Chapter VI-A: Rs. 1,50,000", "Tax payable: Rs. 62,300"])),
        ("Meera/Notices/Intimation_143(1).pdf", "pdf", ("Intimation u/s 143(1) (Sample)", [
            "Income Tax Department (sample)", f"Name: {M['name']}", f"PAN: {M['pan']}", "Assessment Year 2024-25",
            "Intimation u/s 143(1) of the Income-tax Act, 1961", "DIN: ITBA/AST/S/143(1)/2024-25/1000123456",
            "Date of intimation: 02/10/2024", "Refund determined: Rs. 1,240"])),
        ("Meera/TDS/Form16_FY2023-24.pdf", "pdf", ("FORM NO. 16 (Sample)", [
            "Certificate under section 203 of the Income-tax Act, 1961 for tax deducted at source on salary",
            "Name of employer: Pinnacle Infotech Pvt Ltd (fictional)  TAN: ZZZP01234Z",
            f"Name of employee: {M['name']}  PAN of employee: {M['pan']}", "Assessment Year 2024-25",
            "Tax deducted and deposited: Rs. 58,400", "Date: 10/06/2024"])),
        ("Meera/TDS/Form16A_Q3.pdf", "pdf", ("FORM NO. 16A (Sample)", [
            "Certificate under section 203 for tax deducted at source other than salary", "Deductor: Orion Polymers Pvt Ltd (fictional)",
            f"Deductee: {M['name']}  PAN: {M['pan']}", "Section 194J  Quarter Q3  Financial Year 2023-24",
            "Amount paid: Rs. 75,000  Tax deducted: Rs. 7,500", "Date: 15/02/2024"])),
        ("Meera/PAN_details_sheet.txt", "txt", "\n".join([
            WATERMARK, "PAN details sheet (fictional sample)", "Permanent Account Number allotment details",
            f"Name: {M['name']}", f"PAN: {M['pan']}", "Date of allotment: 14/08/2009",
            "Note: this is NOT an identity document; synthetic demonstration data only."])),
        ("Meera/Bank/Meera_statement_Q4.csv", "csv", "\n".join([
            WATERMARK, "Bank statement - Statement of account (fictional)", f"Account holder,{M['name']}",
            "Period,01/01/2024 to 31/03/2024", "Opening balance,1,24,300", "Date,Description,Debit,Credit,Balance",
            "05/01/2024,Salary credit NEFT,,76000,200300", "10/01/2024,UPI rent payment,22000,,178300",
            "31/03/2024,Interest credited,,812,179112", "Closing balance,,,,179112"])),
        ("Sahyadri/Agreement_Lease_Godown.docx", "docx", ("Lease Deed (Sample)", [
            f"This Agreement is made and entered into at Nashik on 01/04/2023 between {S['name']} (Lessee)",
            "and Evergreen Agro Industries (fictional) (Lessor) for a godown premises.",
            "Term: 36 months. Monthly rent: Rs. 45,000. Security deposit: Rs. 2,70,000.",
            "In witness whereof the parties have signed this deed. Witnesses: (fictional)"])),
        ("Sahyadri/Letters/letter to bank.docx", "docx", ("Letter (Sample)", [
            "To, The Branch Manager, Demo Urban Bank (fictional), Nashik", "Date: 18/11/2024",
            "Subject: Request for balance confirmation certificate as on 31/03/2024",
            f"Dear Sir, We, {S['name']}, request you to issue the balance confirmation certificate.",
            "Yours faithfully, Designated Partner"])),
        ("Sahyadri/Scans/scan0001.png", "png", [
            "TAX INVOICE", "Invoice No: SAT/24-25/031", "Invoice Date: 03/06/2024",
            f"Supplier: {S['name']}", f"GSTIN: {S['gstin']}", "Taxable value Rs. 64,000 CGST 2.5% SGST 2.5%",
            "Total Rs. 67,200"]),
        ("Sahyadri/GST/GSTR3B combined.pdf", "pdf", ("Form GSTR-3B (Sample)", [
            f"GSTIN: {S['gstin']}", f"Legal name: {S['name']}",
            "Summary prepared for Financial Year 2022-23 and Financial Year 2023-24 (two periods combined)",
            "Outward taxable supplies: Rs. 6,40,000", "Eligible input tax credit: Rs. 41,000"])),
        ("Sahyadri/Bank/SBA-statement-2023.pdf", "pdf", ("Bank Statement (Sample)", [
            "Statement of Account - Fictional Bank of India", f"Account holder: {S['name']}",
            "Account number: XXXXXX7710  IFSC: SMPL0001234", "Period: 01/04/2023 to 30/09/2023",
            "Opening balance: Rs. 3,12,000", "Closing balance: Rs. 4,05,750"])),
        ("Nimbus/Financials_FY2023-24.xlsx", "xlsx", ("Financial Statements (Sample)", [
            ["Company", N["name"]], ["Balance Sheet as at 31st March 2024"], ["Financial Year 2023-24"],
            ["Share capital", 500000], ["Reserves and surplus", 2340000],
            ["Statement of Profit and Loss for the year ended 31 March 2024"], ["Revenue from operations", 9875000],
            ["Profit before tax", 1210000], ["Notes to the financial statements"]])),
        ("Nimbus/Independent_Auditors_Report_FY2023-24.pdf", "pdf", ("Independent Auditor's Report (Sample)", [
            f"To the Members of {N['name']}", "Report on the audit of the standalone financial statements",
            "Financial Year 2023-24", "Opinion: In our opinion the financial statements give a true and fair view.",
            "For Sample & Co., Chartered Accountants (fictional)  UDIN: 24999999ZZZZZZ1234", "Place: Pune  Date: 30/08/2024"])),
        ("Nimbus/MOA_Nimbus.docx", "docx", ("Memorandum of Association (Sample)", [
            f"Memorandum of Association of {N['name']}", "1. The name of the company is Nimbus Software Solutions Private Limited.",
            "2. The registered office of the company will be situated in the State of Maharashtra.",
            "3. The objects to be pursued by the company on its incorporation are software development services."])),
        ("Inbox/notes_empty.txt", "raw", b""),
        ("Inbox/corrupt_statement.pdf", "raw", b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj << /Type /Catalog /Pages 2 0 R >>\n"
                                               b"this file is intentionally truncated and corrupt for demonstration"),
        ("Inbox/protected_invoice.pdf", "protected", ("TAX INVOICE (Sample, password protected)", [
            "Invoice No: AT/2024-25/0003", f"Supplier: {A['name']}", "Invoice Date: 04/04/2024"])),
        ("Inbox/legacy_ledger.tally", "raw", b"SAMPLE - EDUCATIONAL PURPOSE ONLY\nUnsupported legacy export format (fictional)\n"),
        ("Inbox/misc document final (1).docx", "docx", ("Untitled (Sample)", [
            "Please see attached.", "Follow up next week regarding the pending items.", "Regards"])),
        ("Inbox/Invoice_conflicting_dates.pdf", "pdf", ("TAX INVOICE (Sample)", [
            f"Supplier: {A['name']}  GSTIN: {A['gstin']}", "Invoice No: AT/2023-24/0199", "Financial Year 2023-24",
            "Invoice Date: 15/05/2024", "Taxable value Rs. 40,000  CGST Rs. 1,000  SGST Rs. 1,000"])),
        ("Downloads/ITR copy.pdf", "copy", "Meera/ITR/ITR-V_AY2024-25.pdf"),
        ("Downloads/statement (1).csv", "copy", "Meera/Bank/Meera_statement_Q4.csv"),
        ("Downloads/INV-2023-24-0147 - Copy.pdf", "copy", "Aarav/Sales/INV-2023-24-0147.pdf"),
    ]
    return files


EMPTY_FOLDERS = ["Old Scans", "Aarav/Archive 2019"]


def demo_root(paths) -> Path:
    return paths.samples / DEMO_REPO


def generate_demo(paths, target: Path | None = None, db=None) -> dict:
    root = Path(target) if target else demo_root(paths)
    if root.exists() and not (root / MARKER).exists() and any(root.iterdir()):
        raise RuntimeError(f"Refusing to write sample data into a non-sample folder: {root}")
    root.mkdir(parents=True, exist_ok=True)
    (root / MARKER).write_text(json.dumps({"purpose": "DocVault AI synthetic sample data", "created": now_iso()}))
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(root / MARKER), 0x2)
    count = 0
    for rel, kind, content in sample_files():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if kind == "pdf":
            data = _pdf(content[1], content[0])
        elif kind == "protected":
            data = _protected_pdf(content[1], content[0])
        elif kind == "docx":
            data = _docx(content[1], content[0])
        elif kind == "xlsx":
            data = _xlsx(content[1], content[0])
        elif kind in ("csv", "txt"):
            data = content.encode("utf-8")
        elif kind == "png":
            data = _png(content)
        elif kind == "copy":
            continue
        else:
            data = content
        p.write_bytes(data)
        count += 1
    for rel, kind, content in sample_files():
        if kind == "copy":
            shutil.copyfile(root / content, root / rel)
            count += 1
    for e in EMPTY_FOLDERS:
        (root / e).mkdir(parents=True, exist_ok=True)
    if db is not None:
        log_event(db, "demo_data_generated", str(root), None, f"{count} synthetic files")
    return {"root": str(root), "files": count}


def seed_demo_master(db) -> int:
    """Insert fictional clients and an example expected-document checklist (idempotent)."""
    added = 0
    for c in CLIENTS:
        if not db.one("SELECT id FROM clients WHERE name=?", (c["name"],)):
            db.execute("INSERT INTO clients(name, aliases, pan, gstin, notes, is_sample, created_at) VALUES (?,?,?,?,?,1,?)",
                       (c["name"], json.dumps(c["aliases"]), c["pan"], c["gstin"] if "P" != c["pan"][3] else None,
                        "FICTIONAL SAMPLE CLIENT", now_iso()))
            added += 1
    aarav = db.scalar("SELECT id FROM clients WHERE name=?", (CLIENTS[0]["name"],))
    meera = db.scalar("SELECT id FROM clients WHERE name=?", (CLIENTS[1]["name"],))
    items = [(aarav, "2023-24", "GST return", "GSTR-3B for each month"),
             (aarav, "2023-24", "Bank statement", "Full-year bank statement"),
             (aarav, "2023-24", "Audit report", "Tax audit report"),
             (aarav, "2023-24", "TDS certificate", "Form 16A from customers"),
             (meera, "2023-24", "ITR acknowledgement", "ITR-V"),
             (meera, "2023-24", "TDS certificate", "Form 16"),
             (meera, "2023-24", "Bank statement", "Savings account statement")]
    if not db.scalar("SELECT COUNT(*) FROM checklist_items", default=0):
        for cid, fy, cat, desc in items:
            db.execute("INSERT INTO checklist_items(client_id, financial_year, category, description, created_at) "
                       "VALUES (?,?,?,?,?)", (cid, fy, cat, desc, now_iso()))
    if added:
        log_event(db, "demo_master_seeded", "clients", None, f"{added} fictional clients")
    return added


def _guard(paths, root: Path) -> Path:
    root = Path(root).resolve()
    if not (root / MARKER).exists() or not is_within(root, paths.samples):
        raise RuntimeError("Operation refused: the folder is not the designated DocVault sample directory.")
    return root


def simulate_changes(paths, root: Path | None = None, db=None) -> list[str]:
    """Add a new sample file, modify one and rename one – only inside the sample directory."""
    root = _guard(paths, root or demo_root(paths))
    actions = []
    csvp = root / "Meera/Bank/Meera_statement_Q4.csv"
    if csvp.exists():
        with open(csvp, "a", encoding="utf-8") as f:
            f.write("\n02/04/2024,Simulated late entry (demo modification),500,,178612")
        actions.append(f"Modified: {csvp.relative_to(root)}")
    newp = root / "Inbox" / f"New_TaxInvoice_{now_iso()[11:19].replace(':', '')}.pdf"
    newp.write_bytes(_pdf([f"Supplier: {CLIENTS[0]['name']}  GSTIN: {CLIENTS[0]['gstin']}",
                           f"Invoice No: AT/2024-25/{now_iso()[17:19]}5", "Invoice Date: 10/12/2024",
                           "Place of supply: Maharashtra", "Taxable value Rs. 12,000 CGST Rs. 300 SGST Rs. 300"],
                          "TAX INVOICE (Sample - simulated new file)"))
    actions.append(f"Added: {newp.relative_to(root)}")
    old = root / "Sahyadri/Letters/letter to bank.docx"
    if old.exists():
        new = old.with_name("Sahyadri_BankLetter_2024-11-18.docx")
        if not new.exists():
            old.rename(new)
            actions.append(f"Renamed: {old.name} → {new.name}")
    if db is not None:
        log_event(db, "demo_changes_simulated", str(root), None, "; ".join(actions))
    return actions


def reset_demo(paths, db=None) -> dict:
    root = demo_root(paths)
    if root.exists():
        _guard(paths, root)
        shutil.rmtree(root)
    dest = paths.samples / DEMO_DEST
    if dest.exists() and is_within(dest, paths.samples):
        shutil.rmtree(dest)
    res = generate_demo(paths, root)
    if db is not None:
        log_event(db, "demo_data_reset", str(root), None, f"{res['files']} files regenerated")
    return res
