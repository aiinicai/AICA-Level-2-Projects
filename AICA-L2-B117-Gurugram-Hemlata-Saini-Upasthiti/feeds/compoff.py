"""
Comp off (CO).

1. propose()  Work seen on a weekly off or holiday (stand-up P, a daily update, or timesheet
              hours) creates ONE pending credit per person per date:
                - stand-up full day P → 1, half day P → ½
                - daily update → 1
                - timesheet: 4.5 hours or more → 1, less → ½
              If several sources show work on the same date, the larger value is kept while the
              credit is still pending. Approved or rejected credits are never changed by an import.
2. Approval   Admin (or a user with the 'approve comp offs' right) approves or rejects each
              credit. An approved credit expires `comp_off_expiry_days` after the date worked.
3. ledger()   Using a CO (status CO on a working day) takes days from the oldest credit that
              is still valid on that day. Unused days past expiry lapse.
              The opening comp off (earned − used to 30 Nov) is treated as one credit dated on
              the opening date.
"""
from __future__ import annotations

import datetime
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone

from attendance.models import AttendanceDay
from leave.calendar import CompanyCalendar
from leave.models import LeaveType, OpeningCompOff

from .models import CompOffCredit

ZERO = Decimal("0")
HALF = Decimal("0.5")
ONE = Decimal("1")
FULL_DAY_HOURS = Decimal("4.5")       # timesheet hours below this earn ½ a comp off


def co_code():
    t = LeaveType.objects.filter(is_comp_off=True).order_by("sort_order").first()
    return t.code if t else "CO"


def days_for_hours(hours) -> Decimal:
    hours = Decimal(str(hours or 0))
    if hours <= 0:
        return ZERO
    return ONE if hours >= FULL_DAY_HOURS else HALF


def propose(employee, day, days, source, evidence="", calendar=None):
    """
    Create or raise a pending credit if `day` is a weekly off or holiday. Returns the credit,
    or None when the day is a working day / nothing to credit.
    """
    days = Decimal(str(days))
    if days <= 0:
        return None
    cal = calendar or CompanyCalendar(employee.company, day, day)
    kind = cal.kind(day)
    if kind == "working":
        return None
    label = cal.holidays.get(day, "") if kind == "holiday" else "Weekly off"
    credit, created = CompOffCredit.objects.get_or_create(
        employee=employee, date=day,
        defaults={"company": employee.company, "days": days, "sources": source, "day_kind": label[:20],
                  "evidence": evidence[:2000]})
    if created or credit.state != CompOffCredit.PENDING:
        return credit
    changed = []
    if source not in credit.sources.split(", "):
        credit.sources = ", ".join(filter(None, [credit.sources, source]))[:60]
        changed.append("sources")
        if evidence:
            credit.evidence = (credit.evidence + "\n" + evidence)[:2000]
            changed.append("evidence")
    if days > credit.days:
        credit.days = days
        changed.append("days")
    if changed:
        credit.save(update_fields=changed)
    return credit


def decide(credit, user, approve: bool, note=""):
    """Approve or reject one pending credit."""
    credit.state = CompOffCredit.APPROVED if approve else CompOffCredit.REJECTED
    credit.expires_on = credit.expiry_for() if approve else None
    credit.note = (note or "")[:300]
    credit.decided_by = user
    credit.decided_at = timezone.now()
    credit.save()
    return credit


# ------------------------------------------------------------------ balance
@dataclass
class Lot:
    date: datetime.date
    days: Decimal
    expires_on: datetime.date | None
    left: Decimal = ZERO
    label: str = ""


@dataclass
class Ledger:
    opening: Decimal = ZERO          # net opening comp off (earned − used to the opening date)
    earned: Decimal = ZERO           # approved credits up to the date
    used: Decimal = ZERO             # CO taken from the opening date up to the date
    expired: Decimal = ZERO          # unused days that lapsed
    short: Decimal = ZERO            # CO taken with no valid credit (shows as negative balance)
    pending: Decimal = ZERO          # credits waiting for approval
    expiring_soon: Decimal = ZERO    # valid days that lapse in the next 7 days
    lots: list = field(default_factory=list)

    @property
    def balance(self):
        return sum((lot.left for lot in self.lots if lot.left > 0), ZERO) - self.short


def ledger(company, employees, as_of: datetime.date, soon_days=7) -> dict:
    """{employee_id: Ledger} as of a date (inclusive)."""
    employees = list(employees)
    ids = [e.pk for e in employees]
    code = co_code()
    expiry = datetime.timedelta(days=company.comp_off_expiry_days)
    out = {pk: Ledger() for pk in ids}
    lots = defaultdict(list)

    for o in OpeningCompOff.objects.filter(company=company, employee_id__in=ids, as_of__lte=as_of).order_by("fy"):
        net = (o.earned or ZERO) - (o.used or ZERO)
        if net > 0:
            out[o.employee_id].opening += net
            lots[o.employee_id].append(Lot(o.as_of, net, o.as_of + expiry, net, "Opening"))
    for c in CompOffCredit.objects.filter(company=company, employee_id__in=ids, date__lte=as_of):
        if c.state == CompOffCredit.APPROVED:
            out[c.employee_id].earned += c.days
            lots[c.employee_id].append(Lot(c.date, c.days, c.expires_on or c.date + expiry, c.days, c.date.strftime("%d-%m-%Y")))
        elif c.state == CompOffCredit.PENDING:
            out[c.employee_id].pending += c.days

    uses = defaultdict(list)
    taken = AttendanceDay.objects.filter(Q(first_half=code) | Q(second_half=code), company=company,
                                         employee_id__in=ids, date__gte=company.tracking_start, date__lte=as_of)
    for a in taken:
        uses[a.employee_id].append((a.date, Decimal(str(a.units().get(code, 0)))))

    for pk in ids:
        led = out[pk]
        mine = sorted(lots[pk], key=lambda lot: lot.date)
        for day, need in sorted(uses[pk]):
            led.used += need
            for lot in mine:                         # oldest first, still valid on the day used
                if need <= 0:
                    break
                if lot.left <= 0 or (lot.expires_on and lot.expires_on < day):
                    continue
                take = min(lot.left, need)
                lot.left -= take
                need -= take
            led.short += need
        for lot in mine:
            if lot.left > 0 and lot.expires_on and lot.expires_on < as_of:
                led.expired += lot.left
                lot.left = ZERO
            elif lot.left > 0 and lot.expires_on and lot.expires_on <= as_of + datetime.timedelta(days=soon_days):
                led.expiring_soon += lot.left
        led.lots = mine
    return out


def balance_of(employee, as_of) -> Decimal:
    return ledger(employee.company, [employee], as_of)[employee.pk].balance
