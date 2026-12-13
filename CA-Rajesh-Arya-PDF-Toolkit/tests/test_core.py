"""Merge, split, compress, PDF to Excel and helper functions."""
import os

import pymupdf
import pytest
from openpyxl import load_workbook

import pdf_engine as E


def test_page_spec():
    assert E.parse_page_spec("1-3, 5, 8-end", 10) == [[0, 1, 2], [4], [7, 8, 9]]
    assert E.parse_page_spec("3-1", 5) == [[2, 1, 0]]
    assert E.parse_page_spec("2-", 4) == [[1, 2, 3]]
    for bad in ("0", "11", "a-b", ""):
        with pytest.raises(E.PDFToolError):
            E.parse_page_spec(bad, 10)


@pytest.mark.parametrize("text,value", [
    ("12,50,000.00", 1250000.0), ("(1,500.00)", -1500.0), ("1,234,567", 1234567), ("-500", -500),
    ("500-", -500), ("₹ 1,000.50", 1000.5), ("Rs. 2,000", 2000), ("0.75", 0.75),
    # must stay text: account / phone numbers, leading zeros, Dr/Cr, dates, ambiguous commas
    ("50100234567890", None), ("9876543210", None), ("000123", None), ("1,234.00 Dr", None),
    ("01/04/2024", None), ("12,34", None), ("ABC", None), ("", None)])
def test_amount_conversion(text, value):
    assert E.to_number(text) == value


def test_merge_pdfs_images_and_locked_file(samples, out):
    r = E.merge_pdfs([samples / "statement.pdf", samples / "receipt.jpg", samples / "locked.pdf"],
                     out / "merged.pdf", passwords={str(samples / "locked.pdf"): "1234"})
    doc = pymupdf.open(r["output"])
    assert doc.page_count == 5
    assert [e[1] for e in doc.get_toc() if e[0] == 1] == ["statement", "receipt", "locked"]
    with pytest.raises(E.PasswordRequired):
        E.merge_pdfs([samples / "locked.pdf"], out / "x.pdf")


def test_never_overwrites_the_original(samples):
    with pytest.raises(E.PDFToolError):
        E.merge_pdfs([samples / "rotated.pdf"], samples / "rotated.pdf")


@pytest.mark.parametrize("mode,value,expected_files", [
    ("each", None, 4), ("ranges", "1, 2-end", 2), ("every_n", 3, 2), ("extract", "3, 1", 1)])
def test_split_modes(samples, out, mode, value, expected_files):
    r = E.split_pdf(samples / "heavy_scan.pdf", out / mode, mode, value)
    assert len(r["outputs"]) == expected_files


def test_split_by_size_respects_limit(samples, out):
    size = os.path.getsize(samples / "heavy_scan.pdf") / 1e6
    limit = round(size / 2.5, 2)
    r = E.split_pdf(samples / "heavy_scan.pdf", out / "size", "size", limit)
    assert len(r["outputs"]) >= 2
    assert all(os.path.getsize(p) / 1e6 <= limit for p in r["outputs"])
    assert sum(pymupdf.open(p).page_count for p in r["outputs"]) == 4


def test_split_by_bookmarks(samples, out):
    r = E.split_pdf(samples / "six_pages.pdf", out / "bm", "bookmarks")
    assert [os.path.basename(p) for p in r["outputs"]] == [
        "01 Annexure A - Bank statements.pdf", "02 Annexure B - Ledger.pdf", "03 Annexure C - Notes.pdf"]


def test_compress_reduces_scans(samples, out):
    r = E.compress_pdf(samples / "heavy_scan.pdf", out / "small.pdf", level="strong")
    assert r["new_size"] < r["original_size"] * 0.7


def test_compress_never_returns_a_bigger_file(samples, out):
    r = E.compress_pdf(samples / "rotated.pdf", out / "same.pdf", level="light")
    assert r["new_size"] <= r["original_size"]


def test_excel_ruled_and_borderless_tables(samples, out):
    r = E.pdf_to_excel(samples / "statement.pdf", out / "t.xlsx", pages="2-3")
    wb = load_workbook(r["output"])
    statement = [list(row) for row in wb["P2 T1"].iter_rows(values_only=True)]
    header = next(row for row in statement if "Withdrawal" in [str(c) for c in row])
    assert header[2:5] == ["Withdrawal", "Deposit", "Balance"]          # headings over the right columns
    assert all(isinstance(row[4], (int, float)) for row in statement if row[0] and "/06/2024" in str(row[0]))
    tb = [list(row) for row in wb["P3 T1"].iter_rows(values_only=True)]
    assert tb[1][1] == "Sundry Debtors - Domestic customers (net of provision)"   # multi-line cell joined
    assert tb[4][4] == -12500                                                    # (12,500.00) -> negative


def test_excel_flags_scanned_pages_without_ocr(samples, out):
    r = E.pdf_to_excel(samples / "scanned.pdf", out / "scan.xlsx")
    assert any("scanned image" in n for n in r["notes"])
