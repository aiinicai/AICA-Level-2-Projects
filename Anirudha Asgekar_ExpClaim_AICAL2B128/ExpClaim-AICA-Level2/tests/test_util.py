import pytest

from expclaim.util import (amount_in_words, gstin_valid, hash_password, inr, mask_account, parse_date, to_paise,
                           verify_password)


@pytest.mark.parametrize("raw,expected", [("1,23,456.78", 12345678), ("₹ 500", 50000), ("500.5 Dr", 50050),
                                          (12.345, 1235), ("Rs. 0.10", 10), ("-45.00", -4500)])
def test_to_paise(raw, expected):
    assert to_paise(raw) == expected


def test_to_paise_rejects_garbage():
    with pytest.raises(ValueError):
        to_paise("abc")


def test_inr_indian_grouping():
    assert inr(12345678) == "₹1,23,456.78"
    assert inr(1234567890) == "₹1,23,45,678.90"
    assert inr(99900, symbol=False) == "999.00"


def test_amount_in_words():
    assert amount_in_words(1168000) == "Rupees Eleven Thousand Six Hundred Eighty Only"
    assert amount_in_words(10000000005) == "Rupees Ten Crore and Five Paise Only"
    assert amount_in_words(150000000) == "Rupees Fifteen Lakh Only"


def test_gstin_checksum():
    assert gstin_valid("27AAPFU0939F1ZV")
    assert not gstin_valid("27AAPFU0939F1ZX")      # wrong check digit
    assert not gstin_valid("27AAPFU0939F1Z")       # short


def test_password_hash_is_salted_and_verifies():
    h1, h2 = hash_password("correct horse", 1000), hash_password("correct horse", 1000)
    assert h1 != h2 and "correct" not in h1
    assert verify_password("correct horse", h1)
    assert not verify_password("wrong", h1)


def test_mask_and_dates():
    assert mask_account("001234565678") == "XXXXXXXX5678"
    assert parse_date("02-Nov-2026") == "2026-11-02"
    assert parse_date("15/11/26") == "2026-11-15"
