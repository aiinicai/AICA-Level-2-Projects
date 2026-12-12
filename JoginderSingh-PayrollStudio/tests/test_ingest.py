from datetime import date

import pytest

from core.ingest import IngestError, build_table, load_workbook_bytes, preview
from tests.conftest import load_table


def test_every_sample_file_loads_all_employee_rows(sample_tables, sample_months):
    for table, (period, rows) in zip(sample_tables, sample_months):
        assert table.row_count == len(rows), table.file_name
        assert table.period_guess.period == period, table.file_name


def test_title_rows_and_total_rows_are_excluded_with_reasons(sample_tables):
    t = sample_tables[1]  # May-25: 3 title rows + Grand Total
    assert t.header_row == 4 and t.title_rows == 3
    assert list(t.excluded["reason"]) == ["total/subtotal row (label)"]
    t = sample_tables[7]  # Nov-25: labelled and unlabelled totals
    reasons = list(t.excluded["reason"])
    assert "total/subtotal row (label)" in reasons
    assert "total row (equals sum of rows above)" in reasons


def test_no_row_dropped_silently(sample_files, profile):
    for path in sample_files:
        wb = load_workbook_bytes(path.name, path.read_bytes())
        sizes = wb.sheet_sizes()
        sheet = max(sizes, key=sizes.get)
        t = build_table(wb, sheet, None, profile.period_synonyms, profile.sensitive_header_patterns)
        body_rows = len(wb.sheets[sheet]) - t.header_row
        assert t.row_count + len(t.excluded) == body_rows, path.name


def test_csv_and_text_dates(sample_tables):
    csv_t = sample_tables[2]
    assert csv_t.sheet == "CSV"
    assert csv_t.column("DOJ").inferred_type == "date"
    assert csv_t.column("BASIC").inferred_type == "number"


def test_period_from_filename_when_no_month_column(sample_tables):
    t = sample_tables[3]  # Jul 2025, no Month column
    assert t.column("Month") is None
    assert t.period_guess.source == "filename" and t.period_guess.period == date(2025, 7, 1)


def test_bank_account_masked_in_samples_and_preview(sample_tables):
    t = sample_tables[0]
    col = t.column("BANKACNO")
    assert col.sensitive
    assert all(s.startswith("X") for s in col.samples)
    pv = preview(t, 5)
    assert all(str(v).startswith("X") for v in pv["BANKACNO"])


def test_header_override(sample_files, profile):
    t = load_table(sample_files[1], profile, header_row=4)
    assert t.header_row == 4
    with pytest.raises(IngestError):
        load_table(sample_files[1], profile, header_row=9999)


def test_unsupported_and_corrupt_files():
    with pytest.raises(IngestError):
        load_workbook_bytes("x.pdf", b"abc")
    with pytest.raises(IngestError):
        load_workbook_bytes("x.xlsx", b"not a zip")


def test_multiple_sheets_listed(sample_files):
    wb = load_workbook_bytes(sample_files[4].name, sample_files[4].read_bytes())
    assert len(wb.sheets) == 2 and "Notes" in wb.sheets
