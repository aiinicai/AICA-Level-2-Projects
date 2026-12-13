"""In-memory management reports and formula-linked Excel statements."""
import io
import math
from xml.sax.saxutils import escape

from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from .model import summary


def display(value):
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "Unavailable"
    return f"{value:,.2f}" if isinstance(value, float) else str(value)


def excel_value(cell, value):
    if isinstance(value, float) and not math.isfinite(value):
        value = None
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"


def workbook(tables, frame=None):
    output = io.BytesIO()
    book = Workbook()
    book.remove(book.active)
    for title, table in tables.items():
        sheet = book.create_sheet(title[:31])
        for col, label in enumerate(table.columns, 1):
            excel_value(sheet.cell(1, col), str(label))
        for row, values in enumerate(table.itertuples(index=False, name=None), 2):
            for col, value in enumerate(values, 1):
                excel_value(sheet.cell(row, col), value)
            if {"Value", "Indicator", "Unit"}.issubset(table.columns) and values[table.columns.get_loc("Unit")] == "%":
                sheet.cell(row, table.columns.get_loc("Value") + 1).number_format = "0.00%"
    if frame is not None:
        sheet = book["Model workings"]
        letters = {name: get_column_letter(i) for i, name in enumerate(frame.columns, 1)}
        for row in range(2, len(frame) + 2):
            def handle(name):
                return f"{letters[name]}{row}"
            def formula(name, expression):
                sheet[handle(name)] = "=" + expression.format_map({key: handle(key) for key in letters})
            if row > 2:
                sheet[handle("opening_cash")] = f"={letters['cash']}{row - 1}"
            formula("ebitda", "{revenue}-{materials}-{payroll}-{opex}")
            formula("ebit", "{ebitda}-{depreciation}")
            formula("profit", "{ebit}-{interest}-{tax}")
            formula("wc", "{receivables}+{inventory}-{payables}")
            if row > 2:
                sheet[handle("wc_change")] = f"={handle('wc')}-{letters['wc']}{row - 1}"
            formula("cfo", "{profit}+{depreciation}-{wc_change}")
            formula("cfi", "-{capex}")
            formula("cff", "{draw}-{principal}")
            formula("cash", "{opening_cash}+{cfo}+{cfi}+{cff}")
            formula("assets", "{cash}+{receivables}+{inventory}+{net_ppe}")
            formula("liabilities_equity", "{payables}+{debt}+{equity}")
            formula("dscr", 'IF({interest}+{principal}>0,({ebitda}-{tax})/({interest}+{principal}),"")')
        blocks = {
            "Projected P and L": ["month", "revenue", "materials", "payroll", "opex", "ebitda", "depreciation", "ebit", "interest", "tax", "profit"],
            "Projected Balance Sheet": ["month", "cash", "receivables", "inventory", "net_ppe", "assets", "payables", "debt", "equity", "liabilities_equity"],
            "Projected Cash Flow": ["month", "opening_cash", "profit", "depreciation", "wc_change", "cfo", "cfi", "cff", "cash"],
        }
        for title, columns in blocks.items():
            statement = book.create_sheet(title)
            statement.append(columns)
            for row in range(2, len(frame) + 2):
                statement.append([f"='Model workings'!{letters[name]}{row}" for name in columns])
    if not book.worksheets:
        book.create_sheet("Data")
    for sheet in book.worksheets:
        sheet.freeze_panes = "B2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="087F79")
            cell.font = Font(name="Inter", color="FFFFFF", bold=True)
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width = min(43, max(14, len(str(column[0].value)) + 3))
        if sheet.title == "Decision brief":
            sheet.column_dimensions["A"].width = 31
            sheet.column_dimensions["B"].width = 78
            for label, value in sheet.iter_rows(min_row=2, max_col=2):
                value.alignment = Alignment(wrap_text=True, vertical="top")
                if isinstance(value.value, str):
                    sheet.row_dimensions[value.row].height = 31 if len(value.value) > 75 else 18
                elif value.data_type == "n":
                    value.number_format = "#,##0.00"
    book.save(output)
    return output.getvalue()


def report(kind, title, branding, profile, assumptions, frame, tables, *, review=None, unit="Lakh"):
    import pandas as pd

    if review is not None:
        from .board_report import docx_brief, pdf_brief, scenario_inputs

        if kind == "pdf":
            return pdf_brief(title or "BusinessTwin Decision Brief", branding, review, unit, tables)
        if kind == "docx":
            return docx_brief(title or "BusinessTwin Decision Brief", branding, review, unit, tables)
        if kind == "xlsx":
            decision_frame = review.frames[review.run.name].copy()
            decision_frame.insert(1, "period", review.periods.astype(str))
            overview = [
                ("Title", title), ("Prepared for", branding), ("Business", review.run.business),
                ("Decision scenario", review.run.name), ("Forecast period", review.basis),
                ("Financial history through", review.run.as_of), ("Source", review.run.source),
                ("Decision requested", review.decision()), ("Projected net profit (INR)", review.outcome["profit"]),
                ("Lowest projected cash (INR)", review.outcome["minimum_cash"]),
                ("Largest reserve gap (INR)", review.outcome["funding_shortfall"]),
                ("Model workings", "The linked statements use the base case. The decision scenario has a separate workings tab."),
            ]
            return workbook({
                "Decision brief": pd.DataFrame(overview, columns=["Measure", "Value"]),
                "Scenario comparison": review.comparison().reset_index(names="Scenario"),
                "Recommended actions": pd.DataFrame(review.actions(unit)),
                "Changed assumptions": scenario_inputs(review, unit),
                "Base assumptions": pd.DataFrame(assumptions.model_dump().items(), columns=["Assumption", "Value"]),
                "Decision scenario workings": decision_frame,
                "Model workings": frame,
                **tables,
            }, frame)

    totals = summary(frame, assumptions.reserve)
    assumptions_table = pd.DataFrame(assumptions.model_dump().items(), columns=["Assumption", "Value"])
    assumptions_table["Assumption"] = assumptions_table.Assumption.str.replace("_", " ")
    profile_table = pd.DataFrame(profile.items(), columns=["Profile field", "Value"])
    methodology = [
        "All figures are in INR unless marked otherwise. The projection uses monthly accrual and cash flow accounting.",
        "Scenario results and simulated probabilities depend on chosen inputs. They are planning estimates and have not been independently validated.",
        "Indicative management planning only. Confirm tax, funding terms and forecast inputs before implementation.",
    ]
    forecast_excerpt = frame[["month", "revenue", "profit", "cash", "cfo"]].rename(
        columns={"month": "Month", "revenue": "Revenue", "profit": "Net profit",
                 "cash": "Closing cash", "cfo": "Operating cash"})
    sections = {
        "Executive summary": pd.DataFrame(totals.items(), columns=["Measure", "Value"]),
        "Business profile": profile_table,
        "Base case projections": forecast_excerpt,
        "Financial assumptions": assumptions_table,
        "Methodology and limitations": pd.DataFrame({"Notes": methodology}),
        **tables,
    }
    if kind == "xlsx":
        return workbook({"Report": pd.DataFrame({"Title": [title], "Firm": [branding]}),
                         **sections, "Model workings": frame}, frame)
    for heading, table in sections.items():
        if {"Unit", "Value", "Indicator"}.issubset(table.columns):
            table = table.copy()
            percent = table.Unit.eq("%")
            table.loc[percent, "Value"] *= 100
            sections[heading] = table
    output = io.BytesIO()
    if kind == "docx":
        doc = Document()
        doc.add_heading(title, 0)
        doc.add_paragraph(branding)
        for heading, table in sections.items():
            doc.add_heading(heading, level=1)
            for row in table.itertuples(index=False, name=None):
                doc.add_paragraph("  |  ".join(f"{key}  {display(value)}" for key, value in zip(table.columns, row)))
        doc.save(output)
    elif kind == "pdf":
        styles = getSampleStyleSheet()
        teal = colors.HexColor("#087F79")
        styles["Heading2"].textColor = teal
        flow = [Paragraph(escape(title), styles["Title"]), Paragraph(escape(branding), styles["Normal"])]
        for heading, table in sections.items():
            flow.append(Paragraph(escape(heading), styles["Heading2"]))
            if 1 <= len(table.columns) <= 5 and len(table):
                headings = [Paragraph(escape(str(key)), styles["Normal"]) for key in table.columns]
                cells = [[Paragraph(escape(display(value)), styles["Normal"]) for value in row]
                         for row in table.itertuples(index=False, name=None)]
                styles["Normal"].splitLongWords = True
                grid = LongTable([headings, *cells], repeatRows=1, hAlign="LEFT",
                                 colWidths=[445 / len(table.columns)] * len(table.columns))
                grid.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D7ECE9")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6F9")]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]))
                flow.extend([grid, Spacer(1, 8)])
                continue
            for row in table.itertuples(index=False, name=None):
                line = "  |  ".join(f"{key}  {display(value)}" for key, value in zip(table.columns, row))
                flow.extend([Paragraph(escape(line), styles["Normal"]), Spacer(1, 4)])
        def footer(canvas, document):
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(colors.HexColor("#112640"))
            canvas.drawString(72, 36, "BusinessTwin AI")
            canvas.drawRightString(document.pagesize[0] - 72, 36, str(document.page))
        SimpleDocTemplate(output, title=title, author=branding).build(flow, onFirstPage=footer, onLaterPages=footer)
    else:
        raise ValueError("Unsupported report format.")
    return output.getvalue()
