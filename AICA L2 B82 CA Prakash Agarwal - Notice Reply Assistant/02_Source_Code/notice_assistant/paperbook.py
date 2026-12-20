"""Builds the Paper Book: cover page, index, reply and annexures as one PDF with page numbers.

Layout follows the usual practice for submissions before tax authorities:
  page 1          cover (not numbered on the page)
  next page(s)    index - S. No., particulars, page numbers
  then            the final reply
  then            for each annexure: a divider page ("ANNEXURE A-1" + description)
                  followed by the uploaded document (PDF or image)
Every page after the cover carries "Page n" at the foot, and the index refers to
those same numbers.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

W, H = A4
SERIF, SERIF_B, SERIF_I = "Times-Roman", "Times-Bold", "Times-Italic"
IMAGE_TYPES = (".jpg", ".jpeg", ".png")


@dataclass
class CoverDetails:
    authority: str = "[DESIGNATION AND OFFICE OF THE OFFICER]"
    taxpayer: str = "[TAXPAYER NAME]"
    registration: str = "[GSTIN / PAN]"
    notice_title: str = "[NATURE OF NOTICE]"
    reference: str = "[REFERENCE NO.]"
    din: str = ""
    notice_date: str = "[DATE OF NOTICE]"
    period: str = ""
    filed_by: str = "[NAME OF AUTHORISED REPRESENTATIVE]"
    firm: str = ""
    filing_date: str = "[DATE]"
    place: str = "[PLACE]"


@dataclass
class Annexure:
    number: str            # e.g. A-1
    title: str             # description shown in the index
    file_name: str = ""
    data: bytes = b""
    pages: int = 0


@dataclass
class PaperBookResult:
    pdf: bytes
    index_rows: list[tuple[str, str, str]] = field(default_factory=list)
    total_pages: int = 0
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- styles


def _styles():
    base = ParagraphStyle("base", fontName=SERIF, fontSize=12, leading=17, alignment=TA_JUSTIFY, spaceAfter=6)
    return {
        "body": base,
        "left": ParagraphStyle("left", parent=base, alignment=0),
        "h2": ParagraphStyle("h2", parent=base, fontName=SERIF_B, fontSize=13, leading=18, spaceBefore=10, spaceAfter=6, alignment=0, keepWithNext=1),
        "h3": ParagraphStyle("h3", parent=base, fontName=SERIF_B, fontSize=12, leading=17, spaceBefore=8, spaceAfter=4, alignment=0, keepWithNext=1),
        "num": ParagraphStyle("num", parent=base, leftIndent=18, firstLineIndent=-18),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=18, firstLineIndent=-10),
        "center": ParagraphStyle("center", parent=base, alignment=TA_CENTER),
        "cell": ParagraphStyle("cell", parent=base, fontSize=11, leading=14, alignment=0, spaceAfter=0),
        "cellb": ParagraphStyle("cellb", parent=base, fontName=SERIF_B, fontSize=11, leading=14, alignment=0, spaceAfter=0),
    }


def clean_text(s: str) -> str:
    return s.replace("₹", "Rs.").replace("\u00a0", " ")


def _inline(s: str) -> str:
    """Markdown inline -> reportlab mini-HTML: **bold**, *italic*, placeholders in red."""
    s = clean_text(s)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<i>\1</i>", s)
    s = re.sub(r"(\[[A-Z][A-Z0-9 ,./'&;()\-]{2,}\])", r'<font color="#B00020"><b>\1</b></font>', s)
    return s


def markdown_flowables(md: str) -> list:
    st = _styles()
    out: list = []
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            out.append(Spacer(1, 4))
        elif line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                if not re.match(r"^\|?\s*:?-{2,}", lines[i].strip()):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            ncol = max(len(r) for r in rows)
            data = [[Paragraph(_inline(c), st["cellb" if r == 0 else "cell"]) for c in row + [""] * (ncol - len(row))]
                    for r, row in enumerate(rows)]
            t = Table(data, colWidths=[(W - 50 * mm) / ncol] * ncol, repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8E8")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            out += [t, Spacer(1, 6)]
            continue
        elif line.startswith("### "):
            out.append(Paragraph(_inline(line[4:]), st["h3"]))
        elif line.startswith("## ") or line.startswith("# "):
            out.append(Paragraph(_inline(line.lstrip("#").strip()), st["h2"]))
        elif re.match(r"^\s*[-*] ", line):
            out.append(Paragraph("•&nbsp;&nbsp;" + _inline(re.sub(r"^\s*[-*] ", "", line)), st["bullet"]))
        elif re.match(r"^\s*\d+[.)] ", line):
            out.append(Paragraph(_inline(line.strip()), st["num"]))
        else:
            out.append(Paragraph(_inline(line), st["body"] if len(line) > 160 else st["left"]))
        i += 1
    return out


def _render(flowables, top=25 * mm) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=25 * mm, rightMargin=25 * mm,
                            topMargin=top, bottomMargin=22 * mm)
    doc.build(flowables)
    return buf.getvalue()


# ---------------------------------------------------------------- the parts


def cover_pdf(d: CoverDetails) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setLineWidth(1.2)
    c.rect(18 * mm, 18 * mm, W - 36 * mm, H - 36 * mm)
    c.setLineWidth(0.4)
    c.rect(20 * mm, 20 * mm, W - 40 * mm, H - 40 * mm)
    st = _styles()
    big = ParagraphStyle("big", parent=st["center"], fontName=SERIF_B, fontSize=16, leading=22)
    title = ParagraphStyle("title", parent=st["center"], fontName=SERIF_B, fontSize=26, leading=32)
    items = [
        Paragraph("BEFORE", st["center"]),
        Paragraph(_inline(d.authority.upper()), big),
        Spacer(1, 18 * mm),
        Paragraph("IN THE MATTER OF", st["center"]),
        Paragraph(_inline(d.taxpayer), big),
        Paragraph(_inline(d.registration), st["center"]),
        Spacer(1, 14 * mm),
        Paragraph(_inline(f"Reply to {d.notice_title}"), big),
        Paragraph(_inline(f"Reference No. {d.reference}" + (f" | DIN {d.din}" if d.din else "")), st["center"]),
        Paragraph(_inline(f"dated {d.notice_date}" + (f" | Period {d.period}" if d.period else "")), st["center"]),
        Spacer(1, 22 * mm),
        Paragraph("PAPER BOOK", title),
        Spacer(1, 26 * mm),
        Paragraph("Submitted by", st["center"]),
        Paragraph(_inline(d.filed_by), big),
        Paragraph(_inline(d.firm), st["center"]) if d.firm else Spacer(1, 1),
        Spacer(1, 10 * mm),
        Paragraph(_inline(f"Date: {d.filing_date}    |    Place: {d.place}"), st["center"]),
    ]
    frame_w = W - 60 * mm
    y = H - 50 * mm
    for f in items:
        _, h = f.wrap(frame_w, H)
        f.drawOn(c, 30 * mm, y - h)
        y -= h + 3
    c.showPage()
    c.save()
    return buf.getvalue()


def index_pdf(rows: list[tuple[str, str, str]], taxpayer: str) -> bytes:
    st = _styles()
    data = [[Paragraph("S. No.", st["cellb"]), Paragraph("Particulars", st["cellb"]), Paragraph("Page No(s).", st["cellb"])]]
    for sno, part, pages in rows:
        data.append([Paragraph(sno, st["cell"]), Paragraph(_inline(part), st["cell"]), Paragraph(pages, st["cell"])])
    t = Table(data, colWidths=[18 * mm, W - 50 * mm - 50 * mm, 32 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.6, colors.black),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8E8")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    head = ParagraphStyle("ih", parent=st["center"], fontName=SERIF_B, fontSize=16, leading=22, spaceAfter=4)
    return _render([Paragraph("INDEX", head), Paragraph(_inline(taxpayer), st["center"]), Spacer(1, 8 * mm), t])


def divider_pdf(number: str, title: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont(SERIF_B, 30)
    c.drawCentredString(W / 2, H / 2 + 20 * mm, f"ANNEXURE {number}")
    st = _styles()
    p = Paragraph(_inline(title), ParagraphStyle("d", parent=st["center"], fontSize=15, leading=21))
    _, h = p.wrap(W - 60 * mm, H)
    p.drawOn(c, 30 * mm, H / 2 - h)
    c.showPage()
    c.save()
    return buf.getvalue()


def image_pdf(data: bytes) -> bytes:
    from reportlab.lib.utils import ImageReader

    img = ImageReader(io.BytesIO(data))
    iw, ih = img.getSize()
    maxw, maxh = W - 30 * mm, H - 40 * mm
    scale = min(maxw / iw, maxh / ih)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawImage(img, (W - iw * scale) / 2, (H - ih * scale) / 2, iw * scale, ih * scale)
    c.showPage()
    c.save()
    return buf.getvalue()


def annexure_reader(a: Annexure) -> PdfReader:
    name = a.file_name.lower()
    data = image_pdf(a.data) if name.endswith(IMAGE_TYPES) else a.data
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        if not reader.decrypt(""):
            raise ValueError(f"Annexure {a.number}: the PDF is password-protected. Remove the password and upload again.")
    return reader


def reply_pdf(md: str) -> bytes:
    return _render(markdown_flowables(md))


def _count(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)


def _stamp(writer: PdfWriter, footer_left: str) -> None:
    for n, page in enumerate(writer.pages, start=1):
        if n == 1:
            continue  # cover
        pw, ph = float(page.mediabox.width), float(page.mediabox.height)
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(pw, ph))
        c.setFillColor(colors.white)
        c.rect(pw / 2 - 22 * mm, 6 * mm, 44 * mm, 7 * mm, stroke=0, fill=1)
        c.setFillColor(colors.black)
        c.setFont(SERIF, 10)
        c.drawCentredString(pw / 2, 8.5 * mm, f"Page {n}")
        c.setFont(SERIF_I, 8)
        c.drawString(12 * mm, 8.5 * mm, footer_left[:70])
        c.save()
        page.merge_page(PdfReader(io.BytesIO(buf.getvalue())).pages[0])


# ---------------------------------------------------------------- assembly


def build_paper_book(details: CoverDetails, reply_md: str, annexures: list[Annexure]) -> PaperBookResult:
    warnings = []
    if re.search(r"\[[A-Z][A-Z0-9 ,./'&()\-]{2,}\]", reply_md):
        warnings.append("The reply still has [PLACEHOLDERS]. They are printed in red.")
    cover = cover_pdf(details)
    reply = reply_pdf(reply_md)
    parts = []  # (label, readers in order)
    for a in annexures:
        if not a.data:
            warnings.append(f"Annexure {a.number} has no file uploaded; only its divider page is included.")
            parts.append((a, [PdfReader(io.BytesIO(divider_pdf(a.number, a.title)))]))
            continue
        doc = annexure_reader(a)
        a.pages = len(doc.pages)
        parts.append((a, [PdfReader(io.BytesIO(divider_pdf(a.number, a.title))), doc]))

    def make_rows(index_pages: int) -> list[tuple[str, str, str]]:
        rows, page = [], 1 + index_pages + 1
        n_reply = _count(reply)
        rows.append(("1.", f"Reply to {details.notice_title}", _span(page, n_reply)))
        page += n_reply
        for k, (a, readers) in enumerate(parts, start=2):
            n = sum(len(r.pages) for r in readers)
            rows.append((f"{k}.", f"Annexure {a.number}: {a.title}", _span(page, n)))
            page += n
        return rows

    rows = make_rows(1)
    idx = index_pdf(rows, details.taxpayer)
    k = _count(idx)
    if k != 1:
        rows = make_rows(k)
        idx = index_pdf(rows, details.taxpayer)

    writer = PdfWriter()
    for blob in (cover, idx, reply):
        writer.append(PdfReader(io.BytesIO(blob)))
    for _, readers in parts:
        for r in readers:
            writer.append(r)
    _stamp(writer, f"Paper Book - {details.taxpayer}")
    writer.add_metadata({"/Title": f"Paper Book - {details.taxpayer}", "/Producer": "Notice Reply Assistant"})
    out = io.BytesIO()
    writer.write(out)
    return PaperBookResult(out.getvalue(), rows, len(writer.pages), warnings)


def _span(start: int, n: int) -> str:
    return str(start) if n <= 1 else f"{start} - {start + n - 1}"


def annexures_from_draft(md: str) -> list[tuple[str, str]]:
    """Reads the 'Documents enclosed' list of a draft into (number, title) pairs."""
    m = re.search(r"#+\s*(?:Documents? enclosed|Enclosures|List of (?:documents|annexures))\s*\n(.*?)(?:\n#+\s|\Z)", md, re.S | re.I)
    if not m:
        return []
    out = []
    for line in m.group(1).splitlines():
        item = re.match(r"^\s*(?:\d+[.)]|[-*])\s+(.*\S)", line)
        if item:
            title = re.sub(r"^Annexure\s+[A-Z]?-?\d+\s*[:\-–]\s*", "", item.group(1), flags=re.I)
            out.append((f"A-{len(out) + 1}", title.replace("**", "")))
    return out
