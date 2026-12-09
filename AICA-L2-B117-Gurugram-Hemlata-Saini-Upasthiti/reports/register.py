"""
Monthly attendance register: the same layout as sample_data/Attendance_format.xlsx.

Columns (row 4 = group headings, row 5 = sub-headings, data from row 6):
  Sr. No. | Employee ID | Initials | Employee Name | Designation | Reporting Manager | Joining Date |
  Last Working Day | one column per date (day initials SU M TU W TH F SA) |
  Total: P H EL CL SL UL PL CO BL M ML | Total No. of Days | Payable Days | Applicable Work Days |
  Paid Working Days | Added Leaves (This Month) – Interns: EL SL | Total Leaves (FY): EL CL SL M |
  Total Leaves (Current) | Leaves Taken (This Month): EL CL SL M CO | Total Leaves Taken (This Month) |
  Total Leaves Taken (FY): EL CL SL M CO | Total Leaves Taken | Leaves (Unpaid) |
  Remaining Leaves: EL CL SL M | Remaining Leaves (total) | Comp Off

Formulas (as in the sample, but half days count 0.5, so the counts are written as values):
  Total No. of Days     = number of days with any status (H included)
  Payable Days          = sum of all status counts − UL
  Applicable Work Days  = sum of all status counts − H − PL
  Paid Working Days     = P + EL + CL + SL + CO + BL + M + ML
  Total Leaves (FY)     = leave available in the month = Remaining at month end + Taken this month
                          (the sample took this from last month's file; Upasthiti works it out)
  Remaining Leaves      = Total Leaves (FY) − Leaves Taken (This Month)
Weekly offs and holidays show as H. Blank = unmarked. The workbook holds values only (no
links to other files); the totals that are simple sums keep their in-sheet formulas.
"""
from __future__ import annotations

import calendar
import datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

from attendance.models import AttendanceDay
from core.dates import fy_label, fy_of
from feeds.compoff import co_code, ledger
from leave.balances import balances, ensure_accruals
from leave.calendar import fy_bounds
from leave.models import LeaveAccrual, LeaveType, OpeningCompOff

COUNT_CODES = ["P", "H", "EL", "CL", "SL", "UL", "PL", "CO", "BL", "M", "ML"]
QUOTA = ["EL", "CL", "SL", "M"]
DAY_INITIALS = ["M", "TU", "W", "TH", "F", "SA", "SU"]
LONG = {"EL": "Earned Leaves", "CL": "Casual Leaves", "SL": "Sick Leaves", "M": "M", "CO": "Comp Off"}

INDIGO, SAFFRON, MIST = "1E2A78", "F59E0B", "F4F5FA"
THIN = Side(style="thin", color="000000")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FONT = Font(name="Calibri", size=9, bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor=INDIGO)
SUBHEAD_FILL = PatternFill("solid", fgColor="2F3C8F")
CELL_FONT = Font(name="Calibri", size=9)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
H_FILL = PatternFill("solid", fgColor="E5E7EB")
LEAVE_FILL = PatternFill("solid", fgColor="FEF3C7")
BLANK_FILL = PatternFill("solid", fgColor="FEE2E2")


def d(v):
    """Decimal/float → int when whole (so Excel shows 2, not 2.0)."""
    v = float(v or 0)
    return int(v) if v == int(v) else v


def build(company, year, month, employees):
    """Rows (dicts) for the register."""
    first = datetime.date(year, month, 1)
    last = datetime.date(year, month, calendar.monthrange(year, month)[1])
    days = [first + datetime.timedelta(days=i) for i in range(last.day)]
    from leave.calendar import CompanyCalendar
    cal = CompanyCalendar(company, first, last)
    ids = [e.pk for e in employees]
    att = {(a.employee_id, a.date): a for a in AttendanceDay.objects.filter(company=company, employee_id__in=ids,
                                                                          date__range=(first, last))}
    ensure_accruals(company, min(last, datetime.date.today()))
    types = list(LeaveType.objects.filter(code__in=QUOTA))
    bal = balances(company, employees, last, types)
    co = ledger(company, employees, last)
    coc = co_code()
    fy = fy_of(last, company.fy_start_month)
    fy_start, _ = fy_bounds(company, fy)
    added = {}
    for a in LeaveAccrual.objects.filter(company=company, employee_id__in=ids, month=first).select_related("leave_type"):
        added[(a.employee_id, a.leave_type.code)] = added.get((a.employee_id, a.leave_type.code), 0) + a.days
    co_open_used = {o.employee_id: o.used for o in OpeningCompOff.objects.filter(company=company, fy=fy, employee_id__in=ids)}
    co_fy = {}
    for a in AttendanceDay.objects.filter(company=company, employee_id__in=ids, date__range=(max(fy_start, company.tracking_start), last)):
        u = a.units().get(coc, 0)
        if u:
            co_fy[a.employee_id] = co_fy.get(a.employee_id, 0) + u

    rows = []
    for i, e in enumerate(employees, start=1):
        cells, counts = [], {c: 0.0 for c in COUNT_CODES}
        for day in days:
            if not e.is_active_on(day):
                cells.append("")
                continue
            a = att.get((e.pk, day))
            if a:
                label = "H" if a.label in ("H", "WO") else a.label
                for code, u in a.units().items():
                    code = "H" if code == "WO" else ("CO" if code == coc else code)
                    if code in counts:
                        counts[code] += u
            else:
                label = "H" if cal.default_status(day) else ""
                if label:
                    counts["H"] += 1
            cells.append(label)
        total = sum(counts.values())
        today = datetime.date.today()
        css = []                                    # for the on-screen preview only
        for day, v in zip(days, cells):
            if v:
                css.append(v.replace("/", ""))
            elif e.is_active_on(day) and company.tracking_start <= day <= today:
                css.append("blank")
            else:
                css.append("none")
        b = bal[e.pk]
        taken_month = {c: counts[c] for c in QUOTA}
        taken_month["CO"] = counts["CO"]
        remaining = {c: float(b[c].remaining) for c in QUOTA}
        fy_total = {c: remaining[c] + taken_month[c] for c in QUOTA}
        taken_fy = {c: float(b[c].taken) for c in QUOTA}
        taken_fy["CO"] = float(co_open_used.get(e.pk, 0) or 0) + co_fy.get(e.pk, 0)
        rows.append({
            "sr": i, "employee": e, "cells": cells, "counts": counts, "cell_css": list(zip(cells, css)),
            "total_days": sum(1 for c in cells if c), "payable": total - counts["UL"],
            "applicable": total - counts["H"] - counts["PL"],
            "paid": sum(counts[c] for c in ("P", "EL", "CL", "SL", "CO", "BL", "M", "ML")),
            "added": {c: float(added.get((e.pk, c), 0)) if e.is_intern else None for c in ("EL", "SL")},
            "fy_total": fy_total, "current": sum(fy_total.values()),
            "taken_month": taken_month, "taken_month_total": sum(taken_month.values()),
            "taken_fy": taken_fy, "taken_fy_total": sum(taken_fy.values()),
            "unpaid": counts["UL"], "remaining": remaining, "remaining_total": sum(remaining.values()),
            "comp_off": float(co[e.pk].balance),
        })
    heads = [(day.day, DAY_INITIALS[day.weekday()]) for day in days]
    return {"days": days, "heads": heads, "rows": rows, "fy": fy, "first": first, "last": last}


def workbook(company, data, user=None):
    days, rows = data["days"], data["rows"]
    wb = Workbook()
    ws = wb.active
    ws.title = data["first"].strftime("%b.%y")
    nd = len(days)
    c_day = 9                                       # first date column (I)
    c_tot = c_day + nd                              # Total P
    c_after = c_tot + len(COUNT_CODES)              # Total No. of Days
    col = {
        "total_days": c_after, "payable": c_after + 1, "applicable": c_after + 2, "paid": c_after + 3,
        "added": c_after + 4, "fy": c_after + 6, "current": c_after + 10, "tm": c_after + 11, "tm_total": c_after + 16,
        "tf": c_after + 17, "tf_total": c_after + 22, "unpaid": c_after + 23, "rem": c_after + 24, "rem_total": c_after + 28,
        "co": c_after + 29,
    }
    last_col = col["co"]

    # ---- title rows (the sample leaves rows 1–3 for notes; row 3 holds the FY dates)
    ws["A1"] = f"{company.name} — Attendance Register {data['first']:%B %Y}"
    ws["A1"].font = Font(size=13, bold=True, color=INDIGO)
    ws["A2"] = f"FY {fy_label(data['fy'])} · Weekly offs and holidays are shown as H · blank = unmarked"
    ws["A2"].font = Font(size=9, italic=True, color="64748B")
    fy_start, fy_end = fy_bounds(company, data["fy"])
    ws["G3"], ws["H3"] = fy_end + datetime.timedelta(days=1), fy_start
    for c in ("G3", "H3"):
        ws[c].number_format = "DD-MM-YYYY"
        ws[c].font = Font(size=8, color="94A3B8")

    def head(r, c, text, span_cols=1, span_rows=1, fill=HEAD_FILL):
        ws.cell(r, c, text)
        if span_cols > 1 or span_rows > 1:
            ws.merge_cells(start_row=r, start_column=c, end_row=r + span_rows - 1, end_column=c + span_cols - 1)
        for rr in range(r, r + span_rows):
            for cc in range(c, c + span_cols):
                x = ws.cell(rr, cc)
                x.font, x.fill, x.alignment, x.border = HEAD_FONT, fill, CENTER, BORDER

    for i, t in enumerate(["Sr. No.", "Employee ID", "Initials", "Employee Name", "Designation", "Reporting Manager",
                           "Joining Date", "Last Working Day"], start=1):
        head(4, i, t, span_rows=2)
    for i, day in enumerate(days):
        head(4, c_day + i, day.day)
        head(5, c_day + i, DAY_INITIALS[day.weekday()], fill=SUBHEAD_FILL)
    head(4, c_tot, "Total ", span_cols=len(COUNT_CODES))
    for i, code in enumerate(COUNT_CODES):
        head(5, c_tot + i, code, fill=SUBHEAD_FILL)
    head(4, col["total_days"], "Total No. of Days", span_rows=2)
    head(4, col["payable"], "Payable Days", span_rows=2)
    head(4, col["applicable"], "Applicable Work Days", span_rows=2)
    head(4, col["paid"], "Paid Working Days", span_rows=2)
    head(4, col["added"], "Added Leaves (This Month) - For Interns Only", span_cols=2)
    for i, c in enumerate(("EL", "SL")):
        head(5, col["added"] + i, LONG[c], fill=SUBHEAD_FILL)
    # as in the sample, these group headings span EL/CL/SL only; the M (and CO) columns sit beside them
    head(4, col["fy"], f"Total Leaves (FY {data['fy']}-{data['fy'] + 1})", span_cols=3)
    head(4, col["fy"] + 3, "")
    head(4, col["current"], "Total Leaves (Current)", span_rows=2)
    head(4, col["tm"], "Leaves Taken (This Month)", span_cols=3)
    head(4, col["tm"] + 3, "")
    head(4, col["tm"] + 4, "")
    head(4, col["tm_total"], "Total Leaves Taken (This Month)", span_rows=2)
    head(4, col["tf"], "Total Leaves Taken", span_cols=5)
    head(4, col["tf_total"], "Total Leaves Taken", span_rows=2)
    head(4, col["unpaid"], "Leaves (Unpaid)", span_rows=2)
    head(4, col["rem"], "Remaining Leaves", span_cols=3)
    head(4, col["rem"] + 3, "")
    head(4, col["rem_total"], "Remaining \nLeaves", span_rows=2)
    head(4, col["co"], "Comp Off", span_rows=2)
    for i, c in enumerate(QUOTA):
        head(5, col["fy"] + i, LONG[c], fill=SUBHEAD_FILL)
        head(5, col["rem"] + i, LONG[c], fill=SUBHEAD_FILL)
    for i, c in enumerate(QUOTA + ["CO"]):
        head(5, col["tm"] + i, LONG[c], fill=SUBHEAD_FILL)
        head(5, col["tf"] + i, LONG[c], fill=SUBHEAD_FILL)

    # ---- data
    for k, row in enumerate(rows):
        r = 6 + k
        e = row["employee"]
        vals = {1: row["sr"], 2: e.employee_id, 3: e.salutation, 4: e.name + ("*" if e.is_intern else ""),
                5: str(e.designation or ""), 6: e.reporting_manager.name if e.reporting_manager_id else "",
                7: e.date_of_joining, 8: e.last_working_day}
        for c, v in vals.items():
            ws.cell(r, c, v)
        for i, v in enumerate(row["cells"]):
            x = ws.cell(r, c_day + i, v or None)
            x.fill = H_FILL if v == "H" else (BLANK_FILL if not v and days[i] <= datetime.date.today()
                                              and e.is_active_on(days[i]) and days[i] >= company.tracking_start
                                              else (LEAVE_FILL if v and v != "P" else PatternFill()))
        for i, code in enumerate(COUNT_CODES):
            ws.cell(r, c_tot + i, d(row["counts"][code]))
        tot = f"{L(c_tot)}{r}:{L(c_tot + len(COUNT_CODES) - 1)}{r}"
        ref = {code: f"{L(c_tot + i)}{r}" for i, code in enumerate(COUNT_CODES)}
        ws.cell(r, col["total_days"], row["total_days"])
        ws.cell(r, col["payable"], f"=SUM({tot})-{ref['UL']}")
        ws.cell(r, col["applicable"], f"=SUM({tot})-{ref['H']}-{ref['PL']}")
        ws.cell(r, col["paid"], "=" + "+".join(ref[c] for c in ("P", "EL", "CL", "SL", "CO", "BL", "M", "ML")))
        for i, c in enumerate(("EL", "SL")):
            v = row["added"][c]
            ws.cell(r, col["added"] + i, d(v) if v is not None else None)
        for i, c in enumerate(QUOTA):
            ws.cell(r, col["fy"] + i, d(row["fy_total"][c]))
        ws.cell(r, col["current"], f"=SUM({L(col['fy'])}{r}:{L(col['fy'] + 3)}{r})")
        for i, c in enumerate(QUOTA + ["CO"]):
            ws.cell(r, col["tm"] + i, d(row["taken_month"][c]))
            ws.cell(r, col["tf"] + i, d(row["taken_fy"][c]))
        ws.cell(r, col["tm_total"], f"=SUM({L(col['tm'])}{r}:{L(col['tm'] + 4)}{r})")
        ws.cell(r, col["tf_total"], f"=SUM({L(col['tf'])}{r}:{L(col['tf'] + 4)}{r})")
        ws.cell(r, col["unpaid"], f"={ref['UL']}")
        for i, c in enumerate(QUOTA):
            ws.cell(r, col["rem"] + i, f"={L(col['fy'] + i)}{r}-{L(col['tm'] + i)}{r}")
        ws.cell(r, col["rem_total"], f"=SUM({L(col['rem'])}{r}:{L(col['rem'] + 3)}{r})")
        ws.cell(r, col["co"], d(row["comp_off"]))
        for c in range(1, last_col + 1):
            x = ws.cell(r, c)
            x.border, x.font = BORDER, CELL_FONT
            x.alignment = LEFT if c in (4, 5, 6) else CENTER
            if c in (7, 8):
                x.number_format = "DD-MM-YYYY"

    # ---- widths, freeze, print set-up
    widths = {1: 6.5, 2: 10.5, 3: 5.7, 4: 30, 5: 26, 6: 22, 7: 11, 8: 11}
    for c, w in widths.items():
        ws.column_dimensions[L(c)].width = w
    for c in range(c_day, c_tot):
        ws.column_dimensions[L(c)].width = 4.4
    for c in range(c_tot, last_col + 1):
        ws.column_dimensions[L(c)].width = 8.5
    ws.row_dimensions[4].height = 42
    ws.row_dimensions[5].height = 30
    ws.freeze_panes = ws.cell(6, c_day)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    foot = 6 + len(rows) + 1
    who = f" by {user.get_full_name() or user.username}" if user else ""
    ws.cell(foot, 1, f"Generated by Upasthiti{who} on {datetime.datetime.now():%d-%m-%Y %H:%M} · * Marked are interns.").font = \
        Font(size=8, italic=True, color="64748B")
    ws.oddFooter.left.text = "Generated by Upasthiti"
    ws.oddFooter.right.text = "Page &P of &N"
    return wb


def as_number(v):
    return float(v) if isinstance(v, Decimal) else v
