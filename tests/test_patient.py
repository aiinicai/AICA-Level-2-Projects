from __future__ import annotations

import pytest

from core.models import Patient, Report, ReportDates
from core.patient import (compare_patients, extract_patient, name_similarity, normalise_name, parse_age, parse_sex,
                          plan_grouping)
from tests.helpers import make_lines


def pat(rows):
    lines, sizes = make_lines(rows)
    return extract_patient(lines, sizes)


@pytest.mark.parametrize("rows,expected", [
    ([["Patient Name : Mr. RAHUL SHARMA"], ["Age / Sex : 45 Years / Male"]], "Rahul Sharma"),
    ([["Name : Priya Nair", "Age/Sex : 38 Y / F"]], "Priya Nair"),
    ([["Name of Patient : Ms. Fatima Khan"]], "Fatima Khan"),
    ([["Patient", "SHARMA RAHUL K"]], "Sharma Rahul K"),
    ([["Name", "Master Aarav Gupta", "Lab No.", "MR-123"]], "Aarav Gupta"),
    ([["Some banner"], ["Mrs. Sunita Rao   Age : 51 Y"]], "Sunita Rao"),
])
def test_name_labels_and_prefixes(rows, expected):
    assert pat(rows).name == expected


@pytest.mark.parametrize("rows", [
    [["Ref. by : Dr. Anil Mehta"]],
    [["Referred By : Dr. Kavita Rao"]],
    [["Consultant : Dr. S. Iyer"]],
    [["Collected At : Andheri Collection Centre"]],
    [["Hospital Name : City Care Hospital"]],
    [["Test Name", "Result", "Unit", "Reference Range"]],
    [["Lab Name : Arogya Path Labs"]],
    [["Doctor Name : Dr. P. Mehta"]],
])
def test_doctor_hospital_lab_names_rejected(rows):
    assert pat(rows).name == ""


def test_doctor_not_chosen_over_patient():
    p = pat([["Ref. by : Dr. Anil Mehta", "Patient Name : Mr. RAHUL SHARMA"]])
    assert p.name == "Rahul Sharma"


def test_normalise_variants():
    assert normalise_name("Mr. RAHUL SHARMA")[0] == "Rahul Sharma"
    assert normalise_name("Rahul Sharma")[0] == "Rahul Sharma"
    name, uncertain = normalise_name("SHARMA RAHUL K")
    assert name == "Sharma Rahul K" and uncertain
    assert normalise_name("  mrs.   priya    NAIR ")[0] == "Priya Nair"
    assert normalise_name("R. K. Sharma")[0] == "R. K. Sharma"


def test_age_and_sex():
    assert parse_age("45 Years / Male")[0] == 45
    assert parse_age("45Y")[0] == 45
    assert parse_age("8 Months")[0] == pytest.approx(8 / 12)
    assert parse_age("3 Y 6 M")[0] == pytest.approx(3.5)
    assert parse_sex("45 Y / Female") == "F"
    assert parse_sex("45Y/M") == "M"


def test_other_fields():
    p = pat([["Patient Name : Mr. RAHUL SHARMA"], ["Age / Sex : 45 Years / Male"], ["Patient ID : AP2401123"]])
    assert p.age_years == 45 and p.sex == "M" and p.patient_id == "AP2401123"


def test_lab_name_from_header():
    lines, sizes = make_lines([["AROGYA PATH LABS"], ["Patient Name : Mr. Test Person"]])
    assert "AROGYA" in extract_patient(lines, sizes).lab


@pytest.mark.parametrize("a,b,minimum", [
    ("Rahul Sharma", "Sharma Rahul K", 90),
    ("Rahul Sharma", "SHARMA RAHUL", 90),
    ("Rahul K Sharma", "Rahul Sharma", 90),
    ("R. Sharma", "Rahul Sharma", 90),
])
def test_name_similarity_same(a, b, minimum):
    assert name_similarity(a, b) >= minimum


def test_name_similarity_different():
    assert name_similarity("Rahul Sharma", "Amit Verma") < 75
    assert name_similarity("Rahul Sharma", "Rahul Verma") < 90


def _rep(name, age=None, sex="", date="2024-01-01", pid=""):
    r = Report(source_file=name + ".pdf")
    r.patient = Patient(name=name, age_years=age, sex=sex, patient_id=pid)
    r.dates = ReportDates(used=date, used_source="collection")
    return r


def test_same_patient_threshold():
    r = compare_patients(_rep("Rahul Sharma", 45, "M"), _rep("Sharma Rahul K", 45, "M", "2024-06-01"))
    assert r.decision == "same"


def test_age_or_sex_inconsistent_asks():
    assert compare_patients(_rep("Rahul Sharma", 45, "M"), _rep("Rahul Sharma", 45, "F")).decision == "ask"
    assert compare_patients(_rep("Rahul Sharma", 45, "M", "2024-01-01"), _rep("Rahul Sharma", 20, "M", "2024-02-01")).decision == "ask"
    assert compare_patients(_rep("Rahul Sharma", 45, "M", pid="A1"), _rep("Rahul Sharma", 45, "M", pid="B2")).decision == "ask"


def test_age_grows_with_dates():
    a, b = _rep("Rahul Sharma", 45, "M", "2022-01-01"), _rep("Rahul Sharma", 47, "M", "2024-01-01")
    assert compare_patients(a, b).decision == "same"


def test_between_75_and_90_asks_and_below_75_different():
    mid = compare_patients(_rep("Rahul Sharma"), _rep("Rahul Sharna Verma"))
    assert mid.decision in ("ask", "different")
    assert compare_patients(_rep("Rahul Sharma"), _rep("Amit Verma")).decision == "different"
    assert compare_patients(_rep("Rahul Sharma"), _rep("")).decision == "ask"


def test_grouping_never_merges_silently():
    reps = [_rep("Rahul Sharma", 45, "M"), _rep("Amit Verma", 51, "M"), _rep("Sharma Rahul K", 45, "M", "2024-03-01")]
    plan = plan_grouping(reps)
    assert plan.needs_user
    groups = sorted(sorted(g.members) for g in plan.groups)
    assert groups == [[0, 2], [1]]
    assert any({q["a"], q["b"]} == {0, 1} for q in plan.questions)
