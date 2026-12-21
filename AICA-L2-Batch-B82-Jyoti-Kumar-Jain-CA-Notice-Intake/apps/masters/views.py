from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.utils.http import url_has_allowed_host_and_scheme
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.permissions import has_cap, require_cap

from . import bulk
from .forms import AliasForm, EmailForm, MembershipForm, UploadForm, master_form
from .models import Assessee, AssesseeAlias, AssesseeEmail, AssesseeGroup, BulkUpload
from .registry import MASTERS

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _spec(key):
    spec = MASTERS.get(key)
    if not spec:
        raise Http404
    return spec


def master_index(request):
    items = [(s, has_cap(request.user, s.cap)) for s in MASTERS.values()]
    return render(request, "masters/index.html", {"items": items})


def master_list(request, key):
    spec = _spec(key)
    qs = spec.model.objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        cond = Q()
        for f in spec.search:
            cond |= Q(**{f"{f}__icontains": q})
        qs = qs.filter(cond)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    rows = [(o, [getattr(o, f"get_{f}_display")() if hasattr(o, f"get_{f}_display") else getattr(o, f)
                 for f in spec.list_fields]) for o in page]
    headers = [spec.model._meta.get_field(f).verbose_name for f in spec.list_fields]
    return render(request, "masters/list.html", {
        "spec": spec, "page": page, "rows": rows, "headers": headers, "q": q,
        "can_edit": has_cap(request.user, spec.cap),
    })


def master_edit(request, key, pk=None):
    spec = _spec(key)
    require_cap(request.user, spec.cap)
    obj = get_object_or_404(spec.model, pk=pk) if pk else None
    Form = master_form(spec)
    initial = None
    if obj is None and request.method == "GET":  # prefill, e.g. from a notice in the Verification Inbox
        initial = {k: v.strip()[:200] for k, v in request.GET.items() if k in Form.base_fields and k != "next"}
        if key == "assessee" and initial.get("pan") and "status" not in initial:
            from apps.masters.models import PAN_STATUS
            pan = initial["pan"].upper()
            initial["pan"] = pan
            if len(pan) == 10 and PAN_STATUS.get(pan[3]):
                initial["status"] = PAN_STATUS[pan[3]]
    form = Form(request.POST or None, instance=obj, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        messages.success(request, f"Saved {obj}.")
        if key == "assessee":
            nxt = request.POST.get("next") or request.GET.get("next")
            if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}) and nxt.startswith("/"):
                sep = "&" if "?" in nxt else "?"
                return redirect(f"{nxt}{sep}assessee={obj.pk}")
            return redirect("assessee_detail", pk=obj.pk)
        return redirect("master_list", key=key)
    return render(request, "masters/form.html", {"spec": spec, "form": form, "obj": obj})


def assessee_detail(request, pk):
    a = get_object_or_404(Assessee, pk=pk)
    can = has_cap(request.user, "edit_masters_basic")
    if request.method == "POST":
        require_cap(request.user, "edit_masters_basic")
        kind = request.POST.get("kind_form")
        form = {"alias": AliasForm, "email": EmailForm, "group": MembershipForm}.get(kind)
        if form:
            f = form(request.POST)
            if f.is_valid():
                o = f.save(commit=False)
                o.assessee = a
                o.save()
                messages.success(request, "Added.")
            else:
                messages.error(request, "; ".join(e for errs in f.errors.values() for e in errs))
        return redirect("assessee_detail", pk=pk)
    return render(request, "masters/assessee_detail.html", {
        "a": a, "can_edit": can, "alias_form": AliasForm(), "email_form": EmailForm(), "group_form": MembershipForm(),
        "memberships": AssesseeGroup.objects.filter(assessee=a).select_related("group"),
    })


@require_POST
def assessee_remove(request, pk, kind, item_id):
    require_cap(request.user, "edit_masters_basic")
    model = {"alias": AssesseeAlias, "email": AssesseeEmail, "group": AssesseeGroup}.get(kind)
    if not model:
        raise Http404
    item = get_object_or_404(model, pk=item_id, assessee_id=pk)
    if kind == "group" and item.is_primary:
        messages.error(request, "Change the primary group first.")
    else:
        item.delete()
        messages.success(request, "Removed.")
    return redirect("assessee_detail", pk=pk)


def bulk_template(request, key):
    spec = _spec(key)
    if not spec.bulk:
        raise Http404
    resp = HttpResponse(bulk.template_workbook(spec), content_type=XLSX)
    resp["Content-Disposition"] = f'attachment; filename="{key}_template.xlsx"'
    return resp


def bulk_upload(request, key):
    spec = _spec(key)
    require_cap(request.user, spec.cap)
    if not spec.bulk:
        raise Http404
    form = UploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        rows, err = bulk.parse(spec, form.cleaned_data["file"])
        if err:
            form.add_error("file", err)
        else:
            up = BulkUpload.objects.create(master=key, file_name=form.cleaned_data["file"].name[:200],
                                           uploaded_by=request.user, rows=rows, summary=bulk.summary(rows))
            return redirect("bulk_preview", pk=up.pk)
    return render(request, "masters/bulk_upload.html", {"spec": spec, "form": form})


def _upload(request, pk):
    up = get_object_or_404(BulkUpload, pk=pk)
    spec = _spec(up.master)
    require_cap(request.user, spec.cap)
    return up, spec


def bulk_preview(request, pk):
    up, spec = _upload(request, pk)
    return render(request, "masters/bulk_preview.html", {"up": up, "spec": spec, "headers": [c.header for c in spec.bulk]})


def bulk_errors(request, pk):
    up, spec = _upload(request, pk)
    resp = HttpResponse(bulk.error_report(spec, up), content_type=XLSX)
    resp["Content-Disposition"] = f'attachment; filename="{up.master}_errors_{up.pk}.xlsx"'
    return resp


@require_POST
def bulk_commit(request, pk):
    up, spec = _upload(request, pk)
    if up.status != BulkUpload.PREVIEW:
        messages.error(request, "This upload was already handled.")
        return redirect("bulk_preview", pk=pk)
    n = bulk.commit(spec, up)
    messages.success(request, f"Imported {n} rows. Rows with errors or duplicates were not imported.")
    return redirect("master_list", key=up.master)


@require_POST
def bulk_cancel(request, pk):
    up, spec = _upload(request, pk)
    if up.status == BulkUpload.PREVIEW:
        up.status = BulkUpload.CANCELLED
        up.save()
    return redirect("master_list", key=up.master)
