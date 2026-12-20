"""Saving cases to a local JSON file, CSV import and Excel export."""
from __future__ import annotations

import io
import json
from pathlib import Path
from typing import List

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .core import (HEAD_KEYS, RULES, HEAD_LABELS, Case, case_from_row, compare,
                   refund_shortfall, status, suggested_actions)

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "cases.json"


def load_cases(path: Path = DATA_FILE) -> List[Case]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as fh:
        return [Case.from_dict(d) for d in json.load(fh)]


def save_cases(cases: List[Case], path: Path = DATA_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump([c.to_dict() for c in cases], fh, indent=2)


def cases_from_csv(file_or_path) -> List[Case]:
    df = pd.read_csv(file_or_path, dtype=str).fillna("")
    return [case_from_row(r) for r in df.to_dict(orient="records") if str(r.get("ref", "")).strip()]


def cases_to_csv(cases: List[Case]) -> str:
    rows = []
    for c in cases:
        row = {
            "ref": c.ref, "assessment_year": c.assessment_year, "itr_form": c.itr_form,
            "date_filed": c.date_filed,
            "refund_credited": "" if c.refund_credited is None else c.refund_credited,
            "credit_date": c.credit_date, "refund_interest_received": c.refund_interest_received,
        }
        row.update({f"filed_{k}": c.filed[k] for k in HEAD_KEYS})
        row.update({f"processed_{k}": c.processed[k] for k in HEAD_KEYS})
        rows.append(row)
    return pd.DataFrame(rows).to_csv(index=False)


HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF")
FLAG_FILL = PatternFill("solid", fgColor="FCE4D6")


def _header(ws, row, values):
    for i, v in enumerate(values, 1):
        cell = ws.cell(row=row, column=i, value=v)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")


def _widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def export_workbook(cases: List[Case]) -> bytes:
    """Excel working paper: a summary sheet, one comparison sheet per case and the rule table."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "IntimationCheck - working paper"
    ws["A1"].font = Font(bold=True, size=14)
    _header(ws, 3, ["Client ref", "AY", "ITR", "Filed on", "Status", "Flags",
                    "Refund as filed", "Refund in intimation", "Credited", "Short credit",
                    "Next step"])
    for r, c in enumerate(cases, 4):
        acts = suggested_actions(c)
        ws.append([c.ref, c.assessment_year, c.itr_form, c.date_filed, status(c),
                   sum(1 for d in compare(c) if d.flagged),
                   c.filed["refund"], c.processed["refund"],
                   c.refund_credited if c.refund_credited is not None else "",
                   refund_shortfall(c) or "", acts[0] if acts else "None"])
    _widths(ws, [12, 10, 8, 12, 24, 7, 14, 16, 12, 12, 70])

    for c in cases:
        sh = wb.create_sheet(c.ref[:31] or "case")
        sh["A1"] = f"{c.ref} - AY {c.assessment_year} - {c.itr_form} - Status: {status(c)}"
        sh["A1"].font = Font(bold=True, size=12)
        _header(sh, 3, ["Group", "Head", "As filed", "As processed", "Difference",
                        "Flag", "Likely reason", "Suggested action", "Source to check"])
        for r, d in enumerate(compare(c), 4):
            sh.append([d.group, d.label, d.filed, d.processed, d.difference,
                       "FLAG" if d.flagged else "", d.reason, d.action, d.source])
            if d.flagged:
                for col in range(1, 10):
                    sh.cell(row=r, column=col).fill = FLAG_FILL
        for row in sh.iter_rows(min_row=4, min_col=3, max_col=5):
            for cell in row:
                cell.number_format = "#,##0"
        _widths(sh, [16, 40, 13, 13, 13, 7, 50, 60, 45])

    rs = wb.create_sheet("Rules")
    _header(rs, 1, ["Head", "Likely reason", "Suggested action", "Source"])
    for k, r in RULES.items():
        rs.append([HEAD_LABELS[k], r["reason"], r["action"], r["source"]])
    _widths(rs, [40, 60, 70, 50])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
