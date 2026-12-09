"""
Leave balance calculations.

For a quota leave type (EL, CL, SL, M) in a financial year:

  If opening data exists for the FY (FY 2026-27, as of 30 Nov 2026):
      Remaining = Brought forward + Opening quota + intern additions after the opening date
                  − taken up to the opening date − taken after the opening date
  Otherwise (a later FY, or someone without opening data):
      Remaining = Brought forward + Annual quota + intern additions − taken in the FY

Annual quota = the employee's override, else the company default for the employee type.
A person who joins during the FY gets the default pro-rated (see prorate()).

Brought forward = for a type that carries forward (EL), the unused balance at the end of
the previous FY (never below zero); other types lapse on 31 March. For the opening FY it
comes from the opening data (the EL/CL/SL/M columns of the employee master sheet).

Half days count 0.5. "Taken" is read from AttendanceDay records.
"""
import datetime
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum

from attendance.models import AttendanceDay
from core.audit import audit_reason
from core.dates import fy_of
from masters.models import Employee

from .calendar import add_months, fy_bounds, month_start
from .models import (InternAccrualRule, LeaveAccrual, LeaveType, OpeningBalance, QuotaDefault,
                     QuotaOverride)

ZERO = Decimal("0")


@dataclass
class Balance:
    code: str
    quota: Decimal = ZERO            # opening quota (if opening data) or annual quota
    brought_forward: Decimal = ZERO  # balance carried in from earlier years
    from_opening: bool = False
    accrued: Decimal = ZERO          # intern additions counted in this balance
    taken_opening: Decimal = ZERO    # taken up to the opening date (from opening data)
    taken_since: Decimal = ZERO      # taken in Upasthiti
    extra: dict = field(default_factory=dict)

    @property
    def entitlement(self):
        return self.brought_forward + self.quota + self.accrued

    @property
    def taken(self):
        return self.taken_opening + self.taken_since

    @property
    def remaining(self):
        return self.entitlement - self.taken


def quota_types():
    return list(LeaveType.objects.filter(has_quota=True, is_active=True))


def leave_taken(company, employee_ids, start, end, after_per_employee=None):
    """
    {employee_id: {code: Decimal units}} from attendance between start and end (inclusive).
    after_per_employee: {employee_id: date} — only count days after that date for that person.
    """
    out = defaultdict(lambda: defaultdict(lambda: ZERO))
    rows = AttendanceDay.objects.filter(company=company, employee_id__in=employee_ids,
                                        date__gte=start, date__lte=end).values_list(
        "employee_id", "date", "first_half", "second_half")
    half = Decimal("0.5")
    for emp_id, day, h1, h2 in rows:
        cutoff = (after_per_employee or {}).get(emp_id)
        if cutoff and day <= cutoff:
            continue
        out[emp_id][h1] += half
        out[emp_id][h2] += half
    return out


def months_in_fy(company, fy, joined):
    """
    Months of the FY a new joiner is entitled to. The joining month counts if the person
    joined on or before the 15th. Someone who joined before the FY gets all 12.
    """
    fy_start, fy_end = fy_bounds(company, fy)
    if not joined or joined <= fy_start:
        return 12
    if joined > fy_end:
        return 0
    first = month_start(joined) if joined.day <= 15 else add_months(month_start(joined), 1)
    months = 0
    m = first
    while m <= fy_end:
        months += 1
        m = add_months(m, 1)
    return months


def prorate(days, months):
    """Annual days × months / 12, rounded to the nearest half day."""
    if months >= 12:
        return days
    return (Decimal(days) * months / 12 * 2).quantize(Decimal("1"), rounding=ROUND_HALF_UP) / 2


def quota_for(company, fy, employees, types):
    """
    {(employee_id, code): annual quota}: the employee's override if present, else the company
    default for the employee type, pro-rated for people who join during the FY.
    """
    defaults = {(q.employee_type, q.leave_type.code): q.days
                for q in QuotaDefault.objects.filter(company=company, fy=fy).select_related("leave_type")}
    overrides = {(o.employee_id, o.leave_type.code): o.days
                 for o in QuotaOverride.objects.filter(company=company, fy=fy).select_related("leave_type")}
    out = {}
    for e in employees:
        months = months_in_fy(company, fy, e.date_of_joining)
        for t in types:
            if (e.pk, t.code) in overrides:
                out[(e.pk, t.code)] = overrides[(e.pk, t.code)]
            else:
                out[(e.pk, t.code)] = prorate(defaults.get((e.employee_type, t.code), ZERO), months)
    return out


def first_tracked_fy(company):
    """The FY that holds the opening date; nothing is carried in from before it except opening data."""
    return fy_of(company.opening_date, company.fy_start_month)


def carried_in(company, employees, fy, types):
    """{(employee_id, code): unused balance at the end of fy-1} for types that carry forward."""
    carry = [t for t in types if t.carry_forward]
    out = {}
    if not carry or fy - 1 < first_tracked_fy(company):
        return out
    _, prev_end = fy_bounds(company, fy - 1)
    prev = balances(company, employees, prev_end, carry)
    for e in employees:
        for t in carry:
            out[(e.pk, t.code)] = max(prev[e.pk][t.code].remaining, ZERO)
    return out


def balances(company, employees, as_of: datetime.date, types=None):
    """{employee_id: {code: Balance}} for the quota leave types, as of a date (inclusive)."""
    types = types or quota_types()
    employees = list(employees)
    ids = [e.pk for e in employees]
    fy = fy_of(as_of, company.fy_start_month)
    fy_start, _ = fy_bounds(company, fy)

    openings = {(o.employee_id, o.leave_type.code): o for o in OpeningBalance.objects.filter(
        company=company, fy=fy, employee_id__in=ids).select_related("leave_type")}
    opening_date = {o.employee_id: o.as_of for o in openings.values()}
    quotas = quota_for(company, fy, employees, types)
    accrued = defaultdict(lambda: ZERO)
    for row in LeaveAccrual.objects.filter(company=company, employee_id__in=ids, month__gte=fy_start,
                                           month__lte=as_of).values("employee_id", "leave_type__code").annotate(d=Sum("days")):
        accrued[(row["employee_id"], row["leave_type__code"])] = row["d"]
    taken = leave_taken(company, ids, fy_start, as_of, opening_date)
    carried = carried_in(company, employees, fy, types)

    out = {}
    for e in employees:
        per = {}
        for t in types:
            b = Balance(code=t.code)
            ob = openings.get((e.pk, t.code))
            if ob:
                b.from_opening = True
                b.quota = ob.opening_quota
                b.brought_forward = ob.brought_forward
                b.taken_opening = ob.taken
            else:
                b.quota = quotas[(e.pk, t.code)]
                b.brought_forward = carried.get((e.pk, t.code), ZERO)
            b.accrued = accrued[(e.pk, t.code)]
            b.taken_since = taken[e.pk][t.code]
            per[t.code] = b
        out[e.pk] = per
    return out


def balance_of(employee, code, as_of):
    t = LeaveType.objects.get(code=code)
    return balances(employee.company, [employee], as_of, [t])[employee.pk][code]


# ---------------------------------------------------------------- intern additions
def ensure_accruals(company, upto: datetime.date):
    """
    Credit the monthly intern additions for every month from the tracking start up to `upto`.
    Safe to call often: a month already credited is never changed (Admin edits are kept).
    An intern is credited for a month if on the rolls on the 1st of that month.
    """
    first = month_start(company.tracking_start)
    last = month_start(upto)
    if last < first:
        return 0
    rules = defaultdict(list)
    for r in InternAccrualRule.objects.filter(company=company).select_related("leave_type"):
        rules[r.fy].append(r)
    if not rules:
        return 0
    interns = list(Employee.objects.filter(company=company, employee_type=Employee.TYPE_INTERN))
    existing = set(LeaveAccrual.objects.filter(company=company, month__gte=first, month__lte=last)
                   .values_list("employee_id", "leave_type_id", "month"))
    created = 0
    with transaction.atomic(), audit_reason("Monthly intern leave addition"):
        m = first
        while m <= last:
            for rule in rules.get(fy_of(m, company.fy_start_month), []):
                if rule.monthly_days <= 0:
                    continue
                for e in interns:
                    if not e.is_active_on(m) or (e.pk, rule.leave_type_id, m) in existing:
                        continue
                    LeaveAccrual.objects.create(company=company, employee=e, leave_type=rule.leave_type,
                                                month=m, days=rule.monthly_days)
                    existing.add((e.pk, rule.leave_type_id, m))
                    created += 1
            m = add_months(m, 1)
    return created
