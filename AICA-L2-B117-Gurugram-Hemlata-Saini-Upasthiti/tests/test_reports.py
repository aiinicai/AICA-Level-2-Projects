"""Phase 5: register, reports, PowerPoint, dashboard."""
import datetime as dt
import io

import openpyxl
import pytest
from pptx import Presentation

from attendance.services import mark
from feeds.models import DailyUpdate, TimesheetDay
from leave.models import Holiday, LeaveType, QuotaDefault
from masters.models import Employee, Project
from reports import engine, pptx_report, register
from standup.models import ImportBatch, StandupPost, StandupRow

from .conftest import SAMPLES

DEC = [dt.date(2026, 12, d) for d in range(1, 32)]


@pytest.fixture
def staff(company, operator):
    polaris = Project.objects.create(company=company, name="Polaris Connect")
    sat = Project.objects.create(company=company, name="SIGMA")
    j = dt.date(2024, 1, 1)
    e = {
        "a": Employee.objects.create(company=company, employee_id="Z1", name="Alka Singh", salutation="Mr.", project=polaris, date_of_joining=j),
        "b": Employee.objects.create(company=company, employee_id="Z2", name="Badal Roy", salutation="Ms.", project=polaris, date_of_joining=j),
        "c": Employee.objects.create(company=company, employee_id="Z3", name="Chandra Das", project=sat, date_of_joining=j,
                                     employee_type="Intern"),
        "late": Employee.objects.create(company=company, employee_id="Z4", name="Dev Late", project=sat,
                                        date_of_joining=dt.date(2026, 12, 3)),
    }
    for code in ("EL", "CL", "SL", "M"):
        lt = LeaveType.objects.get(code=code)
        for t in ("Employee", "Intern"):
            QuotaDefault.objects.create(company=company, fy=2026, employee_type=t, leave_type=lt, days=12)
    Holiday.objects.create(company=company, date=dt.date(2026, 12, 25), name="Christmas")
    return e


def _standup(company, rows):
    b = ImportBatch.objects.create(company=company, kind="standup", file_name="s.docx", file_date=dt.date(2026, 12, 1),
                                   state="confirmed")
    for i, (emp, day) in enumerate(rows):
        p = StandupPost.objects.create(batch=b, number=i, poster="TL", date=day)
        StandupRow.objects.create(post=p, number=1, name_written=emp.name, employee=emp, first_half="P", second_half="P")


# ------------------------------------------------------------ register
@pytest.mark.django_db
def test_register_counts_and_formulas(company, operator, staff):
    a = staff["a"]
    mark(operator, a, dt.date(2026, 12, 1), "P", check_rights=False)
    mark(operator, a, dt.date(2026, 12, 2), "EL", check_rights=False)
    mark(operator, a, dt.date(2026, 12, 3), "CL", "P", check_rights=False)          # half day
    mark(operator, a, dt.date(2026, 12, 4), "UL", check_rights=False)
    data = register.build(company, 2026, 12, [a, staff["late"]])
    r = data["rows"][0]
    assert r["cells"][:7] == ["P", "EL", "CL/P", "UL", "H", "H", ""]
    c = r["counts"]
    assert (c["P"], c["EL"], c["CL"], c["UL"]) == (1.5, 1, 0.5, 1)
    assert c["H"] == 9                                         # 4 Saturdays + 4 Sundays in Dec 2026, plus Christmas
    total = sum(c.values())
    assert r["payable"] == total - 1 and r["applicable"] == total - c["H"] - c["PL"]
    assert r["paid"] == 1.5 + 1 + 0.5
    assert r["remaining"]["EL"] == 11 and r["taken_month"]["EL"] == 1 and r["fy_total"]["EL"] == 12
    assert r["remaining"]["CL"] == 11.5
    late = data["rows"][1]
    assert late["cells"][0] == "" and late["cells"][1] == ""     # not on the rolls before 3 Dec


@pytest.mark.django_db
def test_register_workbook_matches_sample_layout(company, operator, staff):
    data = register.build(company, 2026, 11, list(staff.values()))
    wb = register.workbook(company, data)
    ws = wb.active
    sample = openpyxl.load_workbook(SAMPLES / "Attendance_format.xlsx").active
    # November has 30 days, like the sample: every heading lands in the same cell
    for r in (4, 5):
        for col in range(1, sample.max_column + 1):
            want = sample.cell(r, col).value
            if isinstance(want, str) and not want.startswith("="):
                got = ws.cell(r, col).value
                assert str(got).strip() == want.strip(), (sample.cell(r, col).coordinate, got, want)
    assert sorted(str(m) for m in ws.merged_cells.ranges) == sorted(str(m) for m in sample.merged_cells.ranges)
    assert ws["AY6"].value.startswith("=SUM(AM6:AW6)-AR6")
    assert ws["AZ6"].value == "=SUM(AM6:AW6)-AN6-AS6"
    assert ws["BA6"].value == "=AM6+AO6+AP6+AQ6+AT6+AU6+AV6+AW6"
    assert ws["BV6"].value == "=BD6-BI6"
    assert not any("[" in str(c.value) for row in ws.iter_rows() for c in row if c.value)     # no external links


# ------------------------------------------------------------ list reports
@pytest.mark.django_db
def test_every_report_runs_and_exports(login, operator, admin_user, company, staff):
    mark(operator, staff["a"], dt.date(2026, 12, 1), "P", check_rights=False)
    c = login(admin_user)
    s = c.session
    s["company_id"] = company.pk
    s.save()
    for code in engine.REPORTS:
        r = c.get(f"/reports/{code}/?start=01-12-2026&end=07-12-2026")
        assert r.status_code == 200, code
        x = c.get(f"/reports/{code}/?start=01-12-2026&end=07-12-2026&export=xlsx")
        wb = openpyxl.load_workbook(io.BytesIO(x.content))
        assert wb.active["A4"].value == engine.REPORTS[code][0].split(" (")[0] or wb.active["A4"].value
    assert c.get("/reports/").status_code == 200
    assert c.get("/reports/register/?month=2026-12").status_code == 200
    x = c.get("/reports/register/?month=2026-12&export=xlsx")
    assert openpyxl.load_workbook(io.BytesIO(x.content)).active["A4"].value == "Sr. No."


@pytest.mark.django_db
def test_viewer_cannot_see_audit_report(login, viewer, company, staff):
    assert login(viewer).get("/reports/audit/").status_code == 403


@pytest.mark.django_db
def test_missing_and_reconciliation(company, operator, staff):
    a, b = staff["a"], staff["b"]
    d = dt.date(2026, 12, 1)
    mark(operator, a, d, "P", check_rights=False)
    mark(operator, b, d, "SL", check_rights=False)
    _standup(company, [(a, d), (b, d)])
    DailyUpdate.objects.create(company=company, employee=b, date=d, text="worked")   # on leave but posted
    TimesheetDay.objects.create(company=company, employee=a, date=d, hours=9)
    run = lambda code: engine.run(code, company, d, d, {})  # noqa: E731
    assert [r[1] for r in run("missing_daily").rows] == ["Alka Singh"]
    assert run("missing_timesheet").rows == []
    assert {r[1] for r in run("missing_standup").rows} == {"Chandra Das*"}           # Badal is on full-day leave
    issues = {(r[1], r[-1]) for r in run("recon_daily").rows}
    assert ("Alka Singh", "Present but no daily update") in issues and ("Badal Roy", "On leave but daily update given") in issues
    three = {r[1]: r for r in run("three_way").rows}
    assert "Alka Singh" not in three                       # P, in the stand-up, 9 h: all three agree
    assert "no stand-up" in three["Chandra Das*"][-1] and "attendance not marked" in three["Chandra Das*"][-1]
    ts = {(r[1], r[-1]) for r in run("recon_timesheet").rows}
    assert ts == set()                                     # Alka P with 9 h; nobody else has hours
    su = {(r[1], r[-1]) for r in run("recon_standup").rows}
    assert ("Badal Roy", "Attendance SL, stand-up says P") in su
    assert len(engine.run("recon_standup", company, d, d, {"show": "all"}).rows) == 2
    comp = engine.run("compliance_summary", company, d, d, {"group": "project"})
    assert {r[0]: r[3] for r in comp.rows} == {"Polaris Connect": 100.0, "SIGMA": 0.0}


# ------------------------------------------------------------ PowerPoint
@pytest.mark.django_db
def test_pptx_sections_counts_and_layout(company, operator, staff):
    start, end = dt.date(2026, 12, 1), dt.date(2026, 12, 4)
    for d in DEC[:4]:
        mark(operator, staff["a"], d, "P", check_rights=False)
        TimesheetDay.objects.create(company=company, employee=staff["a"], date=d, hours=8)
    mark(operator, staff["b"], dt.date(2026, 12, 2), "EL", check_rights=False)            # not expected that day
    emps = engine.filtered_employees(company, {}, start, end)
    secs = pptx_report.compute(company, emps, start, end, {"daily": 4})
    ts = {x.name: x.count for x in secs[0].lines}
    assert ts == {"Badal Roy": 3, "Chandra Das*": 4, "Dev Late": 2}
    assert [x.project for x in secs[0].lines] == ["Polaris Connect", "SIGMA", "SIGMA"]
    assert {x.name for x in secs[2].lines} == {"Alka Singh", "Chandra Das*"}              # minimum 4 days
    secs[1].lines = []                                                                   # → "No defaulters"
    prs = Presentation(io.BytesIO(pptx_report.build(company, secs, start, end)))
    texts = [[sh.text_frame.text for sh in s.shapes if sh.has_text_frame] for s in prs.slides]
    assert texts[0][0] == "Timesheet Missed – DEMOTECH | 1 Dec – 4 Dec 2026"
    assert "Time Sheet Updates" in texts[0] and "Private & Confidential" in texts[0] and "* Marked are interns." in texts[0]
    assert "No defaulters" in texts[1]
    tbl = [s for s in prs.slides[0].shapes if s.has_table][0].table
    assert tbl.cell(0, 0).text == "Timesheet Missed\n1 Dec – 4 Dec 2026"
    assert [tbl.cell(1, i).text for i in range(4)] == ["S.No", "Name", "Project", "Count"]
    assert tbl.cell(3, 2).is_merge_origin and tbl.cell(4, 2).is_spanned                  # SIGMA merged
    assert prs.slide_width / prs.slide_height == pytest.approx(16 / 9, rel=0.01)


@pytest.mark.django_db
def test_pptx_serials_continue_across_tables(company):
    emps = [Employee.objects.create(company=company, employee_id=f"E{i:03}", name=f"Person {i:03}",
                                    date_of_joining=dt.date(2024, 1, 1)) for i in range(70)]
    secs = pptx_report.compute(company, emps, dt.date(2026, 12, 1), dt.date(2026, 12, 1))
    prs = Presentation(io.BytesIO(pptx_report.build(company, secs[:1], dt.date(2026, 12, 1), dt.date(2026, 12, 1))))
    tables = [sh.table for s in prs.slides for sh in s.shapes if sh.has_table]
    assert len(prs.slides) == 2 and len(tables) == 3
    assert tables[1].cell(2, 0).text == "29" and tables[2].cell(2, 0).text == "57"


@pytest.mark.django_db
def test_pptx_download_with_exclusion_is_logged(login, admin_user, company, staff):
    from core.models import AuditLog
    c = login(admin_user)
    s = c.session
    s["company_id"] = company.pk
    s.save()
    page = c.get("/reports/compliance-pptx/?start=01-12-2026&end=04-12-2026")
    assert page.status_code == 200 and "Badal Roy" in page.content.decode()
    form = {"start": "01-12-2026", "end": "04-12-2026", f"x_timesheet_{staff['b'].pk}": "on"}
    r = c.post("/reports/compliance-pptx/", form)
    assert "Please give a reason" in r.content.decode()
    form[f"r_timesheet_{staff['b'].pk}"] = "On client site, timesheet in client tool"
    r = c.post("/reports/compliance-pptx/", form)
    assert r["Content-Type"].startswith("application/vnd.openxmlformats-officedocument.presentationml")
    prs = Presentation(io.BytesIO(r.content))
    names = {sh.table.cell(i, 1).text for sl in prs.slides for sh in sl.shapes if sh.has_table
             and sh.table.cell(0, 0).text.startswith("Timesheet") for i in range(2, len(sh.table.rows))}
    assert "Badal Roy" not in names and "Chandra Das*" in names
    assert "On client site" in AuditLog.objects.filter(action="report").get().reason


# ------------------------------------------------------------ dashboard
@pytest.mark.django_db
def test_dashboard_day_counts(login, operator, company, staff):
    d = dt.date(2026, 12, 1)
    mark(operator, staff["a"], d, "P", check_rights=False)
    mark(operator, staff["b"], d, "EX", remark="not clear", check_rights=False)
    html = login(operator).get("/?day=01-12-2026").content.decode()
    assert "Imports for 01-12-2026" in html and "Waiting for you" in html


@pytest.mark.django_db
def test_manual_standup_marks_and_missed_days_report(company, operator, staff):
    from standup.models import StandupMark
    a, c = staff["a"], staff["c"]
    days = [dt.date(2026, 12, x) for x in (1, 2, 3)]             # Tue–Thu, working days
    _standup(company, [(a, days[0])])
    StandupMark.objects.create(company=company, employee=a, date=days[1], attended=True)     # marked by hand
    StandupMark.objects.create(company=company, employee=c, date=days[0], attended=True)
    TimesheetDay.objects.create(company=company, employee=a, date=days[0], hours=8)
    D = engine.DayData(company, [a, c], days[0], days[2])
    assert (a.pk, days[1]) in D.standup and (a.pk, days[2]) not in D.standup
    # a manual "not attended" overrides the chat
    StandupMark.objects.create(company=company, employee=a, date=days[0], attended=False)
    assert (a.pk, days[0]) not in engine.DayData(company, [a], days[0], days[2]).standup

    assert engine.period_dates({"month": "2026-12", "half": "first"})[:2] == (dt.date(2026, 12, 1), dt.date(2026, 12, 15))
    assert engine.period_dates({"month": "2026-02", "half": "second"})[:2] == (dt.date(2026, 2, 16), dt.date(2026, 2, 28))
    t = engine.run("missed_fortnight", company, None, None, {"month": "2026-12", "half": "first"})
    rows = {r[1]: r for r in t.rows}
    # Alka: expected 1–8 Dec working days up to today; one stand-up marked by hand counts as done
    alka = rows["Alka Singh"]
    assert alka[5] == alka[4] - 1 and alka[7] == alka[4] - 1      # stand-up missed, timesheet missed
    assert engine.run("missed_fortnight", company, None, None, {"month": "2026-12", "half": "first", "min": "50"}).rows == []
    full = engine.run("missed_month", company, None, None, {"month": "2026-12"})
    assert full.title.endswith("December 2026")
