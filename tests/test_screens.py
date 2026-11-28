import datetime as dt
import json
import random

import pytest

from aidw import discovery, screens
from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths

DAY = dt.date(2026, 11, 25)
CFG = Config()
SHARED = "voucher account narration amount"                    # words on several screens
BOILER = "tally company period"                                # words on every screen
KINDS = {
    "receipt": "receipt received particulars cash " + SHARED,
    "payment": "payment paid bank cheque " + SHARED,
    "sales": "sales invoice customer stock " + SHARED,
    "gateway": "gateway reports inventory display utilities",
}


def t0(day, hour=9):
    return dt.datetime.combine(day, dt.time(hour, 0)).timestamp()


class Prog:
    """Synthetic program whose window title NEVER changes - only the screen does."""

    def __init__(self, conn):
        self.conn, self.sess, self.rng = conn, {}, random.Random(7)

    def play(self, user, day, plan, *, app="tally.exe", title="Tally.ERP 9", hour=9, every=10, ui=True):
        if user not in self.sess:
            self.sess[user] = self.conn.execute(
                "INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version) "
                "VALUES (?,?,?,?,'t')", (user, "PC", 0, 0)).lastrowid
        sid = self.sess[user]
        start = t0(day, hour)
        total = sum(sec for _, sec in plan)
        seg = self.conn.execute(
            "INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,end_ts,click_count,key_count)"
            " VALUES (?,?,?,0,?,?,?,?)", (sid, app, title, start, start + total, 40, 400)).lastrowid
        t = start
        for kind, sec in plan:
            for i in range(0, sec, every):
                junk = "zq" + "".join(chr(97 + self.rng.randrange(26)) for _ in range(7))   # a typed value
                words = f"{BOILER} {KINDS[kind]} {junk}"
                self.conn.execute("INSERT INTO screen_samples(session_id,segment_id,ts,terms) VALUES (?,?,?,?)",
                                  (sid, seg, t + i, words))
            t += sec
        self.conn.commit()
        return seg


PLAN = [("gateway", 10), ("receipt", 120), ("gateway", 10), ("payment", 100), ("gateway", 10),
        ("receipt", 90), ("gateway", 10), ("sales", 110)]


@pytest.fixture
def prog(home):
    return Prog(init_db(Paths().db_file))


def gid(conn, word):
    return next(g["id"] for g in screens.list_groups(conn) if word in g["words"])


def kind_of(conn, type_id):
    words = {g["id"]: g["words"] for g in screens.list_groups(conn)}[type_id]
    return next(k for k in ("receipt", "payment", "sales") if k in words)


def runs(conn, day=DAY):
    return conn.execute(
        "SELECT i.*, t.name, t.status FROM process_instances i JOIN process_types t ON t.id=i.process_type_id "
        "WHERE i.day=? ORDER BY i.start_ts", (day.isoformat(),)).fetchall()


def test_screens_inside_one_program_are_separated_automatically(prog):
    prog.play("amit", DAY, PLAN)
    st = discovery.run_discovery(prog.conn, CFG, DAY)
    rs = runs(prog.conn)
    assert [kind_of(prog.conn, r["process_type_id"]) for r in rs] == ["receipt", "payment", "receipt", "sales"]
    assert rs[0]["process_type_id"] == rs[2]["process_type_id"] != rs[1]["process_type_id"]
    assert st["screen_runs"] == 4 and st["instances"] == 4
    assert all("Screen-based" in r["reason"] for r in rs)
    # the whole session is accounted for and the menu visits became part of the next screen's run
    assert abs(sum(r["active_sec"] for r in rs) - sum(s for _, s in PLAN)) < 1
    assert abs(rs[0]["active_sec"] - 130) < 1 and abs(rs[1]["active_sec"] - 110) < 1 and abs(rs[3]["active_sec"] - 120) < 1
    # tally's own boilerplate words never become the group name
    assert all("tally" not in r["name"].split(": ")[1].lower() for r in rs)


def test_groups_are_shared_across_employees_and_days(prog):
    prog.play("amit", DAY, PLAN)
    prog.play("beena", DAY, [("gateway", 10), ("receipt", 150), ("gateway", 10), ("receipt", 100)], hour=14)
    prog.play("amit", DAY + dt.timedelta(days=1), [("receipt", 200), ("payment", 90)])
    for d in (DAY, DAY + dt.timedelta(days=1)):
        discovery.run_discovery(prog.conn, CFG, d)
    names = {r["name"] for r in prog.conn.execute("SELECT name FROM process_types WHERE app IS NOT NULL")}
    assert len(names) == 3                                          # receipt, payment, sales - not one per person/day
    users = {r["username"] for r in prog.conn.execute(
        "SELECT username FROM process_instances WHERE process_type_id=?", (gid(prog.conn, "receipt"),))}
    assert users == {"amit", "beena"}


def test_rediscovery_is_stable_and_idempotent(prog):
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    first = [(r["name"], round(r["start_ts"]), round(r["active_sec"])) for r in runs(prog.conn)]
    for _ in range(3):
        discovery.run_discovery(prog.conn, CFG, DAY)
    assert [(r["name"], round(r["start_ts"]), round(r["active_sec"])) for r in runs(prog.conn)] == first
    assert prog.conn.execute("SELECT COUNT(*) FROM process_types WHERE app IS NOT NULL").fetchone()[0] == 3


def test_confirm_rename_applies_to_past_and_future(prog):
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    g_rec = gid(prog.conn, "receipt")
    screens.confirm_group(prog.conn, g_rec, "admin", "Receipt Voucher")
    prog.play("beena", DAY + dt.timedelta(days=1), [("receipt", 130), ("payment", 100)])
    discovery.run_discovery(prog.conn, CFG, DAY)
    discovery.run_discovery(prog.conn, CFG, DAY + dt.timedelta(days=1))
    named = prog.conn.execute(
        "SELECT i.username, i.label_source, i.confidence FROM process_instances i JOIN process_types t "
        "ON t.id=i.process_type_id WHERE t.name='Receipt Voucher' ORDER BY i.start_ts").fetchall()
    assert [r["username"] for r in named] == ["amit", "amit", "beena"]
    assert all(r["label_source"] == "rule" and r["confidence"] == 1.0 for r in named)
    with pytest.raises(ValueError):
        screens.confirm_group(prog.conn, gid(prog.conn, "payment"), "admin", "receipt voucher")   # name taken
    assert prog.conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='group_confirmed'").fetchone()[0] == 1


def test_ignore_hides_everywhere(prog):
    from aidw import docgen
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    sales = gid(prog.conn, "sales")
    n_before = len(docgen.list_types_summary(prog.conn))
    screens.ignore_group(prog.conn, sales, "admin")
    assert sales not in {r["id"] for r in docgen.list_types_summary(prog.conn)}
    assert len(discovery.list_instances(prog.conn, DAY)) == 3
    discovery.run_discovery(prog.conn, CFG, DAY)                                    # stays ignored on rebuild
    assert prog.conn.execute("SELECT status FROM process_types WHERE id=?", (sales,)).fetchone()[0] == "ignored"
    assert len(discovery.list_instances(prog.conn, DAY)) == 3
    screens.ignore_group(prog.conn, sales, "admin", ignore=False)
    assert len(docgen.list_types_summary(prog.conn)) == n_before


def test_merge_groups(prog):
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    g = {k: gid(prog.conn, k) for k in ("receipt", "payment")}
    screens.merge_groups(prog.conn, g["payment"], g["receipt"], "admin")
    assert prog.conn.execute("SELECT COUNT(*) FROM process_types WHERE id=?", (g["payment"],)).fetchone()[0] == 0
    assert prog.conn.execute("SELECT COUNT(*) FROM process_instances WHERE process_type_id=?",
                             (g["receipt"],)).fetchone()[0] == 3
    with pytest.raises(ValueError):
        screens.merge_groups(prog.conn, g["receipt"], g["receipt"], "admin")


def test_teach_run_moves_it_and_future_similar_runs(prog):
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    sales_run = [r for r in runs(prog.conn) if kind_of(prog.conn, r["process_type_id"]) == "sales"][0]
    screens.teach_instance(prog.conn, sales_run["id"], "Customer Billing", "admin")
    discovery.run_discovery(prog.conn, CFG, DAY)                                    # rebuild keeps the lesson
    assert [r["name"] for r in runs(prog.conn)][-1] == "Customer Billing"
    assert prog.conn.execute("SELECT COUNT(*) FROM process_types WHERE app IS NOT NULL").fetchone()[0] == 3
    prog.play("beena", DAY + dt.timedelta(days=1), [("sales", 140)])
    discovery.run_discovery(prog.conn, CFG, DAY + dt.timedelta(days=1))
    assert runs(prog.conn, DAY + dt.timedelta(days=1))[0]["name"] == "Customer Billing"
    with pytest.raises(ValueError):
        screens.teach_instance(prog.conn, 99999, "x y", "admin")
    with pytest.raises(ValueError):
        screens.teach_instance(prog.conn, sales_run["id"], "x", "admin")


def test_no_screen_data_keeps_the_old_behaviour(prog):
    t = t0(DAY)
    sid = prog.conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version) "
                            "VALUES ('amit','PC',0,0,'t')").lastrowid
    prog.conn.execute("INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,end_ts) "
                      "VALUES (?,?,?,0,?,?)", (sid, "tally.exe", "Tally.ERP 9", t, t + 300))
    prog.conn.commit()
    st = discovery.run_discovery(prog.conn, CFG, DAY)
    assert st["instances"] == 1 and "screen_runs" not in st
    assert runs(prog.conn)[0]["terms"] is None and "Tally" in runs(prog.conn)[0]["name"]


def test_mixed_programs_stay_one_flow(prog):
    """Excel <-> Tally copy work is one flow; it must not be torn apart by screen splitting."""
    prog.play("amit", DAY, [("receipt", 60)], app="tally.exe")
    prog.play("amit", DAY, [("sales", 60)], app="excel.exe", title="Book1.xlsx - Excel")
    st = discovery.run_discovery(prog.conn, CFG, DAY)
    assert st["instances"] >= 1
    assert all(r["terms"] is None or "Screen-based" in r["reason"] for r in runs(prog.conn))


def test_privacy_only_words_no_numbers_or_values(prog):
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    for r in prog.conn.execute("SELECT terms FROM process_instances"):
        data = json.loads(r["terms"])
        assert set(data) == {"n", "c"} and all(k.isalpha() for k in data["c"])
        assert not any(k.startswith("zq") for k in data["c"])          # typed values never make it into a profile


# --------------------------------------------------------------- realistic noise
def noisy_play(prog, user, day, plan, *, drop=0.3, every=10, via_screenshots=False, hour=9, seed=3):
    rng = random.Random(seed)
    conn = prog.conn
    if user not in prog.sess:
        prog.sess[user] = conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version) "
                                       "VALUES (?,?,?,?,'t')", (user, "PC", 0, 0)).lastrowid
    sid = prog.sess[user]
    start = t0(day, hour)
    total = sum(s for _, s in plan)
    seg = conn.execute("INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,end_ts) "
                       "VALUES (?,?,?,0,?,?)", (sid, "tally.exe", "Tally.ERP 9", start, start + total)).lastrowid
    t = start
    for kind, sec in plan:
        for i in range(0, sec, every):
            words = [w for w in (BOILER + " " + KINDS[kind]).split() if rng.random() > drop]
            words += ["zq" + "".join(chr(97 + rng.randrange(26)) for _ in range(7)) for _ in range(2)]
            text = " ".join(words)
            if via_screenshots:
                ev = conn.execute("INSERT INTO events(session_id,segment_id,ts,type) VALUES (?,?,?,'screenshot')",
                                  (sid, seg, t + i)).lastrowid
                conn.execute("INSERT INTO screenshots(session_id,event_id,ts,file_path,width,height,size_bytes,trigger,"
                             "ocr_terms) VALUES (?,?,?,?,1,1,1,'interval',?)", (sid, ev, t + i, f"x/{t + i}.jpg", text))
            else:
                conn.execute("INSERT INTO screen_samples(session_id,segment_id,ts,terms) VALUES (?,?,?,?)",
                             (sid, seg, t + i, text))
        t += sec
    conn.commit()


@pytest.mark.parametrize("drop", [0.2, 0.35])
def test_noisy_captions_still_separate_screens(prog, drop):
    for d in range(3):                                   # a few days so rare words can be told from labels
        noisy_play(prog, "amit", DAY + dt.timedelta(days=d), PLAN, drop=drop, seed=d)
    for d in range(3):
        discovery.run_discovery(prog.conn, CFG, DAY + dt.timedelta(days=d))
    groups = screens.list_groups(prog.conn)
    assert len(groups) == 3, [g["words"] for g in groups]
    for d in range(3):
        kinds = [kind_of(prog.conn, r["process_type_id"]) for r in runs(prog.conn, DAY + dt.timedelta(days=d))]
        assert kinds == ["receipt", "payment", "receipt", "sales"], (d, kinds)


def test_screenshot_ocr_alone_every_30_seconds(prog):
    plan = [("receipt", 180), ("payment", 150), ("receipt", 150), ("sales", 150)]
    for d in range(3):
        noisy_play(prog, "amit", DAY + dt.timedelta(days=d), plan, drop=0.25, every=30, via_screenshots=True, seed=d)
    for d in range(3):
        discovery.run_discovery(prog.conn, CFG, DAY + dt.timedelta(days=d))
    for d in range(3):
        kinds = [kind_of(prog.conn, r["process_type_id"]) for r in runs(prog.conn, DAY + dt.timedelta(days=d))]
        assert kinds == ["receipt", "payment", "receipt", "sales"], (d, kinds)


def test_similar_screens_separate_and_no_junk_group(prog, monkeypatch):
    shared = "voucher account narration amount ledger debit credit date reference"
    monkeypatch.setitem(KINDS, "receipt", "receipt cash " + shared)          # the two screens share 9 of 11 words
    monkeypatch.setitem(KINDS, "payment", "journal adjustment " + shared)
    plan = [("receipt", 120), ("payment", 100), ("receipt", 90), ("payment", 110), ("sales", 100)]
    for d in range(3):
        noisy_play(prog, "amit", DAY + dt.timedelta(days=d), plan, drop=0.2, seed=d)
    for d in range(3):
        discovery.run_discovery(prog.conn, CFG, DAY + dt.timedelta(days=d))
    assert len(screens.list_groups(prog.conn)) == 3
    for d in range(3):
        ids = [r["process_type_id"] for r in runs(prog.conn, DAY + dt.timedelta(days=d))]
        assert len(ids) == 5 and ids[0] == ids[2] and ids[1] == ids[3] and len({ids[0], ids[1], ids[4]}) == 3


def test_cli_groups_and_documents(prog, capsys, tmp_path):
    from aidw import cli, docgen
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    assert cli.main(["groups"]) == 0
    out = capsys.readouterr().out
    assert "auto" in out and "receipt" in out and "Name" in out
    g_rec, g_pay = gid(prog.conn, "receipt"), gid(prog.conn, "payment")
    assert cli.main(["group", "confirm", str(g_rec), "--name", "Receipt Voucher"]) == 0
    assert cli.main(["group", "confirm", str(g_pay), "--name", "receipt voucher"]) == 1       # duplicate name
    assert cli.main(["group", "merge", str(g_pay), "--into", str(g_rec)]) == 0
    assert cli.main(["group", "merge", "999", "--into", str(g_rec)]) == 1
    assert cli.main(["group", "ignore", str(gid(prog.conn, "sales"))]) == 0
    assert cli.main(["group", "teach", "1"]) == 1                                              # name missing
    # a document for a recognised process says how it was recognised
    files = docgen.generate(prog.conn, g_rec, tmp_path, None, min_sec=30, formats=("docx",))
    from docx import Document
    text = "\n".join(p.text for p in Document(files[0]).paragraphs)
    assert "Recognised automatically from on-screen words" in text and "Process: Receipt Voucher" in text


def test_viewer_groups_tab(prog):
    import os
    pytest.importorskip("PySide6")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from aidw.viewer.app import MainWindow
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    app = QApplication.instance() or QApplication([])
    win = MainWindow(Paths())
    assert win.group_table.rowCount() == 3 and all(g["status"] == "auto" for g in win.group_rows)
    rec = gid(prog.conn, "receipt")
    win.group_action("confirm", rec, name="Receipt Voucher")
    assert "Receipt Voucher" in [win.group_table.item(r, 2).text() for r in range(win.group_table.rowCount())]
    win.group_action("ignore", gid(prog.conn, "sales"), ignore=True)
    assert {g["status"] for g in win.group_rows} == {"confirmed", "auto", "ignored"}
    win.group_action("merge", gid(prog.conn, "payment"), into=rec)
    assert win.group_table.rowCount() == 2
    from aidw import dashboard
    d = dashboard.build(prog.conn, CFG, "week", DAY)
    assert not any("named automatically" in i["text"] for i in d["attention"] if "Receipt" in i["text"])
    win.close()
    win.conn.close()
    win.deleteLater()
    app.processEvents()
    del win


def test_dashboard_flags_unconfirmed_groups(prog):
    from aidw import dashboard
    prog.play("amit", DAY, PLAN)
    discovery.run_discovery(prog.conn, CFG, DAY)
    d = dashboard.build(prog.conn, CFG, "week", DAY, now=t0(DAY))
    assert any("3 process group(s) were named automatically" in i["text"] for i in d["attention"])


def test_empty_groups_explain_why_and_analyse_all_fills_them(prog, capsys):
    import os
    pytest.importorskip("PySide6")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from aidw import cli
    from aidw.viewer.app import MainWindow
    prog.play("amit", DAY, PLAN)                       # recorded, but never grouped
    d = screens.diagnose(prog.conn, CFG)
    assert d["caption_samples"] > 0 and d["runs"] == 0 and any("Analyse all days" in n for n in d["notes"])
    app = QApplication.instance() or QApplication([])
    win = MainWindow(Paths())
    assert win.group_table.rowCount() == 0 and "Analyse all days" in win.group_info.text()
    assert win.analyse_all_days() == 1
    assert win.group_table.rowCount() == 3 and win.group_info.text() == ""
    win.close()
    win.conn.close()
    win.deleteLater()
    app.processEvents()
    assert cli.main(["groups", "--why"]) == 0
    assert "Screen words recorded" in capsys.readouterr().out


def test_diagnose_flags_missing_ocr_words(prog):
    sid = prog.conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version) "
                            "VALUES ('amit','PC',0,0,'t')").lastrowid
    prog.conn.execute("INSERT INTO screenshots(session_id,ts,file_path,width,height,size_bytes,trigger) "
                      "VALUES (?,?,?,1,1,1,'interval')", (sid, t0(DAY), "x.jpg"))
    prog.conn.commit()
    d = screens.diagnose(prog.conn, CFG)
    assert any("none has stored words" in n for n in d["notes"]) and any("No screen words" in n for n in d["notes"])
