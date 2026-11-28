import datetime as dt
import json

import pytest

from aidw import performance as perf
from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths

WEEK = dt.date(2026, 11, 25)                 # Wednesday; week = Mon 23 .. Sun 29 Nov
PREV = dt.date(2026, 11, 18)


def ts(day, sec=0):
    return dt.datetime.combine(day, dt.time(9, 0)).timestamp() + sec


class World:
    def __init__(self, conn):
        self.conn = conn
        self.sessions = {}
        self.types = {}

    def session(self, user):
        if user not in self.sessions:
            cur = self.conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,"
                                    "agent_version) VALUES (?,?,?,?,'t')", (user, "PC", 0, 0))
            self.sessions[user] = cur.lastrowid
        return self.sessions[user]

    def ptype(self, name):
        if name not in self.types:
            self.types[name] = self.conn.execute(
                "INSERT INTO process_types(name, source, created_at) VALUES (?, 'auto', 1)",
                (name,)).lastrowid
        return self.types[name]

    def run(self, user, day, active, *, ptype="Invoices", offset=0, switches=4, nr=0, inputs=600,
            contexts=("excel:invoices.xlsx", "app:tally.exe")):
        sid, tid = self.session(user), self.ptype(ptype)
        t0 = ts(day, offset)
        half = active / 2
        segs = []
        for n, (a, d) in enumerate(((t0, half - nr / 2), (t0 + half, half - nr / 2))):
            segs.append(self.conn.execute(
                "INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,end_ts,"
                "click_count,key_count) VALUES (?,?,?,0,?,?,?,?)",
                (sid, "EXCEL.EXE", "Invoices.xlsx - Excel", a, a + d, inputs // 4, inputs // 4)).lastrowid)
        if nr:
            segs.append(self.conn.execute(
                "INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,end_ts) "
                "VALUES (?,?,?,0,?,?)", (sid, "Tally.exe", "Tally (Not Responding)", t0 + active - nr,
                                         t0 + active)).lastrowid)
        iid = self.conn.execute(
            "INSERT INTO process_instances(username,day,process_type_id,start_ts,end_ts,active_sec,"
            "interrupted_sec,switches,contexts,confidence,reason,label_source) VALUES "
            "(?,?,?,?,?,?,0,?,?,0.8,'t','auto')",
            (user, day.isoformat(), tid, t0, t0 + active, active, switches, json.dumps(list(contexts)))).lastrowid
        for s in segs:
            self.conn.execute("INSERT INTO process_instance_segments(segment_id,instance_id) VALUES (?,?)", (s, iid))
        self.conn.commit()

    def idle(self, user, day, start_off, length):
        sid = self.session(user)
        self.conn.execute("INSERT INTO events(session_id,ts,type) VALUES (?,?,'idle_start')", (sid, ts(day, start_off)))
        self.conn.execute("INSERT INTO events(session_id,ts,type) VALUES (?,?,'idle_end')", (sid, ts(day, start_off + length)))
        self.conn.commit()


@pytest.fixture
def w(home):
    conn = init_db(Paths().db_file)
    world = World(conn)
    for i in range(5):
        d = WEEK + dt.timedelta(days=-2 + i)                    # Mon..Fri of the week
        world.run("alice", d, 600)
        if i == 0:
            world.run("alice", d, 600, offset=6000)        # 6 runs -> medium confidence
        world.run("alice", PREV + dt.timedelta(days=i - 2), 800)          # previous week: slower
        world.run("bob", d, 800)
        world.run("bob", d, 800, offset=3000)
        world.run("carol", d, 800)
        world.run("carol", d, 800, offset=3000)
    return world


CFG = Config()


def test_period_bounds():
    assert perf.period_bounds("week", WEEK) == (dt.date(2026, 11, 23), dt.date(2026, 11, 29))
    assert perf.period_bounds("month", WEEK) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert perf.period_bounds("month", dt.date(2026, 12, 31))[1] == dt.date(2026, 12, 31)
    assert perf.previous_period("week", dt.date(2026, 11, 23)) == (dt.date(2026, 11, 16), dt.date(2026, 11, 22))
    with pytest.raises(ValueError):
        perf.period_bounds("year", WEEK)


def test_peer_comparison_excludes_self_and_is_explained(w):
    a = perf.assess(w.conn, CFG, "alice", "week", WEEK)
    p = a["processes"][0]
    assert p["name"] == "Invoices" and p["runs"] == 6
    assert p["peer"]["runs"] == 20 and p["peer"]["colleagues"] == 2          # only bob + carol, never alice
    assert p["peer"]["status"] == "faster" and abs(p["peer"]["ratio"] - 0.75) < 1e-6
    assert any("Faster than colleagues" in o["text"] and "median" in o["evidence"]
               for o in a["observations"]["strengths"])
    assert p["own"]["status"] == "improving" and abs(p["own"]["change"] + 0.25) < 1e-6


def test_slower_employee_gets_training_note_with_evidence(w):
    b = perf.assess(w.conn, CFG, "bob", "week", WEEK)
    assert b["processes"][0]["peer"]["status"] in ("slower", "similar")
    # bob 800 vs peers (alice 600 x5, carol 800 x10): median 800 -> similar. Make him clearly slower:
    for i in range(12):
        w.run("bob", WEEK + dt.timedelta(days=-2 + i % 5), 1200, offset=6000 + i * 1500)
    b = perf.assess(w.conn, CFG, "bob", "week", WEEK)
    assert b["processes"][0]["peer"]["status"] == "slower"
    assert any("Invoices" in o["text"] for o in b["observations"]["training"])
    assert all(o["evidence"] for grp in b["observations"].values() for o in grp)     # always evidence


def test_insufficient_data_draws_no_conclusion(w):
    w.run("dave", WEEK, 500, ptype="Rare")
    w.run("dave", WEEK, 500, ptype="Rare", offset=3000)
    d = perf.assess(w.conn, CFG, "dave", "week", WEEK)
    p = d["processes"][0]
    assert p["confidence"] == "insufficient" and p["peer"]["status"] == "insufficient data"
    assert p["own"]["status"] == "insufficient data"
    assert d["indicators"][2]["value"] == "insufficient data"
    assert not any(d["observations"][k] for k in ("strengths", "bottlenecks", "training"))


def test_software_delay_is_separated_from_employee_time(w):
    w.run("alice", WEEK, 600, offset=9000, nr=300)
    a = perf.assess(w.conn, CFG, "alice", "week", WEEK)
    assert a["totals"]["software_sec"] == 300
    assert any("Not Responding" in o["text"] and "not an employee delay" in o["text"]
               for o in a["observations"]["improvements"])
    runs = perf.load_runs(w.conn, WEEK, WEEK, 30, "alice")
    slow = [r for r in runs if r.nr == 300][0]
    assert slow.work == 300 and slow.active == 600           # comparison uses work time only


def test_pauses_judged_against_kind_of_work(w):
    # review-type work (few inputs): long pauses are normal; data-entry (many inputs): they are not
    for i in range(4):
        d = WEEK + dt.timedelta(days=i - 2)
        w.run("erin", d, 1000, ptype="Review", inputs=40)
        w.idle("erin", d, 100, 300)                         # 300 s pause inside a 1000 s task -> 23%
        w.run("erin", d, 1000, ptype="Entry", inputs=9000, offset=5000)
        w.idle("erin", d, 5100, 300)
    e = perf.assess(w.conn, CFG, "erin", "week", WEEK)
    by = {p["name"]: p for p in e["processes"]}
    assert by["Review"]["pause"]["work_type"] == "review / reading" and not by["Review"]["pause"]["flagged"]
    assert by["Entry"]["pause"]["work_type"] == "data entry" and by["Entry"]["pause"]["flagged"]
    assert abs(by["Entry"]["pause"]["ratio"] - 300 / 1300) < 1e-6
    assert any("cause not known" in o["text"] for o in e["observations"]["bottlenecks"])


def test_role_scoping_used_only_when_enough_colleagues(w):
    perf.set_profile(w.conn, "alice", role="Accountant")
    perf.set_profile(w.conn, "bob", role="Accountant")
    perf.set_profile(w.conn, "carol", role="Clerk")
    a = perf.assess(w.conn, CFG, "alice", "week", WEEK)
    assert a["processes"][0]["peer"]["scope"] == "all colleagues"        # only one Accountant colleague
    perf.set_profile(w.conn, "carol", role="Accountant")
    perf.set_profile(w.conn, "dan", role="Accountant")
    for i in range(3):
        w.run("dan", WEEK + dt.timedelta(days=i - 2), 800)
        w.run("dan", WEEK + dt.timedelta(days=i - 2), 800, offset=3000)
    a = perf.assess(w.conn, CFG, "alice", "week", WEEK)
    assert "role 'Accountant'" in a["processes"][0]["peer"]["scope"]


def test_no_overall_score_no_ranking_and_json_safe(w):
    a = perf.assess(w.conn, CFG, "alice", "week", WEEK)
    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield str(k).lower()
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)
    assert not {k for k in keys(a) if any(b in k for b in ("score", "rank", "grade", "rating"))}
    json.dumps(a)
    assert len(a["limits"]) >= 5


def test_quality_records_validated_and_reported(w):
    a = perf.assess(w.conn, CFG, "alice", "week", WEEK)
    assert a["quality"]["measured"] is False and "Not measured" in a["quality"]["note"]
    for bad in (dict(items_checked=0, errors_found=0), dict(items_checked=10, errors_found=11),
                dict(items_checked=10, errors_found=1, rework_items=11)):
        with pytest.raises(ValueError):
            perf.add_quality_record(w.conn, "alice", WEEK, WEEK, **bad)
    with pytest.raises(ValueError):
        perf.add_quality_record(w.conn, "alice", WEEK, PREV, items_checked=5, errors_found=0)
    perf.add_quality_record(w.conn, "alice", WEEK, WEEK, items_checked=40, errors_found=2, rework_items=3)
    q = perf.assess(w.conn, CFG, "alice", "week", WEEK)["quality"]
    assert q["measured"] and abs(q["accuracy"] - 0.95) < 1e-9 and q["reliable"]
    perf.add_quality_record(w.conn, "frank", WEEK, WEEK, items_checked=5, errors_found=0)
    assert perf.assess(w.conn, CFG, "frank", "week", WEEK)["quality"]["reliable"] is False


def test_contest_lifecycle_and_report_visibility(w):
    cid = perf.add_contest(w.conn, "alice", "week", dt.date(2026, 11, 23), "process:Invoices",
                           "That week I trained a new colleague", "admin")
    a = perf.assess(w.conn, CFG, "alice", "week", WEEK)
    assert [c["status"] for c in a["contests"]] == ["open"]
    with pytest.raises(ValueError):
        perf.resolve_contest(w.conn, cid, "adjusted", "  ", "admin")        # note required
    with pytest.raises(ValueError):
        perf.resolve_contest(w.conn, cid, "deleted", "x", "admin")
    perf.resolve_contest(w.conn, cid, "adjusted", "Training time confirmed by manager", "admin")
    with pytest.raises(ValueError):
        perf.resolve_contest(w.conn, cid, "upheld", "again", "admin")
    a = perf.assess(w.conn, CFG, "alice", "week", WEEK)
    assert a["contests"][0]["status"] == "adjusted" and a["contests"][0]["resolution_note"]
    with pytest.raises(ValueError):
        perf.add_contest(w.conn, "alice", "week", dt.date(2026, 11, 23), "x", " ", "admin")
    assert w.conn.execute("SELECT COUNT(*) FROM audit_log WHERE action IN "
                          "('assessment_contested','contest_resolved')").fetchone()[0] == 2


def test_automation_and_repetition_flags(w):
    for i in range(12):
        w.run("gina", WEEK + dt.timedelta(days=(i % 5) - 2), 500, ptype="Posting", switches=10,
              inputs=12000, offset=i * 700)
    g = perf.assess(w.conn, CFG, "gina", "week", WEEK)
    texts = " ".join(o["text"] for o in g["observations"]["automation"])
    assert "manual data transfer" in texts and "candidate for automation" in texts


def test_profile_validation(w):
    with pytest.raises(ValueError):
        perf.set_profile(w.conn, " ")
    with pytest.raises(ValueError):
        perf.set_profile(w.conn, "x", role="r" * 100)


# ------------------------------------------------------------------ report
def test_report_files_and_content(w, tmp_path):
    from aidw import perf_report
    perf.set_profile(w.conn, "alice", display_name="Alice Rao", role="Accountant", department="Finance")
    perf.add_contest(w.conn, "alice", "week", dt.date(2026, 11, 23), "process:Invoices", "I trained a colleague", "admin")
    files, a = perf_report.generate_report(w.conn, CFG, tmp_path, "alice", "week", WEEK, actor="tester")
    assert [f.suffix for f in files] == [".docx", ".pdf"] and all(f.stat().st_size > 2000 for f in files)
    from docx import Document
    d = Document(files[0])
    text = "\n".join(p.text for p in d.paragraphs)
    assert "Weekly performance review: Alice Rao - Accountant, Finance" in text
    assert "DRAFT FOR HUMAN REVIEW" in text and "not a decision" in text
    assert "Faster than colleagues on Invoices" in text and "Evidence:" in text
    assert "Not measured" in text                                   # accuracy needs reviewer records
    cells = [c.text for t in d.tables for r in t.rows for c in r.cells]
    assert "faster (0.75x) [medium]" in cells and "improving (-25%)" in cells
    assert "I trained a colleague" in cells and "awaiting review" in cells
    assert files[1].read_bytes()[:5] == b"%PDF-"
    assert w.conn.execute("SELECT COUNT(*) FROM performance_reports").fetchone()[0] == 1
    assert w.conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='performance_report_generated'").fetchone()[0] == 1
    with pytest.raises(ValueError):
        perf_report.generate_report(w.conn, CFG, tmp_path, "alice", "week", WEEK, formats=("exe",))


def test_report_for_employee_without_data_is_honest(w, tmp_path):
    from aidw import perf_report
    files, a = perf_report.generate_report(w.conn, CFG, tmp_path, "nobody", "month", WEEK)
    from docx import Document
    text = "\n".join(p.text for p in Document(files[0]).paragraphs)
    assert "No process runs were observed" in text and "None identified" in text


# --------------------------------------------------------------------- CLI
def test_cli_flow(w, tmp_path, capsys, monkeypatch):
    from aidw import cli
    w.conn.close() if False else None
    assert cli.main(["employee", "alice", "--role", "Accountant", "--name", "Alice Rao"]) == 0
    assert cli.main(["quality", "alice", "--start", "2026-11-23", "--end", "2026-11-29",
                     "--items", "30", "--errors", "1"]) == 0
    assert cli.main(["quality", "alice", "--start", "2026-11-23", "--end", "2026-11-29",
                     "--items", "3", "--errors", "9"]) == 1
    assert cli.main(["contest", "add", "--user", "alice", "--date", "2026-11-25", "--subject", "Invoices",
                     "--comment", "special case"]) == 0
    assert cli.main(["contest", "list"]) == 0
    assert cli.main(["contest", "adjusted", "--id", "1", "--note", "ok"]) == 0
    assert cli.main(["contest", "adjusted", "--id", "1", "--note", "again"]) == 1
    assert cli.main(["performance", "--date", "2026-11-25", "--user", "alice"]) == 0
    out = capsys.readouterr().out
    assert "Written:" in out and ".pdf" in out and "Contest #1 recorded" in out
    assert cli.main(["performance", "--date", "bad"]) == 1
