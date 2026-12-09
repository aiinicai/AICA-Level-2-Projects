"""Marking rules, the grid, the cell editor, bulk marking and month locks."""
import datetime as dt
from decimal import Decimal as D

import pytest

from attendance import services as svc
from attendance.models import AttendanceDay, MonthLock
from core.models import AuditLog
from leave.models import Holiday, LeaveType, OpeningBalance
from masters.models import Employee

from .conftest import make_user

MON = dt.date(2026, 12, 7)      # a Monday
SAT = dt.date(2026, 12, 5)


@pytest.fixture(autouse=True)
def default_quotas(db, company):
    """Everyone gets 12 days of each quota leave unless a test sets opening data."""
    from leave.models import QuotaDefault
    for t in LeaveType.objects.filter(has_quota=True):
        QuotaDefault.objects.create(company=company, fy=2026, employee_type="Employee", leave_type=t, days=D("12"))


@pytest.fixture
def emp(company):
    return Employee.objects.create(company=company, employee_id="Z10", name="Aaysha Khan", date_of_joining=dt.date(2024, 1, 1))


@pytest.fixture
def with_el(company, emp):
    OpeningBalance.objects.create(company=company, employee=emp, fy=2026, as_of=dt.date(2026, 11, 30),
                                  leave_type=LeaveType.objects.get(code="EL"), opening_quota=D("2"), taken=D("1"))


@pytest.mark.django_db
def test_mark_full_and_half_day(operator, emp):
    r = svc.mark(operator, emp, MON, "P")
    assert r.action == "created" and r.entry.label == "P"
    r = svc.mark(operator, emp, MON, "CL", "P")
    assert r.action == "updated" and r.entry.label == "CL/P" and r.entry.units() == {"CL": 0.5, "P": 0.5}
    assert svc.mark(operator, emp, MON, "CL", "P").action == "unchanged"
    assert svc.mark(operator, emp, MON, "").action == "cleared"
    assert not AttendanceDay.objects.exists()
    assert AuditLog.objects.filter(model="Attendance").count() == 3      # create, update, delete


@pytest.mark.django_db
def test_mark_rules(operator, emp, company):
    with pytest.raises(svc.MarkError, match="not a known status"):
        svc.mark(operator, emp, MON, "XX")
    with pytest.raises(svc.MarkError, match="not a holiday"):
        svc.mark(operator, emp, MON, "H")
    Holiday.objects.create(company=company, date=dt.date(2026, 12, 25), name="Christmas")
    assert svc.mark(operator, emp, dt.date(2026, 12, 25), "P").entry      # worked on a holiday: allowed
    with pytest.raises(svc.MarkError, match="remark"):
        svc.mark(operator, emp, MON, "EX")
    assert svc.mark(operator, emp, MON, "EX", remark="Said 'not well'").entry.label == "EX"
    newbie = Employee.objects.create(company=company, employee_id="Z11", name="New", date_of_joining=dt.date(2026, 12, 15))
    with pytest.raises(svc.MarkError, match="not on the rolls"):
        svc.mark(operator, newbie, MON, "P")


@pytest.mark.django_db
def test_viewer_cannot_mark(viewer, emp):
    with pytest.raises(svc.MarkError, match="right to mark"):
        svc.mark(viewer, emp, MON, "P")


@pytest.mark.django_db
def test_locked_month(operator, admin_user, emp, company):
    svc.mark(operator, emp, MON, "P")
    MonthLock.objects.create(company=company, year=2026, month=12, locked_by=admin_user)
    with pytest.raises(svc.MarkError, match="locked"):
        svc.mark(operator, emp, MON, "CL")
    with pytest.raises(svc.MarkError, match="reason"):
        svc.mark(admin_user, emp, MON, "CL")
    svc.mark(admin_user, emp, MON, "CL", reason="Leave mail found late")
    log = AuditLog.objects.filter(model="Attendance", action="update").get()
    assert log.reason == "Leave mail found late" and log.changes["First half"] == ["P", "CL"]


@pytest.mark.django_db
def test_imported_entry_needs_right_and_reason(operator, admin_user, emp, company):
    AttendanceDay.objects.create(company=company, employee=emp, date=MON, first_half="P", second_half="P", source="standup")
    with pytest.raises(svc.MarkError, match="import"):
        svc.mark(operator, emp, MON, "CL", reason="x")
    with pytest.raises(svc.MarkError, match="reason"):
        svc.mark(admin_user, emp, MON, "CL")
    assert svc.mark(admin_user, emp, MON, "CL", reason="Chat was wrong").entry.label == "CL"


@pytest.mark.django_db
def test_earlier_month_needs_reason(operator, emp):
    nov = dt.date(2026, 11, 30)
    svc.mark(operator, emp, nov, "P")                       # first entry: no reason needed
    if dt.date.today() >= dt.date(2026, 12, 1):
        with pytest.raises(svc.MarkError, match="earlier month"):
            svc.mark(operator, emp, nov, "CL")


@pytest.mark.django_db
def test_negative_balance_needs_confirmation(operator, emp, with_el):
    svc.mark(operator, emp, MON, "EL")                       # 2 - 1 - 1 = 0: fine
    with pytest.raises(svc.NeedsConfirmation, match="below zero"):
        svc.mark(operator, emp, dt.date(2026, 12, 8), "EL", "P")
    with pytest.raises(svc.MarkError, match="remark"):
        svc.mark(operator, emp, dt.date(2026, 12, 8), "EL", "P", allow_negative=True)
    r = svc.mark(operator, emp, dt.date(2026, 12, 8), "EL", "P", allow_negative=True, remark="Convert to UL later?")
    assert r.warnings and "-0.5" in r.warnings[0]


@pytest.mark.django_db
def test_bulk_mark_skips_off_days_and_existing(operator, emp, company):
    svc.mark(operator, emp, dt.date(2026, 12, 9), "P")
    done, skipped, errors = svc.bulk_mark(operator, [emp], dt.date(2026, 12, 7), dt.date(2026, 12, 13), "ML")
    assert len(done) == 4 and len(skipped) == 3 and not errors          # Mon-Fri minus Wed; Sat, Sun, Wed skipped
    assert AttendanceDay.objects.get(employee=emp, date=dt.date(2026, 12, 9)).label == "P"
    assert AttendanceDay.objects.get(employee=emp, date=dt.date(2026, 12, 10)).source == "bulk"


# ---------------------------------------------------------------- screens
@pytest.mark.django_db
def test_grid_shows_statuses(login, operator, emp, company):
    svc.mark(operator, emp, MON, "CL", "P")
    Holiday.objects.create(company=company, date=dt.date(2026, 12, 25), name="Christmas")
    html = login(operator).get("/attendance/?month=2026-12").content.decode()
    assert "Aaysha Khan" in html and "CL½" in html and "Christmas" in html
    assert 'data-d="2026-12-05"' in html                                       # Saturday column


@pytest.mark.django_db
def test_cell_editor(login, operator, emp):
    c = login(operator)
    assert "Aaysha Khan" in c.get(f"/attendance/cell/{emp.pk}/2026-12-07/").content.decode()
    j = c.post(f"/attendance/cell/{emp.pk}/2026-12-07/", {"mode": "full", "first": "P", "action": "save"}).json()
    assert j["ok"] and j["cell"]["t"] == "P"
    j = c.post(f"/attendance/cell/{emp.pk}/2026-12-07/", {"mode": "full", "first": "EX", "action": "save"}).json()
    assert not j["ok"] and "remark" in j["html"]
    j = c.post(f"/attendance/cell/{emp.pk}/2026-12-07/", {"mode": "half", "first": "SL", "second": "P", "action": "save"}).json()
    assert j["ok"] and j["cell"]["t"] == "SL½"
    j = c.post(f"/attendance/cell/{emp.pk}/2026-12-07/", {"action": "clear"}).json()
    assert j["ok"] and j["cell"]["t"] == ""


@pytest.mark.django_db
def test_lock_screen_admin_only(login, admin_user, operator, company):
    c = login(operator)
    assert c.get("/attendance/locks/").status_code == 200
    assert c.post("/attendance/locks/2026/12/").status_code == 403
    c = login(admin_user)
    c.post("/attendance/locks/2026/12/")
    assert MonthLock.objects.filter(company=company, year=2026, month=12).exists()
    c.post("/attendance/locks/2026/12/", {"reason": ""})                      # unlock needs a reason
    assert MonthLock.objects.exists()
    c.post("/attendance/locks/2026/12/", {"reason": "Correction from client"})
    assert not MonthLock.objects.exists()


@pytest.mark.django_db
def test_phase2_pages_open(login, admin_user, emp, company):
    c = login(admin_user)
    for url in ["/attendance/", "/attendance/?month=2027-01", "/attendance/bulk/", "/attendance/locks/",
                "/leave/types/", "/leave/types/1/", "/leave/holidays/", "/leave/quotas/", "/leave/additions/",
                "/leave/opening/", f"/leave/opening/{emp.pk}/", "/leave/balances/", "/leave/balances/?export=1",
                "/import/opening/template/", "/import/holiday/", "/import/quota/template/"]:
        assert c.get(url).status_code == 200, url


@pytest.mark.django_db
def test_quota_screen_saves(login, admin_user, company):
    c = login(admin_user)
    el = LeaveType.objects.get(code="EL")
    c.post("/leave/quotas/?fy=2027", {"fy": "2027", f"d_Employee_{el.pk}": "18", f"a_{el.pk}": "1.5"})
    from leave.models import InternAccrualRule, QuotaDefault
    assert QuotaDefault.objects.get(company=company, fy=2027, employee_type="Employee", leave_type=el).days == 18
    assert InternAccrualRule.objects.get(company=company, fy=2027, leave_type=el).monthly_days == D("1.5")
    op = make_user("op2", ["view_data"], companies=[company])
    c = login(op)
    c.post("/leave/quotas/?fy=2027", {"fy": "2027", f"d_Employee_{el.pk}": "99"})
    assert QuotaDefault.objects.get(company=company, fy=2027, employee_type="Employee", leave_type=el).days == 18
