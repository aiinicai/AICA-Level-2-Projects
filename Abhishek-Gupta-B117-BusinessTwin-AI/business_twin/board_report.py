"""Print layouts for the director brief and supporting analysis."""
from functools import lru_cache
import io
from math import ceil, floor, hypot, log10
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

from .decision_review import BASE_CASE, RECOVERY_CASE
from .formatting import CANVAS, GREEN, NAVY, RED, SLATE, TEAL, UNITS, indian

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
METRICS = ("Projected net profit", "Lowest projected cash", "Largest reserve gap")
PERCENT_INPUTS = {"growth", "gross_margin", "price", "sales_change", "material_increase",
                  "salary_increase", "customer_loss", "interest_rate", "depreciation_rate", "tax"}
MONEY_INPUTS = {"revenue", "payroll", "opex", "staff_salary", "additional_sales", "additional_opex",
                "capex", "new_debt", "repayment", "reserve"}
INPUT_NAMES = {"growth": "Annual sales growth", "opex": "Monthly operating expenses",
               "debtor_days": "Collection days", "creditor_days": "Supplier payment days",
               "sales_change": "Immediate sales volume change", "interest_rate": "Annual borrowing rate",
               "capex": "Capital expenditure"}


def brief_metrics(review, unit):
    return list(zip(METRICS, (
        indian(review.outcome["profit"], unit), indian(review.outcome["minimum_cash"], unit),
        indian(review.outcome["funding_shortfall"], unit))))


def comparison_table(review, unit):
    measures = {"revenue": "Revenue", "profit": "Net profit", "minimum_cash": "Minimum cash",
                "funding_shortfall": "Reserve gap", "closing_cash": "Closing cash"}
    comparison = review.comparison()[list(measures)].rename(columns=measures)
    return comparison.map(lambda value: indian(value, unit)).reset_index(names="Case")


def input_value(key, value, unit):
    if key in PERCENT_INPUTS:
        return f"{value:.2%}"
    if key in MONEY_INPUTS:
        return indian(value, unit)
    return f"{value:,.2f}" if not isinstance(value, int) else str(value)


def scenario_inputs(review, unit):
    run = review.run
    rows = []
    for key, value in run.scenario.model_dump().items():
        base = getattr(run.base, key)
        if value == base:
            continue
        values = input_value(key, base, unit), input_value(key, value, unit)
        label = INPUT_NAMES.get(key, key.replace("_", " ").capitalize())
        rows.append((label, *values))
    if run.recovery is not None:
        rows.append(("Collection days, recovery", f"{run.scenario.debtor_days:,.2f}",
                     f"{run.recovery.debtor_days:,.2f}"))
    if not rows:
        rows.append(("Base assumptions used", "Confirmed", "Same as base"))
    return pd.DataFrame(rows, columns=["Assumption", "Base / before", "Scenario / after"])


def supporting_tables(tables, unit):
    for label, table in tables.items():
        if label == "Financial health assessment":
            table = table.copy()
            table["Value"] = [
                "—" if pd.isna(value) else f"{value:.2%}" if measure == "%" else
                indian(value, unit) if measure == "INR" else f"{value:,.2f} {measure}"
                for value, measure in zip(table.Value, table.Unit)]
            table = table.drop(columns="Unit")
        if label == "Sensitivity to cash":
            table = table.copy()
            for column in ("Low input", "High input"):
                table[column] = [input_value(key, value, unit) for key, value in zip(table.Driver, table[column])]
            for column in ("Low impact", "High impact"):
                table[column] = table[column].map(lambda value: indian(value, unit))
            table["Driver"] = table.Driver.map(lambda key: INPUT_NAMES.get(key, key.replace("_", " ").capitalize()))
        yield label, table


def dashed(draw, points, fill, width, pattern):
    if not pattern:
        draw.line(points, fill=fill, width=width, joint="curve")
        return
    index, remaining = 0, pattern[0]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        dx, dy = x1 - x0, y1 - y0
        length = hypot(dx, dy)
        offset = 0.
        while offset < length - .001:
            part = min(remaining, length - offset)
            if index % 2 == 0:
                draw.line((x0 + dx * offset / length, y0 + dy * offset / length,
                           x0 + dx * (offset + part) / length, y0 + dy * (offset + part) / length),
                          fill=fill, width=width)
            offset += part
            remaining -= part
            if remaining < .001:
                index = (index + 1) % len(pattern)
                remaining = pattern[index]


def cash_chart(review, unit):
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1200, 404), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(FONTS / "Inter-Regular.ttf"), 22)
    bold = ImageFont.truetype(str(FONTS / "Inter-Bold.ttf"), 22)
    top, right, bottom = 70, 1165, 331
    scale = UNITS[unit]
    levels = [value / scale for frame in review.frames.values() for value in frame.cash]
    reserve = review.run.scenario.reserve / scale
    low, high = min([reserve, *levels]), max([reserve, *levels])
    raw = max((high - low) / 4, .01)
    power = 10 ** floor(log10(raw))
    step = ceil(raw / power) * power
    low, high = floor(low / step) * step, ceil(high / step) * step
    high = max(high, low + step)
    ticks = [low + index * step for index in range(round((high - low) / step) + 1)]
    labels_at_tick = [f"{value:,.2f}".rstrip("0").rstrip(".") for value in ticks]
    left = max(114, int(max(draw.textlength(label, font=font) for label in labels_at_tick)) + 22)

    def y(value):
        return bottom - (value - low) / (high - low) * (bottom - top)

    def x(month):
        return left + month / (review.run.months - 1) * (right - left)

    draw.text((left, 39), f"Month-end cash  ·  ₹ {unit.lower()}" if unit != "INR" else "Month-end cash  ·  INR",
              font=bold, fill=NAVY)
    for value, label in zip(ticks, labels_at_tick):
        height = y(value)
        draw.line((left, height, right, height), fill="#DCE4EB", width=2)
        draw.text((left - 12, height), label, font=font, fill=SLATE, anchor="rm")
    for index in sorted({0, review.run.months // 3 - 1, 2 * review.run.months // 3 - 1, review.run.months - 1}):
        draw.text((x(index), bottom + 12), f"{review.periods[index]:%b %y}", font=font, fill=SLATE,
                  anchor="mt")
    specifications = {
        BASE_CASE: ("Base case", TEAL, ()),
        review.run.name: ("Decision scenario", RED, (16, 9)),
        RECOVERY_CASE: ("Collections recovery", GREEN, (16, 6, 4, 6)),
    }
    labels = []
    for name, frame in review.frames.items():
        label, color, pattern = specifications[name]
        points = [(x(i), y(value / scale)) for i, value in enumerate(frame.cash)]
        dashed(draw, points, color, 6, pattern)
        labels.append((label, color, pattern))
    dashed(draw, [(left, y(reserve)), (right, y(reserve))], SLATE, 4, (4, 6))
    labels.append(("Cash reserve", SLATE, (4, 6)))
    breach = review.outcome["first_breach"]
    if breach:
        position = x(breach - 1), y(review.frames[review.run.name].cash.iloc[breach - 1] / scale)
        bx, by = position
        draw.ellipse((bx - 7, by - 7, bx + 7, by + 7), outline=RED, fill="white", width=4)
    start = left
    for label, color, pattern in labels:
        dashed(draw, [(start, 384), (start + 55, 384)], color, 5, pattern)
        draw.text((start + 64, 384), label, font=font, fill=NAVY, anchor="lm")
        start += 85 + int(draw.textlength(label, font=font))
    output = io.BytesIO()
    image.save(output, "PNG")
    output.seek(0)
    return output


@lru_cache(maxsize=1)
def register_inter():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for style in ("Regular", "Bold"):
        pdfmetrics.registerFont(TTFont(f"Inter-{style}", str(FONTS / f"Inter-{style}.ttf")))


def pdf_brief(title, brand, review, unit, tables):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Image, LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    register_inter()
    output = io.BytesIO()
    width = A4[0] - 96
    normal = ParagraphStyle("Inter body", fontName="Inter-Regular", fontSize=10.5, leading=14.2, textColor=NAVY)
    small = ParagraphStyle("Inter supporting", parent=normal, fontSize=8.5, leading=11.5, textColor=SLATE)
    cell_style = ParagraphStyle("Inter cell", parent=small, textColor=NAVY)
    header_style = ParagraphStyle("Inter table header", parent=cell_style, fontName="Inter-Bold")
    heading = ParagraphStyle("Inter heading", parent=normal, fontName="Inter-Bold", fontSize=13,
                             leading=17, spaceBefore=10, spaceAfter=5, keepWithNext=True)
    title_style = ParagraphStyle("Inter title", parent=heading, fontSize=25, leading=29, spaceBefore=0)
    number = ParagraphStyle("Inter number", parent=heading, fontSize=17, leading=22, spaceBefore=0)
    risk = ParagraphStyle("Inter risk number", parent=number, textColor=RED)

    def text(value, style=normal):
        return Paragraph(escape(str(value)), style)

    def grid(frame, widths):
        header = [text(name, header_style) for name in frame.columns]
        rows = [[text("—" if pd.isna(value) else (f"{value:,.2f}" if isinstance(value, float) else value),
                      cell_style) for value in row] for row in frame.itertuples(index=False, name=None)]
        block = LongTable([header, *rows], colWidths=widths, hAlign="LEFT", repeatRows=1)
        block.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7EFF4")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(CANVAS)]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        return block

    run = review.run
    source_note = f"Financial history through {run.as_of} · {run.source}"
    if brand and brand != run.business:
        source_note = f"{brand} · {source_note}"
    flow = [text(title, title_style), text(f"{run.business} · {review.basis}", small),
            text(source_note, small),
            text("Decision requested", heading), text(review.decision()), Spacer(1, 8)]
    cells = [[text(label, small), text(value, risk if index == 2 and review.outcome["funding_shortfall"] else number)]
             for index, (label, value) in enumerate(brief_metrics(review, unit))]
    metrics = Table([cells], colWidths=[width / 3] * 3, hAlign="LEFT")
    metrics.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(CANVAS)),
                                 ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 11),
                                 ("TOPPADDING", (0, 0), (-1, -1), 7)]))
    flow.extend([metrics, text("What the results mean", heading)])
    for clause in review.interpretation(unit):
        flow.extend([text(clause), Spacer(1, 3)])
    flow.extend([Image(cash_chart(review, unit), width=width, height=width * 404 / 1200),
                 text("Recommended next steps", heading),
                 grid(pd.DataFrame(review.actions(unit)), [width * p for p in (.36, .19, .17, .28)]),
                 PageBreak(), text("Supporting analysis", title_style), text(f"{run.name} · {review.basis}", small),
                 text("Scenario comparison", heading),
                 grid(comparison_table(review, unit), [width * p for p in (.22, .16, .16, .16, .15, .15)]),
                 text("Assumptions that changed", heading),
                 grid(scenario_inputs(review, unit), [width * p for p in (.44, .28, .28)]),
                 text("Projection basis", heading),
                 text("The comparison uses the same opening balance sheet and month-end periods for each case. "
                      "Cash outcomes depend on the selected scenario and the ability to execute the proposed actions.")])
    for label, table in supporting_tables(tables, unit):
        if table.empty:
            continue
        flow.append(text(label, heading))
        if len(table.columns) > 6:
            for _, row in table.iterrows():
                detail = " · ".join(f"{key} {value}" for key, value in row.items() if not pd.isna(value))
                flow.extend([text(detail, small), Spacer(1, 6)])
        else:
            widths = [width * part for part in (.34, .21, .45)] if label == "Financial health assessment" else [
                width / len(table.columns)] * len(table.columns)
            flow.append(grid(table, widths))

    def footer(canvas, document):
        canvas.setStrokeColor(colors.HexColor("#DCE4EB"))
        canvas.line(48, 47, A4[0] - 48, 47)
        canvas.setFont("Inter-Regular", 8)
        canvas.setFillColor(colors.HexColor(SLATE))
        canvas.drawString(48, 33, "BusinessTwin AI   /   Management decision brief")
        canvas.drawRightString(A4[0] - 48, 33, str(document.page))

    SimpleDocTemplate(output, pagesize=A4, title=title, author=brand, leftMargin=48, rightMargin=48,
                      topMargin=43, bottomMargin=59).build(flow, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()


def docx_brief(title, brand, review, unit, tables):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.top_margin, section.bottom_margin = Inches(.60), Inches(.60)
    section.left_margin, section.right_margin = Inches(.70), Inches(.70)
    for name in ("Normal", "Title", "Heading 1", "Heading 2"):
        style = doc.styles[name]
        style.font.name = "Inter"
        style.font.color.rgb = RGBColor.from_string(NAVY.removeprefix("#"))
    normal = doc.styles["Normal"]
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(4)
    doc.styles["Title"].font.size = Pt(25)
    doc.styles["Heading 1"].font.size = Pt(14)

    def grid(frame, fractions=None):
        table = doc.add_table(rows=1, cols=len(frame.columns))
        table.autofit = False
        table.style = "Light Shading Accent 1"
        widths = [Inches(7.1 * fraction) for fraction in (fractions or [1 / len(frame.columns)] * len(frame.columns))]
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for column, cell, label, width in zip(table.columns, table.rows[0].cells, frame.columns, widths):
            column.width = cell.width = width
            cell.text = str(label)
            shade = OxmlElement("w:shd")
            shade.set(qn("w:fill"), "E7EFF4")
            cell._tc.get_or_add_tcPr().append(shade)
        for row in frame.itertuples(index=False, name=None):
            for cell, value, width in zip(table.add_row().cells, row, widths):
                cell.width = width
                cell.text = "—" if pd.isna(value) else str(value)

    run = review.run
    doc.add_heading(title, level=0)
    source_note = f"Financial history through {run.as_of}. {run.source}."
    if brand and brand != run.business:
        source_note = f"{brand}\n{source_note}"
    doc.add_paragraph(f"{run.business}\n{review.basis}\n{source_note}")
    doc.add_heading("Decision requested", level=1)
    doc.add_paragraph(review.decision())
    metrics = brief_metrics(review, unit)
    grid(pd.DataFrame([{label: value for label, value in metrics}]))
    doc.add_heading("What the results mean", level=1)
    for clause in review.interpretation(unit):
        doc.add_paragraph(clause)
    doc.add_picture(cash_chart(review, unit), width=Inches(7.0))
    doc.add_heading("Recommended next steps", level=1)
    grid(pd.DataFrame(review.actions(unit)), (.36, .19, .17, .28))
    doc.add_page_break()
    doc.add_heading("Supporting analysis", level=1)
    doc.add_paragraph(f"{run.name} · {review.basis}. Results depend on the modelled inputs and agreed actions.")
    grid(comparison_table(review, unit), (.22, .16, .16, .16, .15, .15))
    doc.add_heading("Assumptions that changed", level=2)
    grid(scenario_inputs(review, unit))
    for name, table in supporting_tables(tables, unit):
        if not table.empty:
            doc.add_heading(name, level=2)
            if len(table.columns) > 6:
                for row in table.to_dict("records"):
                    doc.add_paragraph(" · ".join(f"{key} {value}" for key, value in row.items()))
            else:
                widths = (.34, .21, .45) if name == "Financial health assessment" else None
                grid(table, widths)
    section.footer.paragraphs[0].text = "BusinessTwin AI   /   Management decision brief"
    output = io.BytesIO()
    doc.save(output)
    return output.getvalue()
