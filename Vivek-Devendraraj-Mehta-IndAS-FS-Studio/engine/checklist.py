"""Disclosure checklist: the note-switch questions plus the full Ind AS / Schedule III checklist, answer status,
last year's answers, and the working-paper export (Excel / PDF)."""
import io
from datetime import datetime

import pandas as pd


def items(cfg):
    out = []
    for q in cfg["forms"]["questions"]:
        out.append({"id": q["id"], "section": "Switches · " + q["section"], "ref": q.get("ref", ""), "question": q["question"],
                    "help": q.get("help", ""), "switch": True, "default": q.get("default", "No"),
                    "forms": [f["title"] for f in cfg["forms"]["forms"] if f.get("question") == q["id"]]})
    for q in cfg.get("checklist", {}).get("items", []):
        out.append(dict(q, help=q.get("help", ""), switch=False, default="", forms=[]))
    return out


def _answers(q):
    if q is None or not len(q):
        return {}
    cm = q["Comment"] if "Comment" in q.columns else pd.Series("", index=q.index)
    out = {}
    for i, a, c in zip(q["ID"], q["Answer"], cm):
        a = str(a).strip().lower()
        out[str(i).strip()] = ("Yes" if a in ("yes", "y", "true", "1") else "No" if a in ("no", "n", "false", "0") else "",
                               "" if str(c) == "nan" else str(c or "").strip())
    return out


def status(pack, cfg, prev_q=None):
    """One row per question: answer ('' = not answered), reason, last year's answer, changed flag, missing reason flag."""
    cur, prev = _answers(pack.get("Questionnaire")), _answers(prev_q)
    rows = []
    for it in items(cfg):
        a, c = cur.get(it["id"], ("", ""))
        pa = prev.get(it["id"], ("", ""))[0]
        rows.append(dict(it, answer=a, reason=c, prev=pa, changed=bool(a and pa and a != pa), missing=(a == "No" and not c)))
    return rows


def summary(rows):
    return {"total": len(rows), "answered": sum(1 for r in rows if r["answer"]), "missing": sum(1 for r in rows if r["missing"]),
            "changed": sum(1 for r in rows if r["changed"]), "switched": sum(len(r["forms"]) for r in rows if r["switch"] and
                                                                              (r["answer"] or r["default"]) == "Yes")}


def working_paper_xlsx(rows, company, period, user):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Disclosure checklist"
    s = summary(rows)
    ws.append([f"Disclosure checklist - {company}"])
    ws.append([f"Period: {period}   Prepared by: {user}   Printed: {datetime.now():%d-%m-%Y %H:%M}"])
    ws.append([f"Answered {s['answered']} of {s['total']} · No without reason: {s['missing']} · Changed from last year: {s['changed']}"])
    ws.append([])
    hdr = ["#", "Section", "Reference", "Question", "Answer", "Reason / comment", "Last year", "Changed"]
    ws.append(hdr)
    for c in ws[5]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
    for r in rows:
        ws.append([r["id"], r["section"], r["ref"], r["question"], r["answer"] or "Not answered", r["reason"], r["prev"], "Yes" if r["changed"] else ""])
        if r["missing"] or not r["answer"]:
            for c in ws[ws.max_row]:
                c.fill = PatternFill("solid", fgColor="FDECEA")
    for col, w in zip("ABCDEFGH", (7, 30, 26, 70, 13, 50, 10, 9)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=6):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws["A1"].font = Font(bold=True, size=13)
    ws.freeze_panes = "A6"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def working_paper_pdf(rows, company, period, user):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    st = getSampleStyleSheet()
    sm = st["BodyText"].clone("sm", fontSize=7.5, leading=9)
    s = summary(rows)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24,
                            title=f"Disclosure checklist - {company}")
    data = [["#", "Reference", "Question", "Answer", "Reason / comment", "LY"]]
    for r in rows:
        data.append([r["id"], Paragraph(r["ref"], sm), Paragraph(r["question"], sm), r["answer"] or "Not answered", Paragraph(r["reason"], sm),
                     r["prev"] + (" *" if r["changed"] else "")])
    t = Table(data, colWidths=[34, 120, 330, 62, 220, 36], repeatRows=1)
    style = [("FONT", (0, 0), (-1, -1), "Helvetica", 7.5), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
             ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3864")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
             ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    for i, r in enumerate(rows, 1):
        if r["missing"] or not r["answer"]:
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FDECEA")))
    t.setStyle(TableStyle(style))
    doc.build([Paragraph(f"Disclosure checklist - {company}", st["Title"]),
               Paragraph(f"Period: {period} · Prepared by: {user} · Printed: {datetime.now():%d-%m-%Y %H:%M} · Answered {s['answered']}/{s['total']}"
                         f" · No without reason: {s['missing']} · Changed: {s['changed']}", sm), Spacer(1, 8), t])
    return buf.getvalue()
