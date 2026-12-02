import io
from datetime import date, timedelta

from openpyxl import load_workbook

H = date.today()
iso = lambda d: d.isoformat()


def setup(client):
    client.post("/api/members", json={"name": "Rahul", "gender": "Male", "age": 14, "role": "Son"})
    client.post("/api/members", json={"name": "Mom", "gender": "Female", "age": 40, "role": "Mother"})
    start = iso(H - timedelta(days=10))
    client.post("/api/tasks", json={"member_id": 1, "title": "Homework", "session": "evening", "must_do": True, "start_date": start})
    client.post("/api/tasks", json={"member_id": 1, "title": "Read book", "session": "evening", "must_do": False,
                                    "start_date": start, "freq_type": "weekly", "freq_days": "0,1,2,3,4,5,6"})
    client.post("/api/tasks", json={"member_id": 2, "title": "Yoga <b>&", "session": "morning", "must_do": True, "start_date": start})
    return start


def mark(client, tid, day, status, by="Mom", note=""):
    r = client.post(f"/api/tasks/{tid}/mark", json={"day": iso(day), "status": status, "updated_by": by, "note": note})
    assert r.status_code == 200, r.text


def test_past_report_counts(client):
    setup(client)
    for k in (1, 2, 3):
        mark(client, 1, H - timedelta(days=k), "yes")
    mark(client, 1, H - timedelta(days=4), "no", note="sick")
    r = client.get("/api/reports?kind=past&member=1").json()
    s = r["summary"][0]
    assert s["member"] == "Rahul"
    assert s["done"] == 3 and s["no"] == 1
    assert s["due"] == s["done"] + s["no"] + s["none"]
    assert s["planned"] == 0
    assert any(x["note"] == "sick" and x["status"] == "no" for x in r["rows"])
    assert all(x["member"] == "Rahul" for x in r["rows"])


def test_future_plan_is_not_counted_as_missed(client):
    setup(client)
    r = client.get("/api/reports?kind=future&member=1").json()
    s = r["summary"][0]
    assert s["planned"] > 25            # two daily tasks over ~30 future days
    assert s["no"] == 0 and s["none"] <= 2   # only today can be unmarked
    assert {x["status"] for x in r["rows"] if x["day"] > iso(H)} == {"plan"}


def test_current_month_and_all_members(client):
    setup(client)
    r = client.get("/api/reports?kind=current").json()
    assert r["start"].endswith("-01")
    assert {s["member"] for s in r["summary"]} == {"Rahul", "Mom"}


def test_custom_validation(client):
    setup(client)
    assert client.get("/api/reports?kind=custom").status_code == 400
    assert client.get("/api/reports?kind=custom&start=2026-05-02&end=2026-05-01").status_code == 400
    assert client.get("/api/reports?kind=custom&start=2020-01-01&end=2026-05-01").status_code == 400
    assert client.get("/api/reports?kind=bogus").status_code == 400
    assert client.get("/api/reports?kind=past&member=99").status_code == 404


def test_xlsx_export(client):
    setup(client)
    mark(client, 1, H - timedelta(days=1), "yes", by="Dad")
    res = client.get("/api/reports?kind=past&member=all&format=xlsx")
    assert res.status_code == 200
    assert "spreadsheetml" in res.headers["content-type"] and ".xlsx" in res.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["Summary", "All tasks", "Rahul", "Mom"]
    assert wb["Summary"]["A5"].value == "Rahul"
    rows = list(wb["All tasks"].iter_rows(min_row=2, values_only=True))
    assert any(r[2] == "Rahul" and r[8] == "Done" and r[9] == "Dad" for r in rows)
    assert any("Yoga <b>&" == r[5] for r in rows)


def test_pdf_export_with_special_characters(client):
    setup(client)
    res = client.get("/api/reports?kind=current&member=all&format=pdf")
    assert res.status_code == 200 and res.content[:5] == b"%PDF-"
    assert ".pdf" in res.headers["content-disposition"]
    assert client.get("/api/reports?kind=future&member=2&format=pdf").content[:5] == b"%PDF-"


def test_empty_member_report(client):
    client.post("/api/members", json={"name": "Priya", "gender": "Female", "age": 10, "role": "Daughter"})
    r = client.get("/api/reports?kind=past&member=1").json()
    assert r["rows"] == [] and r["summary"][0]["pct"] is None
    assert client.get("/api/reports?kind=past&member=1&format=pdf").content[:5] == b"%PDF-"
    assert client.get("/api/reports?kind=past&member=1&format=xlsx").status_code == 200


def test_todays_open_tasks_are_not_missed(client):
    setup(client)
    mark(client, 1, H, "yes")                                  # Homework answered today
    r = client.get("/api/reports?kind=custom&member=1&start=%s&end=%s" % (iso(H), iso(H))).json()
    s = r["summary"][0]
    assert s["due"] == 1 and s["done"] == 1 and s["none"] == 0 and s["open_today"] == 1   # 'Read book' is still open
    assert {x["status"] for x in r["rows"]} == {"yes", "open"}
    assert client.get("/api/reports?kind=past&member=1&format=pdf").status_code == 200
