"""
Report screens.
  /reports/                    list of reports
  /reports/<code>/             any report from engine.REPORTS, with filters; ?export=xlsx downloads it
  /reports/register/           monthly attendance register (Attendance_format.xlsx layout)
  /reports/compliance-pptx/    monthly PowerPoint compliance report: preview, exclude rows, download
"""
import datetime
import io

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.audit import log_event
from core.dates import parse_date
from core.permissions import has_right, right_required
from leave.calendar import month_start
from masters.models import Department, Designation, Employee, Project, Team

from . import engine, pptx_report, register as reg

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _period(request, default="month"):
    """(start, end, error) from ?start=&end=, default: this month up to today."""
    today = timezone.localdate()
    start = month_start(today)
    end = today
    err = ""
    try:
        start = parse_date(request.GET.get("start")) or start
        end = parse_date(request.GET.get("end")) or end
    except ValueError as ex:
        err = str(ex)
    if end < start:
        start, end, err = end, start, "The end date was before the start date; they were swapped."
    if (end - start).days > 400:
        end, err = start + datetime.timedelta(days=400), "At most about 13 months at a time."
    return start, end, err


def _filter_options(company):
    emps = Employee.objects.filter(company=company).order_by("name")
    leaders = Employee.objects.filter(company=company, team_members__isnull=False).distinct().order_by("name")
    managers = Employee.objects.filter(company=company, reportees__isnull=False).distinct().order_by("name")
    opts = [
        ("department", "Department", Department.objects.filter(company=company)),
        ("project", "Project", Project.objects.filter(company=company)),
        ("team", "Team", Team.objects.filter(company=company)),
        ("team_leader", "Team leader", leaders),
        ("reporting_manager", "Reporting manager", managers),
        ("designation", "Designation", Designation.objects.filter(company=company)),
        ("employee_type", "Employee type", [(t, t) for t, _ in Employee.TYPES]),
        ("employee", "Employee", emps),
    ]
    out = []
    for key, label, items in opts:
        pairs = [(str(o[0]), o[1]) if isinstance(o, tuple) else (str(o.pk), o.name) for o in items]
        out.append((key, label, pairs))
    return out


def _params(request):
    extra = ("group", "month", "half", "min", "show")       # report-specific choices
    return {k: request.GET.get(k, "") for k, _l, _f in engine.FILTERS} | {k: request.GET.get(k, "") for k in extra}


@right_required("view_data")
def index(request):
    groups = {}
    for code, (title, _fn, group) in engine.REPORTS.items():
        if code == "audit" and not has_right(request.user, "view_audit"):
            continue
        groups.setdefault(group, []).append((code, title))
    return render(request, "reports/index.html", {"groups": groups})


@right_required("view_data")
def report(request, code):
    if code not in engine.REPORTS:
        raise Http404
    if code == "audit" and not has_right(request.user, "view_audit"):
        messages.error(request, "You do not have the right to see the audit log.")
        return render(request, "core/403.html", status=403)
    c = request.company
    start, end, err = _period(request)
    if err:
        messages.warning(request, err)
    params = _params(request)
    if code in engine.PERIOD_REPORTS:
        if not params["month"]:
            params["month"] = f"{timezone.localdate():%Y-%m}"
        if code == "missed_fortnight" and params["half"] not in ("first", "second"):
            params["half"] = "first" if timezone.localdate().day <= 15 else "second"
        start, end, _label = engine.period_dates(params | ({"half": "full"} if code == "missed_month" else {}))
    table = engine.run(code, c, start, end, params)
    if request.GET.get("export") == "xlsx":
        return _xlsx(table, c, start, end, request.user, code)
    limit = 2000
    return render(request, "reports/report.html", {
        "code": code, "table": table, "rows": table.rows[:limit], "cut": len(table.rows) > limit,
        "start": start, "end": end, "params": params, "filters": _filter_options(c),
        "title": engine.REPORTS[code][0],
    })


def table_workbook(table, company, start, end, user):
    wb = Workbook()
    ws = wb.active
    ws.title = table.title[:31].replace("/", "-").replace(":", "")
    ws["A1"] = f"{table.title} — {company.name}"
    ws["A1"].font = Font(size=13, bold=True, color="1E2A78")
    ws["A2"] = f"{start:%d-%m-%Y} to {end:%d-%m-%Y}" + (f" · {table.note}" if table.note else "")
    ws["A2"].font = Font(size=9, italic=True, color="64748B")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for i, h in enumerate(table.columns, start=1):
        x = ws.cell(4, i, h)
        x.font = Font(bold=True, color="FFFFFF", size=10)
        x.fill = PatternFill("solid", fgColor="1E2A78")
        x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        x.border = border
    widths = [len(str(h)) + 2 for h in table.columns]
    for r, row in enumerate(table.rows, start=5):
        for i, v in enumerate(row, start=1):
            x = ws.cell(r, i, v)
            x.border = border
            if isinstance(v, datetime.date):
                x.number_format = "DD-MM-YYYY"
                widths[i - 1] = max(widths[i - 1], 11)
            else:
                widths[i - 1] = min(60, max(widths[i - 1], len(str(v or "")) + 1))
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(8, w)
    ws.freeze_panes = "A5"
    if table.rows:
        ws.auto_filter.ref = f"A4:{get_column_letter(len(table.columns))}{4 + len(table.rows)}"
    foot = 6 + len(table.rows)
    who = user.get_full_name() or user.username if user else ""
    ws.cell(foot, 1, f"Generated by Upasthiti{f' for {who}' if who else ''} on {datetime.datetime.now():%d-%m-%Y %H:%M}").font = \
        Font(size=8, italic=True, color="64748B")
    ws.oddFooter.left.text = "Generated by Upasthiti"
    return wb


def _xlsx(table, company, start, end, user, code):
    wb = table_workbook(table, company, start, end, user)
    return _send(wb, f"{company.short_name or company.code}_{code}_{start:%Y%m%d}-{end:%Y%m%d}.xlsx")


def _send(wb, name):
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type=XLSX)
    resp["Content-Disposition"] = f'attachment; filename="{name}"'
    return resp


# ================================================================ register
@right_required("view_data")
def register(request):
    c = request.company
    today = timezone.localdate()
    try:
        y, m = (int(x) for x in (request.GET.get("month") or today.strftime("%Y-%m")).split("-"))
        datetime.date(y, m, 1)
    except ValueError:
        y, m = today.year, today.month
    first = datetime.date(y, m, 1)
    params = _params(request)
    nxt = (first + datetime.timedelta(days=32)).replace(day=1)
    emps = engine.filtered_employees(c, params, first, nxt - datetime.timedelta(days=1))
    data = reg.build(c, y, m, emps)
    if request.GET.get("export") == "xlsx":
        return _send(reg.workbook(c, data, request.user), f"{c.short_name or c.code}_Attendance_{first:%b-%Y}.xlsx")
    prev = (first - datetime.timedelta(days=1)).replace(day=1)
    return render(request, "reports/register.html", {
        "data": data, "month": first, "prev": prev, "next": nxt, "params": params, "filters": _filter_options(c),
        "counts": reg.COUNT_CODES, "quota": reg.QUOTA,
    })


# ================================================================ PowerPoint
@right_required("view_data")
def compliance_pptx(request):
    c = request.company
    src = request.POST if request.method == "POST" else request.GET
    today = timezone.localdate()
    default_start = (month_start(today) - datetime.timedelta(days=1)).replace(day=1)
    try:
        start = parse_date(src.get("start")) or default_start
        end = parse_date(src.get("end")) or (month_start(start + datetime.timedelta(days=32)) - datetime.timedelta(days=1))
    except ValueError as ex:
        messages.error(request, str(ex))
        start, end = default_start, month_start(today) - datetime.timedelta(days=1)
    minimums = {k: src.get(f"min_{k}") or 1 for k, _t, _s in pptx_report.SECTIONS}
    params = {k: src.get(k, "") for k, _l, _f in engine.FILTERS}
    emps = engine.filtered_employees(c, params, start, end)
    sections = pptx_report.compute(c, emps, start, end, minimums)
    if request.method == "POST":
        excluded = []
        for sec in sections:
            for line in sec.lines:
                if src.get(f"x_{sec.key}_{line.employee.pk}") == "on":
                    line.excluded = True
                    line.reason = src.get(f"r_{sec.key}_{line.employee.pk}", "").strip()
                    if not line.reason:
                        messages.error(request, f"Please give a reason for leaving out {line.name} ({sec.title}).")
                        return render(request, "reports/pptx.html", _pptx_ctx(c, sections, start, end, minimums, params))
                    excluded.append(f"{sec.title}: {line.name} ({line.count}) — {line.reason}")
        log_event("report", "PowerPoint compliance report", f"{c.short_name or c.code} {start:%d-%m-%Y}–{end:%d-%m-%Y}",
                  company=c, changes={"Excluded rows": [None, "; ".join(excluded) or "none"]},
                  reason="; ".join(excluded) or "")
        data = pptx_report.build(c, sections, start, end)
        resp = HttpResponse(data, content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation")
        name = f"Time_Sheet_{start.day}{_sfx(start.day)}_{start:%b}_to_{end.day}{_sfx(end.day)}_{end:%b_%y}.pptx"
        resp["Content-Disposition"] = f'attachment; filename="{name}"'
        return resp
    return render(request, "reports/pptx.html", _pptx_ctx(c, sections, start, end, minimums, params))


def _sfx(day):
    return "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")


def _pptx_ctx(c, sections, start, end, minimums, params):
    return {"sections": sections, "start": start, "end": end, "minimums": minimums, "params": params,
            "filters": _filter_options(c), "period": pptx_report.period_label(start, end)}
