"""The 'wages' test under s.2(88) of the Code on Social Security, 2020.

Wages = all remuneration, including basic pay, dearness allowance and retaining
allowance, but excluding items (a) to (k). If items (a) to (i) together exceed
50% of all remuneration, the excess is added back to wages. Items (j) and (k)
(gratuity, retrenchment compensation and other terminal payments) are excluded
and are not counted in the 50% test.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from . import rules
from .money import q2

WAGES = "WAGES"          # counts as wages in full
POOL = "POOL"            # excluded items (a)-(i): counted in the 50% test
TERMINAL = "TERMINAL"    # excluded items (j)-(k): ignored for the test
IGNORE = "IGNORE"        # not remuneration (e.g. reimbursements already outside pay)

CATEGORIES = (WAGES, POOL, TERMINAL, IGNORE)

# Default treatment of common salary-register columns. Users can change this in the app.
DEFAULT_COMPONENT_MAP: dict[str, tuple[str, str]] = {
    "Basic": (WAGES, "Basic pay - expressly included in s.2(88)"),
    "DA": (WAGES, "Dearness allowance - expressly included"),
    "Retaining_Allowance": (WAGES, "Retaining allowance - expressly included"),
    "Special_Allowance": (WAGES, "Not in exclusions (a)-(k), so wages in full"),
    "Other_Allowance": (WAGES, "Not in exclusions (a)-(k), so wages in full - review"),
    "HRA": (POOL, "Exclusion (f) house rent allowance"),
    "Conveyance": (POOL, "Exclusion (d) conveyance allowance"),
    "LTA": (POOL, "Exclusion (d) value of travelling concession"),
    "Statutory_Bonus": (POOL, "Exclusion (a) statutory bonus"),
    "Special_Expenses": (POOL, "Exclusion (e) sums to defray special expenses"),
    "Overtime": (POOL, "Exclusion (h) overtime allowance"),
    "Commission": (POOL, "Exclusion (i) commission"),
    "Gratuity_Paid": (TERMINAL, "Exclusion (j) gratuity on termination"),
    "Retrenchment_Compensation": (TERMINAL, "Exclusion (k) retrenchment / ex gratia"),
}

# Pre-Code "basic wages" used for the comparison column.
OLD_BASIC_WAGE_COMPONENTS = ("Basic", "DA", "Retaining_Allowance")


@dataclass(frozen=True)
class WageTestResult:
    total_remuneration: Decimal
    included: Decimal
    pool: Decimal
    limit_amount: Decimal
    add_back: Decimal
    code_wages: Decimal
    old_basic_wages: Decimal

    @property
    def pool_share(self) -> Decimal:
        if self.total_remuneration == 0:
            return Decimal("0")
        return q2(self.pool / self.total_remuneration * 100)


def wage_test(
    components: dict[str, Decimal],
    component_map: dict[str, str],
    exclusion_limit: Decimal = rules.EXCLUSION_LIMIT,
    employer_pf_contribution: Decimal = Decimal("0"),
) -> WageTestResult:
    """Apply the s.2(88) test to one employee's monthly pay components.

    `component_map` maps a column name to one of CATEGORIES. Columns that are not
    mapped raise an error so nothing is silently dropped.
    `employer_pf_contribution` is optional: exclusion (c) covers the employer's PF
    contribution, but whether it belongs in the test is not settled, so the app
    leaves it out unless the user chooses otherwise.
    """
    included = Decimal("0")
    pool = Decimal("0")
    for name, amount in components.items():
        if name not in component_map:
            raise KeyError(f"Pay component '{name}' has no wages treatment set")
        category = component_map[name]
        if category not in CATEGORIES:
            raise ValueError(f"Unknown category '{category}' for '{name}'")
        if amount < 0:
            raise ValueError(f"Pay component '{name}' is negative")
        if category == WAGES:
            included += amount
        elif category == POOL:
            pool += amount

    pool += employer_pf_contribution
    total = included + pool
    limit_amount = q2(total * exclusion_limit)
    add_back = max(Decimal("0"), q2(pool - limit_amount))
    old_basic = sum(
        (components.get(name, Decimal("0")) for name in OLD_BASIC_WAGE_COMPONENTS),
        Decimal("0"),
    )
    return WageTestResult(
        total_remuneration=q2(total),
        included=q2(included),
        pool=q2(pool),
        limit_amount=limit_amount,
        add_back=add_back,
        code_wages=q2(included + add_back),
        old_basic_wages=q2(old_basic),
    )
