"""Gratuity under s.53 of the Code on Social Security, 2020 - a simple, non-actuarial estimate.

Gratuity = 15/26 x last drawn monthly wages x years of service, where a part
year of more than six months counts as a full year, capped at Rs 20 lakh.
Permanent employees vest after 5 years; fixed-term employees after 1 year.
This is an accrued-liability estimate for impact analysis only. Accounts need an
actuarial valuation under AS 15 / Ind AS 19.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from dateutil.relativedelta import relativedelta

from . import rules
from .money import q2

PERMANENT = "Permanent"
FIXED_TERM = "Fixed-Term"


@dataclass(frozen=True)
class Service:
    years: int
    months: int
    days: int
    counted_years: int


@dataclass(frozen=True)
class GratuityImpact:
    service: Service
    vested: bool
    old_amount: Decimal
    new_amount: Decimal
    capped: bool

    @property
    def increase(self) -> Decimal:
        return self.new_amount - self.old_amount


def service_on(date_of_joining: date, valuation_date: date) -> Service:
    if date_of_joining > valuation_date:
        raise ValueError("Date of joining is after the valuation date")
    delta = relativedelta(valuation_date, date_of_joining)
    counted = delta.years
    if delta.months > 6 or (delta.months == 6 and delta.days > 0):
        counted += 1
    return Service(delta.years, delta.months, delta.days, counted)


def gratuity_amount(monthly_wages: Decimal, counted_years: int) -> tuple[Decimal, bool]:
    """Return (amount, capped)."""
    raw = monthly_wages * rules.GRATUITY_DAYS / rules.GRATUITY_DIVISOR * Decimal(counted_years)
    if raw > rules.GRATUITY_CEILING:
        return rules.GRATUITY_CEILING, True
    return q2(raw), False


def is_vested(service: Service, employment_type: str) -> bool:
    if employment_type == FIXED_TERM:
        return service.years >= rules.FIXED_TERM_VESTING_YEARS
    return service.years >= rules.PERMANENT_VESTING_YEARS


def gratuity_impact(
    old_wages: Decimal,
    new_wages: Decimal,
    date_of_joining: date,
    valuation_date: date,
    employment_type: str = PERMANENT,
) -> GratuityImpact:
    if employment_type not in (PERMANENT, FIXED_TERM):
        raise ValueError(f"Employment type must be '{PERMANENT}' or '{FIXED_TERM}'")
    service = service_on(date_of_joining, valuation_date)
    old_amount, _ = gratuity_amount(old_wages, service.counted_years)
    new_amount, capped = gratuity_amount(new_wages, service.counted_years)
    return GratuityImpact(
        service=service,
        vested=is_vested(service, employment_type),
        old_amount=old_amount,
        new_amount=new_amount,
        capped=capped,
    )
