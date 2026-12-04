from datetime import date

from app.core.datetime_utils import financial_year
from app.services.numbering import next_number, parse_doc_number


def test_fy_boundaries():
    assert financial_year(date(2026, 3, 31)) == "2025-26"
    assert financial_year(date(2026, 4, 1)) == "2026-27"


def test_next_invoice_starts_and_continues():
    n1 = next_number([], prefix="SH", kind="invoice", on_date=date(2026, 4, 1), start_no=1)
    assert n1 == "SH/2026-27/0001"
    n2 = next_number([n1], prefix="SH", kind="invoice", on_date=date(2026, 4, 2), start_no=1)
    assert n2 == "SH/2026-27/0002"


def test_station_invoice_series_independent():
    a1 = next_number([], prefix="SH", kind="invoice", on_date=date(2026, 4, 1), station="A")
    assert a1 == "SH/2026-27/A-0001"
    b1 = next_number([a1], prefix="SH", kind="invoice", on_date=date(2026, 4, 1), station="B")
    assert b1 == "SH/2026-27/B-0001"
    a2 = next_number([a1, b1], prefix="SH", kind="invoice", on_date=date(2026, 4, 1), station="A")
    assert a2 == "SH/2026-27/A-0002"
    parsed = parse_doc_number(a2)
    assert parsed == ("SH", "2026-27", 2, "A")


def test_fy_reset_april_1():
    old = ["SH/2025-26/0099"]
    n = next_number(old, prefix="SH", kind="invoice", on_date=date(2026, 4, 1), start_no=1)
    assert n == "SH/2026-27/0001"


def test_start_no_respected():
    n = next_number([], prefix="SH", kind="invoice", on_date=date(2026, 5, 1), start_no=50)
    assert n == "SH/2026-27/0050"


def test_receipt_and_refund_prefixes():
    rc = next_number([], prefix="RC", kind="receipt", on_date=date(2026, 4, 1))
    rf = next_number([], prefix="RF", kind="refund", on_date=date(2026, 4, 1))
    assert rc == "RC/2026-27/0001"
    assert rf == "RF/2026-27/0001"
