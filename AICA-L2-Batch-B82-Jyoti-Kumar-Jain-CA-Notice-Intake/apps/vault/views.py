from django.contrib import messages  # noqa: F401
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render

from apps.audit.services import audit_event
from apps.cases.visibility import visible_cases, visible_notices
from apps.core.permissions import require_cap

from .models import AccessLog, DocumentVersion, VaultFolder
from .services import vault_abs


def visible_versions(user):
    """Documents of cases the user fully sees, plus notices of tasks they work on."""
    return DocumentVersion.objects.filter(
        Q(case__in=visible_cases(user, include_participation=False)) | Q(notices__in=visible_notices(user))).distinct()


def search(request):
    q = (request.GET.get("q") or "").strip()
    text = (request.GET.get("text") or "").strip()
    qs = visible_versions(request.user).select_related("folder", "case", "case__assessee", "document", "filed_by")
    if q:
        qs = qs.filter(Q(case__assessee__pan__iexact=q) | Q(case__assessee__name__icontains=q)
                       | Q(case__assessee__aliases__name__icontains=q) | Q(notices__din__icontains=q)
                       | Q(notices__section__number__iexact=q) | Q(case__assessment_year=q.replace("AY", "").strip())
                       | Q(file_name__icontains=q) | Q(document__original_name__icontains=q)
                       | Q(case__case_code__icontains=q)).distinct()
    if text:  # notices only: text is never kept for anything else
        qs = qs.filter(document__text__content__icontains=text)
    page = Paginator(qs.order_by("-filed_at"), 50).get_page(request.GET.get("page"))
    return render(request, "vault/search.html", {"page": page, "q": q, "text": text})


def browse(request):
    path = (request.GET.get("path") or "").strip("/")
    vis = visible_versions(request.user)
    folders = VaultFolder.objects.filter(versions__in=vis).distinct()
    depth = len(path.split("/")) if path else 0
    children = set()
    for rel in folders.filter(rel_path__startswith=path + "/" if path else "").values_list("rel_path", flat=True):
        parts = rel.split("/")
        if len(parts) > depth:
            children.add("/".join(parts[:depth + 1]))
    files = vis.filter(folder__rel_path=path).select_related("document", "filed_by", "case") if path else []
    crumbs = []
    acc = []
    for part in path.split("/") if path else []:
        acc.append(part)
        crumbs.append(("/".join(acc), part))
    return render(request, "vault/browse.html", {"path": path, "children": sorted(children), "files": files,
                                                 "crumbs": crumbs})


def open_version(request, pk):
    require_cap(request.user, "download_documents")
    v = get_object_or_404(visible_versions(request.user).select_related("folder", "document"), pk=pk)
    path = vault_abs(v)
    if not path.exists():
        raise Http404("The vault file is missing. Tell the admin.")
    inline = request.GET.get("inline") == "1"
    action = AccessLog.VIEW if inline else AccessLog.DOWNLOAD
    AccessLog.objects.create(version=v, document=v.document, user=request.user, action=action,
                             ip=request.META.get("REMOTE_ADDR"))
    audit_event(f"DOCUMENT_{action}", v, user=request.user)
    ctype = "application/pdf" if v.file_name.lower().endswith(".pdf") else None
    resp = FileResponse(open(path, "rb"), as_attachment=not inline, filename=v.file_name, content_type=ctype)
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def access_log(request, pk):
    v = get_object_or_404(visible_versions(request.user), pk=pk)
    if not (request.user.is_admin or v.case.accountable_partner_id == request.user.pk):
        raise PermissionDenied
    return render(request, "vault/access.html", {"v": v, "rows": v.access.select_related("user")[:500]})
