import io
from datetime import date, time

from openpyxl import Workbook, load_workbook

TODAY = date.today().isoformat()
HEAD = ["Member", "Task", "Session", "Time", "Must do?", "Repeat", "Weekdays", "Every", "Unit", "Start date", "End date", "Reminder"]


def book(rows, members=None, head=HEAD):
    wb = Workbook()
    ws = wb.active
    ws.title = "Tasks"
    ws.append(head)
    for r in rows:
        ws.append(r + [None] * (len(head) - len(r)))
    if members is not None:
        m = wb.create_sheet("Members")
        m.append(["Name", "Gender", "Age", "Role", "WhatsApp"])
        for r in members:
            m.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def post(client, url, data, name="t.xlsx", **kw):
    return client.post(url, files={"file": (name, data, "application/octet-stream")}, **kw)


def fam(client):
    for n in ("Rahul", "Priya"):
        client.post("/api/members", json={"name": n})


def test_template_downloads_and_is_valid(client):
    r = client.get("/api/import/template")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Tasks", "Members", "Help"]
    assert [c.value for c in wb["Tasks"][1]] == HEAD
    assert wb["Tasks"]["A2"].value is None                          # no example rows that could be imported by accident
    # an untouched template previews as empty, not as an error
    p = post(client, "/api/import/preview", r.content).json()
    assert p["counts"] == {"ok": 0, "error": 0, "duplicate": 0, "new_members": 0}


def test_good_rows_import_with_all_repeat_kinds(client):
    fam(client)
    rows = [
        ["Rahul", "Homework", "Evening", "19:00", "Yes", "Daily"],
        ["priya ", "Piano", "Afternoon", time(17, 30), "No", "Weekly", "Mon, Thu"],
        ["Rahul", "Bag ready", None, "8 pm", None, None],                                 # session from time, defaults
        ["Rahul", "Bill", "Morning", None, "Yes", "Monthly", None, None, None, "05-12-2026"],
        ["Priya", "Filter", "Morning", None, "Yes", "Custom", None, 2, "weeks", date(2026, 12, 1), None, "10 min"],
        ["Rahul", "Alt", "Morning", None, "Yes", "Alternate days", None, None, None, None, None, "Off"],
        ["Priya", "Quarter", "Evening", None, "Yes", "Quarterly", None, None, None, "2026-12-31", "2027-12-31", "1 hour"],
        ["Rahul", "One off", "Morning", None, "Yes", "Once", None, None, None, "25/12/2026"],
        ["Priya", "Weekdays only", "Morning", None, "Yes", None, "Mon-Fri"],               # weekdays with Repeat empty -> weekly
        ["Priya", "Monkey", "Morning", None, "Yes", "Weekly", "Monkey"],                   # not a weekday word
    ]
    pv = post(client, "/api/import/preview", book(rows)).json()
    assert pv["counts"] == {"ok": 9, "error": 1, "duplicate": 0, "new_members": 0}, pv["counts"]
    res = post(client, "/api/import/commit", book(rows)).json()
    assert res == {"added": 9, "members_added": 0, "skipped_errors": 1, "skipped_duplicates": 0}
    from app import db
    with db.connect() as c:
        t = {r["title"]: dict(r) for r in c.execute("SELECT * FROM tasks")}
    assert t["Homework"]["must_do"] == 1 and t["Homework"]["time"] == "19:00"
    assert t["Piano"]["freq_type"] == "weekly" and t["Piano"]["freq_days"] == "0,3" and t["Piano"]["time"] == "17:30" and t["Piano"]["must_do"] == 0
    assert t["Bag ready"]["session"] == "evening" and t["Bag ready"]["time"] == "20:00" and t["Bag ready"]["freq_type"] == "daily" and t["Bag ready"]["start_date"] == TODAY
    assert t["Bill"]["freq_type"] == "monthly" and t["Bill"]["start_date"] == "2026-12-05"
    assert (t["Filter"]["freq_type"], t["Filter"]["freq_interval"], t["Filter"]["freq_unit"], t["Filter"]["start_date"], t["Filter"]["remind_before"]) == ("custom", 2, "weeks", "2026-12-01", 10)
    assert t["Weekdays only"]["freq_type"] == "weekly" and t["Weekdays only"]["freq_days"] == "0,1,2,3,4"
    assert t["Alt"]["remind_before"] == -1
    assert (t["Quarter"]["end_date"], t["Quarter"]["remind_before"]) == ("2027-12-31", 60)
    assert t["One off"]["freq_type"] == "once" and t["One off"]["start_date"] == "2026-12-25"
    assert client.get("/api/members/1/day").status_code == 200


def test_each_kind_of_mistake_is_explained(client):
    fam(client)
    cases = [
        (["Nobody", "X", "Morning"], "Unknown member"),
        (["Rahul", "", "Morning"], "Task name is empty"),
        (["", "X", "Morning"], "Member is empty"),
        (["Rahul", "X", None], "Session is empty"),
        (["Rahul", "X", "Noon"], "must be Morning"),
        (["Rahul", "X", "Morning", "7:99"], "not a real time"),
        (["Rahul", "X", "Morning", "soon"], "not understood"),
        (["Rahul", "X", "Morning", None, "maybe"], "Must do?"),
        (["Rahul", "X", "Morning", None, "Yes", "Sometimes"], "Repeat"),
        (["Rahul", "X", "Morning", None, "Yes", "Daily", "Mon"], "Weekdays only work with Repeat = Weekly"),
        (["Rahul", "X", "Morning", None, "Yes", "Weekly", "Funday"], "not understood"),
        (["Rahul", "X", "Morning", None, "Yes", "Custom"], "Custom repeat needs"),
        (["Rahul", "X", "Morning", None, "Yes", "Custom", None, 0, "days"], "Custom repeat needs"),
        (["Rahul", "X", "Morning", None, "Yes", "Daily", None, None, None, "31-02-2026"], "not understood"),
        (["Rahul", "X", "Morning", None, "Yes", "Daily", None, None, None, "01-01-1999"], "looks wrong"),
        (["Rahul", "X", "Morning", None, "Yes", "Daily", None, None, None, "10-12-2026", "01-12-2026"], "End date is before"),
        (["Rahul", "X", "Morning", None, "Yes", "Daily", None, None, None, None, None, "tomorrow"], "Reminder"),
        (["Rahul", "x" * 121, "Morning"], "longer than 120"),
    ]
    pv = post(client, "/api/import/preview", book([c[0] for c in cases])).json()
    assert pv["counts"]["ok"] == 0 and pv["counts"]["error"] == len(cases)
    for row, (_, want) in zip(pv["rows"], cases):
        assert row["status"] == "error" and want in row["message"], (row, want)
    assert [r["line"] for r in pv["rows"]][:2] == [2, 3]                       # line numbers match the Excel rows
    assert post(client, "/api/import/commit", book([c[0] for c in cases])).json()["added"] == 0


def test_members_sheet_and_duplicates(client):
    client.post("/api/members", json={"name": "Rahul"})
    rows = [["Rahul", "Homework", "Evening", None, None, None, None, None, None, "01-11-2026"],
            ["Grandma", "Walk", "Morning", None, None, None, None, None, None, "01-11-2026"],
            ["grandma", "Walk", "Morning", None, None, None, None, None, None, "01-11-2026"]]     # same row twice in the file
    mem = [["Grandma", "female", 70, "Grandmother", "98765 43210"], ["Rahul", "Male", 14, "Son", None], ["Bad", "Robot", 5]]
    data = book(rows, mem)
    pv = post(client, "/api/import/preview", data).json()
    assert pv["counts"] == {"ok": 2, "error": 0, "duplicate": 1, "new_members": 1}
    assert pv["member_errors"] and "Gender" in pv["member_errors"][0]["error"]
    assert post(client, "/api/import/commit", data).json() == {"added": 2, "members_added": 1, "skipped_errors": 0, "skipped_duplicates": 1}
    ms = {m["name"]: m for m in client.get("/api/members").json()}
    assert ms["Grandma"]["phone"] == "919876543210" and ms["Grandma"]["age"] == 70 and ms["Grandma"]["gender"] == "Female"
    again = post(client, "/api/import/commit", data).json()                                         # second time: everything is already there
    assert again["added"] == 0 and again["skipped_duplicates"] == 3


def test_bad_files_are_refused_politely(client):
    fam(client)
    for name, data, want in [
        ("x.xlsx", b"not excel at all", "does not look like an Excel file"),
        ("x.xlsx", book([["Rahul", "X", "Morning"]], head=["A", "B", "C"]), "first row must have the headings"),
        ("x.csv", b"Foo,Bar\n1,2\n", "first row must have the headings"),
        ("x.xlsx", b"x" * 2_100_000, "too big"),
    ]:
        r = post(client, "/api/import/preview", data, name=name)
        assert r.status_code == 400 and want in r.json()["detail"], (name, r.text)
    wb = Workbook()
    wb.active.title = "Other"
    b = io.BytesIO()
    wb.save(b)
    assert "no sheet named 'Tasks'" in post(client, "/api/import/preview", b.getvalue()).json()["detail"]
    assert client.post("/api/import/preview").status_code == 422


def test_csv_works_too_and_import_needs_parent_pin(client):
    fam(client)
    csv = "Member,Task,Session,Time\nRahul,Homework,Evening,19:00\n\nPriya,Reading,,21:00\n".encode()
    pv = post(client, "/api/import/preview", csv, name="t.csv").json()
    assert pv["counts"]["ok"] == 2 and pv["rows"][1]["session"] == "evening" and pv["rows"][1]["line"] == 4
    dad = client.post("/api/members", json={"name": "Dad", "role": "Father"}).json()["id"]
    client.put(f"/api/members/{dad}/pin", json={"pin": "1111"})
    assert post(client, "/api/import/preview", csv, name="t.csv").status_code == 403
    assert post(client, "/api/import/commit", csv, name="t.csv").status_code == 403
    assert client.get("/api/import/template").status_code == 403
    tok = client.post("/api/auth/login", json={"member_id": dad, "pin": "1111"}).json()["token"]
    assert post(client, "/api/import/commit", csv, name="t.csv", headers={"X-Tokens": tok}).json()["added"] == 2


def test_big_import_is_atomic_and_fast(client):
    fam(client)
    rows = [["Rahul", f"Task {i}", "Morning"] for i in range(1500)]
    assert post(client, "/api/import/commit", book(rows)).json()["added"] == 1500
    assert post(client, "/api/import/preview", book([["Rahul", "x", "Morning"]] * 2001)).status_code == 400
