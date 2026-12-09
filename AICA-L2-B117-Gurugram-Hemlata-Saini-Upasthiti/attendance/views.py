"""Attendance grid, cell editor, bulk marking and month locks."""
import datetime

from django.contrib import messages
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST

from core.audit import audit_reason
from core.dates import fy_label, fy_of, parse_date
from core.models import AuditLog
from core.permissions import admin_required, has_right, right_required
from leave.balances import balances, ensure_accruals, quota_types
from leave.calendar import DAY_INITIALS, CompanyCalendar, add_months, fy_bounds, month_days
from leave.models import LeaveType
from masters.models import Department, Designation, Employee, Project, Team

from . import services as svc
from .models import EXCEPTIONAL, HOLIDAY, PRESENT, WEEKLY_OFF, AttendanceDay, MonthLock

FIXED_COLORS = {PRESENT: "#15803D", HOLIDAY: "#94A3B8", WEEKLY_OFF: "#CBD5E1", EXCEPTIONAL: "#E11D48"}


def colors():
    c = dict(FIXED_COLORS)
    c.update({t.code: t.color for t in LeaveType.objects.all()})
    return c


def _month(request):
    try:
        y, m = map(int, (request.GET.get("month") or "").split("-"))
        return datetime.date(y, m, 1)
    except ValueError:
        return datetime.date.today().replace(day=1)


FILTERS = [("department", Department), ("project", Project), ("team", Team), ("designation", Designation)]


def filtered_employees(request, start, end):
    """Employees on the rolls at some point in the period, with the grid filters applied."""
    c = request.company
    qs = Employee.objects.filter(company=c).filter(
        Q(date_of_joining__isnull=True) | Q(date_of_joining__lte=end)).filter(
        Q(last_working_day__isnull=True) | Q(last_working_day__gte=start)).exclude(
        status="Inactive", last_working_day__isnull=True)
    f = request.GET
    for key, _m in FILTERS:
        if f.get(key):
            qs = qs.filter(**{f"{key}_id": f[key]})
    for key in ("team_leader", "reporting_manager"):
        if f.get(key):
            qs = qs.filter(**{f"{key}_id": f[key]})
    if f.get("employee_type"):
        qs = qs.filter(employee_type=f["employee_type"])
    if f.get("q"):
        qs = qs.filter(Q(name__icontains=f["q"]) | Q(employee_id__icontains=f["q"]))
    return qs.select_related("designation", "team_leader").order_by("name")


def filter_options(company):
    opts = {key: model.objects.filter(company=company) for key, model in FILTERS}
    opts["team_leader"] = Employee.objects.filter(company=company, team_members__isnull=False).distinct()
    opts["reporting_manager"] = Employee.objects.filter(company=company, reportees__isnull=False).distinct()
    return opts


def cell_view(code_or_entry, default, colmap, active=True):
    """What one grid cell shows: text, CSS style and tooltip."""
    if not active:
        return {"t": "", "s": "", "c": "off", "tip": "Not on the rolls"}
    if isinstance(code_or_entry, AttendanceDay):
        e = code_or_entry
        if e.is_half:
            a, b = colmap.get(e.first_half, "#64748B"), colmap.get(e.second_half, "#64748B")
            return {"t": f"{e.first_half}½", "c": "half",
                    "s": f"background:linear-gradient(135deg,{a}26 50%,{b}26 50%);color:{a}",
                    "tip": f"1st half {e.first_half}, 2nd half {e.second_half}" + (f" · {e.remark}" if e.remark else "")}
        col = colmap.get(e.first_half, "#64748B")
        return {"t": e.first_half, "c": "ex" if e.first_half == EXCEPTIONAL else "",
                "s": f"background:{col}1F;color:{col}", "tip": e.remark or e.get_source_display()}
    if default:
        return {"t": "H" if default in (HOLIDAY, WEEKLY_OFF) else default, "c": "offday", "s": "",
                "tip": "Weekly off" if default == WEEKLY_OFF else "Holiday"}
    return {"t": "", "c": "blank", "s": "", "tip": "Unmarked"}


@right_required("view_data")
def grid(request):
    c = request.company
    first = _month(request)
    days = month_days(first.year, first.month)
    start, end = days[0], days[-1]
    cal = CompanyCalendar(c, start, end)
    emps = list(filtered_employees(request, start, end))
    entries = {(a.employee_id, a.date): a for a in AttendanceDay.objects.filter(company=c, date__gte=start, date__lte=end, employee__in=emps)}
    from feeds.models import DailyUpdate, TimesheetDay
    hours = {(t.employee_id, t.date): t.hours for t in TimesheetDay.objects.filter(company=c, date__range=(start, end), employee__in=emps)}
    updates = set(DailyUpdate.objects.filter(company=c, date__range=(start, end), employee__in=emps).values_list("employee_id", "date"))
    colmap = colors()
    today = datetime.date.today()
    defaults = [cal.default_status(d) for d in days]

    rows, unmarked_total, ex_total = [], 0, 0
    for e in emps:
        cells, p, leave, unmarked = [], 0.0, 0.0, 0
        for d, dflt in zip(days, defaults):
            active = e.is_active_on(d)
            entry = entries.get((e.pk, d))
            cell = cell_view(entry or dflt, dflt, colmap, active)
            cell["d"] = d.isoformat()
            h = hours.get((e.pk, d))
            if h is not None:
                cell["h"] = f"{h:g}"
                cell["tip"] = (cell.get("tip", "") + f" · timesheet {h:g} h").strip(" ·")
            if (e.pk, d) in updates:
                cell["tip"] = (cell.get("tip", "") + " · daily update given").strip(" ·")
            if entry:
                for code, u in entry.units().items():
                    if code == PRESENT:
                        p += u
                    elif code not in (HOLIDAY, WEEKLY_OFF, EXCEPTIONAL):
                        leave += u
                if EXCEPTIONAL in entry.units():
                    ex_total += 1
            elif active and not dflt and d <= today:
                unmarked += 1
            cells.append(cell)
        unmarked_total += unmarked
        rows.append({"e": e, "cells": cells, "p": p, "leave": leave, "unmarked": unmarked})

    head = [{"d": d, "n": d.day, "i": DAY_INITIALS[d.weekday()], "kind": cal.kind(d),
             "title": cal.holidays.get(d, "") or ("Weekly off" if cal.kind(d) == "weekly_off" else ""),
             "today": d == today} for d in days]
    locked = svc.is_locked(c, first)
    return render(request, "attendance/grid.html", {
        "rows": rows, "head": head, "month": first, "prev": add_months(first, -1), "next": add_months(first, 1),
        "locked": locked, "filters": filter_options(c), "f": request.GET, "types": Employee.TYPES,
        "unmarked_total": unmarked_total, "ex_total": ex_total, "legend": _legend(colmap),
        "can_mark": has_right(request.user, "mark_attendance") and (not locked or has_right(request.user, "edit_locked")),
        "query": request.GET.urlencode(),
    })


def _legend(colmap):
    items = [(PRESENT, "Present")] + [(t.code, t.name) for t in LeaveType.objects.filter(is_active=True)] + \
            [(EXCEPTIONAL, "Exceptional"), (HOLIDAY, "Holiday / weekly off")]
    return [{"code": code, "label": label, "color": colmap.get(code, "#64748B")} for code, label in items]


# ---------------------------------------------------------------- one cell
def _cell_context(request, e, day, error="", needs_confirm="", post=None):
    c = request.company
    cal = CompanyCalendar(c, day, day)
    entry = AttendanceDay.objects.filter(employee=e, date=day).select_related("updated_by").first()
    ensure_accruals(c, min(day, datetime.date.today()))
    _, fy_end = fy_bounds(c, fy_of(day, c.fy_start_month))
    bal = balances(c, [e], fy_end).get(e.pk, {})
    history = AuditLog.objects.filter(model="Attendance", object_repr__startswith=f"{e.name} {day:%d-%m-%Y}").select_related("user")[:20]
    locked = svc.is_locked(c, day)
    post = post or {}
    first = post.get("first", entry.first_half if entry else "")
    second = post.get("second", entry.second_half if entry else "")
    return {
        "e": e, "day": day, "entry": entry, "kind": cal.kind(day), "holiday": cal.holidays.get(day, ""),
        "choices": svc.status_choices(), "first": first, "second": second,
        "half": post.get("mode") == "half" if post else bool(entry and entry.is_half),
        "remark": post.get("remark", entry.remark if entry else ""), "reason": post.get("reason", ""),
        "reason_needed": svc.why_reason_needed(c, day, entry), "locked": locked,
        "can_edit": has_right(request.user, "mark_attendance") and (not locked or has_right(request.user, "edit_locked")),
        "balances": [bal[t.code] for t in quota_types() if t.code in bal], "fy_label": fy_label(fy_of(day, c.fy_start_month)),
        "history": history, "error": error, "needs_confirm": needs_confirm, "active": e.is_active_on(day),
        "standup": _standup_lines(e, day),
        "daily": e.daily_updates.filter(date=day).first(),
        "timesheet": e.timesheet_days.filter(date=day).first(),
        "credit": e.comp_off_credits.filter(date=day).first(),
    }


def _standup_lines(e, day):
    """What the confirmed stand-up files said about this person on this day."""
    from standup.models import ImportBatch, StandupRow
    return list(StandupRow.objects.filter(employee=e, post__date=day, post__batch__state=ImportBatch.CONFIRMED)
                .select_related("post", "post__batch").order_by("post__batch__confirmed_at"))


@right_required("view_data")
def cell(request, emp_pk, day):
    c = request.company
    e = get_object_or_404(Employee, pk=emp_pk, company=c)
    try:
        day = datetime.date.fromisoformat(day)
    except ValueError:
        raise Http404
    if request.method == "POST":
        p = request.POST
        first = p.get("first", "") if p.get("action") != "clear" else ""
        second = p.get("second", "") if p.get("mode") == "half" else first
        try:
            res = svc.mark(request.user, e, day, first, second, remark=p.get("remark", ""), reason=p.get("reason", ""),
                           allow_negative=p.get("allow_negative") == "on")
        except svc.NeedsConfirmation as ex:
            ctx = _cell_context(request, e, day, needs_confirm=str(ex), post=p)
            return JsonResponse({"ok": False, "html": render_to_string("attendance/_cell.html", ctx, request)})
        except svc.MarkError as ex:
            ctx = _cell_context(request, e, day, error=str(ex), post=p)
            return JsonResponse({"ok": False, "html": render_to_string("attendance/_cell.html", ctx, request)})
        cal = CompanyCalendar(c, day, day)
        dflt = cal.default_status(day)
        view = cell_view(res.entry or dflt, dflt, colors(), True)
        return JsonResponse({"ok": True, "cell": view, "warnings": res.warnings,
                             "message": f"{e.name}, {day:%d-%m-%Y}: {res.action}."})
    return render(request, "attendance/_cell.html", _cell_context(request, e, day))


# ---------------------------------------------------------------- bulk
@right_required("mark_attendance")
def bulk(request):
    c = request.company
    emps = Employee.objects.filter(company=c, status="Active").order_by("name")
    ctx = {"emps": emps, "choices": svc.status_choices(), "p": request.POST, "result": None,
           "selected": [int(x) for x in request.POST.getlist("employees") if x.isdigit()]}
    if request.method == "POST":
        p = request.POST
        try:
            start, end = parse_date(p.get("start")), parse_date(p.get("end"))
        except ValueError as ex:
            messages.error(request, str(ex))
            return render(request, "attendance/bulk.html", ctx)
        chosen = list(emps.filter(pk__in=ctx["selected"]))
        if not (start and end and chosen and p.get("first")):
            messages.error(request, "Choose at least one employee, the From and To dates and a status.")
        elif end < start or (end - start).days > 366:
            messages.error(request, "The To date must be after the From date, and within a year.")
        else:
            second = p.get("second") if p.get("mode") == "half" else p.get("first")
            done, skipped, errors = svc.bulk_mark(
                request.user, chosen, start, end, p["first"], second, remark=p.get("remark", ""),
                reason=p.get("reason", ""), skip_off_days=p.get("skip_off_days") == "on",
                overwrite=p.get("overwrite") == "on", allow_negative=p.get("allow_negative") == "on")
            ctx["result"] = {"done": done, "skipped": skipped, "errors": errors}
            (messages.warning if errors else messages.success)(
                request, f"{len(done)} day(s) marked, {len(skipped)} skipped, {len(errors)} not allowed.")
    return render(request, "attendance/bulk.html", ctx)


# ---------------------------------------------------------------- month lock
@right_required("view_data")
def locks(request):
    c = request.company
    first = c.tracking_start.replace(day=1)
    last = add_months(datetime.date.today().replace(day=1), 1)
    locked = {(m.year, m.month): m for m in MonthLock.objects.filter(company=c).select_related("locked_by")}
    months = []
    m = first
    while m <= last:
        months.append({"m": m, "lock": locked.get((m.year, m.month))})
        m = add_months(m, 1)
    months.reverse()
    return render(request, "attendance/locks.html", {"months": months})


@require_POST
@admin_required
def lock_toggle(request, year, month):
    c = request.company
    reason = request.POST.get("reason", "").strip()
    lock = MonthLock.objects.filter(company=c, year=year, month=month).first()
    label = datetime.date(year, month, 1).strftime("%B %Y")
    if lock:
        if not reason:
            messages.error(request, "Please give a reason for unlocking a month.")
            return redirect("locks")
        with audit_reason(reason):
            lock.delete()
        messages.success(request, f"{label} unlocked.")
    else:
        with audit_reason(reason or "Month finalised"):
            MonthLock.objects.create(company=c, year=year, month=month, locked_by=request.user)
        messages.success(request, f"{label} locked. Only Admin (or users with the 'edit locked months' right) can change it now.")
    return redirect("locks")
