from datetime import date
from decimal import Decimal as D

import pytest

from pfwage import gratuity as g
from pfwage import rules
from pfwage.wages import POOL, TERMINAL, WAGES, IGNORE, wage_test

MAP = {
    "Basic": WAGES, "DA": WAGES, "Special_Allowance": WAGES,
    "HRA": POOL, "Conveyance": POOL, "Overtime": POOL, "Commission": POOL,
    "Gratuity_Paid": TERMINAL, "Reimbursement": IGNORE,
}


class TestFiftyPercentRule:
    def test_taxmann_example_30_70_split_moves_wages_to_50000(self):
        # Rs 1,00,000: basic 30,000; allowances 70,000 all within (a)-(i).
        r = wage_test({"Basic": D("30000"), "HRA": D("40000"), "Conveyance": D("30000")}, MAP)
        assert r.add_back == D("20000.00")
        assert r.code_wages == D("50000.00")
        assert r.old_basic_wages == D("30000.00")

    def test_no_add_back_when_excluded_items_within_half(self):
        r = wage_test({"Basic": D("15000"), "HRA": D("7500"), "Conveyance": D("2500")}, MAP)
        assert r.add_back == 0 and r.code_wages == D("15000.00")

    def test_exactly_half_needs_no_add_back(self):
        r = wage_test({"Basic": D("10000"), "HRA": D("10000")}, MAP)
        assert r.add_back == 0

    def test_special_allowance_counts_as_wages_in_full(self):
        r = wage_test({"Basic": D("8000"), "Special_Allowance": D("12000"), "HRA": D("4000")}, MAP)
        assert r.code_wages == D("20000.00")
        assert r.old_basic_wages == D("8000.00")

    def test_terminal_and_ignored_items_stay_out_of_the_test(self):
        r = wage_test(
            {"Basic": D("10000"), "HRA": D("10000"), "Gratuity_Paid": D("500000"), "Reimbursement": D("9999")},
            MAP,
        )
        assert r.total_remuneration == D("20000.00") and r.add_back == 0

    def test_overtime_and_commission_can_trigger_add_back(self):
        r = wage_test({"Basic": D("12000"), "HRA": D("6000"), "Overtime": D("5000"), "Commission": D("7000")}, MAP)
        # pool 18,000 vs half of 30,000 = 15,000 -> add back 3,000
        assert r.add_back == D("3000.00") and r.code_wages == D("15000.00")
        assert r.pool_share == D("60.00")

    def test_employer_pf_option_adds_to_both_sides(self):
        r = wage_test({"Basic": D("10000"), "HRA": D("10000")}, MAP, employer_pf_contribution=D("1200"))
        assert r.total_remuneration == D("21200.00") and r.add_back == D("600.00")

    def test_unmapped_component_is_an_error(self):
        with pytest.raises(KeyError):
            wage_test({"Mystery": D("1")}, MAP)

    def test_negative_component_is_an_error(self):
        with pytest.raises(ValueError):
            wage_test({"Basic": D("-5")}, MAP)

    def test_bad_category_is_an_error(self):
        with pytest.raises(ValueError):
            wage_test({"Basic": D("5")}, {"Basic": "SOMETHING"})

    def test_zero_pay_has_zero_share(self):
        assert wage_test({"Basic": D("0")}, MAP).pool_share == 0


class TestGratuity:
    @pytest.mark.parametrize(
        "doj,valuation,counted",
        [
            (date(2020, 1, 1), date(2025, 1, 1), 5),
            (date(2020, 1, 1), date(2024, 7, 1), 4),    # 4 years 6 months exactly -> 4
            (date(2020, 1, 1), date(2024, 7, 2), 5),    # 4 years 6 months 1 day -> 5
            (date(2020, 1, 1), date(2024, 8, 15), 5),   # 4 years 7 months -> 5
        ],
    )
    def test_part_year_over_six_months_counts(self, doj, valuation, counted):
        assert g.service_on(doj, valuation).counted_years == counted

    def test_formula_15_by_26(self):
        amount, capped = g.gratuity_amount(D("26000"), 10)
        assert amount == D("150000.00") and not capped

    def test_ceiling_20_lakh(self):
        amount, capped = g.gratuity_amount(D("200000"), 30)
        assert amount == rules.GRATUITY_CEILING and capped

    def test_permanent_needs_five_completed_years(self):
        impact = g.gratuity_impact(D("10000"), D("15000"), date(2022, 4, 1), date(2026, 12, 31))
        assert impact.service.counted_years == 5 and not impact.vested
        # (15,000 - 10,000) x 15 / 26 x 5 years
        assert impact.increase == D("14423.08")

    def test_fixed_term_vests_after_one_year_and_rounds_up(self):
        impact = g.gratuity_impact(D("20000"), D("25000"), date(2025, 5, 1), date(2026, 12, 31), g.FIXED_TERM)
        assert impact.service.years == 1 and impact.service.counted_years == 2 and impact.vested

    def test_joining_after_valuation_is_an_error(self):
        with pytest.raises(ValueError):
            g.service_on(date(2027, 1, 1), date(2026, 12, 31))

    def test_bad_employment_type_is_an_error(self):
        with pytest.raises(ValueError):
            g.gratuity_impact(D("1"), D("1"), date(2020, 1, 1), date(2026, 1, 1), "Casual")


def test_ceiling_lookup_and_gap():
    assert rules.ceiling_on(date(2026, 9, 16)) == D("15000")
    assert rules.ceiling_on(date(2026, 9, 17)) == D("25000")
    with pytest.raises(ValueError):
        rules.ceiling_on(date(2000, 1, 1))
