import csv
import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from jet.cli import main
from jet.config import Settings
from jet.engine import run_tests
from jet.loader import load_ledger
from jet.report import to_csv, to_excel
from jet.rules import TESTS
from jet.summary import build_summary
from make_sample_data import HEADER, generate


def to_bytes(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(HEADER)
    w.writerows(rows)
    return buf.getvalue().encode()


@pytest.fixture(scope="module")
def sample():
    rows, key = generate()
    return run_tests(load_ledger(to_bytes(rows), "s.csv"), Settings()), rows, key


def hits(r, code):
    return set(r.details.loc[r.details["code"] == code, "entry_id"])


def test_every_planted_exception_is_found(sample):
    r, _, key = sample
    missed = [(code, entry, note) for code, entry, note in key if entry not in hits(r, code)]
    assert not missed
    assert not r.incomplete


@pytest.mark.parametrize("code", ["T01", "T03", "T04", "T06", "T07", "T08", "T10", "T11", "T12", "T14"])
def test_exact_tests_have_no_false_positives(sample, code):
    r, _, key = sample
    expected = {entry for c, entry, _ in key if c == code}
    extra = hits(r, code) - expected
    # Other planted entries may legitimately trip a second test (e.g. the director entry).
    assert extra <= {entry for _, entry, _ in key}


def test_results_are_reproducible(sample):
    r, rows, _ = sample
    again = run_tests(load_ledger(to_bytes(rows), "s.csv"), Settings())
    assert again.flagged.equals(r.flagged) and again.sample.equals(r.sample)


def test_row_order_does_not_change_results(sample):
    r, rows, _ = sample
    again = run_tests(load_ledger(to_bytes(rows[::-1]), "s.csv"), Settings())
    cols = ["entry_id", "code"]
    assert again.details[cols].equals(r.details[cols])


def test_scores_equal_sum_of_weights(sample):
    r = sample[0]
    expected = r.details.groupby("entry_id")["weight"].sum()
    assert (r.flagged.set_index("entry_id")["score"].sort_index() == expected.sort_index()).all()


def test_minimal_columns_report_tests_as_not_run():
    data = b"Voucher No,Posting Date,GL Code,Debit,Credit\n1,2025-04-06,10,5,0\n1,2025-04-06,20,0,5\n"
    r = run_tests(load_ledger(data, "m.csv"), Settings())
    status = r.tests.set_index("code")["status"]
    assert status[["T06", "T07", "T10", "T11", "T12", "T13", "T14"]].eq("Not run").all()
    assert not r.incomplete and hits(r, "T04") == {"1"}
    to_excel(r)
    build_summary(r)


def test_clean_ledger_and_zero_amounts():
    data = b"Voucher No,Posting Date,GL Code,Debit,Credit,Prepared By,Approved By\n1,2025-04-01,10,0,0,,\n"
    r = run_tests(load_ledger(data, "z.csv"), Settings())
    assert r.flagged.empty and not r.incomplete
    assert r.tests.set_index("code").loc["T10", "status"] == "Not run"
    load_workbook(io.BytesIO(to_excel(r)))
    assert "No exceptions were raised" in build_summary(r)


def test_a_crashing_test_is_visible(sample, monkeypatch):
    import jet.engine as engine
    broken = type(TESTS[0])("T01", "Broken", 1, "x", lambda c: 1 / 0)
    monkeypatch.setattr(engine, "TESTS", [broken, *TESTS[1:]])
    r = engine.run_tests(sample[0].ledger, Settings())
    assert r.incomplete and "ZeroDivisionError" in r.tests.iloc[0]["note"]
    assert load_workbook(io.BytesIO(to_excel(r)))["Summary"]["B3"].value.startswith("INCOMPLETE")


def test_hostile_text_never_becomes_a_formula():
    data = ('Voucher No,Posting Date,GL Code,Debit,Credit,Narration,Prepared By\n'
            '"=1+1",2025-04-06,10,5,0,"=HYPERLINK(""http://x"",""a"")",@bob\n'
            '"=1+1",2025-04-06,20,0,5,"bad\x07char",@bob\n').encode()
    r = run_tests(load_ledger(data, "=evil.csv"), Settings(entity_name="=2+2"))
    wb = load_workbook(io.BytesIO(to_excel(r)))
    assert not [c.coordinate for ws in wb for row in ws.iter_rows() for c in row if c.data_type == "f"]
    out = to_csv(r.flagged).decode("utf-8-sig")
    assert "'=1+1" in out and "'@bob" in out


@pytest.mark.parametrize("bad", [
    {"typo": 1}, {"decimals": 9}, {"decimals": "2"}, {"weekend_days": ["Funday"]},
    {"holidays": ["01/01/2025"]}, {"approval_thresholds": [-1]}, {"business_start_hour": 22},
    {"ml_enabled": "yes"}, {"medium_risk_score": 50},
])
def test_invalid_settings_rejected(bad):
    with pytest.raises(ValueError):
        Settings.from_dict(bad)


def test_settings_round_trip():
    s = Settings(currency="OMR", decimals=3, weekend_days=["Friday", "Saturday"])
    assert Settings.from_dict(json.loads(json.dumps(s.to_dict()))) == s.validate()


def test_command_line(tmp_path, sample):
    ledger = tmp_path / "l.csv"
    ledger.write_bytes(to_bytes(sample[1]))
    out = tmp_path / "r.xlsx"
    assert main([str(ledger), "--out", str(out)]) == 0 and out.stat().st_size > 10000
    assert main([str(ledger), "--out", str(out)]) == 2          # no silent overwrite
    assert main([str(tmp_path / "missing.csv"), "--out", str(out), "--force"]) == 2
    assert main([str(ledger), "--out", str(ledger), "--force"]) == 2
