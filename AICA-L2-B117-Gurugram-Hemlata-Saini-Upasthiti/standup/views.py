"""
Screens for the stand-up import and what follows from it:

  /imports/standup/            upload a Word file; list of earlier imports
  /imports/standup/<id>/       review grid → Save changes → Confirm (or Cancel)
  /attendance/exceptions/      EX entries waiting for a final status
  /attendance/discrepancies/   chat's "yesterday" vs what is stored
  /attendance/unmarked/        working days with no status
"""
import datetime

from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from attendance import services as svc
from attendance.models import EXCEPTIONAL, AttendanceDay
from core.audit import audit_reason
from core.dates import parse_date
from core.permissions import has_right, right_required
from leave.calendar import CompanyCalendar
from masters.models import Employee

from . import importer
from .models import Discrepancy, ExceptionCase, ImportBatch, PosterAlias, StandupRow

DATE_WIDGET = forms.TextInput(attrs={"placeholder": "DD-MM-YYYY", "autocomplete": "off"})


class UploadForm(forms.Form):
    file = forms.FileField(label="Stand-up Word file (.docx)")
    file_date = forms.CharField(label="File date", widget=DATE_WIDGET,
                                help_text="The stand-up day. Used for posts without a date and to spot wrong dates.")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".docx"):
            raise forms.ValidationError("Please choose a Word .docx file (save .doc files as .docx first).")
        return f

    def clean_file_date(self):
        try:
            d = parse_date(self.cleaned_data["file_date"])
        except ValueError as e:
            raise forms.ValidationError(str(e))
        if not d:
            raise forms.ValidationError("Please give the file date.")
        return d


# ================================================================ upload + history
@right_required("view_data")
def standup_list(request):
    c = request.company
    can_import = has_right(request.user, "import_feeds")
    form = UploadForm(request.POST or None, request.FILES or None,
                      initial={"file_date": timezone.localdate().strftime("%d-%m-%Y")})
    if request.method == "POST":
        if not can_import:
            messages.error(request, "You do not have the right to import stand-up files.")
        elif form.is_valid():
            up = form.cleaned_data["file"]
            try:
                batch = importer.build(c, request.user, up, up.name, form.cleaned_data["file_date"])
            except Exception as ex:                       # a damaged or non-Word file
                messages.error(request, f"Could not read the file: {ex}")
            else:
                return redirect("standup_review", pk=batch.pk)
    batches = ImportBatch.objects.filter(company=c, kind="standup").select_related("created_by", "confirmed_by")
    page = Paginator(batches, 25).get_page(request.GET.get("page"))
    return render(request, "standup/list.html", {"form": form, "page": page, "can_import": can_import})


# ================================================================ review
def _status_codes():
    return [c for c, _ in svc.status_choices() if c not in ("H", "WO")]


def _employee_from(value, emps_by_id):
    """'Z00103 · Aayesha Salim Mistry' or 'Z00103' → Employee."""
    v = (value or "").strip()
    if not v:
        return None
    return emps_by_id.get(v.split("·")[0].strip().upper())


@right_required("view_data")
def standup_review(request, pk):
    c = request.company
    batch = get_object_or_404(ImportBatch, pk=pk, company=c, kind="standup")
    editable = batch.state == ImportBatch.DRAFT and has_right(request.user, "import_feeds")
    if request.method == "POST":
        if not editable:
            messages.error(request, "This import can no longer be changed.")
            return redirect("standup_review", pk=pk)
        what = request.POST.get("do", "save")
        if what == "cancel":
            importer.cancel(batch)
            messages.success(request, "Import cancelled. Nothing was saved.")
            return redirect("standup_list")
        changed = _save_review(request, batch)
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
                messages.success(request, f"Stand-up saved: {n.get('saved', 0)} new, {n.get('replaced', 0)} replaced, "
                                          f"{n.get('unchanged', 0)} unchanged, {n.get('discrepancies', 0)} discrepancies.")
            return redirect("standup_review", pk=pk)
        messages.success(request, f"{changed} change{'s' if changed != 1 else ''} saved. "
                                  + (f"{blocks} row{'s' if blocks != 1 else ''} still need attention (they will be held back if you confirm now)."
                            if blocks else "Ready to confirm."))
        return redirect(f"{request.path}?show={request.POST.get('show', 'all')}")

    posts = list(batch.posts.prefetch_related("rows__employee", "rows__employee__project").select_related("poster_employee"))
    emps = list(Employee.objects.filter(company=c).select_related("project").order_by("name"))
    rows_total = sum(len(p.rows.all()) for p in posts)
    earlier = importer.earlier_import(c, batch.file_hash, exclude_pk=batch.pk) if batch.state == ImportBatch.DRAFT else None
    same_day = ImportBatch.objects.filter(company=c, kind="standup", state=ImportBatch.CONFIRMED,
                                          file_date=batch.file_date).exclude(pk=batch.pk).first()
    for p in posts:
        for r in p.rows.all():
            levels = {f["level"] for f in r.flags}
            r.level = "block" if "block" in levels and r.action == "save" else ("warn" if "warn" in levels else "")
            r.attention = bool(r.level) or r.match_state in ("choose", "unmatched")
            r.has_conflict = any(f["text"].startswith(("Stored as", "Will replace")) for f in r.flags)
            r.other_value = "" if not r.employee_id or any(c_["id"] == r.employee_id for c_ in r.candidates) else \
                f"{r.employee.employee_id} · {r.employee.name}"
        p.date_issue = any(f.startswith("Date:") for f in p.flags)
    return render(request, "standup/review.html", {
        "batch": batch, "posts": posts, "emps": emps, "codes": _status_codes(), "editable": editable,
        "earlier": earlier, "same_day": same_day, "rows_total": rows_total, "show": request.GET.get("show", "all"),
        "can_locked": has_right(request.user, "edit_locked"),
    })


def _save_review(request, batch):
    """Apply the operator's edits from the review form. Returns how many rows / posts changed."""
    p = request.POST
    emps_by_id = {e.employee_id.upper(): e for e in Employee.objects.filter(company=batch.company)}
    codes = set(_status_codes())
    changed = 0
    # what the page showed: only a choice that differs from it is an operator change
    # (a corrected post date re-matches the names and must not be undone by the old selections)
    shown = {r.pk: (str(r.employee_id or ""), r.employee) for r in StandupRow.objects.filter(post__batch=batch).select_related("employee")}
    with transaction.atomic():
        for post in batch.posts.all():
            raw = p.get(f"date_{post.pk}")
            if raw is not None:
                try:
                    d = parse_date(raw)
                except ValueError as ex:
                    messages.error(request, f"{post.poster}'s post: {ex}")
                    d = None
                ok = p.get(f"dateok_{post.pk}") == "on"
                if d and (d != post.date or ok != post.date_confirmed):
                    moved = d != post.date
                    post.date, post.date_confirmed = d, ok or moved
                    post.save(update_fields=["date", "date_confirmed"])
                    if moved:
                        importer.rematch_post(post)
                    changed += 1
            for r in post.rows.all():
                if f"act_{r.pk}" not in p:
                    continue
                before = (r.employee_id, r.first_half, r.second_half, r.action, r.replace_existing)
                choice = p.get(f"emp_{r.pk}", "")
                was, was_emp = shown.get(r.pk, ("", None))
                other_was = f"{was_emp.employee_id} · {was_emp.name}" if was_emp else ""
                if choice == was or (choice == "other" and p.get(f"other_{r.pk}", "").strip() == other_was):
                    choice = None                       # not touched by the operator
                if choice is None:
                    emp = None
                elif choice == "other":
                    emp = _employee_from(p.get(f"other_{r.pk}"), emps_by_id)
                    if emp is None and p.get(f"other_{r.pk}"):
                        messages.error(request, f"'{p.get(f'other_{r.pk}')}' is not an employee ID (row {r.name_written}).")
                elif choice:
                    emp = next((e for e in emps_by_id.values() if str(e.pk) == choice), None)
                else:
                    emp = None
                first = p.get(f"st1_{r.pk}", r.first_half)
                second = p.get(f"st2_{r.pk}", "") or first
                if first in codes and second in codes:
                    r.first_half, r.second_half = first, second
                r.action = p.get(f"act_{r.pk}", r.action)
                r.replace_existing = p.get(f"rep_{r.pk}") == "on"
                if choice is not None and (emp is not None or choice == ""):
                    if (emp.pk if emp else None) != r.employee_id:
                        r.employee = emp
                        r.match_state = StandupRow.PICKED if emp else StandupRow.UNMATCHED
                after = (r.employee_id, r.first_half, r.second_half, r.action, r.replace_existing)
                if after != before:
                    if r.first_half != before[1] or r.second_half != before[2]:
                        r.status_reason = "Changed by operator"
                    r.save()
                    changed += 1
    return changed


@right_required("import_feeds")
def standup_cancel(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    batch = get_object_or_404(ImportBatch, pk=pk, company=request.company)
    try:
        importer.cancel(batch)
        messages.success(request, "Import cancelled.")
    except importer.ConfirmError as ex:
        messages.error(request, str(ex))
    return redirect("standup_list")


# ================================================================ exceptions
@right_required("view_data")
def exceptions(request):
    c = request.company
    state = request.GET.get("state", "open")
    can_edit = has_right(request.user, "mark_attendance")
    if request.method == "POST":
        if not can_edit:
            messages.error(request, "You do not have the right to mark attendance.")
            return redirect("exceptions")
        e = get_object_or_404(Employee, pk=request.POST.get("employee"), company=c)
        d = datetime.date.fromisoformat(request.POST["date"])
        first = request.POST.get("first", "")
        second = request.POST.get("second", "") or first
        remark = request.POST.get("remark", "").strip()
        if not remark:
            messages.error(request, f"{e.name} {d:%d-%m-%Y}: please add a remark explaining the final status.")
            return redirect(f"{request.path}?state={state}")
        try:
            with transaction.atomic():
                try:
                    svc.mark(request.user, e, d, first, second, remark=remark, reason=request.POST.get("reason") or f"Exception resolved: {remark}")
                except svc.NeedsConfirmation:
                    svc.mark(request.user, e, d, first, second, remark=remark, reason=request.POST.get("reason") or f"Exception resolved: {remark}",
                             allow_negative=True)
                    messages.warning(request, f"{e.name}: the leave balance is now below zero.")
                case, _ = ExceptionCase.objects.get_or_create(employee=e, date=d, defaults={"company": c})
                case.state, case.final_label = ExceptionCase.RESOLVED, first if first == second else f"{first}/{second}"
                case.remark, case.resolved_by, case.resolved_at = remark[:300], request.user, timezone.now()
                with audit_reason(remark):
                    case.save()
        except svc.MarkError as ex:
            messages.error(request, f"{e.name} {d:%d-%m-%Y}: {ex}")
        else:
            messages.success(request, f"{e.name} {d:%d-%m-%Y} set to {case.final_label}.")
        return redirect(f"{request.path}?state={state}")

    if state == "resolved":
        items = ExceptionCase.objects.filter(company=c, state=ExceptionCase.RESOLVED).select_related("employee", "resolved_by")
        rows = [{"e": x.employee, "date": x.date, "chat": x.chat_text, "why": x.why, "case": x} for x in items[:500]]
    else:
        open_days = AttendanceDay.objects.filter(company=c).filter(first_half=EXCEPTIONAL) | \
            AttendanceDay.objects.filter(company=c, second_half=EXCEPTIONAL)
        cases = {(x.employee_id, x.date): x for x in ExceptionCase.objects.filter(company=c, state=ExceptionCase.OPEN)}
        rows = []
        for a in open_days.select_related("employee", "employee__project").order_by("-date", "employee__name")[:500]:
            case = cases.get((a.employee_id, a.date))
            rows.append({"e": a.employee, "date": a.date, "entry": a, "chat": a.chat_text or (case.chat_text if case else ""),
                         "why": case.why if case else (a.remark or "Marked EX"), "case": case})
    return render(request, "standup/exceptions.html", {
        "rows": rows, "state": state, "codes": [x for x in _status_codes() if x != EXCEPTIONAL], "can_edit": can_edit,
        "open_count": (AttendanceDay.objects.filter(company=c, first_half=EXCEPTIONAL) |
                       AttendanceDay.objects.filter(company=c, second_half=EXCEPTIONAL)).count(),
    })


# ================================================================ discrepancies
@right_required("view_data")
def discrepancies(request):
    c = request.company
    state = request.GET.get("state", Discrepancy.PENDING)
    can_edit = has_right(request.user, "mark_attendance")
    if request.method == "POST":
        if not can_edit:
            messages.error(request, "You do not have the right to mark attendance.")
            return redirect("discrepancies")
        ids = request.POST.getlist("ids") or [request.POST.get("id")]
        what = request.POST.get("do")
        note = request.POST.get("note", "").strip()
        done, errors = 0, []
        for x in Discrepancy.objects.filter(company=c, pk__in=[i for i in ids if i], state=Discrepancy.PENDING).select_related("employee"):
            if what == "apply":
                try:
                    with transaction.atomic():
                        try:
                            svc.mark(request.user, x.employee, x.date, x.chat_first, x.chat_second, remark=note,
                                     reason=note or f"Yesterday discrepancy: chat said {x.chat_label}",
                                     chat_text=x.chat_text)
                        except svc.NeedsConfirmation:
                            svc.mark(request.user, x.employee, x.date, x.chat_first, x.chat_second,
                                     remark=note or "Applied from yesterday discrepancy; balance below zero",
                                     reason=note or f"Yesterday discrepancy: chat said {x.chat_label}",
                                     chat_text=x.chat_text, allow_negative=True)
                        x.state = Discrepancy.APPLIED
                        x.note, x.resolved_by, x.resolved_at = note[:300], request.user, timezone.now()
                        x.save()
                    done += 1
                except svc.MarkError as ex:
                    errors.append(f"{x.employee.name} {x.date:%d-%m-%Y}: {ex}")
            elif what == "dismiss":
                if not note:
                    errors.append("Please give a note saying why the discrepancy is dismissed.")
                    break
                x.state, x.note, x.resolved_by, x.resolved_at = Discrepancy.DISMISSED, note[:300], request.user, timezone.now()
                with audit_reason(note):
                    x.save()
                done += 1
        if done:
            messages.success(request, f"{done} discrepanc{'ies' if done != 1 else 'y'} {'applied' if what == 'apply' else 'dismissed'}.")
        for err in errors:
            messages.error(request, err)
        return redirect(f"{request.path}?state={state}")
    items = Discrepancy.objects.filter(company=c, state=state).select_related("employee", "resolved_by", "row__post")
    return render(request, "standup/discrepancies.html", {
        "items": items[:500], "state": state, "can_edit": can_edit, "states": Discrepancy.STATES,
        "pending": Discrepancy.objects.filter(company=c, state=Discrepancy.PENDING).count(),
    })


# ================================================================ unmarked
@right_required("view_data")
def unmarked(request):
    """Active employees with no status on working days in a date range (default: today)."""
    c = request.company
    today = timezone.localdate()
    try:
        start = parse_date(request.GET.get("start")) or today
        end = parse_date(request.GET.get("end")) or start
    except ValueError as ex:
        messages.error(request, str(ex))
        start = end = today
    if (end - start).days > 62:
        end = start + datetime.timedelta(days=62)
        messages.warning(request, "Showing at most two months.")
    start = max(start, c.tracking_start)
    cal = CompanyCalendar(c, start, end)
    emps = list(Employee.objects.filter(company=c).select_related("project", "team", "team_leader").order_by("name"))
    marked = set(AttendanceDay.objects.filter(company=c, date__gte=start, date__lte=end).values_list("employee_id", "date"))
    rows = []
    d = start
    while d <= end:
        if cal.is_working(d):
            for e in emps:
                if e.is_active_on(d) and (e.pk, d) not in marked:
                    rows.append({"date": d, "e": e})
        d += datetime.timedelta(days=1)
    return render(request, "standup/unmarked.html", {"rows": rows, "start": start, "end": end})


# ================================================================ learnt names
@right_required("edit_masters")
def poster_alias_delete(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    pa = get_object_or_404(PosterAlias, pk=pk, company=request.company)
    with audit_reason(request.POST.get("reason") or "Learnt name removed"):
        pa.delete()
    messages.success(request, "Learnt name removed. The next import will ask again.")
    return redirect("alias_list")


# ================================================================ stand-up grid (manual marking)
def _can_mark_standup(user):
    return has_right(user, "import_feeds") or has_right(user, "mark_attendance")


@right_required("view_data")
def standup_grid(request):
    """
    Month grid like Attendance, only for the stand-up: who attended (✓ from the chat or marked by
    hand) and who did not. Click cells to mark people whose chat could not be imported, then Save.
    A working day with no ✓ counts as a missed stand-up in the reports.
    """
    from attendance.views import _month, filter_options, filtered_employees
    from leave.calendar import DAY_INITIALS, add_months, month_days
    from reports.engine import DayData

    from .models import StandupMark
    c = request.company
    first = _month(request)
    days = month_days(first.year, first.month)
    start, end = days[0], days[-1]
    emps = list(filtered_employees(request, start, end))
    can_mark = _can_mark_standup(request.user)
    locked = svc.is_locked(c, first)
    if locked and not has_right(request.user, "edit_locked"):
        can_mark = False

    if request.method == "POST":
        if not can_mark:
            messages.error(request, "You do not have the right to mark the stand-up for this month.")
            return redirect(request.get_full_path())
        note = request.POST.get("note", "").strip()[:300]
        by_pk = {e.pk: e for e in emps}
        n = 0
        with transaction.atomic(), audit_reason(note or "Stand-up marked by hand"):
            for key, value in request.POST.items():
                if not key.startswith("m_"):
                    continue
                try:
                    _m, epk, iso = key.split("_", 2)
                    e, d = by_pk[int(epk)], datetime.date.fromisoformat(iso)
                except (ValueError, KeyError):
                    continue
                if value == "clear":
                    n += StandupMark.objects.filter(employee=e, date=d).delete()[0]
                elif value in ("yes", "no"):
                    StandupMark.objects.update_or_create(employee=e, date=d, defaults={
                        "company": c, "attended": value == "yes", "note": note, "marked_by": request.user})
                    n += 1
        messages.success(request, f"{n} stand-up mark{'s' if n != 1 else ''} saved.")
        return redirect(request.get_full_path())

    D = DayData(c, emps, start, end)
    marks = {(m.employee_id, m.date): m for m in StandupMark.objects.filter(company=c, employee__in=emps, date__range=(start, end))}
    chat = set(StandupRow.objects.filter(
        post__batch__company=c, post__batch__state=ImportBatch.CONFIRMED, employee__in=emps,
        post__date__range=(start, end), action=StandupRow.SAVE).exclude(result__startswith="Held back")
        .values_list("employee_id", "post__date"))
    today = timezone.localdate()
    rows, missed_total = [], 0
    for e in emps:
        cells, done, missed = [], 0, 0
        for d in days:
            m = marks.get((e.pk, d))
            in_chat = (e.pk, d) in chat
            expected = D.expected(e, d)
            state = ("yes" if m.attended else "no") if m else ""
            cell = {"d": d.isoformat(), "state": state, "chat": in_chat, "expected": expected,
                    "off": not e.is_active_on(d) or d < c.tracking_start}
            if (e.pk, d) in D.standup:
                cell["t"], cell["c"] = ("✓" if in_chat and not m else "M✓"), "su-yes" if not m else "su-man"
                done += 1
            elif m and not m.attended:
                cell["t"], cell["c"] = "✗", "su-no"
            elif expected and d <= today:
                cell["t"], cell["c"] = "", "su-miss"
            else:
                cell["t"], cell["c"] = "", "su-none"
            if expected and d <= today and (e.pk, d) not in D.standup:
                missed += 1
            tip = [f"{e.name} · {d:%d-%m-%Y}"]
            if in_chat:
                tip.append("in the imported stand-up chat")
            if m:
                tip.append(f"marked {'attended' if m.attended else 'NOT attended'} by {m.marked_by or '—'}"
                           + (f": {m.note}" if m.note else ""))
            if not expected:
                tip.append("not expected (holiday, weekly off, leave or not on the rolls)")
            cell["tip"] = " · ".join(tip)
            cells.append(cell)
        missed_total += missed
        rows.append({"e": e, "cells": cells, "done": done, "missed": missed})
    head = [{"n": d.day, "i": DAY_INITIALS[d.weekday()], "kind": D.cal.kind(d), "today": d == today,
             "title": D.cal.holidays.get(d, "") or ("Weekly off" if D.cal.kind(d) == "weekly_off" else "")} for d in days]
    return render(request, "standup/grid.html", {
        "rows": rows, "head": head, "month": first, "prev": add_months(first, -1), "next": add_months(first, 1),
        "filters": filter_options(c), "f": request.GET, "types": Employee.TYPES, "locked": locked,
        "can_mark": can_mark, "missed_total": missed_total,
        "can_delete": has_right(request.user, "edit_imported_data"),
    })


# ================================================================ delete one day's stand-up
@right_required("edit_imported_data")
def standup_delete_day(request):
    """
    Removes everything the stand-up imports saved for ONE day (e.g. the wrong chat was imported,
    or it was pasted wrongly), so the right file can be imported again for that day.
    """
    from feeds.models import CompOffCredit

    from .models import StandupMark, StandupPost
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    c = request.company
    back = request.POST.get("next") or "standup_list"
    try:
        d = parse_date(request.POST.get("date", ""))
    except ValueError as ex:
        messages.error(request, str(ex))
        return redirect(back)
    reason = request.POST.get("reason", "").strip()
    if not d or not reason:
        messages.error(request, "Please give the date and a reason to delete that day's stand-up.")
        return redirect(back)
    if svc.is_locked(c, d) and not has_right(request.user, "edit_locked"):
        messages.error(request, f"{d:%B %Y} is locked.")
        return redirect(back)
    posts = StandupPost.objects.filter(batch__company=c, batch__kind="standup", batch__state=ImportBatch.CONFIRMED, date=d)
    batches = set(posts.values_list("batch_id", flat=True))
    rows = StandupRow.objects.filter(post__in=posts)
    out = {"lines": rows.count(), "attendance": 0, "marks": 0, "exceptions": 0, "discrepancies": 0, "comp_off": 0}
    with transaction.atomic(), audit_reason(f"Stand-up of {d:%d-%m-%Y} deleted: {reason}"):
        if request.POST.get("attendance"):
            # only entries still as the stand-up saved them; anything changed by hand later stays
            qs = AttendanceDay.objects.filter(company=c, date=d, source="standup")
            for a in qs:
                a.delete()
                out["attendance"] += 1
            for x in CompOffCredit.objects.filter(employee__company=c, date=d, state=CompOffCredit.PENDING,
                                                  sources="stand-up"):
                x.delete()
                out["comp_off"] += 1
        for x in ExceptionCase.objects.filter(company=c, date=d, state=ExceptionCase.OPEN, row__in=rows):
            x.delete()
            out["exceptions"] += 1
        for x in Discrepancy.objects.filter(company=c, state=Discrepancy.PENDING, row__in=rows):
            x.delete()
            out["discrepancies"] += 1
        if request.POST.get("marks"):
            out["marks"] = StandupMark.objects.filter(company=c, date=d).delete()[0]
        posts.delete()
        for b in ImportBatch.objects.filter(pk__in=batches):
            b.counts.setdefault("deleted_dates", []).append(f"{d:%d-%m-%Y}")
            if not b.posts.exists():
                b.state = ImportBatch.CANCELLED          # nothing left: the same file can be imported again
            b.save()
        from core.audit import log_event
        log_event("import", "Stand-up day deleted", f"{d:%d-%m-%Y}: {reason}", company=c,
                  changes={k.capitalize(): [v, 0] for k, v in out.items()})
    messages.success(request, f"Stand-up of {d:%d-%m-%Y} deleted: {out['lines']} chat lines, "
                              f"{out['attendance']} attendance entries, {out['marks']} manual marks, "
                              f"{out['exceptions']} exceptions, {out['discrepancies']} discrepancies. "
                              "You can now import the right file for that day.")
    return redirect(back)
