"""Flash report as a PDF."""
import io
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .analyse import GREEN, RED, YELLOW

FILL = {GREEN: colors.HexColor("#C6EFCE"), YELLOW: colors.HexColor("#FFEB9C"), RED: colors.HexColor("#FFC7CE")}
SHORT = {GREEN: "Yes", YELLOW: "Partly", RED: "No"}


def build_pdf(result, department, notes=()):
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    body.fontSize, body.leading = 9, 12
    head = styles["Heading2"]
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm,
                            title="NEP 2020 Curriculum Flash Report")

    def p(value):
        return Paragraph(escape(str(value)), body)

    def table(rows, widths, status_cols=()):
        style = [("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE3EA"))]
        for r, row in enumerate(rows[1:], 1):
            for c in status_cols:
                status = row[c]
                style.append(("BACKGROUND", (c, r), (c, r), FILL[status]))
        shown = [[p(SHORT.get(v, v) if i in status_cols and r else v) for i, v in enumerate(row)]
                 for r, row in enumerate(rows)]
        t = Table(shown, colWidths=[w * mm for w in widths], repeatRows=1)
        t.setStyle(TableStyle(style))
        return t

    tally = result["tally"]
    story = [
        Paragraph("Flash Report: Curriculum Alignment with NEP 2020", styles["Title"]),
        p(f"Department: {department}    |    Programme: {result['degree']}    |    Date: {date.today():%d-%m-%Y}"),
        p("Internal document. For the department to take cognizance of. College and personal details are masked."),
        *[p(f"Please note: {n}") for n in notes],
        Spacer(1, 8),
        table([["Alignment score", "Compliant items", "Partly compliant", "Non-compliant"],
               [f"{result['score']} / 100", tally[GREEN], tally[YELLOW], tally[RED]]], [45] * 4),
        Paragraph("Programme level", head),
        table([["Check", "Expected", "Found", "Status"]] +
              [[r["Check"], r["Expected"], r["Found"], r["Status"]] for r in result["programme"]],
              [70, 40, 30, 40], status_cols=(3,)),
        Paragraph("Suggestions for the department", head),
    ]
    points = [f"{r['Check']}: {r['Suggestion']}" for r in result["programme"] if r["Suggestion"]]
    story += [p(f"{i}. {s}") for i, s in enumerate(points, 1)] or [p("No programme-level suggestions.")]
    story += [
        Paragraph("Course level", head),
        table([["Code", "Title", "LO", "Credits", "Title ok", "Material", "Overall"]] +
              [[c["Code"], f"{c['Title']} ({c['Credits']:g} cr)", c["Objectives / Outcomes"], c["Credits_status"],
                c["Title_status"], c["Study materials"], c["Overall"]] for c in result["courses"]],
              [22, 62, 19, 19, 19, 19, 20], status_cols=(2, 3, 4, 5, 6)),
        Paragraph("Course-wise suggestions", head),
    ]
    notes = [c for c in result["courses"] if c["Suggestions"]]
    story += [p(f"{c['Code']} - {c['Title']}: {c['Suggestions']}") for c in notes] or [p("No course-level suggestions.")]
    story += [
        Spacer(1, 10),
        p("Note: This is a suggestive, automated first-level review based on the UGC Curriculum and Credit "
          "Framework for UG Programmes (2022). It is not a statutory certification. The findings may be "
          "verified against the applicable University and State regulations by the Board of Studies."),
        Spacer(1, 24),
        p("Head of the Department: ____________________        IQAC Coordinator: ____________________"),
    ]
    doc.build(story)
    return buffer.getvalue()

