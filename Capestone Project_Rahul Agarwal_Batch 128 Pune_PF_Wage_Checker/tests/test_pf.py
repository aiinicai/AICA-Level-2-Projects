"""PF/EPS/EDLI tests. Expected figures are EPFO's own worked examples (FAQs Q7 and Q13)."""
from datetime import date
from decimal import Decimal as D

import pytest

from pfwage import pf

SEP_2026 = date(2026, 9, 1)
OCT_2026 = date(2026, 10, 1)
AUG_2026 = date(2026, 8, 1)


def member(eps=True, higher=False, dob=None):
    return pf.MemberStatus(pf_member=True, eps_member=eps, higher_wages=higher, date_of_birth=dob)


NON_MEMBER = pf.MemberStatus(pf_member=False, eps_member=False)


class TestWageMonthPeriods:
    def test_september_2026_splits_at_17th(self):
        periods = pf.wage_month_periods(SEP_2026)
        assert [(p.start.day, p.end.day, p.ceiling) for p in periods] == [
            (1, 16, D("15000")),
            (17, 30, D("25000")),
        ]

    @pytest.mark.parametrize("month,ceiling", [(AUG_2026, D("15000")), (OCT_2026, D("25000"))])
    def test_other_months_have_one_period(self, month, ceiling):
        periods = pf.wage_month_periods(month)
        assert len(periods) == 1 and periods[0].ceiling == ceiling

    def test_months_before_july_2026_are_refused(self):
        with pytest.raises(ValueError, match="not supported"):
            pf.wage_month_periods(date(2026, 6, 1))


class TestEpfoFaqQ7September:
    """EPFO FAQ Q7: Rs 20,000 wage, September 2026, three scenarios."""

    def test_scenario_a_excluded_employee_becomes_member_from_17_sep(self):
        c = pf.compute_contribution(D("20000"), NON_MEMBER, SEP_2026)
        assert c.epf_wage == D("9333.33")
        assert c.eps_wage == D("9333.33")
        assert c.employee_share == D("1120.00")
        assert c.employer_epf == D("342.53")
        assert c.eps == D("777.47")
        assert c.edli == D("46.67")
        assert c.admin == D("46.67")
        assert c.total_remittance == D("2333.34")
        assert pf.FLAG_NEWLY_COVERED in c.flags

    def test_scenario_b_higher_wage_member_enrolled_in_eps_from_17_sep(self):
        c = pf.compute_contribution(D("20000"), member(eps=False, higher=True), SEP_2026)
        assert c.epf_wage == D("20000.00")
        assert c.eps_wage == D("9333.33")
        assert c.employee_share == D("2400.00")
        assert c.eps == D("777.47")
        assert c.employer_epf == D("1622.53")
        assert c.admin == D("100.00")
        # EPFO's table shows EDLI Rs 100 (0.5% of the full Rs 20,000). This tool caps
        # EDLI wages at the ceiling for each period (Rs 8,000 + Rs 9,333.33), giving
        # Rs 86.67. The difference is documented in docs/Assumptions_and_Law.md.
        assert c.edli == D("86.67")
        assert pf.FLAG_EPS_ENROL in c.flags

    def test_scenario_c_existing_member_capped_then_full(self):
        c = pf.compute_contribution(D("20000"), member(), SEP_2026)
        assert [r.epf_wage for r in c.periods] == [D("8000.00"), D("9333.33")]
        assert c.epf_wage == D("17333.33")
        assert c.employee_share == D("2080.00")
        assert c.employer_epf == D("636.13")
        assert c.eps == D("1443.87")
        assert c.edli == D("86.67")
        assert c.admin == D("86.67")
        assert c.total_remittance == D("4333.34")
        assert pf.FLAG_SPLIT in c.flags


class TestEpfoFaqQ13October:
    """EPFO FAQ Q13: contribution by salary band from October 2026 (whole rupees)."""

    @pytest.mark.parametrize(
        "wage,employee,eps,employer_epf,edli,admin",
        [
            ("10000", "1200", "833", "367", "50", "50"),
            ("15000", "1800", "1250", "550", "75", "75"),
            ("20000", "2400", "1666", "734", "100", "100"),
            ("25000", "3000", "2083", "917", "125", "125"),
        ],
    )
    def test_bands_for_eps_members(self, wage, employee, eps, employer_epf, edli, admin):
        c = pf.compute_contribution(D(wage), member(), OCT_2026, rounding=pf.RUPEE_MODE)
        assert (c.employee_share, c.eps, c.employer_epf, c.edli, c.admin) == (
            D(employee), D(eps), D(employer_epf), D(edli), D(admin)
        )

    def test_above_ceiling_without_eps_membership(self):
        c = pf.compute_contribution(D("35000"), member(eps=False), OCT_2026, rounding=pf.RUPEE_MODE)
        assert (c.employee_share, c.eps, c.employer_epf, c.edli, c.admin) == (
            D("3000"), D("0"), D("3000"), D("125"), D("125")
        )
        assert pf.FLAG_CAPPED in c.flags


class TestCoverageAndFlags:
    def test_non_member_within_old_ceiling_is_a_compliance_gap(self):
        c = pf.compute_contribution(D("14000"), NON_MEMBER, AUG_2026)
        assert pf.FLAG_COMPLIANCE_GAP in c.flags
        assert c.employee_share == D("1680.00")

    def test_non_member_above_new_ceiling_stays_excluded(self):
        c = pf.compute_contribution(D("30000"), NON_MEMBER, OCT_2026)
        assert c.flags == (pf.FLAG_EXCLUDED,)
        assert c.total_remittance == 0

    def test_boundary_exactly_25000_is_covered_and_25001_is_not(self):
        assert pf.compute_contribution(D("25000"), NON_MEMBER, OCT_2026).contributing
        assert not pf.compute_contribution(D("25001"), NON_MEMBER, OCT_2026).contributing

    def test_member_aged_58_gets_no_eps_and_full_12_percent_to_epf(self):
        c = pf.compute_contribution(D("20000"), member(dob=date(1968, 5, 10)), OCT_2026)
        assert c.eps == 0
        assert c.employer_epf == D("2400.00")
        assert pf.FLAG_EPS_AGE in c.flags

    def test_member_aged_57_still_gets_eps(self):
        c = pf.compute_contribution(D("20000"), member(dob=date(1969, 1, 1)), OCT_2026)
        assert c.eps == D("1666.00")

    def test_higher_wage_member_contributes_on_actual_wages_but_eps_is_capped(self):
        c = pf.compute_contribution(D("40000"), member(higher=True), OCT_2026)
        assert c.employee_share == D("4800.00")
        assert c.eps == D("2082.50")
        assert c.edli == D("125.00")
        assert c.admin == D("200.00")
        assert pf.FLAG_HIGHER in c.flags


class TestPaidDaysAndValidation:
    def test_joiner_on_20_september_has_all_wages_in_second_period(self):
        c = pf.compute_contribution(D("7333.33"), member(), SEP_2026, paid_days=(0, 11))
        assert c.periods[0].epf_wage == 0
        assert c.epf_wage == D("7333.33")

    def test_default_paid_days_match_calendar_split(self):
        assert pf.compute_contribution(D("20000"), member(), SEP_2026, paid_days=(16, 14)).epf_wage == D("17333.33")

    def test_zero_paid_days_gives_zero(self):
        assert pf.compute_contribution(D("20000"), member(), SEP_2026, paid_days=(0, 0)).epf_wage == 0

    @pytest.mark.parametrize("paid_days", [(16,), (17, 14), (-1, 14)])
    def test_bad_paid_days_are_rejected(self, paid_days):
        with pytest.raises(ValueError):
            pf.compute_contribution(D("20000"), member(), SEP_2026, paid_days=paid_days)

    def test_negative_wages_rejected(self):
        with pytest.raises(ValueError):
            pf.compute_contribution(D("-1"), member(), OCT_2026)

    def test_unknown_rounding_rejected(self):
        with pytest.raises(ValueError):
            pf.compute_contribution(D("1"), member(), OCT_2026, rounding="nearest")

    def test_old_basis_override_uses_one_full_month_period(self):
        c = pf.compute_contribution(D("20000"), member(), SEP_2026, ceiling_override=D("15000"))
        assert len(c.periods) == 1 and c.epf_wage == D("15000.00")
        assert pf.FLAG_SPLIT not in c.flags
