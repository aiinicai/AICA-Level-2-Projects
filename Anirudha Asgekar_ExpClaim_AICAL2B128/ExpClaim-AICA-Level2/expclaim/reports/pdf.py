"""PDF reports: claim pack (summary, schedule, annexure, exceptions), client-wise and personal reports.

Built-in PDF fonts lack the Rupee glyph, so PDFs print 'Rs.'.
"""
import io
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..util import amount_in_words, inr

SS = getSampleStyleSheet()
SMALL = ParagraphStyle("small", parent=SS["Normal"], fontSize=7.5, leading=9)
NORMAL = ParagraphStyle("norm", parent=SS["Normal"], fontSize=9.5, leading=12)
GRID = TableStyle([
    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
    ("FONTSIZE", (0, 0), (-1, -1), 8),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
])
ITC_FILL = colors.HexColor("#d9f2d9")
BLOCK_FILL = colors.HexColor("#fde2e1")


def rs(p) -> str:
    return "Rs. " + inr(p, symbol=False)


def _p(text, style=SMALL):
    return Paragraph(str(text).replace("&", "&amp;").replace("<", "&lt;"), style)


def _doc(buf, title, land=False):
    return SimpleDocTemplate(buf, pagesize=landscape(A4) if land else A4, title=title,
                             leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm)


def _footer(text):
    def draw(c, doc):
        c.setFont("Helvetica", 7)
        c.drawString(12 * mm, 6 * mm, text)
        c.drawRightString(doc.pagesize[0] - 12 * mm, 6 * mm, f"Page {doc.page}")
    return draw


def _render(story, title, footer, land=False) -> bytes:
    buf = io.BytesIO()
    _doc(buf, title, land).build(story, onFirstPage=_footer(footer), onLaterPages=_footer(footer))
    return buf.getvalue()


# ---------- claim pack parts ----------
def summary_pdf(d) -> bytes:
    c, firm = d["claim"], d["firm"]
    title = "ADDENDUM REIMBURSEMENT CLAIM" if d["parent"] else "REIMBURSEMENT CLAIM"
    story = [Paragraph(f"{firm['name'] or 'Firm name not set'}", SS["Title"]),
             Paragraph(f"GSTIN: {firm['gstin'] or '-'}", NORMAL),
             Spacer(1, 4 * mm), Paragraph(f"<b>{title} - SUMMARY</b>", SS["Heading2"])]
    y, m = c["ym"].split("-")
    period = datetime(int(y), int(m), 1).strftime("%B %Y")
    info = [["Claim No.", c["claim_no"], "Claim date", c["created_at"][:10]],
            ["Claimant", d["claimant"] or "-", "Designation", d["designation"] or "-"],
            ["Period", f"{period} (by transaction date)", "Approver", firm["approver"] or "-"]]
    if d["parent"]:
        info.append(["Addendum to", d["parent"]["claim_no"], "Original dated", d["parent"]["created_at"][:10]])
    t = Table(info, colWidths=[30 * mm, 60 * mm, 30 * mm, 66 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                           ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold")]))
    story += [t, Spacer(1, 5 * mm)]
    rows = [["Category", "Firm cost", "Client-rechargeable", "Total"]]
    for name, v in sorted(d["categories"].items()):
        rows.append([name, rs(v["firm"]), rs(v["client"]), rs(v["firm"] + v["client"])])
    rows += [["Total", rs(c["firm_cost"]), rs(c["client_recharge"]), rs(c["total"])],
             ["Less: advance received", "", "", rs(c["advance"])],
             ["Net amount claimed", "", "", rs(c["net"])]]
    t = Table(rows, colWidths=[76 * mm, 36 * mm, 38 * mm, 36 * mm])
    st = TableStyle(GRID.getCommands() + [("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                                          ("FONTNAME", (0, -3), (-1, -1), "Helvetica-Bold")])
    t.setStyle(st)
    story += [t, Spacer(1, 2 * mm), _p(f"Net amount in words: {amount_in_words(c['net'])}", NORMAL),
              Spacer(1, 2 * mm),
              _p(f"Lines: {len(d['lines'])}.  Exceptions: {len(d['exceptions'])} (see Part 4).  "
                 f"GST on lines highlighted as potential ITC: {rs(d['itc_total'])}.", NORMAL)]
    if d["payout"]:
        p = d["payout"]
        story += [Spacer(1, 3 * mm), _p(f"Please credit: {p['holder']}, {p['bank']} {p['branch'] or ''}, "
                                        f"A/c No. {p['account_no']}, IFSC {p['ifsc'] or '-'}", NORMAL)]
    story += [Spacer(1, 8 * mm), Paragraph("<b>Declaration</b>", NORMAL),
              _p("I declare that the expenses listed in the attached schedule were incurred by me wholly and "
                 "exclusively for the business of the firm (or on behalf of the clients named), that they have "
                 "not been claimed earlier in this or any other claim, and that the supporting documents "
                 "annexed are true copies.", NORMAL),
              Spacer(1, 16 * mm),
              Table([["Signature of claimant", "", "Approved by"], [d["claimant"] or "", "", firm["approver"] or ""],
                     ["Date:", "", "Date:"]], colWidths=[70 * mm, 46 * mm, 70 * mm],
                    style=[("LINEABOVE", (0, 0), (0, 0), 0.6, colors.black),
                           ("LINEABOVE", (2, 0), (2, 0), 0.6, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 8.5)])]
    return _render(story, f"{c['claim_no']} summary", f"{c['claim_no']} - Part 1 Summary")


SCHED_HEAD = ["S.No.", "Date", "Payee", "Category", "Client", "Purpose", "Amount", "GST", "Mode", "Source",
              "Receipt ref", "ITC"]


def schedule_table(lines, extra_head=None, extra=None):
    rows = [SCHED_HEAD + (extra_head or [])]
    style = GRID.getCommands() + [("ALIGN", (6, 1), (7, -1), "RIGHT")]
    for i, ln in enumerate(lines, 1):
        rows.append([ln["serial"], ln["date"], _p(ln["payee"]), _p(ln["category"]), _p(ln["client"]),
                     _p(ln["purpose"]), inr(ln["amount"], False), inr(ln["gst"], False), ln["mode"],
                     _p(ln["source"]), _p(ln["receipt_ref"]), ln["itc"] if ln["itc"] != "NA" else ""]
                    + (extra(ln) if extra else []))
        if ln["itc"] == "ITC":
            style.append(("BACKGROUND", (0, i), (-1, i), ITC_FILL))
        elif ln["itc"] == "BLOCKED":
            style.append(("BACKGROUND", (11, i), (11, i), BLOCK_FILL))
    total = sum(ln["amount"] for ln in lines)
    rows.append(["", "", "Total", "", "", "", inr(total, False), inr(sum(ln["gst"] for ln in lines), False),
                 "", "", "", ""] + ([""] * len(extra_head or [])))
    style.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
    widths = [10, 17, 32, 27, 25, 38, 19, 15, 14, 29, 23, 18]
    widths = [w * mm for w in widths] + [22 * mm] * len(extra_head or [])
    scale = (277 * mm) / sum(widths)
    t = Table(rows, colWidths=[w * scale for w in widths], repeatRows=1)
    t.setStyle(TableStyle(style))
    return t


def schedule_pdf(d) -> bytes:
    c = d["claim"]
    story = [Paragraph(f"<b>{c['claim_no']} - Detailed schedule</b>", SS["Heading2"]),
             _p("ITC: green row = potential input tax credit (invoice in firm's GSTIN, category not blocked); "
                "BLOCKED = s.17(5) CGST Act; NOGST = outside GST or exempt (fuel, toll, statutory fees).", NORMAL),
             Spacer(1, 3 * mm), schedule_table(d["lines"])]
    return _render(story, f"{c['claim_no']} schedule", f"{c['claim_no']} - Part 2 Schedule", land=True)


def exceptions_pdf(d) -> bytes:
    c = d["claim"]
    rows = [["S.No.", "Exception", "Detail"]] + [[e["serial"], e["type"], _p(e["detail"])] for e in d["exceptions"]]
    if len(rows) == 1:
        rows.append(["", "None", ""])
    t = Table(rows, colWidths=[16 * mm, 50 * mm, 120 * mm], repeatRows=1)
    t.setStyle(GRID)
    story = [Paragraph(f"<b>{c['claim_no']} - Exceptions list</b>", SS["Heading2"]), t]
    return _render(story, f"{c['claim_no']} exceptions", f"{c['claim_no']} - Part 4 Exceptions")


# ---------- annexure ----------
def _image_page(path: Path) -> bytes:
    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=A4)
    img = ImageReader(str(path))
    iw, ih = img.getSize()
    W, H = A4
    scale = min((W - 30 * mm) / iw, (H - 40 * mm) / ih, 1.0 if iw > 600 else 2.0)
    w, h = iw * scale, ih * scale
    cv.drawImage(img, (W - w) / 2, (H - h) / 2 - 5 * mm, w, h, preserveAspectRatio=True)
    cv.save()
    return buf.getvalue()


def _placeholder_page(ln) -> bytes:
    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    cv.setFont("Helvetica-Bold", 13)
    cv.drawString(25 * mm, H - 45 * mm, "No receipt or screenshot on file")
    cv.setFont("Helvetica", 10)
    y = H - 58 * mm
    for label, val in (("Support relied on", ln["support"]), ("Date", ln["date"]), ("Payee", ln["payee"]),
                       ("Amount", rs(ln["amount"])), ("Source", ln["source"]), ("Reference", ln["reference"] or "-"),
                       ("Statement narration", ln["narration"][:95])):
        cv.drawString(25 * mm, y, f"{label}: {val}")
        y -= 7 * mm
    cv.save()
    return buf.getvalue()


def _stamp(text: str, w: float, h: float) -> PdfReader:
    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=(w, h))
    cv.setFillColor(colors.white)
    cv.setStrokeColor(colors.HexColor("#b00020"))
    tw = cv.stringWidth(text, "Helvetica-Bold", 10) + 8
    cv.rect(w - tw - 8, h - 22, tw, 15, fill=1)
    cv.setFillColor(colors.HexColor("#b00020"))
    cv.setFont("Helvetica-Bold", 10)
    cv.drawString(w - tw - 4, h - 18, text)
    cv.save()
    return PdfReader(io.BytesIO(buf.getvalue()))


def _support_pages(ln, files_dir: Path):
    """Yield PdfReader objects for each support document of a line, in order."""
    if not ln["attachments"]:
        yield PdfReader(io.BytesIO(_placeholder_page(ln)))
        return
    for a in ln["attachments"]:
        path = files_dir / a["stored_path"]
        try:
            if (a["mime"] or "").endswith("pdf"):
                r = PdfReader(str(path))
                if r.is_encrypted and not r.decrypt(""):
                    raise ValueError("encrypted")
                yield r
            else:
                yield PdfReader(io.BytesIO(_image_page(path)))
        except Exception:
            yield PdfReader(io.BytesIO(_placeholder_page({**ln, "support": f"File {a['original_name']} could not be rendered; original kept in data folder"})))


def build_pack(d, files_dir: Path, out_path: Path) -> Path:
    """Merge the four parts into one bookmarked PDF; annexure pages stamped with serial and claim no."""
    c = d["claim"]
    w = PdfWriter()

    def add(pdf_bytes_or_reader):
        r = pdf_bytes_or_reader if isinstance(pdf_bytes_or_reader, PdfReader) else PdfReader(io.BytesIO(pdf_bytes_or_reader))
        first = len(w.pages)
        for p in r.pages:
            w.add_page(p)
        return first

    def add_outline(title, page, parent=None):
        return w.add_outline_item(title=title, page_number=page, parent=parent)

    add_outline("1. Summary", add(summary_pdf(d)))
    add_outline("2. Detailed schedule", add(schedule_pdf(d)))
    annex = None
    for ln in d["lines"]:
        first = None
        for r in _support_pages(ln, files_dir):
            for page in r.pages:
                pw, ph = float(page.mediabox.width), float(page.mediabox.height)
                idx = len(w.pages)
                w.add_page(page)
                w.pages[idx].merge_page(_stamp(f"S.No. {ln['serial']} | {c['claim_no']}", pw, ph).pages[0])
                first = idx if first is None else first
        if annex is None:
            annex = add_outline("3. Supporting annexure", first)
        add_outline(f"S.No. {ln['serial']} - {ln['payee'][:40]} - {rs(ln['amount'])}", first, parent=annex)
    add_outline("4. Exceptions list", add(exceptions_pdf(d)))
    w.add_metadata({"/Title": f"{c['claim_no']} reimbursement claim pack"})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        w.write(f)
    return out_path


# ---------- other reports ----------
def client_report_pdf(client, date_from, date_to, lines, firm, files_dir: Path, out_path: Path) -> Path:
    story = [Paragraph(f"<b>Client-wise recoverable expenses</b>", SS["Heading2"]),
             _p(f"Client: {client['name']}  GSTIN: {client['gstin'] or '-'}  Location: {client['location'] or '-'}", NORMAL),
             _p(f"Period: {date_from} to {date_to}.  Firm: {firm['name'] or '-'}", NORMAL),
             _p("Rule 33 column: 'yes' = recovery as pure agent (excluded from value of supply when all Rule 33 "
                "conditions are met); 'no' = include in taxable value; blank = decision pending.", NORMAL),
             Spacer(1, 3 * mm),
             schedule_table(lines, ["Claim / Rule 33"], lambda ln: [_p(f"{ln['claim_no']} / {ln['pure_agent'] or 'pending'}")])]
    title = f"Client report {client['name']}"
    w = PdfWriter()
    main = PdfReader(io.BytesIO(_render(story, title, f"{title} {date_from} to {date_to}", land=True)))
    for p in main.pages:
        w.add_page(p)
    w.add_outline_item(title="Schedule", page_number=0)
    annex = None
    for ln in lines:
        first = None
        for r in _support_pages(ln, files_dir):
            for page in r.pages:
                idx = len(w.pages)
                w.add_page(page)
                w.pages[idx].merge_page(_stamp(f"S.No. {ln['serial']} | {client['name'][:30]}",
                                               float(page.mediabox.width), float(page.mediabox.height)).pages[0])
                first = idx if first is None else first
        if annex is None:
            annex = w.add_outline_item(title="Supporting documents", page_number=first)
        w.add_outline_item(title=f"S.No. {ln['serial']} - {ln['payee'][:40]}", page_number=first, parent=annex)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        w.write(f)
    return out_path


def personal_report_pdf(y, m, lines, files_dir: Path, out_path: Path) -> Path:
    cats = {}
    for ln in lines:
        cats[ln["category"] or "Uncategorised"] = cats.get(ln["category"] or "Uncategorised", 0) + ln["amount"]
    rows = [["Category", "Amount"]] + [[k, rs(v)] for k, v in sorted(cats.items())] + [["Total", rs(sum(cats.values()))]]
    t = Table(rows, colWidths=[90 * mm, 40 * mm])
    t.setStyle(TableStyle(GRID.getCommands() + [("ALIGN", (1, 0), (1, -1), "RIGHT"),
                                                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
    story = [Paragraph(f"<b>Personal expenses - {y}-{m:02d}</b>", SS["Heading2"]), t, Spacer(1, 5 * mm),
             schedule_table(lines)]
    w = PdfWriter()
    for p in PdfReader(io.BytesIO(_render(story, "Personal expenses", f"Personal expenses {y}-{m:02d}", land=True))).pages:
        w.add_page(p)
    for ln in lines:
        if ln["attachments"]:
            for r in _support_pages(ln, files_dir):
                for page in r.pages:
                    idx = len(w.pages)
                    w.add_page(page)
                    w.pages[idx].merge_page(_stamp(f"S.No. {ln['serial']}", float(page.mediabox.width),
                                                   float(page.mediabox.height)).pages[0])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        w.write(f)
    return out_path


def _subtotal_table(head, totals: dict):
    rows = [[head, "Lines", "Amount", "GST"]]
    for k in sorted(totals):
        n, a, gst = totals[k]
        rows.append([_p(k, NORMAL), n, rs(a), rs(gst)])
    rows.append(["Total", sum(v[0] for v in totals.values()), rs(sum(v[1] for v in totals.values())),
                 rs(sum(v[2] for v in totals.values()))])
    t = Table(rows, colWidths=[90 * mm, 18 * mm, 40 * mm, 32 * mm])
    t.setStyle(TableStyle(GRID.getCommands() + [("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                                                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
    return t


def _group(lines, key):
    out = {}
    for ln in lines:
        k = ln[key] or "Uncategorised"
        n, a, g = out.get(k, (0, 0, 0))
        out[k] = (n + 1, a + ln["amount"], g + ln["gst"])
    return out


HEAD_SMALL = ParagraphStyle("headsmall", parent=SMALL, fontName="Helvetica-Bold", fontSize=8, leading=9.5)


def firm_report_pdf(firm, date_from, date_to, sections: dict, files_dir: Path, out_path: Path) -> Path:
    """Firm expenses: summary, A. Recoverable from Client (by client), B. Firm Admin Expenses (by category),
    then the supporting documents (UPI screenshots, invoices) of every line, stamped with its serial and bookmarked."""
    rec, adm = sections["recoverable"], sections["admin"]
    itc = lambda ls: sum(ln["gst"] for ln in ls if ln["itc"] == "ITC")
    summ = [["Section", "Lines", "Amount", "GST", "GST highlighted as potential ITC"],
            ["A. Recoverable from Client", len(rec), rs(sum(l["amount"] for l in rec)), rs(sum(l["gst"] for l in rec)), rs(itc(rec))],
            ["B. Firm Admin Expenses", len(adm), rs(sum(l["amount"] for l in adm)), rs(sum(l["gst"] for l in adm)), rs(itc(adm))],
            ["Total Firm expenses", len(rec) + len(adm), rs(sum(l["amount"] for l in rec + adm)),
             rs(sum(l["gst"] for l in rec + adm)), rs(itc(rec + adm))]]
    t = Table(summ, colWidths=[70 * mm, 18 * mm, 40 * mm, 32 * mm, 55 * mm])
    t.setStyle(TableStyle(GRID.getCommands() + [("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                                                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
    claim_col = lambda ln: [_p(ln["claim_no"])]
    story = [Paragraph("<b>Firm expenses report</b>", SS["Heading2"]),
             _p(f"Firm: {firm['name'] if firm else '-'}  GSTIN: {(firm['gstin'] if firm else '') or '-'}", NORMAL),
             _p(f"Period: {date_from} to {date_to}. Reviewed Firm expense lines, whether claimed or not.", NORMAL),
             Spacer(1, 3 * mm), t, Spacer(1, 2 * mm),
             _p("ITC highlight is indicative only: verify against GSTR-2B and the conditions of section 16 of the "
                "CGST Act. Items blocked by section 17(5) are never highlighted.", NORMAL),
             Spacer(1, 5 * mm), Paragraph("<b>A. Recoverable from Client</b>", SS["Heading3"])]
    if rec:
        story += [_subtotal_table("Client", _group(rec, "client")), Spacer(1, 3 * mm),
                  _p("Rule 33 column: 'yes' = recovery as pure agent (excluded from value of supply when all "
                     "Rule 33 conditions are met); 'no' = include in taxable value; blank = decision pending.", NORMAL),
                  Spacer(1, 2 * mm),
                  schedule_table(rec, [_p("Claim / Rule 33", HEAD_SMALL)], lambda ln: [_p(f"{ln['claim_no']} / {ln['pure_agent'] or 'pending'}")])]
    else:
        story.append(_p("No lines in this section for the period.", NORMAL))
    story += [Spacer(1, 6 * mm), Paragraph("<b>B. Firm Admin Expenses</b>", SS["Heading3"])]
    if adm:
        story += [_subtotal_table("Category", _group(adm, "category")), Spacer(1, 3 * mm),
                  schedule_table(adm, ["Claim"], claim_col)]
    else:
        story.append(_p("No lines in this section for the period.", NORMAL))
    story += [Spacer(1, 4 * mm), _p("Supporting documents follow, stamped with the serial of each line "
                                    "(A = Recoverable from Client, B = Firm Admin Expenses).", NORMAL)]
    w = PdfWriter()
    for page in PdfReader(io.BytesIO(_render(story, "Firm expenses report",
                                             f"Firm expenses report {date_from} to {date_to}", land=True))).pages:
        w.add_page(page)
    w.add_outline_item(title="Summary and schedules", page_number=0)
    for name, lines in (("A. Recoverable from Client", rec), ("B. Firm Admin Expenses", adm)):
        parent = None
        for ln in lines:
            first = None
            for r in _support_pages(ln, files_dir):
                for page in r.pages:
                    idx = len(w.pages)
                    w.add_page(page)
                    w.pages[idx].merge_page(_stamp(f"{ln['serial']} | {name[3:]}", float(page.mediabox.width),
                                                   float(page.mediabox.height)).pages[0])
                    first = idx if first is None else first
            if parent is None:
                parent = w.add_outline_item(title=f"{name} - supporting documents", page_number=first)
            w.add_outline_item(title=f"{ln['serial']} - {ln['payee'][:40]}", page_number=first, parent=parent)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        w.write(f)
    return out_path
