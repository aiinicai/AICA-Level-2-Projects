"""Name matching (same names, poster and project context, learnt names) and the import → review → confirm flow."""
import datetime as dt
from pathlib import Path

import docx
import pytest

from attendance.models import AttendanceDay
from masters.models import Employee, Project, Team
from standup import importer
from standup.matching import Matcher, key, same_person_name, tokens
from standup.models import Discrepancy, ExceptionCase, ImportBatch, PosterAlias, StandupRow

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "Standup_Pointers.docx"
DEC1 = dt.date(2026, 12, 1)


@pytest.fixture
def master(company):
    """A small master that reproduces the hard cases: two 'Deepa Kumar's, a third Deepa, Md/Mohammed."""
    polaris = Project.objects.create(company=company, name="Polaris Connect")
    sigma = Project.objects.create(company=company, name="SIGMA")
    t1 = Team.objects.create(company=company, name="Profiling Team 1", project=polaris)
    t3 = Team.objects.create(company=company, name="Profiling Team 3", project=polaris)

    def emp(eid, name, tl=None, rm=None, project=polaris, team=None, **kw):
        return Employee.objects.create(company=company, employee_id=eid, name=name, team_leader=tl, reporting_manager=rm,
                                       project=project, team=team, date_of_joining=dt.date(2024, 1, 1), **kw)

    m = {}
    m["guna"] = emp("Z001", "Gopal BV", team=t1)
    m["ruchi"] = emp("Z002", "Ruchi Prasad Rekha", team=t3)
    m["yamini"] = emp("Z003", "Yamini Verma", project=sigma)
    m["vijay"] = emp("Z004", "Vijay Thakur", project=sigma)
    m["payal"] = emp("Z005", "Payal Kumar", project=None)
    m["deepa1"] = emp("Z010", "Deepa Kumar", tl=m["guna"], team=t1)
    m["deepa2"] = emp("Z011", "Deepa Kumar", tl=m["yamini"], rm=m["vijay"], project=sigma)
    m["deepa3"] = emp("Z012", "Deepa Sharma", tl=m["payal"], project=None)
    m["abhay"] = emp("Z020", "Abhay Khan", tl=m["ruchi"], team=t3)
    m["sagar"] = emp("Z021", "Sagar Gupta", tl=m["ruchi"], team=t3)
    m["palash"] = emp("Z022", "Palash Srivastava", tl=m["ruchi"], team=t3)
    m["mohinia"] = emp("Z030", "Mohammed Mohinia", project=None)
    m["riddhima"] = emp("Z031", "Riddhima Garg", project=polaris)
    m["shirish"] = emp("Z032", "Shirish Verma", tl=m["guna"], team=t1)
    m["left"] = emp("Z040", "Naveena Rawat", tl=m["guna"], team=t1, last_working_day=dt.date(2026, 11, 15), status="Inactive")
    return m


# ------------------------------------------------------------ matching
def test_tokens_and_names():
    assert tokens("Gopal B V") == ["gopal", "bv"] == tokens("Gopal BV")
    assert tokens("Md. Mohinia") == ["mohd", "mohinia"] == tokens("Mohammed Mohinia")
    assert same_person_name("Ruchi Rekha", "Ruchi Prasad Rekha")
    assert not same_person_name("Ruchi Rekha", "Ruchi Singh")


@pytest.mark.django_db
def test_same_first_name_resolved_by_team_leader(company, master):
    m = Matcher(company)
    r = m.match("Deepa", poster="Gopal BV  ", project="Polaris Connect - Profiling Team 1", date=DEC1)
    assert r.state == "auto" and r.employee == master["deepa1"], r.why
    assert "team leader" in r.why
    r = m.match("Deepa", poster="Payal Kumar", project="", date=DEC1)
    assert r.employee == master["deepa3"]


@pytest.mark.django_db
def test_same_full_name_resolved_by_poster_and_manager(company, master):
    m = Matcher(company)
    assert m.match("Deepa Kumar", poster="Yamini Verma", project="SIGMA", date=DEC1).employee == master["deepa2"]
    assert m.match("Deepa Kumar", poster="Vijay Thakur", project="", date=DEC1).employee == master["deepa2"]   # RM
    r = m.match("Deepa Kumar", poster="Somebody Else", project="", date=DEC1)
    assert r.state == "choose" and {c.employee for c in r.candidates[:2]} == {master["deepa1"], master["deepa2"]}


@pytest.mark.django_db
def test_written_variants(company, master):
    m = Matcher(company)
    assert m.match("Md Mohinia", poster="Mohini Bala", project="Project Cobalt", date=DEC1).employee == master["mohinia"]
    assert m.match("Riddhima Garg Vidya", poster="Riddhima Garg", project="", date=DEC1).employee == master["riddhima"]
    assert m.match("Gopal B V", poster="Gopal BV", project="", date=DEC1).employee == master["guna"]
    assert m.match("Palash Shrivastava", poster="Ruchi Rekha", project="", date=DEC1).employee == master["palash"]  # spelling
    assert m.match("Totally Unknown", poster="Ruchi Rekha", project="", date=DEC1).state == "unmatched"


@pytest.mark.django_db
def test_person_who_left_is_not_auto_matched(company, master):
    r = Matcher(company).match("Naveena Rawat", poster="Gopal BV", project="", date=DEC1)
    assert r.state == "choose" and r.candidates[0].employee == master["left"]
    assert "not on the rolls that day" in r.candidates[0].why
    assert Matcher(company).match("Naveena Rawat", poster="Gopal BV", project="", date=dt.date(2026, 10, 1)).state == "auto"


@pytest.mark.django_db
def test_teammates_break_ties(company, master):
    """A poster with no link to either Deepa Kumar, but the post lists Deepa 1's teammates."""
    m = Matcher(company)
    res = m.match_post(["Deepa Kumar", "Shirish Verma"], poster="Someone New", project="", date=DEC1)
    assert res[1].employee == master["shirish"]
    assert res[0].candidates[0].employee == master["deepa1"]


@pytest.mark.django_db
def test_learnt_name_for_poster(company, master):
    m = Matcher(company)
    assert m.match("Deepa", poster="New Lead", project="", date=DEC1).state == "choose"
    PosterAlias.objects.create(company=company, poster_key=key("New Lead"), project_key="", alias_key=key("Deepa"),
                               employee=master["deepa3"])
    r = Matcher(company).match("Deepa", poster="New Lead", project="", date=DEC1)
    assert r.state == "auto" and r.employee == master["deepa3"]
    # another poster is not affected
    assert Matcher(company).match("Deepa", poster="Other Lead", project="", date=DEC1).state == "choose"


# ------------------------------------------------------------ import flow on the real sample
def _skip_open_rows(batch):
    """Operator's job in the test: skip what cannot be matched; fix the October date."""
    StandupRow.objects.filter(post__batch=batch, employee=None).update(action=StandupRow.SKIP)
    p = batch.posts.get(poster="Gopal BV")
    p.date, p.date_confirmed = DEC1, True
    p.save()
    importer.rematch_post(p)
    StandupRow.objects.filter(post=p, employee=None).update(action=StandupRow.SKIP)
    radha = batch.posts.get(poster="Radha Mehul Ghanshyam")
    radha.rows.update(action=StandupRow.SKIP)


@pytest.mark.django_db
def test_sample_import_review_and_confirm(company, master, admin_user):
    batch = importer.build(company, admin_user, SAMPLE, "Standup_Pointers.docx", DEC1)
    assert batch.counts["posts"] == 62 and batch.counts["rows"] == 365
    gp = batch.posts.get(poster="Gopal BV")
    assert any("far from the file date" in f for f in gp.flags)
    # Alok Aarav's 30 Nov post is before tracking starts: skipped by default
    assert set(batch.posts.get(poster="Alok Aarav", date=dt.date(2026, 11, 30)).rows.values_list("action", flat=True)) == {"skip"}
    deepa = gp.rows.get(name_written="Deepa")
    assert deepa.employee == master["deepa1"] and deepa.match_state == "auto"
    # the operator corrects the wrong October date, and leaves the unmatched rows open
    p = batch.posts.get(poster="Gopal BV")
    p.date, p.date_confirmed = DEC1, True
    p.save()
    importer.rematch_post(p)
    open_rows = importer.check(batch, admin_user)
    assert open_rows > 0
    # confirm anyway: every OK row is saved, the open rows are held back (not refused any more)
    importer.confirm(batch, admin_user)
    batch.refresh_from_db()
    assert batch.state == ImportBatch.CONFIRMED and batch.archived_path
    assert batch.counts["held"] == open_rows
    held = StandupRow.objects.filter(post__batch=batch, result__startswith="Held back")
    assert held.count() == open_rows and all(r.employee is None or not r.employee.is_active_on(r.post.date)
                                             or "Held back" in r.result for r in held)
    got = {(a.employee.employee_id, a.date): a.label for a in AttendanceDay.objects.all()}
    assert got[("Z021", DEC1)] == "EL"                  # Sagar Gupta: Today is on Earned Leave
    assert got[("Z020", DEC1)] == "P"
    assert got[("Z010", DEC1)] == "P"                   # Gopal's Deepa
    a = AttendanceDay.objects.get(employee=master["sagar"], date=DEC1)
    assert a.source == "standup" and "Ruchi Rekha" in a.chat_text and "Earned Leave" in a.chat_text

    # importing the same file again: recognised, and nothing would change
    again = importer.build(company, admin_user, SAMPLE, "Standup_Pointers.docx", DEC1)
    assert importer.earlier_import(company, again.file_hash, exclude_pk=again.pk) == batch
    row = StandupRow.objects.get(post__batch=again, post__poster="Ruchi Rekha", name_written="Sagar Gupta")
    assert any("Already saved" in f["text"] for f in row.flags)


def make_docx(path, poster, lines):
    d = docx.Document()
    d.add_paragraph("")
    p = d.add_paragraph()
    p.add_run(poster).bold = True
    d.add_paragraph("\n".join(lines))
    d.save(path)
    return path


@pytest.mark.django_db
def test_exceptions_discrepancies_conflicts_and_learning(tmp_path, company, master, admin_user):
    d2, d3 = dt.date(2026, 12, 2), dt.date(2026, 12, 3)
    AttendanceDay.objects.create(company=company, employee=master["abhay"], date=d2, first_half="P", second_half="P")
    AttendanceDay.objects.create(company=company, employee=master["palash"], date=d3, first_half="CL", second_half="CL")
    path = make_docx(tmp_path / "s.docx", "Ruchi Rekha", [
        "Stand Up Pointers - 03 December 2026 (Zoom Call)",
        "Polaris Connect : Profiling Team 3 (12X Monitoring)",
        "Abhay Khan - Yesterday was on EL. Today's target is 70.",
        "Sagar Gupta - On Leave",
        "Palash Srivastava - Yesterday did 70 QC. Today's target is 70.",
        "Deepa - Yesterday did 5. Today's target is 10.",
    ])
    batch = importer.build(company, admin_user, path, "s.docx", d3)
    rows = {r.name_written: r for r in StandupRow.objects.filter(post__batch=batch)}
    assert any("discrepancy" in f["text"] for f in rows["Abhay Khan"].flags)
    assert any("Stored as CL" in f["text"] for f in rows["Palash Srivastava"].flags)
    assert rows["Sagar Gupta"].label == "EX"
    assert rows["Deepa"].match_state == "choose"        # Ruchi leads no Deepa
    # the operator picks Deepa Sharma
    r = rows["Deepa"]
    r.employee, r.match_state = master["deepa3"], StandupRow.PICKED
    r.save()
    importer.confirm(batch, admin_user)

    assert AttendanceDay.objects.get(employee=master["palash"], date=d3).label == "CL"   # stored value kept
    assert AttendanceDay.objects.get(employee=master["sagar"], date=d3).label == "EX"
    ex = ExceptionCase.objects.get(employee=master["sagar"], date=d3)
    assert ex.state == "open" and ex.chat_text == "On Leave"
    disc = Discrepancy.objects.get(employee=master["abhay"])
    assert (disc.date, disc.stored_label, disc.chat_label) == (d2, "P", "EL")
    pa = PosterAlias.objects.get(alias_key="deepa")
    assert pa.employee == master["deepa3"] and pa.poster_key == "ruchi rekha"
    # next time, Ruchi's "Deepa" is matched automatically
    assert Matcher(company).match("Deepa", poster="Ruchi Rekha", project="", date=d3).employee == master["deepa3"]


@pytest.mark.django_db
def test_conflicting_posts_for_same_person_block(tmp_path, company, master, admin_user):
    path = tmp_path / "two.docx"
    d = docx.Document()
    for poster, line in (("Ruchi Rekha", "Abhay Khan - Today's target is 70."), ("Gopal BV", "Abhay Khan - On Earned Leave")):
        d.add_paragraph("")
        d.add_paragraph().add_run(poster).bold = True
        d.add_paragraph("Stand Up Pointers - 03 December 2026\n" + line)
    d.save(path)
    batch = importer.build(company, admin_user, path, "two.docx", dt.date(2026, 12, 3))
    assert importer.check(batch, admin_user) == 1
    second = StandupRow.objects.get(post__batch=batch, post__poster="Gopal BV")
    assert any("Skip one of them" in f["text"] for f in second.flags)
    second.action = StandupRow.SKIP
    second.save()
    assert importer.check(batch, admin_user) == 0


@pytest.mark.django_db
def test_file_date_left_at_today_is_corrected_and_confirm_holds_back_open_rows(tmp_path, company, master, admin_user):
    d3 = dt.date(2026, 12, 3)
    assert importer.better_file_date([d3, d3, None], d3 + dt.timedelta(days=5))[0] == d3
    assert importer.better_file_date([d3], d3 + dt.timedelta(days=1)) == (d3 + dt.timedelta(days=1), "")
    path = make_docx(tmp_path / "s.docx", "Ruchi Rekha", [
        "Stand Up Pointers - 03 December 2026 (Zoom Call)",
        "Polaris Connect : Profiling Team 3 (12X Monitoring)",
        "Abhay Khan - Yesterday did 70 QC. Today's target is 70.",
        "Qwerty Zxcvb - Yesterday did 10. Today's target is 10.",
    ])
    # the operator left the file date at a later day: the post date wins, nothing is blocked for the date
    batch = importer.build(company, admin_user, path, "s.docx", d3 + dt.timedelta(days=5))
    assert batch.file_date == d3 and "03-12-2026" in batch.counts["file_date_note"]
    rows = {r.name_written: r for r in StandupRow.objects.filter(post__batch=batch)}
    assert not [f for f in rows["Abhay Khan"].flags if f["level"] == "block"]
    assert importer.check(batch, admin_user) == 1            # only the unknown name is still open

    importer.confirm(batch, admin_user)                       # not refused: the OK row is saved
    batch.refresh_from_db()
    assert batch.counts["held"] == 1 and batch.counts["saved"] == 1
    assert AttendanceDay.objects.get(employee=master["abhay"], date=d3).label == "P"
    assert StandupRow.objects.get(post__batch=batch, name_written="Qwerty Zxcvb").result.startswith("Held back")

    # import the same file again and fix the held row: the saved row shows no change
    again = importer.build(company, admin_user, path, "s.docx", d3)
    r = StandupRow.objects.get(post__batch=again, name_written="Qwerty Zxcvb")
    r.employee, r.match_state = master["palash"], StandupRow.PICKED
    r.save()
    importer.confirm(again, admin_user)
    again.refresh_from_db()
    assert again.counts["held"] == 0 and again.counts["saved"] == 1 and again.counts["unchanged"] == 1
    assert AttendanceDay.objects.filter(date=d3).count() == 2
