import json
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from expensezest.models import (
    DECLINED_MANAGER, PENDING_MANAGER, ExpenseType, HistoricalClaim, PolicyRule,
)
from expensezest.policy import COMPLIANT, EXCEPTION, INCOMPLETE, evaluate_report

from .helpers import add_line, new_report, user


def _eval(db, report):
    return evaluate_report(db, report)


def test_monthly_cap_uses_expense_month_and_prior_claims(db):
    prior = new_report(db, "t.emp")
    add_line(db, prior, "Mobile data plan", date(2026, 3, 5), "200")
    prior.status = PENDING_MANAGER
    r = new_report(db, "t.emp")
    march = add_line(db, r, "Mobile data plan", date(2026, 3, 20), "100")
    april = add_line(db, r, "Mobile data plan", date(2026, 4, 2), "100")
    res = _eval(db, r)
    assert res[march.id].status == EXCEPTION
    assert res[march.id].excess == Decimal("50")
    assert res[april.id].status == COMPLIANT


def test_monthly_cap_counts_earlier_lines_in_same_report(db):
    r = new_report(db, "t.emp")
    a = add_line(db, r, "Mobile data plan", date(2026, 5, 1), "200")
    b = add_line(db, r, "Mobile data plan", date(2026, 5, 10), "200")
    res = _eval(db, r)
    assert res[a.id].status == COMPLIANT
    assert res[b.id].status == EXCEPTION and res[b.id].excess == Decimal("150")


def test_declined_reports_do_not_count(db):
    prior = new_report(db, "t.emp")
    add_line(db, prior, "Mobile data plan", date(2026, 6, 5), "250")
    prior.status = DECLINED_MANAGER
    r = new_report(db, "t.emp")
    line = add_line(db, r, "Mobile data plan", date(2026, 6, 9), "250")
    assert _eval(db, r)[line.id].status == COMPLIANT


def test_broadband_conditional_cap(db):
    r = new_report(db, "t.emp")
    slow = add_line(db, r, "Broadband (Internet)", date(2026, 7, 1), "1100", extra={"bandwidth_mbps": "200"})
    r2 = new_report(db, "t.manager")
    fast = add_line(db, r2, "Broadband (Internet)", date(2026, 7, 1), "1100", extra={"bandwidth_mbps": "500"})
    assert _eval(db, r)[slow.id].excess == Decimal("100")
    assert _eval(db, r2)[fast.id].status == COMPLIANT


def test_frequency_uses_historical_claims(db):
    emp = user(db, "t.manager")
    handset = db.scalar(select(ExpenseType).where(ExpenseType.name == "Mobile handset"))
    db.add(HistoricalClaim(employee_id=emp.id, expense_type_id=handset.id, expense_date=date(2025, 6, 1),
                           amount_base=Decimal("40000")))
    db.flush()
    r = new_report(db, "t.manager")
    soon = add_line(db, r, "Mobile handset", date(2026, 5, 1), "30000", extra={"invoice_in_own_name": "Yes"})
    res = _eval(db, r)
    assert res[soon.id].status == EXCEPTION
    assert "once every 24 months" in res[soon.id].breaches[0].message


def test_handset_cap_and_own_name(db):
    r = new_report(db, "t.ap")
    line = add_line(db, r, "Mobile handset", date(2026, 8, 1), "50000", extra={"invoice_in_own_name": "No"})
    res = _eval(db, r)[line.id]
    assert res.status == EXCEPTION
    assert res.excess == Decimal("5000")
    assert {b.rule_type for b in res.breaches} == {"per_claim_cap", "required_field"}


def test_airfare_class_rules(db):
    r = new_report(db, "t.emp")
    dom = add_line(db, r, "Airfare", date(2026, 8, 1), "9000",
                   extra={"flight_scope": "Domestic", "flight_duration": "Under 6 hours", "travel_class": "Business"})
    intl = add_line(db, r, "Airfare", date(2026, 8, 2), "90000",
                    extra={"flight_scope": "International", "flight_duration": "6 hours or more",
                           "travel_class": "Business"})
    res = _eval(db, r)
    assert res[dom.id].status == EXCEPTION
    assert res[intl.id].status == COMPLIANT
    # Short-term hire limited to Economy
    r2 = new_report(db, "t.blr")
    st = add_line(db, r2, "Airfare", date(2026, 8, 2), "90000",
                  extra={"flight_scope": "International", "flight_duration": "6 hours or more",
                         "travel_class": "Business"})
    assert _eval(db, r2)[st.id].status == EXCEPTION


def test_rule_change_is_effective_dated(db):
    data_type = db.scalar(select(ExpenseType).where(ExpenseType.name == "Mobile data plan"))
    old = db.scalar(select(PolicyRule).where(PolicyRule.expense_type_id == data_type.id))
    old.effective_to = date(2026, 9, 30)
    db.add(PolicyRule(expense_type_id=data_type.id, rule_type="monthly_cap",
                      params_json=json.dumps({"limit": "300"}), effective_from=date(2026, 10, 1)))
    db.flush()
    r = new_report(db, "t.director")
    sept = add_line(db, r, "Mobile data plan", date(2026, 9, 3), "280")
    octo = add_line(db, r, "Mobile data plan", date(2026, 10, 3), "280")
    res = _eval(db, r)
    assert res[sept.id].status == EXCEPTION
    assert res[octo.id].status == COMPLIANT


def test_missing_attachment_is_incomplete(db):
    r = new_report(db, "t.emp")
    line = add_line(db, r, "Meals", date(2026, 8, 1), "500", receipt=False)
    res = _eval(db, r)[line.id]
    assert res.status == INCOMPLETE and "Receipt attachment" in res.missing
