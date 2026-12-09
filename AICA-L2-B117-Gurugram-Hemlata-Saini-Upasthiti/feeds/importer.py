"""
Daily-update and timesheet imports. Same three steps as the stand-up:

  build_*()    read the file, match people, save draft rows (nothing stored yet)
  check()      work out flags for every row; returns how many rows block Confirm
  confirm()    store DailyUpdate / TimesheetDay rows, propose comp-off credits, archive the file

Neither import changes attendance. Mismatches (on leave but posted an update, present but no
hours…) are shown in the reconciliation reports.
"""
from __future__ import annotations

import shutil
import uuid
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from attendance.models import AttendanceDay
from core.audit import audit_reason, log_event
from leave.calendar import CompanyCalendar
from masters.models import Employee
from standup.importer import ConfirmError, earlier_import, file_hash, flag, held_reason
from standup.matching import Matcher, key
from standup.models import ImportBatch, PosterAlias

from . import compoff
from .models import DailyRow, DailyUpdate, TimesheetDay, TimesheetRow
from .parsers import parse_daily_docx, read_timesheet

DATE_TOLERANCE_DAYS = 3
MAX_DAYS_BACK = 20             # a daily update may be given up to 20 days late (see feeds/parsers.py)
TIMESHEET_SKIP_STATUSES = ("Rejected",)      # rows with these statuses are not counted


def _store_upload(uploaded, suffix):
    folder = Path(settings.IMPORT_TMP)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{suffix}_{uuid.uuid4().hex}{Path(getattr(uploaded, 'name', str(uploaded))).suffix.lower()}"
    if hasattr(uploaded, "chunks"):
        with open(path, "wb") as f:
            for chunk in uploaded.chunks():
                f.write(chunk)
    else:
        shutil.copyfile(uploaded, path)
    return path


def _new_batch(company, user, kind, path, file_name, file_date):
    return ImportBatch.objects.create(company=company, kind=kind, file_name=file_name[:200], file_hash=file_hash(path),
                                      stored_path=str(path), file_date=file_date, created_by=user)


# ================================================================ daily update
def build_daily(company, user, uploaded, file_name, file_date) -> ImportBatch:
    path = _store_upload(uploaded, "daily")
    parsed = parse_daily_docx(path)
    from standup.importer import better_file_date      # same rule as the stand-up: fix a file date left at today
    chosen, (file_date, note) = file_date, better_file_date([b.date for b in parsed.blocks], file_date)
    batch = _new_batch(company, user, "daily", path, file_name, file_date)
    matcher = Matcher(company)
    for i, b in enumerate(parsed.blocks, start=1):
        row = DailyRow(batch=batch, number=i, name_written=b.name[:200], date_text=b.date_text[:200],
                       date_in_file=b.date, date=b.date or file_date, project=b.project[:200], team=b.team[:200],
                       text=b.text, paragraph=b.paragraph)
        _match_daily(row, matcher)
        row.save()
    batch.counts = {"rows": len(parsed.blocks), "unused": [f"¶{n}: {t}" for n, t in parsed.unused][:200]}
    if note:
        batch.counts.update({"file_date_note": note, "file_date_chosen": f"{chosen:%d-%m-%Y}"})
    batch.save(update_fields=["counts"])
    check(batch)
    return batch


def _match_daily(row, matcher):
    if not row.name_written:
        row.match_state, row.employee, row.candidates = DailyRow.UNMATCHED, None, []
        return
    m = matcher.match(row.name_written, poster=row.name_written, project=f"{row.project} {row.team}",
                      date=row.date, is_self=True)
    row.match_state, row.employee, row.confidence = m.state, m.employee, m.confidence
    row.match_why = m.why[:300]
    row.candidates = [c.as_dict() for c in m.candidates[:6]]


# ================================================================ timesheet
def build_timesheet(company, user, uploaded, file_name, file_date=None) -> ImportBatch:
    path = _store_upload(uploaded, "timesheet")
    ts = read_timesheet(path, TIMESHEET_SKIP_STATUSES)
    dates = [line.date for line in ts.lines]
    batch = _new_batch(company, user, "timesheet", path, file_name, file_date or (max(dates) if dates else timezone.localdate()))
    by_code = {e.employee_id.upper(): e for e in Employee.objects.filter(company=company)}
    by_name = defaultdict(list)
    for e in by_code.values():
        by_name[key(e.name)].append(e)
    groups = {}
    for line in ts.lines:
        g = groups.setdefault((line.code or key(line.name), line.date),
                              {"code": line.code, "name": line.name, "hours": Decimal("0"), "lines": 0, "jobs": [], "rows": []})
        g["hours"] += line.hours
        g["lines"] += 1
        if line.job and line.job not in g["jobs"]:
            g["jobs"].append(line.job)
        g["rows"].append(str(line.excel_row))
    for i, ((_k, d), g) in enumerate(sorted(groups.items(), key=lambda x: (x[1]["name"], x[0][1])), start=1):
        e = by_code.get(g["code"]) if g["code"] else None
        how = "employee code"
        if not e and not g["code"] and len(by_name.get(key(g["name"]), [])) == 1:
            e, how = by_name[key(g["name"])][0], "exact name (no code in file)"
        TimesheetRow.objects.create(
            batch=batch, number=i, code=g["code"][:40], name_written=g["name"][:200], date=d, hours=g["hours"],
            lines=g["lines"], jobs="; ".join(g["jobs"])[:2000], excel_rows=", ".join(g["rows"])[:300],
            employee=e, match_state=DailyRow.AUTO if e else DailyRow.UNMATCHED, confidence=100 if e else 0,
            match_why=how if e else "", action=DailyRow.SAVE if e else DailyRow.SKIP)
    batch.counts = {"rows": len(groups), "lines": len(ts.lines), "skipped": len(ts.skipped),
                    "skipped_list": [f"Row {r}: {why}" for r, why in ts.skipped][:300],
                    "missing_headers": ts.missing_headers}
    batch.save(update_fields=["counts"])
    check(batch)
    return batch


# ================================================================ check
def rows_of(batch):
    return batch.daily_rows if batch.kind == "daily" else batch.timesheet_rows


def check(batch, user=None) -> int:
    company = batch.company
    rows = list(rows_of(batch).select_related("employee"))
    dates = [r.date for r in rows if r.date]
    cal = CompanyCalendar(company, min(dates), max(dates)) if dates else None
    emp_ids = [r.employee_id for r in rows if r.employee_id]
    if batch.kind == "daily":
        stored = {(x.employee_id, x.date): x for x in DailyUpdate.objects.filter(employee_id__in=emp_ids, date__in=dates)}
    else:
        stored = {(x.employee_id, x.date): x for x in TimesheetDay.objects.filter(employee_id__in=emp_ids, date__in=dates)}
    att = {(a.employee_id, a.date): a for a in AttendanceDay.objects.filter(employee_id__in=emp_ids, date__in=dates)}
    seen = defaultdict(list)
    for r in rows:
        if r.employee_id and r.action == DailyRow.SAVE:
            seen[(r.employee_id, r.date)].append(r.number)
    blocks = 0
    for r in rows:
        fl = []
        if batch.kind == "daily":
            if not r.name_written:
                fl.append(flag("block", "No name found for this update — pick the employee or skip it."))
            back = (batch.file_date - r.date).days if r.date else 0
            if not r.date_in_file:
                fl.append(flag("warn", f"No date in the 'Work Done' line — the file date {batch.file_date:%d-%m-%Y} is used."))
            elif back > MAX_DAYS_BACK:
                fl.append(flag("block", f"Update for {r.date:%d-%m-%Y} is more than {MAX_DAYS_BACK} days before the file "
                                        f"date {batch.file_date:%d-%m-%Y} — too late to count. Correct the date or skip it."))
            elif back > 0:
                fl.append(flag("info", f"Update for an earlier day ({r.date:%d-%m-%Y}, given {back} day{'s' if back != 1 else ''} "
                                       f"later) — accepted: updates count for up to {MAX_DAYS_BACK} days back."))
            elif back < -DATE_TOLERANCE_DAYS:
                fl.append(flag("warn", f"Date {r.date:%d-%m-%Y} is after the file date {batch.file_date:%d-%m-%Y}."))
        if not r.employee_id:
            if batch.kind == "timesheet":
                fl.append(flag("warn" if r.action != DailyRow.SAVE else "block",
                               f"Employee code '{r.code or '—'}' is not in the master. It is skipped (shown in the import log)."))
            elif r.match_state == DailyRow.CHOOSE:
                fl.append(flag("block", "Several employees fit — pick one."))
            else:
                fl.append(flag("block", "Unmatched — pick the employee, skip it, or mark it 'Not a person'."))
        elif r.date:
            e = r.employee
            if r.date < company.tracking_start:
                fl.append(flag("block", f"Before tracking starts ({company.tracking_start:%d-%m-%Y}). Skip it."))
            if r.date > timezone.localdate():
                fl.append(flag("block", "Date is in the future."))
            if not e.is_active_on(r.date):
                fl.append(flag("block", f"{e.name} was not on the rolls on {r.date:%d-%m-%Y}."))
            if len(seen.get((r.employee_id, r.date), [])) > 1:
                fl.append(flag("info", "Same person and date appears more than once in this file — "
                               + ("hours are added up." if batch.kind == "timesheet" else "the texts are joined.")))
            old = stored.get((r.employee_id, r.date))
            if old:
                if batch.kind == "timesheet":
                    same = old.hours == r.hours
                    fl.append(flag("info", f"Already stored: {old.hours:g} h — " + ("no change." if same else f"will be replaced by {r.hours:g} h.")))
                else:
                    fl.append(flag("info", "Update already recorded for this day — this part will be added to it."
                                   if r.date < batch.file_date else "Update already recorded for this day — it will be refreshed."))
            a = att.get((r.employee_id, r.date))
            k = cal.kind(r.date) if cal else "working"
            if k != "working":
                what = cal.holidays.get(r.date) or "weekly off"
                days = compoff.days_for_hours(r.hours) if batch.kind == "timesheet" else Decimal("1")
                fl.append(flag("info", f"Worked on a {what}: a pending comp-off credit of {days:g} day will be proposed."))
            elif a and a.first_half not in ("P", "EX") and a.second_half not in ("P", "EX"):
                fl.append(flag("warn", f"Attendance says {a.label} (leave) but there is "
                               + ("an update." if batch.kind == "daily" else f"{r.hours:g} h on the timesheet.")))
            elif not a:
                fl.append(flag("info", "No attendance marked for this day yet."))
        if r.action == DailyRow.SAVE and any(f["level"] == "block" for f in fl):
            blocks += 1
        if r.flags != fl:
            r.flags = fl
            r.save(update_fields=["flags"])
    counts = dict(batch.counts)
    counts.update({"matched": sum(1 for r in rows if r.employee_id), "unmatched": sum(1 for r in rows if not r.employee_id),
                   "blocks": blocks, "to_save": sum(1 for r in rows if r.action == DailyRow.SAVE and r.employee_id
                                  and not held_reason(r.flags))})
    batch.counts = counts
    batch.save(update_fields=["counts"])
    return blocks


# ================================================================ confirm
def confirm(batch, user, reason=""):
    if batch.state != ImportBatch.DRAFT:
        raise ConfirmError("This import has already been confirmed or cancelled.")
    check(batch, user)                       # rows with a red flag are held back, the rest are saved
    company = batch.company
    rows = list(rows_of(batch).select_related("employee"))
    dates = [r.date for r in rows if r.date]
    cal = CompanyCalendar(company, min(dates), max(dates)) if dates else None
    label = "Daily update" if batch.kind == "daily" else "Timesheet"
    n = defaultdict(int)
    with transaction.atomic(), audit_reason(reason.strip() or f"{label} import {batch.file_name}"):
        merged = defaultdict(list)
        for r in rows:
            why = held_reason(r.flags) if r.action == DailyRow.SAVE else ""
            if why:
                r.result = "Held back — " + why
                n["held"] += 1
                r.save(update_fields=["result"])
                continue
            if r.action != DailyRow.SAVE or not r.employee_id:
                r.result = "Not a person" if r.action == DailyRow.NOT_PERSON else "Skipped"
                r.save(update_fields=["result"])
                continue
            merged[(r.employee_id, r.date)].append(r)
        for (_eid, d), group in merged.items():
            e = group[0].employee
            if batch.kind == "daily":
                text = "\n\n".join(g.text for g in group if g.text)
                old = DailyUpdate.objects.filter(employee=e, date=d).first()
                if old and d < batch.file_date and old.batch_id != batch.pk and old.text and text not in old.text:
                    # a later update about an earlier day: keep what that day already had, add this part
                    text = f"{old.text}\n\n— added from the update of {batch.file_date:%d-%m-%Y}:\n{text}"
                obj, created = DailyUpdate.objects.update_or_create(
                    employee=e, date=d, defaults={"company": company, "project": group[0].project, "team": group[0].team,
                                                  "text": text, "batch": batch})
                days, evidence = Decimal("1"), f"Daily update: {text[:300]}"
            else:
                hours = sum((g.hours for g in group), Decimal("0"))
                old = TimesheetDay.objects.filter(employee=e, date=d).first()
                obj, created = TimesheetDay.objects.update_or_create(
                    employee=e, date=d, defaults={"company": company, "hours": hours,
                                                  "lines": sum(g.lines for g in group),
                                                  "jobs": "; ".join(g.jobs for g in group if g.jobs)[:2000], "batch": batch})
                if old and old.hours == hours:
                    created = None
                days, evidence = compoff.days_for_hours(hours), f"Timesheet: {hours:g} h ({obj.jobs[:200]})"
            n["created" if created else ("unchanged" if created is None else "updated")] += 1
            credit = compoff.propose(e, d, days, "daily update" if batch.kind == "daily" else "timesheet", evidence, cal)
            if credit is not None:
                n["comp_off"] += 1
            for g in group:
                g.result = {True: "Saved", False: "Replaced", None: "No change"}[created] + (" · comp off proposed" if credit else "")
                g.save(update_fields=["result"])
        if batch.kind == "daily":
            n["learnt"] = _learn_daily_names(batch, rows, user)
        batch.state = ImportBatch.CONFIRMED
        batch.confirmed_by, batch.confirmed_at = user, timezone.now()
        batch.reason = reason[:300]
        batch.counts.update({"saved": n["created"], "replaced": n["updated"], "unchanged": n["unchanged"],
                             "held": n["held"], "comp_off": n["comp_off"]})
        batch.save()
        log_event("import", f"{label} import", batch.file_name, company=company, object_id=str(batch.pk),
                  changes={"Rows": [None, batch.counts.get("rows")], "Saved": [None, n["created"]],
                           "Replaced": [None, n["updated"]], "Held back": [None, n["held"]], "Comp-off proposed": [None, n["comp_off"]]})
    _archive(batch)
    return batch


def _learn_daily_names(batch, rows, user):
    """A name the operator picked is remembered (self-posts: poster = the person)."""
    count = 0
    for r in rows:
        if r.match_state == DailyRow.PICKED and r.employee_id and r.name_written and key(r.name_written) != key(r.employee.name):
            _, created = PosterAlias.objects.get_or_create(
                company=batch.company, poster_key=key(r.name_written), project_key="", alias_key=key(r.name_written),
                defaults={"employee": r.employee, "created_by": user})
            count += created
    return count


def _archive(batch):
    from masters.views import archive_import
    p = Path(batch.stored_path) if batch.stored_path else None
    if p and p.exists():
        dest = archive_import(p, batch.file_name, batch.company, batch.kind)
        batch.archived_path, batch.stored_path = str(dest), ""
        batch.save(update_fields=["archived_path", "stored_path"])


def cancel(batch):
    if batch.state != ImportBatch.DRAFT:
        raise ConfirmError("Only an import waiting for review can be cancelled.")
    p = Path(batch.stored_path) if batch.stored_path else None
    if p and p.exists():
        p.unlink()
    batch.state = ImportBatch.CANCELLED
    batch.stored_path = ""
    batch.save(update_fields=["state", "stored_path"])


def earlier(batch):
    return earlier_import(batch.company, batch.file_hash, exclude_pk=batch.pk) if batch.state == ImportBatch.DRAFT else None


def same_day_dates(batch):
    """Dates in this file already covered by an earlier confirmed import of the same kind."""
    dates = set(rows_of(batch).values_list("date", flat=True))
    model = DailyUpdate if batch.kind == "daily" else TimesheetDay
    return sorted(set(model.objects.filter(company=batch.company, date__in=dates).exclude(batch=batch)
                      .values_list("date", flat=True)))


def rematch(row):
    _match_daily(row, Matcher(row.batch.company))
    return row

