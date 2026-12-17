"""Tests for the second round: property, fund folio, average rate, previous returns, mail guard."""
import copy
import json
from decimal import Decimal

import pytest

from common import SAMPLES, Case, FxRates, PriceBook, compute, load_case, load_rules, run
from fa_engine import ingest, mailer, prior, reports, tax

PRIOR = SAMPLES / "neha_verma" / "previous_ITR_AY2025-26_SAMPLE.json"


def recompute(change):
    case = load_case("neha_verma")
    profile, rows = copy.deepcopy(case.profile), copy.deepcopy(case.transactions)
    change(profile, rows)
    return compute(Case(profile, rows), load_rules(), FxRates(), PriceBook().load_csv(SAMPLES / "prices_2025.csv"))


def test_property_table_c_and_house_property_income():
    r = run("neha_verma")
    rate = FxRates().rate("GBP", load_rules()["periods"]["fsi_end"].__class__(2026, 3, 31))[0]
    hp = r["HP"][0]
    gross, muni = round(Decimal("17400") * rate), round(Decimal("1200") * rate)
    assert (hp["Gross annual value (Rs)"], hp["Municipal tax paid (Rs)"]) == (gross, muni)
    std = int((Decimal(gross - muni) * Decimal("0.3")).quantize(Decimal(1), rounding="ROUND_HALF_UP"))
    assert hp["Income from house property (Rs)"] == gross - muni - std - round(Decimal("4200") * rate)
    assert len(r["C"]) == 1 and r["C"][0]["Schedule where offered"] == "HP"


def test_property_relief_is_capped_at_indian_tax():
    row = next(x for x in run("neha_verma")["FSI"] if x["Head of income"] == "House property")
    assert row["(e) Tax relief available"] == row["(d) Tax payable in India"] < row["(c) Tax paid outside India"]


def test_property_gets_no_20_lakh_relief_even_for_a_small_holder():
    case = load_case("kabir_shah")
    flat = copy.deepcopy(load_case("neha_verma").profile["properties"][0])
    profile = dict(case.profile, foreign_immovable_property=True, properties=[flat])
    r = compute(Case(profile, case.transactions), load_rules(), FxRates(),
                PriceBook().load_csv(SAMPLES / "prices_2025.csv"))
    assert r["BMA"]["Status of assets other than immovable property"] == "Relaxation available"
    assert r["BMA"]["Penalty exposure per assessment year (Rs)"] == 1000000


def test_tick_without_property_details_stops():
    with pytest.raises(ValueError, match="Enter the property details"):
        recompute(lambda p, rows: p.update(properties=[]))


def test_rent_row_without_property_stops():
    with pytest.raises(ValueError, match="not in the property list"):
        recompute(lambda p, rows: p.update(foreign_immovable_property=False))


def test_fund_folio_goes_to_a3_only():
    r = run("neha_verma")
    assert len(r["A1"]) == 2 and not r["A2"] and len(r["A3"]) == 2


@pytest.mark.parametrize("kwargs,payable", [
    (dict(salary_and_other=3000000), 499200),
    (dict(salary_and_other=1200000), 0),
    (dict(salary_and_other=1210000), 10400),                 # marginal relief on rebate
    (dict(salary_and_other=5100000), 1227200),               # marginal relief on surcharge
    (dict(salary_and_other=900000, regime="Old"), 96200),
    (dict(salary_and_other=300000, ltcg112a=1500000), 165750),
])
def test_average_rate_hand_worked(kwargs, payable):
    result = tax.average_rate(**kwargs)
    assert result["tax"] == payable
    assert abs(result["rate"] * result["total_income"] - payable) <= Decimal("0.0001") * result["total_income"]


def test_previous_return_finds_omissions():
    r = run("neha_verma")
    held = [(x["Name of entity"], x["Date of acquiring the interest"]) for x in r["A3"]]
    found = prior.reconcile(load_case("neha_verma").profile, held, [prior.parse_return(PRIOR.read_bytes())])
    assert [(f["Level"], f["Table"]) for f in found] == [("HIGH", "A1"), ("HIGH", "C"), ("CHECK", "A1")]


def test_previous_return_without_schedule_fa():
    data = json.loads(PRIOR.read_text())
    del data["ITR"]["ITR2"]["ScheduleFA"]
    found = prior.reconcile(load_case("neha_verma").profile, [], [prior.parse_return(json.dumps(data))])
    assert found[0]["Item"] == "Schedule FA"


@pytest.mark.parametrize("bad", [b"not json", b"{}", b"\x00\x01"])
def test_unreadable_previous_return_is_refused(bad):
    with pytest.raises(ValueError):
        prior.parse_return(bad)


@pytest.mark.parametrize("url,secret,to", [
    ("http://example.com/hook", "s", "a@b.com"), ("https://n8n.example.com/hook", "", "a@b.com"),
    ("https://n8n.example.com/hook", "s", "a@b.com, c@d.com")])
def test_mail_guard_refuses_before_sending(url, secret, to):
    with pytest.raises(mailer.MailError):
        mailer.send(url, secret, to, "s", "b", b"x", b"y", "stem")


def test_fourth_sample_pdfs_read_in_demo_mode():
    for pdf in sorted((SAMPLES / "neha_verma").glob("*.pdf")):
        rows, method = ingest.read_statement(pdf.name, pdf.read_bytes())
        assert rows and method.startswith("DEMO")


def test_excel_has_new_sheets():
    from io import BytesIO
    from openpyxl import load_workbook
    data = reports.excel_report(run("neha_verma"), load_rules(), prior=[], tax=tax.average_rate(3000000))
    names = load_workbook(BytesIO(data)).sheetnames
    assert {"C Immovable Property", "House property", "Prior year check", "Average rate"} <= set(names)


def test_prefill_from_previous_return_adds_only_missing_items():
    from fa_engine.prior import copy_into_profile
    ret = prior.parse_return(PRIOR.read_bytes())
    blank = {"taxpayer": "X", "accounts": [], "securities": [], "properties": []}
    out, added, _ = copy_into_profile(blank, ret)
    assert added == 3 and {a["institution"] for a in out["accounts"]} == {
        "Merlion Straits Bank (SAMPLE)", "Gulf Pearl Bank (SAMPLE)"}
    assert out["securities"][0]["name"].startswith("Lion City")
    again, added2, _ = copy_into_profile(out, ret)
    assert added2 == 0 and len(again["accounts"]) == 2


def test_reference_rows_cover_every_entry():
    ret = prior.parse_return(PRIOR.read_bytes())
    assert len(prior.reference_rows([ret])) == len(ret["entries"]) == 3


def test_new_client_form_adds_client_and_account():
    from streamlit.testing.v1 import AppTest
    import pathlib
    at = AppTest.from_file(str(pathlib.Path(__file__).parents[2] / "02_Source_Code" / "app.py"), default_timeout=60).run()
    next(b for b in at.button if b.label == "New client - clear everything").click().run()
    next(t for t in at.text_input if t.label == "Client name").input("Test Client (SAMPLE)")
    next(b for b in at.button if b.label == "Save client").click().run()
    assert at.session_state["profile"]["taxpayer"] == "Test Client (SAMPLE)"
    assert not at.exception
    assert not any("Capstone demonstration" in i.value for i in at.info)
