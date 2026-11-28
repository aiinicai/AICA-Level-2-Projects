import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_performance import WEEK, World  # noqa: E402

from aidw import optimize
from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths

CFG = Config()
END = dt.date(2026, 11, 29)


@pytest.fixture
def w(home):
    world = World(init_db(Paths().db_file))
    users = ("alice", "bob", "carol")
    for i in range(12):                                       # regular, input-heavy, window-hopping
        d = WEEK + dt.timedelta(days=-2 + i % 5)
        world.run(users[i % 3], d, 500, ptype="Posting", switches=10, inputs=12000, offset=i * 700)
    for i in range(8):                                        # reading-type work
        d = WEEK + dt.timedelta(days=-2 + i % 5)
        world.run(users[i % 3], d, 600, ptype="Review", inputs=40, offset=i * 700 + 100)
    for i in range(2):
        world.run("alice", WEEK, 500, ptype="Rare", offset=40000 + i * 700)
    for i in range(6):                                        # same process, very different speeds
        d = WEEK + dt.timedelta(days=-2 + i % 5)
        world.run("alice" if i < 3 else "bob", d, 400 if i < 3 else 900, ptype="Billing", inputs=9000,
                  offset=50000 + i * 1000)
    return world


def by(items):
    return {i["name"]: i for i in items}


def test_candidates_rank_processes_with_explained_estimates(w):
    items = optimize.candidates(w.conn, CFG, END)
    d = by(items)
    p = d["Posting"]["automate"]
    assert p["rating"] == "suitable" and p["work_type"] == "data entry" and p["regularity"] == 1.0
    assert abs(p["share"] - 0.70) < 1e-9 and abs(p["saving_sec"] - 12 * 500 * 0.7) < 1
    assert d["Posting"]["runs"] == 12 and d["Posting"]["employees"] == 3
    assert [o["code"] for o in d["Posting"]["optimize"]] == ["transfer"]
    assert d["Review"]["automate"]["rating"] == "not recommended"
    assert d["Rare"]["automate"] is None and not d["Rare"]["enough_data"]
    assert items[0]["name"] == "Posting"                              # most saving first; no-data last
    assert items[-1]["name"] == "Rare"


def test_method_gap_is_reported_without_naming_people(w):
    d = by(optimize.candidates(w.conn, CFG, END))
    gap = [o for o in d["Billing"]["optimize"] if o["code"] == "method_gap"]
    assert gap and "2.2x" in gap[0]["evidence"] or "2.3x" in gap[0]["evidence"]
    text = optimize.to_text(optimize.candidates(w.conn, CFG, END))
    assert "alice" not in text.lower() and "bob" not in text.lower() and "carol" not in text.lower()
    assert "estimate, not a promise" in text


def test_unconfirmed_group_and_single_employee_are_cautions(w):
    w.conn.execute("UPDATE process_types SET app='tally.exe' WHERE name='Posting'")
    w.conn.commit()
    d = by(optimize.candidates(w.conn, CFG, END))
    flags = " | ".join(d["Posting"]["automate"]["flags"])
    assert "not confirmed" in flags and d["Posting"]["automate"]["rating"] == "possible"
    for i in range(4):                                         # a process only one employee does
        w.run("alice", WEEK, 500, ptype="Solo", offset=60000 + i * 700)
    solo = by(optimize.candidates(w.conn, CFG, END))["Solo"]["automate"]
    assert any("one employee only" in f for f in solo["flags"]) and any("only 4 runs" in f for f in solo["flags"])


def test_ignored_processes_are_not_listed(w):
    w.conn.execute("UPDATE process_types SET status='ignored' WHERE name='Review'")
    w.conn.commit()
    assert "Review" not in by(optimize.candidates(w.conn, CFG, END))


def test_decisions_are_validated_recorded_and_shown(w):
    tid = by(optimize.candidates(w.conn, CFG, END))["Posting"]["process_type_id"]
    with pytest.raises(ValueError):
        optimize.decide(w.conn, tid, "automate", "rejected", " ", "admin")      # reason needed
    with pytest.raises(ValueError):
        optimize.decide(w.conn, tid, "automate", "maybe", "x", "admin")
    with pytest.raises(ValueError):
        optimize.decide(w.conn, 9999, "automate", "accepted", "", "admin")
    with pytest.raises(ValueError):
        optimize.decide(w.conn, tid, "bogus", "accepted", "", "admin")
    optimize.decide(w.conn, tid, "automate", "accepted", "yes", "admin")
    optimize.decide(w.conn, tid, "optimize:transfer", "deferred", "", "admin")
    d = by(optimize.candidates(w.conn, CFG, END))["Posting"]
    assert d["automate"]["decision"]["status"] == "accepted"
    assert d["optimize"][0]["decision"]["status"] == "deferred"
    assert w.conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='suggestion_decided'").fetchone()[0] == 2


def test_empty_database(home):
    conn = init_db(Paths().db_file)
    assert optimize.candidates(conn, CFG, END) == []
    assert "No processes yet" in optimize.to_text([])
