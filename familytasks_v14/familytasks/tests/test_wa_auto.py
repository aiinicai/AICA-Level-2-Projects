from datetime import date, datetime

import pytest

T = date.today()


@pytest.fixture()
def fam(client):
    ids = {}
    for n, r, ph in [("Dad", "Father", "9876543210"), ("Mom", "Mother", "9876543211"), ("Rahul", "Son", "9876543212")]:
        ids[n] = client.post("/api/members", json={"name": n, "role": r, "phone": ph}).json()["id"]
    client.post("/api/tasks", json={"member_id": ids["Rahul"], "title": "Homework", "session": "afternoon", "time": "16:00", "must_do": True, "start_date": T.isoformat()})
    client.post("/api/tasks", json={"member_id": ids["Dad"], "title": "Walk", "session": "morning", "start_date": T.isoformat(), "must_do": False})
    return ids


def cfg(client, **kw):
    base = {"wa_phone_id": "123456", "wa_token": "SECRET-TOKEN", "wa_template": "daily_tasks", "wa_auto_enabled": True}
    return client.put("/api/wa-auto", json={**base, **kw})


def run_at(hhmm, sender):
    from app import db, wa
    from app.main import tasks_for_day
    h, m = map(int, hhmm.split(":"))
    now = datetime(T.year, T.month, T.day, h, m)
    with db.connect() as c:
        return wa.run(c, now, tasks_for_day, sender=sender)


def test_settings_validation_and_token_never_returned(client, fam):
    assert client.put("/api/wa-auto", json={"wa_auto_enabled": True}).status_code == 400          # not configured yet
    assert client.put("/api/wa-auto", json={"wa_auto_time": "5am"}).status_code == 400
    assert client.put("/api/wa-auto", json={"wa_phone_id": "abc"}).status_code == 400
    r = cfg(client).json()
    assert r["configured"] and r["has_token"] and "wa_token" not in r and "SECRET-TOKEN" not in str(r)
    assert r["wa_auto_time"] == "05:00" and [x["name"] for x in r["recipients"]] == ["Dad", "Mom"]
    assert "SECRET-TOKEN" not in str(client.get("/api/wa-auto").json())
    assert client.put("/api/wa-auto", json={"wa_token": ""}).json()["has_token"] is True          # empty keeps it
    assert client.put("/api/wa-auto", json={"wa_token": "-"}).json()["has_token"] is False         # "-" clears it


def test_sends_once_at_5_to_dad_and_mom_only(client, fam):
    cfg(client)
    calls = []
    sender = lambda st, phone, text: calls.append((phone, text))
    assert run_at("04:59", sender) == [] and calls == []
    assert run_at("05:00", sender) == ["Dad", "Mom"]
    assert [p for p, _ in calls] == ["919876543210", "919876543211"]
    assert "Homework" in calls[0][1] and "Walk" in calls[0][1] and "\n" not in calls[0][1] and "Rahul:" in calls[0][1]
    assert run_at("05:01", sender) == [] and run_at("07:00", sender) == [] and len(calls) == 2    # once per day


def test_late_start_after_pc_was_off_but_not_after_window(client, fam):
    cfg(client)
    sender = lambda st, phone, text: None
    assert run_at("08:30", sender) == []                                                           # more than 3 h late: skipped
    assert run_at("07:30", sender) == ["Dad", "Mom"]


def test_failure_is_retried_and_reported(client, fam):
    cfg(client)
    state = {"fail": True}

    def sender(st, phone, text):
        if state["fail"] and phone.endswith("11"):
            raise RuntimeError("WhatsApp refused: template not approved")

    assert run_at("05:00", sender) == ["Dad"]
    assert run_at("05:02", sender) == []                                                          # waits 5 minutes before retrying
    last = client.get("/api/wa-auto").json()["last"]
    assert last["sent"] == [fam["Dad"]] and "template not approved" in last["errors"][str(fam["Mom"])]
    state["fail"] = False
    assert run_at("05:06", sender) == ["Mom"]
    assert run_at("05:20", sender) == []


def test_missing_phone_reported_and_disabled_does_nothing(client, fam):
    client.put(f"/api/members/{fam['Mom']}", json={"name": "Mom", "role": "Mother", "phone": ""})
    cfg(client)
    assert run_at("05:00", lambda *a: None) == ["Dad"]
    assert "No phone" in client.get("/api/wa-auto").json()["last"]["errors"][str(fam["Mom"])]
    client.put("/api/wa-auto", json={"wa_auto_enabled": False})
    assert run_at("05:00", lambda *a: (_ for _ in ()).throw(AssertionError("must not send"))) == []


def test_prompt_is_replaced_by_auto_send(client, fam):
    from app import db, reminders
    with db.connect() as c:
        made = reminders.process(c, datetime(T.year, T.month, T.day, 5, 5))
    assert any(n["kind"] == "digest" for n in made)                                               # before the auto-send is on: the tap prompt
    from datetime import timedelta
    with db.connect() as c:
        reminders.save_settings(c, {"digest_last": ""})
    cfg(client)
    with db.connect() as c:
        made = reminders.process(c, datetime(T.year, T.month, T.day, 5, 6))
    assert not any(n["kind"] == "digest" for n in made)


def test_needs_parent_pin_when_set(client, fam):
    client.put(f"/api/members/{fam['Dad']}/pin", json={"pin": "1111"})
    assert client.get("/api/wa-auto").status_code == 403 and client.put("/api/wa-auto", json={}).status_code == 403
    assert client.post("/api/wa-auto/test").status_code == 403


def test_cloud_api_payload(monkeypatch):
    import json, urllib.request
    from app import wa
    seen = {}

    class R:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): pass

    def fake(req, timeout=0):
        seen["url"], seen["auth"], seen["body"] = req.full_url, req.headers["Authorization"], json.loads(req.data)
        return R()

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    wa.send_cloud_api({"wa_phone_id": "999", "wa_token": "T", "wa_template": "daily_tasks", "wa_lang": "hi"}, "+91 98765 43210", "hello")
    assert seen["url"].endswith("/999/messages") and seen["auth"] == "Bearer T"
    b = seen["body"]
    assert b["to"] == "919876543210" and b["template"]["name"] == "daily_tasks" and b["template"]["language"]["code"] == "hi"
    assert b["template"]["components"][0]["parameters"][0]["text"] == "hello"
