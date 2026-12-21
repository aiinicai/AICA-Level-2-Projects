import datetime as dt

from django.conf import settings as django_settings

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.audit.services import audit_event
from apps.cases.models import Case
from apps.cases.visibility import can_see_case, visible_cases, visible_notices
from apps.core.models import Job, WorkerHeartbeat
from apps.core.permissions import has_cap, require_cap
from apps.vault.models import AccessLog

from . import pipeline, services
from .extract import Invalid
from .forms import ApproveForm, DecisionForm, PasswordForm, SourceForm, UploadForm, ZoneForm
from .match import period_label
from .models import MailAccount, NoReadZone, Proposal, Receipt, Source

NOT_PROCESSED = [Receipt.INVALID, Receipt.ZIP, Receipt.STOPPED, Receipt.FAILED, Receipt.DUPLICATE]
TABS = [("pending", "To verify"), ("unclassified", "Unclassified"), ("deferred", "Deferred"),
        ("not_processed", "Not processed"), ("done", "Decided")]


def _restricted_hidden(user, p):
    """A verifier who cannot see the suggested restricted case sees only that the item exists."""
    return bool(p.suggested_case_id and p.suggested_case.is_restricted and not can_see_case(user, p.suggested_case))


def inbox(request):
    require_cap(request.user, "verify_notices")
    tab = request.GET.get("tab", "pending")
    today = timezone.localdate()
    base = Proposal.objects.select_related("document", "suggested_assessee", "suggested_case", "suggested_proceeding")
    counts = {
        "pending": base.filter(Q(status=Proposal.PENDING) | Q(status=Proposal.DEFERRED, defer_until__lte=today)).count(),
        "unclassified": base.filter(status=Proposal.UNCLASSIFIED).count(),
        "deferred": base.filter(status=Proposal.DEFERRED, defer_until__gt=today).count(),
        "not_processed": Receipt.objects.filter(stage__in=NOT_PROCESSED).exclude(
            gate_result=Receipt.NO_READ_ZONE).count(),
    }
    receipts = items = None
    if tab == "not_processed":
        receipts = Receipt.objects.filter(stage__in=NOT_PROCESSED).exclude(gate_result=Receipt.NO_READ_ZONE) \
            .select_related("source")[:200]
    else:
        items = {
            "pending": base.filter(Q(status=Proposal.PENDING) | Q(status=Proposal.DEFERRED, defer_until__lte=today)),
            "unclassified": base.filter(status=Proposal.UNCLASSIFIED),
            "deferred": base.filter(status=Proposal.DEFERRED, defer_until__gt=today),
            "done": base.exclude(status__in=Proposal.OPEN).order_by("-decided_at"),
        }.get(tab, base.none())[:200]
        items = [(p, _restricted_hidden(request.user, p)) for p in items]
    pending_jobs = Job.objects.filter(kind=pipeline.JOB_KIND, status__in=[Job.QUEUED, Job.RUNNING]).count()
    return render(request, "intake/inbox.html", {"tab": tab, "tabs": TABS, "counts": counts, "items": items,
                                                 "receipts": receipts, "pending_jobs": pending_jobs})


def _initial(p):
    v = p.value
    init = {"act": v("act") or "IT1961", "section": v("section") or "", "din": v("din") or "",
            "assessment_year": v("assessment_year") or "", "tax_year": v("tax_year") or "",
            "block_period": v("block_period") or "", "demand_amount": v("demand_amount"),
            "penalty_amount": v("penalty_amount"), "create_tasks": True,
            "category": "Orders" if p.category in ("DEMAND",) and v("demand_amount") else "Notices"}
    for k in ("notice_date", "service_date", "stated_deadline"):
        if v(k):
            init[k] = dt.date.fromisoformat(v(k))
    if v("hearing_at"):
        init["hearing_at"] = dt.datetime.fromisoformat(v("hearing_at")) if "T" in v("hearing_at") else None
    if p.suggested_assessee_id:
        init["pan"] = p.suggested_assessee.pan
    elif v("pan"):
        init["pan"] = v("pan")
    if p.suggested_case_id:
        init["case"] = p.suggested_case_id
    if p.suggested_proceeding_id:
        init["proceeding_type"] = p.suggested_proceeding_id
    if p.suggested_assessee_id:
        partner = p.suggested_assessee.primary_group.accountable_partner_id \
            if p.suggested_assessee.primary_group_id else None
        if partner:
            init["accountable_partner"] = partner
    related = [r for r in p.related_notices if not r.get("restricted")]
    if related:
        init["earlier_notice"] = related[0]["id"]
    qs = v("questions") or p.ai_value("questions") or []
    if qs:
        init["questions"] = "\n".join(f"{q['number']}. {q['text']}" for q in qs if isinstance(q, dict))
    receipt = p.document.receipts.order_by("received_at").first()
    if receipt:
        init["receipt_date"] = timezone.localdate(receipt.received_at)
    if p.human_values:  # a verifier already typed something (e.g. failed approval)
        init.update({k: v for k, v in p.human_values.items() if v not in (None, "")})
    return init


def _choices(user, p, assessee):
    cases = visible_cases(user).filter(status=Case.OPEN)
    cases = cases.filter(assessee=assessee) if assessee else cases.none()
    case_choices = [(c.pk, f"{c.case_code} – {c.proceeding_type.code} {c.period}") for c in
                    cases.select_related("proceeding_type")[:100]]
    ids = [r["id"] for r in p.related_notices]
    notices = visible_notices(user).filter(Q(pk__in=ids) | Q(case__in=cases)).select_related("case", "section")[:100]
    notice_choices = [(n.pk, f"{n.case.case_code}: {n}") for n in notices]
    return case_choices, notice_choices


def verify(request, pk):
    require_cap(request.user, "verify_notices")
    p = get_object_or_404(Proposal.objects.select_related("document", "suggested_assessee", "suggested_case"), pk=pk)
    if _restricted_hidden(request.user, p):
        raise PermissionDenied("This notice belongs to a restricted case.")
    doc = p.document
    from apps.masters.models import Assessee
    picked = request.GET.get("assessee")
    if picked and p.status in Proposal.OPEN and request.method == "GET":
        a = Assessee.objects.filter(pk=picked, is_active=True).first()
        if a:
            p = services.rematch(request.user, p, a)
            messages.success(request, f"Assessee set to {a.name} ({a.pan}). Check the case and approve.")
            return redirect("intake_verify", pk=p.pk)
    pan = (request.POST.get("pan") or "").strip().upper()
    assessee = (Assessee.objects.filter(pan=pan).first() if pan else None) or p.suggested_assessee
    case_choices, notice_choices = _choices(request.user, p, assessee)
    form = ApproveForm(request.POST or None, initial=_initial(p), case_choices=case_choices,
                       notice_choices=notice_choices)
    if request.method == "POST" and p.status in Proposal.OPEN and form.is_valid():
        try:
            notice, tasks = services.approve(request.user, p, form.cleaned_data, form.assessee)
        except (ValidationError, PermissionDenied) as e:
            msgs = e.messages if hasattr(e, "messages") else [str(e)]
            form.add_error(None, "; ".join(msgs))
        else:
            messages.success(request, f"Approved and filed. {len(tasks)} task(s) created; allot them below."
                             if tasks else "Approved and filed.")
            nxt = Proposal.objects.filter(status=Proposal.PENDING).exclude(pk=p.pk).order_by("created_at").first()
            after = reverse("intake_verify", args=[nxt.pk]) if nxt and request.POST.get("next") else \
                reverse("notice_detail", args=[notice.pk])
            if tasks and has_cap(request.user, "allot_tasks"):
                return redirect(reverse("notice_allot", args=[notice.pk]) + "?next=" + after)
            return redirect(after)
    fields = _rows(p)
    _log_view(request, doc)
    add_url = ""
    if not p.suggested_assessee_id and has_cap(request.user, "edit_masters_basic"):
        from urllib.parse import urlencode
        q = {"next": reverse("intake_verify", args=[p.pk])}
        if p.value("name"):
            q["name"] = p.value("name")
        if p.value("pan"):
            q["pan"] = p.value("pan")
        add_url = reverse("master_new", args=["assessee"]) + "?" + urlencode(q)
    from .models import AISettings
    return render(request, "intake/verify.html", {"add_url": add_url, "ai_on": AISettings.get().any_on(),
        "p": p, "doc": doc, "form": form, "fields": fields, "pages": range(1, doc.preview_pages + 1),
        "decision": DecisionForm(), "password_form": PasswordForm() if doc.is_encrypted and not hasattr(doc, "text")
        else None, "period": period_label(p.rule_extraction), "corrections": services.corrections(p),
        "receipts": doc.receipts.select_related("source")})


# AI field name -> (rule field name, approve-form field name)
AI_TO_RULE = {"assessee_name": ("name", ""), "pan": ("pan", "pan"), "assessment_year": ("assessment_year", "assessment_year"),
              "tax_year": ("tax_year", "tax_year"), "block_period": ("block_period", "block_period"),
              "act": ("act", "act"), "section": ("section", "section"), "din": ("din", "din"),
              "notice_date": ("notice_date", "notice_date"), "service_date": ("service_date", "service_date"),
              "receipt_date": ("receipt_date", "receipt_date"),
              "response_deadline": ("stated_deadline", "stated_deadline"), "hearing_date": ("hearing_date", ""),
              "hearing_time": ("hearing_time", ""), "authority": ("authority", ""),
              "demand_amount": ("demand_amount", "demand_amount"), "penalty_amount": ("penalty_amount", "penalty_amount")}
NOT_IN_TABLE = {"questions", "other_pans", "summary", "suggested_proceeding", "other_names", "documents_requested",
                "suggested_tasks"}


def _rows(p):
    """[(rule key, rule field or None, ai field or None, form field)] for the side-by-side table."""
    ai = p.ai_extraction or {}
    by_rule = {}
    for ak, (rk, ff) in AI_TO_RULE.items():
        if isinstance(ai.get(ak), dict):
            by_rule[rk] = (ai[ak], ff)
    rows = []
    for k, f in p.rule_extraction.items():
        if k in NOT_IN_TABLE or not isinstance(f, dict) or f.get("value") in (None, ""):
            continue
        a, ff = by_rule.pop(k, (None, ""))
        rows.append((k, f, a, ff))
    for k, (a, ff) in by_rule.items():
        rows.append((k, None, a, ff))
    return rows


def _log_view(request, doc):
    AccessLog.objects.create(document=doc, user=request.user, action=AccessLog.VIEW, ip=_ip(request))


def _ip(request):
    return request.META.get("REMOTE_ADDR")


@require_POST
def decide(request, pk, action):
    require_cap(request.user, "verify_notices")
    p = get_object_or_404(Proposal, pk=pk)
    if _restricted_hidden(request.user, p):
        raise PermissionDenied
    form = DecisionForm(request.POST)
    form.is_valid()
    reason = form.cleaned_data.get("reason", "")
    try:
        if action == "reject":
            services.reject(request.user, p, reason)
        elif action == "reclassify":
            services.reclassify(request.user, p, reason)
        elif action == "defer":
            services.defer(request.user, p, form.cleaned_data.get("defer_until"), reason)
        elif action == "unclassify":
            services.unclassify(request.user, p, reason)
        elif action == "reopen":
            services.reopen_deferred(request.user, p)
        else:
            raise Http404
    except ValidationError as e:
        messages.error(request, "; ".join(e.messages))
        return redirect("intake_verify", pk=p.pk)
    messages.success(request, "Saved.")
    return redirect("intake_inbox")


@require_POST
def password(request, pk):
    require_cap(request.user, "verify_notices")
    p = get_object_or_404(Proposal, pk=pk, status__in=Proposal.OPEN)
    form = PasswordForm(request.POST)
    if form.is_valid() and pipeline.retry_with_password(p, form.cleaned_data["password"]):
        audit_event("PDF_PASSWORD_ENTERED", p, user=request.user)  # the password itself is never recorded
        messages.success(request, "File opened and read. Check the details.")
    else:
        messages.error(request, "That password did not open the file.")
    return redirect("intake_verify", pk=p.pk)


def preview(request, pk, page):
    require_cap(request.user, "verify_notices")
    p = get_object_or_404(Proposal, pk=pk)
    if _restricted_hidden(request.user, p) or p.status in (Proposal.RECLASSIFIED,):
        raise PermissionDenied
    path = pipeline.preview_path(p.document, page)
    if not path.exists():
        raise Http404
    return FileResponse(open(path, "rb"), content_type="image/png")


def original(request, pk):
    """The staged copy of an item still in the inbox (filed notices are opened from the vault)."""
    require_cap(request.user, "verify_notices")
    require_cap(request.user, "download_documents")
    p = get_object_or_404(Proposal, pk=pk)
    if _restricted_hidden(request.user, p) or not p.document.staging_path:
        raise PermissionDenied
    path = pipeline._staging(p.document.staging_path)
    if not path.exists():
        raise Http404
    AccessLog.objects.create(document=p.document, user=request.user, action=AccessLog.DOWNLOAD, ip=_ip(request))
    audit_event("DOCUMENT_DOWNLOAD", p.document, user=request.user)
    return FileResponse(open(path, "rb"), as_attachment=request.GET.get("inline") != "1",
                        filename=p.document.original_name)


@require_POST
def receipt_action(request, pk, action):
    require_cap(request.user, "verify_notices")
    r = get_object_or_404(Receipt, pk=pk)
    if action == "process" and r.stage == Receipt.STOPPED and r.gate_result == Receipt.NOT_A_NOTICE:
        pipeline.send_for_processing(r, request.user)
        audit_event("RECEIPT_SENT_FOR_PROCESSING", r, user=request.user)
        messages.success(request, "Sent for processing as a notice.")
    elif action == "retry" and r.stage == Receipt.FAILED:
        r.stage = Receipt.RECEIVED if not r.staging_path else Receipt.COPIED
        r.save(update_fields=["stage"])
        pipeline.enqueue_receipt(r)
        messages.success(request, "Queued again.")
    else:
        raise Http404
    return redirect(reverse("intake_inbox") + "?tab=not_processed")


def add_notice(request):
    require_cap(request.user, "upload_documents")
    form = UploadForm(request.POST or None, request.FILES or None, initial={"case": request.GET.get("case")})
    case = None
    cid = request.POST.get("case") or request.GET.get("case")
    if cid:
        case = visible_cases(request.user).filter(pk=cid).first()
    if request.method == "POST" and form.is_valid():
        try:
            r = pipeline.create_manual_receipt(form.cleaned_data["file"], request.user, case_hint=case)
        except Invalid as e:
            form.add_error("file", str(e))
        else:
            audit_event("NOTICE_UPLOADED", r, user=request.user)
            messages.success(request, "Uploaded. It will appear in the Verification Inbox in a minute "
                                      "after it is read.")
            return redirect("intake_add")
    mine = Receipt.objects.filter(uploaded_by=request.user).select_related("document")[:15]
    return render(request, "intake/add.html", {"form": form, "case": case, "mine": mine})


# ------------------------------------------------------------------ admin: sources and No-Read Zones

def settings_page(request):
    require_cap(request.user, "manage_settings")
    return render(request, "intake/settings.html", {
        "sources": Source.objects.filter(kind=Source.FOLDER), "zones": NoReadZone.objects.all(),
        "source_form": SourceForm(prefix="s"), "zone_form": ZoneForm(prefix="z")})


def source_edit(request, pk=None):
    require_cap(request.user, "manage_settings")
    obj = get_object_or_404(Source, pk=pk, kind=Source.FOLDER) if pk else Source(kind=Source.FOLDER)
    form = SourceForm(request.POST or None, instance=obj, prefix="s")
    if request.method == "POST" and form.is_valid():
        import os
        path = form.cleaned_data["folder_path"].strip()
        if not os.path.isdir(path):
            if form.cleaned_data.get("create_folder"):
                try:
                    os.makedirs(path, exist_ok=True)
                except OSError as e:
                    form.add_error("folder_path", f"Could not create the folder: {e.strerror}")
            else:
                form.add_error("folder_path", "Folder does not exist.")
        if not form.errors:
            s = form.save(commit=False)
            s.kind, s.folder_path = Source.FOLDER, path
            s.save()
            audit_event("SOURCE_SAVED", s, user=request.user, diff={"path": path, "recursive": s.recursive,
                                                                     "enabled": s.enabled})
            messages.success(request, "Folder saved.")
            return redirect("intake_settings")
    return render(request, "intake/form.html", {"form": form, "title": "Incoming folder"})


def zone_edit(request, pk=None):
    require_cap(request.user, "manage_settings")
    obj = get_object_or_404(NoReadZone, pk=pk) if pk else NoReadZone()
    form = ZoneForm(request.POST or None, instance=obj, prefix="z")
    if request.method == "POST" and form.is_valid():
        z = form.save()
        audit_event("NO_READ_ZONE_SAVED", z, user=request.user, diff={"value": z.value, "allow_hash": z.allow_hash})
        messages.success(request, "No-Read Zone saved.")
        return redirect("intake_settings")
    return render(request, "intake/form.html", {"form": form, "title": "No-Read Zone"})


@require_POST
def zone_delete(request, pk):
    require_cap(request.user, "manage_settings")
    z = get_object_or_404(NoReadZone, pk=pk)
    audit_event("NO_READ_ZONE_REMOVED", z, user=request.user, diff={"value": z.value})
    z.delete()
    messages.success(request, "No-Read Zone removed.")
    return redirect("intake_settings")


def status(request):
    if not (has_cap(request.user, "manage_settings") or has_cap(request.user, "verify_notices")):
        raise PermissionDenied
    if request.method == "POST":
        require_cap(request.user, "manage_settings")
        if request.POST.get("action") == "poll":
            n = pipeline.poll_all()
            messages.success(request, f"Checked the folders. {n} new file(s).")
        elif request.POST.get("action") == "retry":
            n = Job.objects.filter(status=Job.FAILED).update(status=Job.QUEUED, attempts=0, next_run_at=timezone.now())
            messages.success(request, f"{n} failed job(s) queued again.")
        return redirect("intake_status")
    hb = WorkerHeartbeat.objects.filter(name="worker").first()
    stale = not hb or (timezone.now() - hb.at).total_seconds() > 600
    return render(request, "intake/status.html", {
        "hb": hb, "stale": stale, "sources": Source.objects.filter(kind=Source.FOLDER),
        "accounts": MailAccount.objects.all(),
        "jobs": dict(Job.objects.values_list("status").annotate(n=Count("id"))),
        "failed": Job.objects.filter(status=Job.FAILED).order_by("-created_at")[:20],
        "stages": Receipt.objects.values("stage").annotate(n=Count("id")).order_by("stage")})


def setup(request):
    """Initial setup: the three working folders (Admin)."""
    import os

    from apps.core import paths
    from apps.core.models import AppFolders

    from .forms import SetupForm

    require_cap(request.user, "manage_settings")
    cfg = AppFolders.get()
    src = Source.objects.filter(kind=Source.FOLDER).order_by("pk").first()
    current = {"incoming_path": src.folder_path if src else "", "vault_path": str(paths.vault_root()),
               "staging_path": str(paths.staging_root())}
    initial = {"incoming_path": current["incoming_path"] or str(paths.default_incoming()),
               "vault_path": current["vault_path"], "staging_path": current["staging_path"]}
    form = SetupForm(request.POST or None, initial=initial, current=current)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        for key in ("incoming_path", "vault_path", "staging_path"):
            try:
                os.makedirs(d[key], exist_ok=True)
                probe = os.path.join(d[key], f".ca_write_check_{os.getpid()}")
                with open(probe, "x") as fh:  # our own probe file, removed at once
                    fh.write("ok")
                os.remove(probe)
            except OSError as e:
                form.add_error(key, f"Cannot create or write to this folder: {e.strerror or e}")
        if not form.errors:
            cfg.vault_path, cfg.staging_path = d["vault_path"], d["staging_path"]
            cfg.incoming_path = d["incoming_path"]
            cfg.completed_at = cfg.completed_at or timezone.now()
            cfg.save()
            if src:
                src.folder_path, src.enabled = d["incoming_path"], True
                src.save(update_fields=["folder_path", "enabled"])
            else:
                src = Source.objects.create(kind=Source.FOLDER, name="Incoming Notices", folder_path=d["incoming_path"])
            audit_event("INITIAL_SETUP_SAVED", cfg, user=request.user, diff={k: d[k] for k in
                                                                            ("incoming_path", "vault_path",
                                                                             "staging_path")})
            messages.success(request, "Folders saved and created. New notices saved in the Incoming folder will "
                                      "appear in the Verification Inbox once the background worker is running.")
            return redirect("intake_setup")
    return render(request, "intake/setup.html", {"form": form, "cfg": cfg})


# ------------------------------------------------------------------ Gmail (Admin)

def mail_settings(request):
    from .forms import MailSettingsForm, SenderRuleForm
    from .models import MailAccount, MailSettings, SenderRule

    require_cap(request.user, "manage_settings")
    cfg = MailSettings.get()
    sform = MailSettingsForm(request.POST if request.POST.get("form") == "settings" else None, instance=cfg,
                             prefix="m")
    rform = SenderRuleForm(request.POST if request.POST.get("form") == "sender" else None, prefix="r")
    if request.method == "POST":
        if request.POST.get("form") == "settings" and sform.is_valid():
            sform.save()
            audit_event("MAIL_SETTINGS_SAVED", cfg, user=request.user, diff=sform.cleaned_data)
            messages.success(request, "Mail settings saved.")
            return redirect("intake_mail")
        if request.POST.get("form") == "sender" and rform.is_valid():
            r = rform.save()
            audit_event("SENDER_RULE_ADDED", r, user=request.user, diff={"pattern": r.pattern})
            messages.success(request, f"{r.pattern} added to the allow-list.")
            return redirect("intake_mail")
    return render(request, "intake/mail.html", {
        "accounts": MailAccount.objects.all(), "senders": SenderRule.objects.all(), "sform": sform, "rform": rform,
        "max_accounts": django_settings.CA_MAIL_MAX_ACCOUNTS})


def mail_account_edit(request, pk=None):
    from apps.core import secrets

    from .forms import MailAccountForm
    from .models import MailAccount

    require_cap(request.user, "manage_settings")
    obj = get_object_or_404(MailAccount, pk=pk) if pk else MailAccount()
    form = MailAccountForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        a = form.save(commit=False)
        if form.cleaned_data.get("password"):
            a.secret = secrets.encrypt(form.cleaned_data["password"])
        a.save()
        audit_event("MAIL_ACCOUNT_SAVED", a, user=request.user, diff={
            "address": a.address, "enabled": a.enabled, "mailbox": a.mailbox, "label_filter": a.label_filter,
            "no_read_labels": a.no_read_labels, "password_changed": bool(form.cleaned_data.get("password"))})
        messages.success(request, f"{a.address} saved. Use 'Test connection' to check it.")
        return redirect("intake_mail")
    return render(request, "intake/form.html", {"form": form, "title": "Gmail ID", "back": "intake_mail"})


@require_POST
def mail_account_action(request, pk, action):
    from . import mail
    from .models import MailAccount

    require_cap(request.user, "manage_settings")
    a = get_object_or_404(MailAccount, pk=pk)
    try:
        if action == "test":
            messages.success(request, f"{a.address}: {mail.test_connection(a)}")
        elif action == "sync":
            n = mail.poll_account(a)
            a.refresh_from_db()
            if a.last_error:
                messages.error(request, f"{a.address}: {a.last_error}")
            else:
                messages.success(request, f"{a.address}: checked. {n} attachment(s) sent for reading.")
        elif action == "disconnect":
            a.secret, a.enabled = "", False
            a.save(update_fields=["secret", "enabled"])
            audit_event("MAIL_ACCOUNT_DISCONNECTED", a, user=request.user)
            messages.success(request, f"{a.address} disconnected; its App Password was deleted. "
                                      "Also revoke it in the Google account.")
        else:
            raise Http404
    except (mail.MailError, ValueError) as e:
        messages.error(request, f"{a.address}: {e}")
    return redirect("intake_mail")


@require_POST
def sender_delete(request, pk):
    from .models import SenderRule

    require_cap(request.user, "manage_settings")
    r = get_object_or_404(SenderRule, pk=pk)
    audit_event("SENDER_RULE_REMOVED", r, user=request.user, diff={"pattern": r.pattern})
    r.delete()
    messages.success(request, "Removed from the allow-list.")
    return redirect("intake_mail")


def mail_log(request):
    from .models import MailMessage

    if not (has_cap(request.user, "manage_settings") or has_cap(request.user, "verify_notices")):
        raise PermissionDenied
    qs = MailMessage.objects.select_related("account")
    gate = request.GET.get("gate")
    if gate:
        qs = qs.filter(gate_result=gate)
    return render(request, "intake/mail_log.html", {"rows": qs[:300], "gate": gate})


# ------------------------------------------------------------------ AI (Admin)

def ai_settings(request):
    from apps.core import secrets

    from . import ai
    from .forms import AISettingsForm
    from .models import AISettings

    require_cap(request.user, "manage_settings")
    cfg = AISettings.get()
    form = AISettingsForm(request.POST or None, instance=cfg)
    if request.method == "POST":
        test = request.POST.get("test")
        if form.is_valid():
            a = form.save(commit=False)
            if form.cleaned_data.get("api_key"):
                a.cloud_api_key = secrets.encrypt(form.cleaned_data["api_key"])
            a.save()
            audit_event("AI_SETTINGS_SAVED", a, user=request.user, diff={
                "cloud_provider": a.cloud_provider, "cloud_model": a.cloud_model, "local_model": a.local_model,
                "modes": a.modes, "key_changed": bool(form.cleaned_data.get("api_key"))})
            if test in (AISettings.LOCAL, AISettings.CLOUD):
                try:
                    messages.success(request, ai.test_settings(a, test))
                except ai.AIError as e:
                    messages.error(request, f"Test failed: {e}")
                except ValueError as e:
                    messages.error(request, str(e))
            else:
                messages.success(request, "AI settings saved.")
            return redirect("intake_ai")
    return render(request, "intake/ai.html", {"form": form, "cfg": cfg,
                                              "mode_fields": [form[f"mode_{c}"] for c in AISettings.CATEGORY_KEYS]})


@require_POST
def ai_rerun(request, pk):
    from . import ai

    require_cap(request.user, "verify_notices")
    p = get_object_or_404(Proposal.objects.select_related("document"), pk=pk)
    if _restricted_hidden(request.user, p):
        raise PermissionDenied("This notice belongs to a restricted case.")
    ai.run_for(p)
    p.refresh_from_db()
    (messages.success if p.ai_extraction else messages.warning)(request, p.ai_status or "AI is off for this type.")
    return redirect("intake_verify", pk=p.pk)
