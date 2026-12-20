import csv
import io
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

from core import clean, emails, export, loader, reconcile, screener

ROOT = Path(__file__).resolve().parent.parent


def sample(name, source):
    return loader.load((ROOT / "sample_data" / name).read_bytes(), name, source)


@pytest.fixture(scope="module")
def data():
    books, books_issues = sample("purchase_register.xlsx", "Books")
    gstr, gstr_issues = sample("gstr2b.xlsx", "GSTR-2B")
    return books, gstr, books_issues + gstr_issues


@pytest.fixture(scope="module")
def results(data):
    return reconcile.reconcile(data[0], data[1], 1.0)


def test_invoice_key():
    assert {clean.invoice_key(v) for v in ("INV/001", "inv-1", "INV 0001")} == {"INV1"}
    assert clean.invoice_key("1/23") != clean.invoice_key("12/3")


def test_dates_and_amounts():
    for value in ("05-10-2026", "05/10/2026", "2026-10-05", "05-Oct-2026", 46300):
        assert clean.parse_date(value) == date(2026, 10, 5)
    assert clean.parse_date("soon") is None
    assert clean.parse_amount("₹ 1,23,456.50") == 123456.5
    assert clean.parse_amount("(200)") == -200
    assert clean.parse_amount("abc") is None
    assert clean.parse_amount("inf") is None


def test_sample_data_is_clean(data):
    assert data[2] == []


def test_every_case_lands_in_expected_bucket(results):
    with open(ROOT / "tests" / "expected_results.csv", encoding="utf-8") as handle:
        expected = Counter((r["gstin"], r["invoice_no"], r["bucket"]) for r in csv.DictReader(handle))
    actual = Counter((r["gstin"], r["books_invoice_no"] or r["b2b_invoice_no"], r["bucket"])
                     for r in results.to_dict("records"))
    assert actual == expected


def test_totals_tie_back(data, results):
    books, gstr, _ = data
    summary = reconcile.summarise(results)
    for column, frame in (("Books", books), ("GSTR-2B", gstr)):
        assert summary[f"{column} taxable"].sum() == pytest.approx(frame["taxable"].sum(), abs=0.01)
    used = [i for ids in results["books_row_ids"] for i in ids]
    assert sorted(used) == sorted(books["row_id"])


def test_csv_round_trip_matches_excel(data, results):
    books = data[0]
    table = loader.read_file((ROOT / "sample_data" / "purchase_register.xlsx").read_bytes(), "p.xlsx")
    as_csv = table.drop(columns="_source_row").to_csv(index=False).encode("utf-8")
    again, issues = loader.load(as_csv, "p.csv", "Books")
    assert not issues and len(again) == len(books)


def test_unreadable_date_does_not_crash(data):
    books, gstr, _ = data
    broken = books.copy()
    broken.loc[0, "invoice_date"] = None
    assert len(reconcile.reconcile(broken, gstr, 1.0))


def test_rules_flag_blocked_items():
    def status(text):
        return screener.screen_with_rules(text)["status"]

    assert status("Outdoor catering for annual day") == "blocked"
    assert status("Corporate club membership fee") == "blocked"
    assert status("Motor vehicle repair of company sedan") == "needs_review"
    assert status("Employee health insurance premium") == "needs_review"
    assert status("MS steel rods") == "eligible"


def test_screen_uses_llm_and_falls_back():
    def good(prompt, schema):
        return json.dumps({"items": [{"line_id": 0, "status": "blocked", "clause": "17(5)(g)",
                                      "reason": "Personal", "confidence": "high"}]})

    verdicts, warning = screener.screen(["Widget"], good)
    assert verdicts["Widget"]["source"] == "Gemini" and not warning

    def broken(prompt, schema):
        raise RuntimeError("quota")

    verdicts, warning = screener.screen(["Staff lunch catering"], broken)
    assert verdicts["Staff lunch catering"]["status"] == "blocked" and warning


def test_emails_only_cover_vendor_actions(results):
    drafts = emails.build_emails(results)
    wanted = results[((results["bucket"] == reconcile.MISSING_2B) |
                      (results["bucket"] == reconcile.MISMATCH)) & ~results["needs_review"]]
    assert sum(len(d["lines"]) for d in drafts) == len(wanted)


def test_llm_text_with_invented_figures_is_rejected(results):
    draft = emails.build_emails(results)[0]
    bad = emails.polish_email(draft, lambda p, s: json.dumps({"intro": "Pay 500 now.", "closing": "Ok."}))
    assert bad["intro"] == emails.DEFAULT_INTRO
    good = emails.polish_email(draft, lambda p, s: json.dumps(
        {"intro": "Please see below.", "closing": "Kindly file your GSTR-1."}))
    assert good["closing"] == "Kindly file your GSTR-1."


def test_workbook(data, results):
    books, _, _ = data
    hostile = results.copy()
    hostile.loc[0, "vendor_name"] = "=1+1"
    content = export.build_workbook(hostile, reconcile.summarise(hostile), pd.DataFrame(), [], 1.0, "memo")
    book = load_workbook(io.BytesIO(content))
    assert book.sheetnames == ["Summary", "Exact Match", "Mismatch", "Missing in 2B", "Missing in Books",
                               "17(5) Screening", "Audit Notes", "Data Issues"]
    cells = [c for sheet in book for row in sheet.iter_rows() for c in row if c.value == "=1+1"]
    assert cells and all(c.data_type == "s" for c in cells)


def test_indian_number_format():
    assert emails.inr(1234567.5) == "12,34,567.50"
    assert emails.inr(-999) == "-999.00"
