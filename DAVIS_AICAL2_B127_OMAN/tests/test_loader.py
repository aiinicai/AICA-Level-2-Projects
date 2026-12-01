import datetime as dt
import io

import pytest
from openpyxl import Workbook

from jet.loader import LoadError, load_ledger, parse_amount, parse_date, reconcile

HEAD = "Voucher No,Posting Date,GL Code,Debit,Credit\n"


def load(text, **kw):
    return load_ledger(text.encode(), "x.csv", **kw)


@pytest.mark.parametrize("value,expected", [
    ("1,234.50", 123450), ("12,34,567.89", 123456789), ("(500)", -50000), ("-0.01", -1),
    ("100-", -10000), ("", 0), ("-", 0), (0.1 + 0.2, 30), (1000, 100000), ("999999999.99", 99999999999),
])
def test_amounts(value, expected):
    assert parse_amount(value, 2) == expected


@pytest.mark.parametrize("value", ["1234,56", "1.234,56", "12abc", "1,2,3", "nan", "inf", "1.005", "1e5",
                                   float("inf"), True, "9" * 30])
def test_bad_amounts_are_rejected_not_guessed(value):
    with pytest.raises((ValueError, OverflowError)):
        parse_amount(value, 2)


def test_three_decimal_currency():
    assert parse_amount("1.005", 3) == 1005


def test_dates():
    assert parse_date("05/04/2025", "DMY")[0] == dt.datetime(2025, 4, 5)
    assert parse_date("05/04/2025", "MDY")[0] == dt.datetime(2025, 5, 4)
    assert parse_date("5-Apr-25", "DMY")[0] == dt.datetime(2025, 4, 5)
    assert parse_date("2025-04-05 11:30 PM", "DMY") == (dt.datetime(2025, 4, 5, 23, 30), True)
    for bad in ("31/02/2025", "45000", "2025-13-01", "yesterday", 45000):
        with pytest.raises(ValueError):
            parse_date(bad, "DMY")


def test_ambiguous_dates_stop_the_run():
    with pytest.raises(LoadError, match="day-first or month-first"):
        load(HEAD + "1,05/04/2025,10,5,0\n1,05/04/2025,20,0,5\n")


def test_date_order_detected_from_data():
    led = load(HEAD + "1,05/04/2025,10,5,0\n2,25/04/2025,20,0,5\n")
    assert led.lines["posting_date"].iloc[0].month == 4


def test_mixed_date_orders_rejected():
    with pytest.raises(LoadError, match="mixes"):
        load(HEAD + "1,25/04/2025,10,5,0\n2,04/25/2025,20,0,5\n")


def test_bad_rows_stop_by_default_and_exclusion_removes_whole_entry():
    text = HEAD + "1,2025-04-01,10,5,0\n1,2025-04-01,20,0,abc\n2,2025-04-01,10,7,0\n2,2025-04-01,20,0,7\n"
    with pytest.raises(LoadError) as exc:
        load(text)
    assert exc.value.issues["row_no"].tolist() == [3]
    led = load(text, exclude_bad_rows=True)
    assert led.stats["lines_excluded"] == 2 and led.excluded["row_no"].tolist() == [2, 3]
    assert led.stats["total_debit"] == led.stats["total_credit"] == 700


def test_leading_zeros_and_semicolons_and_bom():
    data = "﻿Voucher No;Posting Date;GL Code;Amount\n0001;2025-04-01;001000;5\n0001;2025-04-01;002000;-5\n"
    led = load_ledger(data.encode("utf-8"), "x.csv")
    assert led.lines["entry_id"].iloc[0] == "0001" and led.lines["account_code"].iloc[0] == "001000"


def test_dr_cr_indicator():
    led = load("Voucher No,Posting Date,GL Code,Amount,Dr Cr\n1,2025-04-01,10,5,Dr\n1,2025-04-01,20,5,Cr\n")
    assert led.lines["net"].tolist() == [500, -500]


def test_excel_input():
    wb = Workbook()
    ws = wb.active
    ws.append(["Voucher No", "Posting Date", "GL Code", "Debit", "Credit"])
    ws.append([101.0, dt.datetime(2025, 4, 1), 1000, 10.5, None])
    ws.append([101.0, dt.datetime(2025, 4, 1), 2000, None, 10.5])
    ws.append([None, None, None, None, None])
    buf = io.BytesIO()
    wb.save(buf)
    led = load_ledger(buf.getvalue(), "x.xlsx")
    assert led.lines["entry_id"].tolist() == ["101", "101"]
    assert led.lines["account_code"].tolist() == ["1000", "2000"]
    assert led.stats["total_debit"] == 1050


@pytest.mark.parametrize("name,data", [
    ("x.csv", b""), ("x.csv", HEAD.encode()), ("x.xlsx", b"not a zip"), ("x.pdf", b"abc"),
    ("x.csv", b"a,a\n1,2\n"), ("x.csv", b'Voucher No,Posting Date,GL Code,Debit,Credit\n1,2025-01-01,10,1,000,0\n'),
    ("x.csv", b'Voucher No,Posting Date,GL Code,Debit,Credit\n"1,2025-01-01,10,1,0\n'),
    ("x.csv", b"\x00\x01\x02\x03"), ("x.csv", b"foo,bar\n1,2\n"),
])
def test_broken_files_give_clear_errors(name, data):
    with pytest.raises(LoadError):
        load_ledger(data, name)


def test_reconciliation():
    led = load(HEAD + "1,2025-04-01,10,5,0\n1,2025-04-01,20,0,5\n")
    tb = b"Account Code,Opening Balance,Closing Balance\n10,100,105\n30,0,0\n"
    rec = reconcile(led, tb, "tb.csv").set_index("account_code")["status"].to_dict()
    assert rec == {"10": "Agreed", "20": "Not in trial balance", "30": "Agreed"}
