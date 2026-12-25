"""Hand-worked cases. Run:  python -m pytest -q     (or)  python tests/test_engine.py"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pandas as pd
from tdslens import engine as E, law

AS_ON = date(2026, 12, 24)
CO, IND = "ZZZCA0001A", "ZZZPB0002B"


def go(rows, **prof):
    cols = ["Date", "Nature", "Amount", "TDS Deducted", "TDS Deposit Date", "PAN", "Declaration", "Certificate Rate %", "Section Quoted"]
    recs = [dict(zip(cols, list(r) + [None] * (len(cols) - len(r)))) for r in rows]
    raw = pd.DataFrame(recs); raw["Party"] = "X"; raw["Narration"] = "n"
    df, _ = E.prepare(raw)
    df["Nature"] = raw["Nature"]
    return E.run(df, E.Profile(as_on=AS_ON, **prof))


def lines(r): return r["lines"]


def test_contract_single_and_aggregate():
    r = lines(go([("2026-04-10", "CONTRACT", 25000, 0, None, CO), ("2026-05-10", "CONTRACT", 30000, 0, None, CO),
                  ("2026-06-10", "CONTRACT", 40000, 0, None, CO), ("2026-07-10", "CONTRACT", 10000, 0, None, CO)]))
    # 25,000 and exactly 30,000: nothing. 40,000 single > 30,000: 2% = 800. Then the total is 1,05,000: rest 65,000 at 2% = 1,300
    assert list(r["TDS Required"]) == [0, 0, 800, 1300]


def test_contract_individual_one_percent_and_exact_limit():
    r = lines(go([("2026-04-10", "CONTRACT", 100000, 0, None, IND)]))
    assert r["TDS Required"][0] == 1000 and r["Payment Code"][0] == "1023"


def test_professional_exactly_at_threshold_then_crossing():
    r = lines(go([("2026-04-10", "PROFESSIONAL", 50000, 0, None, CO), ("2026-08-10", "PROFESSIONAL", 1, 0, None, CO)]))
    assert list(r["TDS Required"]) == [0, 5000] and r["Taxable Base"][1] == 50001


def test_rent_is_monthly():
    r = lines(go([("2026-04-10", "RENT_LB", 50000, 0, None, CO), ("2026-05-10", "RENT_LB", 30000, 0, None, CO),
                  ("2026-05-20", "RENT_LB", 30000, 0, None, CO)]))
    assert list(r["TDS Required"]) == [0, 0, 6000]


def test_goods_only_on_excess_and_turnover_condition():
    rows = [("2026-04-10", "GOODS", 4000000, 0, None, CO), ("2026-05-10", "GOODS", 2000000, 0, None, CO)]
    assert list(lines(go(rows))["TDS Required"]) == [0, 1000]
    assert lines(go(rows, turnover_above_10cr=False))["TDS Required"].sum() == 0


def test_no_pan_rates():
    r = lines(go([("2026-04-10", "CONTRACT", 50000, 0), ("2026-04-10", "GOODS", 6000000, 0)]))
    assert list(r["TDS Required"]) == [10000, 50000] and list(r["Remark Code"]) == ["C", "C"]


def test_director_no_threshold_partner_only_for_firm():
    assert lines(go([("2026-04-10", "DIRECTOR", 5000, 0, None, IND)]))["TDS Required"][0] == 500
    p = [("2026-04-10", "PARTNER", 50000, 0, None, IND)]
    assert lines(go(p))["TDS Required"][0] == 0
    assert lines(go(p, entity="Firm / LLP"))["TDS Required"][0] == 5000


def test_declaration_and_certificate():
    r = lines(go([("2026-04-10", "CONTRACT", 500000, 0, None, IND, "Transporter"), ("2026-04-10", "INTEREST", 50000, 0, None, IND, "Form 121"),
                  ("2026-04-10", "INTEREST", 50000, 0, None, CO, "Form 121"), ("2026-04-10", "PROFESSIONAL", 100000, 3000, "2026-05-07", CO, None, 3)]))
    assert list(r["TDS Required"]) == [0, 0, 5000, 3000] and list(r["Remark Code"]) == ["T", "B", "", "A"]


def test_interest_not_deducted():
    r = go([("2026-04-10", "PROFESSIONAL", 100550, 0, None, CO)])
    # tax 10,055 -> 10,000 for interest; April to December = 9 months at 1% = 900
    assert r["summary"]["interest"] == 900 and r["lines"]["Disallowance 30%"][0] == 30165


def test_interest_late_deposit():
    r = go([("2026-04-30", "PROFESSIONAL", 100000, 10000, "2026-05-08", CO)])
    assert r["summary"]["interest"] == 300                       # April + May = 2 months at 1.5%
    r = go([("2026-04-30", "PROFESSIONAL", 100000, 10000, "2026-05-07", CO)])
    assert r["summary"]["interest"] == 0 and r["lines"]["Status"][0] == "Correct"
    r = go([("2026-04-30", "PROFESSIONAL", 100000, 10000, "2026-05-08", CO)], month_method="elapsed")
    assert r["summary"]["interest"] == 150


def test_late_deduction_caught_up_later():
    r = go([("2026-04-10", "PROFESSIONAL", 100000, 0, None, CO), ("2026-06-10", "PROFESSIONAL", 100000, 20000, "2026-07-07", CO)])
    assert r["summary"]["shortfall"] == 0 and r["summary"]["interest"] == 300      # 10,000 x 1% x 3 months
    assert list(r["lines"]["Status"]) == ["Late", "Correct"]


def test_not_deposited():
    r = go([("2026-10-10", "PROFESSIONAL", 100000, 10000, None, CO)])
    assert r["lines"]["Status"][0] == "Deducted, not deposited" and r["summary"]["interest"] == 450


def test_march_due_date_and_months():
    assert law.deposit_due(date(2027, 3, 5)) == date(2027, 4, 30)
    assert law.deposit_due(date(2026, 12, 31)) == date(2027, 1, 7)
    assert E.months(date(2026, 4, 30), date(2026, 5, 1)) == 2 and E.months(date(2026, 4, 1), date(2026, 4, 30)) == 1
    assert E.months(date(2026, 4, 10), date(2026, 5, 10), "elapsed") == 1


def test_late_fee_is_capped():
    r = go([("2026-04-10", "DIRECTOR", 20000, 2000, "2026-05-07", IND), ("2026-07-10", "PROFESSIONAL", 100000, 10000, "2026-08-07", CO)],
           statements_filed={"Q1": None, "Q2": date(2026, 11, 20)})
    assert list(r["fees"]["Fee u/s 427"])[:2] == [2000, 4000]    # Q1 capped at tax; Q2 20 days x 200


def test_same_pan_different_names_are_added():
    raw = pd.DataFrame({"Date": ["2026-04-10", "2026-05-10"], "Party": ["Ravi & Co", "Ravi and Company"], "PAN": [CO, CO.lower()],
                        "Narration": "audit fee", "Amount": ["30,000", "₹30,000"]})
    df, _ = E.prepare(raw); df["Nature"] = "PROFESSIONAL"
    assert list(E.run(df, E.Profile(as_on=AS_ON))["lines"]["TDS Required"]) == [0, 6000]


def test_old_section_and_dates():
    r = lines(go([("2026-04-10", "CONTRACT", 50000, 1000, "2026-05-07", CO, None, None, "194C")]))
    assert "1024" in r["Code Check"][0]
    raw = pd.DataFrame({"Date": ["31/03/2026", "05-04-2026", "abc"], "Party": "A", "Narration": "x", "Amount": 1})
    df, prob = E.prepare(raw)
    assert len(df) == 1 and df["Date"][0] == date(2026, 4, 5) and len(prob) == 2


def test_indian_format():
    assert E.money(1234567) == "₹12,34,567" and E.money(999) == "₹999" and E.money(100000) == "₹1,00,000"


if __name__ == "__main__":
    tests = [(k, v) for k, v in globals().items() if k.startswith("test_")]
    for k, v in tests:
        v(); print("PASS", k)
    print(len(tests), "tests passed")
