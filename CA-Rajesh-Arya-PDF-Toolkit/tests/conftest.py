"""
Shared test fixtures. Every sample document is generated on the fly with
fictitious data - no real client documents are used or stored.
"""
import io
import random
import sys
from pathlib import Path

import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

NAME = "Ramesh Kumar Sharma"           # fictitious person used in the samples
PAN = "ABCPS1234K"


def _statement(path: Path) -> None:
    """3 pages: KYC letter (+ comment, metadata), borderless bank statement, ruled trial balance."""
    random.seed(7)
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_htmlbox(pymupdf.Rect(50, 50, 545, 800), f"""
    <h2>Confirmation of Balance</h2>
    <p>Borrower: <b>{NAME}</b>, PAN {PAN}, Aadhaar 4567 8901 2345.<br>
    GSTIN 27ABCPS1234K1Z5, TAN MUMR12345C, IFSC HDFC0001234.<br>
    Contact: ramesh.sharma@example.com, mobile +91 98765 43210.<br>
    Loan account number 50100234567890 with HDFC Bank, Andheri branch.</p>
    <p>{NAME} is the primary borrower. Line kept after redaction.</p>""")
    p.add_text_annot((400, 60), f"Internal note: PAN {PAN} verified")
    doc.set_metadata({"author": NAME, "title": f"Balance confirmation - {PAN}"})

    p2 = doc.new_page()
    p2.insert_text((50, 60), "STATEMENT OF ACCOUNT  -  A/c 50100234567890", fontsize=12)
    cols = [50, 130, 330, 410, 490]
    for x, h in zip(cols, ["Date", "Narration", "Withdrawal", "Deposit", "Balance"]):
        p2.insert_text((x, 100), h, fontsize=9, fontname="hebo")
    bal, y = 250000.0, 118
    for i in range(20):
        amt = round(random.uniform(500, 60000), 2)
        dep = i % 3 == 0
        bal = bal + amt if dep else bal - amt
        row = [f"{i + 1:02d}/06/2024", random.choice(["NEFT-SALARY", "UPI/AMAZON", "ATM WDL", "IMPS/RENT"]),
               "" if dep else f"{amt:,.2f}", f"{amt:,.2f}" if dep else "", f"{bal:,.2f}"]
        for x, v in zip(cols, row):
            if v:
                xx = x + 70 - pymupdf.get_text_length(v, fontsize=9) if x >= 330 else x
                p2.insert_text((xx, y), v, fontsize=9)
        y += 14

    p3 = doc.new_page()
    p3.insert_text((50, 60), "TRIAL BALANCE AS AT 31.03.2024", fontsize=12, fontname="hebo")
    xs = [50, 80, 260, 380, 470, 560]
    rows = [["Sl.", "Ledger Account", "Group", "Debit (Rs)", "Credit (Rs)"],
            ["1", "Sundry Debtors - Domestic customers (net of provision)", "Current Assets", "18,45,230.00", ""],
            ["2", "Bank of Baroda C/c A/c", "Bank OD", "", "9,87,654.32"],
            ["3", "Salary & Wages", "Indirect Exp", "4,20,000.00", ""],
            ["4", "GST Payable", "Duties & Taxes", "", "(12,500.00)"]]
    y = 80
    for r, h in zip(rows, [24, 34, 22, 22, 22]):
        for k in range(5):
            cell = pymupdf.Rect(xs[k], y, xs[k + 1], y + h)
            p3.draw_rect(cell, color=(0, 0, 0), width=0.6)
            if r[k]:
                p3.insert_textbox(cell + (3, 2, -3, 2), r[k], fontsize=8.5,
                                  fontname="hebo" if r is rows[0] else "helv", align=2 if k >= 3 else 0)
        y += h
    doc.save(path)


def _image_pdf(path: Path, pages: int, noise: bool = True) -> None:
    random.seed(3)
    doc = pymupdf.open()
    for i in range(pages):
        im = Image.new("RGB", (1240, 1754), (250, 250, 245))
        d = ImageDraw.Draw(im)
        for k in range(40):
            d.text((80, 80 + k * 40), f"Page {i + 1} line {k + 1}: voucher scan sample text " * 2, fill=(30, 30, 30))
        if noise:
            for _ in range(150):
                x, y = random.randint(0, 1239), random.randint(0, 1753)
                d.ellipse((x, y, x + 3, y + 3), fill=(random.randint(150, 220),) * 3)
        im = im.filter(ImageFilter.GaussianBlur(0.8))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=95)
        page = doc.new_page()
        page.insert_image(page.rect, stream=buf.getvalue())
    doc.save(path)


def _replica(path: Path) -> None:
    """Report whose bookmarks, headers, tags and ActualText repeat a name and code."""
    name, code = "Meera Khanna", "48213"
    doc = pymupdf.open()
    p0 = doc.new_page()
    for i, ln in enumerate([name, "Flat 12, Sea View CHS", "Bandra West", "Mumbai 400050"]):
        p0.insert_text((60, 120 + 16 * i), ln, fontsize=12)
    p1 = doc.new_page()
    p1.insert_text((60, 100), "Client Name:", fontsize=11)
    p1.insert_text((150, 100), name, fontsize=11)
    p1.insert_text((150, 118), f"{name} Growth Fund ( {code} )", fontsize=11)
    p1.insert_text((60, 200), "Registered Office: Example Towers, Fort, Mumbai 400 001", fontsize=9)
    for k in range(3):
        p = doc.new_page()
        p.insert_text((40, 40), f"{name} Growth Fund", fontsize=9)
        p.insert_text((40, 80), f"Holding Statement page {k + 1}", fontsize=11)
    last = doc[-1]
    xref = last.get_contents()[0]
    doc.update_stream(xref, doc.xref_stream(xref) + b"\n/Span <</ActualText (" + name.encode() +
                      b")>> BDC BT /helv 9 Tf 40 300 Td (" + name.encode() + b") Tj ET EMC\n")
    doc.set_toc([[1, "Address Page 1", 1], [2, "48,213", 1], [1, "Covering Letter", 2], [2, code, 2],
                 [1, "Holding Statement", 3], [2, f"{name} Growth Fund", 3]])
    se, root = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(se, f"<</Type/StructElem/S/P/P {root} 0 R/Pg {doc[1].xref} 0 R/ActualText ({name})/K 0>>")
    doc.update_object(root, f"<</Type/StructTreeRoot/K [{se} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    doc.save(path)


def _six_pages(path: Path) -> None:
    """6 pages, one rotated; bookmarks, properties, a comment, white + off-page text, an incremental save."""
    doc = pymupdf.open()
    for i in range(6):
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 100), f"Body text of page {i + 1}", fontsize=14)
    doc[3].set_rotation(90)
    doc[1].insert_text((72, 200), "secret white note", fontsize=10, color=(1, 1, 1))
    doc[2].insert_text((700, 900), "hidden off page", fontsize=10)
    doc[0].add_text_annot((300, 300), "Reviewer: check client PAN")
    doc.set_toc([[1, "Annexure A - Bank statements", 1], [1, "Annexure B - Ledger", 3], [1, "Annexure C - Notes", 5]])
    doc.set_metadata({"author": "Somebody", "title": "Working file"})
    doc.save(path)
    d = pymupdf.open(path)
    d[5].insert_text((72, 300), "added later", fontsize=10)
    d.saveIncr()
    d.close()


@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    folder = tmp_path_factory.mktemp("samples")
    _statement(folder / "statement.pdf")
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((72, 100), "Rotated page: PAN ZZZPK9876Q appears here", fontsize=14)
    p.insert_text((72, 120), "This second line must survive", fontsize=14)
    p.set_rotation(90)
    doc.save(folder / "rotated.pdf")
    src = pymupdf.open(folder / "statement.pdf")
    pix = src[0].get_pixmap(dpi=200)
    scan = pymupdf.open()
    sp = scan.new_page(width=src[0].rect.width, height=src[0].rect.height)
    sp.insert_image(sp.rect, stream=pix.tobytes("jpeg"))
    scan.save(folder / "scanned.pdf")
    _image_pdf(folder / "heavy_scan.pdf", 4)
    locked = pymupdf.open()
    locked.new_page().insert_text((72, 72), "Secret salary for PAN AAAPZ1111A")
    locked.save(folder / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="1234", owner_pw="owner")
    im = Image.new("RGB", (1200, 1600), "white")
    ImageDraw.Draw(im).text((100, 100), "RECEIPT No. 4512  Amount Rs 18,500", fill="black")
    im.save(folder / "receipt.jpg", quality=90)
    sig = Image.new("RGB", (900, 300), (250, 249, 245))
    ImageDraw.Draw(sig).line([(60, 220), (200, 80), (300, 230), (420, 90), (560, 210), (800, 120)],
                             fill=(20, 30, 120), width=12)
    sig.save(folder / "signature.jpg", quality=92)
    _replica(folder / "replica.pdf")
    _six_pages(folder / "six_pages.pdf")
    return folder


@pytest.fixture
def out(tmp_path):
    return tmp_path


def all_bytes(path) -> bytes:
    """Every object and decompressed stream in a PDF, for leak checks."""
    doc = pymupdf.open(path)
    raw = b""
    for x in range(1, doc.xref_length()):
        raw += (doc.xref_object(x) or "").encode("latin-1", "ignore")
        try:
            if doc.xref_is_stream(x):
                raw += doc.xref_stream(x) or b""
        except Exception:
            pass
    return raw


def encodings(text: str):
    return [text.encode(), text.encode("utf-16-be"), text.encode().hex().encode(),
            text.encode().hex().upper().encode(), text.encode("utf-16-be").hex().encode(),
            text.encode("utf-16-be").hex().upper().encode()]
