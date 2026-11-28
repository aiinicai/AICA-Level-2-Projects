import datetime as dt
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_performance import PREV, WEEK, World, ts  # noqa: E402

from aidw import dashboard, performance as perf
from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths

CFG = Config()
NOW = ts(WEEK, 40000)


@pytest.fixture
def w(home):
    world = World(init_db(Paths().db_file))
    for i in range(3):
        d = WEEK + dt.timedelta(days=-2 + i)
        for u, act in (("zed", 700), ("alice", 600), ("bob", 800)):
            world.run(u, d, act)
    world.run("alice", WEEK, 600, offset=9000, nr=700)
    return world


def test_build_is_factual_and_alphabetical(w):
    d = dashboard.build(w.conn, CFG, "week", WEEK, now=NOW)
    assert [e["username"] for e in d["employees"]] == ["alice", "bob", "zed"]
    assert d["totals"]["employees"] == 3 and d["totals"]["runs"] == 10
    assert d["totals"]["active_sec"] > 0 and d["start"] == "2026-11-23"
    assert [p["name"] for p in d["processes"]] == ["Invoices"] and d["processes"][0]["employees"] == 3
    alice = d["employees"][0]
    assert alice["software_sec"] == 700 and alice["runs"] == 4 and alice["days"] == 3
    blob = " ".join(map(str, _keys(d)))
    assert not any(b in blob for b in ("score", "rank", "grade", "rating", "best", "worst"))
    assert len(d["daily"]) == 14 and d["daily"][-1]["day"] == "2026-11-29"


def _keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield str(k).lower()
            yield from _keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keys(v)


def test_attention_items_have_reasons(w):
    w.conn.execute("INSERT INTO alerts(ts,severity,kind,message) VALUES (?, 'critical','tamper','x')", (NOW,))
    w.conn.execute("INSERT INTO alerts(ts,severity,kind,message) VALUES (?, 'warning','gap','y')", (NOW,))
    cid = perf.add_contest(w.conn, "bob", "week", dt.date(2026, 11, 23), "Invoices", "unfair", "admin")
    w.conn.execute("UPDATE assessment_contests SET created_at = ? WHERE id = ?", (NOW - 9 * 86400, cid))
    w.conn.commit()
    d = dashboard.build(w.conn, CFG, "week", WEEK, now=NOW)
    texts = " | ".join(i["text"] for i in d["attention"])
    assert "never reported" in texts                        # no service heartbeat in the test database
    assert "1 critical alert" in texts and "1 warning alert" in texts
    assert f"Contest #{cid} by bob has been open 9 days" in texts
    assert "alice: software was 'Not Responding'" in texts
    assert "no role set" in texts and "has no details written" in texts
    assert all(i["why"] and i["severity"] in ("critical", "warning", "info") for i in d["attention"])


def test_service_and_agent_health(w):
    w.conn.execute("INSERT INTO kv(key,value,updated_at) VALUES ('service_heartbeat', ?, ?)", (str(NOW - 10), NOW))
    w.conn.execute("UPDATE sessions SET last_heartbeat = ? WHERE username = 'zed'", (NOW - 5,))
    w.conn.execute("UPDATE sessions SET last_heartbeat = ? WHERE username = 'alice'", (NOW - 500,))
    w.conn.execute("UPDATE sessions SET ended_at = ? WHERE username = 'bob'", (NOW - 100,))   # ended: not listed
    w.conn.commit()
    h = dashboard.health(w.conn, CFG, now=NOW)
    assert h["service_ok"] and len(h["agents"]) == 2
    assert {a["username"]: a["alive"] for a in h["agents"]} == {"alice": False, "zed": True}
    d = dashboard.build(w.conn, CFG, "week", WEEK, now=NOW)
    texts = " | ".join(i["text"] for i in d["attention"])
    assert "never reported" not in texts and "has not reported for" in texts
    w.conn.execute("UPDATE kv SET value = ? WHERE key='service_heartbeat'", (str(NOW - 1000),))
    w.conn.commit()
    assert not dashboard.health(w.conn, CFG, now=NOW)["service_ok"]


def test_acknowledge_alerts_audited(w):
    for _ in range(3):
        w.conn.execute("INSERT INTO alerts(ts,severity,kind,message) VALUES (?, 'warning','k','m')", (NOW,))
    w.conn.commit()
    assert dashboard.acknowledge_alerts(w.conn, "admin", 1) == 1
    assert dashboard.acknowledge_alerts(w.conn, "admin", 1) == 0          # already done
    assert dashboard.acknowledge_alerts(w.conn, "admin") == 2
    assert w.conn.execute("SELECT COUNT(*) FROM alerts WHERE acknowledged=0").fetchone()[0] == 0
    assert w.conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='alerts_acknowledged'").fetchone()[0] == 2


def test_empty_database_and_text_output(home):
    conn = init_db(Paths().db_file)
    d = dashboard.build(conn, CFG, "month", WEEK, now=NOW)
    assert d["employees"] == [] and d["totals"]["active_sec"] == 0
    txt = dashboard.to_text(d)
    assert "DASHBOARD - month 2026-11-01 to 2026-11-30" in txt and "never reported" in txt


def test_text_and_json_for_real_data(w):
    d = dashboard.build(w.conn, CFG, "week", WEEK, now=NOW)
    txt = dashboard.to_text(d)
    assert txt.index("alice") < txt.index("bob") < txt.index("zed") and "EMPLOYEES (alphabetical)" in txt
    import json
    assert json.loads(dashboard.to_json(d))["totals"]["employees"] == 3


def test_cli_dashboard_and_ack(w, capsys):
    from aidw import cli
    w.conn.execute("INSERT INTO alerts(ts,severity,kind,message) VALUES (?, 'warning','k','m')", (NOW,))
    w.conn.commit()
    assert cli.main(["dashboard", "--date", "2026-11-25"]) == 0
    assert "DASHBOARD - week" in capsys.readouterr().out
    assert cli.main(["alerts", "--ack", "all"]) == 0
    assert w.conn.execute("SELECT COUNT(*) FROM alerts WHERE acknowledged=0").fetchone()[0] == 0
    assert cli.main(["dashboard", "--date", "nope"]) == 1
