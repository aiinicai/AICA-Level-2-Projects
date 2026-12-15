"""Run every check for a whole salary register and summarise the results."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

import pandas as pd

from . import gratuity as grat
from . import pf, rules
from .loader import EmployeeRecord
from .wages import WageTestResult, wage_test


@dataclass(frozen=True)
class Settings:
    wage_month: date
    valuation_date: date
    component_map: dict[str, str]
    rounding: str = pf.PAISE_MODE
    exclusion_limit: Decimal = rules.EXCLUSION_LIMIT
    include_employer_pf_in_test: bool = False


@dataclass(frozen=True)
class EmployeeResult:
    record: EmployeeRecord
    token: str
    wage: WageTestResult
    new: pf.Contribution
    old: pf.Contribution
    gratuity: grat.GratuityImpact

    @property
    def flags(self) -> tuple[str, ...]:
        extra = ("ADD_BACK_APPLIED",) if self.wage.add_back > 0 else ()
        return extra + self.new.flags


@dataclass
class Analysis:
    settings: Settings
    results: list[EmployeeResult]
    summary: dict[str, object] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


FLAG_TEXT = {"ADD_BACK_APPLIED": "Excluded allowances exceed 50% - excess added back to wages", **pf.FLAG_TEXT}


def _employer_pf(c: pf.Contribution) -> Decimal:
    return c.employer_epf + c.eps


def analyse_employee(record: EmployeeRecord, settings: Settings, token: str) -> EmployeeResult:
    status = pf.MemberStatus(
        pf_member=record.pf_member,
        eps_member=record.eps_member,
        higher_wages=record.higher_wages,
        date_of_birth=record.date_of_birth,
    )
    periods = pf.wage_month_periods(settings.wage_month)
    paid_days = record.paid_days if (record.paid_days and len(periods) == 2) else None

    employer_pf = Decimal("0")
    for _ in range(20):  # only loops when the employer-PF option is on
        wage = wage_test(record.components, settings.component_map, settings.exclusion_limit, employer_pf)
        new = pf.compute_contribution(wage.code_wages, status, settings.wage_month, paid_days, settings.rounding)
        if not settings.include_employer_pf_in_test or _employer_pf(new) == employer_pf:
            break
        employer_pf = _employer_pf(new)

    old = pf.compute_contribution(
        wage.old_basic_wages, status, settings.wage_month, None, settings.rounding,
        ceiling_override=rules.OLD_BASIS_CEILING,
    )
    impact = grat.gratuity_impact(
        wage.old_basic_wages, wage.code_wages, record.date_of_joining,
        settings.valuation_date, record.employment_type,
    )
    return EmployeeResult(record, token, wage, new, old, impact)


def _admin_payable(results: list[pf.Contribution]) -> Decimal:
    raw = sum((c.admin for c in results), Decimal("0"))
    minimum = rules.ADMIN_MIN_WITH_MEMBERS if any(c.contributing for c in results) else rules.ADMIN_MIN_NO_MEMBERS
    return max(raw, minimum)


def analyse(records: list[EmployeeRecord], settings: Settings) -> Analysis:
    analysis = Analysis(settings=settings, results=[])
    try:
        pf.wage_month_periods(settings.wage_month)
    except ValueError as exc:
        analysis.errors.append(str(exc))
        return analysis
    for number, record in enumerate(records, start=1):
        try:
            analysis.results.append(analyse_employee(record, settings, f"EMP_{number:03d}"))
        except (KeyError, ValueError) as exc:
            analysis.errors.append(f"Row {record.row_number} ({record.emp_id}): {exc}")
    analysis.summary = summarise(analysis.results, settings)
    return analysis


def _total(values) -> Decimal:
    return sum(values, Decimal("0"))


def summarise(results: list[EmployeeResult], settings: Settings) -> dict[str, object]:
    new = [r.new for r in results]
    old = [r.old for r in results]

    def count(flag: str) -> int:
        return sum(1 for r in results if flag in r.flags)

    admin_new = _admin_payable(new) if results else Decimal("0")
    admin_old = _admin_payable(old) if results else Decimal("0")
    employer_new = _total(c.employer_epf + c.eps + c.edli for c in new) + admin_new
    employer_old = _total(c.employer_epf + c.eps + c.edli for c in old) + admin_old
    periods = pf.wage_month_periods(settings.wage_month)
    return {
        "wage_month": settings.wage_month.strftime("%B %Y"),
        "split_month": len(periods) > 1,
        "period_labels": [p.label for p in periods],
        "employees": len(results),
        "contributing": sum(1 for c in new if c.contributing),
        "add_back_count": count("ADD_BACK_APPLIED"),
        "add_back_total": _total(r.wage.add_back for r in results),
        "newly_covered": count(pf.FLAG_NEWLY_COVERED),
        "compliance_gap": count(pf.FLAG_COMPLIANCE_GAP),
        "eps_enrolment": count(pf.FLAG_EPS_ENROL),
        "excluded": count(pf.FLAG_EXCLUDED),
        "age_58": count(pf.FLAG_EPS_AGE),
        "epf_wages": _total(c.epf_wage for c in new),
        "employee_share": _total(c.employee_share for c in new),
        "eps": _total(c.eps for c in new),
        "employer_epf": _total(c.employer_epf for c in new),
        "edli": _total(c.edli for c in new),
        "admin_payable": admin_new,
        "total_remittance": _total(c.employee_share + c.employer_epf + c.eps + c.edli for c in new) + admin_new,
        "employer_cost_new": employer_new,
        "employer_cost_old": employer_old,
        "employer_cost_change": employer_new - employer_old,
        "employee_share_old": _total(c.employee_share for c in old),
        "gratuity_old": _total(r.gratuity.old_amount for r in results),
        "gratuity_new": _total(r.gratuity.new_amount for r in results),
        "gratuity_increase": _total(r.gratuity.increase for r in results),
        "gratuity_increase_vested": _total(r.gratuity.increase for r in results if r.gratuity.vested),
        "gratuity_capped": sum(1 for r in results if r.gratuity.capped),
        "valuation_date": settings.valuation_date.strftime("%d-%m-%Y"),
        "rounding": settings.rounding,
    }


def results_frame(analysis: Analysis, include_names: bool = True) -> pd.DataFrame:
    rows = []
    split = analysis.summary.get("split_month", False)
    for r in analysis.results:
        row = {
            "Emp_ID": r.record.emp_id if include_names else r.token,
            "Token": r.token,
        }
        if include_names:
            row["Employee_Name"] = r.record.name
        row.update({
            "Employment_Type": r.record.employment_type,
            "Total_Remuneration": float(r.wage.total_remuneration),
            "Included_Wages": float(r.wage.included),
            "Excluded_Items_a_to_i": float(r.wage.pool),
            "Excluded_Share_%": float(r.wage.pool_share),
            "Add_Back": float(r.wage.add_back),
            "Code_Wages_s2_88": float(r.wage.code_wages),
            "Old_Basic_Wages": float(r.wage.old_basic_wages),
            "PF_Member": "Y" if r.record.pf_member else "N",
            "EPS_Member": "Y" if r.record.eps_member else "N",
            "EPF_Wage": float(r.new.epf_wage),
            "EPS_Wage": float(r.new.eps_wage),
            "EDLI_Wage": float(r.new.edli_wage),
            "Employee_Share_12%": float(r.new.employee_share),
            "EPS_8.33%": float(r.new.eps),
            "Employer_EPF": float(r.new.employer_epf),
            "EDLI_0.5%": float(r.new.edli),
            "Admin_0.5%": float(r.new.admin),
            "Employer_Cost": float(r.new.employer_cost),
            "Total_Remittance": float(r.new.total_remittance),
            "Old_Employer_Cost": float(r.old.employer_cost),
            "Employer_Cost_Change": float(r.new.employer_cost - r.old.employer_cost),
        })
        if split:
            row["EPF_Wage_Period_1"] = float(r.new.periods[0].epf_wage)
            row["EPF_Wage_Period_2"] = float(r.new.periods[1].epf_wage)
        row.update({
            "Service_Years_Counted": r.gratuity.service.counted_years,
            "Gratuity_Vested": "Y" if r.gratuity.vested else "N",
            "Gratuity_Old_Basis": float(r.gratuity.old_amount),
            "Gratuity_New_Basis": float(r.gratuity.new_amount),
            "Gratuity_Increase": float(r.gratuity.increase),
            "Gratuity_Capped_20L": "Y" if r.gratuity.capped else "N",
            "Flags": ", ".join(r.flags),
            "What_To_Do": " | ".join(FLAG_TEXT[f] for f in r.flags),
        })
        rows.append(row)
    return pd.DataFrame(rows)
