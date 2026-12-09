"""Login, dashboard, company switch, users & rights, audit log, settings and backups."""
import datetime
import mimetypes
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import Permission, User
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from masters.models import Employee

from . import backup as bk
from .audit import audit_user, log_event
from .forms import SettingsForm, UserForm
from .middleware import companies_for
from .models import AppSetting, AuditLog, BackupRecord, LoginFailure, Right, UserCompanyAccess
from .permissions import admin_required, right_required


# ================================================================ login
def _locked(username):
    since = timezone.now() - datetime.timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
    return LoginFailure.objects.filter(username__iexact=username, at__gte=since).count() >= settings.LOGIN_MAX_FAILURES


class LoginView(auth_views.LoginView):
    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        username = request.POST.get("username", "").strip()
        if username and _locked(username):
            return self.render_to_response(self.get_context_data(
                form=AuthenticationForm(request, initial={"username": username}),
                locked_msg=f"Too many wrong passwords. This login is paused for {settings.LOGIN_LOCK_MINUTES} minutes. "
                           "Ask Admin if you have forgotten your password."))
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        LoginFailure.objects.filter(username__iexact=form.get_user().username).delete()
        resp = super().form_valid(form)
        with audit_user(form.get_user()):
            log_event("login", "User", form.get_user().username, object_id=form.get_user().pk)
        return resp

    def form_invalid(self, form):
        username = self.request.POST.get("username", "").strip()
        if username:
            LoginFailure.objects.create(username=username, ip=self.request.META.get("REMOTE_ADDR", ""))
            log_event("login_failed", "User", username)
        return super().form_invalid(form)


# ================================================================ dashboard
def dashboard(request):
    s = AppSetting.get()
    last = BackupRecord.objects.filter(ok=True).exclude(kind="restore").first()
    failed = BackupRecord.objects.filter(ok=False).first()
    stale = last is None or timezone.now() - last.at > datetime.timedelta(hours=24)
    ctx = {"last_backup": last, "backup_stale": stale, "last_failed": failed if failed and (not last or failed.at > last.at) else None,
           "settings_obj": s}
    c = request.company
    if c:
        emps = Employee.objects.filter(company=c)
        ctx["counts"] = {
            "active": emps.filter(status="Active").count(),
            "interns": emps.filter(status="Active", employee_type="Intern").count(),
            "inactive": emps.filter(status="Inactive").count(),
            "departments": c.department_set.count(), "projects": c.project_set.count(), "teams": c.team_set.count(),
            "aliases": c.employeealias_set.count(),
        }
        ctx["recent"] = AuditLog.objects.filter(company=c).select_related("user")[:8]
        ctx.update(day_summary(request, c))
    return render(request, "core/dashboard.html", ctx)


def day_summary(request, c):
    """Dashboard figures for one day (default today): imports done, counts and pending work."""
    from core.dates import parse_date
    from feeds.compoff import ledger
    from feeds.models import CompOffCredit
    from reports.engine import DayData
    from standup.models import Discrepancy, ExceptionCase, ImportBatch
    try:
        day = parse_date(request.GET.get("day")) or timezone.localdate()
    except ValueError:
        day = timezone.localdate()
    emps = [e for e in Employee.objects.filter(company=c).select_related("team_leader", "project") if e.is_active_on(day)]
    D = DayData(c, emps, day, day)
    imported = {}
    for kind, _label in ImportBatch.KINDS:
        if kind == "standup":
            done = bool(D.standup)
        elif kind == "daily":
            done = bool(D.daily)
        else:
            done = bool(D.hours)
        imported[kind] = done or ImportBatch.objects.filter(company=c, kind=kind, state="confirmed", file_date=day).exists()
    working = D.cal.is_working(day)
    expected = [e for e in emps if D.expected(e, day)]
    att = [a for a in D.att.values()]
    present = sum(1 for a in att if "P" in (a.first_half, a.second_half))
    on_leave = sum(1 for a in att if a.first_half not in ("P", "EX") or a.second_half not in ("P", "EX"))
    ex = sum(1 for a in att if "EX" in (a.first_half, a.second_half))
    unmarked = sum(1 for e in emps if working and day >= c.tracking_start and (e.pk, day) not in D.att)
    present_emps = [e for e in emps if D.present(e, day)]
    soon = ledger(c, emps, day)
    return {"day": day, "day_kind": D.cal.kind(day), "holiday_name": D.cal.holidays.get(day, ""), "imported": imported,
            "day_counts": {
                "present": present, "leave": on_leave, "ex": ex, "unmarked": unmarked,
                "no_standup": sum(1 for e in expected if (e.pk, day) not in D.standup) if working else 0,
                "no_daily": sum(1 for e in present_emps if (e.pk, day) not in D.daily),
                "no_timesheet": sum(1 for e in present_emps if (e.pk, day) not in D.hours),
            },
            "pending": {
                "ex": ExceptionCase.objects.filter(company=c, state="open").count(),
                "disc": Discrepancy.objects.filter(company=c, state="pending").count(),
                "co": CompOffCredit.objects.filter(company=c, state="pending").count(),
                "co_expiring": sum(x.expiring_soon for x in soon.values()),
                "drafts": ImportBatch.objects.filter(company=c, state="draft").count(),
            }}


@require_POST
def select_company(request):
    cid = request.POST.get("company")
    if cid and companies_for(request.user).filter(pk=cid, is_active=True).exists():
        request.session["company_id"] = int(cid)
    nxt = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = "/"
    return redirect(nxt)


@right_required("view_data", need_company=False)
def media(request, path):
    """Uploaded files (logos) are only shown to logged-in users."""
    full = (Path(settings.MEDIA_ROOT) / path).resolve()
    if not str(full).startswith(str(Path(settings.MEDIA_ROOT).resolve())) or not full.is_file():
        raise Http404
    return FileResponse(open(full, "rb"), content_type=mimetypes.guess_type(full.name)[0] or "application/octet-stream")


# ================================================================ users & rights
def _right_perms():
    return {p.codename: p for p in Permission.objects.filter(content_type__app_label="core", codename__in=Right.codes())}


def _rights_by_group():
    groups = {}
    for code, label, group, _roles in Right.RIGHTS:
        groups.setdefault(group, []).append((code, label))
    return groups


@right_required("manage_users", need_company=False)
def user_list(request):
    users = User.objects.order_by("-is_active", "username").prefetch_related("company_access__company", "user_permissions")
    for u in users:
        u.rights_count = len(Right.codes()) if u.is_superuser else sum(1 for p in u.user_permissions.all() if p.codename in Right.codes())
        u.company_names = "All companies" if u.is_superuser else ", ".join(a.company.code for a in u.company_access.all()) or "—"
    return render(request, "core/user_list.html", {"users": users, "total_rights": len(Right.codes())})


@right_required("manage_users", need_company=False)
def user_edit(request, pk=None):
    obj = get_object_or_404(User, pk=pk) if pk else User()
    if obj.pk and obj.is_superuser and not request.user.is_superuser:
        raise Http404
    form = UserForm(request.POST or None, instance=obj)
    if not request.user.is_superuser:
        form.fields["is_superuser"].disabled = True
    if request.method == "POST" and form.is_valid():
        before = {"admin": obj.is_superuser, "active": obj.is_active} if pk else {}
        user = form.save(commit=False)
        if request.user.is_superuser:
            user.is_superuser = form.cleaned_data["is_superuser"]
            user.is_staff = user.is_superuser
        if user.pk == request.user.pk and not user.is_superuser and request.user.is_superuser:
            if not User.objects.filter(is_superuser=True, is_active=True).exclude(pk=user.pk).exists():
                messages.error(request, "You are the only Admin. Make someone else Admin first.")
                return redirect("user_edit", pk=user.pk)
        if form.cleaned_data.get("password1"):
            user.set_password(form.cleaned_data["password1"])
        user.save()
        old_companies = set(UserCompanyAccess.objects.filter(user=user).values_list("company__code", flat=True))
        new = set(form.cleaned_data["companies"])
        UserCompanyAccess.objects.filter(user=user).exclude(company__in=new).delete()
        for c in new:
            UserCompanyAccess.objects.get_or_create(user=user, company=c)
        role = form.cleaned_data.get("role")
        if role and role != "keep":
            _set_rights(user, Right.preset(role) if role != "none" else [])
        changes = {}
        if before:
            if before["admin"] != user.is_superuser:
                changes["Admin"] = [before["admin"], user.is_superuser]
            if before["active"] != user.is_active:
                changes["Can log in"] = [before["active"], user.is_active]
        new_codes = {c.code for c in new}
        if old_companies != new_codes:
            changes["Companies"] = [", ".join(sorted(old_companies)), ", ".join(sorted(new_codes))]
        if form.cleaned_data.get("password1"):
            changes["Password"] = ["", "changed"]
        if role and role != "keep":
            changes["Rights preset"] = ["", dict(UserForm.ROLE_CHOICES)[role]]
        log_event("create" if not pk else "update", "User", user.username, changes, object_id=user.pk)
        messages.success(request, f"User {user.username} saved.")
        return redirect("user_list")
    return render(request, "core/user_form.html", {"form": form, "obj": obj})


def _set_rights(user, codes):
    perms = _right_perms()
    keep = [p for p in user.user_permissions.all() if p.codename not in perms]
    user.user_permissions.set(keep + [perms[c] for c in codes if c in perms])


@right_required("manage_users", need_company=False)
def permissions_matrix(request):
    """One tick-box per right, per user."""
    users = list(User.objects.filter(is_active=True).order_by("username").prefetch_related("user_permissions"))
    perms = _right_perms()
    if request.method == "POST":
        changed = 0
        for u in users:
            if u.is_superuser:
                continue
            old = {p.codename for p in u.user_permissions.all() if p.codename in perms}
            new = {c for c in Right.codes() if request.POST.get(f"r_{u.pk}_{c}")}
            if old != new:
                _set_rights(u, sorted(new))
                labels = {c: label for c, label, *_ in Right.RIGHTS}
                log_event("rights", "User rights", u.username, {
                    "Added": ["", "; ".join(labels[c] for c in sorted(new - old))],
                    "Removed": ["; ".join(labels[c] for c in sorted(old - new)), ""]}, object_id=u.pk)
                changed += 1
        messages.success(request, f"Rights saved ({changed} user{'s' if changed != 1 else ''} changed).")
        return redirect("permissions")
    for u in users:
        u.codes = Right.codes() if u.is_superuser else {p.codename for p in u.user_permissions.all()}
    return render(request, "core/permissions.html", {"users": users, "groups": _rights_by_group()})


class PasswordChange(auth_views.PasswordChangeView):
    template_name = "core/password_change.html"
    success_url = "/"

    def form_valid(self, form):
        messages.success(self.request, "Your password has been changed.")
        log_event("update", "User", self.request.user.username, {"Password": ["", "changed"]}, object_id=self.request.user.pk)
        return super().form_valid(form)


# ================================================================ audit log
@right_required("view_audit", need_company=False)
def audit_log(request):
    f = request.GET
    qs = AuditLog.objects.select_related("user", "company")
    scope = f.get("scope", "company")
    if scope == "company" and request.company:
        qs = qs.filter(Q(company=request.company) | Q(company__isnull=True))
    if f.get("user"):
        qs = qs.filter(user_id=f["user"])
    if f.get("model"):
        qs = qs.filter(model=f["model"])
    if f.get("action"):
        qs = qs.filter(action=f["action"])
    from core.dates import parse_date
    try:
        if f.get("from"):
            qs = qs.filter(at__date__gte=parse_date(f["from"]))
        if f.get("to"):
            qs = qs.filter(at__date__lte=parse_date(f["to"]))
    except ValueError as e:
        messages.error(request, str(e))
    if f.get("q"):
        qs = qs.filter(Q(object_repr__icontains=f["q"]) | Q(reason__icontains=f["q"]) | Q(changes__icontains=f["q"]))
    if f.get("export"):
        return _audit_xlsx(qs[:50000], request)
    return render(request, "core/audit_log.html", {
        "page": Paginator(qs, 50).get_page(f.get("page")), "f": f, "scope": scope,
        "users": User.objects.order_by("username"), "actions": AuditLog.ACTIONS,
        "models": AuditLog.objects.order_by("model").values_list("model", flat=True).distinct(),
    })


def _audit_xlsx(qs, request):
    from core import excel
    from masters.views import xlsx_response
    wb, ws = excel.new_workbook()
    ws.title = "Audit log"
    excel.add_title(ws, "Upasthiti – Audit log", f"Exported {timezone.localtime():%d-%m-%Y %H:%M}")
    headers = ["When", "User", "Company", "Action", "Record type", "Record", "Field", "Old value", "New value", "Reason", "IP"]
    ws.append([])
    ws.append(headers)
    excel.style_header_row(ws, 4, 1, len(headers))
    for a in qs:
        base = [timezone.localtime(a.at).strftime("%d-%m-%Y %H:%M:%S"), a.user.username if a.user else "system",
                a.company.code if a.company else "", a.get_action_display(), a.model, a.object_repr]
        if a.changes:
            for field, (old, new) in a.changes.items():
                ws.append(base + [field, str(old), str(new), a.reason, a.ip])
        else:
            ws.append(base + ["", "", "", a.reason, a.ip])
    excel.set_widths(ws, [18, 14, 10, 12, 16, 30, 20, 25, 25, 30, 14])
    ws.freeze_panes = "A5"
    excel.add_footer_row(ws, request.user)
    return xlsx_response(wb, f"Upasthiti_Audit_Log_{datetime.date.today():%d-%m-%Y}.xlsx")


# ================================================================ settings & backups
@right_required("manage_backups", need_company=False)
def settings_view(request):
    s = AppSetting.get()
    form = SettingsForm(request.POST or None, instance=s)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("backups")
    return render(request, "core/settings.html", {"form": form, "config_path": settings.CFG["_meta"]["path"],
                                                  "db_engine": bk._engine(), "data_dir": settings.DATA_DIR})


@right_required("manage_backups", need_company=False)
def backups(request):
    folder = bk.backup_folder()
    return render(request, "core/backups.html", {
        "files": bk.list_backups(folder), "folder": folder, "records": BackupRecord.objects.select_related("user")[:30],
        "s": AppSetting.get(),
    })


@require_POST
@right_required("manage_backups", need_company=False)
def backup_now(request):
    rec = bk.make_backup("manual", request.user)
    if rec.ok:
        messages.success(request, f"Backup saved: {rec.file}")
        log_event("backup", "Backup", Path(rec.file).name)
    else:
        messages.error(request, f"Backup failed: {rec.message}")
    return redirect("backups")


@admin_required
def restore_view(request, name):
    folder = bk.backup_folder()
    path = folder / name
    if not name.startswith(bk.PREFIX) or not path.is_file():
        raise Http404
    if request.method == "POST":
        if request.POST.get("confirm", "").strip().upper() != "RESTORE":
            messages.error(request, "Type RESTORE in the box to confirm.")
            return redirect("restore", name=name)
        try:
            pre = bk.restore(path, request.user)
        except bk.BackupError as e:
            messages.error(request, f"Restore failed, nothing was changed: {e}")
            return redirect("backups")
        log_event("restore", "Backup", name, {"Safety backup taken first": ["", Path(pre.file).name]})
        messages.success(request, f"Restored from {name}. A safety backup of the data before the restore is in {Path(pre.file).name}. "
                                  "If you are asked to log in again, that is normal.")
        return redirect("backups")
    return render(request, "core/restore_confirm.html", {"name": name, "size": path.stat().st_size})


def forbidden(request, exception=None):
    return render(request, "core/403.html", {"message": str(exception) if exception else ""}, status=403)
