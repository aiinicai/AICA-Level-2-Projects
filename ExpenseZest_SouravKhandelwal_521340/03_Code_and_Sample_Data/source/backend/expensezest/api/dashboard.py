"""Spend dashboard for AP and Admin, with PDF, PowerPoint and Excel export."""
from __future__ import annotations

import io
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..models import ALL_STATUSES, DECLINED_STATUSES, DRAFT, Branch, ExpenseType, LineItem, Report, User
from ..policy import fmt_money
from ..security import require_roles
from ..settings_store import org_profile

router = APIRouter(prefix="/api/dashboard")
viewer = require_roles("ap", "admin")

def _brand(db: Session) -> tuple[dict, str, str]:
    """Export colours, organization name and currency from the organization's settings."""
    org = org_profile(db)
    t = {k: v.lstrip("#").upper() for k, v in org["theme"].items()}
    brand = {"royal": t["primary"], "tibet": t["accent"], "icy": t["soft"], "delta": t["neutral"],
             "emerald": t["success"], "coral": t["danger"], "saffron": t["warning"]}
    return brand, org["name"], org["base_currency"]


@dataclass
class Filters:
    date_from: date | None
    date_to: date | None
    employee_id: int | None
    branch_id: int | None
    type_id: int | None
    statuses: list[str]

    def describe(self, db: Session) -> str:
        parts = []
        if self.date_from or self.date_to:
            parts.append(f"Expense dates {self.date_from or '...'} to {self.date_to or '...'}")
        if self.employee_id:
            u = db.get(User, self.employee_id)
            parts.append(f"Employee: {u.full_name if u else '?'}")
        if self.branch_id:
            b = db.get(Branch, self.branch_id)
            parts.append(f"Branch: {b.name if b else '?'}")
        if self.type_id:
            t = db.get(ExpenseType, self.type_id)
            parts.append(f"Type: {t.name if t else '?'}")
        parts.append("Status: " + ", ".join(self.statuses))
        return "; ".join(parts)


def _parse(request: Request) -> Filters:
    q = request.query_params

    def d(key):
        try:
            return date.fromisoformat(q.get(key, ""))
        except ValueError:
            return None

    def i(key):
        v = q.get(key, "")
        return int(v) if v.isdigit() else None

    statuses = [s for s in q.getlist("status") if s in ALL_STATUSES]
    if not statuses:
        statuses = [s for s in ALL_STATUSES if s != DRAFT and s not in DECLINED_STATUSES]
    return Filters(d("from"), d("to"), i("employee"), i("branch"), i("type"), statuses)


def _data(db: Session, f: Filters) -> dict:
    stmt = (select(LineItem, Report).join(Report, LineItem.report_id == Report.id)
            .where(Report.status.in_(f.statuses), LineItem.amount_base.is_not(None),
                   LineItem.expense_date.is_not(None)))
    if f.date_from:
        stmt = stmt.where(LineItem.expense_date >= f.date_from)
    if f.date_to:
        stmt = stmt.where(LineItem.expense_date <= f.date_to)
    if f.employee_id:
        stmt = stmt.where(Report.employee_id == f.employee_id)
    if f.branch_id:
        stmt = stmt.where(Report.branch_id == f.branch_id)
    if f.type_id:
        stmt = stmt.where(LineItem.expense_type_id == f.type_id)
    by = {k: defaultdict(Decimal) for k in ("employee", "type", "branch", "month", "year")}
    total, exceptions, excess, n = Decimal("0"), 0, Decimal("0"), 0
    reports = set()
    for line, rep in db.execute(stmt).unique().all():
        amt = Decimal(line.amount_base)
        total += amt
        n += 1
        reports.add(rep.id)
        if line.policy_status == "Exception":
            exceptions += 1
            excess += Decimal(line.excess_base or 0)
        by["employee"][rep.employee.full_name] += amt
        by["type"][line.expense_type.name if line.expense_type else "Unknown"] += amt
        by["branch"][rep.branch.name if rep.branch else "Unknown"] += amt
        by["month"][line.expense_date.strftime("%Y-%m")] += amt
        by["year"][str(line.expense_date.year)] += amt
    out = {}
    for k, v in by.items():
        if k in ("month", "year"):
            items = sorted(v.items())
        else:
            items = sorted(v.items(), key=lambda kv: kv[1], reverse=True)
        out[k] = OrderedDict(items)
    if out["month"]:
        out["month"] = OrderedDict((datetime.strptime(k, "%Y-%m").strftime("%b %Y"), v)
                                   for k, v in out["month"].items())
    return {"by": out, "total": total, "lines": n, "reports": len(reports), "exceptions": exceptions,
            "excess": excess}


SECTIONS = [("month", "Spend by month"), ("type", "Spend by expense type"), ("employee", "Spend by employee"),
            ("branch", "Spend by branch"), ("year", "Spend by year")]


@router.get("")
def dashboard(request: Request, user: User = Depends(viewer), db: Session = Depends(get_db)):
    f = _parse(request)
    data = _data(db, f)
    by_status: dict[str, int] = defaultdict(int)
    for r in db.scalars(select(Report).where(Report.status != DRAFT)).unique():
        by_status[r.status] += 1
    return {
        "filters": {"from": f.date_from and f.date_from.isoformat(), "to": f.date_to and f.date_to.isoformat(),
                    "employee": f.employee_id, "branch": f.branch_id, "type": f.type_id, "status": f.statuses},
        "kpi": {"total": float(data["total"]), "reports": data["reports"], "lines": data["lines"],
                "exceptions": data["exceptions"], "excess": float(data["excess"])},
        "series": {k: [{"label": lbl, "value": float(v)} for lbl, v in items.items()]
                   for k, items in data["by"].items()},
        "pipeline": dict(by_status),
        "options": {
            "employees": [{"id": u.id, "name": u.full_name}
                          for u in db.scalars(select(User).order_by(User.full_name)).unique()],
            "branches": [{"id": b.id, "name": b.name} for b in db.scalars(select(Branch).order_by(Branch.name))],
            "types": [{"id": t.id, "name": t.name}
                      for t in db.scalars(select(ExpenseType).order_by(ExpenseType.sort_order, ExpenseType.name))],
            "statuses": ALL_STATUSES,
        },
    }


# ------------------------------------------------------------------ exports

def _xlsx(db: Session, f: Filters, data: dict) -> bytes:
    BRAND, org, cur = _brand(db)
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = f"{org} Expense Dashboard"
    ws["A1"].font = Font(bold=True, size=16, color=BRAND["royal"])
    ws["A2"] = f.describe(db)
    ws["A3"] = f"Generated {datetime.now():%d %b %Y %H:%M}"
    ws.append([])
    for label, value in ((f"Total spend ({cur})", float(data["total"])), ("Reports", data["reports"]),
                         ("Lines", data["lines"]), ("Exception lines", data["exceptions"]),
                         (f"Excess over policy ({cur})", float(data["excess"]))):
        ws.append([label, value])
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 18
    for key, title in SECTIONS:
        sh = wb.create_sheet(title.replace("Spend by ", "By ").title()[:30])
        sh.append([key.title(), f"Spend ({cur})"])
        for c in sh[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=BRAND["royal"])
        for k, v in data["by"][key].items():
            sh.append([k, float(v)])
        for row in sh.iter_rows(min_row=2, min_col=2, max_col=2):
            for c in row:
                c.number_format = "#,##,##0.00"
        sh.column_dimensions["A"].width = 28
        sh.column_dimensions["B"].width = 18
        if data["by"][key]:
            ch = BarChart()
            ch.title = title
            ch.legend = None
            ch.height, ch.width = 8, 16
            ch.add_data(Reference(sh, min_col=2, min_row=1, max_row=sh.max_row), titles_from_data=True)
            ch.set_categories(Reference(sh, min_col=1, min_row=2, max_row=sh.max_row))
            ch.series[0].graphicalProperties.solidFill = BRAND["tibet"]
            ch.series[0].graphicalProperties.line.solidFill = BRAND["tibet"]
            sh.add_chart(ch, "D2")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pptx(db: Session, f: Filters, data: dict) -> bytes:
    BRAND, org, cur = _brand(db)
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches, Pt

    def rgb(h):
        return RGBColor.from_string(h)

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def header(slide, title):
        bar = slide.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(0.9))
        bar.fill.solid()
        bar.fill.fore_color.rgb = rgb(BRAND["royal"])
        bar.line.fill.background()
        tf = bar.text_frame
        tf.text = title
        p = tf.paragraphs[0]
        p.runs[0].font.size = Pt(24)
        p.runs[0].font.bold = True
        p.runs[0].font.color.rgb = rgb("FFFFFF")
        mark = slide.shapes.add_textbox(prs.slide_width - Inches(2.2), Inches(7.0), Inches(2), Inches(0.4))
        mark.text_frame.text = org
        r = mark.text_frame.paragraphs[0].runs[0]
        r.font.bold = True
        r.font.size = Pt(12)
        r.font.color.rgb = rgb(BRAND["royal"])

    s = prs.slides.add_slide(blank)
    header(s, "Expense Dashboard")
    box = s.shapes.add_textbox(Inches(0.6), Inches(1.3), Inches(12), Inches(1))
    box.text_frame.word_wrap = True
    box.text_frame.text = f.describe(db)
    box.text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    box.text_frame.paragraphs[0].runs[0].font.color.rgb = rgb(BRAND["delta"])
    kpis = [(f"Total spend ({cur})", fmt_money(data["total"])), ("Reports", str(data["reports"])),
            ("Lines", str(data["lines"])), ("Exception lines", str(data["exceptions"])),
            (f"Excess over policy ({cur})", fmt_money(data["excess"]))]
    for i, (label, value) in enumerate(kpis):
        x = Inches(0.6 + i * 2.45)
        card = s.shapes.add_shape(1, x, Inches(2.6), Inches(2.25), Inches(1.6))
        card.fill.solid()
        card.fill.fore_color.rgb = rgb(BRAND["icy"])
        card.line.fill.background()
        tf = card.text_frame
        tf.word_wrap = True
        tf.text = value
        tf.paragraphs[0].runs[0].font.size = Pt(22)
        tf.paragraphs[0].runs[0].font.bold = True
        tf.paragraphs[0].runs[0].font.color.rgb = rgb(BRAND["royal"])
        p = tf.add_paragraph()
        p.text = label
        p.runs[0].font.size = Pt(11)
        p.runs[0].font.color.rgb = rgb(BRAND["royal"])

    for key, title in SECTIONS:
        items = data["by"][key]
        if not items:
            continue
        s = prs.slides.add_slide(blank)
        header(s, title)
        cd = CategoryChartData()
        cd.categories = list(items.keys())
        cd.add_series(f"Spend ({cur})", [float(v) for v in items.values()])
        kind = XL_CHART_TYPE.COLUMN_CLUSTERED if key in ("month", "year") else XL_CHART_TYPE.BAR_CLUSTERED
        gf = s.shapes.add_chart(kind, Inches(0.6), Inches(1.2), Inches(12.1), Inches(5.7), cd)
        ch = gf.chart
        ch.has_legend = False
        plot = ch.plots[0]
        plot.has_data_labels = True
        plot.data_labels.number_format = "#,##0"
        plot.data_labels.number_format_is_linked = False
        plot.data_labels.font.size = Pt(10)
        ser = plot.series[0]
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = rgb(BRAND["tibet"])
        ch.category_axis.tick_labels.font.size = Pt(10)
        ch.value_axis.tick_labels.font.size = Pt(10)
        ch.value_axis.has_major_gridlines = True
        ch.value_axis.major_gridlines.format.line.color.rgb = rgb("E6E6E1")
        if kind == XL_CHART_TYPE.BAR_CLUSTERED:
            ch.category_axis.reverse_order = True
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _pdf(db: Session, f: Filters, data: dict) -> bytes:
    BRAND, org, cur = _brand(db)
    from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    def c(h):
        return colors.HexColor("#" + h)

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], textColor=c(BRAND["royal"]))
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=c(BRAND["royal"]))
    muted = ParagraphStyle("m", parent=styles["Normal"], textColor=c("6b6b62"))
    buf = io.BytesIO()
    page = landscape(A4)

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(c(BRAND["royal"]))
        canvas.rect(0, page[1] - 1.2 * cm, page[0], 1.2 * cm, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(1.2 * cm, page[1] - 0.8 * cm, f"{org}  |  Expense Dashboard")
        canvas.setFillColor(c(BRAND["delta"]))
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(page[0] - 1.2 * cm, 0.7 * cm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=page, topMargin=1.8 * cm, leftMargin=1.2 * cm,
                            rightMargin=1.2 * cm, bottomMargin=1.2 * cm, title=f"{org} Expense Dashboard")
    story = [Paragraph("Expense Dashboard", h1), Paragraph(f.describe(db), muted),
             Paragraph(f"Generated {datetime.now():%d %b %Y %H:%M}", muted), Spacer(1, 10)]
    kpi = Table([[f"Total spend ({cur})", "Reports", "Lines", "Exception lines", f"Excess over policy ({cur})"],
                 [fmt_money(data["total"]), data["reports"], data["lines"], data["exceptions"],
                  fmt_money(data["excess"])]], colWidths=[5 * cm] * 5)
    kpi.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c(BRAND["royal"])), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, 1), c(BRAND["icy"])), ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 13), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story += [kpi, Spacer(1, 14)]
    for idx, (key, title) in enumerate(SECTIONS):
        items = data["by"][key]
        if not items:
            continue
        labels = list(items.keys())[:20]
        values = [float(v) for v in list(items.values())[:20]]
        horizontal = key not in ("month", "year")
        height = max(6 * cm, len(labels) * 0.6 * cm + 2 * cm) if horizontal else 7 * cm
        dr = Drawing(25 * cm, height)
        ch = HorizontalBarChart() if horizontal else VerticalBarChart()
        ch.x, ch.y = (5 * cm, 1 * cm) if horizontal else (2 * cm, 1.4 * cm)
        ch.width, ch.height = (18 * cm, height - 1.6 * cm) if horizontal else (22 * cm, height - 2.2 * cm)
        ch.data = [list(reversed(values)) if horizontal else values]
        ch.categoryAxis.categoryNames = list(reversed(labels)) if horizontal else labels
        ch.categoryAxis.labels.fontSize = 8
        ch.valueAxis.labels.fontSize = 8
        ch.valueAxis.valueMin = 0
        ch.bars[0].fillColor = c(BRAND["tibet"])
        ch.bars[0].strokeColor = None
        if not horizontal and len(labels) > 8:
            ch.categoryAxis.labels.angle = 30
            ch.categoryAxis.labels.boxAnchor = "ne"
        dr.add(ch)
        table = Table([[key.title(), f"Spend ({cur})"]] + [[k, fmt_money(v)] for k, v in items.items()],
                      colWidths=[8 * cm, 4 * cm], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), c(BRAND["royal"])), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, c("EEF4FB")]),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, c(BRAND["delta"])),
        ]))
        if idx:
            story.append(PageBreak())
        story += [Paragraph(title, h2), dr, Spacer(1, 8), table]
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()


@router.get("/export.{fmt}")
def export(request: Request, fmt: str, user: User = Depends(viewer), db: Session = Depends(get_db)):
    f = _parse(request)
    data = _data(db, f)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    if fmt == "xlsx":
        content, media = _xlsx(db, f, data), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "pptx":
        content, media = _pptx(db, f, data), "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    elif fmt == "pdf":
        content, media = _pdf(db, f, data), "application/pdf"
    else:
        raise HTTPException(404, "Unknown format.")
    audit.log(db, "dashboard_exported", user_id=user.id, request=request, detail=f"{fmt}: {f.describe(db)}")
    db.commit()
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f"attachment; filename=ExpenseZest_Dashboard_{stamp}.{fmt}"})
