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
    """A small master that reproduces the hard cases: two 'Deepak Kumar's, a third Deepak, Md/Mohammed."""
    pep = Project.objects.create(company=company, name="PEP Connect")
    satoc = Project.objects.create(company=company, name="SATOC")
    t1 = Team.objects.create(company=company, name="Profiling Team 1", project=pep)
    t3 = Team.objects.create(company=company, name="Profiling Team 3", project=pep)

    def emp(eid, name, tl=None, rm=None, project=pep, team=None, **kw):
        return Employee.objects.create(company=company, employee_id=eid, name=name, team_leader=tl, reporting_manager=rm,
                                       project=project, team=team, date_of_joining=dt.date(2024, 1, 1), **kw)

    m = {}
    m["guna"] = emp("Z001", "Gunashree BV", team=t1)
    m["rudra"] = emp("Z002", "Rudra Prasad Rej", team=t3)
    m["yash"] = emp("Z003", "Yash Verma", project=satoc)
    m["vishal"] = emp("Z004", "Vishal Thakur", project=satoc)
    m["prakash"] = emp("Z005", "Prakash Kumar", project=None)
    m["deepak1"] = emp("Z010", "Deepak Kumar", tl=m["guna"], team=t1)
    m["deepak2"] = emp("Z011", "Deepak Kumar", tl=m["yash"], rm=m["vishal"], project=satoc)
    m["deepak3"] = emp("Z012", "Deepak Sharma", tl=m["prakash"], project=None)
    m["aaysha"] = emp("Z020", "Aaysha Khan", tl=m["rudra"], team=t3)
    m["sakshi"] = emp("Z021", "Sakshi Gupta", tl=m["rudra"], team=t3)
    m["palak"] = emp("Z022", "Palak Srivastava", tl=m["rudra"], team=t3)
    m["mohsin"] = emp("Z030", "Mohammed Mohsin", project=None)
    m["rishabh"] = emp("Z031", "Rishabh Garg", project=pep)
    m["shivangi"] = emp("Z032", "Shivangi Verma", tl=m["guna"], team=t1)
    m["left"] = emp("Z040", "Naveen Rawat", tl=m["guna"], team=t1, last_working_day=dt.date(2026, 11, 15), status="Inactive")
    return m


# ------------------------------------------------------------ matching
def test_tokens_and_names():
    assert tokens("Gunashree B V") == ["gunashree", "bv"] == tokens("Gunashree BV")
    assert tokens("Md. Mohsin") == ["mohd", "mohsin"] == tokens("Mohammed Mohsin")
    assert same_person_name("Rudra Rej", "Rudra Prasad Rej")
    assert not same_person_name("Rudra Rej", "Rudra Singh")


@pytest.mark.django_db
def test_same_first_name_resolved_by_team_leader(company, master):
    m = Matcher(company)
    r = m.match("Deepak", poster="Gunashree BV  ", project="PEP Connect - Profiling Team 1", date=DEC1)
    assert r.state == "auto" and r.employee == master["deepak1"], r.why
    assert "team leader" in r.why
    r = m.match("Deepak", poster="Prakash Kumar", project="", date=DEC1)
    assert r.employee == master["deepak3"]


@pytest.mark.django_db
def test_same_full_name_resolved_by_poster_and_manager(company, master):
    m = Matcher(company)
    assert m.match("Deepak Kumar", poster="Yash Verma", project="SATOC", date=DEC1).employee == master["deepak2"]
    assert m.match("Deepak Kumar", poster="Vishal Thakur", project="", date=DEC1).employee == master["deepak2"]   # RM
    r = m.match("Deepak Kumar", poster="Somebody Else", project="", date=DEC1)
    assert r.state == "choose" and {c.employee for c in r.candidates[:2]} == {master["deepak1"], master["deepak2"]}


@pytest.mark.django_db
def test_written_variants(company, master):
    m = Matcher(company)
    assert m.match("Md Mohsin", poster="Mohit Berry", project="Project Crypto", date=DEC1).employee == master["mohsin"]
    assert m.match("Rishabh Garg Vinod", poster="Rishabh Garg", project="", date=DEC1).employee == master["rishabh"]
    assert m.match("Gunashree B V", poster="Gunashree BV", project="", date=DEC1).employee == master["guna"]
    assert m.match("Palak Shrivastava", poster="Rudra Rej", project="", date=DEC1).employee == master["palak"]  # spelling
    assert m.match("Totally Unknown", poster="Rudra Rej", project="", date=DEC1).state == "unmatched"


@pytest.mark.django_db
def test_person_who_left_is_not_auto_matched(company, master):
    r = Matcher(company).match("Naveen Rawat", poster="Gunashree BV", project="", date=DEC1)
    assert r.state == "choose" and r.candidates[0].employee == master["left"]
    assert "not on the rolls that day" in r.candidates[0].why
    assert Matcher(company).match("Naveen Rawat", poster="Gunashree BV", project="", date=dt.date(2026, 10, 1)).state == "auto"


@pytest.mark.django_db
def test_teammates_break_ties(company, master):
    """A poster with no link to either Deepak Kumar, but the post lists Deepak 1's teammates."""
    m = Matcher(company)
    res = m.match_post(["Deepak Kumar", "Shivangi Verma"], poster="Someone New", project="", date=DEC1)
    assert res[1].employee == master["shivangi"]
    assert res[0].candidates[0].employee == master["deepak1"]


@pytest.mark.django_db
def test_learnt_name_for_poster(company, master):
    m = Matcher(company)
    assert m.match("Deepak", poster="New Lead", project="", date=DEC1).state == "choose"
    PosterAlias.objects.create(company=company, poster_key=key("New Lead"), project_key="", alias_key=key("Deepak"),
                               employee=master["deepak3"])
    r = Matcher(company).match("Deepak", poster="New Lead", project="", date=DEC1)
    assert r.state == "auto" and r.employee == master["deepak3"]
    # another poster is not affected
    assert Matcher(company).match("Deepak", poster="Other Lead", project="", date=DEC1).state == "choose"


# ------------------------------------------------------------ import flow on the real sample
def _skip_open_rows(batch):
    """Operator's job in the test: skip what cannot be matched; fix the October date."""
    StandupRow.objects.filter(post__batch=batch, employee=None).update(action=StandupRow.SKIP)
    p = batch.posts.get(poster="Gunashree BV")
    p.date, p.date_confirmed = DEC1, True
    p.save()
    importer.rematch_post(p)
    StandupRow.objects.filter(post=p, employee=None).update(action=StandupRow.SKIP)
    raina = batch.posts.get(poster="Raina Melisha Goveas")
    raina.rows.update(action=StandupRow.SKIP)


@pytest.mark.django_db
def test_sample_import_review_and_confirm(company, master, admin_user):
    batch = importer.build(company, admin_user, SAMPLE, "Standup_Pointers.docx", DEC1)
    assert batch.counts["posts"] == 62 and batch.counts["rows"] == 365
    gp = batch.posts.get(poster="Gunashree BV")
    assert any("far from the file date" in f for f in gp.flags)
    # Ana Aadil's 30 Nov post is before tracking starts: skipped by default
    assert set(batch.posts.get(poster="Ana Aadil", date=dt.date(2026, 11, 30)).rows.values_list("action", flat=True)) == {"skip"}
    deepak = gp.rows.get(name_written="Deepak")
    assert deepak.employee == master["deepak1"] and deepak.match_state == "auto"
    # the operator corrects the wrong October date, and leaves the unmatched rows open
    p = batch.posts.get(poster="Gunashree BV")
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
    assert got[("Z021", DEC1)] == "EL"                  # Sakshi Gupta: Today is on Earned Leave
    assert got[("Z020", DEC1)] == "P"
    assert got[("Z010", DEC1)] == "P"                   # Gunashree's Deepak
    a = AttendanceDay.objects.get(employee=master["sakshi"], date=DEC1)
    assert a.source == "standup" and "Rudra Rej" in a.chat_text and "Earned Leave" in a.chat_text

    # importing the same file again: recognised, and nothing would change
    again = importer.build(company, admin_user, SAMPLE, "Standup_Pointers.docx", DEC1)
    assert importer.earlier_import(company, again.file_hash, exclude_pk=again.pk) == batch
    row = StandupRow.objects.get(post__batch=again, post__poster="Rudra Rej", name_written="Sakshi Gupta")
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
    AttendanceDay.objects.create(company=company, employee=master["aaysha"], date=d2, first_half="P", second_half="P")
    AttendanceDay.objects.create(company=company, employee=master["palak"], date=d3, first_half="CL", second_half="CL")
    path = make_docx(tmp_path / "s.docx", "Rudra Rej", [
        "Stand Up Pointers - 03 December 2026 (Zoom Call)",
        "PEP Connect : Profiling Team 3 (12X Monitoring)",
        "Aaysha Khan - Yesterday was on EL. Today's target is 70.",
        "Sakshi Gupta - On Leave",
        "Palak Srivastava - Yesterday did 70 QC. Today's target is 70.",
        "Deepak - Yesterday did 5. Today's target is 10.",
    ])
    batch = importer.build(company, admin_user, path, "s.docx", d3)
    rows = {r.name_written: r for r in StandupRow.objects.filter(post__batch=batch)}
    assert any("discrepancy" in f["text"] for f in rows["Aaysha Khan"].flags)
    assert any("Stored as CL" in f["text"] for f in rows["Palak Srivastava"].flags)
    assert rows["Sakshi Gupta"].label == "EX"
    assert rows["Deepak"].match_state == "choose"        # Rudra leads no Deepak
    # the operator picks Deepak Sharma
    r = rows["Deepak"]
    r.employee, r.match_state = master["deepak3"], StandupRow.PICKED
    r.save()
    importer.confirm(batch, admin_user)

    assert AttendanceDay.objects.get(employee=master["palak"], date=d3).label == "CL"   # stored value kept
    assert AttendanceDay.objects.get(employee=master["sakshi"], date=d3).label == "EX"
    ex = ExceptionCase.objects.get(employee=master["sakshi"], date=d3)
    assert ex.state == "open" and ex.chat_text == "On Leave"
    disc = Discrepancy.objects.get(employee=master["aaysha"])
    assert (disc.date, disc.stored_label, disc.chat_label) == (d2, "P", "EL")
    pa = PosterAlias.objects.get(alias_key="deepak")
    assert pa.employee == master["deepak3"] and pa.poster_key == "rudra rej"
    # next time, Rudra's "Deepak" is matched automatically
    assert Matcher(company).match("Deepak", poster="Rudra Rej", project="", date=d3).employee == master["deepak3"]


@pytest.mark.django_db
def test_conflicting_posts_for_same_person_block(tmp_path, company, master, admin_user):
    path = tmp_path / "two.docx"
    d = docx.Document()
    for poster, line in (("Rudra Rej", "Aaysha Khan - Today's target is 70."), ("Gunashree BV", "Aaysha Khan - On Earned Leave")):
        d.add_paragraph("")
        d.add_paragraph().add_run(poster).bold = True
        d.add_paragraph("Stand Up Pointers - 03 December 2026\n" + line)
    d.save(path)
    batch = importer.build(company, admin_user, path, "two.docx", dt.date(2026, 12, 3))
    assert importer.check(batch, admin_user) == 1
    second = StandupRow.objects.get(post__batch=batch, post__poster="Gunashree BV")
    assert any("Skip one of them" in f["text"] for f in second.flags)
    second.action = StandupRow.SKIP
    second.save()
    assert importer.check(batch, admin_user) == 0


@pytest.mark.django_db
def test_file_date_left_at_today_is_corrected_and_confirm_holds_back_open_rows(tmp_path, company, master, admin_user):
    d3 = dt.date(2026, 12, 3)
    assert importer.better_file_date([d3, d3, None], d3 + dt.timedelta(days=5))[0] == d3
    assert importer.better_file_date([d3], d3 + dt.timedelta(days=1)) == (d3 + dt.timedelta(days=1), "")
    path = make_docx(tmp_path / "s.docx", "Rudra Rej", [
        "Stand Up Pointers - 03 December 2026 (Zoom Call)",
        "PEP Connect : Profiling Team 3 (12X Monitoring)",
        "Aaysha Khan - Yesterday did 70 QC. Today's target is 70.",
        "Qwerty Zxcvb - Yesterday did 10. Today's target is 10.",
    ])
    # the operator left the file date at a later day: the post date wins, nothing is blocked for the date
    batch = importer.build(company, admin_user, path, "s.docx", d3 + dt.timedelta(days=5))
    assert batch.file_date == d3 and "03-12-2026" in batch.counts["file_date_note"]
    rows = {r.name_written: r for r in StandupRow.objects.filter(post__batch=batch)}
    assert not [f for f in rows["Aaysha Khan"].flags if f["level"] == "block"]
    assert importer.check(batch, admin_user) == 1            # only the unknown name is still open

    importer.confirm(batch, admin_user)                       # not refused: the OK row is saved
    batch.refresh_from_db()
    assert batch.counts["held"] == 1 and batch.counts["saved"] == 1
    assert AttendanceDay.objects.get(employee=master["aaysha"], date=d3).label == "P"
    assert StandupRow.objects.get(post__batch=batch, name_written="Qwerty Zxcvb").result.startswith("Held back")

    # import the same file again and fix the held row: the saved row shows no change
    again = importer.build(company, admin_user, path, "s.docx", d3)
    r = StandupRow.objects.get(post__batch=again, name_written="Qwerty Zxcvb")
    r.employee, r.match_state = master["palak"], StandupRow.PICKED
    r.save()
    importer.confirm(again, admin_user)
    again.refresh_from_db()
    assert again.counts["held"] == 0 and again.counts["saved"] == 1 and again.counts["unchanged"] == 1
    assert AttendanceDay.objects.filter(date=d3).count() == 2
