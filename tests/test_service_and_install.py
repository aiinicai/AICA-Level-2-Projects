import os
import time
import xml.etree.ElementTree as ET

import pytest

import setup_installer
from aidw.cli import main as cli_main
from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths
from aidw.retention import purge
from aidw.service import watchdog

DAY = 86400


@pytest.fixture
def conn(home):
    return init_db(Paths().db_file)


def add_session(conn, user, hb, ended=None):
    conn.execute("INSERT INTO sessions(username,hostname,started_at,ended_at,last_heartbeat,"
                 "agent_version) VALUES (?,?,?,?,?,?)", (user, "PC", hb - 10, ended, hb, "t"))
    conn.commit()


def test_watchdog_states(conn):
    now = time.time()
    assert watchdog.check_agent(conn, "bob", now, 60).status == watchdog.NO_AGENT
    add_session(conn, "Bob", now - 5)
    assert watchdog.check_agent(conn, "bob", now, 60).status == watchdog.OK
    add_session(conn, "carol", now - 500)
    assert watchdog.check_agent(conn, "carol", now, 60).status == watchdog.STALE
    add_session(conn, "dave", now - 5, ended=now - 1)          # cleanly ended
    assert watchdog.check_agent(conn, "dave", now, 60).status == watchdog.NO_AGENT


def test_alert_dedupe(conn):
    now = time.time()
    assert watchdog.raise_alert_once(conn, "warning", "agent_not_running", "m", "bob", now)
    assert not watchdog.raise_alert_once(conn, "warning", "agent_not_running", "m", "bob", now + 5)
    assert watchdog.raise_alert_once(conn, "warning", "agent_not_running", "m", "carol", now + 5)
    assert watchdog.raise_alert_once(conn, "warning", "agent_not_running", "m", "bob", now + 700)


def test_retention(conn, home):
    paths = Paths()
    cfg = Config(screenshot_retention_days=30, event_retention_days=180)
    add_session(conn, "bob", time.time())
    sid = conn.execute("SELECT id FROM sessions").fetchone()[0]
    old = paths.screenshots_dir / "2020-01-01" / "bob" / "a.jpg"
    new = paths.screenshots_dir / "2099-01-01" / "bob" / "b.jpg"
    for f in (old, new):
        f.parent.mkdir(parents=True)
        f.write_bytes(b"x")
    now = time.time()
    for rel, age in (("2020-01-01/bob/a.jpg", 40), ("2099-01-01/bob/b.jpg", 1)):
        conn.execute("INSERT INTO screenshots(session_id,ts,file_path,width,height,size_bytes,"
                     "trigger) VALUES (?,?,?,?,?,?,?)", (sid, now - age * DAY, rel, 1, 1, 1, "t"))
    conn.execute("INSERT INTO events(session_id,ts,type) VALUES (?,?,?)", (sid, now - 200 * DAY, "x"))
    conn.execute("INSERT INTO events(session_id,ts,type) VALUES (?,?,?)", (sid, now - 1 * DAY, "x"))
    conn.commit()
    res = purge(conn, cfg, paths.screenshots_dir, now=now)
    assert res["screenshots_deleted"] == 1 and res["events_deleted"] == 1
    assert not old.exists() and new.exists()
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='retention_purge'").fetchone()[0] == 1


def test_retention_never_deletes_outside_root(conn, home, tmp_path):
    paths = Paths()
    paths.ensure_dirs()
    victim = tmp_path / "precious.txt"
    victim.write_text("keep")
    add_session(conn, "bob", time.time())
    sid = conn.execute("SELECT id FROM sessions").fetchone()[0]
    conn.execute("INSERT INTO screenshots(session_id,ts,file_path,width,height,size_bytes,trigger)"
                 " VALUES (?,?,?,?,?,?,?)", (sid, 1.0, "../../../precious.txt", 1, 1, 1, "t"))
    conn.commit()
    purge(conn, Config(), paths.screenshots_dir)
    assert victim.exists()


def test_task_xml_is_valid():
    xml = setup_installer.build_task_xml(r"C:\p & q\.venv\Scripts\pythonw.exe", r"C:\proj")
    root = ET.fromstring(xml.split("?>", 1)[1])               # well-formed (& escaped)
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert root.find(".//t:LogonTrigger", ns) is not None
    assert root.find(".//t:Principal/t:GroupId", ns).text == "S-1-5-32-545"
    assert root.find(".//t:RunLevel", ns).text == "LeastPrivilege"


def test_python_check():
    assert setup_installer.check_python((3, 12), 64) is None
    assert "64-bit" in setup_installer.check_python((3, 12), 32)
    assert setup_installer.check_python((3, 9), 64)
    assert setup_installer.check_python((3, 16), 64)
    assert setup_installer.check_python((3, 15), 64) is None


def test_cli_init_status_timeline_alerts(home, capsys):
    assert cli_main(["init"]) == 0
    assert Paths().config_file.exists() and Paths().db_file.exists()
    assert cli_main(["status"]) == 0
    assert "No recorder agent" in capsys.readouterr().out
    assert cli_main(["timeline"]) == 0
    assert cli_main(["alerts"]) == 0
    assert cli_main(["purge"]) == 0


def test_find_runtime_dlls(tmp_path):
    from pathlib import Path
    for n in ("python315.dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll", "other.dll"):
        (tmp_path / n).write_bytes(b"x")
    names = {d.name for d in setup_installer.find_runtime_dlls(Path(tmp_path))}
    assert names == {"python315.dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"}


def test_heartbeat_after(conn, home):
    from aidw.db import kv_set
    db = Paths().db_file
    kv_set(conn, "service_heartbeat", "1000")
    assert not setup_installer.heartbeat_after(db, 2000, 0)          # stale
    kv_set(conn, "service_heartbeat", "3000")
    assert setup_installer.heartbeat_after(db, 2000, 0)              # fresh
    assert not setup_installer.heartbeat_after(db, 9999, 0)          # nothing newer, times out
