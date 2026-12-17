"""Engine tests. Run from the project root:  python -m pytest 05_Test_Evidence/tests -v"""
import copy
from datetime import date
from decimal import Decimal

import pdfplumber
import pytest

from common import (SAMPLES, TAXPAYERS, Case, FxRates, MissingRateError, PriceBook, compute, engine_value,
                    expected_rows, load_case, load_rules, run)
from fa_engine import ai, ingest, reports
from fa_engine.prices import parse_yahoo

RULES = load_rules()


@pytest.fixture(scope="module")
def results():
    return {k: run(k) for k in TAXPAYERS}


@pytest.fixture(scope="module")
def expected():
    return list(expected_rows())


@pytest.mark.parametrize("taxpayer", TAXPAYERS)
def test_matches_expected_to_the_rupee(results, expected, taxpayer):
    checked, wrong = 0, []
    for tp, table, row, column, formula, python in expected:
        if tp != taxpayer:
            continue
        actual = engine_value(results[tp], table, row, column)
        if actual is None:
            continue
        checked += 1
        if actual != python or (formula is not None and actual != formula):
            wrong.append((table, row, column, actual, formula, python))
    assert checked and not wrong, wrong


def mini(txns, table="A1", opened="2020-01-01", currency="AED", status="ROR"):
    profile = {"taxpayer": "T (SAMPLE)", "residential_status": status, "avg_tax_rate": "0.312",
               "accounts": [{"id": "X", "table": table, "institution": "I", "address": "a", "zip": "0",
                             "country": "United Arab Emirates", "country_code": "971", "currency": currency,
                             "account_no": "1", "open_date": opened, "status": "Active"}], "securities": []}
    rows = [{"date": d, "type": t, "account": "X", "amount": a, "currency": currency, "tax_withheld": tax}
            for d, t, a, tax in txns]
    return compute(Case(profile, rows), RULES, FxRates(), PriceBook())


def test_peak_on_a_sunday_uses_last_published_rate(results):
    peak = results["meera_iyer"]["A1"][0]["Peak balance during the period"]
    assert peak["required_date"] == date(2025, 6, 29) and peak["required_date"].weekday() == 6
    assert peak["rate_date"] < peak["required_date"]
    assert (peak["rate"], peak["rate_date"]) == FxRates().rate("AED", date(2025, 6, 29))


def test_sell_to_cover_depletes_oldest_lot_first(results):
    lots = {r["_lot"]: r for r in results["arjun_rao"]["A3"]}
    assert lots["NWSY-01"]["_qty_closing"] == 0
    assert sum(r["_qty_closing"] for r in lots.values()) == 40 + 60 * 4 + 35 + 32 - 19 * 4 - 50
    assert lots["NWSY-07"]["Total gross proceeds from sale or redemption"]["inr"] == 0


def test_specified_lot_option_changes_which_lot_is_sold():
    rules = load_rules()
    rules["choices"]["lot_method"] = "specified_lot_then_fifo"
    case = load_case("arjun_rao")
    vest_sale = next(t for t in case.transactions if t["type"] == "sell" and t["date"] == "2025-02-14")
    vest_sale["lot_ref"] = "NWSY-02"
    lots = {r["_lot"]: r for r in run_case(case, rules)["A3"]}
    assert lots["NWSY-02"]["Total gross proceeds from sale or redemption"]["inr"] > 0


def run_case(case, rules=RULES):
    return compute(case, rules, FxRates(), PriceBook().load_csv(SAMPLES / "prices_2025.csv"))


def test_account_closed_during_year(results):
    fd = results["meera_iyer"]["A1"][1]
    assert fd["Status"] == "Closed"
    assert fd["Closing balance"]["inr"] == 0
    assert fd["Peak balance during the period"]["inr"] > 0
    assert fd["Gross interest paid/credited during the period"]["inr"] > 0


def test_dividend_with_withholding(results):
    r = results["arjun_rao"]
    fsi = r["FSI"][0]
    assert fsi["(c) Tax paid outside India"] > 0
    assert fsi["(e) Tax relief available"] == min(fsi["(c) Tax paid outside India"], fsi["(d) Tax payable in India"])
    assert [l["date"] for l in r["fsi_lines"]] == ["2025-06-13", "2025-09-12", "2026-03-13"]
    assert r["fsi_lines"][0]["rate_date"] <= "2025-05-31"          # Rule 115: end of preceding month


def test_relief_is_capped_at_indian_tax(results):
    fsi = results["kabir_shah"]["FSI"][0]
    assert fsi["(e) Tax relief available"] == fsi["(d) Tax payable in India"] < fsi["(c) Tax paid outside India"]


def test_bank_interest_uses_31_march_rate(results):
    assert {l["rate_date"] for l in results["meera_iyer"]["fsi_lines"]} == {"2026-03-31"}


def test_aed_account(results):
    closing = results["meera_iyer"]["A1"][0]["Closing balance"]
    assert closing["currency"] == "AED" and closing["rate_date"] == date(2025, 12, 31)


def test_under_20_lakh(results):
    bma = results["kabir_shah"]["BMA"]
    assert bma["Status"] == "Relaxation available" and bma["Penalty exposure per assessment year (Rs)"] == 0
    assert bma["Disclosure in Schedule FA"].startswith("Mandatory")


@pytest.mark.parametrize("threshold_offset,status", [(0, "available"), (-1, "NOT available")])
def test_threshold_boundary_does_not_exceed(threshold_offset, status):
    base = mini([("2025-01-01", "opening_balance", "1000", "")])
    rules = load_rules()
    peak = max(base["BMA"]["Highest simultaneous aggregate value (Rs)"],
               base["BMA"]["Conservative test: sum of individual peaks (Rs)"])
    rules["black_money"]["threshold_inr"] = peak + threshold_offset
    profile_case = Case({"taxpayer": "T", "accounts": [{"id": "X", "table": "A1", "institution": "I", "address": "",
                         "zip": "", "country": "UAE", "country_code": "971", "currency": "AED", "account_no": "1",
                         "open_date": "2020-01-01"}]},
                        [{"date": "2025-01-01", "type": "opening_balance", "account": "X", "amount": "1000",
                          "currency": "AED"}])
    result = compute(profile_case, rules, FxRates(), PriceBook())
    assert result["BMA"]["Status"] == f"Relaxation {status}"


def test_missing_rate_date_stops_the_computation():
    with pytest.raises(MissingRateError):
        FxRates().rate("USD", date(2019, 6, 1))
    with pytest.raises(MissingRateError):
        FxRates(max_lookback_days=10).rate("USD", date(2030, 1, 1))


def test_rnor_has_no_penalty_exposure():
    r = mini([("2025-01-01", "opening_balance", "500000", "")], status="RNOR")
    assert r["BMA"]["Penalty exposure per assessment year (Rs)"] == 0 and r["warnings"]


def test_oversold_quantity_is_flagged():
    case = load_case("arjun_rao")
    case.transactions.append({"date": "2025-12-30", "type": "sell", "account": "SUMMIT-01", "security": "NWSY",
                              "quantity": "9999", "price": "100", "amount": "999900", "currency": "USD"})
    assert any("exceeds holdings" in w for w in run_case(case)["warnings"])


def pdf_rows(path):
    rows = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                rows += [r for r in table[1:]]
    return rows


@pytest.mark.parametrize("folder,name", [("arjun_rao", "arjun_rao_summit_statement"),
                                         ("meera_iyer", "meera_iyer_savings_statement"),
                                         ("meera_iyer", "meera_iyer_fd_statement"),
                                         ("kabir_shah", "kabir_shah_harborlane_statement")])
def test_pdf_agrees_with_csv(folder, name):
    """Reads the PDF table directly (not the demo JSON) and compares it with the CSV rows."""
    csv_rows = load_case(folder).transactions
    accounts = {r[2] for r in pdf_rows(SAMPLES / folder / f"{name}.pdf")}
    want = [(r["date"], r["type"], r["quantity"], r["amount"], r["tax_withheld"])
            for r in csv_rows if r["account"] in accounts]
    got = [(r[0], r[1].replace("\n", ""), r[4], r[6], r[8]) for r in pdf_rows(SAMPLES / folder / f"{name}.pdf")]
    assert got == want
    demo, method = ingest.read_statement(f"{name}.pdf", (SAMPLES / folder / f"{name}.pdf").read_bytes())
    assert method.startswith("DEMO MODE") and len(demo) == len(want)


def test_unknown_pdf_without_key_is_refused():
    with pytest.raises(ai.AIError):
        ingest.read_statement("x.pdf", b"%PDF-1.4 other")


def test_ai_reply_parsing_and_number_guard():
    rows = ai.parse_rows('```json\n{"transactions":[{"date":"2025-01-05","type":"interest","amount":"10.50"}]}\n```')
    assert rows[0]["amount"] == "10.50" and rows[0]["quantity"] == ""
    assert ai.check_narrative("Relief is Rs 4,338.", "The relief comes to Rs 4338.")
    with pytest.raises(ai.AIError):
        ai.check_narrative("Relief is Rs 4,338.", "The relief comes to Rs 4,500.")


def test_online_price_parser():
    payload = {"chart": {"result": [{"meta": {"gmtoffset": -18000}, "timestamp": [1767105000, 1767191400],
                                     "indicators": {"quote": [{"close": [273.76, None]}]}}]}}
    assert list(parse_yahoo(payload).values()) == [Decimal("273.76")]


def test_online_rate_refresh_parses_archive(tmp_path, monkeypatch):
    class Reply:
        text = ("DATE,PDF FILE,TT BUY,TT SELL\n2025-12-30 09:00,x,0.00,1\n"
                "2025-12-31 09:00,x,89.40,1\n2025-12-31 15:00,x,89.47,1\n")

        def raise_for_status(self):
            pass

    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply())
    fx = FxRates(cache_dir=tmp_path, override_dir=tmp_path / "none")
    assert fx.refresh("USD", "u{cur}") == (1, "2025-12-31")
    assert fx.rate("USD", date(2025, 12, 31))[0] == Decimal("89.47")


def test_reports_are_produced(results):
    from io import BytesIO
    from openpyxl import load_workbook
    r = results["arjun_rao"]
    wb = load_workbook(BytesIO(reports.excel_report(r, RULES)))
    assert {"A2 Custodial", "A3 Equity & Debt", "Audit trail", "FSI", "TR"} <= set(wb.sheetnames)
    assert len(reports.memo_docx(r, RULES, reports.covering_note(r, RULES))) > 5000
    assert reports.rs(12345678) == "1,23,45,678" and reports.rs(1000000) == "10,00,000"
