"""
Exports a CheckResult as PDF, Word, Excel or JSON.

The report never contains the pseudonymisation table; the AI log section shows
only what was sent (masked) and the status of each call.
"""
from __future__ import annotations

import io
import json
from datetime import datetime

from .findings import CheckResult
from .normalise import fmt_date, fmt_inr

APP = "ROC Form Pre-filing Checker"
SEV_RGB = {"Error": (253, 226, 225), "Warning": (255, 244, 214), "Info": (231, 240, 251),
           "Pass": (230, 244, 234), "Not checked": (241, 241, 241)}
DISCLAIMER = ("This report is an aid to review. It does not replace professional judgement. "
              "Fee figures are estimates based on the MCA instruction kit; the MCA portal computes the final fee.")


def _meta(r: CheckResult, prepared_by: str) -> list[tuple[str, str]]:
    m = [("Form", r.form), ("Company", r.company), ("CIN", r.cin), ("SRN", r.srn or "-"),
         ("Checked on", datetime.now().strftime("%d/%m/%Y %H:%M")), ("Prepared by", prepared_by or "-")]
    c = r.counts()
    m.append(("Summary", f"{c['Error']} error(s), {c['Warning']} warning(s), {c['Info']} info, "
                         f"{c['Pass']} passed, {c['Not checked']} not checked"))
    if r.ai_log:
        last = r.ai_log[-1]
        status = "masked text only" if last.get("status") == "OK" else f"attempted, {last.get('status', '')[:80]}"
        m.append(("AI used", f"{last['provider']} - {status}"))
    else:
        m.append(("AI used", "No (rule-based checks only)"))
    return m


def _fee_rows(r: CheckResult) -> list[tuple[str, str]]:
    f = r.fee
    if not f or not f.due_date:
        return []
    rows = [("Event date", fmt_date(f.event_date)), ("Due date", fmt_date(f.due_date)),
            ("Filing / check date", fmt_date(f.filing_date)), ("Delay", f"{f.delay_days} day(s)"),
            ("Normal fee", fmt_inr(f.normal_fee)), ("Additional fee", fmt_inr(f.additional_fee))]
    if f.ad_valorem_fee:
        rows.append(("Ad valorem fee", fmt_inr(f.ad_valorem_fee)))
    rows.append(("Estimated total", fmt_inr(f.total)))
    return rows


def _rows(r: CheckResult):
    return [[f.severity, f.check, f.form_value, f.doc_value, f.method, f.reference,
             f.remark, f.reviewer_status, f.reviewer_note] for f in r.sorted()]


HEAD = ["Severity", "Check", "Form says", "Document / rule says", "Method", "Reference", "Remark",
        "Reviewer", "Reviewer note"]


# ----------------------------------------------------------------------- Excel
def to_excel(r: CheckResult, prepared_by: str = "") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Findings"
    ws.append([f"{APP} - {r.form} - {r.company}"])
    ws["A1"].font = Font(bold=True, size=13)
    for k, v in _meta(r, prepared_by):
        ws.append([k, v])
    ws.append([])
    ws.append(HEAD)
    hr = ws.max_row
    for c in ws[hr]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3864")
    for row in _rows(r):
        ws.append(row)
        rgb = SEV_RGB.get(row[0], (255, 255, 255))
        for c in ws[ws.max_row]:
            c.fill = PatternFill("solid", fgColor="%02X%02X%02X" % rgb)
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for col, w in zip("ABCDEFGHI", [11, 38, 34, 38, 14, 18, 45, 12, 30]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = ws.cell(row=hr + 1, column=1)

    if _fee_rows(r):
        fs = wb.create_sheet("Fee estimate")
        for k, v in _fee_rows(r):
            fs.append([k, v])
        for n in r.fee.notes:
            fs.append(["Note", n])
        fs.append(["Basis", r.fee.source])
        fs.column_dimensions["A"].width = 22
        fs.column_dimensions["B"].width = 80

    fsh = wb.create_sheet("Form fields")
    fsh.append(["Field", "Value"])
    tables = []
    for k, v in r.fields.items():
        if k.startswith("_") or k == "attachments" or v in ("", None, [], {}):
            continue
        if isinstance(v, list) and v and isinstance(v[0], dict):
            tables.append((k, v))
            v = f"{len(v)} row(s) - see sheet '{k[:25]}'"
        elif isinstance(v, dict):
            v = ", ".join(f"{a}: {b}" for a, b in v.items() if b not in (None, ""))
        elif isinstance(v, list):
            v = ", ".join(map(str, v))
        fsh.append([k, str(v)])
    fsh.column_dimensions["A"].width = 28
    fsh.column_dimensions["B"].width = 100
    for k, data in tables:
        ts = wb.create_sheet(k[:25])
        cols = list(data[0].keys())
        ts.append(cols)
        for row in data:
            ts.append([row.get(c) for c in cols])

    if r.ai_log:
        al = wb.create_sheet("AI log")
        al.append(["Task", "Provider", "Status", "Masked text sent (first 30,000 chars)", "Response"])
        for e in r.ai_log:
            al.append([e.get("task"), e.get("provider"), e.get("status"),
                       (e.get("sent") or "")[:30000], (e.get("received") or "")[:30000]])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


# ------------------------------------------------------------------------ Word
def to_word(r: CheckResult, prepared_by: str = "") -> bytes:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(1.8))
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10)

    doc.add_heading(f"{r.form} pre-filing check - {r.company}", level=1)
    t = doc.add_table(rows=0, cols=2)
    t.style = "Light List"
    for k, v in _meta(r, prepared_by):
        row = t.add_row().cells
        row[0].text, row[1].text = k, v
    if _fee_rows(r):
        doc.add_heading("Estimated due date and fee", level=2)
        t = doc.add_table(rows=0, cols=2)
        t.style = "Light List"
        for k, v in _fee_rows(r):
            row = t.add_row().cells
            row[0].text, row[1].text = k, v
        for n in r.fee.notes:
            doc.add_paragraph(n, style="List Bullet")

    doc.add_heading("Findings", level=2)
    cols = ["Severity", "Check", "Form says", "Document / rule says", "Remark", "Reviewer note"]
    t = doc.add_table(rows=1, cols=len(cols))
    t.style = "Table Grid"
    for i, h in enumerate(cols):
        t.rows[0].cells[i].text = h
        t.rows[0].cells[i].paragraphs[0].runs[0].bold = True
    for f in r.sorted():
        cells = t.add_row().cells
        vals = [f.severity, f.check, f.form_value, f.doc_value,
                (f.remark + (f" [{f.reference}]" if f.reference else "")).strip(),
                " - ".join(x for x in [f.reviewer_status, f.reviewer_note] if x)]
        rgb = "%02X%02X%02X" % SEV_RGB.get(f.severity, (255, 255, 255))
        for c, v in zip(cells, vals):
            c.text = v or ""
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:fill"), rgb)
            c._tc.get_or_add_tcPr().append(shd)
    if r.documents:
        doc.add_heading("Documents read", level=2)
        for d in r.documents:
            ocr = f", {d['ocr_pages']} page(s) read by OCR" if d["ocr_pages"] else ""
            rev = f", manual review: page(s) {d['review_pages']}" if d["review_pages"] else ""
            doc.add_paragraph(f"{d['label']}: {d['name']} ({d['pages']} page(s){ocr}{rev})", style="List Bullet")
    if r.ai_log:
        doc.add_heading("AI transparency", level=2)
        doc.add_paragraph("Only pseudonymised text was sent. Identifiers were replaced by tokens "
                          "(COMPANY_1, LENDER_1, AMT_1 ...) and screened by a leak check before sending.")
        for e in r.ai_log:
            doc.add_paragraph(f"{e.get('task')}: {e.get('provider')} - {e.get('status')}", style="List Bullet")
    doc.add_paragraph()
    doc.add_paragraph(DISCLAIMER).runs[0].italic = True
    bio = io.BytesIO()
    doc.save(bio)
    return bio.getvalue()


# ------------------------------------------------------------------------- PDF
def to_pdf(r: CheckResult, prepared_by: str = "") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font, bold = _register_unicode_font(pdfmetrics)
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["Normal"], fontName=font, fontSize=8, leading=10)
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName=bold, fontSize=14)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName=bold, fontSize=11)
    small = ParagraphStyle("s", parent=body, fontSize=7, textColor=colors.grey)

    def P(x, st=body):
        return Paragraph(_esc(str(x or "")), st)

    bio = io.BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=f"{r.form} check - {r.company}")
    story = [P(f"{r.form} pre-filing check - {r.company}", h1)]
    meta = Table([[P(k), P(v)] for k, v in _meta(r, prepared_by)], colWidths=[35 * mm, 200 * mm], hAlign="LEFT")
    meta.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                              ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F8"))]))
    story += [meta, Spacer(1, 6)]
    if _fee_rows(r):
        story.append(P("Estimated due date and fee", h2))
        fee = Table([[P(k), P(v)] for k, v in _fee_rows(r)], colWidths=[35 * mm, 60 * mm], hAlign="LEFT")
        fee.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
        story.append(fee)
        for n in r.fee.notes:
            story.append(P("• " + n, small))
        story.append(Spacer(1, 6))
    story.append(P("Findings", h2))
    data = [[P(h, ParagraphStyle("hh", parent=body, fontName=bold, textColor=colors.white))
             for h in ["Severity", "Check", "Form says", "Document / rule says", "Method", "Remark", "Reviewer"]]]
    styles = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3864")),
              ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    for i, f in enumerate(r.sorted(), start=1):
        data.append([P(f.severity), P(f.check), P(f.form_value), P(f.doc_value), P(f.method),
                     P((f.remark + (f" [{f.reference}]" if f.reference else "")).strip()),
                     P(" - ".join(x for x in [f.reviewer_status, f.reviewer_note] if x))])
        styles.append(("BACKGROUND", (0, i), (-1, i), colors.Color(*[c / 255 for c in SEV_RGB.get(f.severity, (255, 255, 255))])))
    tbl = Table(data, colWidths=[21 * mm, 45 * mm, 44 * mm, 49 * mm, 20 * mm, 60 * mm, 34 * mm], repeatRows=1, hAlign="LEFT")
    tbl.setStyle(TableStyle(styles))
    story.append(tbl)
    if r.documents:
        story += [Spacer(1, 6), P("Documents read", h2)]
        for d in r.documents:
            ocr = f", {d['ocr_pages']} page(s) read by OCR" if d["ocr_pages"] else ""
            rev = f", manual review: page(s) {d['review_pages']}" if d["review_pages"] else ""
            story.append(P(f"• {d['label']}: {d['name']} ({d['pages']} page(s){ocr}{rev})"))
    if r.ai_log:
        story += [Spacer(1, 6), P("AI transparency", h2),
                  P("Only pseudonymised text was sent; identifiers were replaced by tokens and screened by a "
                    "leak check before sending.")]
        for e in r.ai_log:
            story.append(P(f"• {e.get('task')}: {e.get('provider')} - {e.get('status')}"))
    story += [Spacer(1, 10), P(DISCLAIMER, small), P(f"Generated by {APP}", small)]
    doc.build(story)
    return bio.getvalue()


def _register_unicode_font(pdfmetrics):
    """Use a font that has the ₹ glyph if one is available (Windows / Linux), else Helvetica."""
    import os
    from reportlab.pdfbase.ttfonts import TTFont
    cands = [(r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
             (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
             ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
    for reg, bld in cands:
        if os.path.exists(reg) and os.path.exists(bld):
            try:
                pdfmetrics.registerFont(TTFont("RptFont", reg))
                pdfmetrics.registerFont(TTFont("RptFont-Bold", bld))
                return "RptFont", "RptFont-Bold"
            except Exception:
                pass
    return "Helvetica", "Helvetica-Bold"


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ------------------------------------------------------------------------ JSON
def to_json(r: CheckResult, prepared_by: str = "") -> bytes:
    out = {"app": APP, "meta": dict(_meta(r, prepared_by)),
           "fee": dict(_fee_rows(r)) if _fee_rows(r) else None,
           "findings": [f.as_row() for f in r.sorted()],
           "fields": {k: v for k, v in r.fields.items() if not k.startswith("_") and k != "attachments"},
           "documents": r.documents,
           "ai_log": [{k: e.get(k) for k in ("task", "provider", "status")} for e in r.ai_log]}
    return json.dumps(out, indent=2, default=str, ensure_ascii=False).encode("utf-8")
