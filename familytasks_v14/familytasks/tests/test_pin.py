import time
from datetime import date

import pytest

T = date.today().isoformat()


@pytest.fixture()
def fam(client):
    ids = {}
    for n, r in [("Dad", "Father"), ("Mom", "Mother"), ("Rahul", "Son"), ("Priya", "Daughter")]:
        ids[n] = client.post("/api/members", json={"name": n, "role": r, "phone": "9876543210"}).json()["id"]
    tasks = {n: client.post("/api/tasks", json={"member_id": i, "title": f"{n} task", "session": "morning", "time": "08:00", "start_date": T}).json()["id"] for n, i in ids.items()}
    return ids, tasks


def with_parent_pin(client, ids, pin="9999"):
    """Parents must set their PINs first; returns Dad's token."""
    assert client.put(f"/api/members/{ids['Dad']}/pin", json={"pin": pin}).status_code == 200
    return login(client, ids["Dad"], pin)


def test_kids_cannot_set_pin_before_a_parent(client, fam):
    ids, _ = fam
    r = client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "1234"})
    assert r.status_code == 409 and "Parents must set" in r.json()["detail"]
    with_parent_pin(client, ids)
    tok = login(client, ids["Dad"], "9999")
    assert client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "1234"}, headers=H(tok)).status_code == 200


def H(*tokens):
    return {"X-Tokens": ",".join(tokens)}


def login(client, mid, pin):
    r = client.post("/api/auth/login", json={"member_id": mid, "pin": pin})
    return r.json()["token"] if r.status_code == 200 else r


def test_no_pins_means_open(client, fam):
    ids, tasks = fam
    assert client.get("/api/auth/status").json() == {"pin_mode": False, "has_pin": [], "unlocked": [], "admin": True, "parent_pin_set": False, "parent_authed": False}
    assert client.get(f"/api/members/{ids['Rahul']}/day").status_code == 200
    assert client.get("/api/members").json()[0]["phone"] == "919876543210"


def test_kid_pin_locks_only_that_tab(client, fam):
    ids, tasks = fam
    dad = with_parent_pin(client, ids)
    assert client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "1234"}, headers=H(dad)).status_code == 200
    assert client.get(f"/api/members/{ids['Priya']}/day").status_code == 200             # others stay open
    r = client.get(f"/api/members/{ids['Rahul']}/day")
    assert r.status_code == 403 and r.headers["x-locked"] == f"member:{ids['Rahul']}"
    for call in (lambda: client.post(f"/api/tasks/{tasks['Rahul']}/mark", json={"day": T, "status": "yes"}),
                 lambda: client.delete(f"/api/tasks/{tasks['Rahul']}"),
                 lambda: client.put(f"/api/tasks/{tasks['Rahul']}/reminder", json={"remind_before": 5}),
                 lambda: client.post(f"/api/tasks/{tasks['Rahul']}/snooze", json={"day": T, "minutes": 10}),
                 lambda: client.put(f"/api/tasks/{tasks['Rahul']}/frequency", json={"freq_type": "daily"}),
                 lambda: client.post("/api/tasks", json={"member_id": ids["Rahul"], "title": "x", "session": "morning", "start_date": T}),
                 lambda: client.get("/api/reports?member=%d" % ids["Rahul"])):
        assert call().status_code == 403
    tok = login(client, ids["Rahul"], "1234")
    assert client.get(f"/api/members/{ids['Rahul']}/day", headers=H(tok)).status_code == 200
    assert client.post(f"/api/tasks/{tasks['Rahul']}/mark", json={"day": T, "status": "yes"}, headers=H(tok)).status_code == 200
    assert client.get(f"/api/members/{ids['Priya']}/day", headers=H(tok)).status_code == 200
    assert client.get("/api/auth/status", headers=H(tok)).json()["unlocked"] == [ids["Rahul"]]


def test_kid_token_cannot_open_other_locked_tab_or_admin(client, fam):
    ids, tasks = fam
    for n, pin in (("Dad", "1111"), ("Rahul", "2222"), ("Priya", "3333")):
        client.put(f"/api/members/{ids[n]}/pin", json={"pin": pin}, headers=H(login(client, ids["Dad"], "1111")) if n != "Dad" else {})
    rahul, priya = login(client, ids["Rahul"], "2222"), login(client, ids["Priya"], "3333")
    assert client.get(f"/api/members/{ids['Priya']}/day", headers=H(rahul)).status_code == 403
    assert client.get(f"/api/members/{ids['Rahul']}/day", headers=H(rahul)).status_code == 200
    # family edits are for parents once a parent has a PIN
    assert client.post("/api/members", json={"name": "Grandma"}, headers=H(rahul)).status_code == 403
    assert client.delete(f"/api/members/{ids['Priya']}", headers=H(rahul)).status_code == 403
    assert client.put("/api/settings/reminders", json={"default_remind_before": 30}, headers=H(rahul)).status_code == 403
    assert client.get("/api/reports?member=all", headers=H(rahul)).status_code == 403
    assert client.put(f"/api/members/{ids['Priya']}/pin", json={"pin": "9999"}, headers=H(rahul)).status_code == 403
    # but anyone signed in can read the family settings and achievements
    assert client.get("/api/achievements", headers=H(rahul)).status_code == 200
    assert client.get("/api/settings/reminders", headers=H(rahul)).status_code == 200
    # a parent opens everything
    dad = login(client, ids["Dad"], "1111")
    assert client.get(f"/api/members/{ids['Priya']}/day", headers=H(dad)).status_code == 200
    assert client.get("/api/reports?member=all", headers=H(dad)).status_code == 200
    assert client.post("/api/members", json={"name": "Grandma"}, headers=H(dad)).status_code == 201
    assert client.put("/api/settings/reminders", json={"default_remind_before": 30}, headers=H(dad)).status_code == 200


def test_locked_app_hides_data_without_a_token(client, fam):
    ids, tasks = fam
    client.put(f"/api/members/{ids['Dad']}/pin", json={"pin": "1111"})
    assert client.get("/api/members").json()[1]["phone"] == ""            # numbers only for signed-in phones
    assert client.get("/api/achievements").status_code == 403
    assert client.get("/api/settings/reminders").status_code == 403
    assert client.get("/api/feedback").status_code == 403
    assert client.post("/api/feedback", json={"text": "I forgot my PIN"}).status_code == 201   # anyone can still ask for help
    dad = login(client, ids["Dad"], "1111")
    assert client.get("/api/members", headers=H(dad)).json()[1]["phone"] == "919876543210"
    assert client.get("/api/auth/status", headers=H(dad)).json()["admin"] is True
    assert client.get("/api/auth/status").json()["admin"] is False


def test_wrong_pin_lockout_and_format(client, fam):
    ids, _ = fam
    dad = with_parent_pin(client, ids)
    assert client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "12"}).status_code == 400
    assert client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "12ab"}).status_code == 400
    assert client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "1234567"}).status_code == 400
    client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "1234"}, headers=H(dad))
    assert client.post("/api/auth/login", json={"member_id": ids["Priya"], "pin": "1234"}).status_code == 400    # no PIN set for Priya
    for _ in range(4):
        assert client.post("/api/auth/login", json={"member_id": ids["Rahul"], "pin": "0000"}).status_code == 401
    assert client.post("/api/auth/login", json={"member_id": ids["Rahul"], "pin": "0000"}).status_code == 401    # 5th wrong
    r = client.post("/api/auth/login", json={"member_id": ids["Rahul"], "pin": "1234"})
    assert r.status_code == 429 and "Wait" in r.json()["detail"]                                                # even the right PIN waits
    from app import auth
    auth._fails[ids["Rahul"]] = (0, time.time() - 1)
    assert client.post("/api/auth/login", json={"member_id": ids["Rahul"], "pin": "1234"}).status_code == 200


def test_change_remove_pin_and_signout(client, fam):
    ids, tasks = fam
    dad = with_parent_pin(client, ids)
    mid = ids["Rahul"]
    client.put(f"/api/members/{mid}/pin", json={"pin": "1234"}, headers=H(dad))
    tok = login(client, mid, "1234")
    assert client.put(f"/api/members/{mid}/pin", json={"pin": "5555"}).status_code == 403                       # needs proof
    assert client.put(f"/api/members/{mid}/pin", json={"pin": "5555", "current_pin": "9999"}).status_code == 403
    assert client.put(f"/api/members/{mid}/pin", json={"pin": "5555", "current_pin": "1234"}).status_code == 200
    assert client.get(f"/api/members/{mid}/day", headers=H(tok)).status_code == 403                             # old phone signed out
    tok2 = login(client, mid, "5555")
    assert client.post("/api/auth/logout", headers=H(tok2)).status_code == 200
    assert client.get(f"/api/members/{mid}/day", headers=H(tok2)).status_code == 403
    assert client.put(f"/api/members/{mid}/pin", json={"pin": None, "current_pin": "5555"}).status_code == 200
    assert client.get(f"/api/members/{mid}/day").status_code == 200                                             # open again


def test_parent_can_reset_a_forgotten_kid_pin(client, fam):
    ids, _ = fam
    client.put(f"/api/members/{ids['Mom']}/pin", json={"pin": "2468"})
    mom = login(client, ids["Mom"], "2468")
    client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "1357"}, headers=H(mom))
    assert client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "7777"}, headers=H(mom)).status_code == 200
    assert login(client, ids["Rahul"], "7777")
    assert client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": None}, headers=H(mom)).status_code == 200


def test_notifications_only_for_unlocked_people(client, fam):
    ids, tasks = fam
    dad = with_parent_pin(client, ids)
    from app import db, reminders
    from datetime import datetime
    with db.connect() as c:
        reminders.send_test(c, [ids["Rahul"], ids["Priya"]], datetime.now())
    client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "1234"}, headers=H(dad))
    got = client.get("/api/notifications").json()
    assert {n["member_id"] for n in got["items"]} == {ids["Priya"]} and got["unread"] == 1
    assert client.get(f"/api/notifications?members={ids['Rahul']}").json()["items"] == []
    tok = login(client, ids["Rahul"], "1234")
    assert {n["member_id"] for n in client.get("/api/notifications", headers=H(tok)).json()["items"]} == {ids["Rahul"], ids["Priya"]}
    client.post("/api/notifications/read", json={"members": [ids["Rahul"]]})
    assert client.get("/api/notifications", headers=H(tok)).json()["unread"] == 2         # blocked: it was not Rahul's phone


def test_pin_is_stored_hashed_and_cascade(client, fam):
    ids, _ = fam
    dad = with_parent_pin(client, ids)
    client.put(f"/api/members/{ids['Rahul']}/pin", json={"pin": "4321"}, headers=H(dad))
    from app import db
    with db.connect() as c:
        row = c.execute("SELECT * FROM pins WHERE member_id=?", (ids["Rahul"],)).fetchone()
        assert "4321" not in str(dict(row)) and len(row["hash"]) == 64
    client.delete(f"/api/members/{ids['Rahul']}", headers=H(dad))
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM pins WHERE member_id=?", (ids["Rahul"],)).fetchone()[0] == 0


def test_assetlinks(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    monkeypatch.delenv("ASSETLINKS_JSON", raising=False)
    assert c.get("/.well-known/assetlinks.json").status_code == 404
    monkeypatch.setenv("ASSETLINKS_JSON", '[{"relation":["x"]}]')
    assert c.get("/.well-known/assetlinks.json").json() == [{"relation": ["x"]}]
