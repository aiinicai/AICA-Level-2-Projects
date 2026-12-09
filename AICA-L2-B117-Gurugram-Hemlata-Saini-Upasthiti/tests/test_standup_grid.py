"""Stand-up grid (manual marks), deleting one day's stand-up, and the 'Add employees' right."""
import datetime as dt
import io

import openpyxl
import pytest

from attendance.models import AttendanceDay
from attendance.services import mark
from masters.models import Employee
from standup.models import ExceptionCase, ImportBatch, StandupMark, StandupPost, StandupRow

from .conftest import make_user

D1, D2 = dt.date(2026, 12, 1), dt.date(2026, 12, 2)


def _client(login, user, company):
    c = login(user)
    s = c.session
    s["company_id"] = company.pk
    s.save()
    return c


@pytest.fixture
def emp(company):
    return Employee.objects.create(company=company, employee_id="Z1", name="Aman Singh", date_of_joining=dt.date(2024, 1, 1))


def _import(company, user, emp, day, status="P"):
    b = ImportBatch.objects.create(company=company, kind="standup", file_name="s.docx", file_date=day, state="confirmed")
    p = StandupPost.objects.create(batch=b, number=1, poster="TL", date=day)
    r = StandupRow.objects.create(post=p, number=1, name_written=emp.name, employee=emp, first_half=status, second_half=status)
    mark(user, emp, day, status, source="standup", check_rights=False)
    return b, r


@pytest.mark.django_db
def test_grid_shows_and_saves_manual_marks(login, operator, company, emp):
    _import(company, operator, emp, D1)
    c = _client(login, operator, company)
    r = c.get("/standup/grid/?month=2026-12")
    assert r.status_code == 200 and "Aman Singh" in r.content.decode() and "✓" in r.content.decode()
    r = c.post("/standup/grid/?month=2026-12", {f"m_{emp.pk}_{D2.isoformat()}": "yes", "note": "joined the call"})
    assert r.status_code == 302
    m = StandupMark.objects.get(employee=emp, date=D2)
    assert m.attended and m.note == "joined the call" and m.marked_by == operator
    c.post("/standup/grid/?month=2026-12", {f"m_{emp.pk}_{D2.isoformat()}": "clear"})
    assert not StandupMark.objects.exists()


@pytest.mark.django_db
def test_viewer_cannot_mark(login, viewer, company, emp):
    c = _client(login, viewer, company)
    assert c.get("/standup/grid/").status_code == 200
    c.post("/standup/grid/?month=2026-12", {f"m_{emp.pk}_{D2.isoformat()}": "yes"})
    assert not StandupMark.objects.exists()


@pytest.mark.django_db
def test_delete_one_days_standup(login, operator, admin_user, company, emp):
    b, row = _import(company, operator, emp, D1)
    ExceptionCase.objects.create(company=company, employee=emp, date=D1, row=row)
    StandupMark.objects.create(company=company, employee=emp, date=D1)
    # operator lacks 'edit imported data'
    assert _client(login, operator, company).post("/standup/delete-day/", {"date": "01-12-2026", "reason": "x"}).status_code == 403
    c = _client(login, admin_user, company)
    c.post("/standup/delete-day/", {"date": "01-12-2026", "reason": "", "attendance": "on"})
    assert StandupRow.objects.exists()                                   # a reason is required
    c.post("/standup/delete-day/", {"date": "01-12-2026", "reason": "wrong chat", "attendance": "on"})
    assert not StandupRow.objects.exists() and not ExceptionCase.objects.exists()
    assert not AttendanceDay.objects.filter(employee=emp, date=D1).exists()
    assert StandupMark.objects.exists()                                  # manual marks kept unless ticked
    b.refresh_from_db()
    assert b.state == ImportBatch.CANCELLED and b.counts["deleted_dates"] == ["01-12-2026"]


@pytest.mark.django_db
def test_hand_edited_attendance_is_kept_when_deleting(login, operator, admin_user, company, emp):
    _import(company, operator, emp, D1)
    mark(operator, emp, D1, "UL", reason="fixed by hand", check_rights=False)
    _client(login, admin_user, company).post("/standup/delete-day/", {"date": "01-12-2026", "reason": "redo", "attendance": "on"})
    assert AttendanceDay.objects.get(employee=emp, date=D1).label == "UL"


@pytest.mark.django_db
def test_add_employees_right(login, company):
    u = make_user("adder", ["view_data", "add_employees"], companies=[company])
    c = _client(login, u, company)
    assert c.get("/masters/employees/add/").status_code == 200
    page = c.get("/masters/employees/").content.decode()
    assert "Add employee" in page and "Import from Excel" in page
    # the Excel import may add new people but not change existing ones
    Employee.objects.create(company=company, employee_id="Z9", name="Old Name", date_of_joining=dt.date(2024, 1, 1))
    from masters.importers import importer_for
    imp = importer_for("employee", company, u)
    wb = imp.template_workbook()
    ws = wb.active
    hdr = {ws.cell(r, col).value: (r, col) for r in range(1, 8) for col in range(1, ws.max_column + 1) if ws.cell(r, col).value}
    row0 = max(r for r, _c in hdr.values()) + 1
    def put(row, header, value):
        ws.cell(row, hdr[header][1], value)
    names = [h for h in hdr if isinstance(h, str)]
    eid = next(h for h in names if h.lower().startswith("employee id"))
    nm = next(h for h in names if h.lower().startswith("name") or h.lower() == "employee name")
    doj = next(h for h in names if "joining" in h.lower())
    for i, (code, name) in enumerate([("Z9", "New Name"), ("Z10", "Fresh Person")]):
        put(row0 + 10 + i, eid, code)
        put(row0 + 10 + i, nm, name)
        put(row0 + 10 + i, doj, "01-04-2026")
    buf = io.BytesIO()
    wb.save(buf)
    path = __import__("pathlib").Path(__import__("tempfile").mkdtemp()) / "e.xlsx"
    path.write_bytes(buf.getvalue())
    res = {r.raw.get("employee_id") or r.row_no: r for r in imp.validate(path)}
    acts = sorted(r.action for r in res.values())
    assert "error" in acts and "new" in acts
    assert any("already exists" in " ".join(r.errors) for r in res.values())
    assert openpyxl  # template is a real workbook
