"""Rights, company access, screens and the audit log, tested through the web pages."""
import pytest
from django.contrib.auth.models import User

from core.models import AuditLog, LoginFailure
from masters.models import Employee

from .conftest import make_user


@pytest.mark.django_db
def test_login_required(client):
    resp = client.get("/masters/employees/")
    assert resp.status_code == 302 and resp["Location"].startswith("/login/")


@pytest.mark.django_db
def test_login_page_shows_brand(client):
    html = client.get("/login/").content.decode()
    assert "Upasthiti" in html and "reconciled" in html and "upasthiti-icon.svg" in html


@pytest.mark.django_db
def test_lockout_after_repeated_failures(client, admin_user, settings):
    for _ in range(settings.LOGIN_MAX_FAILURES):
        client.post("/login/", {"username": "admin", "password": "wrong"})
    resp = client.post("/login/", {"username": "admin", "password": "Strong-pass-123"})
    assert "paused" in resp.content.decode()
    assert LoginFailure.objects.count() == settings.LOGIN_MAX_FAILURES
    assert AuditLog.objects.filter(action="login_failed").count() == settings.LOGIN_MAX_FAILURES


@pytest.mark.django_db
def test_successful_login_is_logged(client, admin_user):
    resp = client.post("/login/", {"username": "admin", "password": "Strong-pass-123"})
    assert resp.status_code == 302
    assert AuditLog.objects.filter(action="login", user=admin_user).exists()


@pytest.mark.django_db
def test_every_page_opens_for_admin(login, admin_user, company):
    c = login(admin_user)
    e = Employee.objects.create(company=company, employee_id="Z1", name="Test Person")
    for url in ["/", "/masters/companies/", "/masters/companies/add/", f"/masters/companies/{company.pk}/",
                f"/masters/companies/{company.pk}/edit/", "/masters/employees/", "/masters/employees/add/",
                f"/masters/employees/{e.pk}/", f"/masters/employees/{e.pk}/edit/", "/masters/aliases/",
                "/masters/lists/department/", "/masters/lists/team/add/", "/admin/users/", "/admin/users/add/",
                "/admin/rights/", "/admin/audit/", "/admin/settings/", "/admin/backups/", "/password/",
                "/import/employee/", "/import/company/", "/import/employee/template/"]:
        assert c.get(url).status_code == 200, url


@pytest.mark.django_db
def test_viewer_can_view_but_not_edit(login, viewer, company):
    c = login(viewer)
    assert c.get("/masters/employees/").status_code == 200
    assert c.get("/masters/companies/add/").status_code == 403
    assert c.get("/import/employee/").status_code == 403
    assert c.get("/admin/users/").status_code == 403
    assert c.get("/admin/backups/").status_code == 403
    assert c.get("/admin/audit/").status_code == 403
    resp = c.get("/masters/employees/add/")          # redirected with a message, nothing saved
    assert resp.status_code == 302


@pytest.mark.django_db
def test_user_only_sees_own_companies(login, operator, company, other_company):
    c = login(operator)
    html = c.get("/").content.decode()
    assert "DEMOTECH" in html and "ACME" not in html
    c.post("/company/select/", {"company": other_company.pk, "next": "/"})
    assert c.session["company_id"] == company.pk        # switch to a company without access is ignored
    assert c.get(f"/masters/companies/{other_company.pk}/").status_code == 404


@pytest.mark.django_db
def test_rights_matrix_saves_ticks_and_logs(login, admin_user, viewer):
    c = login(admin_user)
    resp = c.post("/admin/rights/", {f"r_{viewer.pk}_view_data": "on", f"r_{viewer.pk}_approve_comp_off": "on"})
    assert resp.status_code == 302
    viewer = User.objects.get(pk=viewer.pk)
    assert viewer.has_perm("core.approve_comp_off") and viewer.has_perm("core.view_data")
    log = AuditLog.objects.get(action="rights")
    assert "Approve or reject comp offs" in log.changes["Added"][1]


@pytest.mark.django_db
def test_employee_edit_records_reason_and_old_new(login, master_editor, company):
    e = Employee.objects.create(company=company, employee_id="Z1", name="Old Name")
    c = login(master_editor)
    resp = c.post(f"/masters/employees/{e.pk}/edit/", {
        "employee_id": "Z1", "name": "New Name", "employee_type": "Employee", "status": "Active",
        "reason": "Spelling fixed as per PAN card"})
    assert resp.status_code == 302, resp.content.decode()[:2000]
    log = AuditLog.objects.filter(model="Employee", action="update").get()
    assert log.changes["Employee name"] == ["Old Name", "New Name"]
    assert log.reason == "Spelling fixed as per PAN card" and log.user == master_editor


@pytest.mark.django_db
def test_personal_data_locked_without_right(login, master_editor, company):
    e = Employee.objects.create(company=company, employee_id="Z1", name="Person", pan="ABCPV5678K")
    c = login(master_editor)
    c.post(f"/masters/employees/{e.pk}/edit/", {
        "employee_id": "Z1", "name": "Person", "employee_type": "Employee", "status": "Active", "pan": "AAAAA1111A"})
    e.refresh_from_db()
    assert e.pan == "ABCPV5678K"                  # disabled field: posted value ignored
    # ...but the data is visible to everyone
    assert "ABCPV5678K" in c.get(f"/masters/employees/{e.pk}/").content.decode()


@pytest.mark.django_db
def test_personal_data_only_editor(login, company):
    user = make_user("pd", ["view_data", "edit_personal_data"], companies=[company])
    e = Employee.objects.create(company=company, employee_id="Z1", name="Person")
    c = login(user)
    c.post(f"/masters/employees/{e.pk}/edit/", {"employee_id": "HACK", "name": "Changed", "employee_type": "Intern",
                                                "status": "Inactive", "mobile": "9876543210"})
    e.refresh_from_db()
    assert e.mobile == "9876543210"
    assert (e.employee_id, e.name, e.employee_type) == ("Z1", "Person", "Employee")    # other fields untouched


@pytest.mark.django_db
def test_full_import_flow_through_screens(login, admin_user, company):
    from .conftest import SAMPLES
    c = login(admin_user)
    with open(SAMPLES / "Employees_master_format.xlsx", "rb") as fh:
        resp = c.post("/import/employee/", {"file": fh, "auto_lookups": "on"})
    assert resp.status_code == 302
    html = c.get("/import/employee/preview/").content.decode()
    assert "Neeraj Garg" in html and "Kalpana Nakul" in html
    assert Employee.objects.count() == 0                       # nothing saved before Confirm
    report = c.get("/import/employee/preview/?report=1")
    assert report["Content-Type"].startswith("application/vnd.openxmlformats")
    resp = c.post("/import/employee/confirm/", {"reason": "First load"})
    assert resp.status_code == 302
    assert Employee.objects.count() == 2
    assert AuditLog.objects.filter(action="import").exists()
    from django.conf import settings
    archived = list((settings.ARCHIVE_ROOT / "DEMOTECH" / "masters" / "employee").rglob("*.xlsx"))
    assert len(archived) == 1


@pytest.mark.django_db
def test_only_admin_can_restore(login, company):
    user = make_user("bk", ["view_data", "manage_backups"], companies=[company])
    c = login(user)
    assert c.get("/admin/backups/").status_code == 200
    assert c.get("/admin/backups/restore/Upasthiti_backup_x.zip/").status_code == 403
