import datetime

import pytest
from django.core.exceptions import ValidationError

from core.dates import fy_label, fy_of, parse_date
from masters import validators as v
from masters.importers import parse_weekly_offs


def test_pan():
    v.validate_pan("AABCD1234E")
    for bad in ("AABCD1234", "1ABCD1234E", "aabcd1234e"):
        with pytest.raises(ValidationError):
            v.validate_pan(bad)


def test_gstin_from_sample_passes_checksum():
    v.validate_gstin("06AABCD1234E1ZC")
    with pytest.raises(ValidationError):
        v.validate_gstin("06AABCD1234E1Z0")      # wrong check digit
    with pytest.raises(ValidationError):
        v.validate_gstin("06AABCD1234E1Z")       # too short


def test_pan_must_match_gstin():
    v.check_pan_matches_gstin("AABCD1234E", "06AABCD1234E1ZC")
    with pytest.raises(ValidationError):
        v.check_pan_matches_gstin("ABCPV5678K", "06AABCD1234E1ZC")


def test_mobile_normalising():
    assert v.normalise_mobile(9812345670) == "9812345670"
    assert v.normalise_mobile("9812345670.0") == "9812345670"
    assert v.normalise_mobile("+91 98123-45670") == "9812345670"
    assert v.normalise_mobile("098123 45670") == "9812345670"
    v.validate_mobile("9812345670")
    with pytest.raises(ValidationError):
        v.validate_mobile("12345")


def test_email_list():
    v.validate_email_list("a@b.com; c.d@example.com")
    with pytest.raises(ValidationError):
        v.validate_email_list("a@b.com, not-an-email")


def test_clean_text_strips_non_breaking_spaces():
    assert v.clean_text("DEMOTECH DATA SOLUTIONS PRIVATE LIMITED\xa0") == "DEMOTECH DATA SOLUTIONS PRIVATE LIMITED"
    assert v.name_key("  Gopal  BV ") == "gopal bv"


@pytest.mark.parametrize("text,expected", [
    ("16-04-2018", datetime.date(2018, 4, 16)),
    ("16/04/2018", datetime.date(2018, 4, 16)),
    ("05-06-2026", datetime.date(2026, 6, 5)),          # day first
    ("1st December, 2026", datetime.date(2026, 12, 1)),
    ("Dec 01, 2026", datetime.date(2026, 12, 1)),
    ("2018-04-09", datetime.date(2018, 4, 9)),
    (43206, datetime.date(2018, 4, 16)),                # Excel serial number
    (datetime.datetime(2018, 4, 9), datetime.date(2018, 4, 9)),
    ("", None), (None, None), ("#NAME?", None),
])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


def test_parse_date_rejects_rubbish():
    with pytest.raises(ValueError):
        parse_date("not a date")


def test_financial_year():
    assert fy_of(datetime.date(2026, 12, 15)) == 2026
    assert fy_of(datetime.date(2027, 3, 31)) == 2026
    assert fy_of(datetime.date(2027, 4, 1)) == 2027
    assert fy_label(2026) == "FY 2026-27"


def test_weekly_offs():
    assert parse_weekly_offs("Saturday, Sunday") == "5,6"
    assert parse_weekly_offs("Sun") == "6"
    assert parse_weekly_offs("SA & SU") == "5,6"
    assert parse_weekly_offs("") == "5,6"
    with pytest.raises(ValidationError):
        parse_weekly_offs("Funday")
