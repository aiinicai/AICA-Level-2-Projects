"""Statutory parameters, kept as data so they can be updated when the law changes.

Every figure carries the source it came from. Check these against the official
notification before relying on the output for a real engagement.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class CeilingPeriod:
    """A PF wage ceiling that applies from `start` to `end` (inclusive)."""

    start: date
    end: date | None
    ceiling: Decimal
    source: str


# Wage ceiling for Chapter III of the Code on Social Security, 2020 (EPF, EPS, EDLI).
PF_WAGE_CEILINGS: tuple[CeilingPeriod, ...] = (
    CeilingPeriod(
        start=date(2014, 9, 1),
        end=date(2026, 9, 16),
        ceiling=Decimal("15000"),
        source="Rs 15,000 from 1-9-2014; continued under S.O. 2702(E) dated 29-5-2026",
    ),
    CeilingPeriod(
        start=date(2026, 9, 17),
        end=None,
        ceiling=Decimal("25000"),
        source="S.O. 5109(E) dated 17-9-2026 under s.2(89), Code on Social Security, 2020",
    ),
)

# Ceiling used for the "before the Codes" comparison column.
OLD_BASIS_CEILING = Decimal("15000")

# Contribution rates (EPF Scheme 2026, EPS 2026, EDLI 2026 kept the earlier rates).
EMPLOYEE_PF_RATE = Decimal("0.12")
EMPLOYER_TOTAL_RATE = Decimal("0.12")
EPS_RATE = Decimal("0.0833")
EDLI_RATE = Decimal("0.005")
ADMIN_RATE = Decimal("0.005")
ADMIN_MIN_WITH_MEMBERS = Decimal("500")
ADMIN_MIN_NO_MEMBERS = Decimal("75")
EPS_AGE_LIMIT_YEARS = 58

# EPF Scheme 2026 (G.S.R. 525(E), 29-6-2026) adopts "wages" under s.2(88) of the Code.
# Sources differ on the start (29 June vs 1 July 2026), so the first supported
# wage month is July 2026.
FIRST_SUPPORTED_WAGE_MONTH = date(2026, 7, 1)

# s.2(88) proviso: excluded items (a)-(i) above this share of total remuneration
# are added back to wages.
EXCLUSION_LIMIT = Decimal("0.50")

# Gratuity: s.53, Code on Social Security, 2020; ceiling as per Ministry of Labour FAQs.
GRATUITY_DAYS = Decimal("15")
GRATUITY_DIVISOR = Decimal("26")
GRATUITY_CEILING = Decimal("2000000")
PERMANENT_VESTING_YEARS = 5
FIXED_TERM_VESTING_YEARS = 1

SOURCES: tuple[tuple[str, str], ...] = (
    ("PF wage ceiling Rs 25,000 from 17-9-2026",
     "S.O. 5109(E) dated 17-9-2026, Ministry of Labour and Employment"),
    ("September 2026 split (16/30 and 14/30) and worked examples",
     "EPFO FAQs on revision of wage ceiling, Q7, Q9, Q13"),
    ("Contribution split 12% / 8.33% EPS / EDLI 0.5% / admin 0.5% (min Rs 500)",
     "EPF Scheme 2026, EPS 2026, EDLI 2026; EPFO FAQ Q13"),
    ("Definition of wages and the 50% add-back",
     "s.2(88) Code on Social Security, 2020 (same as s.2(y) Code on Wages, 2019)"),
    ("Gratuity: 15/26 x wages x years, part year > 6 months counts, ceiling Rs 20 lakh",
     "s.53 Code on Social Security, 2020; Rule 33 SS (Central) Rules 2026; MoLE FAQs"),
    ("Increase in gratuity is past service cost",
     "ICAI ASB FAQs on accounting implications of the New Labour Codes"),
)


def ceiling_on(day: date) -> Decimal:
    """Return the PF wage ceiling in force on `day`."""
    for period in PF_WAGE_CEILINGS:
        if period.start <= day and (period.end is None or day <= period.end):
            return period.ceiling
    raise ValueError(f"No PF wage ceiling configured for {day.isoformat()}")
