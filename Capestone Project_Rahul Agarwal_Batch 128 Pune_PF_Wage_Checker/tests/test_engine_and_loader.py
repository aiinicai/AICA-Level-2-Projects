"""End-to-end checks on the synthetic registers, plus register validation."""
from datetime import date
from decimal import Decimal as D

import pandas as pd
import pytest

from conftest import DEFAULT_MAP, by_id
from pfwage import pf
from pfwage.engine import Settings, analyse, results_frame
from pfwage.loader import MAX_FILE_BYTES, RegisterError, load_register, parse_register, read_table


class TestSampleRegisters:
    def test_both_samples_load_cleanly(self, sep_register, oct_register):
        for reg in (sep_register, oct_register):
            assert reg.ok and not reg.warnings and len(reg.records) == 20
            assert "Test_Case" not in reg.component_columns

    @pytest.mark.parametrize(
        "emp_id,flag",
        [
            ("E001", "ADD_BACK_APPLIED"),
            ("E003", pf.FLAG_NEWLY_COVERED),
            ("E004", pf.FLAG_EPS_ENROL),
            ("E006", pf.FLAG_CAPPED),
            ("E007", pf.FLAG_EPS_AGE),
            ("E010", pf.FLAG_COMPLIANCE_GAP),
            ("E011", pf.FLAG_EXCLUDED),
            ("E012", pf.FLAG_NEWLY_COVERED),
            ("E013", pf.FLAG_EXCLUDED),
            ("E014", "ADD_BACK_APPLIED"),
        ],
    )
    def test_planted_cases_are_flagged(self, oct_analysis, emp_id, flag):
        assert flag in by_id(oct_analysis, emp_id).flags

    def test_exactly_fifty_percent_is_not_flagged(self, oct_analysis):
        assert "ADD_BACK_APPLIED" not in by_id(oct_analysis, "E019").flags

    @pytest.mark.parametrize("emp_id,add_back,wages", [("E001", "1000"), ("E014", "3000"), ("E015", "500")]
                             and [("E001", "1000", "10000"), ("E014", "3000", "15000"), ("E015", "500", "11500")])
    def test_add_back_amounts(self, oct_analysis, emp_id, add_back, wages):
        r = by_id(oct_analysis, emp_id)
        assert r.wage.add_back == D(add_back) and r.wage.code_wages == D(wages)

    def test_september_reproduces_epfo_scenarios(self, sep_analysis):
        assert by_id(sep_analysis, "E003").new.total_remittance == D("2333.34")   # scenario A
        assert by_id(sep_analysis, "E005").new.total_remittance == D("4333.34")   # scenario C
        assert by_id(sep_analysis, "E004").new.employer_epf == D("1622.53")       # scenario B

    def test_mid_month_joiner_uses_paid_days(self, sep_register, sep_analysis):
        assert by_id(sep_analysis, "E017").record.paid_days == (0, 11)
        assert by_id(sep_analysis, "E017").new.periods[0].epf_wage == 0

    def test_gratuity_cases(self, oct_analysis):
        assert by_id(oct_analysis, "E016").gratuity.capped
        meera = by_id(oct_analysis, "E008").gratuity
        assert meera.vested and meera.service.counted_years == 2
        arjun = by_id(oct_analysis, "E009").gratuity
        assert arjun.service.counted_years == 5 and not arjun.vested

    def test_summary_reconciles_to_rows(self, oct_analysis):
        s = oct_analysis.summary
        rows = oct_analysis.results
        assert s["employee_share"] == sum((r.new.employee_share for r in rows), D("0"))
        assert s["employer_cost_change"] == s["employer_cost_new"] - s["employer_cost_old"]
        assert s["total_remittance"] == s["employee_share"] + s["employer_epf"] + s["eps"] + s["edli"] + s["admin_payable"]
        assert (s["newly_covered"], s["compliance_gap"], s["excluded"], s["add_back_count"]) == (2, 1, 3, 4)

    def test_results_frame_shows_total_remittance_per_employee(self, sep_analysis):
        frame = results_frame(sep_analysis).set_index("Emp_ID")
        assert frame.loc["E005", "Total_Remittance"] == 4333.34   # Vikram Rao, EPFO scenario C
        assert frame.loc["E003", "Total_Remittance"] == 2333.34   # Anil Mehta, EPFO scenario A
        assert frame.loc["E011", "Total_Remittance"] == 0          # excluded employee

    def test_results_frame_can_hide_names(self, oct_analysis):
        masked = results_frame(oct_analysis, include_names=False)
        assert "Employee_Name" not in masked.columns
        assert masked["Emp_ID"].str.startswith("EMP_").all()


class TestEngineOptions:
    def test_admin_minimum_of_500_applies_to_small_establishment(self, oct_register):
        one = [r for r in oct_register.records if r.emp_id == "E001"]
        a = analyse(one, Settings(date(2026, 10, 1), date(2026, 12, 31), DEFAULT_MAP))
        assert a.summary["admin_payable"] == D("500")

    def test_admin_minimum_is_75_with_no_contributing_members(self, oct_register):
        excluded = [r for r in oct_register.records if r.emp_id == "E011"]
        a = analyse(excluded, Settings(date(2026, 10, 1), date(2026, 12, 31), DEFAULT_MAP))
        assert a.summary["admin_payable"] == D("75")

    def test_employer_pf_option_raises_add_back(self, oct_register):
        rec = [r for r in oct_register.records if r.emp_id == "E019"]
        base = analyse(rec, Settings(date(2026, 10, 1), date(2026, 12, 31), DEFAULT_MAP))
        opt = analyse(rec, Settings(date(2026, 10, 1), date(2026, 12, 31), DEFAULT_MAP, include_employer_pf_in_test=True))
        assert base.results[0].wage.add_back == 0 and opt.results[0].wage.add_back > 0

    def test_unmapped_component_is_reported_not_crashed(self, oct_register):
        partial = {k: v for k, v in DEFAULT_MAP.items() if k != "HRA"}
        a = analyse(oct_register.records[:1], Settings(date(2026, 10, 1), date(2026, 12, 31), partial))
        assert a.errors and "HRA" in a.errors[0]

    def test_unsupported_month_is_reported(self, oct_register):
        a = analyse(oct_register.records[:1], Settings(date(2026, 5, 1), date(2026, 12, 31), DEFAULT_MAP))
        assert a.errors and "not supported" in a.errors[0]


def _csv(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False).encode()


BASE = {
    "Emp_ID": "X1", "Employee_Name": "Test Person", "Date_of_Joining": "01-04-2020",
    "Employment_Type": "Permanent", "PF_Member": "Y", "EPS_Member": "Y", "Basic": "15,000",
}


class TestRegisterValidation:
    def test_good_minimal_register(self):
        reg = load_register("r.csv", _csv(pd.DataFrame([BASE])))
        assert reg.ok and reg.records[0].components == {"Basic": D("15000")}

    @pytest.mark.parametrize("name", ["r.xls", "r.exe", "r.pdf", "r"])
    def test_wrong_extension_is_refused(self, name):
        with pytest.raises(RegisterError, match="Only"):
            read_table(name, b"x")

    def test_oversized_file_is_refused(self):
        with pytest.raises(RegisterError, match="5 MB"):
            read_table("r.csv", b"a" * (MAX_FILE_BYTES + 1))

    def test_empty_file_is_refused(self):
        with pytest.raises(RegisterError):
            read_table("r.csv", b"")

    def test_garbage_xlsx_is_refused_with_safe_message(self):
        with pytest.raises(RegisterError, match="could not be read"):
            read_table("r.xlsx", b"not really excel")

    def test_missing_required_column(self):
        frame = pd.DataFrame([{k: v for k, v in BASE.items() if k != "PF_Member"}])
        assert "PF_Member" in parse_register(frame).errors[0]

    def test_no_rows(self):
        assert parse_register(pd.DataFrame(columns=list(BASE))).errors

    @pytest.mark.parametrize(
        "change,message",
        [
            ({"PF_Member": "maybe"}, "Y or N"),
            ({"Basic": "abc"}, "not a number"),
            ({"Basic": "-100"}, "negative"),
            ({"Date_of_Joining": "31/31/2020"}, "not a date"),
            ({"Date_of_Joining": ""}, "missing"),
            ({"Employment_Type": "Casual"}, "Permanent or Fixed-Term"),
            ({"Emp_ID": ""}, "Emp_ID is missing"),
        ],
    )
    def test_bad_cells_are_reported_with_row_numbers(self, change, message):
        reg = parse_register(pd.DataFrame([{**BASE, **change}]))
        assert not reg.ok and message in " ".join(reg.errors) and "Row 2" in reg.errors[0]

    def test_duplicate_ids(self):
        reg = parse_register(pd.DataFrame([BASE, BASE]))
        assert "duplicate Emp_ID" in reg.errors[0]

    def test_bad_paid_days_and_half_filled_paid_days(self):
        reg = parse_register(pd.DataFrame([{**BASE, "Paid_Days_P1": "2.5", "Paid_Days_P2": ""}]))
        assert any("whole number" in e for e in reg.errors)
        reg2 = parse_register(pd.DataFrame([{**BASE, "Paid_Days_P1": "10", "Paid_Days_P2": ""}]))
        assert reg2.ok and reg2.warnings
        reg3 = parse_register(pd.DataFrame([{**BASE, "Paid_Days_P1": "x", "Paid_Days_P2": "1"}]))
        assert not reg3.ok

    def test_eps_without_pf_warns(self):
        reg = parse_register(pd.DataFrame([{**BASE, "PF_Member": "N"}]))
        assert reg.ok and "EPS_Member is Y" in reg.warnings[0]

    def test_types_dates_and_flags_are_normalised(self):
        reg = parse_register(pd.DataFrame([{**BASE, "Employment_Type": "fixed term", "PF_Member": "yes",
                                             "Date_of_Joining": "2020-04-01", "Date_of_Birth": "15.08.1990"}]))
        rec = reg.records[0]
        assert rec.employment_type == "Fixed-Term" and rec.pf_member
        assert rec.date_of_joining == date(2020, 4, 1) and rec.date_of_birth == date(1990, 8, 15)

    def test_xlsx_with_real_dates(self, tmp_path):
        path = tmp_path / "r.xlsx"
        pd.DataFrame([{**BASE, "Date_of_Joining": pd.Timestamp("2020-04-01")}]).to_excel(path, index=False)
        reg = load_register("r.xlsx", path.read_bytes())
        assert reg.ok and reg.records[0].date_of_joining == date(2020, 4, 1)

    def test_too_many_rows(self):
        frame = pd.DataFrame([BASE] * 10_001)
        with pytest.raises(RegisterError, match="rows"):
            read_table("r.csv", _csv(frame))
