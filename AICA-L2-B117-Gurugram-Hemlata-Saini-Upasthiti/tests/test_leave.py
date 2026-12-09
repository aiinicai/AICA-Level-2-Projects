"""Calendar, balances, intern additions and leave imports."""
import datetime as dt
from decimal import Decimal as D

import pytest
from openpyxl import load_workbook

from attendance.models import AttendanceDay
from leave.balances import balance_of, balances, ensure_accruals
from leave.calendar import CompanyCalendar, fy_bounds
from leave.models import (Holiday, InternAccrualRule, LeaveAccrual, LeaveType, OpeningBalance, OpeningCompOff,
                          QuotaDefault, QuotaOverride)
from masters.importers import importer_for
from masters.models import Employee

from .test_imports import xlsx


@pytest.fixture
def emp(company):
    return Employee.objects.create(company=company, employee_id="Z10", name="Aaysha Khan", date_of_joining=dt.date(2024, 1, 1))


@pytest.fixture
def intern(company):
    return Employee.objects.create(company=company, employee_id="Z20", name="Riya Mittal", employee_type="Intern",
                                   date_of_joining=dt.date(2026, 7, 1))


def lt(code):
    return LeaveType.objects.get(code=code)


def att(e, day, first, second=None):
    return AttendanceDay.objects.create(company=e.company, employee=e, date=day, first_half=first, second_half=second or first)


@pytest.mark.django_db
def test_seeded_leave_types():
    assert list(LeaveType.objects.values_list("code", flat=True)) == ["EL", "CL", "SL", "M", "CO", "BL", "PL", "ML", "UL"]
    assert set(LeaveType.objects.filter(has_quota=True).values_list("code", flat=True)) == {"EL", "CL", "SL", "M"}
    assert "maternity" in lt("ML").keyword_list() and "LWP" in lt("UL").keyword_list()
    assert not lt("UL").is_paid


@pytest.mark.django_db
def test_calendar(company):
    Holiday.objects.create(company=company, date=dt.date(2026, 12, 25), name="Christmas")
    cal = CompanyCalendar(company)
    assert cal.kind(dt.date(2026, 12, 25)) == "holiday"
    assert cal.kind(dt.date(2026, 12, 5)) == "weekly_off"          # Saturday
    assert cal.kind(dt.date(2026, 12, 7)) == "working"
    assert cal.default_status(dt.date(2026, 12, 6)) == "WO"
    assert cal.previous_working_day(dt.date(2026, 12, 7)) == dt.date(2026, 12, 4)   # Monday → Friday
    assert cal.previous_working_day(dt.date(2026, 12, 28)) == dt.date(2026, 12, 24)  # skips Christmas + weekend
    assert fy_bounds(company, 2026) == (dt.date(2026, 4, 1), dt.date(2027, 3, 31))


@pytest.mark.django_db
def test_balance_with_opening_data(company, emp):
    OpeningBalance.objects.create(company=company, employee=emp, fy=2026, as_of=dt.date(2026, 11, 30),
                                  leave_type=lt("EL"), opening_quota=D("18"), taken=D("5.5"))
    att(emp, dt.date(2026, 11, 20), "EL")          # before the opening date: already inside the opening "taken"
    att(emp, dt.date(2026, 12, 2), "EL")
    att(emp, dt.date(2026, 12, 3), "EL", "P")      # half day
    b = balance_of(emp, "EL", dt.date(2026, 12, 31))
    assert b.from_opening and b.quota == 18
    assert b.taken_opening == D("5.5") and b.taken_since == D("1.5")
    assert b.remaining == D("11")


@pytest.mark.django_db
def test_balance_without_opening_uses_defaults_and_overrides(company, emp):
    QuotaDefault.objects.create(company=company, fy=2027, employee_type="Employee", leave_type=lt("CL"), days=D("7"))
    att(emp, dt.date(2027, 5, 3), "CL")
    assert balance_of(emp, "CL", dt.date(2027, 6, 1)).remaining == 6
    QuotaOverride.objects.create(company=company, employee=emp, fy=2027, leave_type=lt("CL"), days=D("10"))
    assert balance_of(emp, "CL", dt.date(2027, 6, 1)).remaining == 9


@pytest.mark.django_db
def test_intern_additions(company, intern, emp):
    InternAccrualRule.objects.create(company=company, fy=2026, leave_type=lt("EL"), monthly_days=D("1"))
    InternAccrualRule.objects.create(company=company, fy=2026, leave_type=lt("SL"), monthly_days=D("0.5"))
    late = Employee.objects.create(company=company, employee_id="Z21", name="Late Joiner", employee_type="Intern",
                                   date_of_joining=dt.date(2027, 1, 15))
    n = ensure_accruals(company, dt.date(2027, 2, 10))
    # Dec, Jan, Feb for Riya (2 types) + Feb only for the late joiner (joined 15 Jan) = 6 + 2
    assert n == 8
    assert not LeaveAccrual.objects.filter(employee=emp).exists()           # employees get none
    assert not LeaveAccrual.objects.filter(month__lt=dt.date(2026, 12, 1)).exists()   # before tracking start: in opening data
    assert LeaveAccrual.objects.filter(employee=late).count() == 2
    # Admin edit is kept; running again creates nothing new
    a = LeaveAccrual.objects.get(employee=intern, leave_type__code="EL", month=dt.date(2027, 1, 1))
    a.days, a.source = D("2"), "manual"
    a.save()
    assert ensure_accruals(company, dt.date(2027, 2, 10)) == 0
    b = balance_of(intern, "EL", dt.date(2027, 2, 28))
    assert b.accrued == D("4")                                               # 1 + 2 + 1


@pytest.mark.django_db
def test_opening_import_with_prefilled_template(tmp_path, company, emp, intern, admin_user):
    imp = importer_for("opening", company, admin_user)
    path = tmp_path / "t.xlsx"
    imp.template_workbook().save(path)
    ws = load_workbook(path).active
    headers = [c.value for c in ws[1]]
    assert headers[:3] == ["Company Code", "Employee ID", "Employee Name"]
    assert "EL Opening Quota" in headers and "UL Taken" in headers and "Comp Off Used" in headers
    assert {ws.cell(row=r, column=2).value for r in (2, 3)} == {"Z10", "Z20"}     # employees pre-filled

    head = ["Employee ID", "EL Opening Quota", "CL Opening Quota", "EL Taken", "ML Taken", "Comp Off Earned", "Comp Off Used"]
    p = xlsx(tmp_path / "o.xlsx", [head, ["Z10", 18, 7, 5.5, 0, 2, 1], ["Z20", 6, "", 8, "", "", ""], ["Z99", 1, 1, 1, 1, 1, 1]])
    imp = importer_for("opening", company, admin_user)
    res = imp.validate(p)
    assert [r.action for r in res] == ["new", "new", "error"]
    assert any("negative" in w for w in res[1].warnings)          # intern took 8 of 6
    imp.apply(res)
    assert OpeningBalance.objects.get(employee=emp, leave_type__code="EL").taken == D("5.5")
    assert OpeningBalance.objects.get(employee=emp, leave_type__code="EL").as_of == dt.date(2026, 11, 30)
    assert OpeningCompOff.objects.get(employee=emp).earned == 2
    assert balances(company, [emp], dt.date(2026, 12, 1))[emp.pk]["CL"].remaining == 7

    p2 = xlsx(tmp_path / "o2.xlsx", [head, ["Z10", 18, 7, 6, 0, 2, 1]])
    res2 = importer_for("opening", company, admin_user).validate(p2)
    assert res2[0].action == "update" and res2[0].changes["EL taken"] == ["5.5", "6"]


@pytest.mark.django_db
def test_holiday_and_quota_imports(tmp_path, company, emp, admin_user):
    p = xlsx(tmp_path / "h.xlsx", [["Date", "Holiday Name"], ["25-12-2026", "Christmas"], ["26/01/2027", "Republic Day"], ["bad", "x"]])
    imp = importer_for("holiday", company, admin_user)
    res = imp.validate(p)
    assert [r.action for r in res] == ["new", "new", "error"]
    imp.apply(res)
    assert Holiday.objects.filter(company=company).count() == 2

    p = xlsx(tmp_path / "q.xlsx", [["Employee ID", "FY", "EL", "CL Quota", "SL"], ["Z10", "2026", 20, "", 3]])
    imp = importer_for("quota", company, admin_user)
    res = imp.validate(p)
    assert res[0].action == "new", res[0].errors
    imp.apply(res)
    assert {(o.leave_type.code, o.days) for o in QuotaOverride.objects.all()} == {("EL", 20), ("SL", 3)}
    res = importer_for("quota", company, admin_user).validate(p)
    assert res[0].action == "unchanged"


@pytest.mark.django_db
def test_brought_forward_counts_in_opening_fy(company, emp):
    OpeningBalance.objects.create(company=company, employee=emp, fy=2026, as_of=dt.date(2026, 11, 30),
                                  leave_type=lt("EL"), brought_forward=D("36"), opening_quota=D("12"), taken=D("4"))
    b = balance_of(emp, "EL", dt.date(2026, 12, 31))
    assert (b.brought_forward, b.entitlement, b.remaining) == (36, 48, 44)


@pytest.mark.django_db
def test_only_el_carries_forward_to_next_fy(company, emp):
    assert lt("EL").carry_forward and not lt("CL").carry_forward
    for code, q in (("EL", "12"), ("CL", "12")):
        OpeningBalance.objects.create(company=company, employee=emp, fy=2026, as_of=dt.date(2026, 11, 30),
                                      leave_type=lt(code), brought_forward=D("5"), opening_quota=D(q), taken=D("2"))
        QuotaDefault.objects.create(company=company, fy=2027, employee_type="Employee", leave_type=lt(code), days=D("15"))
    att(emp, dt.date(2027, 1, 4), "EL")                 # FY 2026-27: EL left 5 + 12 − 2 − 1 = 14
    nxt = balances(company, [emp], dt.date(2027, 4, 30))[emp.pk]
    assert nxt["EL"].brought_forward == 14 and nxt["EL"].remaining == 29
    assert nxt["CL"].brought_forward == 0 and nxt["CL"].remaining == 15   # CL lapses
    # and one more year on: FY 2027-28 unused EL (29) carries again
    assert balances(company, [emp], dt.date(2028, 4, 1))[emp.pk]["EL"].brought_forward == 29


@pytest.mark.django_db
def test_negative_balance_does_not_carry(company, emp):
    OpeningBalance.objects.create(company=company, employee=emp, fy=2026, as_of=dt.date(2026, 11, 30),
                                  leave_type=lt("EL"), opening_quota=D("2"), taken=D("5"))
    assert balance_of(emp, "EL", dt.date(2027, 4, 1)).brought_forward == 0


@pytest.mark.django_db
def test_new_joiner_quota_is_prorated(company):
    from leave.balances import months_in_fy, prorate
    QuotaDefault.objects.create(company=company, fy=2026, employee_type="Employee", leave_type=lt("EL"), days=D("12"))
    QuotaDefault.objects.create(company=company, fy=2026, employee_type="Employee", leave_type=lt("SL"), days=D("7"))
    assert months_in_fy(company, 2026, dt.date(2026, 12, 15)) == 4      # Dec–Mar
    assert months_in_fy(company, 2026, dt.date(2026, 12, 16)) == 3      # Jan–Mar
    assert months_in_fy(company, 2026, dt.date(2025, 6, 1)) == 12
    assert prorate(D("7"), 4) == D("2.5")                                # 2.33 → 2.5
    new = Employee.objects.create(company=company, employee_id="Z99", name="New Joiner", date_of_joining=dt.date(2026, 12, 10))
    b = balances(company, [new], dt.date(2026, 12, 31))[new.pk]
    assert b["EL"].quota == 4 and b["SL"].quota == D("2.5")
    # an override is never pro-rated
    QuotaOverride.objects.create(company=company, employee=new, fy=2026, leave_type=lt("EL"), days=D("10"))
    assert balance_of(new, "EL", dt.date(2026, 12, 31)).quota == 10
