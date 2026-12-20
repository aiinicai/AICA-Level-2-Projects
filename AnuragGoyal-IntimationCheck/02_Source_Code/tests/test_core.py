import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intimationcheck.core import (ADJUSTED, CLOSED, MATCHED, REFUND_PENDING,  # noqa: E402
                                  REFUND_RECEIVED, SHORT_CREDIT, Case, action_note,
                                  client_note, compare, dashboard_counts, flags,
                                  refund_shortfall, status)
from intimationcheck.sample_cases import sample_cases  # noqa: E402
from intimationcheck.storage import cases_from_csv, cases_to_csv, export_workbook  # noqa: E402

CASES = {c.ref[3]: c for c in sample_cases()}


def test_case_a_matched():
    assert status(CASES["A"]) == MATCHED
    assert flags(CASES["A"]) == []


def test_case_b_deduction_disallowed():
    c = CASES["B"]
    assert status(c) == ADJUSTED
    heads = {d.head for d in flags(c)}
    assert {"deductions_via", "total_income", "refund"} <= heads
    ded = next(d for d in flags(c) if d.head == "deductions_via")
    assert ded.adverse and ded.difference == -50000
    assert "disallowed" in ded.reason


def test_case_c_tds_short():
    c = CASES["C"]
    assert status(c) == ADJUSTED
    tds = next(d for d in flags(c) if d.head == "tds")
    assert tds.difference == -10000 and "26AS" in tds.reason


def test_case_d_set_off():
    c = CASES["D"]
    assert status(c) == ADJUSTED
    so = next(d for d in flags(c) if d.head == "demand_set_off")
    assert so.adverse and "set off" in so.reason


def test_case_e_short_credit():
    c = CASES["E"]
    assert status(c) == SHORT_CREDIT
    assert refund_shortfall(c) == 2000


def test_case_f_refund_pending():
    assert status(CASES["F"]) == REFUND_PENDING


def test_case_g_refund_received_within_tolerance():
    assert status(CASES["G"]) == REFUND_RECEIVED


def test_tolerance_boundary():
    c = Case("T1", "2025-26")
    c.filed["tds"], c.processed["tds"] = 1000, 990     # exactly Rs 10 -> not flagged
    assert status(c) == MATCHED
    c.processed["tds"] = 989                            # Rs 11 -> flagged
    assert status(c) == ADJUSTED


def test_favourable_difference_not_adverse():
    c = Case("T2", "2025-26")
    c.filed["tds"], c.processed["tds"] = 1000, 5000
    d = flags(c)[0]
    assert d.flagged and not d.adverse and "favour" in d.reason


def test_closed_overrides():
    c = CASES["B"]
    c2 = Case.from_dict(c.to_dict())
    c2.closed = True
    assert status(c2) == CLOSED


def test_roundtrip_dict_and_csv(tmp_path):
    cases = sample_cases()
    p = tmp_path / "c.csv"
    p.write_text(cases_to_csv(cases))
    back = cases_from_csv(p)
    assert [status(c) for c in back] == [status(c) for c in cases]


def test_notes_and_export():
    c = CASES["B"]
    assert "section 154" in action_note(c)
    assert "Deductions under Chapter VI-A" in client_note(c)
    data = export_workbook(sample_cases())
    assert data[:2] == b"PK"   # xlsx is a zip file


def test_dashboard_counts():
    counts = dashboard_counts(sample_cases())
    assert counts[ADJUSTED] == 3 and counts[MATCHED] == 1
    assert "re-issue" in client_note(CASES["E"])
    assert counts[SHORT_CREDIT] == 1 and counts[REFUND_PENDING] == 1 and counts[REFUND_RECEIVED] == 1
    assert len(compare(CASES["A"])) == 18
