from datetime import date

from conftest import ABC_GSTIN, make_gstin
from utils.date_utils import ay_label, find_dates, fy_label, fy_month_number, month_label, parse_period_month, quarter
from utils.security_utils import excel_safe, sanitize_component, is_within, redact
from utils.validation_utils import canonical_name, find_gstins, find_pans, gstin_checksum_ok, mask_account


def test_financial_year_rules():
    d = date(2026, 12, 5)
    fy = d.year if d.month >= 4 else d.year - 1
    assert fy_label(fy) == "2026-27"
    assert fy_label(2025) == "2025-26"
    assert fy_label(2026, "FY YYYY-YY") == "FY 2026-27"
    assert fy_label(2026, "YYYY-YYYY") == "2026-2027"
    assert ay_label(2026) == "AY 2027-28"
    assert fy_month_number(12) == 9 and fy_month_number(4) == 1 and fy_month_number(3) == 12
    assert quarter(12) == "Q3"
    assert month_label(12) == "December"
    assert month_label(12, "short") == "Dec"
    assert month_label(12, "num_full") == "12 - December"
    assert month_label(12, "fy_num_full") == "09 - December"


def test_date_parsing_day_first():
    hits = find_dates("Invoice Date: 05/12/2026 and 2026-11-30 and 7th Jan 2027 and March 3, 2027")
    vals = [h.value for h in hits]
    assert vals == [date(2026, 12, 5), date(2026, 11, 30), date(2027, 1, 7), date(2027, 3, 3)]
    assert find_dates("31/02/2026") == []
    assert parse_period_month("Tax period: December 2026") == date(2026, 12, 1)
    assert parse_period_month("12/2026") == date(2026, 12, 1)


def test_gstin_and_pan():
    assert gstin_checksum_ok(ABC_GSTIN)
    bad = ABC_GSTIN[:-1] + ("0" if ABC_GSTIN[-1] != "0" else "1")
    assert not gstin_checksum_ok(bad)
    g = make_gstin("27", "AAAPL1234C")
    text = f"GSTIN {g} PAN AAAPL1234C"
    assert [x for x, _ in find_gstins(text)] == [g]
    assert [x for x, _ in find_pans(text)] == ["AAAPL1234C"]  # PAN inside GSTIN is not double counted


def test_names():
    assert canonical_name("M/s. ABC Pvt. Ltd.") == canonical_name("ABC Private Limited")
    assert canonical_name("Shree Enterprises") == canonical_name("SHREE ENTERPRISE")


def test_security_helpers(tmp_path):
    assert sanitize_component('a<b>:c"d/e\\f|g?h*') == "a_b_c_d_e_f_g_h_"
    assert sanitize_component("CON") == "_CON"
    assert sanitize_component("  name.  ") == "name"
    assert excel_safe("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert excel_safe("+91") == "'+91"
    assert excel_safe("ABC") == "ABC"
    assert is_within(tmp_path / "a" / "b", tmp_path)
    assert not is_within(tmp_path / ".." / "x", tmp_path)
    assert mask_account("50100123454589") == "XXXXXXXXXX4589"
    assert "<GSTIN>" in redact(f"x {ABC_GSTIN} y")
