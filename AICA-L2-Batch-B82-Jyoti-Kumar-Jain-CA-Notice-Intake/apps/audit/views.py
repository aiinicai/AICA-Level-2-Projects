from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

from apps.cases.visibility import visible_cases, visible_notices
from apps.core.permissions import has_cap
from apps.tasks.visibility import visible_tasks

from .models import AuditLog


def audit_list(request):
    user = request.user
    rows = AuditLog.objects.select_related("user")
    if has_cap(user, "view_all_audit"):
        pass
    elif has_cap(user, "view_case_audit"):
        rows = rows.filter(
            Q(object_type="cases.case", object_id__in=[str(i) for i in visible_cases(user).values_list("id", flat=True)])
            | Q(object_type="cases.notice", object_id__in=[str(i) for i in visible_notices(user).values_list("id", flat=True)])
            | Q(object_type="tasks.task", object_id__in=[str(i) for i in visible_tasks(user).values_list("id", flat=True)])
        )
    else:
        raise PermissionDenied
    f = request.GET
    if f.get("object_type"):
        rows = rows.filter(object_type=f["object_type"])
    if f.get("object_id"):
        rows = rows.filter(object_id=f["object_id"])
    if f.get("action"):
        rows = rows.filter(action=f["action"])
    if f.get("user"):
        rows = rows.filter(user__username__icontains=f["user"])
    page = Paginator(rows, 100).get_page(f.get("page"))
    return render(request, "audit/list.html", {"page": page})
