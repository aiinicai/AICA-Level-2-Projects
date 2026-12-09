"""Excel imports of the masters, using the real sample files where we have them."""
import datetime

import pytest
from openpyxl import Workbook, load_workbook

from core.audit import audit_user
from core.models import AuditLog
from masters.importers import importer_for
from masters.models import Company, Department, Employee, EmployeeAlias, Project

from .conftest import SAMPLES, make_user


def xlsx(path, rows, start_row=1):
    wb = Workbook()
    ws = wb.active
    for i, row in enumerate(rows):
        for j, val in enumerate(row, start=1):
            ws.cell(row=start_row + i, column=j, value=val)
    wb.save(path)
    return path


def run(kind, path, company=None, user=None, **opts):
    imp = importer_for(kind, company, user, opts)
    results = imp.validate(path)
    return imp, results


# ------------------------------------------------------------ companies
@pytest.mark.django_db
def test_company_sample_file(admin_user):
    imp, results = run("company", SAMPLES / "Client_Master.xlsx", user=admin_user)
    assert imp.header_row == 2                                      # header is on row 2 in the sample
    assert len(results) == 1
    r = results[0]
    assert r.ok, r.errors
    assert r.action == "new"
    assert r.data["name"] == "DEMOTECH DATA SOLUTIONS PRIVATE LIMITED"   # trailing nbsp gone
    assert r.data["code"] == "DEMOTECH"
    assert any("full name" in w for w in r.warnings)
    with audit_user(admin_user):
        imp.apply(results)
    c = Company.objects.get()
    assert (c.pan, c.gstin, c.short_name) == ("AABCD1234E", "06AABCD1234E1ZC", "DEMOTECH")
    assert AuditLog.objects.filter(model="Company", action="create").count() == 1

    # Importing the same file again changes nothing and creates no duplicate.
    imp2, results2 = run("company", SAMPLES / "Client_Master.xlsx", user=admin_user)
    assert results2[0].action == "unchanged"
    imp2.apply(results2)
    assert Company.objects.count() == 1


@pytest.mark.django_db
def test_company_validation_errors(tmp_path, admin_user):
    path = xlsx(tmp_path / "c.xlsx", [
        ["Company Code", "Company Name", "PAN", "GSTIN", "Email ID"],
        ["ABC", "ABC Pvt Ltd", "ABCPV5678K", "06AABCD1234E1ZC", "ok@abc.com"],   # PAN not inside GSTIN
        ["XYZ", "XYZ Pvt Ltd", "BAD", "", "nope"],
        ["ABC", "ABC again", "", "", ""],                                       # duplicate code
    ])
    _, results = run("company", path, user=admin_user)
    assert any("does not match" in e for e in results[0].errors)
    assert any("PAN" in e for e in results[1].errors) and any("e-mail" in e for e in results[1].errors)
    assert any("twice" in e for e in results[2].errors)


# ------------------------------------------------------------ employees
@pytest.mark.django_db
def test_employee_sample_file(company, admin_user):
    imp, results = run("employee", SAMPLES / "Employees_master_format.xlsx", company, admin_user, auto_lookups=True)
    assert imp.header_row == 2
    assert "S no." in imp.ignored_headers and "EL" not in imp.ignored_headers
    assert [r.action for r in results] == ["new", "new"], [r.errors for r in results]
    neeraj = results[0]
    assert neeraj.data["employee_id"] == "Z00002"
    assert neeraj.data["salutation"] == "Mr." and neeraj.data["gender"] == "M"
    assert neeraj.data["mobile"] == "9812345670"
    assert neeraj.data["date_of_joining"] == datetime.date(2018, 4, 9)
    assert any("Several projects" in w for w in neeraj.warnings)
    with audit_user(admin_user):
        counts = imp.apply(results)
    assert counts["new"] == 2
    e = Employee.objects.get(employee_id="Z00002")
    assert e.project.name == "Record Builder"
    assert sorted(p.name for p in e.other_projects.all()) == ["Meridian's", "Polaris Connect", "Zenith"]
    assert e.department.name == "Engineering"
    assert e.pan == "ABCPV5678K" and e.father_name == "Mr. Vikas Garg"
    # EL/CL/SL/M columns = leave brought forward into the opening FY
    from leave.models import OpeningBalance
    bf = {o.leave_type.code: o.brought_forward for o in OpeningBalance.objects.filter(employee=e)}
    assert bf == {"EL": 36, "CL": 2, "SL": 2, "M": 0}
    kalpana = Employee.objects.get(employee_id="Z00003")
    assert OpeningBalance.objects.get(employee=kalpana, leave_type__code="EL").brought_forward == 61

    # Re-import: nothing changes, no duplicates.
    imp2, results2 = run("employee", SAMPLES / "Employees_master_format.xlsx", company, admin_user, auto_lookups=True)
    assert [r.action for r in results2] == ["unchanged", "unchanged"], [r.changes for r in results2]
    assert Employee.objects.count() == 2


@pytest.mark.django_db
def test_employee_brought_forward_needs_opening_right(company, master_editor):
    imp, results = run("employee", SAMPLES / "Employees_master_format.xlsx", company, master_editor, auto_lookups=True)
    assert any("brought forward" in w for w in results[0].warnings)
    assert results[0].data["_bf"] == {}


@pytest.mark.django_db
def test_employee_unknown_lists_are_errors_without_auto_add(company, admin_user):
    _, results = run("employee", SAMPLES / "Employees_master_format.xlsx", company, admin_user)
    assert all(r.action == "error" for r in results)
    assert any("Department 'Engineering' is not in the Department list" in e for e in results[0].errors)


@pytest.mark.django_db
def test_employee_update_team_leader_and_duplicates(tmp_path, company, admin_user):
    Department.objects.create(company=company, name="Ops")
    Project.objects.create(company=company, name="Polaris Connect")
    head = ["Employee ID", "Employee Name", "Department", "Project", "Team Leader", "Reporting Manager", "Date of Joining", "Employee Type"]
    path = xlsx(tmp_path / "e.xlsx", [
        head,
        ["Z10", "Ruchi Prasad Rekha", "Ops", "Polaris Connect", "", "", "01-04-2024", "Employee"],
        ["Z11", "Abhay Khan", "Ops", "Polaris Connect", "Ruchi Prasad Rekha", "Z10", "15/07/2025", "Intern"],
        ["Z11", "Someone Else", "Ops", "", "", "", "", ""],                       # duplicate ID
        ["Z12", "Palash Srivastava", "Ops", "", "Nobody Known", "", "", ""],      # unknown TL
    ])
    imp, results = run("employee", path, company, admin_user)
    assert [r.action for r in results] == ["new", "new", "error", "error"]
    imp.apply(results)
    abhay = Employee.objects.get(employee_id="Z11")
    assert abhay.team_leader.employee_id == "Z10" and abhay.reporting_manager.employee_id == "Z10"
    assert abhay.is_intern and abhay.date_of_joining == datetime.date(2025, 7, 15)

    # Change one value: shows as an update with the old and new value.
    path2 = xlsx(tmp_path / "e2.xlsx", [head, ["Z11", "Abhay Khan", "Ops", "Polaris Connect", "Z10", "Z10", "15-07-2025", "Employee"]])
    imp2, results2 = run("employee", path2, company, admin_user)
    assert results2[0].action == "update"
    assert results2[0].changes["Employee Type"] == ["Intern", "Employee"]
    with audit_user(admin_user):
        imp2.apply(results2, reason="Converted to employee")
    log = AuditLog.objects.filter(model="Employee", action="update").latest("at")
    assert log.changes["Employee type"] == ["Intern", "Employee"]
    assert log.reason == "Converted to employee" and log.user == admin_user


@pytest.mark.django_db
def test_personal_data_needs_the_right(company):
    user = make_user("ed", ["view_data", "edit_masters"], companies=[company])
    imp, results = run("employee", SAMPLES / "Employees_master_format.xlsx", company, user, auto_lookups=True)
    assert all(any("Personal data" in w for w in r.warnings) for r in results)
    imp.apply(results)
    e = Employee.objects.get(employee_id="Z00002")
    assert e.pan == "" and e.date_of_birth is None        # not saved without the right
    assert e.name == "Neeraj Garg"


@pytest.mark.django_db
def test_employee_file_for_another_company_is_rejected(tmp_path, company, admin_user):
    path = xlsx(tmp_path / "e.xlsx", [["Company Code", "Employee ID", "Employee Name"], ["ACME", "A1", "X"]])
    _, results = run("employee", path, company, admin_user)
    assert any("not the selected company" in e for e in results[0].errors)


@pytest.mark.django_db
def test_missing_required_column(tmp_path, company, admin_user):
    from masters.importing import ImportFileError
    path = xlsx(tmp_path / "e.xlsx", [["Employee Name", "Department"], ["X", "Y"]])
    with pytest.raises(ImportFileError, match="Employee ID"):
        run("employee", path, company, admin_user)


# ------------------------------------------------------------ aliases & lists
@pytest.mark.django_db
def test_alias_import(tmp_path, company, admin_user):
    e = Employee.objects.create(company=company, employee_id="Z20", name="Mohammed Mohinia")
    path = xlsx(tmp_path / "a.xlsx", [["Employee ID", "Alias"], ["Z20", "Md Mohinia"], ["Z20", "md. mohinia"], ["Z99", "Ghost"]])
    imp, results = run("alias", path, company, admin_user)
    assert results[0].action == "new"
    assert results[2].action == "error"
    imp.apply(results)
    # "Md Mohinia" and "md. mohinia" are the same alias once punctuation and case are ignored.
    assert EmployeeAlias.objects.filter(employee=e).count() == 1


@pytest.mark.django_db
def test_lookup_import_team_needs_known_project(tmp_path, company, admin_user):
    Project.objects.create(company=company, name="Polaris Connect")
    path = xlsx(tmp_path / "t.xlsx", [["Name", "Project"], ["Zenith Team", "Polaris Connect"], ["Ghost Team", "Nope"]])
    imp, results = run("team", path, company, admin_user)
    assert [r.action for r in results] == ["new", "error"]


# ------------------------------------------------------------ templates
@pytest.mark.django_db
@pytest.mark.parametrize("kind", ["company", "employee", "alias", "department", "project", "team", "designation"])
def test_templates_reimport_cleanly(tmp_path, kind, company, admin_user):
    """A downloaded (empty) template must be recognised by its own importer."""
    imp = importer_for(kind, None if kind == "company" else company, admin_user)
    path = tmp_path / "t.xlsx"
    imp.template_workbook().save(path)
    wb = load_workbook(path)
    assert wb.sheetnames[1] == "Notes"
    assert imp.validate(path) == []
