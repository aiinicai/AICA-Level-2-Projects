"""Synthetic PDF fixture generator for the PDF engine tests.

EVERY name, PAN, TAN, account number and amount below is invented.  No real
client data is, or may be, used.  Run ``python tests/pdf_fixtures.py <outdir>``
to write the fixtures to a folder for manual inspection.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# ---- synthetic identifiers -------------------------------------------------
NAME = "Ravi Kumar Sharma"
NAME_SHORT = "Ravi Kumar"
FIRST = "Ravi"
PAN = "ABCDE1234F"
TAN = "MUMA12345B"
ACCT = "00112233445566"
EMPLOYER = "Zenith Synthetic Traders Pvt Ltd"
AMT1 = "1,23,456.00"
AMT2 = "7,89,000.50"
SECRET_META = "Confidential Synthetic Author Meena Rao"

MAPPING = {
    NAME: "Amit Verma Nair",
    NAME_SHORT: "Amit Verma",
    FIRST: "Amit",
    PAN: "QWERT9876Z",
    TAN: "DELX98765K",
    ACCT: "99887766554433",
    EMPLOYER: "Orbit Fictional Services Pvt Ltd",
    AMT1: "2,46,912.00",
    AMT2: "15,78,001.00",
}


def _page1(c: canvas.Canvas) -> None:
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, 800, "Synthetic Form 26AS Extract")
    c.setFont("Helvetica", 11)
    c.drawString(50, 770, f"Assessee: {NAME}   PAN: {PAN}")
    c.drawString(50, 752, f"Deductor: {EMPLOYER}   TAN: {TAN}")
    c.drawString(50, 734, f"Short reference: {NAME_SHORT} (first name {FIRST})")
    c.drawString(50, 716, f"Bank account {ACCT} credited.")
    # right aligned amounts in a table
    c.setFont("Helvetica", 11)
    c.drawString(50, 680, "Salary")
    c.drawRightString(400, 680, AMT1)
    c.drawString(50, 662, "Interest")
    c.drawRightString(400, 662, AMT2)
    c.drawString(50, 644, "Repeat PAN: " + PAN + " and again " + PAN + ".")
    c.line(50, 600, 400, 600)


def _page2(c: canvas.Canvas) -> None:
    c.setFont("Times-Roman", 12)
    c.drawString(60, 780, f"Page two. Certificate for {NAME}.")
    c.drawString(60, 760, f"TAN {TAN} / PAN {PAN} / Amount {AMT1}")
    c.setFont("Courier", 10)
    c.drawString(60, 740, f"MONO {NAME_SHORT} {AMT2}")


def make_basic(path: Path, *, with_metadata: bool = True) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    if with_metadata:
        c.setAuthor(SECRET_META)
        c.setTitle(f"Statement for {NAME}")
        c.setSubject(f"PAN {PAN}")
        c.setKeywords(TAN)
    _page1(c)
    c.showPage()
    _page2(c)
    c.showPage()
    c.save()
    return path


def make_with_extras(path: Path, tmp: Path) -> Path:
    """basic + attachment, form field, JS, annotation, link, bookmark, XMP, all carrying secrets."""
    base = make_basic(tmp / "_extras_base.pdf")
    doc = pymupdf.open(str(base))
    doc.embfile_add("notes.txt", f"attached note about {NAME} PAN {PAN}".encode(), desc=f"for {NAME}")
    pg = doc[0]
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "client"
    w.field_value = f"{NAME} {PAN}"
    w.rect = pymupdf.Rect(50, 20, 300, 40)
    pg.add_widget(w)
    pg.add_text_annot((300, 300), f"Comment: check {NAME}")
    pg.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(50, 100, 150, 120),
                    "uri": f"https://example.invalid/?pan={PAN}"})
    doc.set_toc([[1, f"Chapter for {NAME}", 1]])
    doc.set_xml_metadata(f"<x:xmpmeta xmlns:x='adobe:ns:meta/'><dc:title>{NAME} {PAN}</dc:title></x:xmpmeta>")
    # document level JavaScript + OpenAction
    js = doc.get_new_xref()
    doc.update_object(js, f"<< /S /JavaScript /JS (app.alert('{NAME}');) >>")
    cat = doc.pdf_catalog()
    doc.xref_set_key(cat, "OpenAction", f"{js} 0 R")
    doc.save(str(path))
    doc.close()
    return path


def make_scanned(path: Path) -> Path:
    src = pymupdf.open()
    p = src.new_page()
    p.insert_text((72, 100), f"SCANNED {NAME} {PAN}", fontsize=18)
    pix = p.get_pixmap(dpi=100)
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_image(pg.rect, pixmap=pix)
    doc.save(str(path))
    return path


def make_text_plus_image(path: Path) -> Path:
    src = pymupdf.open()
    p = src.new_page()
    p.insert_text((72, 100), f"LOGO {NAME}", fontsize=18)
    pix = p.get_pixmap(dpi=60)
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_text((72, 72), f"Visible text {NAME}", fontsize=12)
    pg.insert_image(pymupdf.Rect(72, 100, 300, 160), pixmap=pix)
    doc.save(str(path))
    return path


def make_ocg(path: Path) -> Path:
    doc = pymupdf.open()
    pg = doc.new_page()
    ocg = doc.add_ocg("Hidden layer", on=False)
    pg.insert_text((72, 72), f"Visible {NAME}", fontsize=12)
    pg.insert_text((72, 120), f"Layered {PAN}", fontsize=12, oc=ocg)
    doc.save(str(path))
    return path


def make_rotated(path: Path) -> Path:
    base = path.with_name(path.stem + "_plain.pdf")
    c = canvas.Canvas(str(base), pagesize=A4)
    c.setFont("Helvetica", 11)
    c.drawString(50, 780, f"Rotated page for {NAME} PAN {PAN}")
    c.drawRightString(400, 760, AMT1)
    c.showPage()
    c.save()
    doc = pymupdf.open(str(base))
    doc[0].set_rotation(90)
    doc.save(str(path))
    doc.close()
    return path


def make_sideways_text(path: Path) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 11)
    c.drawString(50, 780, "Horizontal line only")
    c.saveState()
    c.translate(300, 300)
    c.rotate(90)
    c.drawString(0, 0, f"Sideways {NAME} {PAN}")
    c.restoreState()
    c.showPage()
    c.save()
    return path


def make_encrypted(path: Path, password: str) -> Path:
    base = make_basic(path.with_name(path.stem + "_plain.pdf"))
    doc = pymupdf.open(str(base))
    doc.save(str(path), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password,
             owner_pw=password + "_owner")
    doc.close()
    return path


def make_crossline(path: Path) -> Path:
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_textbox(pymupdf.Rect(72, 72, 160, 140), f"Name on record: {NAME}.", fontsize=12)
    doc.save(str(path))
    return path


def make_two_column_split(path: Path) -> Path:
    """Name split across two distant text blocks -> cannot be matched as one string."""
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 11)
    c.drawString(50, 780, "Ravi")
    c.drawString(50, 400, "Kumar Sharma")
    c.showPage()
    c.save()
    return path


def make_case_variant(path: Path) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 11)
    c.drawString(50, 780, f"Upper-case form: {NAME.upper()}")
    c.drawString(50, 760, f"Proper form: {NAME}")
    c.showPage()
    c.save()
    return path


def make_embedded_in_word(path: Path) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 11)
    c.drawString(50, 780, "Ravindra and Ravi and Ravine")
    c.showPage()
    c.save()
    return path


def make_hidden_text(path: Path) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 11)
    c.drawString(50, 780, "Visible line with no identifiers")
    c.setFillColorRGB(1, 1, 1)
    c.drawString(50, 760, f"White text {PAN}")
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 11)
    c.drawString(-300, 700, f"Off page {TAN}")   # outside the media box
    c.setFont("Helvetica", 1)
    c.drawString(50, 740, f"tiny {ACCT}")
    c.showPage()
    c.save()
    return path


def make_actualtext(path: Path) -> Path:
    """Marked content carrying /ActualText with an original string (decoded-stream leak vector)."""
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_text((72, 72), "Marked content line", fontsize=12)
    xref = pg.get_contents()[0]
    stream = doc.xref_stream(xref)
    stream = (f"/Span << /ActualText ({NAME}) >> BDC\n".encode() + stream + b"\nEMC\n")
    doc.update_stream(xref, stream)
    doc.save(str(path))
    return path


def make_overflow(path: Path) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 11)
    c.drawString(50, 780, "Id: " + PAN + " end")
    c.showPage()
    c.save()
    return path


def make_nonlatin_target(path: Path) -> Path:
    return make_overflow(path)


def make_empty_page(path: Path) -> Path:
    doc = pymupdf.open()
    doc.new_page()
    doc.save(str(path))
    return path


def make_corrupt(path: Path) -> Path:
    path.write_bytes(b"%PDF-1.7\n this is not really a pdf \n%%EOF")
    return path


def generate_all(outdir: Path) -> list[Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    work = outdir / "_work"
    work.mkdir(exist_ok=True)
    made = [
        make_basic(outdir / "synthetic_basic.pdf"),
        make_with_extras(outdir / "synthetic_with_extras.pdf", work),
        make_scanned(outdir / "synthetic_scanned.pdf"),
        make_text_plus_image(outdir / "synthetic_text_plus_image.pdf"),
        make_ocg(outdir / "synthetic_hidden_layer.pdf"),
        make_rotated(outdir / "synthetic_rotated_page.pdf"),
        make_encrypted(outdir / "synthetic_encrypted_pw-Test123.pdf", "Test123"),
        make_crossline(outdir / "synthetic_crossline.pdf"),
        make_two_column_split(outdir / "synthetic_split_columns.pdf"),
        make_case_variant(outdir / "synthetic_case_variant.pdf"),
        make_embedded_in_word(outdir / "synthetic_embedded_word.pdf"),
        make_hidden_text(outdir / "synthetic_hidden_text.pdf"),
        make_actualtext(outdir / "synthetic_actualtext.pdf"),
        make_sideways_text(outdir / "synthetic_sideways.pdf"),
    ]
    for f in work.glob("*"):
        f.unlink()
    work.rmdir()
    for f in outdir.glob("*_plain.pdf"):
        f.unlink()
    return [m for m in made if m.exists()]


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "fixtures")
    for p in generate_all(target):
        print(p)
