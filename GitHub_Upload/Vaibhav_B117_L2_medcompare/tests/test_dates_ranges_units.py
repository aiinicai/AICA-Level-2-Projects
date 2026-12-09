from __future__ import annotations

import datetime as dt

import pytest

from core import dates, ranges, units
from core.dates import choose_report_date, find_labelled_dates, parse_date, parse_pdf_metadata_date
from core.ranges import deviation, flag_for, parse_range


# ------------------------------------------------------------------ dates
@pytest.mark.parametrize("text,expected", [
    ("12/01/2024", "2024-01-12"),
    ("03/04/2024", "2024-04-03"),                  # day first: 3 April
    ("12-01-24", "2024-01-12"),
    ("12.01.2024", "2024-01-12"),
    ("12 Jan 2024", "2024-01-12"),
    ("12-Jan-2024", "2024-01-12"),
    ("12 January 2024", "2024-01-12"),
    ("Jan 12, 2024", "2024-01-12"),
    ("2024-01-12", "2024-01-12"),
    ("12/01/2024 08:15", "2024-01-12T08:15"),
    ("12/01/2024 08:15 PM", "2024-01-12T20:15"),
    ("12 Jan 2024 7:05 AM", "2024-01-12T07:05"),
    ("12-01-69", "2069-01-12"),
    ("12-01-70", "1970-01-12"),
])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text", ["31/02/2024", "hello", "99-99-9999", ""])
def test_parse_date_invalid(text):
    assert parse_date(text) is None


def test_pdf_metadata_date():
    assert parse_pdf_metadata_date("D:20240115101500+05'30'") == "2024-01-15T10:15"
    assert parse_pdf_metadata_date("garbage") is None


def test_labelled_dates_and_priority():
    lines = ["Sample Collected On : 12/01/2024 08:15   Reported On : 13/01/2024 17:40",
             "Registered On : 12/01/2024 07:55"]
    found = find_labelled_dates(lines)
    assert found == {"collection": "2024-01-12T08:15", "reported": "2024-01-13T17:40", "registered": "2024-01-12T07:55"}
    rd = choose_report_date(found, "2024-02-01T00:00", today=dt.date(2025, 1, 1))
    assert rd.used_source == "collection" and rd.used_date == "2024-01-12"


def test_priority_order_fallbacks():
    today = dt.date(2025, 1, 1)
    assert choose_report_date({"reported": "2024-01-13", "registered": "2024-01-12"}, None, today).used_source == "reported"
    assert choose_report_date({"registered": "2024-01-12"}, "2024-02-01", today).used_source == "registered"
    rd = choose_report_date({}, "2024-02-01T10:00", today)
    assert rd.used_source == "metadata" and any("metadata" in w for w in rd.warnings)
    rd = choose_report_date({}, None, today)
    assert rd.used_source == "missing" and rd.used is None and rd.warnings


def test_date_warnings():
    rd = choose_report_date({"collection": "2030-01-01"}, None, today=dt.date(2025, 1, 1))
    assert any("future" in w for w in rd.warnings)
    rd = choose_report_date({"collection": "2024-01-14T08:00", "reported": "2024-01-13T08:00"}, None, today=dt.date(2025, 1, 1))
    assert any("later than the reporting" in w for w in rd.warnings)


def test_value_on_next_line():
    assert find_labelled_dates(["Sample Collected On :", "12/01/2024 08:15"]) == {"collection": "2024-01-12T08:15"}


# ------------------------------------------------------------------ ranges
def test_simple_ranges():
    r = parse_range("13.0 - 17.0")
    assert (r.low, r.high, r.kind) == (13.0, 17.0, "range")
    r = parse_range("13.0 – 17.0 g/dL")
    assert (r.low, r.high) == (13.0, 17.0)
    r = parse_range("4,000 - 11,000")
    assert (r.low, r.high) == (4000.0, 11000.0)
    assert parse_range("0.4 to 4.0").high == 4.0


def test_one_sided_ranges():
    r = parse_range("< 200")
    assert r.high == 200 and r.low is None and not r.high_inc
    r = parse_range("<= 5.0")
    assert r.high == 5.0 and r.high_inc
    r = parse_range("> 40")
    assert r.low == 40 and not r.low_inc and r.high is None
    for t in ("Up to 5.0", "Upto 5.0", "Less than 5.0", "Not more than 5.0"):
        r = parse_range(t)
        assert r.high == 5.0 and r.low is None, t
    assert parse_range("Greater than 40").low == 40


def test_tiers():
    r = parse_range("Desirable: < 200 Borderline High: 200 - 239 High: >= 240")
    assert r.kind == "tiers" and len(r.tiers) == 3
    assert r.high == 200 and not r.high_inc
    assert r.tiers[1]["low"] == 200 and r.tiers[1]["high"] == 239
    assert r.tiers[2]["low"] == 240
    r = parse_range("Deficient: < 20 Insufficient: 20 - 29 Sufficient: 30 - 100")
    assert (r.low, r.high) == (30, 100)
    r = parse_range("Optimal: < 100 Near Optimal: 100 - 129 Borderline High: 130 - 159 High: 160 - 189")
    assert r.high == 100


def test_sex_specific_ranges_keep_patient_tier():
    text = "Male: 13.0 - 17.0 Female: 12.0 - 15.0"
    m = parse_range(text, sex="M")
    f = parse_range(text, sex="F")
    assert (m.low, m.high) == (13.0, 17.0) and (f.low, f.high) == (12.0, 15.0)
    assert m.text == text and "male" in m.note.lower()
    u = parse_range(text, sex="")
    assert u.ambiguous and u.low is None


def test_age_specific_ranges():
    text = "1 - 12 years: 11.5 - 15.5  > 12 years: 13.0 - 17.0"
    assert parse_range(text, age=8).low == 11.5
    assert parse_range(text, age=30).low == 13.0
    assert parse_range(text, age=None).ambiguous


def test_qualitative_reference():
    r = parse_range("Negative")
    assert r.kind == "qualitative" and r.qual_ref == "Negative"
    assert parse_range("").kind == "none"


def test_flag_for_and_deviation():
    assert flag_for(18.4, "", 13.0, 17.0) == "H"
    assert flag_for(12.0, "", 13.0, 17.0) == "L"
    assert flag_for(13.0, "", 13.0, 17.0) == "N" and flag_for(17.0, "", 13.0, 17.0) == "N"
    assert flag_for(200, "", None, 200, True, False) == "H"        # "< 200" is exclusive
    assert flag_for(40, "", 40, None, False, True) == "L"          # "> 40" is exclusive
    assert flag_for(None, "", 1, 2) == "" and flag_for(5, "", None, None) == ""
    assert flag_for(0.5, "<", 0, 5.0) == ""                        # "<0.5" against 0-5: cannot be sure it is inside
    assert flag_for(0.5, "<", None, 5.0) == "N"
    assert flag_for(10, ">", 0, 5.0) == "H"
    d, pct = deviation(18.7, 13.0, 17.0)
    assert d == "above" and pct == pytest.approx(10.0)
    d, pct = deviation(10.4, 13.0, 17.0)
    assert d == "below" and pct == pytest.approx(20.0)
    assert deviation(15, 13, 17) == ("", None)


# ------------------------------------------------------------------ units
@pytest.mark.parametrize("raw,canon", [
    ("gm/dl", "g/dL"), ("g/dL", "g/dL"), ("GM%", "g/dL"), ("mg/dl", "mg/dL"), ("/cumm", "/cumm"), ("/cu mm", "/cumm"),
    ("10^3/µL", "10^3/µL"), ("x10^3/uL", "10^3/µL"), ("thou/mm3", "10^3/µL"), ("million/cumm", "10^6/µL"), ("mill/cumm", "10^6/µL"),
    ("lakhs/cumm", "lakhs/cumm"), ("IU/L", "U/L"), ("uIU/mL", "µIU/mL"), ("mIU/L", "µIU/mL"), ("µmol/L", "µmol/L"), ("umol/l", "µmol/L"),
    ("mm/1st hr", "mm/hr"), ("Seconds", "sec"),
])
def test_normalise_unit(raw, canon):
    assert units.normalise_unit(raw) == canon


def test_unknown_unit_kept_clean():
    assert units.normalise_unit(" weird/unit ") == "weird/unit"


def _conv(param, cu, fu, x):
    c = units.conversion_for(param, cu, fu)
    return c, c.apply(x)


def test_conversions():
    c, v = _conv("Fasting Glucose", "mg/dL", "mmol/L", 5.1)
    assert c.status == "converted" and v == pytest.approx(91.88, abs=0.05) and "mmol/L" in c.note
    c, v = _conv("Creatinine", "mg/dL", "µmol/L", 88.4)
    assert v == pytest.approx(1.0, abs=0.001)
    c, v = _conv("Haemoglobin", "g/dL", "g/L", 135)
    assert v == pytest.approx(13.5)
    c, v = _conv("Total Leucocyte Count", "10^3/µL", "/cumm", 7500)
    assert v == pytest.approx(7.5)
    c, v = _conv("Platelet Count", "10^3/µL", "lakhs/cumm", 2.5)
    assert v == pytest.approx(250)
    c, v = _conv("Total RBC Count", "10^6/µL", "/cumm", 4_800_000)
    assert v == pytest.approx(4.8)
    c, v = _conv("Total Cholesterol", "mg/dL", "mmol/L", 5.2)
    assert v == pytest.approx(201.1, abs=0.2)
    c, v = _conv("HbA1c", "%", "mmol/mol", 53)
    assert v == pytest.approx(7.0, abs=0.02)
    c, v = _conv("Vitamin D (25-OH)", "ng/mL", "nmol/L", 75)
    assert v == pytest.approx(30.0, abs=0.1)


def test_same_unit_and_incompatible_and_missing():
    assert units.conversion_for("Haemoglobin", "g/dL", "gm/dl").status == "same"
    assert units.conversion_for("Haemoglobin", "g/dL", "mg/L").status == "incompatible"
    assert units.conversion_for("Haemoglobin", "g/dL", "").status == "unknown"
    assert units.conversion_for("Haemoglobin", "g/dL", "g/L").note.startswith("Converted from g/L to g/dL")
