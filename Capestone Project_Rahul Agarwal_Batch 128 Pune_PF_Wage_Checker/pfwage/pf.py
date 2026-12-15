"""EPF, EPS, EDLI and administration charges for one employee for one wage month.

The method follows the EPFO FAQs on the revision of the wage ceiling (Q7, Q9, Q13):
a month in which the ceiling changes is split into periods by calendar days, each
period uses its own ceiling, and one combined return is filed.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from dateutil.relativedelta import relativedelta

from . import rules
from .money import q0, q2

PAISE_MODE = "paise"
RUPEE_MODE = "rupee"

# Flag codes shown in the app and the working paper.
FLAG_COMPLIANCE_GAP = "NOT_ENROLLED_WAGES_WITHIN_OLD_CEILING"
FLAG_NEWLY_COVERED = "NEWLY_COVERED_UNDER_25000_CEILING"
FLAG_EXCLUDED = "EXCLUDED_EMPLOYEE_ABOVE_CEILING"
FLAG_EPS_ENROL = "EPS_ENROLMENT_REQUIRED"
FLAG_EPS_AGE = "EPS_NOT_PAYABLE_AGE_58"
FLAG_CAPPED = "WAGES_CAPPED_AT_CEILING"
FLAG_HIGHER = "CONTRIBUTING_ON_HIGHER_WAGES"
FLAG_SPLIT = "SPLIT_MONTH_CEILING_CHANGE"

FLAG_TEXT = {
    FLAG_COMPLIANCE_GAP: "Not enrolled although wages are within the old Rs 15,000 ceiling - past default to review",
    FLAG_NEWLY_COVERED: "Wages above Rs 15,000 but within Rs 25,000 - must be enrolled from 17-9-2026",
    FLAG_EXCLUDED: "Excluded employee: wages above the ceiling and not a member",
    FLAG_EPS_ENROL: "PF member not in EPS but eligible on wages within the ceiling - enrol in EPS",
    FLAG_EPS_AGE: "Aged 58 or more - no EPS share; full employer share goes to EPF",
    FLAG_CAPPED: "Wages above the ceiling - contribution restricted to the ceiling",
    FLAG_HIGHER: "Contributing on wages above the ceiling (higher-wage option)",
    FLAG_SPLIT: "Ceiling changed during the month - calculated in two periods",
}


@dataclass(frozen=True)
class MemberStatus:
    pf_member: bool
    eps_member: bool
    higher_wages: bool = False
    date_of_birth: date | None = None


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    ceiling: Decimal
    month_days: int

    @property
    def calendar_days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def label(self) -> str:
        return f"{self.start.day}-{self.end.day} {self.start:%b %Y} @ Rs {self.ceiling:,.0f}"


@dataclass(frozen=True)
class PeriodWages:
    period: Period
    covered: bool
    eps_eligible: bool
    epf_wage: Decimal
    eps_wage: Decimal
    edli_wage: Decimal


@dataclass(frozen=True)
class Contribution:
    periods: tuple[PeriodWages, ...]
    epf_wage: Decimal
    eps_wage: Decimal
    edli_wage: Decimal
    employee_share: Decimal
    eps: Decimal
    employer_epf: Decimal
    edli: Decimal
    admin: Decimal
    flags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def employer_cost(self) -> Decimal:
        return self.employer_epf + self.eps + self.edli + self.admin

    @property
    def total_remittance(self) -> Decimal:
        return self.employee_share + self.employer_cost

    @property
    def contributing(self) -> bool:
        return self.epf_wage > 0


def wage_month_periods(wage_month: date) -> list[Period]:
    """Split a wage month into periods with a constant ceiling."""
    first = wage_month.replace(day=1)
    if first < rules.FIRST_SUPPORTED_WAGE_MONTH:
        raise ValueError(
            "Wage months before July 2026 are not supported: the EPF Scheme 2026 "
            "wage definition starts then."
        )
    month_days = calendar.monthrange(first.year, first.month)[1]
    last = first.replace(day=month_days)
    periods: list[Period] = []
    start = first
    current = rules.ceiling_on(first)
    day = first
    while day <= last:
        ceiling = rules.ceiling_on(day)
        if ceiling != current:
            periods.append(Period(start, day - timedelta(days=1), current, month_days))
            start, current = day, ceiling
        day += timedelta(days=1)
    periods.append(Period(start, last, current, month_days))
    return periods


def _age_reached(dob: date | None, on: date, years: int) -> bool:
    return dob is not None and dob + relativedelta(years=years) <= on


def compute_contribution(
    wages: Decimal,
    status: MemberStatus,
    wage_month: date,
    paid_days: tuple[int, ...] | None = None,
    rounding: str = PAISE_MODE,
    ceiling_override: Decimal | None = None,
) -> Contribution:
    """Compute one employee's contributions for `wage_month`.

    `wages` are the month's wages under s.2(88) (or pre-Code basic wages when
    used for the comparison). `paid_days` optionally gives paid days in each
    period of a split month so a mid-month joiner's wages fall in the right
    period; by default wages are spread by calendar days, as in EPFO FAQ Q7.
    `ceiling_override` forces one full-month period at that ceiling (used for
    the before-the-Codes comparison).
    """
    if wages < 0:
        raise ValueError("Wages cannot be negative")
    if rounding not in (PAISE_MODE, RUPEE_MODE):
        raise ValueError(f"Unknown rounding mode '{rounding}'")

    if ceiling_override is not None:
        first = wage_month.replace(day=1)
        month_days = calendar.monthrange(first.year, first.month)[1]
        periods = [Period(first, first.replace(day=month_days), ceiling_override, month_days)]
    else:
        periods = wage_month_periods(wage_month)

    if paid_days is not None:
        if len(paid_days) != len(periods):
            raise ValueError(f"Expected {len(periods)} paid-day values, got {len(paid_days)}")
        if any(d < 0 for d in paid_days):
            raise ValueError("Paid days cannot be negative")
        for d, period in zip(paid_days, periods):
            if d > period.calendar_days:
                raise ValueError("Paid days exceed the days in the period")
        total_paid = sum(paid_days)
        shares = [
            Decimal(d) / Decimal(total_paid) if total_paid else Decimal("0") for d in paid_days
        ]
    else:
        shares = [Decimal(p.calendar_days) / Decimal(p.month_days) for p in periods]

    rows: list[PeriodWages] = []
    for period, share in zip(periods, shares):
        covered = status.pf_member or wages <= period.ceiling
        eps_ok = (
            covered
            and not _age_reached(status.date_of_birth, period.start, rules.EPS_AGE_LIMIT_YEARS)
            and (status.eps_member or wages <= period.ceiling)
        )
        earned = wages * share
        cap = period.ceiling * Decimal(period.calendar_days) / Decimal(period.month_days)
        capped = min(earned, cap)
        epf_wage = (earned if (status.pf_member and status.higher_wages) else capped) if covered else Decimal("0")
        rows.append(
            PeriodWages(
                period=period,
                covered=covered,
                eps_eligible=eps_ok,
                epf_wage=q2(epf_wage),
                eps_wage=q2(capped) if eps_ok else Decimal("0.00"),
                edli_wage=q2(capped) if covered else Decimal("0.00"),
            )
        )

    epf_wage = sum((r.epf_wage for r in rows), Decimal("0"))
    eps_wage = sum((r.eps_wage for r in rows), Decimal("0"))
    edli_wage = sum((r.edli_wage for r in rows), Decimal("0"))

    rnd = q2 if rounding == PAISE_MODE else q0
    employee = rnd(epf_wage * rules.EMPLOYEE_PF_RATE)
    employer_total = rnd(epf_wage * rules.EMPLOYER_TOTAL_RATE)
    eps = rnd(eps_wage * rules.EPS_RATE)
    edli = rnd(edli_wage * rules.EDLI_RATE)
    admin = rnd(epf_wage * rules.ADMIN_RATE)

    flags = _flags(wages, status, rows, wage_month, ceiling_override is None)
    return Contribution(
        periods=tuple(rows),
        epf_wage=epf_wage,
        eps_wage=eps_wage,
        edli_wage=edli_wage,
        employee_share=employee,
        eps=eps,
        employer_epf=employer_total - eps,
        edli=edli,
        admin=admin,
        flags=flags,
    )


def _flags(
    wages: Decimal,
    status: MemberStatus,
    rows: list[PeriodWages],
    wage_month: date,
    current_rules: bool,
) -> tuple[str, ...]:
    flags: list[str] = []
    any_covered = any(r.covered for r in rows)
    if not status.pf_member:
        if wages <= rules.OLD_BASIS_CEILING:
            flags.append(FLAG_COMPLIANCE_GAP)
        elif any_covered:
            flags.append(FLAG_NEWLY_COVERED)
        else:
            flags.append(FLAG_EXCLUDED)
    if any_covered and not status.eps_member and any(r.eps_eligible for r in rows):
        flags.append(FLAG_EPS_ENROL)
    if any(r.covered for r in rows) and _age_reached(
        status.date_of_birth, wage_month.replace(day=1), rules.EPS_AGE_LIMIT_YEARS
    ):
        flags.append(FLAG_EPS_AGE)
    max_ceiling = max(r.period.ceiling for r in rows)
    if any_covered and wages > max_ceiling:
        flags.append(FLAG_HIGHER if (status.pf_member and status.higher_wages) else FLAG_CAPPED)
    if current_rules and len(rows) > 1:
        flags.append(FLAG_SPLIT)
    return tuple(flags)
