"""Five-sheet Excel batch report."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core import errors as E
from reporting.error_report import error_rows
from utils.paths import default_reports_dir
from utils.security_utils import excel_safe

BLUE = "1F3A68"
HEAD_FONT = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor=BLUE)
GREEN_FILL = PatternFill("solid", fgColor="D9F2E3")
RED_FILL = PatternFill("solid", fgColor="F9D6D5")
AMBER_FILL = PatternFill("solid", fgColor="FFF1CC")


def _sheet(wb, title, headers, rows, first=False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(headers)
    for r in rows:
        ws.append([excel_safe(v) for v in r])
    for c in ws[1]:
        c.font, c.fill = HEAD_FONT, HEAD_FILL
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions
    for i, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(str(r[i - 1] or "")) for r in rows[:500]]) + 2
        ws.column_dimensions[get_column_letter(i)].width = max(10, min(60, width))
    return ws


def _status_format(ws, col_idx: int):
    if ws.max_row < 2:
        return
    col = get_column_letter(col_idx)
    rng = f"{col}2:{col}{ws.max_row}"
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{E.ST_MOVED}"'], fill=GREEN_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{E.ST_PREVIEW}"'], fill=GREEN_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{E.ST_ERROR}"'], fill=RED_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{E.ST_REVIEW}"'], fill=AMBER_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{E.ST_DUPLICATE}"'], fill=AMBER_FILL))


def write_batch_report(summary, results, recon, db=None, report_dir: Path | None = None) -> Path:
    report_dir = Path(report_dir) if report_dir else default_reports_dir()
    report_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.fromisoformat(summary.started_at)
    path = report_dir / f"SmartFiling_Report_{ts:%Y-%m-%d_%H%M%S}.xlsx"
    n = 1
    while path.exists():
        n += 1
        path = report_dir / f"SmartFiling_Report_{ts:%Y-%m-%d_%H%M%S}_{n}.xlsx"
    wb = Workbook()

    # 1. Summary
    rows = [
        ("Batch ID", summary.batch_id), ("Mode", summary.mode),
        ("Processing start time", summary.started_at), ("Processing completion time", summary.finished_at),
        ("Total clients", summary.total_clients), ("Newly discovered clients", summary.new_clients),
        ("Client index discrepancies", summary.discrepancies), ("Total files detected", summary.total_files),
        ("Successfully renamed and moved", summary.moved), ("Ready to file (preview only)", summary.preview_ready),
        ("Manual review required", summary.review), ("Duplicate documents", summary.duplicates),
        ("Processing errors", summary.errors), ("Unsupported or skipped files", summary.skipped),
        ("Success percentage", f"{summary.success_pct}%"), ("Total processing duration (s)", summary.duration_s),
        ("Batch cancelled", "Yes" if summary.cancelled else "No"),
        ("Totals reconcile", "Yes" if summary.total_files == summary.moved + summary.preview_ready + summary.review
         + summary.duplicates + summary.errors + summary.skipped else "NO - check details"),
    ]
    ws = _sheet(wb, "Processing Summary", ["Item", "Value"], rows, first=True)
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 40

    # 2. Detailed movement
    det_head = ["Serial number", "Batch ID", "Original filename", "Original complete file path", "Identified client",
                "Document category", "Document date", "Financial year", "Month", "Invoice or reference number",
                "Counterparty", "New filename", "Complete destination path", "Processing status", "Recognition score",
                "Identification method", "Identification evidence", "Processing timestamp", "File hash", "Remarks"]
    det = []
    for r in results:
        remarks = "; ".join(x for x in [r.error_desc, r.remarks] + r.warnings if x)
        det.append([r.serial, summary.batch_id, r.original_name, r.path, r.client_name, r.category_label, r.doc_date,
                    r.fy, r.month, r.reference_no, r.counterparty, r.new_name, r.dest_path, r.status, r.score,
                    r.method, " | ".join(r.evidence)[:3000], r.processed_at, r.file_hash, remarks])
    ws = _sheet(wb, "Detailed Movement Report", det_head, det)
    _status_format(ws, 14)

    # 3. Errors
    err_head = ["Original filename", "Original file path", "Error code", "Error category", "Error description",
                "Possible reason", "Suggested corrective action", "Current file location", "Retry status"]
    ws = _sheet(wb, "Error and Exception Report", err_head, error_rows(results))
    if ws.max_row > 1:
        ws.conditional_formatting.add(f"C2:C{ws.max_row}", FormulaRule(formula=['LEN(C2)>0'], fill=RED_FILL))

    # 4. Reconciliation
    rec_head = ["Client ID", "Client name", "Previous folder path", "Current folder path", "Reconciliation status",
                "Discrepancy", "Action taken", "Pending action"]
    rec_rows = []
    if recon is not None:
        codes = {}
        if db is not None:
            codes = {r["id"]: r["client_code"] for r in db.query("SELECT id, client_code FROM clients")}
        for i in recon.items:
            rec_rows.append([codes.get(i.client_id, i.client_id or ""), i.client_name, i.previous_path, i.current_path,
                             i.status, i.discrepancy, i.action_taken, i.pending_action])
    ws = _sheet(wb, "Client Index Reconciliation", rec_head, rec_rows)
    if ws.max_row > 1:
        ws.conditional_formatting.add(f"E2:E{ws.max_row}", CellIsRule(operator="equal", formula=['"OK"'], fill=GREEN_FILL))
        ws.conditional_formatting.add(f"E2:E{ws.max_row}", CellIsRule(operator="notEqual", formula=['"OK"'], fill=AMBER_FILL))

    # 5. Client-wise
    agg = defaultdict(lambda: defaultdict(int))
    done = {E.ST_MOVED, E.ST_PREVIEW}
    for r in results:
        name = r.client_name or "(not identified)"
        if r.status in done:
            key = {"purchase_invoice": "p", "sales_invoice": "s", "bank_statement": "b"}.get(r.category or "")
            if key is None:
                key = {"GST": "g", "Income Tax": "i"}.get(r.group, "o")
            agg[name][key] += 1
            agg[name]["t"] += 1
        else:
            agg[name]["x"] += 1
    cw_rows = [[n, a["p"], a["s"], a["b"], a["g"], a["i"], a["o"], a["x"], a["t"]] for n, a in sorted(agg.items())]
    _sheet(wb, "Client-wise Summary", ["Client name", "Purchase invoices processed", "Sales invoices processed",
                                       "Bank statements processed", "GST documents processed",
                                       "Income tax documents processed", "Other documents processed", "Exceptions",
                                       "Total documents processed"], cw_rows)
    wb.save(path)
    return path
