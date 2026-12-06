import datetime as dt

import pytest

from aidw import discovery as d
from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths

BASE = dt.datetime(2026, 11, 27, 9, 0, 0).timestamp()
DAY = dt.date(2026, 11, 27)


def seg(i, t0, dur, app, title, domain=None, excluded=0):
    return dict(id=i, start_ts=BASE + t0, end_ts=BASE + t0 + dur, app_name=app,
                window_title=title, url_domain=domain, excluded=excluded)


# ------------------------------------------------------------- context keys
def test_context_keys():
    c = d.context_of("EXCEL.EXE", "Sales.xlsx - Excel", None)
    assert (c.key, c.level) == ("excel:sales.xlsx", "document")
    assert d.context_of("EXCEL.EXE", "Sales.xlsx  -  Protected View - Excel", None).key == "excel:sales.xlsx"
    assert d.context_of("EXCEL.EXE", "Excel", None).level == "app"
    assert d.context_of("chrome.exe", "Inbox - Google Chrome", "mail.google.com").key == "web:mail.google.com"
    assert d.context_of("chrome.exe", "x", None).key == "web:unknown"
    assert d.context_of("Tally.exe", "Gateway of Tally", None).key == "app:tally.exe"
    assert d.context_of("notepad.exe", "notes.txt - Notepad", None).key == "notepad:notes.txt"


def test_normalisation_makes_daily_files_one_type():
    a = d.normalise_key("excel:sales 27-nov-2026.xlsx")
    assert a == d.normalise_key("excel:sales 28-nov-2026.xlsx")
    assert d.normalise_key("excel:payroll.xlsx") != a
    assert d.generalise_label("Excel: Sales 27-Nov-2026.xlsx") == "Excel: Sales.xlsx"


def test_transient_windows_ignored():
    assert d.is_transient("explorer.exe", "Task Switching") and d.is_transient("pythonw.exe", "x")
    assert not d.is_transient("explorer.exe", "Reports - File Explorer")


# ------------------------------------------------------------- grouping logic
def test_same_app_different_documents_are_different_processes():
    segs = [seg(1, 0, 300, "EXCEL.EXE", "Sales.xlsx - Excel"),
            seg(2, 300, 300, "EXCEL.EXE", "Payroll.xlsx - Excel")]
    out = d.discover(segs, 1800, 3)
    assert len(out) == 2 and {next(iter(i.contexts)) for i in out} == {"excel:sales.xlsx", "excel:payroll.xlsx"}


def test_interruption_and_resumption_stay_one_process():
    segs = [seg(1, 0, 300, "EXCEL.EXE", "Sales.xlsx - Excel"),
            seg(2, 300, 120, "chrome.exe", "Inbox", "mail.google.com"),
            seg(3, 420, 300, "EXCEL.EXE", "Sales.xlsx - Excel")]
    out = d.discover(segs, 1800, 3)
    sales = [i for i in out if "excel:sales.xlsx" in i.contexts]
    assert len(sales) == 1 and sales[0].seg_ids == [1, 3]
    assert sales[0].interruptions == 1 and sales[0].interrupted == 120 and sales[0].active == 600
    assert "resumed after 1 interruption" in sales[0].reason()


def test_long_gap_starts_new_instance():
    segs = [seg(1, 0, 300, "EXCEL.EXE", "Sales.xlsx - Excel"),
            seg(2, 300 + 3 * 3600, 300, "EXCEL.EXE", "Sales.xlsx - Excel")]
    assert len(d.discover(segs, 1800, 3)) == 2


def test_quick_flipping_links_contexts_into_one_process():
    segs, t = [], 0
    for n in range(4):                       # copy figures Excel -> Tally, four times
        segs.append(seg(2 * n + 1, t, 40, "EXCEL.EXE", "Sales.xlsx - Excel")); t += 40
        segs.append(seg(2 * n + 2, t, 40, "Tally.exe", "Gateway of Tally")); t += 40
    out = d.discover(segs, 1800, 3)
    assert len(out) == 1
    assert set(out[0].contexts) == {"excel:sales.xlsx", "app:tally.exe"}
    assert any("linked" in e and "quick switches" in e for e in out[0].link_evidence)


def test_occasional_switch_does_not_link():
    segs = [seg(1, 0, 600, "EXCEL.EXE", "Sales.xlsx - Excel"),
            seg(2, 600, 600, "Tally.exe", "Gateway of Tally"),
            seg(3, 1200, 600, "EXCEL.EXE", "Sales.xlsx - Excel")]
    assert len(d.discover(segs, 1800, 3)) == 2


def test_excluded_and_transient_never_in_instances():
    segs = [seg(1, 0, 100, "chrome.exe", "[excluded]", None, excluded=1),
            seg(2, 100, 5, "explorer.exe", "Task Switching"),
            seg(3, 105, 100, "EXCEL.EXE", "Sales.xlsx - Excel")]
    out = d.discover(segs, 1800, 3)
    assert [i.seg_ids for i in out] == [[3]]


def test_every_kept_segment_in_exactly_one_instance():
    import random
    rnd = random.Random(1)
    apps = [("EXCEL.EXE", "A.xlsx - Excel"), ("EXCEL.EXE", "B.xlsx - Excel"),
            ("Tally.exe", "Gateway"), ("chrome.exe", "x")]
    segs, t = [], 0
    for i in range(1, 200):
        a = rnd.choice(apps)
        dur = rnd.randint(1, 200)
        segs.append(seg(i, t, dur, a[0], a[1], "mail.google.com" if a[0] == "chrome.exe" else None))
        t += dur + rnd.randint(0, 100)
    out = d.discover(segs, 1800, 3)
    ids = sorted(i for inst in out for i in inst.seg_ids)
    assert ids == list(range(1, 200))


# ------------------------------------------------------------- persistence
@pytest.fixture
def db(home):
    conn = init_db(Paths().db_file)
    conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version)"
                 " VALUES ('alice','PC',?,?,'t')", (BASE, BASE))
    conn.commit()
    return conn


def put(conn, day_offset, items):
    for n, (t0, dur, app, title, dom) in enumerate(items):
        conn.execute("INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,"
                     "end_ts,url_domain) VALUES (1,?,?,0,?,?,?)",
                     (app, title, BASE + day_offset * 86400 + t0, BASE + day_offset * 86400 + t0 + dur, dom))
    conn.commit()


def test_run_discovery_and_daily_files_share_one_type(db):
    put(db, 0, [(0, 300, "EXCEL.EXE", "Sales 27-Nov.xlsx - Excel", None)])
    put(db, 1, [(0, 400, "EXCEL.EXE", "Sales 28-Nov.xlsx - Excel", None)])
    cfg = Config()
    s1 = d.run_discovery(db, cfg, DAY)
    s2 = d.run_discovery(db, cfg, DAY + dt.timedelta(days=1))
    assert s1["instances"] == 1 and s2["instances"] == 1
    assert db.execute("SELECT COUNT(*) FROM process_types").fetchone()[0] == 1
    name = db.execute("SELECT name FROM process_types").fetchone()[0]
    assert name == "Excel: Sales.xlsx"


def test_rerun_is_idempotent(db):
    put(db, 0, [(0, 300, "EXCEL.EXE", "Sales.xlsx - Excel", None),
                (300, 100, "Tally.exe", "Gateway of Tally", None)])
    cfg = Config()
    d.run_discovery(db, cfg, DAY)
    d.run_discovery(db, cfg, DAY)
    assert db.execute("SELECT COUNT(*) FROM process_instances").fetchone()[0] == 2
    assert db.execute("SELECT COUNT(*) FROM process_instance_segments").fetchone()[0] == 2


def test_admin_reassignment_is_remembered(db):
    put(db, 0, [(0, 300, "EXCEL.EXE", "Sales.xlsx - Excel", None)])
    put(db, 1, [(0, 300, "EXCEL.EXE", "Sales.xlsx - Excel", None)])
    cfg = Config()
    d.run_discovery(db, cfg, DAY)
    iid = db.execute("SELECT id FROM process_instances").fetchone()[0]
    d.reassign_instance(db, cfg, iid, "Daily sales reporting", "admin")
    row = d.list_instances(db, DAY)[0]
    assert row["process_name"] == "Daily sales reporting" and row["label_source"] == "rule"
    assert row["confidence"] == 1.0 and "administrator rule" in row["reason"]
    # applies to another day automatically
    d.run_discovery(db, cfg, DAY + dt.timedelta(days=1))
    assert d.list_instances(db, DAY + dt.timedelta(days=1))[0]["process_name"] == "Daily sales reporting"
    assert db.execute("SELECT COUNT(*) FROM audit_log WHERE action='process_reassigned'").fetchone()[0] == 1


def test_reassign_validation(db):
    put(db, 0, [(0, 300, "EXCEL.EXE", "Sales.xlsx - Excel", None)])
    d.run_discovery(db, Config(), DAY)
    iid = db.execute("SELECT id FROM process_instances").fetchone()[0]
    with pytest.raises(ValueError):
        d.reassign_instance(db, Config(), iid, " ", "admin")
    with pytest.raises(ValueError):
        d.reassign_instance(db, Config(), 9999, "Valid name", "admin")


def test_excluded_time_reported_not_classified(db):
    db.execute("INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,end_ts)"
               " VALUES (1,'chrome.exe','[excluded]',1,?,?)", (BASE, BASE + 120))
    db.commit()
    stats = d.run_discovery(db, Config(), DAY)
    assert stats["instances"] == 0 and stats["excluded_sec"] == 120


def test_adjacent_window_is_not_an_interruption():
    segs = [seg(1, 0, 300, "EXCEL.EXE", "Sales.xlsx - Excel"),
            seg(2, 300, 300, "Tally.exe", "Gateway of Tally")]
    out = d.discover(segs, 1800, 3)
    assert all(i.interruptions == 0 and i.interrupted == 0 for i in out)
    assert "interruption" not in out[0].reason()


def test_explorer_folders_are_one_activity_and_system_programs_ignored():
    a = d.context_of("explorer.exe", "Program Files - File Explorer", None)
    b = d.context_of("explorer.exe", "logs - File Explorer", None)
    assert a.key == b.key == "app:explorer.exe"
    for proc in ("csrss.exe", "CSRSS.EXE", "winlogon.exe", "consent.exe"):
        assert d.is_transient(proc, "")
    segs = [seg(1, 0, 5, "csrss.exe", ""), seg(2, 5, 40, "explorer.exe", "build - File Explorer"),
            seg(3, 45, 40, "explorer.exe", "logs - File Explorer")]
    out = d.discover(segs, 1800, 3)
    assert len(out) == 1 and out[0].seg_ids == [2, 3]


def test_short_runs_hidden_from_lists(db):
    put(db, 0, [(0, 10, "EXCEL.EXE", "Tiny.xlsx - Excel", None),
                (100, 300, "EXCEL.EXE", "Big.xlsx - Excel", None)])
    d.run_discovery(db, Config(), DAY)
    assert len(d.list_instances(db, DAY)) == 2
    shown = d.list_instances(db, DAY, min_sec=30)
    assert [r["process_name"] for r in shown] == ["Excel: Big.xlsx"]
    from aidw import docgen
    assert [r["name"] for r in docgen.list_types_summary(db, min_sec=30)] == ["Excel: Big.xlsx"]
    assert len(docgen.list_types_summary(db, min_sec=0)) == 2
    tiny = db.execute("SELECT id FROM process_types WHERE name='Excel: Tiny.xlsx'").fetchone()[0]
    with pytest.raises(ValueError, match="at least 30 seconds"):
        docgen.build_model(db, tiny, min_sec=30)
