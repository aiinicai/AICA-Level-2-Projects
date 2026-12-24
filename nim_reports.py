"""Report tables and Excel/PDF exports backed by the simulation results."""

from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from nim_model import ASSUMPTIONS


AMOUNT = '#,##0.00;[Red](#,##0.00);0.00'
PERCENT = '0.00%'
BP = '0.00'


def display(value, fmt=None):
    if value is None:
        return "—"
    if fmt == PERCENT:
        return f"{value:.2%}"
    if fmt in (AMOUNT, BP):
        return f"{value:,.2f}"
    return str(value)


def reconciliation(analysis):
    return [
        (name, reference, actual,
         (reference - actual) * 10_000 if reference is not None and actual is not None else None)
        for name, reference, actual in analysis.reconciliation
    ]


def actual_rows(analysis):
    b, a = analysis.baseline, analysis.actual
    return [
        ("Reporting period (months)", b.months, None),
        ("Interest income for period", a.income, AMOUNT),
        ("Interest expense for period", a.expense, AMOUNT),
        ("Net interest income for period", a.nii, AMOUNT),
        ("Average earning assets", b.assets, AMOUNT),
        ("Average interest-bearing liabilities", b.liabilities, AMOUNT),
        ("Average total funding", analysis.total_funding, AMOUNT),
        ("CASA balance", analysis.total_funding * b.casa, AMOUNT),
        ("CASA share", b.casa, PERCENT),
        ("Policy rate", b.policy, PERCENT),
        ("Annualized asset yield", a.asset_yield, PERCENT),
        ("Annualized interest-bearing funding cost", a.funding_cost, PERCENT),
        ("Annualized blended funding cost", a.blended_cost, PERCENT),
        ("Annualized NIM", a.nim, PERCENT),
    ]


def comparison(analysis):
    base = analysis.forecasts[0].year
    rows = (
        ("Net interest income", AMOUNT, lambda f: f.year.nii),
        ("Full-year NIM", PERCENT, lambda f: f.year.nim),
        ("Interest income", AMOUNT, lambda f: f.year.income),
        ("Interest expense", AMOUNT, lambda f: f.year.expense),
        ("NII change", AMOUNT, lambda f: f.year.nii - base.nii),
        ("NIM change (bp)", BP, lambda f: (f.year.nim - base.nim) * 10_000),
        ("Interest income change", AMOUNT, lambda f: f.year.income - base.income),
        ("Interest expense change", AMOUNT, lambda f: f.year.expense - base.expense),
        ("Revised policy rate", PERCENT, lambda f: f.policy),
        ("Policy change (bp)", BP, lambda f: f.scenario.shock_bp),
        ("CASA share", PERCENT, lambda f: f.scenario.casa),
        ("CASA balance", AMOUNT, lambda f: f.casa_balance),
        ("Interest-bearing liabilities", AMOUNT, lambda f: f.liabilities),
        ("Asset mix yield change (bp)", BP, lambda f: f.mix_shift * 10_000),
        ("Starting rate for new funding", PERCENT, lambda f: f.scenario.new_funding_rate),
        ("Asset yield", PERCENT, lambda f: f.year.asset_yield),
        ("Interest-bearing funding cost", PERCENT, lambda f: f.year.funding_cost),
        ("Blended funding cost", PERCENT, lambda f: f.year.blended_cost),
    )
    return [(label, fmt, *(getter(f) for f in analysis.forecasts)) for label, fmt, getter in rows]


MONTH_HEADERS = ("Month", "Income", "Expense", "NII", "Cumulative NII", "Annualized NIM",
                 "Asset yield", "Funding rate")
MONTH_FORMATS = (None, AMOUNT, AMOUNT, AMOUNT, AMOUNT, PERCENT, PERCENT, PERCENT)


def schedule(forecast):
    return [
        (m.number, m.metrics.income, m.metrics.expense, m.metrics.nii, m.cumulative_nii,
         m.metrics.nim, m.metrics.asset_yield, m.metrics.funding_cost)
        for m in forecast.months
    ]


def asset_mix_rows(analysis):
    return [
        (asset.name, asset.yield_rate, asset.balance, *(
            f.scenario.balances[index] if f.scenario.balances else asset.balance
            for f in analysis.forecasts
        ))
        for index, asset in enumerate(analysis.baseline.mix)
    ]


def add_table(sheet, headers, rows, formats):
    header_row = sheet.max_row + 1 if sheet["A1"].value is not None else 1
    for offset, row in enumerate((headers, *rows)):
        for col, value in enumerate(row, 1):
            cell = sheet.cell(header_row + offset, col, value)
            if isinstance(value, str):
                cell.data_type = "s"
            if offset == 0:
                cell.fill = PatternFill("solid", fgColor="17344D")
                cell.font = Font(color="FFFFFF", bold=True)
            else:
                cell.fill = PatternFill("solid", fgColor="EAF6F4" if offset % 2 else "FFFFFF")
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                fmt = formats[offset - 1][col - 1]
                if fmt:
                    cell.number_format = fmt
    for col in range(1, len(headers) + 1):
        key = get_column_letter(col)
        width = max(len(str(sheet.cell(header_row, col).value)), 17) + 3
        existing = sheet.column_dimensions[key]
        existing.width = max(existing.width, width)
    sheet.freeze_panes = "B2"


def write_excel(path, analysis, unit):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Baseline"
    inputs = actual_rows(analysis)
    add_table(sheet, ("Baseline metric", f"Value · {unit} / rates"),
              [(label, value) for label, value, _ in inputs],
              [(None, fmt) for _, _, fmt in inputs])
    sheet.column_dimensions["A"].width = 43
    sheet = workbook.create_sheet("Assumptions")
    notes = (*ASSUMPTIONS, f"Amount unit: {unit}",
             "Scenario changes are measured against the first scenario.",
             "Reconciliation gaps use reference minus calculated value.")
    add_table(sheet, ("Simulation assumptions",), [(note,) for note in notes], [(None,)] * len(notes))
    sheet.column_dimensions["A"].width = 91
    sheet = workbook.create_sheet("Reconciliation")
    checks = reconciliation(analysis)
    add_table(sheet, ("Metric", "Reference", "Calculated", "Gap (bp)"), checks,
              [(None, PERCENT, PERCENT, BP)] * len(checks))
    sheet.column_dimensions["A"].width = 33
    names = tuple(f.scenario.name for f in analysis.forecasts)
    comp = comparison(analysis)
    sheet = workbook.create_sheet("Scenario Comparison")
    add_table(sheet, (f"Full-year metrics · {unit}", *names),
              [(label, *data) for label, _, *data in comp],
              [(None, *((fmt,) * len(names))) for _, fmt, *_ in comp])
    sheet.column_dimensions["A"].width = 32
    mix = asset_mix_rows(analysis)
    if mix:
        sheet = workbook.create_sheet("Asset Mix")
        add_table(sheet, ("Category", "Yield", "Baseline mix", *names), mix,
                  [(None, PERCENT, *((AMOUNT,) * (len(names) + 1)))] * len(mix))
    for index, forecast in enumerate(analysis.forecasts, 1):
        sheet = workbook.create_sheet(f"Monthly {index}")
        rows = schedule(forecast)
        add_table(sheet, MONTH_HEADERS, rows, [MONTH_FORMATS] * len(rows))
        sheet["A15"] = forecast.scenario.name
        sheet["A15"].data_type = "s"
        sheet["A16"] = f"Amounts in {unit}"
        sheet["A17"] = "Funding reprices at the start of month 7."
        for cell in sheet[8][:len(MONTH_HEADERS)]:
            cell.fill = PatternFill("solid", fgColor="CCE9E4")
    with NamedTemporaryFile(dir=Path(path).parent, suffix=".xlsx", delete=False) as temp:
        temporary_path = Path(temp.name)
    try:
        workbook.save(temporary_path)
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def html_table(headers, rows, formats, reprice=False):
    headings = "".join(f'<th bgcolor="#17344d" style="color:white">{escape(str(h))}</th>' for h in headers)
    body = []
    for index, (row, row_formats) in enumerate(zip(rows, formats)):
        color = "#cce9e4" if reprice and index == 6 else ("#edf5f7" if index % 2 == 0 else "#ffffff")
        cells = "".join(f"<td>{escape(display(value, fmt))}</td>"
                        for value, fmt in zip(row, row_formats))
        body.append(f'<tr bgcolor="{color}">{cells}</tr>')
    return f'<table width="100%" cellspacing="0" cellpadding="4"><tr>{headings}</tr>' + "".join(body) + "</table>"


def write_pdf(path, analysis, unit):
    from PyQt6.QtCore import QRectF, QUrl
    from PyQt6.QtGui import QImage, QPainter, QTextDocument
    from PyQt6.QtPrintSupport import QPrinter

    from nim_charts import COLORS, SERIES, draw_chart

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setDocName("Banking NIM Simulator | Scenario analysis")
    printer.setResolution(96)
    document = QTextDocument()
    title = "Banking NIM Simulator"
    names = tuple(f.scenario.name for f in analysis.forecasts)
    inputs = actual_rows(analysis)
    comp = comparison(analysis)
    checks = reconciliation(analysis)
    mix = asset_mix_rows(analysis)
    content = [
        f"<h1>{title}</h1><p>ICAI AI Level 2 capstone · Amounts in {escape(unit)}</p>",
        "<h2>Full-year scenario comparison</h2>",
        html_table(("Metric", *names), [(label, *data) for label, _, *data in comp],
                   [(None, *((fmt,) * len(names))) for _, fmt, *_ in comp]),
        "<h2>Model assumptions</h2><ul>",
        *(f"<li>{escape(note)}</li>" for note in ASSUMPTIONS),
        "</ul><p>Changes are measured against the first scenario.</p>",
        '<h2 style="page-break-before: always">Baseline and reconciliation</h2>',
        html_table(("Baseline metric", "Value"), [(label, value) for label, value, _ in inputs],
                   [(None, fmt) for _, _, fmt in inputs]),
        "<h3>Reference minus calculated</h3>",
        html_table(("Metric", "Reference", "Calculated", "Gap (bp)"), checks,
                   [(None, PERCENT, PERCENT, BP)] * len(checks)),
    ]
    if mix:
        content.extend(("<h3>Earning asset mix</h3>",
                        html_table(("Category", "Yield", "Baseline mix", *names), mix,
                                   [(None, PERCENT, *((AMOUNT,) * (len(names) + 1)))] * len(mix))))
    content.append('<h2 style="page-break-before: always">Monthly trends</h2><p>' + " &nbsp; ".join(
        f'<span style="color:{color}"><b>{escape(name)}</b></span>'
        for name, color in zip(names, COLORS)) + "</p>")
    for index in range(0, len(SERIES), 2):
        content.append("<table width='100%'><tr>")
        for metric, chart_title in SERIES[index:index + 2]:
            image = QImage(320, 228, QImage.Format.Format_RGB32)
            painter = QPainter(image)
            try:
                draw_chart(painter, QRectF(0, 0, 320, 228), analysis.forecasts, metric, chart_title, unit)
            finally:
                painter.end()
            url = f"chart:{metric}"
            document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(url), image)
            content.append(f'<td><img src="{url}" width="300" height="214"></td>')
        content.append("</tr></table>")
    for forecast in analysis.forecasts:
        rows = schedule(forecast)
        content.extend((
            f'<h2 style="page-break-before: always">{escape(forecast.scenario.name)} · Monthly schedule</h2>',
            f"<p>Amounts in {escape(unit)}. Funding reprices at the start of month 7.</p>",
            html_table(MONTH_HEADERS, rows, [MONTH_FORMATS] * len(rows), reprice=True),
        ))
    document.setHtml("<html><head><style>body{font-family:Segoe UI;font-size:9pt;color:#17344d}"
                     "h1{font-size:21pt} h2{font-size:15pt} h3{font-size:11pt}"
                     "</style></head><body>" + "".join(content) + "</body></html>")
    with NamedTemporaryFile(dir=Path(path).parent, suffix=".pdf", delete=False) as temp:
        temporary_path = Path(temp.name)
    try:
        printer.setOutputFileName(str(temporary_path))
        document.print(printer)
        with temporary_path.open("rb") as result:
            if result.read(5) != b"%PDF-":
                raise OSError("Qt did not produce a valid PDF file.")
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)
