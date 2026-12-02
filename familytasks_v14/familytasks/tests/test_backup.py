import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta

import pytest


@pytest.fixture()
def bk(client, tmp_path, monkeypatch):
    monkeypatch.setenv("FAMILYTASKS_BACKUP_DIR", str(tmp_path / "bk"))
    from app import backup
    return backup


def test_backup_copy_contains_data_and_survives_changes(client, bk):
    client.post("/api/members", json={"name": "Rahul"})
    info = bk.make(datetime(2026, 11, 20, 3, 0))
    assert info["name"] == "familytasks-2026-11-20_0300.db" and info["created"] == "2026-11-20T03:00"
    client.post("/api/members", json={"name": "Priya"})            # changed after the backup
    c = sqlite3.connect(os.path.join(bk.folder(), info["name"]))
    assert [r[0] for r in c.execute("SELECT name FROM members")] == ["Rahul"]


def test_daily_runs_once_after_1am(client, bk):
    assert bk.ensure_daily(datetime(2026, 11, 20, 0, 59)) is False
    assert bk.ensure_daily(datetime(2026, 11, 20, 1, 0)) is True
    assert bk.ensure_daily(datetime(2026, 11, 20, 14, 0)) is False
    assert bk.ensure_daily(datetime(2026, 11, 21, 9, 30)) is True          # server was off at 1 am: first start of the day
    assert len(bk.list_all()) == 2


def test_retention_keeps_5_days(client, bk):
    start = datetime(2026, 1, 1, 3, 0)
    for i in range(40):
        bk.make(start + timedelta(days=i))
        bk.make(start + timedelta(days=i, hours=2))                        # two copies a day -> only the newest stays
    days = [b["created"][:10] for b in bk.list_all()]
    assert days == [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(39, 34, -1)]


def test_backup_settings_folder_time_and_days(client, bk, tmp_path):
    target = tmp_path / "my backups" / "here"
    r = client.put("/api/backup-settings", json={"backup_dir": str(target), "backup_time": "02:30", "backup_keep_days": 3})
    assert r.status_code == 200 and r.json()["folder"] == str(target) and os.path.isdir(target)
    assert client.get("/api/backup-settings").json()["backup_keep_days"] == 3
    name = client.post("/api/backups").json()["name"]
    assert os.path.isfile(target / name)
    assert bk.ensure_daily(datetime(2026, 12, 1, 2, 29)) is False and bk.ensure_daily(datetime(2026, 12, 1, 2, 30)) is True
    for bad in ({"backup_time": "25:99"}, {"backup_time": "abc"}, {"backup_keep_days": 0}, {"backup_keep_days": 500}):
        assert client.put("/api/backup-settings", json=bad).status_code == 400
    blocked = tmp_path / "file.txt"
    blocked.write_text("x")
    assert client.put("/api/backup-settings", json={"backup_dir": str(blocked / "sub")}).status_code == 400
    assert client.put("/api/backup-settings", json={"backup_dir": ""}).json()["folder"] == str(tmp_path / "bk")   # back to default


def test_backup_api_download_and_name_safety(client, bk):
    client.post("/api/members", json={"name": "Dad", "role": "Father"})
    r = client.post("/api/backups")
    assert r.status_code == 201
    name = r.json()["name"]
    assert client.get("/api/backups").json()["items"][0]["name"] == name
    d = client.get(f"/api/backups/{name}")
    assert d.status_code == 200 and d.content[:15] == b"SQLite format 3"
    for bad in ("../familytasks.db", "x.db", "familytasks-2026-11-20_0300.db", "..%2F..%2Fetc%2Fpasswd"):
        assert client.get(f"/api/backups/{bad}").status_code == 404


def test_backup_needs_parent_pin_when_set(client, bk):
    dad = client.post("/api/members", json={"name": "Dad", "role": "Father"}).json()["id"]
    client.put(f"/api/members/{dad}/pin", json={"pin": "1111"})
    assert client.post("/api/backups").status_code == 403 and client.get("/api/backups").status_code == 403
    tok = client.post("/api/auth/login", json={"member_id": dad, "pin": "1111"}).json()["token"]
    assert client.post("/api/backups", headers={"X-Tokens": tok}).status_code == 201


def test_restore_and_cli(client, bk, tmp_path):
    from app import db
    client.post("/api/members", json={"name": "Rahul"})
    name = bk.make()["name"]
    client.post("/api/members", json={"name": "Priya"})
    client.put("/api/members/1/pin", json={"pin": "1234"})
    env = dict(os.environ, FAMILYTASKS_DB=db.DB_PATH, FAMILYTASKS_BACKUP_DIR=bk.folder())
    root = os.path.join(os.path.dirname(__file__), "..")
    run = lambda *a: subprocess.run([sys.executable, "-m", "app.cli", *a], cwd=root, env=env, capture_output=True, text=True)
    assert "PINs removed: 1" in run("reset-pin", "rahul").stdout
    assert "Restored" in run("restore", name).stdout
    c = sqlite3.connect(db.DB_PATH)
    assert [r[0] for r in c.execute("SELECT name FROM members")] == ["Rahul"]
    assert os.path.exists(db.DB_PATH + ".before-restore")
    assert run("restore", "nonexistent.db").returncode != 0
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database")
    assert run("restore", str(bad)).returncode != 0
    assert run().returncode == 1
