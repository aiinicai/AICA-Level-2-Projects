"""
Stand-up import, step by step:

  build()   – read the Word file, match names, propose a status for every person line
              and save it all as a *draft* (ImportBatch + StandupPost + StandupRow).
              Nothing touches attendance yet.
  check()   – (re)work out the flags for every row: wrong dates, unmatched names,
              conflicts with what is already stored, locked months, duplicates…
              Run after every edit on the review screen.
  confirm() – save the rows marked "Save" through attendance.services.mark(), open
              exceptions (EX), create yesterday discrepancies and learn the names the
              operator picked. All in one transaction.

Row flags are dicts {"level": "block" | "warn" | "info", "text": "..."}.
A "block" flag on a row marked Save stops Confirm until it is fixed.
"""
from __future__ import annotations

import datetime
import hashlib
import shutil
import uuid
from collections import Counter, defaultdict
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from attendance.models import EXCEPTIONAL, PRESENT, AttendanceDay
from attendance.services import MarkError, NeedsConfirmation, is_locked, mark
from core.audit import audit_reason, log_event
from core.permissions import has_right
from leave.calendar import CompanyCalendar
from leave.models import LeaveType
from masters.models import EmployeeAlias

from .matching import Matcher, key
from .models import Discrepancy, ExceptionCase, ImportBatch, PosterAlias, StandupPost, StandupRow
from .parser import parse_docx, resolve_yesterday

DATE_TOLERANCE_DAYS = 3        # a post this far from the file date is flagged


def flag(level, text, needs_reason=False):
    f = {"level": level, "text": text}
    if needs_reason:
        f["needs_reason"] = True
    return f


def leave_keywords():
    return {t.code: t.keyword_list() for t in LeaveType.objects.filter(is_active=True)}


def file_hash(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def earlier_import(company, digest, exclude_pk=None):
    qs = ImportBatch.objects.filter(company=company, file_hash=digest, state=ImportBatch.CONFIRMED)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs.first()


# ================================================================ build
def better_file_date(post_dates, file_date):
    """(file date to use, note). Keeps the chosen date unless most dated posts are far from it."""
    dates = [d for d in post_dates if d]
    if not dates:
        return file_date, ""
    common = Counter(dates).most_common(1)[0][0]
    if abs((common - file_date).days) <= DATE_TOLERANCE_DAYS:
        return file_date, ""
    return common, (f"The file date was set to {common:%d-%m-%Y} (the date most posts carry) "
                    f"instead of {file_date:%d-%m-%Y}.")


def build(company, user, uploaded, file_name: str, file_date: datetime.date) -> ImportBatch:
    """Save the upload, parse it and create the draft batch with all rows."""
    folder = Path(settings.IMPORT_TMP)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"standup_{uuid.uuid4().hex}.docx"
    if hasattr(uploaded, "chunks"):
        with open(path, "wb") as f:
            for chunk in uploaded.chunks():
                f.write(chunk)
    else:
        shutil.copy(uploaded, path)
    parsed = parse_docx(path, leave_keywords())
    # If the chosen file date does not fit the posts (e.g. it was left at today's date while the chat
    # is from last week), use the date most posts carry instead and say so on the review page.
    chosen, (file_date, note) = file_date, better_file_date([p.date for p in parsed.posts], file_date)
    batch = ImportBatch.objects.create(company=company, kind="standup", file_name=file_name, file_hash=file_hash(path),
                                       stored_path=str(path), file_date=file_date, created_by=user)
    if note:
        batch.counts = {"file_date_note": note, "file_date_chosen": f"{chosen:%d-%m-%Y}"}
        batch.save(update_fields=["counts"])
    matcher = Matcher(company)
    for n, p in enumerate(parsed.posts, start=1):
        post_date = p.date or file_date
        post_flags = list(p.flags)
        post = StandupPost.objects.create(
            batch=batch, number=n, poster=p.poster, paragraph=p.paragraph, date_in_file=p.date, date_text=p.date_text,
            date=post_date, project=p.project[:300], unused_lines=p.unused, flags=post_flags,
            poster_employee=matcher.resolve_poster(p.poster, post_date))
        names = [e.name for e in p.entries]
        matches = matcher.match_post(names, poster=p.poster, project=p.project, date=post_date,
                                     self_flags=[e.is_self for e in p.entries])
        for i, (e, m) in enumerate(zip(p.entries, matches), start=1):
            row = StandupRow(
                post=post, number=i, name_written=e.name[:150], is_self=e.is_self, chat_text=e.text,
                today_text=e.today, yesterday_text=e.yesterday, yesterday_ref=e.yesterday_ref,
                yesterday_first=e.yesterday_status.first if e.yesterday_status else "",
                yesterday_second=e.yesterday_status.second if e.yesterday_status else "",
                employee=m.employee, match_state=m.state, confidence=m.confidence, match_why=m.why[:300],
                candidates=[c.as_dict() for c in m.candidates],
                first_half=e.status.first, second_half=e.status.second, status_reason=e.status.reason[:200],
                flags=[flag("info", f) for f in e.flags])
            row.save()
    for n, (idx, line) in enumerate(parsed.orphan_lines):
        batch.counts.setdefault("orphans", []).append(line)
    _default_actions(batch)
    check(batch, user)
    return batch


def rematch_post(post, matcher=None):
    """Match the post's names again (after its date was corrected). Operator choices are kept."""
    matcher = matcher or Matcher(post.batch.company)
    rows = list(post.rows.all())
    matches = matcher.match_post([r.name_written for r in rows], poster=post.poster, project=post.project,
                                 date=post.date, self_flags=[r.is_self for r in rows])
    for r, m in zip(rows, matches):
        if r.match_state == StandupRow.PICKED:
            continue
        r.employee, r.match_state, r.confidence = m.employee, m.state, m.confidence
        r.match_why, r.candidates = m.why[:300], [c.as_dict() for c in m.candidates]
        r.save(update_fields=["employee", "match_state", "confidence", "match_why", "candidates"])
    post.poster_employee = matcher.resolve_poster(post.poster, post.date)
    post.save(update_fields=["poster_employee"])


def _default_actions(batch):
    """Skip rows that cannot be saved anyway (dates before tracking starts)."""
    start = batch.company.tracking_start
    for post in batch.posts.all():
        if post.date and post.date < start and abs((post.date - batch.file_date).days) <= DATE_TOLERANCE_DAYS:
            post.rows.update(action=StandupRow.SKIP)


# ================================================================ check
def post_date_problem(post, batch):
    """Why the post's date needs the operator's attention, or ''."""
    if post.date_confirmed:
        return ""
    if post.date_in_file is None:
        return "No date in the post; the file date was used"
    if abs((post.date - batch.file_date).days) > DATE_TOLERANCE_DAYS:
        return f"Post date {post.date:%d-%m-%Y} is far from the file date {batch.file_date:%d-%m-%Y}"
    return ""


def check(batch, user):
    """Recompute every row's flags. Returns the number of rows marked Save that have a red flag."""
    company = batch.company
    posts = list(batch.posts.prefetch_related("rows__employee"))
    dates = [p.date for p in posts if p.date]
    if not dates:
        return 0
    cal = CompanyCalendar(company, min(dates) - datetime.timedelta(days=20), max(dates))
    rows = [r for p in posts for r in p.rows.all()]
    emp_ids = {r.employee_id for r in rows if r.employee_id}
    stored = {(a.employee_id, a.date): a for a in AttendanceDay.objects.filter(
        company=company, employee_id__in=emp_ids, date__gte=min(dates) - datetime.timedelta(days=20), date__lte=max(dates))}
    locked = {d: is_locked(company, d) for d in set(dates)}
    can_locked = has_right(user, "edit_locked")
    can_imported = has_right(user, "edit_imported_data")
    today = timezone.localdate()
    first_seen = {}
    blocks = 0

    for post in posts:
        date_issue = post_date_problem(post, batch)
        post.flags = [f for f in post.flags if not f.startswith("Date:")]
        if date_issue:
            post.flags.append("Date: " + date_issue)
        post.save(update_fields=["flags"])
        for r in post.rows.all():
            keep = [f for f in r.flags if f.get("keep")]
            fl = list(keep)
            if r.action == StandupRow.NOT_PERSON:
                r.flags = fl
                r.save(update_fields=["flags"])
                continue
            d = post.date
            if date_issue:
                fl.append(flag("warn", date_issue + " — check it; correct it or tick 'date is right'."))
            if d < company.tracking_start:
                fl.append(flag("block", f"Before tracking starts ({company.tracking_start:%d-%m-%Y}); "
                                        "the opening data covers this period. Skip it."))
            if d > today:
                fl.append(flag("block", "The date is in the future."))
            if r.employee is None:
                fl.append(flag("block", "Unmatched — pick the employee, or mark it 'Not a person'." if r.match_state == "unmatched"
                               else "Several employees fit — pick the right one."))
            else:
                e = r.employee
                if not e.is_active_on(d):
                    fl.append(flag("block", f"{e.name} was not on the rolls on {d:%d-%m-%Y}."))
                k = (e.pk, d)
                if k in first_seen:
                    other = first_seen[k]
                    if other.label == r.label:
                        fl.append(flag("info", f"Also in {other.post.poster}'s post with the same status; saved once."))
                    else:
                        fl.append(flag("block", f"{other.post.poster}'s post says {other.label} for this person; "
                                                f"this one says {r.label}. Skip one of them."))
                elif r.action == StandupRow.SAVE:
                    first_seen[k] = r
                existing = stored.get(k)
                if existing:
                    if existing.label == r.label:
                        fl.append(flag("info", f"Already saved as {existing.label} — no change."))
                    elif r.replace_existing:
                        fl.append(flag("warn", f"Will replace the stored {existing.label} ({existing.get_source_display()}).",
                                       needs_reason=True))
                        if existing.source in ("standup", "import") and not can_imported:
                            fl.append(flag("block", "Replacing imported data needs the 'edit imported data' right."))
                    else:
                        fl.append(flag("warn", f"Stored as {existing.label} ({existing.get_source_display()}); the chat says "
                                               f"{r.label}. The stored value is kept unless you tick 'replace'."))
                kind = cal.kind(d)
                if kind != "working":
                    if PRESENT in (r.first_half, r.second_half):
                        fl.append(flag("info", f"Worked on a {kind.replace('_', ' ')} — a pending comp-off credit will be proposed."))
                    else:
                        fl.append(flag("block", f"{r.label} on a {kind.replace('_', ' ')}? Please check."))
                if locked.get(d):
                    fl.append(flag("warn" if can_locked else "block",
                                   f"{d:%B %Y} is locked" + (" — a reason is needed." if can_locked else
                                                             ". Only Admin (or the 'edit locked months' right) can change it."),
                                   needs_reason=True))
                if EXCEPTIONAL in (r.first_half, r.second_half):
                    fl.append(flag("info", f"Exception ({r.status_reason}) — goes to the Exceptions list with the chat text."))
                y = _yesterday_issue(r, d, cal, stored, company)
                if y:
                    fl.append(y)
            if r.action == StandupRow.SAVE:
                blocks += any(f["level"] == "block" for f in fl)      # rows (not flags) needing attention
            r.flags = fl
            r.save(update_fields=["flags"])
    counts = batch.counts or {}
    counts.update(_counts(batch))
    batch.counts = counts
    batch.save(update_fields=["counts"])
    return blocks


def _yesterday_issue(r, d, cal, stored, company):
    """A preview of the yesterday discrepancy this row will create, or None."""
    ref = resolve_yesterday(d, r.yesterday_ref, cal.previous_working_day)
    if not ref or not r.yesterday_first or r.yesterday_first == EXCEPTIONAL:
        return None
    if ref < company.tracking_start or ref >= d:
        return None
    entry = stored.get((r.employee_id, ref))
    stored_label = entry.label if entry else cal.default_status(ref)
    chat = r.yesterday_label
    if stored_label == chat or (stored_label in ("H", "WO") and chat == PRESENT):
        return None
    return flag("warn", f"Yesterday ({ref:%d-%m-%Y}): stored {stored_label or 'blank'}, chat says {chat} — "
                        "a discrepancy will be listed for review.")


def _counts(batch):
    rows = StandupRow.objects.filter(post__batch=batch)
    return {
        "posts": batch.posts.count(), "rows": rows.count(),
        "matched": rows.exclude(employee=None).count(),
        "unmatched": rows.filter(employee=None).exclude(action=StandupRow.NOT_PERSON).count(),
        "to_save": sum(1 for r in rows if r.action == StandupRow.SAVE and r.employee_id and not held_reason(r.flags)),
        "flagged": sum(1 for r in rows if any(f["level"] in ("block", "warn") for f in r.flags)),
        "blocks": sum(1 for r in rows if r.action == StandupRow.SAVE and any(f["level"] == "block" for f in r.flags)),
    }


# ================================================================ confirm
class ConfirmError(Exception):
    pass


def held_reason(flags) -> str:
    """The red-flag texts of a row ('' when the row is OK to save)."""
    return "; ".join(f["text"] for f in flags if f["level"] == "block")


def confirm(batch, user, reason=""):
    """Save every row that is OK. Rows that still have a red flag are held back (not saved):
    mark them by hand later, or import the file again after fixing them."""
    if batch.state != ImportBatch.DRAFT:
        raise ConfirmError("This import has already been confirmed or cancelled.")
    check(batch, user)
    reason = (reason or "").strip()
    rows = list(StandupRow.objects.filter(post__batch=batch).select_related("post", "employee"))
    held = {r.pk: held_reason(r.flags) for r in rows if r.action == StandupRow.SAVE and held_reason(r.flags)}
    needs_reason = any(f.get("needs_reason") for r in rows
                       if r.action == StandupRow.SAVE and r.pk not in held for f in r.flags)
    if needs_reason and not reason:
        raise ConfirmError("Please give a reason: some rows change a locked month or replace stored entries.")
    company = batch.company
    dates = [r.post.date for r in rows]
    cal = CompanyCalendar(company, min(dates) - datetime.timedelta(days=20), max(dates)) if dates else None
    auto_reason = reason or f"Stand-up import {batch.file_name}"
    saved = defaultdict(int)
    done = set()
    with transaction.atomic(), audit_reason(auto_reason):
        for r in rows:
            if r.pk in held:
                r.result = "Held back — " + held[r.pk]
                saved["held"] += 1
                r.save(update_fields=["result"])
                continue
            if r.action != StandupRow.SAVE or not r.employee:
                r.result = "Not a person" if r.action == StandupRow.NOT_PERSON else "Skipped"
                r.save(update_fields=["result"])
                continue
            d = r.post.date
            k = (r.employee_id, d)
            if k in done:
                r.result = "Same person and date saved from another post"
                r.save(update_fields=["result"])
                continue
            done.add(k)
            existing = AttendanceDay.objects.filter(employee=r.employee, date=d).first()
            if existing and existing.label != r.label and not r.replace_existing:
                r.result = f"Kept stored {existing.label}"
                saved["kept"] += 1
                r.save(update_fields=["result"])
                continue
            chat = _chat_note(r)
            try:
                with transaction.atomic():            # a row that fails is held back; the others are saved
                    try:
                        res = mark(user, r.employee, d, r.first_half, r.second_half, reason=auto_reason,
                                   source="standup", chat_text=chat, calendar=cal, check_rights=False)
                    except NeedsConfirmation as ex:
                        res = mark(user, r.employee, d, r.first_half, r.second_half,
                                   remark="Balance below zero (stand-up)", reason=auto_reason, source="standup",
                                   allow_negative=True, chat_text=chat, calendar=cal, check_rights=False)
                        res.warnings.append(str(ex))
            except MarkError as ex:
                done.discard(k)
                r.result = f"Held back — {ex}"
                saved["held"] += 1
                r.save(update_fields=["result"])
                continue
            r.result = {"created": "Saved", "updated": "Replaced", "unchanged": "No change"}.get(res.action, res.action)
            if res.warnings:
                r.result += " — " + "; ".join(res.warnings)
            saved[res.action] += 1
            r.save(update_fields=["result"])
            worked = (0.5 if r.first_half == PRESENT else 0) + (0.5 if r.second_half == PRESENT else 0)
            if worked and not cal.is_working(d):
                from feeds.compoff import propose
                if propose(r.employee, d, worked, "stand-up", _chat_note(r), cal):
                    saved["comp_off"] += 1
            if EXCEPTIONAL in (r.first_half, r.second_half):
                ExceptionCase.objects.update_or_create(
                    employee=r.employee, date=d,
                    defaults={"company": company, "chat_text": r.chat_text, "why": r.status_reason, "row": r,
                              "state": ExceptionCase.OPEN, "final_label": "", "remark": ""})
        disc = _create_discrepancies(batch, rows, cal)
        learnt = _learn_names(batch, rows, user)
        batch.state = ImportBatch.CONFIRMED
        batch.confirmed_by, batch.confirmed_at = user, timezone.now()
        batch.reason = reason[:300]
        batch.counts.update({"saved": saved["created"], "replaced": saved["updated"], "unchanged": saved["unchanged"],
                             "kept": saved["kept"], "held": saved["held"], "discrepancies": disc, "comp_off": saved["comp_off"], "learnt": learnt})
        batch.save()
        log_event("import", "Stand-up import", batch.file_name, company=company, object_id=str(batch.pk),
                  changes={"Rows": [None, batch.counts.get("rows")], "Saved": [None, saved["created"]],
                           "Replaced": [None, saved["updated"]], "Held back": [None, saved["held"]],
                           "Discrepancies": [None, disc]})
    _archive(batch)
    return batch


def _chat_note(r):
    """What is stored with the attendance entry: poster, project line and the chat text."""
    head = f"[{r.post.poster}" + (f" · {r.post.project}" if r.post.project else "") + "] "
    return (head + r.chat_text)[:4000]


def _create_discrepancies(batch, rows, cal):
    company = batch.company
    n = 0
    for r in rows:
        if not r.employee or r.action == StandupRow.NOT_PERSON or not r.yesterday_first or r.yesterday_first == EXCEPTIONAL:
            continue
        if r.result.startswith("Held back"):            # not saved: no discrepancy from it either
            continue
        d = r.post.date
        ref = resolve_yesterday(d, r.yesterday_ref, cal.previous_working_day)
        if not ref or ref < company.tracking_start or ref >= d:
            continue
        entry = AttendanceDay.objects.filter(employee=r.employee, date=ref).first()
        stored_label = entry.label if entry else cal.default_status(ref)
        if stored_label == r.yesterday_label or (stored_label in ("H", "WO") and r.yesterday_label == PRESENT):
            continue
        if Discrepancy.objects.filter(employee=r.employee, date=ref, chat_first=r.yesterday_first,
                                      chat_second=r.yesterday_second, state=Discrepancy.PENDING).exists():
            continue
        Discrepancy.objects.create(company=company, employee=r.employee, date=ref, stored_label=stored_label,
                                   chat_first=r.yesterday_first, chat_second=r.yesterday_second,
                                   chat_text=_chat_note(r), row=r)
        n += 1
    return n


def _learn_names(batch, rows, user):
    """Remember the operator's choices: per poster (and project line), and plainly when the name is unique."""
    company = batch.company
    matcher = None
    n = 0
    for r in rows:
        if r.match_state != StandupRow.PICKED or not r.employee or r.action == StandupRow.NOT_PERSON or r.is_self:
            continue
        alias = key(r.name_written)
        if not alias:
            continue
        _, created = PosterAlias.objects.get_or_create(
            company=company, poster_key=key(r.post.poster), project_key=key(r.post.project)[:300], alias_key=alias,
            defaults={"employee": r.employee, "created_by": user})
        n += created
        matcher = matcher or Matcher(company)
        others = {pk for pk in matcher.candidates(r.name_written) if pk != r.employee_id}
        if not others and alias != key(r.employee.name) and \
                not EmployeeAlias.objects.filter(company=company, alias_key=_alias_key(r.name_written)).exists():
            EmployeeAlias.objects.get_or_create(company=company, alias_key=_alias_key(r.name_written),
                                                defaults={"employee": r.employee, "alias": r.name_written,
                                                          "source": f"stand-up {batch.file_name}"[:40]})
    return n


def _alias_key(name):
    from masters.validators import name_key
    return name_key(name)


def _archive(batch):
    from masters.views import archive_import
    p = Path(batch.stored_path) if batch.stored_path else None
    if p and p.exists():
        dest = archive_import(p, batch.file_name, batch.company, "standup")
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
