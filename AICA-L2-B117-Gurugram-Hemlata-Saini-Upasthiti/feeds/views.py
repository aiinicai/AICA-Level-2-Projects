"""
Screens:
  /imports/daily/            upload the evening daily-update Word file; history
  /imports/daily/<id>/       review → Save changes → Confirm (or Cancel)
  /imports/timesheet/        upload the timesheet Excel file; history
  /imports/timesheet/<id>/   review → Confirm
  /comp-off/                 pending comp-off credits: approve / reject; balances
"""
from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.audit import audit_reason
from core.dates import parse_date
from core.permissions import has_right, right_required
from masters.models import Employee
from standup.models import ImportBatch

from . import compoff, importer
from .models import CompOffCredit, DailyRow

KINDS = {
    "daily": {"title": "Daily update import", "ext": (".docx",), "label": "Daily-update Word file (.docx)",
              "intro": "Upload the evening 'Work Done' chat saved as a Word file. Upasthiti records who gave an update "
                       "on which day. Attendance is not changed."},
    "timesheet": {"title": "Timesheet import", "ext": (".xlsx", ".xlsm"), "label": "Timesheet Excel file (.xlsx)",
                  "intro": "Upload the timesheet export. Submitted rows are added up per employee per day "
                           "(rows with status 'Rejected' are not counted). Re-importing a day replaces its total."},
}


class UploadForm(forms.Form):
    file = forms.FileField()
    file_date = forms.CharField(label="File date", required=False,
                                widget=forms.TextInput(attrs={"placeholder": "DD-MM-YYYY", "autocomplete": "off"}))

    def __init__(self, *a, kind="daily", **kw):
        super().__init__(*a, **kw)
        self.kind = kind
        self.fields["file"].label = KINDS[kind]["label"]
        if kind == "daily":
            self.fields["file_date"].required = True
            self.fields["file_date"].help_text = "The day of the updates. Used when a block has no date."
        else:
            self.fields["file_date"].help_text = "Optional. Each row's own date is used."

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(KINDS[self.kind]["ext"]):
            raise forms.ValidationError(f"Please choose a {' or '.join(KINDS[self.kind]['ext'])} file.")
        return f

    def clean_file_date(self):
        try:
            return parse_date(self.cleaned_data.get("file_date"))
        except ValueError as e:
            raise forms.ValidationError(str(e))


def _list(request, kind):
    c = request.company
    can_import = has_right(request.user, "import_feeds")
    form = UploadForm(request.POST or None, request.FILES or None, kind=kind,
                      initial={"file_date": timezone.localdate().strftime("%d-%m-%Y")})
    if request.method == "POST":
        if not can_import:
            messages.error(request, "You do not have the right to import files.")
        elif form.is_valid():
            up = form.cleaned_data["file"]
            build = importer.build_daily if kind == "daily" else importer.build_timesheet
            try:
                batch = build(c, request.user, up, up.name, form.cleaned_data.get("file_date"))
            except Exception as ex:                    # damaged or wrong file
                messages.error(request, f"Could not read the file: {ex}")
            else:
                return redirect(f"{kind}_review", pk=batch.pk)
    batches = ImportBatch.objects.filter(company=c, kind=kind).select_related("created_by", "confirmed_by")
    page = Paginator(batches, 25).get_page(request.GET.get("page"))
    return render(request, "feeds/list.html", {"form": form, "page": page, "can_import": can_import, "kind": kind,
                                               "info": KINDS[kind]})


@right_required("view_data")
def daily_list(request):
    return _list(request, "daily")


@right_required("view_data")
def timesheet_list(request):
    return _list(request, "timesheet")


def _review(request, pk, kind):
    c = request.company
    batch = get_object_or_404(ImportBatch, pk=pk, company=c, kind=kind)
    editable = batch.state == ImportBatch.DRAFT and has_right(request.user, "import_feeds")
    if request.method == "POST":
        if not editable:
            messages.error(request, "This import can no longer be changed.")
            return redirect(f"{kind}_review", pk=pk)
        what = request.POST.get("do", "save")
        if what == "cancel":
            importer.cancel(batch)
            messages.success(request, "Import cancelled. Nothing was saved.")
            return redirect(f"{kind}_list")
        changed = _save(request, batch)
        blocks = importer.check(batch, request.user)
        if what == "confirm":
            try:
                importer.confirm(batch, request.user, request.POST.get("reason", ""))
            except importer.ConfirmError as ex:
                messages.error(request, str(ex))
            else:
                n = batch.counts
                if n.get("held"):
                    messages.warning(request, f"{n['held']} row{'s were' if n['held'] != 1 else ' was'} held back (red flags) "
                                              "and not saved. Mark them by hand in Attendance, or import the file again "
                                              "after fixing them — rows already saved show 'No change'.")
                messages.success(request, f"Saved: {n.get('saved', 0)} new, {n.get('replaced', 0)} replaced, "
                                          f"{n.get('unchanged', 0)} unchanged · {n.get('comp_off', 0)} comp-off credits proposed.")
            return redirect(f"{kind}_review", pk=pk)
        messages.success(request, f"{changed} change{'s' if changed != 1 else ''} saved. "
                         + (f"{blocks} row{'s' if blocks != 1 else ''} still need attention (they will be held back if you confirm now)."
                            if blocks else "Ready to confirm."))
        return redirect(f"{request.path}?show={request.POST.get('show', 'all')}")

    rows = list(importer.rows_of(batch).select_related("employee"))
    for r in rows:
        if r.employee_id and not r.candidates:          # matched by employee code: show it as the choice
            r.candidates = [{"id": r.employee_id, "name": r.employee.name, "employee_id": r.employee.employee_id,
                             "score": r.confidence or 100}]
        levels = {f["level"] for f in r.flags}
        r.level = "block" if "block" in levels and r.action == "save" else ("warn" if "warn" in levels else "")
        r.attention = bool(r.level) or not r.employee_id
        r.other_value = "" if not r.employee_id or any(c_["id"] == r.employee_id for c_ in r.candidates) else \
            f"{r.employee.employee_id} · {r.employee.name}"
    return render(request, "feeds/review.html", {
        "batch": batch, "rows": rows, "kind": kind, "info": KINDS[kind], "editable": editable,
        "emps": Employee.objects.filter(company=c).order_by("name"),
        "earlier": importer.earlier(batch), "overlap": importer.same_day_dates(batch) if batch.state == "draft" else [],
        "show": request.GET.get("show", "all"),
        "first_date": min((r.date for r in rows if r.date), default=None),
        "last_date": max((r.date for r in rows if r.date), default=None),
    })


def _save(request, batch):
    p = request.POST
    emps = {e.employee_id.upper(): e for e in Employee.objects.filter(company=batch.company)}
    by_pk = {str(e.pk): e for e in emps.values()}
    changed = 0
    with transaction.atomic():
        for r in importer.rows_of(batch).select_related("employee"):
            if f"act_{r.pk}" not in p:
                continue
            before = (r.employee_id, r.action, r.date)
            choice = p.get(f"emp_{r.pk}", "")
            if choice != p.get(f"shown_{r.pk}", ""):          # the operator changed the employee
                if choice == "other":
                    v = p.get(f"other_{r.pk}", "").split("·")[0].strip().upper()
                    emp = emps.get(v)
                    if emp is None and v:
                        messages.error(request, f"'{v}' is not an employee ID (row {r.number}).")
                else:
                    emp = by_pk.get(choice)
                if emp is not None or choice == "":
                    r.employee = emp
                    r.match_state = DailyRow.PICKED if emp else DailyRow.UNMATCHED
            elif choice == "other":
                v = p.get(f"other_{r.pk}", "").split("·")[0].strip().upper()
                emp = emps.get(v)
                if emp and emp.pk != r.employee_id:
                    r.employee, r.match_state = emp, DailyRow.PICKED
            r.action = p.get(f"act_{r.pk}", r.action)
            if batch.kind == "daily" and p.get(f"date_{r.pk}"):
                try:
                    r.date = parse_date(p[f"date_{r.pk}"]) or r.date
                except ValueError as ex:
                    messages.error(request, f"Row {r.number}: {ex}")
            if (r.employee_id, r.action, r.date) != before:
                if batch.kind == "daily" and r.date != before[2] and r.match_state != DailyRow.PICKED:
                    importer.rematch(r)
                r.save()
                changed += 1
    return changed


@right_required("view_data")
def daily_review(request, pk):
    return _review(request, pk, "daily")


@right_required("view_data")
def timesheet_review(request, pk):
    return _review(request, pk, "timesheet")


# ================================================================ comp off
@right_required("view_data")
def comp_off(request):
    c = request.company
    can_decide = has_right(request.user, "approve_comp_off")
    state = request.GET.get("state", "pending")
    if request.method == "POST":
        if not can_decide:
            messages.error(request, "You do not have the right to approve comp offs.")
            return redirect("comp_off")
        ids = request.POST.getlist("ids")
        what = request.POST.get("do")
        note = request.POST.get("note", "").strip()
        if not ids:
            messages.error(request, "Tick at least one credit.")
        elif what == "reject" and not note:
            messages.error(request, "Please write a note saying why the credits are rejected.")
        elif what in ("approve", "reject"):
            n = 0
            with transaction.atomic(), audit_reason(note or "Comp off approved"):
                for credit in CompOffCredit.objects.filter(company=c, pk__in=ids, state=CompOffCredit.PENDING):
                    if what == "approve":
                        d = request.POST.get(f"days_{credit.pk}")
                        if d in ("0.5", "1", "1.0"):
                            credit.days = d
                    compoff.decide(credit, request.user, what == "approve", note)
                    n += 1
            messages.success(request, f"{n} credit{'s' if n != 1 else ''} {'approved' if what == 'approve' else 'rejected'}.")
        return redirect(f"{request.path}?state={state}")
    qs = CompOffCredit.objects.filter(company=c).select_related("employee", "decided_by")
    if state != "all":
        qs = qs.filter(state=state)
    page = Paginator(qs, 100).get_page(request.GET.get("page"))
    counts = {s: CompOffCredit.objects.filter(company=c, state=s).count() for s, _ in CompOffCredit.STATES}
    return render(request, "feeds/comp_off.html", {"page": page, "state": state, "can_decide": can_decide, "counts": counts,
                                                   "expiry_days": c.comp_off_expiry_days})
