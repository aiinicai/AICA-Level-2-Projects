"""Real-world salary registers: other heading names, title rows, several sheets, totals."""
import io

import pandas as pd
import pytest

from pfwage.exports import excel_bytes, template_bytes
from pfwage.loader import RegisterError, load_register

HEADINGS = ["Sr No", "Employee Code", "Name", "DOJ", "Employment Type", "PF Applicable",
            "EPS Applicable", "Basic Salary", "House Rent Allowance", "Special Allowance", "Gross", "PF", "Net Pay"]
ROW = [1, "A101", "Test Person", "01-04-2020", "Permanent", "Y", "Y", 12000, 4800, 3000, 19800, 1440, 18360]


def xlsx(sheets: dict[str, list[list]]) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, rows in sheets.items():
            pd.DataFrame(rows).to_excel(writer, sheet_name=name, index=False, header=False)
    return buffer.getvalue()


def test_title_rows_and_common_headings_are_understood():
    data = xlsx({"Sheet1": [["ABC Pvt Ltd - Salary Register"], ["October 2026"], HEADINGS, ROW]})
    reg = load_register("register.xlsx", data)
    assert reg.ok, reg.errors
    rec = reg.records[0]
    assert rec.emp_id == "A101" and rec.pf_member and rec.eps_member
    assert set(rec.components) == {"Basic", "HRA", "Special_Allowance"}
    notes = " ".join(reg.warnings)
    assert "row 3" in notes and "Gross" in notes and "Net Pay" in notes and "House Rent Allowance -> HRA" in notes


def test_gross_net_and_pf_deduction_are_not_counted_as_pay():
    data = xlsx({"Sheet1": [HEADINGS, ROW]})
    rec = load_register("r.xlsx", data).records[0]
    assert sum(rec.components.values()) == 19800


def test_register_on_a_later_sheet_is_found():
    data = xlsx({"Summary": [["Payroll summary"], ["Total", 19800]], "Salary": [HEADINGS, ROW]})
    reg = load_register("r.xlsx", data)
    assert reg.ok and "Read sheet 'Salary'" in reg.warnings[0]


def test_row_numbers_match_excel_when_headings_are_lower_down():
    bad = ROW.copy()
    bad[5] = "maybe"
    data = xlsx({"Sheet1": [["Title"], ["Month"], HEADINGS, bad]})
    reg = load_register("r.xlsx", data)
    assert not reg.ok and reg.errors[0].startswith("Row 4:")


def test_totals_row_is_skipped():
    data = xlsx({"Sheet1": [HEADINGS, ROW, ["", "", "Total", "", "", "", "", 12000, 4800, 3000, 19800, 1440, 18360]]})
    reg = load_register("r.xlsx", data)
    assert reg.ok and len(reg.records) == 1 and any("totals row skipped" in w for w in reg.warnings)


def test_missing_type_and_eps_columns_get_safe_defaults_with_warnings():
    cols = ["Emp_ID", "Employee_Name", "Date_of_Joining", "PF_Member", "Basic"]
    data = xlsx({"Sheet1": [cols, ["E1", "A Person", "01-04-2020", "Y", 10000]]})
    reg = load_register("r.xlsx", data)
    assert reg.ok
    assert reg.records[0].employment_type == "Permanent" and reg.records[0].eps_member
    assert any("Permanent" in w for w in reg.warnings) and any("EPS" in w for w in reg.warnings)


def test_csv_with_a_title_line():
    text = "Salary register Oct 2026\n" + ",".join(HEADINGS) + "\n" + ",".join(map(str, ROW)) + "\n"
    reg = load_register("r.csv", text.encode())
    assert reg.ok and reg.records[0].emp_id == "A101"


def test_app_working_paper_is_refused_with_a_clear_message(oct_analysis):
    with pytest.raises(RegisterError, match="working paper made by this app"):
        load_register("PF_Wage_Check_Oct_2026.xlsx", excel_bytes(oct_analysis))


def test_file_without_headings_explains_what_it_found():
    data = xlsx({"Sheet1": [["Item", "Value"], ["Employees", 20]]})
    with pytest.raises(RegisterError, match="Could not find") as exc:
        load_register("r.xlsx", data)
    assert "Item, Value" in str(exc.value) and "template" in str(exc.value)


def test_missing_column_message_lists_columns_found():
    cols = ["Emp_ID", "Employee_Name", "Date_of_Joining", "Basic"]
    reg = load_register("r.xlsx", xlsx({"Sheet1": [cols, ["E1", "A", "01-04-2020", 10]]}))
    assert "PF_Member" in reg.errors[0] and "Columns found: Emp_ID" in reg.errors[0]


def test_duplicate_heading_names_are_kept_apart():
    cols = ["Emp_ID", "Employee_Name", "Date_of_Joining", "PF_Member", "Basic", "Basic"]
    reg = load_register("r.xlsx", xlsx({"Sheet1": [cols, ["E1", "A", "01-04-2020", "Y", 10, 5]]}))
    assert set(reg.records[0].components) == {"Basic", "Basic_2"}


def test_blank_template_loads_cleanly():
    reg = load_register("Salary_Register_Template.xlsx", template_bytes())
    assert reg.ok and len(reg.records) == 1 and not [w for w in reg.warnings if "Left out" in w]
