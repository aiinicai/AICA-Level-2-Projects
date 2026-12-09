"""The stand-up screens, driven the way an operator uses them."""
import datetime as dt

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from attendance.models import AttendanceDay
from standup.models import Discrepancy, ExceptionCase, ImportBatch, StandupRow

from .test_standup_import import SAMPLE, master  # noqa: F401  (fixture)

DEC1 = dt.date(2026, 12, 1)


def upload(client, path=SAMPLE, date="01-12-2026"):
    with open(path, "rb") as f:
        return client.post("/imports/standup/", {"file": SimpleUploadedFile("Standup_Pointers.docx", f.read()),
                                                 "file_date": date})


def review_form(batch, **over):
    """The review form as the browser would post it, with per-row overrides {row_pk: {field: value}}."""
    data = {"do": "save", "show": "all", "reason": ""}
    for p in batch.posts.all():
        data[f"date_{p.pk}"] = p.date.strftime("%d-%m-%Y")
        if p.date_confirmed:
            data[f"dateok_{p.pk}"] = "on"
        for r in p.rows.all():
            data[f"emp_{r.pk}"] = str(r.employee_id or "")
            data[f"st1_{r.pk}"] = r.first_half
            data[f"st2_{r.pk}"] = "" if r.first_half == r.second_half else r.second_half
            data[f"act_{r.pk}"] = r.action
    data.update(over)
    return data


@pytest.mark.django_db
def test_operator_imports_reviews_and_confirms(login, operator, company, master):  # noqa: F811
    c = login(operator)
    r = upload(c)
    batch = ImportBatch.objects.get()
    assert r.status_code == 302 and r.url == f"/imports/standup/{batch.pk}/"
    page = c.get(r.url)
    assert page.status_code == 200
    html = page.content.decode()
    assert "Gunashree BV" in html and "far from the file date" in html and "self-post" in html

    # operator: fix the October date, skip every unmatched line, pick Deepak Sharma for "Prakash" … then confirm
    gp = batch.posts.get(poster="Gunashree BV")
    over = {f"date_{gp.pk}": "01-12-2026", f"dateok_{gp.pk}": "on"}
    data = review_form(batch, **over)
    c.post(r.url, data)
    batch.refresh_from_db()
    data = review_form(batch)                  # the page reloads after Save: fresh form
    for row in StandupRow.objects.filter(post__batch=batch, employee=None):
        data[f"act_{row.pk}"] = "skip"
    raina = batch.posts.get(poster="Raina Melisha Goveas")
    for row in raina.rows.all():
        data[f"act_{row.pk}"] = "skip"
    data["do"] = "confirm"
    resp = c.post(r.url, data, follow=True)
    batch.refresh_from_db()
    assert batch.state == ImportBatch.CONFIRMED, [str(m) for m in resp.context["messages"]]
    assert AttendanceDay.objects.get(employee=master["sakshi"], date=DEC1).label == "EL"
    # the review page is now read-only and shows results
    assert "Saved" in c.get(r.url).content.decode()
    # the grid's side panel shows the stand-up line
    cell = c.get(f"/attendance/cell/{master['sakshi'].pk}/2026-12-01/").content.decode()
    assert "Rudra Rej" in cell and "Earned Leave" in cell


@pytest.mark.django_db
def test_operator_picks_other_employee_and_changes_status(login, operator, company, master):  # noqa: F811
    c = login(operator)
    upload(c)
    batch = ImportBatch.objects.get()
    row = StandupRow.objects.get(post__batch=batch, post__poster="Rishabh Pandey", name_written="Rishabh")
    data = review_form(batch, **{f"emp_{row.pk}": "other", f"other_{row.pk}": "Z031 · Rishabh Garg",
                                 f"st1_{row.pk}": "CL", f"st2_{row.pk}": "P"})
    c.post(f"/imports/standup/{batch.pk}/", data)
    row.refresh_from_db()
    assert row.employee == master["rishabh"] and row.match_state == "picked" and row.label == "CL/P"


@pytest.mark.django_db
def test_viewer_cannot_import(login, viewer, company):
    c = login(viewer)
    r = upload(c)
    assert r.status_code == 200 and not ImportBatch.objects.exists()
    assert "do not have the right" in r.content.decode()


@pytest.mark.django_db
def test_cancel_import(login, operator, company, master):  # noqa: F811
    c = login(operator)
    upload(c)
    batch = ImportBatch.objects.get()
    c.post(f"/imports/standup/{batch.pk}/", {"do": "cancel"})
    batch.refresh_from_db()
    assert batch.state == "cancelled" and not AttendanceDay.objects.exists()


@pytest.mark.django_db
def test_exceptions_screen(login, operator, company, master):  # noqa: F811
    d = dt.date(2026, 12, 3)
    AttendanceDay.objects.create(company=company, employee=master["sakshi"], date=d, first_half="EX", second_half="EX",
                                 chat_text="On Leave")
    ExceptionCase.objects.create(company=company, employee=master["sakshi"], date=d, chat_text="On Leave", why="Leave without a type")
    c = login(operator)
    assert "On Leave" in c.get("/attendance/exceptions/").content.decode()
    c.post("/attendance/exceptions/", {"employee": master["sakshi"].pk, "date": "2026-12-03", "first": "CL", "second": "",
                                       "remark": "Confirmed casual leave on phone"})
    assert AttendanceDay.objects.get(employee=master["sakshi"], date=d).label == "CL"
    case = ExceptionCase.objects.get()
    assert case.state == "resolved" and case.final_label == "CL"
    assert "Confirmed casual leave" in c.get("/attendance/exceptions/?state=resolved").content.decode()


@pytest.mark.django_db
def test_discrepancy_apply_and_dismiss(login, operator, company, master):  # noqa: F811
    d = dt.date(2026, 12, 2)
    AttendanceDay.objects.create(company=company, employee=master["aaysha"], date=d, first_half="P", second_half="P")
    x1 = Discrepancy.objects.create(company=company, employee=master["aaysha"], date=d, stored_label="P",
                                    chat_first="EL", chat_second="EL", chat_text="Yesterday was on EL")
    x2 = Discrepancy.objects.create(company=company, employee=master["palak"], date=d, stored_label="",
                                    chat_first="P", chat_second="P")
    c = login(operator)
    c.post("/attendance/discrepancies/", {"ids": [x1.pk], "do": "apply", "note": ""})
    assert AttendanceDay.objects.get(employee=master["aaysha"], date=d).label == "EL"
    c.post("/attendance/discrepancies/", {"ids": [x2.pk], "do": "dismiss", "note": ""})
    x2.refresh_from_db()
    assert x2.state == "pending"                                  # a note is required to dismiss
    c.post("/attendance/discrepancies/", {"ids": [x2.pk], "do": "dismiss", "note": "Was on client visit; marked separately"})
    x1.refresh_from_db()
    x2.refresh_from_db()
    assert (x1.state, x2.state) == ("applied", "dismissed")


@pytest.mark.django_db
def test_unmarked_page(login, operator, company, master):  # noqa: F811
    AttendanceDay.objects.create(company=company, employee=master["aaysha"], date=DEC1, first_half="P", second_half="P")
    html = login(operator).get("/attendance/unmarked/?start=01-12-2026").content.decode()
    assert "Sakshi Gupta" in html and "Aaysha Khan" not in html and "Naveen Rawat" not in html   # left in November
