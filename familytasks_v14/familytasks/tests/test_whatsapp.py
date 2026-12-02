import os
import sqlite3
import tempfile

from test_reminders import at, run, setup_family


def test_phone_numbers(client):
    r = client.post("/api/members", json={"name": "Rahul", "phone": "98765 43210"})
    assert r.json()["phone"] == "919876543210"
    rid = r.json()["id"]
    assert client.get("/api/members").json()[0]["phone"] == "919876543210"
    # editing without a phone keeps the saved number (the Family tab does this)
    client.put(f"/api/members/{rid}", json={"name": "Rahul", "gender": "Male", "age": 14, "role": "Son"})
    assert client.get("/api/members").json()[0]["phone"] == "919876543210"
    # country code, plus sign, leading zero
    assert client.put(f"/api/members/{rid}", json={"name": "Rahul", "phone": "+91 98765-43210"}).json()["phone"] == "919876543210"
    assert client.put(f"/api/members/{rid}", json={"name": "Rahul", "phone": "09876543210"}).json()["phone"] == "919876543210"
    assert client.put(f"/api/members/{rid}", json={"name": "Rahul", "phone": "12345"}).status_code == 400
    assert client.put(f"/api/members/{rid}", json={"name": "Rahul", "phone": ""}).json()["phone"] == ""


def test_digest_settings_validation(client):
    s = client.get("/api/settings/reminders").json()
    assert s["digest_enabled"] is True and s["digest_time"] == "05:00" and s["message_lang"] == "en"
    assert client.put("/api/settings/reminders", json={"digest_time": "7am"}).status_code == 400
    assert client.put("/api/settings/reminders", json={"message_lang": "fr"}).status_code == 422
    out = client.put("/api/settings/reminders", json={"digest_time": "06:30", "message_lang": "hi", "digest_enabled": False}).json()
    assert out["digest_time"] == "06:30" and out["message_lang"] == "hi" and out["digest_enabled"] is False


def test_daily_prompt_goes_to_parents_once(client):
    dad, mom, kid = setup_family(client)
    assert [n for n in run("04:59") if n["kind"] == "digest"] == []
    got = [n for n in run("05:00") if n["kind"] == "digest"]
    assert sorted(n["member_id"] for n in got) == sorted([dad, mom])
    assert got[0]["title"].startswith("📤")
    assert run("05:05") == [] and run("07:00") == []                 # only once per day
    assert [n for n in run("08:30") if n["kind"] == "digest"] == []  # outside the 3 hour window anyway


def test_daily_prompt_off_and_late_start(client):
    dad, mom, kid = setup_family(client)
    client.put("/api/settings/reminders", json={"digest_enabled": False})
    assert run("07:30") == []
    client.put("/api/settings/reminders", json={"digest_enabled": True, "digest_time": "08:00"})
    assert [n["kind"] for n in run("09:40")] == ["digest", "digest"]  # server was off at 08:00: still prompts within 3 hours


def test_old_database_is_upgraded(tmp_path, monkeypatch):
    """A database from step 3-5 (notifications without 'digest', members without phone) is upgraded in place."""
    path = str(tmp_path / "old.db")
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE members (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, gender TEXT NOT NULL DEFAULT 'Other', age INTEGER, role TEXT NOT NULL DEFAULT '');
    CREATE TABLE notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
      kind TEXT NOT NULL CHECK (kind IN ('remind','snooze','missed','test')), task_id INTEGER, day TEXT, title TEXT NOT NULL,
      body TEXT NOT NULL DEFAULT '', owner TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0);
    INSERT INTO members(name) VALUES ('Dad');
    INSERT INTO notifications(member_id,kind,title,created_at) VALUES (1,'test','old one','2026-11-19T10:00:00');
    """)
    c.commit(); c.close()
    from app import db
    db.init(path)
    conn = db.connect(path)
    assert conn.execute("SELECT title FROM notifications").fetchone()["title"] == "old one"
    conn.execute("INSERT INTO notifications(member_id,kind,title,created_at) VALUES (1,'digest','new','2026-11-20T07:00:00')")
    assert "phone" in [r["name"] for r in conn.execute("PRAGMA table_info(members)")]
    db.init(path)                                                     # running it again changes nothing
    assert conn.execute("SELECT COUNT(*) AS n FROM notifications").fetchone()["n"] == 2
