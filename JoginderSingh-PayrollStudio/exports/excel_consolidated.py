"""Consolidated workbook export (XlsxWriter).

Sheets: Consolidated_Data, Month_Summary, Dimension_Summary, Mapping_Used,
Reconciliation, Exceptions, About.

* Indian digit grouping (12,34,56,789) via a conditional number format.
* Month_Summary and the reconciliation's consolidated totals are live SUMIFS
  formulas on Consolidated_Data (cached values are written too, so the file
  shows numbers even before Excel recalculates).
* Totals use SUBTOTAL(109, ...) so they follow AutoFilter selections.
* Written in constant-memory mode so 100,000+ rows stay within RAM.
"""

from __future__ import annotations

import io
from datetime import date, datetime
from typing import Any, Optional

import numpy as np
import pandas as pd
import xlsxwriter
from xlsxwriter.utility import xl_col_to_name, xl_rowcol_to_cell

from core.analytics.summaries import HEADCOUNT, dimension_summary, month_summary, present_in_period
from core.consolidate import ConsolidationResult
from core.log import get_logger
from core.models import FieldRole, FieldType, MeasureGroup

log = get_logger("export.excel")

INR = r"[>=10000000]##\,##\,##\,##0;[>=100000]##\,##\,##0;##,##0"
NAVY, TEAL, GREY = "#14213D", "#0F766E", "#F5F7FA"
DATA = "Consolidated_Data"


class _Fmt:
    def __init__(self, wb: xlsxwriter.Workbook) -> None:
        base = {"font_name": "Calibri", "font_size": 10}
        self.header = wb.add_format({**base, "bold": True, "font_color": "white", "bg_color": NAVY,
                                     "border": 1, "text_wrap": True, "valign": "vcenter"})
        self.title = wb.add_format({**base, "bold": True, "font_size": 14, "font_color": NAVY})
        self.sub = wb.add_format({**base, "italic": True, "font_color": "#64748B"})
        self.text = wb.add_format(base)
        self.bold = wb.add_format({**base, "bold": True})
        self.inr = wb.add_format({**base, "num_format": INR})
        self.inr_bold = wb.add_format({**base, "num_format": INR, "bold": True, "top": 1, "bg_color": GREY})
        self.dec = wb.add_format({**base, "num_format": "#,##0.##"})
        self.int = wb.add_format({**base, "num_format": "0"})
        self.date = wb.add_format({**base, "num_format": "dd-mmm-yyyy"})
        self.month = wb.add_format({**base, "num_format": "mmm-yy"})
        self.month_hdr = wb.add_format({**base, "num_format": "mmm-yy", "bold": True, "font_color": "white",
                                        "bg_color": NAVY, "border": 1, "align": "center"})
        self.total_lbl = wb.add_format({**base, "bold": True, "top": 1, "bg_color": GREY})
        self.na = wb.add_format({**base, "font_color": "#94A3B8", "italic": True, "align": "right"})
        self.ok = wb.add_format({**base, "bold": True, "font_color": "#15803D"})
        self.bad = wb.add_format({**base, "bold": True, "font_color": "#B91C1C"})
        self.group = wb.add_format({**base, "bold": True, "font_color": TEAL})
        self.wrap = wb.add_format({**base, "text_wrap": True, "valign": "top"})


def _py(v: Any) -> Any:
    """Convert pandas/numpy scalars for XlsxWriter (None for blanks)."""
    if v is None:
        return None
    if isinstance(v, (float, np.floating)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.to_pydatetime()
    if v is pd.NaT:
        return None
    return v


def _write(ws, r: int, c: int, v: Any, fmt=None) -> None:
    v = _py(v)
    if v is None:
        ws.write_blank(r, c, None, fmt)
    elif isinstance(v, (datetime, date)):
        ws.write_datetime(r, c, v if isinstance(v, datetime) else datetime(v.year, v.month, v.day), fmt)
    elif isinstance(v, (int, float)):
        ws.write_number(r, c, v, fmt)
    else:
        ws.write_string(r, c, str(v), fmt)


def build_consolidated_workbook(
    result: ConsolidationResult,
    company: str = "",
    target: Optional[str] = None,
) -> bytes:
    """Write the consolidated workbook; returns the bytes (and writes ``target`` if given)."""
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"constant_memory": True, "default_date_format": "dd-mmm-yyyy",
                                   "nan_inf_to_errors": True})
    wb.set_properties({"title": "Consolidated data", "company": company,
                       "comments": "Generated offline by Payroll Consolidation & Analytics Studio"})
    f = _Fmt(wb)
    layout = _sheet_data(wb, f, result)
    _sheet_month_summary(wb, f, result, layout)
    _sheet_dimension_summary(wb, f, result)
    _sheet_frame(wb, f, "Mapping_Used", result.mapping_used, "Mapping used for each field and source",
                 widths={"Field": 26, "Source": 30, "Source column(s)": 30, "Method": 16})
    _sheet_recon(wb, f, result, layout)
    _sheet_exceptions(wb, f, result)
    _sheet_about(wb, f, result, company)
    wb.close()
    data = buf.getvalue()
    if target:
        with open(target, "wb") as fh:
            fh.write(data)
    log.info("Consolidated workbook built: %d rows, %d bytes", len(result.data), len(data))
    return data


# ------------------------------------------------------------- data sheet

def _sheet_data(wb, f: _Fmt, result: ConsolidationResult) -> dict:
    ws = wb.add_worksheet(DATA)
    df = result.data
    cols: list[tuple[str, str, Any]] = [("_period", "Period", f.month), ("_fy", "FY", f.text),
                                        ("_fq", "Quarter", f.text)]
    for fld in result.fields:
        if fld.dtype == FieldType.DATE:
            fmt = f.date
        elif fld.dtype == FieldType.NUMBER:
            fmt = f.dec if fld.group == MeasureGroup.ATTENDANCE else (f.inr if fld.role == FieldRole.MEASURE else f.int)
        else:
            fmt = f.text
        cols.append((fld.id, fld.label, fmt))
    cols += [("_file", "Source file", f.text), ("_sheet", "Sheet", f.text), ("_src_row", "Excel row", f.int)]

    for c, (cid, label, _) in enumerate(cols):
        width = 11 if cid == "_period" else min(max(len(label) + 2, 9), 28)
        if cid == (result.primary_key[0] if result.primary_key else None):
            width = 14
        ws.set_column(c, c, width)
    ws.set_row(0, 30)
    for c, (_, label, _) in enumerate(cols):
        ws.write_string(0, c, label, f.header)
    arrays = [df[cid].to_numpy(dtype=object) if cid in df else np.full(len(df), None) for cid, _, _ in cols]
    fmts = [fmt for _, _, fmt in cols]
    n = len(df)
    for i in range(n):
        r = i + 1
        for c in range(len(cols)):
            _write(ws, r, c, arrays[c][i], fmts[c])
    last = n  # last data row index (0-based)
    total_r = n + 1
    ws.write_string(total_r, 0, "Total (visible rows)", f.total_lbl)
    col_index = {}
    for c, (cid, _, _) in enumerate(cols):
        col_index[cid] = c
        fld = result.field_map.get(cid)
        if fld and fld.role == FieldRole.MEASURE and fld.dtype == FieldType.NUMBER and n:
            rng = f"{xl_col_to_name(c)}2:{xl_col_to_name(c)}{last + 1}"
            ws.write_formula(total_r, c, f"=SUBTOTAL(109,{rng})", f.inr_bold, float(df[cid].fillna(0).sum()))
        elif c > 0:
            ws.write_blank(total_r, c, None, f.total_lbl)
    ws.freeze_panes(1, 3)
    if n:
        ws.autofilter(0, 0, last, len(cols) - 1)
    return {"cols": col_index, "last_row": last + 1}  # Excel 1-based last data row


def _rng(layout: dict, cid: str) -> str:
    c = xl_col_to_name(layout["cols"][cid])
    return f"{DATA}!${c}$2:${c}${max(layout['last_row'], 2)}"


# ------------------------------------------------------------ month summary

def _sheet_month_summary(wb, f: _Fmt, result: ConsolidationResult, layout: dict) -> None:
    ws = wb.add_worksheet("Month_Summary")
    ms = month_summary(result)
    periods = result.periods
    ws.set_column(0, 0, 30)
    ws.set_column(1, 1, 12)
    ws.set_column(2, 2 + len(periods) + 1, 13)
    ws.write_string(0, 0, "Measure", f.header)
    ws.write_string(0, 1, "Group", f.header)
    for j, p in enumerate(periods):
        ws.write_datetime(0, 2 + j, pd.Timestamp(p).to_pydatetime(), f.month_hdr)
    tc, ac = 2 + len(periods), 3 + len(periods)
    ws.write_string(0, tc, "Total", f.header)
    ws.write_string(0, ac, "Monthly average", f.header)
    ws.freeze_panes(1, 2)
    first_c, last_c = xl_col_to_name(2), xl_col_to_name(1 + len(periods))
    rows = [(HEADCOUNT, None)] + [(fld.id, fld) for fld in result.measures()]
    for i, (rid, fld) in enumerate(rows):
        r = i + 1
        ws.write_string(r, 0, "Headcount (distinct keys)" if fld is None else fld.label,
                        f.bold if fld is None else f.text)
        ws.write_string(r, 1, "" if fld is None else (fld.group.value if fld.group else ""), f.group)
        for j, p in enumerate(periods):
            val = ms.iloc[i, j]
            if fld is None:
                ws.write_number(r, 2 + j, float(val), f.int)
            elif not present_in_period(result, rid, p):
                ws.write_string(r, 2 + j, "not in file", f.na)
            else:
                hdr = xl_rowcol_to_cell(0, 2 + j, row_abs=True)
                formula = f"=SUMIFS({_rng(layout, rid)},{_rng(layout, '_period')},{hdr})"
                ws.write_formula(r, 2 + j, formula, f.inr, float(val))
        row_vals = [v for v in ms.iloc[i].tolist() if pd.notna(v)]
        span = f"{first_c}{r + 1}:{last_c}{r + 1}"
        additive = fld is not None and fld.group != MeasureGroup.RATE
        if additive:
            ws.write_formula(r, tc, f"=SUM({span})", f.inr_bold, float(sum(row_vals)))
        else:
            ws.write_string(r, tc, "not additive", f.na)
        avg = float(np.mean(row_vals)) if row_vals else 0.0
        ws.write_formula(r, ac, f"=IFERROR(AVERAGE({span}),0)", f.int if fld is None else f.inr, avg)
    note_r = len(rows) + 2
    ws.write_string(note_r, 0, "Headcount = distinct primary keys per month; it is not added across months. "
                               "Rate fields are monthly rates and are averaged, not added. "
                               "'not in file' = column absent that month (counted as 0 in totals).", f.sub)


# -------------------------------------------------------- dimension summary

def _sheet_dimension_summary(wb, f: _Fmt, result: ConsolidationResult) -> None:
    ws = wb.add_worksheet("Dimension_Summary")
    from core.config import load_profile  # noqa: WPS433 - profile lookups only

    try:
        prof = load_profile(result.profile_name)
        dims = [d for d in prof.summary_dimensions if d in result.field_map] or None
        key_ms = [m for m in prof.key_measures if m in result.field_map] or None
    except Exception:  # noqa: BLE001 - generic profile or deleted profile
        dims, key_ms = None, None
    ms = key_ms or [x.id for x in result.measures()][:8]
    ds = dimension_summary(result, dims, ms)
    headers = ["Dimension", "Value", "Period", HEADCOUNT] + [result.label(m) for m in ms]
    ws.set_column(0, 0, 16)
    ws.set_column(1, 1, 30)
    ws.set_column(2, 2, 10)
    ws.set_column(3, 3 + len(ms), 15)
    for c, h in enumerate(headers):
        ws.write_string(0, c, h, f.header)
    for i, row in enumerate(ds.itertuples(index=False)):
        r = i + 1
        ws.write_string(r, 0, str(row[0]), f.text)
        ws.write_string(r, 1, str(row[1]), f.text)
        _write(ws, r, 2, row[2], f.month)
        _write(ws, r, 3, row[3], f.int)
        for k in range(len(ms)):
            _write(ws, r, 4 + k, row[4 + k], f.inr)
    n = len(ds)
    tr = n + 1
    ws.write_string(tr, 0, "Total (visible rows)", f.total_lbl)
    for c in range(1, 4):
        ws.write_blank(tr, c, None, f.total_lbl)
    for k, m in enumerate(ms):
        c = 4 + k
        col = xl_col_to_name(c)
        ws.write_formula(tr, c, f"=SUBTOTAL(109,{col}2:{col}{max(n, 1) + 1})", f.inr_bold,
                         float(ds[m].sum()) if n else 0.0)
    ws.freeze_panes(1, 2)
    if n:
        ws.autofilter(0, 0, n, len(headers) - 1)
    ws.write_string(tr + 2, 0, "Filter one Dimension (and Period) to read totals; headcount is not summed.", f.sub)


# --------------------------------------------------------------- generic

def _sheet_frame(wb, f: _Fmt, name: str, df: pd.DataFrame, title: str,
                 widths: Optional[dict[str, int]] = None, money: tuple[str, ...] = ()) -> Any:
    ws = wb.add_worksheet(name)
    widths = widths or {}
    for c, col in enumerate(df.columns):
        ws.set_column(c, c, widths.get(col, min(max(len(str(col)) + 2, 10), 40)))
        ws.write_string(0, c, str(col), f.header)
    for i, row in enumerate(df.itertuples(index=False)):
        for c, v in enumerate(row):
            fmt = f.inr if df.columns[c] in money else (f.date if isinstance(v, (pd.Timestamp, datetime)) else f.text)
            _write(ws, i + 1, c, v, fmt)
    ws.freeze_panes(1, 0)
    if len(df):
        ws.autofilter(0, 0, len(df), len(df.columns) - 1)
    return ws


# --------------------------------------------------------- reconciliation

def _sheet_recon(wb, f: _Fmt, result: ConsolidationResult, layout: dict) -> None:
    ws = wb.add_worksheet("Reconciliation")
    rr, rt = result.recon_rows, result.recon_totals
    ws.set_column(0, 0, 10)
    ws.set_column(1, 1, 28)
    ws.set_column(2, 2, 26)
    ws.set_column(3, 10, 17)
    ws.write_string(0, 0, "Reconciliation: source files vs consolidated data", f.title)
    status_ok = result.recon_ok
    ws.write_string(1, 0, "Overall status: " + ("OK - every difference is zero" if status_ok
                                                  else "CHECK - differences found"), f.ok if status_ok else f.bad)

    # row counts
    r0 = 3
    ws.write_string(r0, 0, "1. Row counts", f.group)
    hdr = ["Period", "File", "Sheet", "Rows below header", "Excluded at import", "Rows loaded",
           "Rows consolidated", "Difference", "Distinct keys"]
    for c, h in enumerate(hdr):
        ws.write_string(r0 + 1, c, h, f.header)
    for i, row in enumerate(rr.itertuples(index=False)):
        r = r0 + 2 + i
        for c in range(3):
            ws.write_string(r, c, str(row[c]), f.text)
        for c in (3, 4, 5, 8):
            ws.write_number(r, c, float(row[c]), f.int)
        frm = (f"=COUNTIFS({_rng(layout, '_file')},{xl_rowcol_to_cell(r, 1)},"
               f"{_rng(layout, '_sheet')},{xl_rowcol_to_cell(r, 2)})")
        ws.write_formula(r, 6, frm, f.int, float(row[6]))
        ws.write_formula(r, 7, f"={xl_rowcol_to_cell(r, 5)}-{xl_rowcol_to_cell(r, 6)}", f.int, float(row[7]))

    # control totals
    r1 = r0 + 3 + len(rr)
    ws.write_string(r1, 0, "2. Control totals by field", f.group)
    hdr2 = ["Period", "File", "Sheet", "Field", "Source total", "Consolidated total", "Difference",
            "Status", "File's own total row", "Diff vs file total"]
    for c, h in enumerate(hdr2):
        ws.write_string(r1 + 1, c, h, f.header)
    label_to_id = {x.label: x.id for x in result.fields}
    for i, row in enumerate(rt.to_dict("records")):
        r = r1 + 2 + i
        for c, k in enumerate(("Period", "File", "Sheet", "Field")):
            ws.write_string(r, c, str(row[k]), f.text)
        ws.write_number(r, 4, float(row["Source total"]), f.inr)
        fid = label_to_id.get(row["Field"])
        frm = (f"=SUMIFS({_rng(layout, fid)},{_rng(layout, '_file')},{xl_rowcol_to_cell(r, 1)},"
               f"{_rng(layout, '_sheet')},{xl_rowcol_to_cell(r, 2)})")
        ws.write_formula(r, 5, frm, f.inr, float(row["Consolidated total"]))
        diff = float(row["Difference"])
        ws.write_formula(r, 6, f"=ROUND({xl_rowcol_to_cell(r, 5)}-{xl_rowcol_to_cell(r, 4)},2)", f.inr, diff)
        ok = abs(diff) < 0.005
        ws.write_formula(r, 7, f'=IF(ABS({xl_rowcol_to_cell(r, 6)})<0.005,"OK","CHECK")',
                         f.ok if ok else f.bad, "OK" if ok else "CHECK")
        ft = row["File's own total row"]
        if ft is not None and pd.notna(ft):
            ws.write_number(r, 8, float(ft), f.inr)
            ws.write_formula(r, 9, f"=ROUND({xl_rowcol_to_cell(r, 5)}-{xl_rowcol_to_cell(r, 8)},2)",
                             f.inr, float(row["Diff vs file total"]))
        else:
            ws.write_string(r, 8, "no total row", f.na)
            ws.write_blank(r, 9, None, f.text)
    ws.freeze_panes(2, 0)


# ---------------------------------------------------------------- exceptions

def _sheet_exceptions(wb, f: _Fmt, result: ConsolidationResult) -> None:
    exc = result.exceptions.rename(columns={
        "severity": "Severity", "check": "Check", "period": "Period", "file": "File", "sheet": "Sheet",
        "excel_row": "Excel row", "key": "Key", "name": "Name", "field": "Field", "value": "Value",
        "expected": "Expected", "actual": "Actual", "difference": "Difference", "message": "Message",
    })
    _sheet_frame(wb, f, "Exceptions", exc, "Exceptions",
                 widths={"Check": 30, "File": 24, "Message": 50, "Name": 20},
                 money=("Expected", "Actual", "Difference"))


def _sheet_about(wb, f: _Fmt, result: ConsolidationResult, company: str) -> None:
    ws = wb.add_worksheet("About")
    ws.set_column(0, 0, 28)
    ws.set_column(1, 1, 90)
    lines = [
        ("Company", company or "-"),
        ("Generated", result.run_at.strftime("%d-%b-%Y %H:%M")),
        ("Profile", result.profile_name),
        ("Primary key", " + ".join(result.label(k) for k in result.primary_key) or "(none)"),
        ("Sources", f"{len(result.sources)} file/sheet(s): " + ", ".join(result.sources["label"])),
        ("Rows", f"{len(result.data):,}"),
        ("Errors / warnings", f"{result.count('error')} / {result.count('warning')}"),
        ("Reconciliation", "OK" if result.recon_ok else "CHECK"),
        ("Amount tolerance", f"Rs {result.rules.amount_tolerance:g}"),
        ("Number format", "Indian grouping (12,34,567). Negative amounts above 1 lakh show western grouping."),
        ("Not in file", "A blank in Consolidated_Data where the column was absent that month; 0 in totals."),
        ("Masking", "Bank account numbers are masked (last 4 digits) at consolidation."),
    ]
    ws.write_string(0, 0, "About this workbook", f.title)
    for i, (k, v) in enumerate(lines):
        ws.write_string(i + 2, 0, k, f.bold)
        ws.write_string(i + 2, 1, v, f.wrap)
