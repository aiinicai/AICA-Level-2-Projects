from datetime import date, datetime

import pytest

from core.normalize import mask_value, normalize_header, qualifier_conflict, slugify
from core.periods import (
    detect_period,
    fy_half,
    fy_label,
    fy_quarter,
    period_from_text,
    period_issues,
    to_datetime_value,
)


@pytest.mark.parametrize("raw,base,quals", [
    ("BASIC(R)", "BASIC", {"R"}),
    ("Basic (R)", "BASIC", {"R"}),
    ("  stat  bonus [r] ", "STAT BONUS", {"R"}),
    ("Emp. Code", "EMP CODE", set()),
    ("GROSSSALARY", "GROSSSALARY", set()),
])
def test_normalize(raw, base, quals):
    n = normalize_header(raw)
    assert n.base == base and set(n.qualifiers) == quals


def test_rate_and_earned_keys_differ():
    assert normalize_header("BASIC(R)").key != normalize_header("BASIC").key
    assert normalize_header("Gross Salary").compact == normalize_header("GROSSSALARY").compact


def test_qualifier_conflict_rules():
    field_basic = normalize_header("BASIC")
    field_basic_r = normalize_header("BASIC(R)")
    assert qualifier_conflict(normalize_header("BASIC(R)"), field_basic, []) is not None
    assert qualifier_conflict(normalize_header("BASIC"), field_basic_r, ["R"]) is not None
    assert qualifier_conflict(normalize_header("HRA(R)"), field_basic, []) is not None
    assert qualifier_conflict(normalize_header("Basic Rate"), field_basic_r, ["R"]) is None
    assert qualifier_conflict(normalize_header("BASIC"), field_basic, []) is None


def test_slug_and_mask():
    assert slugify("Basic (R)") == "BASIC_R"
    assert mask_value("123456789012") == "XXXXXXXX9012"
    assert mask_value(123456789012.0) == "XXXXXXXX9012"
    assert mask_value(None) is None


@pytest.mark.parametrize("text,expected", [
    ("Apr26.xlsx", date(2026, 4, 1)),
    ("May-26.xlsx", date(2026, 5, 1)),
    ("2026_04.xlsx", date(2026, 4, 1)),
    ("Salary_2025_06.csv", date(2025, 6, 1)),
    ("Payroll September 2025", date(2025, 9, 1)),
    ("Jul 2025", date(2025, 7, 1)),
    ("04-2026 register", date(2026, 4, 1)),
    ("2026-Mar", date(2026, 3, 1)),
    ("2_Table_two", None),
    ("Summary", None),
])
def test_period_from_text(text, expected):
    assert period_from_text(text) == expected


def test_to_datetime_value_variants():
    assert to_datetime_value(46143) == datetime(2026, 5, 1)
    assert to_datetime_value(46191.0) == datetime(2026, 6, 18)
    assert to_datetime_value("05-04-2026") == datetime(2026, 4, 5)
    assert to_datetime_value(datetime(2026, 4, 7)) == datetime(2026, 4, 7)
    assert to_datetime_value(None) is None
    assert to_datetime_value(3) is None


def test_detect_period_priority():
    g = detect_period([datetime(2026, 5, 1)] * 3, "Apr26.xlsx", "Sheet1")
    assert g.period == date(2026, 5, 1) and g.source == "column" and g.conflict
    g = detect_period(None, "Apr26.xlsx", "Sheet1")
    assert g.period == date(2026, 4, 1) and g.source == "filename"
    g = detect_period(None, "data.xlsx", "Mar-26")
    assert g.source == "sheet"
    assert detect_period(None, "data.xlsx", "Sheet1").period is None


def test_fy_helpers():
    assert fy_label(date(2026, 4, 1)) == "FY 2026-27"
    assert fy_label(date(2026, 3, 1)) == "FY 2025-26"
    assert fy_quarter(date(2026, 6, 1)) == "Q1"
    assert fy_quarter(date(2027, 1, 1)) == "Q4"
    assert fy_half(date(2026, 10, 1)) == "H2"
    assert fy_label(date(2026, 3, 1), fy_start_month=1) == "FY 2026"


def test_period_issues():
    r = period_issues([date(2025, 4, 1), date(2025, 4, 1), date(2025, 7, 1)])
    assert r["duplicates"] == [date(2025, 4, 1)]
    assert r["missing"] == [date(2025, 5, 1), date(2025, 6, 1)]
