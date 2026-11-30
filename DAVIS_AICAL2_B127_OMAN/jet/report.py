"""Excel working paper and CSV export."""
from __future__ import annotations

import io

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .engine import Results

EXCEL_MAX_DATA_ROWS = 1_048_575
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(bold=True, color="FFFFFF")
RISK_FILL = {"High": PatternFill("solid", fgColor="F4B6B6"),
             "Medium": PatternFill("solid", fgColor="FCE4A8"),
             "Low": PatternFill("solid", fgColor="DDEBF7")}
INPUT_FILL = PatternFill("solid", fgColor="FFF9E5")


def _put(ws, row, col, value):
    """Write a value safely. Ledger text is untrusted: it must never become a formula."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        value = None
    elif isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    elif hasattr(value, "item"):
        value = value.item()
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)[:32767]
    cell = ws.cell(row=row, column=col, value=value)
    if isinstance(value, str):
        cell.data_type = "s"
    return cell


def _table(ws, df: pd.DataFrame, start_row=1, money=(), widths=None, wrap=(), limit=EXCEL_MAX_DATA_ROWS,
           decimals=2):
    shown = df.head(limit - start_row + 1)
    for j, name in enumerate(shown.columns, 1):
        c = _put(ws, start_row, j, str(name).replace("_", " ").capitalize())
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(vertical="center", wrap_text=True)
        width = (widths or {}).get(name, 16)
        ws.column_dimensions[get_column_letter(j)].width = width
    number_format = "#,##0" + ("." + "0" * decimals if decimals else "")
    names = list(shown.columns)
    for i, record in enumerate(shown.itertuples(index=False, name=None), start_row + 1):
        for j, value in enumerate(record, 1):
            c = _put(ws, i, j, value)
            name = names[j - 1]
            if name in money:
                c.number_format = number_format
            elif name.endswith("_date"):
                c.number_format = "dd-mmm-yyyy"
            if name in wrap:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    if len(shown) < len(df):
        ws.title = ws.title[:20] + " (truncated)"
    return start_row + len(shown)


def _title(ws, text):
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=14, color="1F3864")


def to_excel(r: Results) -> bytes:
    led, s = r.ledger, r.settings
    scale, dec = 10**led.decimals, led.decimals
    money_fmt = "#,##0" + ("." + "0" * dec if dec else "")
    wb = Workbook()

    ws = wb.active
    ws.title = "Summary"
    _title(ws, f"Journal Entry Testing Working Paper: {s.entity_name}")
    ws["A1"].data_type = "s"
    counts = r.flagged["risk"].value_counts()
    facts = [
        ("Status", "INCOMPLETE - one or more tests failed; see Tests sheet" if r.incomplete else "All enabled tests completed or reported as not run"),
        ("Source file", led.file_name), ("File SHA-256", led.file_hash), ("Run at", r.run_at),
        ("Tool version", r.version), ("Currency", s.currency),
        ("Period covered", f"{led.stats['first_date']} to {led.stats['last_date']}"),
        ("Rows in file", led.stats["rows_in_file"]), ("Lines tested", led.stats["lines_tested"]),
        ("Lines excluded", led.stats["lines_excluded"]), ("Journal entries", led.stats["entries"]),
        ("Total debits", led.stats["total_debit"] / scale), ("Total credits", led.stats["total_credit"] / scale),
        ("Entries flagged", len(r.flagged)), ("High risk", int(counts.get("High", 0))),
        ("Medium risk", int(counts.get("Medium", 0))), ("Low risk", int(counts.get("Low", 0))),
    ]
    row = 3
    for label, value in facts:
        _put(ws, row, 1, label).font = Font(bold=True)
        c = _put(ws, row, 2, value)
        c.alignment = Alignment(horizontal="left", wrap_text=True)
        if label.startswith("Total"):
            c.number_format = money_fmt
        row += 1
    row += 1
    for label, result, note in r.control_checks:
        _put(ws, row, 1, label).font = Font(bold=True)
        _put(ws, row, 2, f"{result}: {note}")
        row += 1
    row += 1
    for label in ("Prepared by / date", "Reviewed by / date", "Overall conclusion"):
        _put(ws, row, 1, label).font = Font(bold=True)
        ws.cell(row=row, column=2).fill = INPUT_FILL
        row += 1
    _put(ws, row + 1, 1, "An exception is an item for follow-up. It is not by itself evidence of error or fraud, "
                         "and an unflagged entry is not thereby shown to be correct.").font = Font(italic=True)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 30, 80

    ws = wb.create_sheet("Tests")
    _table(ws, r.tests, widths={"code": 8, "test": 30, "status": 12, "exceptions": 12, "weight": 8,
                                "rationale": 70, "note": 50}, wrap=("rationale", "note"))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    ws = wb.create_sheet("Flagged_Entries")
    flagged = r.flagged.copy()
    for col in ("auditor_conclusion", "evidence_reference", "auditor_comments"):
        flagged[col] = ""
    last = _table(ws, flagged, money=("amount",), wrap=("reasons",), decimals=dec,
                  widths={"entry_id": 16, "risk": 9, "score": 7, "tests_failed": 8, "codes": 18,
                          "reasons": 70, "line_count": 8, "description": 40,
                          "auditor_conclusion": 22, "evidence_reference": 20, "auditor_comments": 40})
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    if len(flagged):
        for i, risk in enumerate(flagged["risk"].head(last - 1), 2):
            ws.cell(row=i, column=2).fill = RISK_FILL[risk]
        first_input = list(flagged.columns).index("auditor_conclusion") + 1
        for j in range(first_input, first_input + 3):
            for i in range(2, min(last, 20001) + 1):
                ws.cell(row=i, column=j).fill = INPUT_FILL
        dv = DataValidation(type="list", allow_blank=True,
                            formula1='"Satisfactory,Exception - error,Exception - control,Escalate"')
        ws.add_data_validation(dv)
        letter = get_column_letter(first_input)
        dv.add(f"{letter}2:{letter}{last}")

    ws = wb.create_sheet("Exception_Details")
    _table(ws, r.details, widths={"entry_id": 16, "code": 8, "test": 30, "weight": 8, "reason": 100})
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    ws = wb.create_sheet("Flagged_Lines")
    lines = led.lines[led.lines["entry_id"].isin(set(r.flagged["entry_id"]))]
    lines = lines.sort_values(["entry_id", "row_no"], kind="stable").copy()
    lines["debit"] = lines["net"].clip(lower=0) / scale
    lines["credit"] = (-lines["net"]).clip(lower=0) / scale
    lines = lines[["row_no", "entry_id", "posting_date", "entry_date", "account_code", "account_name",
                   "debit", "credit", "description", "user", "approver", "source"]]
    _table(ws, lines, money=("debit", "credit"), decimals=dec, widths={"description": 50, "account_name": 30})
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    ws = wb.create_sheet("Follow_up_Sample")
    sample = r.sample.copy()
    for col in ("document_checked", "result", "comments"):
        sample[col] = ""
    end = _table(ws, sample, money=("amount",), decimals=dec,
                 widths={"selection_basis": 40, "description": 45, "comments": 40})
    for i in range(2, end + 1):
        for j in range(len(r.sample.columns) + 1, len(sample.columns) + 1):
            ws.cell(row=i, column=j).fill = INPUT_FILL
    ws.freeze_panes = "A2"

    ws = wb.create_sheet("Benford")
    end = _table(ws, r.benford, money=("observed_pct", "expected_pct", "difference_pct"))
    _put(ws, end + 2, 1, r.benford_note)
    chart = BarChart()
    chart.title, chart.y_axis.title, chart.x_axis.title = "First-digit distribution", "%", "Digit"
    chart.add_data(Reference(ws, min_col=3, max_col=4, min_row=1, max_row=10), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=10))
    chart.x_axis.delete = chart.y_axis.delete = False
    chart.width, chart.height = 22, 10
    ws.add_chart(chart, "H2")

    ws = wb.create_sheet("Data_Quality")
    rows = [("Warning", w) for w in led.warnings] or [("Warning", "None")]
    rows += [("Column mapping", f"{k} <- {v}") for k, v in led.mapping.items()]
    end = _table(ws, pd.DataFrame(rows, columns=["type", "detail"]), widths={"type": 20, "detail": 110},
                 wrap=("detail",))
    if len(led.excluded):
        _put(ws, end + 2, 1, "EXCLUDED ROWS (not tested)").font = Font(bold=True)
        _table(ws, led.excluded, start_row=end + 3, widths={"type": 20, "detail": 110})
        ws.column_dimensions["B"].width = 110

    if r.reconciliation is not None:
        ws = wb.create_sheet("TB_Reconciliation")
        _table(ws, r.reconciliation, money=("opening", "movement", "closing", "difference"), decimals=dec)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    ws = wb.create_sheet("Settings")
    values = [(k, ", ".join(map(str, v)) if isinstance(v, list) else str(v)) for k, v in s.to_dict().items()]
    _table(ws, pd.DataFrame(values, columns=["setting", "value"]), widths={"setting": 30, "value": 100},
           wrap=("value",))

    if r.commentary:
        ws = wb.create_sheet("Commentary", 1)
        _title(ws, r.commentary_source)
        for i, line in enumerate(r.commentary.splitlines(), 3):
            _put(ws, i, 1, line).alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions["A"].width = 120

    for sheet in wb.worksheets:
        sheet.sheet_view.zoomScale = 90
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def to_csv(df: pd.DataFrame) -> bytes:
    """CSV that is safe to open in a spreadsheet (neutralises formula-like text)."""
    safe = df.copy()
    for col in safe.columns:
        safe[col] = safe[col].map(lambda v: "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v)
    return safe.to_csv(index=False).encode("utf-8-sig")
