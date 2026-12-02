import os
import sys
import tempfile
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.recurrence import is_due  # noqa: E402


def T(**kw):
    base = dict(freq_type="daily", freq_interval=1, freq_unit="days", freq_days="",
                start_date="2026-11-02", end_date=None)  # 2026-11-02 is a Monday
    base.update(kw)
    return base


def test_daily():
    assert is_due(T(), date(2026, 11, 20))
    assert not is_due(T(), date(2026, 11, 1))  # before start


def test_alternate():
    t = T(freq_type="alternate")
    assert is_due(t, date(2026, 11, 2)) and not is_due(t, date(2026, 11, 3)) and is_due(t, date(2026, 11, 4))


def test_weekly_days():
    t = T(freq_type="weekly", freq_days="0,4")  # Mon, Fri
    assert is_due(t, date(2026, 11, 20))  # Friday
    assert not is_due(t, date(2026, 11, 21))


def test_every15():
    t = T(freq_type="every15")
    assert is_due(t, date(2026, 11, 17)) and not is_due(t, date(2026, 11, 16))


def test_monthly_clamps_to_month_end():
    t = T(freq_type="monthly", start_date="2026-01-31")
    assert is_due(t, date(2026, 2, 28)) and is_due(t, date(2026, 3, 31))
    assert not is_due(t, date(2026, 2, 27))


def test_custom_units():
    assert is_due(T(freq_type="custom", freq_interval=3, freq_unit="days"), date(2026, 11, 5))
    assert is_due(T(freq_type="custom", freq_interval=2, freq_unit="weeks"), date(2026, 11, 16))
    assert not is_due(T(freq_type="custom", freq_interval=2, freq_unit="weeks"), date(2026, 11, 9))
    m = T(freq_type="custom", freq_interval=2, freq_unit="months")
    assert is_due(m, date(2027, 1, 2)) and not is_due(m, date(2026, 12, 2))


def test_once_and_end_date():
    assert is_due(T(freq_type="once"), date(2026, 11, 2)) and not is_due(T(freq_type="once"), date(2026, 11, 3))
    assert not is_due(T(end_date="2026-11-10"), date(2026, 11, 11))


# ---------- API ----------
def test_full_flow(client):
    m1 = client.post("/api/members", json={"name": "Dad"}).json()["id"]
    m2 = client.post("/api/members", json={"name": "Mom"}).json()["id"]
    assert client.post("/api/members", json={"name": "Dad"}).status_code == 409

    today = "2026-11-20"
    t = client.post("/api/tasks", json={"member_id": m1, "title": "Walk", "session": "morning",
                                         "time": "06:30", "freq_type": "daily", "start_date": "2026-11-01"}).json()["id"]
    client.post("/api/tasks", json={"member_id": m1, "title": "Gym", "session": "evening", "must_do": False,
                                    "freq_type": "weekly", "freq_days": "0", "start_date": "2026-11-01"})  # Mondays
    client.post("/api/tasks", json={"member_id": m2, "title": "Pooja", "session": "morning", "start_date": "2026-11-01"})

    d = client.get(f"/api/members/{m1}/day", params={"day": today}).json()["sessions"]
    assert [x["title"] for x in d["morning"]] == ["Walk"] and d["evening"] == []  # 20 Nov is Friday
    assert client.get(f"/api/members/{m2}/day", params={"day": today}).json()["sessions"]["morning"][0]["title"] == "Pooja"

    assert client.post(f"/api/tasks/{t}/mark", json={"day": today, "status": "yes"}).status_code == 200
    assert client.get(f"/api/members/{m1}/day", params={"day": today}).json()["sessions"]["morning"][0]["status"] == "yes"
    client.post(f"/api/tasks/{t}/mark", json={"day": today, "status": "no"})  # change answer
    assert client.get(f"/api/members/{m1}/day", params={"day": today}).json()["sessions"]["morning"][0]["status"] == "no"

    # marking on a day it is not scheduled is rejected
    gym = client.get(f"/api/members/{m1}/day", params={"day": "2026-11-23"}).json()["sessions"]["evening"][0]["id"]
    assert client.post(f"/api/tasks/{gym}/mark", json={"day": today, "status": "yes"}).status_code == 400

    # remove keeps history, stops future
    assert client.delete(f"/api/tasks/{t}").status_code == 200
    assert client.get(f"/api/members/{m1}/day", params={"day": "2026-11-20"}).json()["sessions"]["morning"][0]["status"] == "no"
    assert client.get(f"/api/members/{m1}/day", params={"day": "2099-01-01"}).json()["sessions"]["morning"] == []


def test_validation(client):
    m = client.post("/api/members", json={"name": "A"}).json()["id"]
    bad = {"member_id": m, "title": "x", "session": "morning"}
    assert client.post("/api/tasks", json={**bad, "freq_type": "nope"}).status_code == 400
    assert client.post("/api/tasks", json={**bad, "session": "night"}).status_code == 422
    assert client.post("/api/tasks", json={**bad, "start_date": "2026-11-10", "end_date": "2026-11-01"}).status_code == 400
    assert client.get(f"/api/members/{m}/day", params={"day": "bad"}).status_code == 400


def test_updated_by_note_and_toggle(client):
    m = client.post("/api/members", json={"name": "Dad"}).json()["id"]
    t = client.post("/api/tasks", json={"member_id": m, "title": "Walk", "session": "morning",
                                         "start_date": "2026-11-01"}).json()["id"]
    day = "2026-11-20"
    get = lambda: client.get(f"/api/members/{m}/day", params={"day": day}).json()["sessions"]["morning"][0]

    # note + who before any Yes/No: status stays empty
    client.post(f"/api/tasks/{t}/mark", json={"day": day, "updated_by": "Mom", "note": "Will do after tea"})
    r = get()
    assert r["status"] is None and r["updated_by"] == "Mom" and r["note"] == "Will do after tea"

    # Yes keeps who/note when they are not sent
    client.post(f"/api/tasks/{t}/mark", json={"day": day, "status": "yes"})
    r = get()
    assert r["status"] == "yes" and r["updated_by"] == "Mom" and r["note"] == "Will do after tea"

    # change who only, then clear the answer
    client.post(f"/api/tasks/{t}/mark", json={"day": day, "updated_by": "Dad"})
    assert get()["updated_by"] == "Dad" and get()["status"] == "yes"
    client.post(f"/api/tasks/{t}/mark", json={"day": day, "status": "pending"})
    assert get()["status"] is None

    # other days are unaffected
    other = client.get(f"/api/members/{m}/day", params={"day": "2026-11-21"}).json()["sessions"]["morning"][0]
    assert other["status"] is None and other["note"] == ""


def test_upgrade_old_database(tmp_path):
    import sqlite3
    from app import db
    p = str(tmp_path / "old.db")
    c = sqlite3.connect(p)
    c.executescript("""CREATE TABLE members(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, phone TEXT DEFAULT '');
    CREATE TABLE tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER, title TEXT, session TEXT, time TEXT, must_do INTEGER,
      freq_type TEXT, freq_interval INTEGER, freq_unit TEXT, freq_days TEXT, start_date TEXT, end_date TEXT, active INTEGER);
    CREATE TABLE completions(task_id INTEGER, day TEXT, status TEXT, marked_at TEXT, PRIMARY KEY(task_id, day));
    INSERT INTO members(name) VALUES ('A'); INSERT INTO tasks VALUES (1,1,'x','morning','',1,'daily',1,'days','','2026-11-01',NULL,1);
    INSERT INTO completions VALUES (1,'2026-11-20','yes','2026-11-20T08:00:00');""")
    c.commit(); c.close()
    db.init(p)
    row = db.connect(p).execute("SELECT status, updated_by, note FROM completions").fetchone()
    assert tuple(row) == ("yes", "", "")


def _fill(client, member, task, start, end_day, pattern):
    """Mark `task` for each day start..end_day according to pattern(day_number)->'yes'|'no'|None."""
    for n in range(start, end_day + 1):
        st = pattern(n)
        if st:
            client.post(f"/api/tasks/{task}/mark", json={"day": f"2026-11-{n:02d}", "status": st})


def test_achievements(client, monkeypatch):
    import datetime as dt
    from app import main as appmain

    class FakeDate(dt.date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 10)
    monkeypatch.setattr(appmain, "date", FakeDate)

    a = client.post("/api/members", json={"name": "Asha"}).json()["id"]
    b = client.post("/api/members", json={"name": "Ben"}).json()["id"]
    e = client.post("/api/members", json={"name": "Empty"}).json()["id"]
    mk = lambda m, title, sess, must=True: client.post("/api/tasks", json={
        "member_id": m, "title": title, "session": sess, "must_do": must, "start_date": "2026-11-01"}).json()["id"]
    a1, a2 = mk(a, "Walk", "morning"), mk(a, "Read", "evening", False)
    b1 = mk(b, "Walk", "morning")

    _fill(client, a, a1, 1, 10, lambda n: "yes")                       # all must-dos done, days 1-10
    _fill(client, a, a2, 1, 10, lambda n: "yes" if n <= 4 else "no")  # optional: 4 done
    _fill(client, b, b1, 1, 10, lambda n: "no" if n in (3, 4) else ("yes" if n % 2 else None))

    r = client.get("/api/achievements", params={"month": "2026-11"}).json()
    A, B, E = (next(x for x in r["members"] if x["id"] == i) for i in (a, b, e))
    assert A["due"] == 20 and A["done"] == 14 and A["pct"] == 70
    assert A["must_pct"] == 100 and A["perfect_days"] == 10 and A["best_streak"] == 10 and A["current_streak"] == 10
    assert A["points"] == 10 * 10 + 5 * 4 + 20 * 10
    assert A["days"][0]["state"] == "perfect" and A["days"][15]["state"] == "future"
    assert {x["id"]: x["earned"] for x in A["badges"]}["fire"] and {x["id"]: x["earned"] for x in A["badges"]}["perfect"]
    assert A["title"]["name"] == "Steady Turtle"
    assert B["pct"] == 40 and B["title"]["name"] == "Sleepy Sloth"
    assert B["best_streak"] == 1 and B["current_streak"] == 1   # day 9 perfect; unfinished today (day 10) doesn't break it
    assert E["pct"] is None and E["title"]["name"] == "No tasks yet"
    assert r["ranking"] == [a, b]                      # Empty is not ranked
    assert client.get("/api/achievements", params={"month": "bad"}).status_code == 400
    # a month before anything was scheduled is simply empty
    assert client.get("/api/achievements", params={"month": "2026-10"}).json()["members"][0]["due"] == 0


def test_member_profile_crud(client):
    r = client.post("/api/members", json={"name": " Rahul ", "gender": "Male", "age": 14, "role": "Son"})
    assert r.status_code == 201 and r.json()["name"] == "Rahul"
    rid = r.json()["id"]
    pid = client.post("/api/members", json={"name": "Priya", "gender": "Female", "age": 10, "role": "Daughter"}).json()["id"]
    assert client.get("/api/members").json()[0] == {"id": rid, "name": "Rahul", "gender": "Male", "age": 14, "role": "Son", "phone": "", "has_pin": False}

    # validation
    assert client.post("/api/members", json={"name": "X", "gender": "Robot"}).status_code == 422
    assert client.post("/api/members", json={"name": "X", "age": 200}).status_code == 422
    assert client.post("/api/members", json={"name": "   "}).status_code == 422
    assert client.post("/api/members", json={"name": "Rahul"}).status_code == 409

    # edit + rename keeps "updated by" history in step
    t = client.post("/api/tasks", json={"member_id": rid, "title": "Study", "session": "evening", "start_date": "2026-11-01"}).json()["id"]
    client.post(f"/api/tasks/{t}/mark", json={"day": "2026-11-20", "status": "yes", "updated_by": "Rahul"})
    r = client.put(f"/api/members/{rid}", json={"name": "Rahul K", "gender": "Male", "age": 15, "role": "Son"})
    assert r.status_code == 200 and r.json()["age"] == 15
    day = client.get(f"/api/members/{rid}/day", params={"day": "2026-11-20"}).json()
    assert day["member"]["name"] == "Rahul K" and day["sessions"]["evening"][0]["updated_by"] == "Rahul K"
    assert client.put(f"/api/members/{rid}", json={"name": "Priya"}).status_code == 409
    assert client.put("/api/members/999", json={"name": "Z"}).status_code == 404

    # remove: member, tasks and history go; other members stay
    assert client.delete(f"/api/members/{rid}").status_code == 200
    assert [m["name"] for m in client.get("/api/members").json()] == ["Priya"]
    assert client.get(f"/api/members/{rid}/day").status_code == 404
    assert client.delete(f"/api/members/{rid}").status_code == 404
    assert any(m["id"] == pid for m in client.get("/api/members").json())


def test_upgrade_old_members_table(tmp_path):
    import sqlite3
    from app import db
    p = str(tmp_path / "old.db")
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE members(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, phone TEXT DEFAULT '');"
                    "INSERT INTO members(name) VALUES ('Old Dad');")
    c.commit(); c.close()
    db.init(p)
    row = db.connect(p).execute("SELECT name, gender, age, role FROM members").fetchone()
    assert tuple(row) == ("Old Dad", "Other", None, "")


def test_quarterly():
    t = T(freq_type="quarterly", start_date="2026-01-31")
    assert is_due(t, date(2026, 1, 31)) and is_due(t, date(2026, 4, 30)) and is_due(t, date(2026, 7, 31))
    assert not is_due(t, date(2026, 2, 28)) and not is_due(t, date(2026, 3, 31)) and not is_due(t, date(2026, 4, 29))


def test_change_frequency_keeps_history(client):
    from app.recurrence import FREQUENCIES
    assert list(FREQUENCIES)[:6] == ["daily", "alternate", "weekly", "every15", "monthly", "quarterly"]
    m = client.post("/api/members", json={"name": "Dad"}).json()["id"]
    t = client.post("/api/tasks", json={"member_id": m, "title": "Bills", "session": "morning", "time": "09:00",
                                         "must_do": True, "start_date": "2026-11-01"}).json()["id"]
    for d in ("2026-11-10", "2026-11-19", "2026-11-20"):
        client.post(f"/api/tasks/{t}/mark", json={"day": d, "status": "yes", "updated_by": "Dad", "note": d})
    day = lambda d: client.get(f"/api/members/{m}/day", params={"day": d}).json()["sessions"]["morning"]

    # daily -> monthly, effective 20 Nov: old days untouched, new schedule from the 20th
    new = client.put(f"/api/tasks/{t}/frequency", json={"freq_type": "monthly", "effective_from": "2026-11-20"}).json()["id"]
    assert new != t
    assert [x["title"] for x in day("2026-11-19")] == ["Bills"] and day("2026-11-19")[0]["status"] == "yes"
    assert day("2026-11-10")[0]["note"] == "2026-11-10"
    d20 = day("2026-11-20")
    assert d20[0]["id"] == new and d20[0]["status"] == "yes" and d20[0]["freq_type"] == "monthly" and d20[0]["time"] == "09:00"
    assert day("2026-11-21") == [] and len(day("2026-12-20")) == 1 and day("2026-12-21") == []

    # custom: next due 25 Nov then every 2 weeks; today's occurrence stays with the old schedule
    n2 = client.put(f"/api/tasks/{new}/frequency", json={"freq_type": "custom", "freq_interval": 2, "freq_unit": "weeks",
                                                         "effective_from": "2026-11-25"}).json()["id"]
    assert len(day("2026-11-24")) == 0 and day("2026-11-20")[0]["id"] == new     # old monthly row ended on the 24th
    assert len(day("2026-11-25")) == 1 and day("2026-11-25")[0]["id"] == n2 and len(day("2026-12-09")) == 1 and day("2026-12-02") == []

    # same-day change on a task that starts that day edits in place
    t2 = client.post("/api/tasks", json={"member_id": m, "title": "New", "session": "morning", "start_date": "2026-11-20"}).json()["id"]
    assert client.put(f"/api/tasks/{t2}/frequency", json={"freq_type": "quarterly", "effective_from": "2026-11-20"}).json()["id"] == t2

    # weekly with chosen days, validation, removed tasks
    w = client.put(f"/api/tasks/{t2}/frequency", json={"freq_type": "weekly", "freq_days": "0,4", "effective_from": "2026-11-20"})
    assert w.status_code == 200
    assert client.put(f"/api/tasks/{t2}/frequency", json={"freq_type": "weekly", "freq_days": "9"}).status_code == 400
    assert client.put(f"/api/tasks/{t2}/frequency", json={"freq_type": "hourly"}).status_code == 400
    assert client.put(f"/api/tasks/{t2}/frequency", json={"freq_type": "daily", "effective_from": "2026-11-20", "end_date": "2026-11-01"}).status_code == 400
    client.delete(f"/api/tasks/{t2}")
    assert client.put(f"/api/tasks/{t2}/frequency", json={"freq_type": "daily"}).status_code == 404


def test_change_frequency_future_due_date(client):
    m = client.post("/api/members", json={"name": "Dad"}).json()["id"]
    t = client.post("/api/tasks", json={"member_id": m, "title": "Service car", "session": "morning",
                                         "start_date": "2026-11-01"}).json()["id"]
    client.post(f"/api/tasks/{t}/mark", json={"day": "2026-11-20", "status": "yes"})
    day = lambda d: client.get(f"/api/members/{m}/day", params={"day": d}).json()["sessions"]["morning"]
    # viewing 20 Nov: stop the daily schedule after today, next due 25 Nov, then every 2 weeks
    r = client.put(f"/api/tasks/{t}/frequency", json={"freq_type": "custom", "freq_interval": 2, "freq_unit": "weeks",
                                                      "effective_from": "2026-11-25", "change_from": "2026-11-21"})
    assert r.status_code == 200
    assert len(day("2026-11-20")) == 1 and day("2026-11-20")[0]["status"] == "yes" and day("2026-11-20")[0]["id"] == t
    assert [len(day(f"2026-11-{n}")) for n in (21, 22, 23, 24)] == [0, 0, 0, 0]
    assert len(day("2026-11-25")) == 1 and len(day("2026-12-09")) == 1 and len(day("2026-12-02")) == 0
    assert client.put(f"/api/tasks/{r.json()['id']}/frequency", json={"freq_type": "daily", "effective_from": "2026-12-01",
                                                                      "change_from": "2026-12-05"}).status_code == 400
