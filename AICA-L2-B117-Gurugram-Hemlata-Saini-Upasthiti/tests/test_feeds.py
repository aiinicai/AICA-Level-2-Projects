"""Phase 4: daily-update and timesheet imports, comp off."""
import datetime as dt
from decimal import Decimal

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from attendance.models import AttendanceDay
from attendance.services import NeedsConfirmation, mark
from feeds import compoff, importer
from feeds.models import CompOffCredit, DailyUpdate, TimesheetDay
from feeds.parsers import parse_daily_docx, read_timesheet, to_hours
from leave.models import Holiday, LeaveType, OpeningCompOff
from masters.models import Employee, Project, Team

from .conftest import SAMPLES

DAILY = SAMPLES / "Daily_Update_export_from_chat.docx"
SAT = dt.date(2026, 12, 5)         # a Saturday
MON = dt.date(2026, 12, 7)


@pytest.fixture
def people(company):
    polaris = Project.objects.create(company=company, name="Polaris Connect")
    t3 = Team.objects.create(company=company, name="Profiling Team 3 (12x Monitoring)", project=polaris)
    de = Team.objects.create(company=company, name="Data Enhancement Team", project=polaris)
    j = dt.date(2024, 1, 1)
    return {
        "amarjit": Employee.objects.create(company=company, employee_id="Z101", name="Amarjit Rani", project=polaris, team=t3, date_of_joining=j),
        "parag": Employee.objects.create(company=company, employee_id="Z102", name="Parag Tiwari", project=polaris, team=de, date_of_joining=j),
        "rina": Employee.objects.create(company=company, employee_id="Z103", name="Rina Mittal", project=polaris, employee_type="Intern", date_of_joining=j),
    }


def make_timesheet(path, rows, headers=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Timesheet export"])
    ws.append(headers or ["Client", "Job", "Employee Code", "Employee", "Expense (Budget Amount)", "Date", "Duration",
                          "Submitted Date", "Approved/Rejected Date", "Status", "Budget", "zz", "Project Name", "Description"])
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


def ts_row(code, name, date, dur, status="Approved", submitted=True, job="Making"):
    return ["DEMOTECH", job, code, name, "#NAME?", date, dur, date if submitted else None, None, status, 0, "#NAME?", "POLARIS", "work"]


# ------------------------------------------------------------ parsers
def test_daily_sample_parses_every_block():
    f = parse_daily_docx(DAILY)
    assert [(b.name, b.date, b.project, b.team) for b in f.blocks] == [
        ("Amarjit Rani", MON, "Polaris Connect", "Profiling Team 3 (12x Monitoring)"),
        ("Parag Tiwari", MON, "Polaris Connect", "Data Enhancement Team")]
    assert "Making - 10 hours" in f.blocks[0].text
    assert f.unused == []


def test_daily_team_post_and_noise(tmp_path):
    import docx
    d = docx.Document()
    for t in ["Ruchi Rekha  Follow", "Work Done | 7th December, 2026", "Project - Polaris Connect", "1. Rina Mittal - Making 60",
              "2. Amarjit Rani: QC 40", "1 Reply", "", "Parag Tiwari - Work Done | Dec 07, 2026", "Making - 9 hours", "random words"]:
        d.add_paragraph(t)
    p = tmp_path / "d.docx"
    d.save(p)
    f = parse_daily_docx(p)
    names = [b.name for b in f.blocks]
    assert names == ["Ruchi Rekha", "Parag Tiwari"]          # a named post keeps its lines as the text
    assert "Rina Mittal - Making 60" in f.blocks[0].text
    d2 = docx.Document()
    for t in ["Work Done | 07 Dec 2026", "Project - Polaris Connect", "1. Rina Mittal - Making 60", "2. Amarjit Rani: QC 40"]:
        d2.add_paragraph(t)
    d2.save(p)
    f = parse_daily_docx(p)
    assert [(b.name, b.text, b.project) for b in f.blocks] == [("Rina Mittal", "Making 60", "Polaris Connect"),
                                                              ("Amarjit Rani", "QC 40", "Polaris Connect")]


@pytest.mark.parametrize("raw,hours", [(9.5, "9.50"), ("9.5", "9.50"), ("09:30", "9.50"), (dt.time(8, 15), "8.25"),
                                       (dt.timedelta(hours=7, minutes=45), "7.75"), ("#NAME?", None), ("abc", None),
                                       (0.375, "9.00")])
def test_duration_formats(raw, hours):
    h = to_hours(raw)
    assert (str(h) if h is not None else None) == hours


def test_timesheet_reader(tmp_path):
    p = make_timesheet(tmp_path / "t.xlsx", [
        ts_row("Z101", "Amarjit Rani", dt.datetime(2026, 12, 7), 4),
        ts_row("Z101", "Amarjit Rani", dt.datetime(2026, 12, 7), "05:30"),
        ts_row("Z102", "Parag Tiwari", "07-12-2026", 9, status="Rejected"),
        ts_row("Z102", "Parag Tiwari", "07-12-2026", 9, status="Pending", submitted=False),
        ts_row("Z102", "Parag Tiwari", "#NAME?", 9),
        ts_row("Z103", "Rina Mittal", dt.datetime(2026, 12, 7), 8, status="Pending"),
    ])
    f = read_timesheet(p)
    assert [(x.code, x.hours) for x in f.lines] == [("Z101", Decimal("4.00")), ("Z101", Decimal("5.50")), ("Z103", Decimal("8.00"))]
    assert len(f.skipped) == 3 and not f.missing_headers


def test_timesheet_columns_in_any_order(tmp_path):
    p = make_timesheet(tmp_path / "t.xlsx", [["x", 3, dt.datetime(2026, 12, 7), "Z101", "Done"]],
                       headers=["Extra", "Duration", "Date", "Employee Code", "Status"])
    f = read_timesheet(p)
    assert f.lines[0].hours == 3 and f.missing_headers == ["Submitted Date"]


# ------------------------------------------------------------ imports
@pytest.mark.django_db
def test_daily_import_confirm_and_comp_off(company, operator, people):
    b = importer.build_daily(company, operator, str(DAILY), "Daily.docx", MON)
    rows = list(b.daily_rows.all())
    assert [r.employee for r in rows] == [people["amarjit"], people["parag"]]
    assert all(r.match_state == "auto" for r in rows)
    importer.confirm(b, operator)
    assert DailyUpdate.objects.count() == 2
    u = DailyUpdate.objects.get(employee=people["amarjit"])
    assert u.team.startswith("Profiling Team 3") and "Making" in u.text
    assert not AttendanceDay.objects.exists()              # attendance is never changed by the daily update
    # same file again: refreshes, no duplicates
    b2 = importer.build_daily(company, operator, str(DAILY), "Daily.docx", MON)
    assert importer.earlier(b2) == b
    importer.confirm(b2, operator)
    assert DailyUpdate.objects.count() == 2


@pytest.mark.django_db
def test_daily_import_on_weekend_proposes_comp_off(company, operator, people, tmp_path):
    import docx
    d = docx.Document()
    for t in ["Amarjit Rani", "Work Done | 05 December 2026", "Making - 6 hours"]:
        d.add_paragraph(t)
    p = tmp_path / "sat.docx"
    d.save(p)
    b = importer.build_daily(company, operator, str(p), "sat.docx", SAT)
    assert any("comp-off" in f["text"] for f in b.daily_rows.get().flags)
    importer.confirm(b, operator)
    c = CompOffCredit.objects.get()
    assert (c.employee, c.date, c.days, c.state, c.sources) == (people["amarjit"], SAT, 1, "pending", "daily update")


@pytest.mark.django_db
def test_timesheet_import_replaces_and_flags_unknown_codes(company, operator, people, tmp_path):
    p = make_timesheet(tmp_path / "t.xlsx", [
        ts_row("Z101", "Amarjit Rani", dt.datetime(2026, 12, 7), 4),
        ts_row("Z101", "Amarjit Rani", dt.datetime(2026, 12, 7), "05:30"),
        ts_row("Z999", "Somebody", dt.datetime(2026, 12, 7), 8),
        ts_row("Z102", "Parag Tiwari", dt.datetime(2026, 12, 5), 3),      # Saturday, under 4.5 h → ½ CO
    ])
    b = importer.build_timesheet(company, operator, str(p), "t.xlsx")
    unknown = b.timesheet_rows.get(code="Z999")
    assert unknown.employee is None and unknown.action == "skip"
    assert any("not in the master" in f["text"] for f in unknown.flags)
    importer.confirm(b, operator)
    assert TimesheetDay.objects.get(employee=people["amarjit"]).hours == Decimal("9.5")
    co = CompOffCredit.objects.get()
    assert co.employee == people["parag"] and co.days == Decimal("0.5")
    # re-import with a different total replaces it (no double counting)
    p2 = make_timesheet(tmp_path / "t2.xlsx", [ts_row("Z101", "Amarjit Rani", dt.datetime(2026, 12, 7), 8)])
    b2 = importer.build_timesheet(company, operator, str(p2), "t2.xlsx")
    assert "will be replaced" in b2.timesheet_rows.get().flags[0]["text"]
    importer.confirm(b2, operator)
    assert TimesheetDay.objects.get(employee=people["amarjit"]).hours == 8
    assert b2.counts["replaced"] == 1


@pytest.mark.django_db
def test_leave_day_with_hours_is_flagged(company, operator, people, tmp_path):
    LeaveType.objects.filter(code="CL").update(has_quota=False)
    mark(operator, people["amarjit"], MON, "CL", check_rights=False)
    p = make_timesheet(tmp_path / "t.xlsx", [ts_row("Z101", "Amarjit Rani", dt.datetime(2026, 12, 7), 4)])
    b = importer.build_timesheet(company, operator, str(p), "t.xlsx")
    assert any(f["level"] == "warn" and "leave" in f["text"] for f in b.timesheet_rows.get().flags)


# ------------------------------------------------------------ comp off
@pytest.mark.django_db
def test_one_credit_per_date_and_largest_value(company, people):
    e = people["amarjit"]
    assert compoff.propose(e, MON, 1, "stand-up") is None                       # working day
    compoff.propose(e, SAT, Decimal("0.5"), "timesheet")
    compoff.propose(e, SAT, 1, "stand-up")
    compoff.propose(e, SAT, Decimal("0.5"), "daily update")
    c = CompOffCredit.objects.get()
    assert c.days == 1 and c.sources == "timesheet, stand-up, daily update"
    Holiday.objects.create(company=company, date=dt.date(2026, 12, 25), name="Christmas")
    h = compoff.propose(e, dt.date(2026, 12, 25), 1, "stand-up")
    assert h.day_kind == "Christmas"


@pytest.mark.django_db
def test_approved_credit_balance_fifo_and_expiry(company, operator, people):
    company.comp_off_expiry_days = 30
    company.save()
    e = people["amarjit"]
    c1 = compoff.propose(e, SAT, 1, "stand-up")
    c2 = compoff.propose(e, SAT + dt.timedelta(days=1), 1, "stand-up")
    compoff.propose(e, SAT + dt.timedelta(days=7), 1, "stand-up")            # stays pending
    compoff.decide(c1, operator, True)
    compoff.decide(c2, operator, True)
    assert c1.expires_on == SAT + dt.timedelta(days=30)
    led = compoff.ledger(company, [e], dt.date(2026, 12, 14))
    assert (led[e.pk].earned, led[e.pk].balance, led[e.pk].pending) == (2, 2, 1)
    mark(operator, e, dt.date(2026, 12, 9), "CO", check_rights=False)          # uses the oldest (c1)
    led = compoff.ledger(company, [e], dt.date(2027, 1, 5))                    # c1 expired 04-01, c2 expires 05-01
    assert led[e.pk].used == 1 and led[e.pk].expired == 0 and led[e.pk].balance == 1
    led = compoff.ledger(company, [e], dt.date(2027, 1, 6))
    assert led[e.pk].expired == 1 and led[e.pk].balance == 0


@pytest.mark.django_db
def test_using_co_without_credit_warns(company, operator, people):
    e = people["amarjit"]
    with pytest.raises(NeedsConfirmation):
        mark(operator, e, MON, "CO", check_rights=False)
    mark(operator, e, MON, "CO", remark="Approved by HR", allow_negative=True, check_rights=False)
    assert compoff.balance_of(e, MON) == -1
    OpeningCompOff.objects.create(company=company, employee=e, fy=2026, as_of=dt.date(2026, 11, 30), earned=3, used=1)
    assert compoff.balance_of(e, MON) == 1


# ------------------------------------------------------------ screens
@pytest.mark.django_db
def test_daily_screens(login, operator, company, people):
    c = login(operator)
    with open(DAILY, "rb") as f:
        r = c.post("/imports/daily/", {"file": SimpleUploadedFile("Daily.docx", f.read()), "file_date": "07-12-2026"})
    assert r.status_code == 302
    page = c.get(r.url).content.decode()
    assert "Amarjit Rani" in page and "Parag Tiwari" in page
    from standup.models import ImportBatch
    b = ImportBatch.objects.get(kind="daily")
    data = {"do": "confirm", "show": "all"}
    for row in b.daily_rows.all():
        data.update({f"act_{row.pk}": "save", f"emp_{row.pk}": str(row.employee_id), f"shown_{row.pk}": str(row.employee_id),
                     f"date_{row.pk}": "07-12-2026"})
    c.post(r.url, data)
    assert DailyUpdate.objects.count() == 2
    assert "imported" in c.get("/?day=07-12-2026").content.decode()


@pytest.mark.django_db
def test_timesheet_screen_pick_employee(login, operator, company, people, tmp_path):
    p = make_timesheet(tmp_path / "t.xlsx", [ts_row("", "Rina M.", dt.datetime(2026, 12, 7), 6)])
    c = login(operator)
    with open(p, "rb") as f:
        r = c.post("/imports/timesheet/", {"file": SimpleUploadedFile("t.xlsx", f.read())})
    from standup.models import ImportBatch
    b = ImportBatch.objects.get(kind="timesheet")
    row = b.timesheet_rows.get()
    assert row.employee is None
    c.post(r.url, {"do": "save", f"act_{row.pk}": "save", f"emp_{row.pk}": "other", f"shown_{row.pk}": "",
                   f"other_{row.pk}": "Z103 · Rina Mittal"})
    row.refresh_from_db()
    assert row.employee == people["rina"] and row.match_state == "picked"


@pytest.mark.django_db
def test_comp_off_approval_screen(login, operator, admin_user, company, people):
    c1 = compoff.propose(people["amarjit"], SAT, 1, "stand-up")
    c2 = compoff.propose(people["parag"], SAT, 1, "stand-up")
    op = login(operator)
    op.post("/comp-off/", {"ids": [c1.pk], "do": "approve"})
    c1.refresh_from_db()
    assert c1.state == "pending"                                  # operator lacks the right
    ad = login(admin_user)
    ad.get("/")
    s = ad.session
    s["company_id"] = company.pk
    s.save()
    ad.post("/comp-off/", {"ids": [c2.pk], "do": "reject", "note": ""})
    c2.refresh_from_db()
    assert c2.state == "pending"                                  # note required to reject
    ad.post("/comp-off/", {"ids": [c1.pk], "do": "approve", f"days_{c1.pk}": "0.5"})
    ad.post("/comp-off/", {"ids": [c2.pk], "do": "reject", "note": "Was a team outing"})
    c1.refresh_from_db()
    c2.refresh_from_db()
    assert (c1.state, c1.days, c2.state) == ("approved", Decimal("0.5"), "rejected")


@pytest.mark.django_db
def test_timesheet_confirm_holds_back_rows_with_red_flags(company, operator, people, tmp_path):
    p = make_timesheet(tmp_path / "t.xlsx", [
        ts_row("Z101", "Amarjit Rani", dt.datetime(2026, 12, 7), 8),
        ts_row("Z102", "Parag Tiwari", dt.datetime(2026, 12, 7), 8),
    ])
    b = importer.build_timesheet(company, operator, str(p), "t.xlsx")
    row = b.timesheet_rows.get(code="Z102")
    row.date = dt.date(2030, 1, 1)                          # a row that cannot be saved (future date)
    row.save()
    assert importer.check(b, operator) == 1
    importer.confirm(b, operator)                           # the good row is saved anyway
    assert b.counts["held"] == 1 and b.counts["saved"] == 1
    assert TimesheetDay.objects.get().employee == people["amarjit"]
    row.refresh_from_db()
    assert row.result.startswith("Held back") and "future" in row.result


@pytest.mark.django_db
def test_daily_update_covering_earlier_days(company, operator, people, tmp_path):
    import docx
    d = docx.Document()
    for t in ["Amarjit Rani", "Work Done | 03 December 2026", "Making 70",
              "02 Dec: made 60 profiles", "For 1st December - QC of 40",
              "Parag Tiwari", "Work Done | 1st to 2nd December 2026", "Data enhancement",
              "Rina Mittal", "Work Done | 03 December 2026", "10 Nov: very old work"]:
        d.add_paragraph(t)
    p = tmp_path / "multi.docx"
    d.save(p)
    dec = lambda x: dt.date(2026, 12, x)  # noqa: E731
    b = importer.build_daily(company, operator, str(p), "multi.docx", dec(3))
    got = sorted((r.name_written, r.date, r.text) for r in b.daily_rows.all())
    assert ("Amarjit Rani", dec(2), "made 60 profiles") in got and ("Amarjit Rani", dec(1), "QC of 40") in got
    assert ("Amarjit Rani", dec(3), "Making 70") in got
    assert {r[1] for r in got if r[0] == "Parag Tiwari"} == {dec(1), dec(2)}
    old = b.daily_rows.get(name_written="Rina Mittal", date=dt.date(2026, 11, 10))
    assert any(f["level"] == "block" and "20 days" in f["text"] for f in old.flags)    # too late to count
    back = b.daily_rows.get(name_written="Amarjit Rani", date=dec(1))
    assert any("accepted" in f["text"] for f in back.flags)
    # an update that already existed for 2 Dec keeps its text; the later part is added to it
    DailyUpdate.objects.create(company=company, employee=people["amarjit"], date=dec(2), text="Morning QC")
    importer.confirm(b, operator)
    assert b.counts["held"] == 1                                  # Rina's 10 Nov part
    two = DailyUpdate.objects.get(employee=people["amarjit"], date=dec(2)).text
    assert two.startswith("Morning QC") and "made 60 profiles" in two
    assert DailyUpdate.objects.filter(employee=people["amarjit"]).count() == 3
