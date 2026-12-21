from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.audit.services import audit_event
from apps.core.permissions import has_cap, require_cap
from apps.masters.models import Assessee, Group, ProceedingType
from apps.tasks.services import create_tasks_from_templates
from apps.tasks.visibility import visible_tasks

from .forms import CaseForm, NoticeForm
from .models import Case, Notice, NoticeLink, NoticeQuestion
from .visibility import can_see_case, visible_cases, visible_notices


def case_list(request):
    qs = visible_cases(request.user).select_related("assessee", "group", "proceeding_type", "accountable_partner")
    f = request.GET
    if f.get("q"):
        q = f["q"].strip()
        qs = qs.filter(Q(case_code__icontains=q) | Q(assessee__name__icontains=q) | Q(assessee__pan__iexact=q))
    if f.get("group"):
        qs = qs.filter(group_id=f["group"])
    if f.get("partner"):
        qs = qs.filter(accountable_partner_id=f["partner"])
    if f.get("proceeding"):
        qs = qs.filter(proceeding_type_id=f["proceeding"])
    if f.get("ay"):
        qs = qs.filter(assessment_year=f["ay"])
    qs = qs.filter(status=f.get("status", "OPEN")) if f.get("status", "OPEN") != "ALL" else qs
    page = Paginator(qs, 50).get_page(f.get("page"))
    from apps.accounts.models import User
    return render(request, "cases/list.html", {
        "page": page, "groups": Group.objects.filter(is_active=True),
        "partners": User.objects.filter(role="PARTNER", is_active=True),
        "proceedings": ProceedingType.objects.filter(is_active=True),
    })


def _case_or_403(request, pk):
    case = get_object_or_404(Case, pk=pk)
    if not can_see_case(request.user, case):
        raise PermissionDenied("You cannot see this case.")
    if case.is_restricted:
        audit_event("VIEW_RESTRICTED", case)
    return case


def case_detail(request, pk):
    case = _case_or_403(request, pk)
    tasks = visible_tasks(request.user).filter(case=case).select_related("state", "executor", "task_type", "priority")
    notices = visible_notices(request.user).filter(case=case).select_related("section", "authority")
    documents = case.documents.select_related("folder") if can_see_case(request.user, case) else []
    from apps.cases.visibility import fully_visible_cases
    if not fully_visible_cases(request.user).filter(pk=case.pk).exists():
        documents = [v for v in documents if v.notices.filter(pk__in=notices).exists()]
    return render(request, "cases/detail.html", {"case": case, "tasks": tasks, "notices": notices,
                                                 "documents": documents})


def _can_restrict(user, case):
    return has_cap(user, "set_restricted") and (case is None or case.pk is None or user.pk == case.accountable_partner_id
                                                 or user.is_admin)


def case_edit(request, pk=None):
    require_cap(request.user, "manage_cases")
    case = _case_or_403(request, pk) if pk else Case()
    form = CaseForm(request.POST or None, instance=case, can_restrict=_can_restrict(request.user, case))
    if not pk and request.GET.get("assessee"):
        form.initial["assessee"] = request.GET["assessee"]
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            if not obj.pk:
                obj.created_by = request.user
            obj.save()
            form.save_m2m()
        messages.success(request, f"Saved case {obj.case_code}.")
        return redirect("case_detail", pk=obj.pk)
    return render(request, "cases/form.html", {"form": form, "case": case})


def assessee_options(request):
    """HTMX: filter the assessee dropdown by PAN or name."""
    q = request.GET.get("q", "").strip()
    qs = Assessee.objects.filter(is_active=True)
    if q:
        qs = qs.filter(Q(pan__icontains=q) | Q(name__icontains=q))
    return render(request, "cases/_assessee_options.html", {"items": qs[:50]})


def notice_edit(request, case_pk, pk=None):
    require_cap(request.user, "manage_cases")
    case = _case_or_403(request, case_pk)
    notice = get_object_or_404(Notice, pk=pk, case=case) if pk else Notice(case=case)
    form = NoticeForm(request.POST or None, instance=notice, case=case)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            obj.case = case
            if not obj.pk:
                obj.created_by = request.user
            obj.save()
            earlier = form.cleaned_data.get("earlier_notice")
            if earlier:
                NoticeLink.objects.get_or_create(from_notice=obj, to_notice=earlier,
                                                 defaults={"relation": form.cleaned_data["relation"]})
            created = create_tasks_from_templates(request.user, obj) if form.cleaned_data.get("create_tasks") else []
        messages.success(request, f"Notice saved. {len(created)} task(s) created; allot them below."
                         if created else "Notice saved.")
        if created and has_cap(request.user, "allot_tasks"):
            return redirect(reverse("notice_allot", args=[obj.pk]) + "?next=" + reverse("case_detail", args=[case.pk]))
        return redirect("case_detail", pk=case.pk)
    return render(request, "cases/notice_form.html", {"form": form, "case": case, "notice": notice})


def notice_detail(request, pk):
    notice = get_object_or_404(visible_notices(request.user), pk=pk)
    return render(request, "cases/notice_detail.html", {
        "n": notice, "links_out": notice.links_out.select_related("to_notice"),
        "links_in": notice.links_in.select_related("from_notice"),
        "tasks": visible_tasks(request.user).filter(notice=notice).select_related("state", "executor"),
        "questions": notice.questions.select_related("task", "updated_by"),
        "q_statuses": NoticeQuestion.STATUSES,
        "q_tasks": visible_tasks(request.user).filter(notice=notice),
    })


def notice_questions(request, pk):
    """Questionnaire tracker: update an item's status/task/note, add or remove items."""
    from django.utils import timezone

    notice = get_object_or_404(visible_notices(request.user), pk=pk)
    if request.method != "POST":
        return redirect("notice_detail", pk=pk)
    action = request.POST.get("action")
    if action == "add":
        require_cap(request.user, "manage_cases")
        text = (request.POST.get("text") or "").strip()
        if text:
            n = notice.questions.count()
            q = NoticeQuestion.objects.create(notice=notice, number=(request.POST.get("number") or str(n + 1))[:12],
                                              text=text[:2000], order=n, updated_by=request.user)
            audit_event("QUESTION_ADDED", q, user=request.user, diff={"notice": notice.pk, "number": q.number})
        return redirect(reverse("notice_detail", args=[pk]) + "#questions")
    q = get_object_or_404(NoticeQuestion, pk=request.POST.get("q"), notice=notice)
    if action == "delete":
        require_cap(request.user, "manage_cases")
        audit_event("QUESTION_REMOVED", q, user=request.user, diff={"notice": notice.pk, "number": q.number,
                                                                     "text": q.text[:200]})
        q.delete()
        return redirect(reverse("notice_detail", args=[pk]) + "#questions")
    status = request.POST.get("status")
    if status not in dict(NoticeQuestion.STATUSES):
        messages.error(request, "Choose a status.")
        return redirect(reverse("notice_detail", args=[pk]) + "#questions")
    task_id = request.POST.get("task") or None
    task = visible_tasks(request.user).filter(notice=notice, pk=task_id).first() if task_id else None
    before = {"status": q.status, "task": q.task_id, "note": q.response_note}
    q.status, q.task, q.response_note = status, task, (request.POST.get("note") or "").strip()[:2000]
    q.updated_by, q.updated_at = request.user, timezone.now()
    q.save()
    audit_event("QUESTION_UPDATED", q, user=request.user, diff={"before": before, "after": {
        "status": q.status, "task": q.task_id, "note": q.response_note}})
    messages.success(request, f"Question {q.number} updated.")
    return redirect(reverse("notice_detail", args=[pk]) + "#questions")


# ---------------------------------------------------------------- case import from Excel

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def case_import_template(request):
    from django.http import HttpResponse

    from . import bulk
    require_cap(request.user, "manage_cases")
    resp = HttpResponse(bulk.template_workbook(), content_type=XLSX)
    resp["Content-Disposition"] = 'attachment; filename="case_import_template.xlsx"'
    return resp


def case_import(request):
    from apps.masters.models import BulkUpload

    from . import bulk
    from .forms import CaseImportForm
    require_cap(request.user, "manage_cases")
    form = CaseImportForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        rows, err = bulk.parse(form.cleaned_data["file"], request.user, form.cleaned_data.get("default_partner"))
        if err:
            form.add_error("file", err)
        elif not rows:
            form.add_error("file", "No cases found in the file. Fill rows from row 2 of the Cases sheet (or another sheet with the same columns).")
        else:
            up = BulkUpload.objects.create(master=bulk.KEY, file_name=form.cleaned_data["file"].name[:200],
                                           uploaded_by=request.user, rows=rows, summary=bulk.summary(rows))
            return redirect("case_import_preview", pk=up.pk)
    recent = BulkUpload.objects.filter(master="case").order_by("-at")[:10]
    return render(request, "cases/import.html", {"form": form, "recent": recent})


def _case_upload(request, pk):
    from apps.masters.models import BulkUpload
    require_cap(request.user, "manage_cases")
    return get_object_or_404(BulkUpload, pk=pk, master="case")


def case_import_preview(request, pk):
    from . import bulk
    up = _case_upload(request, pk)
    return render(request, "cases/import_preview.html", {"up": up, "headers": bulk.INPUT_HEADERS})


def case_import_errors(request, pk):
    from django.http import HttpResponse

    from . import bulk
    up = _case_upload(request, pk)
    resp = HttpResponse(bulk.error_report(up), content_type=XLSX)
    resp["Content-Disposition"] = f'attachment; filename="case_import_errors_{up.pk}.xlsx"'
    return resp


def case_import_commit(request, pk):
    from . import bulk
    up = _case_upload(request, pk)
    if request.method != "POST":
        return redirect("case_import_preview", pk=pk)
    if up.status != up.PREVIEW:
        messages.error(request, "This upload was already handled.")
        return redirect("case_import_preview", pk=pk)
    n = bulk.commit(up, request.user)
    s = up.summary
    rng = f" ({s['first_code']} to {s['last_code']})" if n else ""
    messages.success(request, f"Imported {n} case(s){rng}. Rows with errors or duplicates were not imported.")
    return redirect("case_import_preview", pk=pk)


def case_import_cancel(request, pk):
    up = _case_upload(request, pk)
    if request.method == "POST" and up.status == up.PREVIEW:
        up.status = up.CANCELLED
        up.save()
    return redirect("case_import")
