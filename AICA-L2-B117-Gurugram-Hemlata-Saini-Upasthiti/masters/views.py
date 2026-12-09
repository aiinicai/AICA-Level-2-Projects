"""Screens for companies, employees, lookup lists, aliases and Excel imports."""
import datetime
import shutil
import uuid
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import ProtectedError, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.audit import audit_reason, log_event
from core.permissions import has_right, right_required

from .forms import (LOOKUP_MODELS, AliasForm, CompanyForm, EmployeeForm, ImportUploadForm,
                    lookup_form_class)
from .importers import LOOKUPS, importer_for
from .importing import ImportFileError
from .models import Company, Employee, EmployeeAlias

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def xlsx_response(wb, filename):
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type=XLSX)
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


# ================================================================ companies
@right_required("view_data", need_company=False)
def company_list(request):
    if request.user.is_superuser:
        companies = Company.objects.all()
    else:
        companies = Company.objects.filter(user_access__user=request.user)
    return render(request, "masters/company_list.html", {"rows": companies})


@right_required("edit_masters", need_company=False)
def company_edit(request, pk=None):
    obj = get_object_or_404(Company, pk=pk) if pk else Company()
    if pk and not request.user.is_superuser and not obj.user_access.filter(user=request.user).exists():
        raise Http404
    form = CompanyForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        with audit_reason(form.cleaned_data.get("reason", "")):
            company = form.save()
        if not pk and not request.user.is_superuser:
            from core.models import UserCompanyAccess
            UserCompanyAccess.objects.get_or_create(user=request.user, company=company)
        messages.success(request, f"Company {company.code} saved.")
        return redirect("company_list")
    return render(request, "masters/company_form.html", {"form": form, "obj": obj})


@right_required("view_data", need_company=False)
def company_detail(request, pk):
    obj = get_object_or_404(Company, pk=pk)
    if not request.user.is_superuser and not obj.user_access.filter(user=request.user).exists():
        raise Http404
    return render(request, "masters/company_detail.html", {"obj": obj})


# ================================================================ lookup lists
LOOKUP_TITLES = {"department": "Departments", "project": "Projects", "team": "Teams", "designation": "Designations"}


@right_required("view_data")
def lookup_list(request, kind):
    if kind not in LOOKUP_MODELS:
        raise Http404
    model = LOOKUP_MODELS[kind]
    rows = model.objects.filter(company=request.company)
    counts = {}
    for e in Employee.objects.filter(company=request.company).values(f"{kind}_id"):
        counts[e[f"{kind}_id"]] = counts.get(e[f"{kind}_id"], 0) + 1
    for r in rows:
        r.n_employees = counts.get(r.pk, 0)
    return render(request, "masters/lookup_list.html", {
        "rows": rows, "kind": kind, "title": LOOKUP_TITLES[kind], "kinds": LOOKUP_TITLES})


@right_required("edit_masters")
def lookup_edit(request, kind, pk=None):
    if kind not in LOOKUP_MODELS:
        raise Http404
    model = LOOKUP_MODELS[kind]
    obj = get_object_or_404(model, pk=pk, company=request.company) if pk else model(company=request.company)
    form = lookup_form_class(kind)(request.POST or None, instance=obj, company=request.company)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"'{obj.name}' saved.")
        return redirect("lookup_list", kind=kind)
    return render(request, "masters/simple_form.html", {
        "form": form, "title": f"{'Edit' if pk else 'Add'} {LOOKUP_TITLES[kind][:-1].lower()}",
        "back": f"/masters/lists/{kind}/"})


@require_POST
@right_required("edit_masters")
def lookup_delete(request, kind, pk):
    model = LOOKUP_MODELS[kind]
    obj = get_object_or_404(model, pk=pk, company=request.company)
    try:
        obj.delete()
        messages.success(request, f"'{obj.name}' deleted.")
    except ProtectedError:
        messages.error(request, f"'{obj.name}' is used by employees, so it can't be deleted. Mark it inactive instead.")
    return redirect("lookup_list", kind=kind)


# ================================================================ employees
@right_required("view_data")
def employee_list(request):
    qs = Employee.objects.filter(company=request.company).select_related(
        "department", "project", "team", "designation", "team_leader", "reporting_manager")
    f = request.GET
    q = f.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(employee_id__icontains=q) | Q(email__icontains=q) | Q(aliases__alias__icontains=q)).distinct()
    for key in ("department", "project", "team", "designation", "team_leader", "reporting_manager"):
        if f.get(key):
            qs = qs.filter(**{f"{key}_id": f.get(key)})
    if f.get("employee_type"):
        qs = qs.filter(employee_type=f["employee_type"])
    status = f.get("status", "Active")
    if status:
        qs = qs.filter(status=status)
    if f.get("export"):
        return xlsx_response(employee_workbook(qs, request), f"Employees_{request.company.code}.xlsx")
    page = Paginator(qs, 50).get_page(f.get("page"))
    c = request.company
    leaders = Employee.objects.filter(company=c, team_members__isnull=False).distinct()
    managers = Employee.objects.filter(company=c, reportees__isnull=False).distinct()
    return render(request, "masters/employee_list.html", {
        "page": page, "total": qs.count(), "f": f, "status": status,
        "filters": {
            "department": c.department_set.all(), "project": c.project_set.all(), "team": c.team_set.all(),
            "designation": c.designation_set.all(), "team_leader": leaders, "reporting_manager": managers,
        },
        "types": Employee.TYPES,
    })


def employee_workbook(qs, request):
    from .importers import EmployeeImporter
    imp = EmployeeImporter(request.company, request.user)
    wb = imp.template_workbook()
    ws = wb.worksheets[0]
    for e in qs.prefetch_related("other_projects"):
        projects = "/".join(([e.project.name] if e.project else []) + [p.name for p in e.other_projects.all()])
        ws.append([
            request.company.code, e.employee_id, e.salutation, e.name, e.get_gender_display() if e.gender else "",
            e.employee_type, str(e.department or ""), e.sub_department, projects,
            e.project.full_name if e.project else "", str(e.team or ""), str(e.designation or ""),
            e.team_leader.employee_id if e.team_leader else "", e.reporting_manager.employee_id if e.reporting_manager else "",
            e.email, e.date_of_joining, e.last_working_day, e.status, e.date_of_birth, e.father_name, e.pan,
            e.address, e.mobile, e.remarks,
        ])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, datetime.date):
                cell.number_format = "DD-MM-YYYY"
    return wb


@right_required("view_data")
def employee_detail(request, pk):
    e = get_object_or_404(Employee.objects.select_related("department", "project", "team", "designation",
                                                          "team_leader", "reporting_manager"),
                          pk=pk, company=request.company)
    from core.models import AuditLog
    history = AuditLog.objects.filter(model="Employee", object_id=str(e.pk)).select_related("user")[:50]
    return render(request, "masters/employee_detail.html", {"e": e, "history": history,
                                                            "alias_form": AliasForm(company=request.company, initial={"employee": e})})


@right_required("view_data")
def employee_edit(request, pk=None):
    e = get_object_or_404(Employee, pk=pk, company=request.company) if pk else Employee(company=request.company)
    can_masters = has_right(request.user, "edit_masters")
    can_personal = has_right(request.user, "edit_personal_data")
    if not pk and has_right(request.user, "add_employees"):
        can_masters = True            # 'Add employees' right: may fill in a NEW employee completely
    if not (can_masters or (pk and can_personal)):
        messages.error(request, "You do not have the right to edit employee data.")
        return redirect("employee_list")
    form = EmployeeForm(request.POST or None, instance=e, company=request.company, user=request.user)
    if not can_masters:
        # Personal-data-only editors: every other field is read-only.
        for name, field in form.fields.items():
            if name not in Employee.PERSONAL_FIELDS + ["reason"]:
                field.disabled = True
    if request.method == "POST" and form.is_valid():
        with audit_reason(form.cleaned_data.get("reason", "")):
            emp = form.save()
        messages.success(request, f"{emp.name} saved.")
        return redirect("employee_detail", pk=emp.pk)
    return render(request, "masters/employee_form.html", {"form": form, "e": e})


# ================================================================ aliases
@right_required("view_data")
def alias_list(request):
    q = request.GET.get("q", "").strip()
    rows = EmployeeAlias.objects.filter(company=request.company).select_related("employee")
    if q:
        rows = rows.filter(Q(alias__icontains=q) | Q(employee__name__icontains=q) | Q(employee__employee_id__icontains=q))
    from standup.models import PosterAlias
    learnt = PosterAlias.objects.filter(company=request.company).select_related("employee", "created_by")
    if q:
        learnt = learnt.filter(Q(alias_key__icontains=q.lower()) | Q(poster_key__icontains=q.lower()) | Q(employee__name__icontains=q))
    return render(request, "masters/alias_list.html", {
        "page": Paginator(rows, 100).get_page(request.GET.get("page")), "q": q,
        "form": AliasForm(company=request.company), "learnt": learnt[:300]})


@require_POST
@right_required("edit_masters")
def alias_add(request):
    form = AliasForm(request.POST, company=request.company)
    if form.is_valid():
        a = form.save(commit=False)
        a.company = request.company
        a.source = "manual"
        a.save()
        messages.success(request, f"Alias '{a.alias}' added for {a.employee.name}.")
    else:
        messages.error(request, " ".join(sum(form.errors.values(), [])))
    return redirect(request.POST.get("next") or "alias_list")


@require_POST
@right_required("edit_masters")
def alias_delete(request, pk):
    a = get_object_or_404(EmployeeAlias, pk=pk, company=request.company)
    a.delete()
    messages.success(request, f"Alias '{a.alias}' removed.")
    return redirect(request.POST.get("next") or "alias_list")


# ================================================================ Excel import
# kind: (title, page to return to, right needed)
IMPORT_KINDS = {
    "company": ("Companies", "company_list", "edit_masters"),
    "employee": ("Employees", "employee_list", "edit_masters"),
    "alias": ("Name aliases", "alias_list", "edit_masters"),
    **{k: (LOOKUP_TITLES[k], None, "edit_masters") for k in LOOKUPS},
    "holiday": ("Holidays", "holiday_list", "manage_holidays"),
    "quota": ("Quota overrides", "quotas", "edit_opening_leave"),
    "opening": ("Opening leave data", "opening_list", "edit_opening_leave"),
}


def _back_url(kind):
    from django.urls import reverse
    title, name, _right = IMPORT_KINDS[kind]
    return reverse(name) if name else reverse("lookup_list", kwargs={"kind": kind})


def _check_import_right(request, kind):
    from django.core.exceptions import PermissionDenied
    if kind not in IMPORT_KINDS:
        raise Http404
    if kind == "employee" and has_right(request.user, "add_employees"):
        return                        # may import new employees (changes to existing ones are refused per row)
    if not has_right(request.user, IMPORT_KINDS[kind][2]):
        raise PermissionDenied("You do not have the right to import this data.")


def _company_for(kind, request):
    return None if kind == "company" else request.company


@right_required("view_data", need_company=False)
def template_download(request, kind):
    if kind not in IMPORT_KINDS:
        raise Http404
    if kind != "company" and request.company is None:
        messages.warning(request, "Please choose a company first.")
        return redirect("dashboard")
    imp = importer_for(kind, _company_for(kind, request), request.user)
    return xlsx_response(imp.template_workbook(), imp.template_name)


@right_required("view_data", need_company=False)
def import_upload(request, kind):
    _check_import_right(request, kind)
    if kind != "company" and request.company is None:
        messages.warning(request, "Please choose a company first.")
        return redirect("dashboard")
    form = ImportUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        settings.IMPORT_TMP.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        upload = form.cleaned_data["file"]
        path = settings.IMPORT_TMP / f"{token}.xlsx"
        with open(path, "wb") as fh:
            for chunk in upload.chunks():
                fh.write(chunk)
        request.session[f"import_{kind}"] = {
            "token": token, "filename": upload.name,
            "options": {"auto_lookups": form.cleaned_data.get("auto_lookups", False)},
            "company_id": request.company.pk if request.company else None,
        }
        return redirect("import_preview", kind=kind)
    return render(request, "masters/import_upload.html", {
        "form": form, "kind": kind, "title": IMPORT_KINDS[kind][0], "back": _back_url(kind)})


def _pending(request, kind):
    info = request.session.get(f"import_{kind}")
    if not info:
        return None, None
    path = settings.IMPORT_TMP / f"{info['token']}.xlsx"
    if not path.exists():
        return None, None
    if kind != "company" and info["company_id"] != (request.company.pk if request.company else None):
        return None, None
    return info, path


@right_required("view_data", need_company=False)
def import_preview(request, kind):
    _check_import_right(request, kind)
    info, path = _pending(request, kind)
    if not info:
        messages.warning(request, "Please upload the file again (the company was changed or the upload expired).")
        return redirect("import_upload", kind=kind)
    imp = importer_for(kind, _company_for(kind, request), request.user, info["options"])
    try:
        results = imp.validate(path)
    except ImportFileError as e:
        messages.error(request, str(e))
        return redirect("import_upload", kind=kind)
    if request.GET.get("report"):
        return xlsx_response(imp.error_report(results), f"Import_check_{kind}.xlsx")
    counts = {a: sum(1 for r in results if r.action == a) for a in ("new", "update", "unchanged", "error")}
    show = request.GET.get("show", "")
    shown = [r for r in results if not show or r.action == show]
    return render(request, "masters/import_preview.html", {
        "kind": kind, "title": IMPORT_KINDS[kind][0], "imp": imp, "results": shown, "all_count": len(results),
        "counts": counts, "filename": info["filename"], "show": show, "back": _back_url(kind),
        "cols": imp.columns,
    })


@require_POST
@right_required("view_data", need_company=False)
def import_confirm(request, kind):
    _check_import_right(request, kind)
    info, path = _pending(request, kind)
    if not info:
        messages.warning(request, "Nothing to import. Please upload the file again.")
        return redirect("import_upload", kind=kind)
    imp = importer_for(kind, _company_for(kind, request), request.user, info["options"])
    try:
        results = imp.validate(path)    # check again: data may have changed since the preview
        counts = imp.apply(results, reason=request.POST.get("reason") or f"Excel import: {info['filename']}")
    except ImportFileError as e:
        messages.error(request, str(e))
        return redirect("import_upload", kind=kind)
    archive_import(path, info["filename"], request.company if kind != "company" else None,
                   f"{'leave' if kind in ('holiday', 'quota', 'opening') else 'masters'}/{kind}")
    request.session.pop(f"import_{kind}", None)
    log_event("import", "Excel import", f"{IMPORT_KINDS[kind][0]}: {info['filename']}",
              changes={"New": ["", counts["new"]], "Updated": ["", counts["update"]],
                       "No change": ["", counts["unchanged"]], "Errors (skipped)": ["", counts["error"]]},
              company=request.company if kind != "company" else None)
    msg = f"Import finished: {counts['new']} new, {counts['update']} updated, {counts['unchanged']} unchanged."
    if counts["error"]:
        messages.warning(request, msg + f" {counts['error']} rows had errors and were skipped.")
    else:
        messages.success(request, msg)
    return redirect(_back_url(kind))


def archive_import(path: Path, original_name: str, company, kind: str):
    """Keep a copy of every imported file: archive/<company>/<kind>/<YYYY-MM-DD>/<time>_<name>."""
    now = datetime.datetime.now()
    folder = settings.ARCHIVE_ROOT / (company.code if company else "_all") / kind / now.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch for ch in original_name if ch not in '\\/:*?"<>|')
    dest = folder / f"{now:%H%M%S}_{safe}"
    shutil.move(str(path), dest)
    return dest
