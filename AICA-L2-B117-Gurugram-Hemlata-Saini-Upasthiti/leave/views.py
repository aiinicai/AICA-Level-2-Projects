"""Screens: leave types, holidays, quotas, intern additions, opening data and leave balances."""
import datetime
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core import excel
from core.audit import audit_reason
from core.dates import fy_label, fy_of, parse_date
from core.permissions import has_right, right_required
from masters.forms import DATE_WIDGET
from masters.models import Employee
from masters.views import xlsx_response

from .balances import balances, ensure_accruals, quota_types
from .calendar import fy_bounds
from .models import (Holiday, InternAccrualRule, LeaveAccrual, LeaveType, OpeningBalance, OpeningCompOff,
                     QuotaDefault, QuotaOverride)

ZERO = Decimal("0")


def _fy_param(request):
    c = request.company
    try:
        return int(request.GET.get("fy") or request.POST.get("fy"))
    except (TypeError, ValueError):
        return fy_of(datetime.date.today(), c.fy_start_month)


def _fy_choices(company):
    now = fy_of(datetime.date.today(), company.fy_start_month)
    return [(y, fy_label(y)) for y in range(now - 2, now + 2)]


def _dec(value, label, allow_negative=False):
    try:
        d = Decimal(str(value or "0").strip() or "0")
    except InvalidOperation:
        raise forms.ValidationError(f"{label}: '{value}' is not a number.")
    if d < 0 and not allow_negative:
        raise forms.ValidationError(f"{label} cannot be negative.")
    return d


# ================================================================ leave types
class LeaveTypeForm(forms.ModelForm):
    class Meta:
        model = LeaveType
        fields = ["code", "name", "has_quota", "is_paid", "is_comp_off", "carry_forward", "keywords", "color", "sort_order", "is_active"]
        widgets = {"keywords": forms.Textarea(attrs={"rows": 6}), "color": forms.TextInput(attrs={"type": "color"})}

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


@right_required("view_data", need_company=False)
def leave_types(request):
    return render(request, "leave/leave_types.html", {"rows": LeaveType.objects.all()})


@right_required("manage_leave_types", need_company=False)
def leave_type_edit(request, pk=None):
    obj = get_object_or_404(LeaveType, pk=pk) if pk else LeaveType()
    form = LeaveTypeForm(request.POST or None, instance=obj)
    if pk:
        form.fields["code"].disabled = True     # codes are stored on attendance; never rename
        form.fields["code"].help_text = "The code can't be changed once created."
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Leave type {obj.code} saved.")
        return redirect("leave_types")
    return render(request, "masters/simple_form.html", {"form": form, "title": f"{'Edit' if pk else 'Add'} leave type", "back": "/leave/types/"})


# ================================================================ holidays
class HolidayForm(forms.ModelForm):
    class Meta:
        model = Holiday
        fields = ["date", "name"]
        widgets = {"date": DATE_WIDGET}

    def __init__(self, *args, company=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        self.fields["date"].input_formats = ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"]

    def clean_date(self):
        d = self.cleaned_data["date"]
        if Holiday.objects.filter(company=self.company, date=d).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"{d:%d-%m-%Y} is already a holiday.")
        return d


@right_required("view_data")
def holiday_list(request):
    c = request.company
    year = int(request.GET.get("year") or datetime.date.today().year)
    rows = Holiday.objects.filter(company=c, date__year=year)
    for h in rows:
        h.weekday = h.date.strftime("%A")
        h.on_weekly_off = h.date.weekday() in c.weekly_off_days
    return render(request, "leave/holidays.html", {"rows": rows, "year": year, "years": range(year - 2, year + 3),
                                                   "form": HolidayForm(company=c)})


@right_required("manage_holidays")
def holiday_edit(request, pk=None):
    obj = get_object_or_404(Holiday, pk=pk, company=request.company) if pk else Holiday(company=request.company)
    form = HolidayForm(request.POST or None, instance=obj, company=request.company)
    if request.method == "POST" and form.is_valid():
        h = form.save()
        messages.success(request, f"Holiday {h.date:%d-%m-%Y} {h.name} saved.")
        return redirect(f"/leave/holidays/?year={h.date.year}")
    return render(request, "masters/simple_form.html", {"form": form, "title": "Holiday", "back": "/leave/holidays/"})


@require_POST
@right_required("manage_holidays")
def holiday_delete(request, pk):
    h = get_object_or_404(Holiday, pk=pk, company=request.company)
    h.delete()
    messages.success(request, f"Holiday {h.date:%d-%m-%Y} removed.")
    return redirect(f"/leave/holidays/?year={h.date.year}")


# ================================================================ quotas
@right_required("view_data")
def quotas(request):
    c = request.company
    fy = _fy_param(request)
    types = quota_types()
    emp_types = [t for t, _ in Employee.TYPES]
    can_edit = has_right(request.user, "edit_opening_leave")
    defaults = {(q.employee_type, q.leave_type_id): q for q in QuotaDefault.objects.filter(company=c, fy=fy)}
    rules = {r.leave_type_id: r for r in InternAccrualRule.objects.filter(company=c, fy=fy)}

    if request.method == "POST":
        if not can_edit:
            messages.error(request, "You do not have the right to edit quotas.")
            return redirect(f"/leave/quotas/?fy={fy}")
        try:
            with transaction.atomic(), audit_reason(request.POST.get("reason", "") or f"Quota settings {fy_label(fy)}"):
                for et in emp_types:
                    for t in types:
                        days = _dec(request.POST.get(f"d_{et}_{t.pk}"), f"{et} {t.code}")
                        q = defaults.get((et, t.pk))
                        if q is None and days == 0:
                            continue
                        q = q or QuotaDefault(company=c, fy=fy, employee_type=et, leave_type=t)
                        if q.pk is None or q.days != days:
                            q.days = days
                            q.save()
                for t in types:
                    days = _dec(request.POST.get(f"a_{t.pk}"), f"Intern monthly {t.code}")
                    r = rules.get(t.pk)
                    if r is None and days == 0:
                        continue
                    r = r or InternAccrualRule(company=c, fy=fy, leave_type=t)
                    if r.pk is None or r.monthly_days != days:
                        r.monthly_days = days
                        r.save()
            messages.success(request, f"Quotas for {fy_label(fy)} saved.")
        except forms.ValidationError as e:
            messages.error(request, " ".join(e.messages))
        return redirect(f"/leave/quotas/?fy={fy}")

    grid = [{"type": et, "cells": [(t, defaults.get((et, t.pk))) for t in types]} for et in emp_types]
    overrides = QuotaOverride.objects.filter(company=c, fy=fy).select_related("employee", "leave_type").order_by("employee__name", "leave_type__sort_order")
    return render(request, "leave/quotas.html", {
        "fy": fy, "fy_label": fy_label(fy), "fys": _fy_choices(c), "types": types, "grid": grid,
        "rules": [(t, rules.get(t.pk)) for t in types], "overrides": overrides, "can_edit": can_edit,
        "employees": Employee.objects.filter(company=c, status="Active").order_by("name"),
    })


@require_POST
@right_required("edit_opening_leave")
def override_save(request):
    c = request.company
    fy = _fy_param(request)
    e = get_object_or_404(Employee, pk=request.POST.get("employee"), company=c)
    t = get_object_or_404(LeaveType, pk=request.POST.get("leave_type"), has_quota=True)
    try:
        days = _dec(request.POST.get("days"), "Days")
    except forms.ValidationError as ex:
        messages.error(request, " ".join(ex.messages))
        return redirect(f"/leave/quotas/?fy={fy}")
    with audit_reason(request.POST.get("reason", "")):
        o, _ = QuotaOverride.objects.get_or_create(company=c, employee=e, fy=fy, leave_type=t, defaults={"days": days})
        if o.days != days:
            o.days = days
            o.save()
    messages.success(request, f"{e.name}: {t.code} quota for {fy_label(fy)} set to {days:g}.")
    return redirect(f"/leave/quotas/?fy={fy}")


@require_POST
@right_required("edit_opening_leave")
def override_delete(request, pk):
    o = get_object_or_404(QuotaOverride, pk=pk, company=request.company)
    with audit_reason(request.POST.get("reason", "")):
        o.delete()
    messages.success(request, f"Override removed; {o.employee.name} now uses the company default.")
    return redirect(f"/leave/quotas/?fy={o.fy}")


# ================================================================ intern additions
@right_required("view_data")
def additions(request):
    c = request.company
    fy = _fy_param(request)
    start, end = fy_bounds(c, fy)
    ensure_accruals(c, min(end, datetime.date.today()))
    rows = LeaveAccrual.objects.filter(company=c, month__gte=start, month__lte=end).select_related("employee", "leave_type").order_by("employee__name", "month", "leave_type__sort_order")
    return render(request, "leave/additions.html", {"rows": rows, "fy": fy, "fy_label": fy_label(fy), "fys": _fy_choices(c),
                                                    "can_edit": has_right(request.user, "edit_opening_leave")})


@require_POST
@right_required("edit_opening_leave")
def addition_edit(request, pk):
    a = get_object_or_404(LeaveAccrual, pk=pk, company=request.company)
    reason = request.POST.get("reason", "").strip()
    if not reason:
        messages.error(request, "Please give a reason for changing an intern addition.")
        return redirect(f"/leave/additions/?fy={fy_of(a.month, request.company.fy_start_month)}")
    try:
        a.days = _dec(request.POST.get("days"), "Days")
    except forms.ValidationError as ex:
        messages.error(request, " ".join(ex.messages))
    else:
        a.source = "manual"
        a.note = reason[:200]
        with audit_reason(reason):
            a.save()
        messages.success(request, f"{a.employee.name} {a.month:%b-%Y} {a.leave_type.code} set to {a.days:g}.")
    return redirect(f"/leave/additions/?fy={fy_of(a.month, request.company.fy_start_month)}")


# ================================================================ opening data
@right_required("view_data")
def opening_list(request):
    c = request.company
    fy = fy_of(c.opening_date, c.fy_start_month)
    types = list(LeaveType.objects.filter(is_active=True))
    data = {}
    for o in OpeningBalance.objects.filter(company=c, fy=fy).select_related("leave_type"):
        data.setdefault(o.employee_id, {})[o.leave_type.code] = o
    co = {o.employee_id: o for o in OpeningCompOff.objects.filter(company=c, fy=fy)}
    emps = Employee.objects.filter(company=c).order_by("name")
    q = request.GET.get("q", "").strip()
    if q:
        emps = emps.filter(name__icontains=q) | emps.filter(employee_id__icontains=q)
    rows = []
    missing = 0
    for e in emps:
        d = data.get(e.pk, {})
        if not d and e.pk not in co:
            if e.status == "Active" and (not e.date_of_joining or e.date_of_joining <= c.opening_date):
                missing += 1
            if request.GET.get("all") != "1":
                continue
        rows.append({"e": e, "cells": [(t, d.get(t.code)) for t in types], "co": co.get(e.pk), "has_data": bool(d) or e.pk in co})
    return render(request, "leave/opening.html", {
        "rows": rows, "types": types, "fy_label": fy_label(fy), "as_of": c.opening_date, "missing": missing,
        "can_edit": has_right(request.user, "edit_opening_leave"), "q": q,
    })


@right_required("edit_opening_leave")
def opening_edit(request, emp_pk):
    c = request.company
    e = get_object_or_404(Employee, pk=emp_pk, company=c)
    fy = fy_of(c.opening_date, c.fy_start_month)
    types = list(LeaveType.objects.filter(is_active=True))
    existing = {o.leave_type_id: o for o in OpeningBalance.objects.filter(employee=e, fy=fy)}
    co = OpeningCompOff.objects.filter(employee=e, fy=fy).first()
    errors = []
    if request.method == "POST":
        reason = request.POST.get("reason", "").strip()
        if not reason:
            errors.append("Please give a reason. Opening data can only be changed with a reason.")
        values = {}
        try:
            for t in types:
                bf = _dec(request.POST.get(f"b_{t.pk}"), f"{t.code} brought forward", allow_negative=True) if t.has_quota else ZERO
                q = _dec(request.POST.get(f"q_{t.pk}"), f"{t.code} opening quota") if t.has_quota else ZERO
                tk = _dec(request.POST.get(f"t_{t.pk}"), f"{t.code} taken") if not t.is_comp_off else ZERO
                values[t.pk] = (bf, q, tk)
            co_vals = (_dec(request.POST.get("co_earned"), "Comp off earned"), _dec(request.POST.get("co_used"), "Comp off used"))
        except forms.ValidationError as ex:
            errors.extend(ex.messages)
        if not errors:
            with transaction.atomic(), audit_reason(reason):
                for t in types:
                    bf, q, tk = values[t.pk]
                    o = existing.get(t.pk)
                    if o is None and bf == 0 and q == 0 and tk == 0:
                        continue
                    o = o or OpeningBalance(company=c, employee=e, fy=fy, leave_type=t, as_of=c.opening_date)
                    if o.pk is None or (o.brought_forward, o.opening_quota, o.taken) != (bf, q, tk):
                        o.brought_forward, o.opening_quota, o.taken, o.as_of = bf, q, tk, c.opening_date
                        o.save()
                if co or any(co_vals):
                    co = co or OpeningCompOff(company=c, employee=e, fy=fy, as_of=c.opening_date)
                    if co.pk is None or (co.earned, co.used) != co_vals:
                        co.earned, co.used = co_vals
                        co.save()
            messages.success(request, f"Opening data for {e.name} saved.")
            return redirect("opening_list")
    rows = [{"t": t, "o": existing.get(t.pk)} for t in types]
    return render(request, "leave/opening_edit.html", {"e": e, "rows": rows, "co": co, "as_of": c.opening_date,
                                                       "fy_label": fy_label(fy), "errors": errors, "post": request.POST})


# ================================================================ balances
@right_required("view_data")
def balance_list(request):
    c = request.company
    try:
        as_of = parse_date(request.GET.get("as_of")) or datetime.date.today()
    except ValueError as e:
        messages.error(request, str(e))
        as_of = datetime.date.today()
    ensure_accruals(c, min(as_of, datetime.date.today()))
    emps = Employee.objects.filter(company=c).select_related("project", "team", "department").order_by("name")
    if request.GET.get("q"):
        q = request.GET["q"]
        emps = emps.filter(name__icontains=q) | emps.filter(employee_id__icontains=q)
    emps = [e for e in emps if e.is_active_on(as_of)]
    types = quota_types()
    bal = balances(c, emps, as_of, types)
    only_negative = request.GET.get("negative") == "1"
    rows = []
    for e in emps:
        b = [bal[e.pk][t.code] for t in types]
        if only_negative and not any(x.remaining < 0 for x in b):
            continue
        rows.append({"e": e, "b": b, "total": sum((x.remaining for x in b), ZERO)})
    if request.GET.get("export"):
        return _balances_xlsx(c, rows, types, as_of, request.user)
    return render(request, "leave/balances.html", {"rows": rows, "types": types, "as_of": as_of,
                                                   "fy_label": fy_label(fy_of(as_of, c.fy_start_month)),
                                                   "only_negative": only_negative, "q": request.GET.get("q", "")})


def _balances_xlsx(c, rows, types, as_of, user):
    wb, ws = excel.new_workbook()
    ws.title = "Leave balances"
    excel.add_title(ws, f"Leave balances – {c.short_name or c.code}", f"As of {as_of:%d-%m-%Y}")
    head = ["Employee ID", "Employee Name", "Type"]
    for t in types:
        head += [f"{t.code} B/F", f"{t.code} Quota", f"{t.code} Added", f"{t.code} Taken", f"{t.code} Remaining"]
    head.append("Total Remaining")
    ws.append([])
    ws.append(head)
    excel.style_header_row(ws, 4, 1, len(head))
    for r in rows:
        line = [r["e"].employee_id, r["e"].name, r["e"].employee_type]
        for b in r["b"]:
            line += [float(b.brought_forward), float(b.quota), float(b.accrued), float(b.taken), float(b.remaining)]
        line.append(float(r["total"]))
        ws.append(line)
        if r["total"] < 0 or any(b.remaining < 0 for b in r["b"]):
            for cell in ws[ws.max_row]:
                cell.fill = excel.ERROR_FILL
    excel.set_widths(ws, [12, 26, 10] + [9] * (4 * len(types)) + [11])
    ws.freeze_panes = "D5"
    excel.add_footer_row(ws, user)
    return xlsx_response(wb, f"Leave_balances_{c.code}_{as_of:%d-%m-%Y}.xlsx")
