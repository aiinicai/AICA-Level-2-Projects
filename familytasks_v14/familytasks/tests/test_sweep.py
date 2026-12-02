"""Step 7 bug sweep: odd data, month ends, consistency between screens, deletes, busy server, big families."""
import random
import threading
import time
from datetime import date, datetime, timedelta

from app.recurrence import is_due

TODAY = date.today()
iso = lambda d: d.isoformat()


def member(client, name, role="", **kw):
    return client.post("/api/members", json={"name": name, "gender": "Other", "role": role, **kw}).json()["id"]


def add(client, mid, title, **kw):
    body = dict(member_id=mid, title=title, session="morning", must_do=True, start_date=iso(TODAY - timedelta(days=40)))
    body.update(kw)
    r = client.post("/api/tasks", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def test_odd_text_is_stored_safely(client):
    weird = ['<script>alert(1)</script>', '"quoted" & \'single\'', "emoji 🎉🎉 नमस्ते", "x" * 120, "a\nb", "  spaced  "]
    mid = member(client, "Test <b>Kid</b>")
    for w in weird:
        add(client, mid, w)
    day = client.get(f"/api/members/{mid}/day").json()
    titles = [t["title"] for s in day["sessions"].values() for t in s]
    assert '<script>alert(1)</script>' in titles and "x" * 120 in titles
    assert client.post("/api/tasks", json=dict(member_id=mid, title="y" * 500, session="morning", start_date=iso(TODAY))).status_code == 422
    assert client.post("/api/tasks", json=dict(member_id=mid, title="   ", session="morning", start_date=iso(TODAY))).status_code in (400, 422)
    for url in ("/api/reports?kind=current&format=pdf", "/api/reports?kind=current&format=xlsx"):
        assert client.get(url).status_code == 200


def test_month_end_rules():
    t = dict(freq_type="monthly", start_date="2027-01-31", freq_days="", end_date=None)
    assert is_due(t, date(2027, 2, 28)) and not is_due(t, date(2027, 2, 27)) and is_due(t, date(2027, 4, 30))
    leap = dict(t, start_date="2028-01-30")
    assert is_due(leap, date(2028, 2, 29))                                           # clipped to the leap day
    q = dict(t, freq_type="quarterly", start_date="2027-01-31")
    assert is_due(q, date(2027, 4, 30)) and is_due(q, date(2027, 7, 31)) and not is_due(q, date(2027, 5, 31))
    once = dict(t, freq_type="once", start_date="2027-03-05")
    assert is_due(once, date(2027, 3, 5)) and not is_due(once, date(2027, 3, 6))


def test_reports_and_achievements_agree(client):
    random.seed(7)
    a, b = member(client, "A"), member(client, "B")
    ids = []
    for mid in (a, b):
        ids += [add(client, mid, "Daily", freq_type="daily"), add(client, mid, "Alt", freq_type="alternate", must_do=False),
                add(client, mid, "Weekly", freq_type="weekly", freq_days="0,2,4"), add(client, mid, "Monthly", freq_type="monthly")]
    first = date(TODAY.year, TODAY.month, 1)
    d = first
    while d < TODAY:
        for tid in ids:
            if client.post(f"/api/tasks/{tid}/mark", json={"day": iso(d), "status": random.choice(["yes", "yes", "no"]), "updated_by": "Dad"}).status_code == 200:
                pass
        d += timedelta(days=1)
    month = f"{TODAY.year}-{TODAY.month:02d}"
    ach = {m["name"]: m for m in client.get("/api/achievements", params={"month": month}).json()["members"]}
    end = TODAY - timedelta(days=1)
    if end < first:
        return                                   # first day of the month: nothing to compare
    rep = client.get("/api/reports", params={"kind": "custom", "start": iso(first), "end": iso(end)}).json()
    for s in rep["summary"]:
        assert s["done"] <= s["due"] and s["done"] + s["no"] + s["none"] == s["due"]
        assert ach[s["member"]]["done"] == s["done"], (s, ach[s["member"]])


def test_delete_member_everywhere(client):
    a, b = member(client, "Dad", "Father"), member(client, "Kid", "Son")
    tid = add(client, b, "Homework", time="19:00")
    client.post(f"/api/tasks/{tid}/mark", json={"day": iso(TODAY), "status": "no", "updated_by": "Dad"})
    from app import db, reminders
    with db.connect() as c:
        reminders.process(c, datetime.combine(TODAY, datetime.min.time()) + timedelta(hours=20))
    assert client.get("/api/notifications").status_code == 200
    assert client.delete(f"/api/members/{b}").status_code in (200, 204)
    assert client.get("/api/members").json()[0]["name"] == "Dad"
    for url in ("/api/reports?kind=past", "/api/achievements", f"/api/members/{a}/day", "/api/notifications", "/api/settings/reminders"):
        assert client.get(url).status_code == 200, url
    assert client.get(f"/api/members/{b}/day").status_code == 404
    assert client.post(f"/api/tasks/{tid}/mark", json={"day": iso(TODAY), "status": "yes"}).status_code == 404


def test_bad_input_never_500(client):
    m = member(client, "Kid")
    t = add(client, m, "Task", time="08:00")
    calls = [
        ("post", f"/api/tasks/{t}/mark", {"day": "not-a-date", "status": "yes"}),
        ("post", f"/api/tasks/{t}/mark", {"day": iso(TODAY), "status": "maybe"}),
        ("post", f"/api/tasks/{t}/mark", {"day": "2001-01-01", "status": "yes"}),
        ("post", "/api/tasks/999/mark", {"day": iso(TODAY), "status": "yes"}),
        ("put", f"/api/tasks/{t}/frequency", {"freq_type": "weird"}),
        ("put", f"/api/tasks/{t}/frequency", {"freq_type": "custom", "freq_interval": 0, "freq_unit": "days"}),
        ("put", f"/api/tasks/{t}/frequency", {"freq_type": "custom", "freq_interval": 5, "freq_unit": "years"}),
        ("put", "/api/settings/reminders", {"session_times": {"morning": "25:99"}}),
        ("put", "/api/settings/reminders", {"alert_member_ids": [999]}),
        ("put", "/api/settings/reminders", {"default_remind_before": 7}),
        ("put", f"/api/tasks/{t}/reminder", {"remind_before": 999}),
        ("post", f"/api/tasks/{t}/snooze", {"minutes": -5}),
        ("post", "/api/push/subscribe", {"member_id": m, "endpoint": "x"}),
        ("post", "/api/tasks", {"member_id": 999, "title": "x", "session": "morning", "start_date": iso(TODAY)}),
        ("post", "/api/tasks", {"member_id": m, "title": "x", "session": "night", "start_date": iso(TODAY)}),
        ("post", "/api/tasks", {"member_id": m, "title": "x", "session": "morning", "time": "7pm", "start_date": iso(TODAY)}),
        ("post", "/api/tasks", {"member_id": m, "title": "x", "session": "morning", "start_date": "2026-13-45"}),
        ("get", "/api/members/abc/day", None),
        ("get", f"/api/members/{m}/day?day=garbage", None),
        ("get", "/api/reports?kind=custom&start=garbage&end=2026-01-01", None),
        ("get", "/api/achievements?month=2026-13", None),
    ]
    bad = []
    for method, url, body in calls:
        r = getattr(client, method)(url, **({"json": body} if body is not None else {}))
        if r.status_code >= 500:
            bad.append((method, url, body, r.status_code, r.text[:120]))
    assert not bad, bad


def test_busy_server_no_locked_database(client):
    """Marks from several phones while the reminder scheduler runs: nothing may fail."""
    m = member(client, "Dad", "Father")
    ids = [add(client, m, f"T{i}", time="08:00", freq_type="daily") for i in range(10)]
    errors, stop = [], threading.Event()
    import app.main as main

    def ticker():
        while not stop.is_set():
            try:
                main.tick(datetime.now())
            except Exception as e:                  # noqa
                errors.append(("tick", repr(e)))

    def phone(seed):
        random.seed(seed)
        for _ in range(40):
            r = client.post(f"/api/tasks/{random.choice(ids)}/mark", json={"day": iso(TODAY), "status": random.choice(["yes", "no", "pending"]), "updated_by": "Mom"})
            if r.status_code != 200:
                errors.append(("mark", r.status_code, r.text[:100]))
            r = client.get(f"/api/members/{m}/day")
            if r.status_code != 200:
                errors.append(("day", r.status_code))

    tk = threading.Thread(target=ticker)
    tk.start()
    ths = [threading.Thread(target=phone, args=(i,)) for i in range(4)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    stop.set()
    tk.join()
    assert not errors, errors[:5]


def test_big_family_is_fast(client):
    ms = [member(client, f"M{i}", "Father" if i == 0 else "") for i in range(6)]
    for mid in ms:
        for i in range(25):
            add(client, mid, f"Task {i}", freq_type=["daily", "alternate", "weekly", "monthly", "every15"][i % 5], start_date=iso(TODAY - timedelta(days=300)))
    t0 = time.time()
    r = client.get("/api/reports", params={"kind": "custom", "start": iso(TODAY - timedelta(days=365)), "end": iso(TODAY)})
    assert r.status_code == 200 and len(r.json()["rows"]) > 10000
    assert client.get("/api/reports", params={"kind": "past", "format": "pdf"}).status_code == 200
    assert client.get("/api/achievements").status_code == 200
    assert client.get(f"/api/members/{ms[0]}/day").status_code == 200
    assert time.time() - t0 < 25, time.time() - t0


def test_values_that_would_break_screens_are_refused(client):
    m = member(client, "Kid")
    base = dict(member_id=m, title="x", session="morning", start_date=iso(TODAY))
    for extra in ({"time": "7pm"}, {"time": "25:00"}, {"freq_type": "weekly", "freq_days": "abc"}, {"freq_type": "weekly", "freq_days": "9"},
                  {"freq_type": "custom", "freq_interval": 100000}, {"start_date": "1900-01-01"}, {"end_date": "2999-01-01"}):
        assert client.post("/api/tasks", json={**base, **extra}).status_code == 400, extra
    assert client.post("/api/tasks", json={**base, "time": "07:30", "freq_type": "weekly", "freq_days": "0,3"}).status_code == 201
    assert client.get(f"/api/members/{m}/day").status_code == 200       # the day view still works after all those attempts
