import mimetypes

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.audit.services import audit_event
from apps.cases.views import _case_or_403
from apps.core.files import ensure_inside, store_write_once
from apps.core.permissions import has_cap, require_cap

from . import services
from .forms import (AdjournmentForm, AllotForm, EvidenceForm, LimitationForm, PartnerCloseForm, TaskForm,
                    TransitionForm, WorkUpdateForm)
from .models import Task, TaskEvidence
from .visibility import visible_tasks

TILE_FILTERS = {
    "overdue": "Overdue",
    "today": "Due today",
    "week": "Due in 7 days",
    "unassigned": "Unassigned",
    "senior_review": "Pending senior review",
    "partner_review": "Pending partner review",
    "client": "Pending client information",
    "department": "Pending department",
    "limitation": "Limitation to confirm",
}


def apply_tile(qs, tile):
    today = timezone.localdate()
    if tile == "overdue":
        return qs.filter(working_deadline__lt=today)
    if tile == "today":
        return qs.filter(working_deadline=today)
    if tile == "week":
        return qs.filter(working_deadline__gt=today, working_deadline__lte=today + timezone.timedelta(days=7))
    if tile == "unassigned":
        return qs.filter(executor__isnull=True)
    if tile == "senior_review":
        return qs.filter(state__code="SENIOR_REVIEW")
    if tile == "partner_review":
        return qs.filter(state__code="PARTNER_REVIEW")
    if tile == "client":
        return qs.filter(state__code__in=["CLIENT_INFO_PENDING", "PENDING_CLIENT"])
    if tile == "department":
        return qs.filter(state__code="PENDING_DEPARTMENT")
    if tile == "limitation":
        return qs.filter(statutory_confirmed_by__isnull=True).filter(
            Q(statutory_deadline__isnull=False) | Q(notice__stated_deadline__isnull=False))
    return qs


def filter_tasks(qs, f, user):
    if f.get("q"):
        q = f["q"].strip()
        qs = qs.filter(Q(title__icontains=q) | Q(case__case_code__icontains=q) | Q(case__assessee__name__icontains=q)
                       | Q(case__assessee__pan__iexact=q))
    for key, field in [("group", "case__group_id"), ("assessee", "case__assessee_id"), ("partner", "accountable_partner_id"),
                       ("proceeding", "case__proceeding_type_id"), ("priority", "priority_id"), ("state", "state__code"),
                       ("ay", "case__assessment_year")]:
        if f.get(key):
            qs = qs.filter(**{field: f[key]})
    if f.get("staff"):
        s = f["staff"]
        qs = qs.filter(Q(executor_id=s) | Q(senior_id=s) | Q(junior_id=s) | Q(reviewer_id=s))
    if f.get("from"):
        qs = qs.filter(working_deadline__gte=f["from"])
    if f.get("to"):
        qs = qs.filter(working_deadline__lte=f["to"])
    scope = f.get("scope")
    principals = user.principals()
    if scope == "mine":
        qs = qs.filter(Q(executor_id__in=principals) | Q(senior_id__in=principals) | Q(junior_id__in=principals)
                       | Q(reviewer_id__in=principals))
    elif scope == "partner":
        qs = qs.filter(accountable_partner_id__in=principals)
    if f.get("closed") != "1":
        qs = qs.filter(is_closed=False)
    return apply_tile(qs, f.get("tile"))


def _parse_dates(f):
    import datetime as dt
    out = f.copy()
    for k in ("from", "to"):
        if out.get(k):
            try:
                out[k] = dt.datetime.strptime(out[k], "%d-%m-%Y").date().isoformat()
            except ValueError:
                out[k] = ""
    return out


def task_list(request):
    from apps.accounts.models import User
    from apps.masters.models import Group, Priority, ProceedingType, WorkflowState
    qs = visible_tasks(request.user).select_related("case__assessee", "state", "executor", "accountable_partner",
                                                    "priority", "task_type", "notice")
    qs = filter_tasks(qs, _parse_dates(request.GET), request.user)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "tasks/list.html", {
        "page": page, "tile_label": TILE_FILTERS.get(request.GET.get("tile")), "params": params.urlencode(),
        "groups": Group.objects.filter(is_active=True), "partners": User.objects.filter(role="PARTNER", is_active=True),
        "staff": User.objects.filter(is_active=True), "proceedings": ProceedingType.objects.filter(is_active=True),
        "priorities": Priority.objects.filter(is_active=True),
        "states": WorkflowState.objects.filter(workflow__is_default=True),
    })


def _task_or_403(request, pk):
    task = get_object_or_404(visible_tasks(request.user).select_related(
        "case__assessee", "state", "workflow", "notice", "task_type", "blocked_by"), pk=pk)
    return task


def task_detail(request, pk):
    task = _task_or_403(request, pk)
    if task.case.is_restricted:
        audit_event("VIEW_RESTRICTED", task)
    is_participant = bool(request.user.principals() & task.participants())
    return render(request, "tasks/detail.html", {
        "t": task,
        "transitions": services.available_transitions(request.user, task),
        "transition_form": TransitionForm(),
        "allot_form": AllotForm(initial={"executor": task.executor_id, "senior": task.senior_id,
                                         "junior": task.junior_id, "reviewer": task.reviewer_id}),
        "close_form": PartnerCloseForm(),
        "limit_form": LimitationForm(initial={"date": task.statutory_deadline or (task.notice.stated_deadline if task.notice_id else None)}),
        "adj_form": AdjournmentForm(initial={"requested_to": task.adjournment_requested_to,
                                             "approved_to": task.adjournment_approved_to}),
        "work_form": WorkUpdateForm(instance=task),
        "evidence_form": EvidenceForm(),
        "can_work": is_participant or has_cap(request.user, "create_tasks"),
        "can_upload": has_cap(request.user, "upload_documents") and (is_participant or request.user.role != "JUNIOR"),
        "subtasks": visible_tasks(request.user).filter(parent=task).select_related("state", "executor"),
        "history": task.history.select_related("user")[:200],
        "evidence": task.evidence.select_related("uploaded_by"),
    })


def task_edit(request, case_pk=None, pk=None, parent_pk=None):
    parent = None
    if pk:
        task = _task_or_403(request, pk)
        require_cap(request.user, "create_tasks")
        case = task.case
    else:
        if parent_pk:
            parent = _task_or_403(request, parent_pk)
            case = parent.case
            participant = bool(request.user.principals() & parent.participants())
            if not (has_cap(request.user, "create_tasks") or (has_cap(request.user, "create_subtasks") and participant)):
                raise PermissionDenied
        else:
            require_cap(request.user, "create_tasks")
            case = _case_or_403(request, case_pk)
        wf = services.workflow_for(case)
        task = Task(case=case, parent=parent, notice=parent.notice if parent else None,
                    accountable_partner=case.accountable_partner, workflow=wf, state=services.default_state(wf),
                    created_by=request.user)
        if request.GET.get("notice"):
            task.notice = case.notices.filter(pk=request.GET["notice"]).first()
    form = TaskForm(request.POST or None, instance=task, case=case)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if "statutory_deadline" in form.changed_data and obj.pk:
            obj.statutory_confirmed_by = None  # a changed date needs fresh partner confirmation
            obj.statutory_confirmed_at = None
        try:
            with transaction.atomic():
                obj.save()
        except IntegrityError:
            form.add_error("task_type", "An open task of this type already exists for this notice.")
        else:
            messages.success(request, "Task saved.")
            return redirect("task_detail", pk=obj.pk)
    return render(request, "tasks/form.html", {"form": form, "task": task, "case": case, "parent": parent})


def _post_action(request, pk, fn):
    task = _task_or_403(request, pk)
    try:
        fn(task)
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    except PermissionDenied as e:
        messages.error(request, str(e) or "Not permitted.")
    nxt = request.POST.get("next", "")
    if nxt.startswith("/") and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect("task_detail", pk=pk)


@require_POST
def task_transition(request, pk):
    def go(task):
        form = TransitionForm(request.POST)
        if not form.is_valid():
            raise ValidationError("Invalid request.")
        services.apply_transition(request.user, task, form.cleaned_data["transition"], form.cleaned_data["reason"])
        messages.success(request, "Status updated.")
    return _post_action(request, pk, go)


@require_POST
def task_quick_update(request, pk):
    """Fill one missing field straight from a task table: owner, priority or internal deadline."""
    def go(task):
        import datetime as dt

        from apps.accounts.models import User
        from apps.masters.models import Priority
        field, value = request.POST.get("field"), request.POST.get("value", "").strip()
        if task.is_closed:
            raise ValidationError("This task is closed.")
        if not value:
            raise ValidationError("Choose a value.")
        if field == "executor":
            person = User.objects.filter(pk=value, is_active=True).first()
            if not person:
                raise ValidationError("Choose an active user.")
            services.allot(request.user, task, executor=person)
            messages.success(request, f"{task.title}: owner set to {person}.")
            return
        require_cap(request.user, "create_tasks")
        if field == "priority":
            task.priority = Priority.objects.filter(pk=value, is_active=True).first()
            if not task.priority:
                raise ValidationError("Choose a priority.")
        elif field == "internal_deadline":
            for fmt in ("%Y-%m-%d", "%d-%m-%Y"):
                try:
                    task.internal_deadline = dt.datetime.strptime(value, fmt).date()
                    break
                except ValueError:
                    continue
            else:
                raise ValidationError("Enter a valid date.")
        else:
            raise ValidationError("Unknown field.")
        task._history_note = "Quick update"
        task.save()
        messages.success(request, f"{task.title}: {field.replace('_', ' ')} saved.")
    return _post_action(request, pk, go)


@require_POST
def task_partner_close(request, pk):
    def go(task):
        form = PartnerCloseForm(request.POST)
        if not form.is_valid():
            raise ValidationError("Give a reason of at least 10 characters.")
        services.partner_close(request.user, task, form.cleaned_data["reason"])
        messages.success(request, "Task closed with partner authorisation.")
    return _post_action(request, pk, go)


@require_POST
def task_allot(request, pk):
    def go(task):
        form = AllotForm(request.POST)
        if not form.is_valid():
            raise ValidationError("Invalid selection.")
        services.allot(request.user, task, **form.cleaned_data)
        messages.success(request, "Allotment saved.")
    return _post_action(request, pk, go)


@require_POST
def task_limitation(request, pk):
    def go(task):
        form = LimitationForm(request.POST)
        if not form.is_valid():
            raise ValidationError("Enter a valid date (dd-mm-yyyy).")
        services.confirm_limitation(request.user, task, form.cleaned_data["date"], form.cleaned_data["reason"])
        messages.success(request, "Limitation date confirmed.")
    return _post_action(request, pk, go)


@require_POST
def task_adjournment(request, pk):
    def go(task):
        form = AdjournmentForm(request.POST)
        if not form.is_valid():
            raise ValidationError("Enter valid dates (dd-mm-yyyy).")
        d = form.cleaned_data
        req = d["requested_to"] if d["requested_to"] != task.adjournment_requested_to else None
        app = d["approved_to"] if d["approved_to"] != task.adjournment_approved_to else None
        if req is None and app is None:
            raise ValidationError("Nothing changed.")
        services.record_adjournment(request.user, task, requested_to=req, approved_to=app, reason=d["reason"])
        messages.success(request, "Adjournment recorded.")
    return _post_action(request, pk, go)


@require_POST
def task_work_update(request, pk):
    def go(task):
        participant = bool(request.user.principals() & task.participants())
        if not (participant or has_cap(request.user, "create_tasks")):
            raise PermissionDenied
        form = WorkUpdateForm(request.POST, instance=task)
        if not form.is_valid():
            raise ValidationError("Check the values.")
        form.save()
        messages.success(request, "Updated.")
    return _post_action(request, pk, go)


@require_POST
def evidence_upload(request, pk):
    def go(task):
        require_cap(request.user, "upload_documents")
        participant = bool(request.user.principals() & task.participants())
        if request.user.role == "JUNIOR" and not participant:
            raise PermissionDenied
        form = EvidenceForm(request.POST, request.FILES)
        if not form.is_valid():
            raise ValidationError("; ".join(e for errs in form.errors.values() for e in errs))
        f = form.cleaned_data["file"]
        rel, digest, size = store_write_once(f, settings.CA_EVIDENCE_ROOT, f"task_{task.pk}")
        ev = TaskEvidence.objects.create(task=task, kind=form.cleaned_data["kind"], note=form.cleaned_data["note"],
                                         original_name=f.name[:255], stored_path=rel, sha256=digest, size_bytes=size,
                                         uploaded_by=request.user)
        audit_event("UPLOAD", ev, diff={"sha256": digest, "size": size})
        messages.success(request, "File uploaded.")
    return _post_action(request, pk, go)


def evidence_download(request, pk):
    ev = get_object_or_404(TaskEvidence, pk=pk)
    if not visible_tasks(request.user).filter(pk=ev.task_id).exists():
        raise PermissionDenied
    require_cap(request.user, "download_documents")
    path = ensure_inside(settings.CA_EVIDENCE_ROOT, settings.CA_EVIDENCE_ROOT / ev.stored_path)
    if not path.exists():
        raise Http404("File missing from storage")
    audit_event("DOWNLOAD", ev)
    ctype = mimetypes.guess_type(ev.original_name)[0] or "application/octet-stream"
    return FileResponse(open(path, "rb"), as_attachment=True, filename=ev.original_name, content_type=ctype)


def notice_allot(request, notice_pk):
    """Allotment window: allot every open task of a notice in one screen (right after it is recorded)."""
    from apps.cases.visibility import visible_notices

    from .forms import NoticeAllotForm

    require_cap(request.user, "allot_tasks")
    notice = get_object_or_404(visible_notices(request.user).select_related("case", "case__assessee"), pk=notice_pk)
    tasks = list(visible_tasks(request.user).filter(notice=notice, is_closed=False, parent=None)
                 .select_related("task_type", "priority"))
    forms_ = [(t, NoticeAllotForm(request.POST or None, prefix=f"t{t.pk}", initial={
        "executor": t.executor_id, "senior": t.senior_id, "junior": t.junior_id, "reviewer": t.reviewer_id,
        "internal_deadline": t.internal_deadline, "priority": t.priority_id})) for t in tasks]
    if request.method == "POST" and all(f.is_valid() for _, f in forms_):
        try:
            with transaction.atomic():
                for t, f in forms_:
                    d = f.cleaned_data
                    services.allot(request.user, t, executor=d["executor"], senior=d["senior"], junior=d["junior"],
                                   reviewer=d["reviewer"])
                    if d["internal_deadline"] != t.internal_deadline or d["priority"] != t.priority:
                        t.internal_deadline, t.priority = d["internal_deadline"], d["priority"]
                        t._history_note = "Allotment window"
                        t.save()
        except ValidationError as e:
            messages.error(request, "; ".join(e.messages))
        else:
            messages.success(request, f"Allotment saved for {len(tasks)} task(s).")
            nxt = request.POST.get("next") or ""
            if nxt.startswith("/") and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
                return redirect(nxt)
            return redirect("notice_detail", pk=notice.pk)
    return render(request, "tasks/notice_allot.html", {"notice": notice, "rows": forms_,
                                                       "next": request.GET.get("next", "")})
