"""
The one place where attendance is written. Screens, bulk marking and (later)
the stand-up import all call mark(), so the rules are the same everywhere:

- the code must be P, EX or an active leave type (H / WO only on holidays / weekly offs);
- the employee must be on the rolls on that date;
- a locked month needs the 'edit locked months' right and a reason;
- changing an imported entry needs the 'edit imported data' right and a reason;
- changing an earlier month's entry needs a reason;
- a quota leave that takes the balance below zero is allowed only after the user
  confirms it and gives a remark (the warning is shown first).
"""
import datetime
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from core.audit import audit_reason
from core.dates import fy_of
from core.permissions import has_right
from leave.calendar import CompanyCalendar, fy_bounds
from leave.models import LeaveType

from .models import EXCEPTIONAL, FIXED_STATUSES, HOLIDAY, PRESENT, WEEKLY_OFF, AttendanceDay, MonthLock

IMPORTED_SOURCES = {"standup", "import"}


class MarkError(Exception):
    """The change is not allowed; the message says why in plain English."""


class NeedsConfirmation(Exception):
    """The change is allowed but needs the user to confirm (e.g. negative balance)."""


@dataclass
class MarkResult:
    entry: AttendanceDay | None
    action: str                  # created | updated | cleared | unchanged
    warnings: list


def status_choices():
    """[(code, label)] for drop-downs, in a sensible order."""
    out = [(PRESENT, "P – Present")]
    out += [(t.code, f"{t.code} – {t.name}") for t in LeaveType.objects.filter(is_active=True)]
    out += [(EXCEPTIONAL, "EX – Exceptional (needs review)"), (HOLIDAY, "H – Holiday"), (WEEKLY_OFF, "WO – Weekly off")]
    return out


def valid_codes():
    return {PRESENT, EXCEPTIONAL, HOLIDAY, WEEKLY_OFF} | set(LeaveType.objects.filter(is_active=True).values_list("code", flat=True))


def is_locked(company, day) -> bool:
    return MonthLock.objects.filter(company=company, year=day.year, month=day.month).exists()


def why_reason_needed(company, day, existing, today=None):
    """Return the reason a reason is required, or '' if not needed."""
    today = today or datetime.date.today()
    if is_locked(company, day):
        return "the month is locked"
    if existing and existing.source in IMPORTED_SOURCES:
        return "this entry came from an import"
    if existing and (day.year, day.month) < (today.year, today.month):
        return "it changes an earlier month"
    return ""


def _units(first, second):
    if not first:
        return {}
    if first == second:
        return {first: Decimal(1)}
    u = {}
    for c in (first, second):
        u[c] = u.get(c, Decimal(0)) + Decimal("0.5")
    return u


def mark(user, employee, day, first, second=None, remark="", reason="", source="manual",
         allow_negative=False, chat_text="", calendar=None, check_rights=True):
    """
    Set (or clear, with first='') one employee's status for one day.
    Raises MarkError if not allowed, NeedsConfirmation if a negative-balance warning must be confirmed.
    """
    company = employee.company
    first = (first or "").strip().upper()
    second = (second or first).strip().upper() if first else ""
    remark = (remark or "").strip()
    reason = (reason or "").strip()
    cal = calendar or CompanyCalendar(company, day, day)
    existing = AttendanceDay.objects.filter(employee=employee, date=day).first()
    warnings = []

    # ---- what may be entered
    codes = valid_codes()
    for c in filter(None, (first, second)):
        if c not in codes:
            raise MarkError(f"'{c}' is not a known status.")
    if HOLIDAY in (first, second) or WEEKLY_OFF in (first, second):
        if first != second:
            raise MarkError("A holiday or weekly off cannot be split into halves.")
        if cal.default_status(day) != first:
            raise MarkError(f"{day:%d-%m-%Y} is not a {'holiday' if first == HOLIDAY else 'weekly off'} for {company}.")
    if first and not employee.is_active_on(day):
        raise MarkError(f"{employee.name} was not on the rolls on {day:%d-%m-%Y} (joined {employee.date_of_joining or '?'}, "
                        f"last day {employee.last_working_day or '—'}).")
    if first == EXCEPTIONAL and not remark and not chat_text:
        raise MarkError("Please add a remark explaining the exception.")

    # ---- rights and reasons
    if check_rights:
        if not has_right(user, "mark_attendance"):
            raise MarkError("You do not have the right to mark attendance.")
        if is_locked(company, day) and not has_right(user, "edit_locked"):
            raise MarkError(f"{day:%B %Y} is locked. Only Admin, or a user with the 'edit locked months' right, can change it.")
        if existing and existing.source in IMPORTED_SOURCES and not has_right(user, "edit_imported_data"):
            raise MarkError("This entry came from an import. Only Admin, or a user with the 'edit imported data' right, can change it.")
    need = why_reason_needed(company, day, existing)
    if need and not reason:
        raise MarkError(f"Please give a reason: {need}.")

    old_label = existing.label if existing else ""
    new_label = (first if first == second else f"{first}/{second}") if first else ""
    if old_label == new_label and (not existing or (existing.remark == remark or not remark)):
        return MarkResult(existing, "unchanged", warnings)

    # ---- negative balance warning for quota leave
    new_units = _units(first, second)
    old_units = existing.units() if existing else {}
    quota_codes = set(LeaveType.objects.filter(has_quota=True, is_active=True).values_list("code", flat=True))
    for code in quota_codes:
        extra = new_units.get(code, Decimal(0)) - Decimal(str(old_units.get(code, 0)))
        if extra <= 0:
            continue
        from leave.balances import balance_of, ensure_accruals
        ensure_accruals(company, min(day, datetime.date.today()))
        _, fy_end = fy_bounds(company, fy_of(day, company.fy_start_month))
        remaining = balance_of(employee, code, fy_end).remaining - extra
        if remaining < 0:
            msg = f"{code} balance for {employee.name} will be {remaining:g} (below zero)."
            if not allow_negative:
                raise NeedsConfirmation(msg + " Tick 'allow' and add a remark to go ahead, or use UL instead.")
            if not remark:
                raise MarkError(msg + " Please add a remark.")
            warnings.append(msg)

    # ---- comp off: warn when there is no valid credit left
    from feeds.compoff import balance_of as co_balance, co_code
    co = co_code()
    extra = new_units.get(co, Decimal(0)) - Decimal(str(old_units.get(co, 0)))
    if extra > 0:
        left = co_balance(employee, day) - extra
        if left < 0:
            msg = f"Comp-off balance for {employee.name} will be {left:g} (no approved credit left)."
            if not allow_negative:
                raise NeedsConfirmation(msg + " Tick 'allow' and add a remark to go ahead.")
            if not remark:
                raise MarkError(msg + " Please add a remark.")
            warnings.append(msg)

    # ---- save
    with transaction.atomic(), audit_reason(reason or (f"Remark: {remark}" if remark else "")):
        if not first:
            if existing:
                existing.delete()
                return MarkResult(None, "cleared", warnings)
            return MarkResult(None, "unchanged", warnings)
        entry = existing or AttendanceDay(company=company, employee=employee, date=day)
        entry.first_half, entry.second_half = first, second
        entry.source = source
        if remark or not existing:
            entry.remark = remark
        if chat_text:
            entry.chat_text = chat_text
        entry.updated_by = user if user and user.pk else None
        entry.save()
    return MarkResult(entry, "updated" if existing else "created", warnings)


def bulk_mark(user, employees, start, end, first, second=None, remark="", reason="", skip_off_days=True,
              overwrite=False, allow_negative=False):
    """Mark a range of days for several employees. Returns (done, skipped, errors) lists of text."""
    company = employees[0].company if employees else None
    cal = CompanyCalendar(company, start, end) if company else None
    done, skipped, errors = [], [], []
    existing = set(AttendanceDay.objects.filter(employee__in=employees, date__gte=start, date__lte=end)
                   .values_list("employee_id", "date"))
    for e in employees:
        d = start
        while d <= end:
            label = f"{e.name} {d:%d-%m-%Y}"
            if skip_off_days and not cal.is_working(d):
                skipped.append(f"{label}: {cal.kind(d).replace('_', ' ')}")
            elif not e.is_active_on(d):
                skipped.append(f"{label}: not on the rolls")
            elif (e.pk, d) in existing and not overwrite:
                skipped.append(f"{label}: already marked")
            else:
                try:
                    r = mark(user, e, d, first, second, remark, reason, source="bulk",
                             allow_negative=allow_negative, calendar=cal)
                    done.append(f"{label}: {r.action}")
                except (MarkError, NeedsConfirmation) as ex:
                    errors.append(f"{label}: {ex}")
            d += datetime.timedelta(days=1)
    return done, skipped, errors


def status_label(code):
    if code in FIXED_STATUSES:
        return FIXED_STATUSES[code]
    t = LeaveType.objects.filter(code=code).first()
    return t.name if t else code
