from datetime import date, datetime
from decimal import Decimal

from lxml import etree
from sqlalchemy import select

from expensezest.models import ExpenseType
from expensezest.tally_export import build_vouchers, vouchers_to_xml

from .helpers import add_line, new_report


def test_gurgaon_single_voucher_with_payable_new_ref(db):
    r = new_report(db, "t.emp")
    add_line(db, r, "Mobile data plan", date(2026, 7, 1), "250")
    add_line(db, r, "Telecom calls", date(2026, 8, 1), "400")
    add_line(db, r, "Broadband (Internet)", date(2026, 8, 1), "1000", extra={"bandwidth_mbps": "500"})
    r.ap_approved_at = datetime(2026, 9, 2, 10, 0)
    vs = build_vouchers(db, r)
    assert len(vs) == 1
    v = vs[0]
    assert v.voucher_type == "Journal Gurgaon"
    assert v.voucher_date == date(2026, 9, 2)
    assert v.total_debit == v.total_credit == Decimal("1650.00")
    telecom = next(e for e in v.entries if e.ledger == "Telecom Expenses- Reimbursement")
    assert telecom.amount == Decimal("650.00")           # summed per ledger
    assert telecom.bills[0].name == "Test Employee#telecom"
    assert telecom.cost_centre == "Team Gurgaon"
    payable = next(e for e in v.entries if not e.is_debit)
    assert payable.ledger == "Payable to Employee"
    assert payable.bills[0].name == "Test Employee Claim" and payable.bills[0].bill_type == "New Ref"
    assert "for" in v.narration or "from" in v.narration


def test_bangalore_two_vouchers(db):
    r = new_report(db, "t.blr")
    add_line(db, r, "Meals", date(2026, 7, 1), "1200")
    vs = build_vouchers(db, r)
    assert [v.voucher_type for v in vs] == ["Journal Bangalore", "Journal Gurgaon"]
    blr, gur = vs
    assert blr.company.endswith("(Bangalore)") and gur.company.endswith("(Gurgaon)")
    assert next(e for e in blr.entries if not e.is_debit).ledger == "Gurgaon Branch"
    assert next(e for e in gur.entries if e.is_debit).ledger == "Bangalore Branch"
    assert next(e for e in gur.entries if not e.is_debit).bills[0].name == "Test Bangalore Claim"


def test_xml_signs_match_tally_convention(db):
    r = new_report(db, "t.emp")
    add_line(db, r, "Meals", date(2026, 7, 1), "1200.50")
    vs = build_vouchers(db, r)
    xml = etree.fromstring(vouchers_to_xml(vs[0].company, vs))
    entries = xml.findall(".//ALLLEDGERENTRIES.LIST")
    debit = next(e for e in entries if e.findtext("ISDEEMEDPOSITIVE") == "Yes")
    credit = next(e for e in entries if e.findtext("ISDEEMEDPOSITIVE") == "No")
    assert debit.findtext("AMOUNT") == "-1200.50"
    assert credit.findtext("AMOUNT") == "1200.50"
    assert xml.findtext(".//SVCURRENTCOMPANY") == vs[0].company
