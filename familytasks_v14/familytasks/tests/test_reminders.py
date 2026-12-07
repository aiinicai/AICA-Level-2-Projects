from datetime import datetime, timedelta

D = "2026-11-20"          # a Friday
at = lambda hm: datetime.fromisoformat(f"{D}T{hm}:00")


def setup_family(client):
    dad = client.post("/api/members", json={"name": "Dad", "gender": "Male", "age": 45, "role": "Father"}).json()["id"]
    mom = client.post("/api/members", json={"name": "Mom", "gender": "Female", "age": 42, "role": "Mother"}).json()["id"]
    kid = client.post("/api/members", json={"name": "Rahul", "gender": "Male", "age": 14, "role": "Son"}).json()["id"]
    return dad, mom, kid


def task(client, member, title="Homework", session="afternoon", time="16:30", must=True, **kw):
    body = dict(member_id=member, title=title, session=session, time=time, must_do=must, start_date="2026-11-01", **kw)
    return client.post("/api/tasks", json=body).json()["id"]


def run(now_hm):
    from app import db, reminders
    with db.connect() as c:
        return reminders.process(c, at(now_hm))


def test_default_lead_and_no_duplicates(client):
    dad, mom, kid = setup_family(client)
    task(client, kid)                                   # due 16:30, family default = 15 min before
    assert run("16:14") == []
    got = run("16:15")
    assert [(n["kind"], n["member_id"], n["title"]) for n in got] == [("remind", kid, "⏰ Homework at 16:30")]
    assert "Due in 15 min" in got[0]["body"] and "Must do" in got[0]["body"]
    assert run("16:16") == [] and run("16:29") == []     # once only


def test_per_task_lead_off_and_session_time(client):
    dad, mom, kid = setup_family(client)
    a = task(client, kid, "Early", time="16:30", remind_before=60)
    b = task(client, kid, "At the time", time="16:30", remind_before=0)
    c = task(client, kid, "Silent", time="16:30", remind_before=-1, must=False)
    d = task(client, kid, "No time given", time="", session="afternoon")   # afternoon default 14:00
    first = lambda hm: [n["task_id"] for n in run(hm) if n["kind"] == "remind"]      # (missed alerts are tested separately)
    assert first("13:45") == [d]
    assert first("15:30") == [a]
    assert first("16:30") == [b]
    assert c not in first("16:31") and c not in first("16:45")
    client.put("/api/settings/reminders", json={"default_remind_before": -1})  # family default off
    e = task(client, kid, "Uses default", time="18:00")
    assert first("17:45") == []
    client.put(f"/api/tasks/{e}/reminder", json={"remind_before": 5})
    assert first("17:55") == [e]


def test_skips_done_answered_not_due_and_late(client):
    dad, mom, kid = setup_family(client)
    done, no, weekly = task(client, kid, "Done"), task(client, kid, "Said no"), task(client, kid, "Mondays", freq_type="weekly", freq_days="0")
    late = task(client, kid, "Late", time="10:00")
    client.post(f"/api/tasks/{done}/mark", json={"day": D, "status": "yes"})
    client.post(f"/api/tasks/{no}/mark", json={"day": D, "status": "no"})
    assert run("16:15") == []      # done, answered No, not due on a Friday, and "Late" is long past: nothing to remind
    assert run("10:12") == []      # "Late" was due at 10:00: 12 minutes late is outside the 10 minute catch-up window


def test_catchup_window(client):
    dad, mom, kid = setup_family(client)
    t = task(client, kid, time="16:30")
    assert [n["task_id"] for n in run("16:39")] == [t]        # server was off, comes back 9 min after the due time
    t2 = task(client, kid, "Another", time="16:30")
    assert run("16:41") == []                                 # 11 min late: too old to be useful


def test_snooze(client):
    dad, mom, kid = setup_family(client)
    t = task(client, kid)
    run("16:15")
    from app import db, reminders
    with db.connect() as c:
        until = reminders.snooze(c, t, D, 10, at("16:16"))
    assert until.endswith("16:26:00")
    assert run("16:25") == []
    got = run("16:26")
    assert [(n["kind"], n["member_id"]) for n in got] == [("snooze", kid)] and "Reminder again" in got[0]["title"]
    assert run("16:27") == []
    # snoozed, then done before it comes back -> silence
    with db.connect() as c:
        reminders.snooze(c, t, D, 5, at("16:27"))
    client.post(f"/api/tasks/{t}/mark", json={"day": D, "status": "yes"})
    assert run("16:33") == []


def test_missed_must_do_alerts_parents(client):
    dad, mom, kid = setup_family(client)
    t = task(client, kid)                                      # due 16:30, grace 30 -> missed at 17:00
    opt = task(client, kid, "Optional thing", must=False, time="16:30")
    run("16:15")
    assert run("16:59") == []
    got = run("17:00")
    assert sorted((n["member_id"], n["kind"]) for n in got) == sorted([(dad, "missed"), (mom, "missed")])
    assert all(n["task_id"] == t and "Rahul hasn't done: Homework" in n["title"] for n in got)   # optional task never alerts
    assert run("17:05") == []                                  # once only
    # a parent's own missed must-do alerts only the other parent
    p = task(client, dad, "Pay bill", time="09:00")
    got = run("09:30")
    assert [(n["member_id"], n["kind"]) for n in got if n["task_id"] == p] == [(mom, "missed")]


def test_missed_alert_rules(client):
    dad, mom, kid = setup_family(client)
    a, b, c_ = task(client, kid, "A", time="10:00"), task(client, kid, "B", time="10:00"), task(client, kid, "C", time="10:00")
    client.post(f"/api/tasks/{a}/mark", json={"day": D, "status": "yes"})          # done -> no alert
    client.post(f"/api/tasks/{b}/mark", json={"day": D, "status": "no"})           # answered No -> still a missed must-do
    got = run("10:30")
    assert {n["task_id"] for n in got} == {b, c_} and {n["member_id"] for n in got} == {dad, mom}
    # too late: more than 3 hours after it became missed
    z = task(client, kid, "Z", time="06:00")
    assert all(n["task_id"] != z for n in run("10:00"))
    # settings: choose recipients, switch off, grace
    y = task(client, kid, "Y", time="12:00")
    client.put("/api/settings/reminders", json={"alert_member_ids": [mom]})
    assert [(n["member_id"]) for n in run("12:30") if n["task_id"] == y] == [mom]
    x = task(client, kid, "X", time="13:00")
    client.put("/api/settings/reminders", json={"missed_alerts": False})
    assert [n for n in run("13:40") if n["task_id"] == x] == []
    client.put("/api/settings/reminders", json={"missed_alerts": True, "missed_grace": 60, "alert_member_ids": None})
    w = task(client, kid, "W", time="14:00")
    assert [n for n in run("14:30") if n["task_id"] == w] == [] and {n["member_id"] for n in run("15:00") if n["task_id"] == w} == {dad, mom}


def test_settings_api_and_validation(client):
    dad, mom, kid = setup_family(client)
    s = client.get("/api/settings/reminders").json()
    assert s["default_remind_before"] == 15 and s["missed_grace"] == 30 and s["auto_alerts"] and s["alert_member_ids_resolved"] == [dad, mom]
    r = client.put("/api/settings/reminders", json={"default_remind_before": 30, "session_times": {"morning": "07:15"}, "alert_member_ids": [dad]}).json()
    assert r["default_remind_before"] == 30 and r["session_times"]["morning"] == "07:15" and r["session_times"]["evening"] == "19:00"
    assert r["alert_member_ids_resolved"] == [dad] and not r["auto_alerts"]
    assert client.put("/api/settings/reminders", json={"alert_member_ids": None}).json()["auto_alerts"]
    assert client.put("/api/settings/reminders", json={"session_times": {"morning": "25:99"}}).status_code == 400
    assert client.put("/api/settings/reminders", json={"session_times": {"night": "20:00"}}).status_code == 400
    assert client.put("/api/settings/reminders", json={"alert_member_ids": [999]}).status_code == 400
    assert client.put("/api/settings/reminders", json={"missed_grace": -5}).status_code == 422
    t = task(client, kid)
    assert client.put(f"/api/tasks/{t}/reminder", json={"remind_before": 45}).status_code == 200
    assert client.put(f"/api/tasks/{t}/reminder", json={"remind_before": -2}).status_code == 422
    assert client.put("/api/tasks/999/reminder", json={"remind_before": 5}).status_code == 404
    got = client.get(f"/api/members/{kid}/day", params={"day": D}).json()["sessions"]["afternoon"][0]
    assert got["remind_before"] == 45


def test_reminder_choice_survives_schedule_change(client):
    dad, mom, kid = setup_family(client)
    t = task(client, kid, remind_before=5)
    new = client.put(f"/api/tasks/{t}/frequency", json={"freq_type": "weekly", "freq_days": "4", "effective_from": D}).json()["id"]
    # same day as start? start is 11-01 so this splits; the new task keeps the lead time
    got = client.get(f"/api/members/{kid}/day", params={"day": D}).json()["sessions"]["afternoon"][0]
    assert got["id"] == new and got["remind_before"] == 5


def test_notifications_api_snooze_and_tick(client):
    from app import main
    dad, mom, kid = setup_family(client)
    t = task(client, kid)
    assert main.tick(at("16:15")) == 1
    r = client.get("/api/notifications", params={"members": str(kid)}).json()
    assert len(r["items"]) == 1 and r["unread"] == 1 and r["max_id"] == r["items"][0]["id"]
    nid = r["items"][0]["id"]
    assert client.get("/api/notifications", params={"members": str(dad)}).json()["items"] == []
    assert client.get("/api/notifications", params={"after": nid}).json()["items"] == []
    assert main.tick(at("17:00")) == 2                       # missed alert -> Dad and Mom
    after = client.get("/api/notifications", params={"after": nid}).json()["items"]
    assert sorted(i["member_id"] for i in after) == [dad, mom]
    client.post("/api/notifications/read", json={"ids": [nid]})
    assert client.get("/api/notifications", params={"members": str(kid)}).json()["unread"] == 0
    client.post("/api/notifications/read", json={"members": [dad]})
    assert client.get("/api/notifications", params={"members": str(dad)}).json()["unread"] == 0
    assert client.get("/api/notifications", params={"members": str(mom)}).json()["unread"] == 1
    assert client.get("/api/notifications", params={"members": "x"}).status_code == 400
    # snooze through the API: real clock, so just check the window and validation
    today = datetime.now().date().isoformat()
    t2 = client.post("/api/tasks", json={"member_id": kid, "title": "Today", "session": "evening", "start_date": "2026-01-01"}).json()["id"]
    u = datetime.fromisoformat(client.post(f"/api/tasks/{t2}/snooze", json={"day": today, "minutes": 10}).json()["until"])
    assert timedelta(minutes=9) < u - datetime.now() <= timedelta(minutes=10)
    assert client.post(f"/api/tasks/{t2}/snooze", json={"day": today, "minutes": 0}).status_code == 422
    assert client.post("/api/tasks/999/snooze", json={}).status_code == 404


def test_push_subscribe_deliver_and_cleanup(client, monkeypatch):
    from app import push
    dad, mom, kid = setup_family(client)
    k = client.get("/api/push/key").json()
    assert k["enabled"] and len(k["key"]) == 87 and client.get("/api/push/key").json()["key"] == k["key"]   # created once, then stable
    sub = lambda ep, ids: client.post("/api/push/subscribe", json={"endpoint": ep, "keys": {"p256dh": "p", "auth": "a"}, "member_ids": ids})
    assert sub("https://push/dad", [dad]).status_code == 200 and sub("https://push/family", [kid, dad]).status_code == 200
    assert client.post("/api/push/subscribe", json={"endpoint": "x", "keys": {}, "member_ids": []}).status_code == 400
    sent = []
    def fake(s, data, priv):
        sent.append((s["endpoint"], data["title"], data["data"]["kind"], [a["action"] for a in data["actions"]]))
        return "gone" if s["endpoint"].endswith("family") and data["data"]["kind"] == "missed" else "ok"
    monkeypatch.setattr(push, "send", fake)
    r = client.post("/api/reminders/test", json={"member_ids": [kid, dad]}).json()
    assert r == {"notified": 2, "pushed": 3}                 # kid -> family phone ; dad -> dad phone + family phone
    t = task(client, kid)
    from app import main
    sent.clear(); main.tick(at("16:15"))
    assert sent == [("https://push/family", "⏰ Homework at 16:30", "remind", ["done", "snooze"])]
    sent.clear(); main.tick(at("17:00"))                      # missed -> Dad and Mom; family phone is "gone" and gets removed
    assert ("https://push/dad", "⚠️ Rahul hasn't done: Homework", "missed", []) in sent
    from app import db
    with db.connect() as c:
        assert [r["endpoint"] for r in c.execute("SELECT endpoint FROM push_subs")] == ["https://push/dad"]
    client.post("/api/push/unsubscribe", json={"endpoint": "https://push/dad"})
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM push_subs").fetchone()[0] == 0


def test_old_database_gets_reminder_columns(tmp_path):
    import sqlite3
    from app import db
    p = str(tmp_path / "old.db")
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE members(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, phone TEXT DEFAULT '', gender TEXT NOT NULL DEFAULT 'Other', age INTEGER, role TEXT NOT NULL DEFAULT '');"
                    "CREATE TABLE tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER, title TEXT, session TEXT, time TEXT, must_do INTEGER, freq_type TEXT, freq_interval INTEGER, freq_unit TEXT, freq_days TEXT, start_date TEXT, end_date TEXT, active INTEGER);"
                    "CREATE TABLE completions(task_id INTEGER, day TEXT, status TEXT, updated_by TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', marked_at TEXT, PRIMARY KEY(task_id, day));")
    c.commit(); c.close()
    db.init(p)
    cn = db.connect(p)
    assert "remind_before" in [r["name"] for r in cn.execute("PRAGMA table_info(tasks)")]
    assert {"notifications", "push_subs", "settings", "snoozes", "reminder_log"} <= {r["name"] for r in cn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
