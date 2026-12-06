import csv
import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_performance import WEEK, World  # noqa: E402

from aidw import automation as A
from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths

CFG = Config()
SCRIPT = '''expect screen: receipt voucher cash
fill "Party" with {Party}
fill "Amount" with {Amount}
click "Save"
'''


class Clock:
    t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Fake:
    """A pretend program: records every action so tests can prove what did / did not happen."""

    def __init__(self, app="tally.exe"):
        self.proc, self.title = app, "Tally.ERP 9"
        self.words = {"receipt", "voucher", "cash", "amount", "party", "narration"}
        self.fields, self.buttons, self.password = {"Party", "Amount"}, {"Save", "Next"}, set()
        self.typed, self.clicks, self.presses, self.calls = [], [], [], 0
        self.refocus_to, self.refocused = None, 0
        self.after_call = None

    def _tick(self):
        self.calls += 1
        if self.after_call:
            self.after_call(self)

    def foreground(self): return self.proc, self.title
    def screen_words(self): return set(self.words)
    def is_password_field(self, label): return label in self.password

    def click(self, label):
        self._tick()
        if label not in self.buttons:
            raise LookupError(label)
        self.clicks.append(label)

    def fill(self, label, text):
        self._tick()
        if label not in self.fields:
            raise LookupError(label)
        self.typed.append((label, text))

    def press(self, key):
        self._tick()
        self.presses.append(key)

    def refocus(self):
        self.refocused += 1
        if self.refocus_to:
            self.proc = self.refocus_to


@pytest.fixture
def env(home, tmp_path):
    conn = init_db(Paths().db_file)
    data = tmp_path / "vouchers.csv"
    data.write_text("﻿Party,Amount\nAcme Ltd,100\nBeta Co,250\nGamma,75\n", encoding="utf-8")
    return conn, data, Clock()


def make(conn, data, script=SCRIPT, **kw):
    kw.setdefault("data_path", str(data))
    return A.create_workflow(conn, "Receipts", "Tally.exe", script, "admin", **kw)


def approved(conn, data, script=SCRIPT, **kw):
    wid = make(conn, data, script, **kw)
    assert A.dry_run(conn, CFG, wid, "admin").status == "completed"
    A.approve_workflow(conn, wid, "admin")
    return wid


def runner(conn, clk, driver, answers=None, **kw):
    asked = []
    seq = iter(answers or [])

    def approver(msg):
        asked.append(msg)
        return next(seq, True)
    r = A.Runner(conn, CFG, driver, approver, actor="tester", sleep=clk.sleep, clock=clk, **kw)
    r.asked = asked
    return r


# ----------------------------------------------------------------------- script
def test_parse_and_roundtrip():
    steps, errs = A.parse_script('# note\nexpect screen: Receipt Voucher within 20s\nclick "Save"\nclick "Next"\n'
                                 'fill "Amount" with {Amount}\npress Tab\npress ctrl+s\nwait 2s\napprove "OK to go?"\n')
    assert not errs and [s.kind for s in steps] == ["expect", "click", "click", "fill", "press", "press", "wait", "approve"]
    assert steps[0].words == ("receipt", "voucher") and steps[0].seconds == 20
    assert steps[1].irreversible and not steps[2].irreversible and steps[5].irreversible    # Save, Ctrl+S
    assert A.parse_script(A.format_script(steps))[0] == steps


@pytest.mark.parametrize("line", ["press Delete", "wait 90s", "expect screen: 12 34", "jump to the moon",
                                  'click Save', 'fill "x"'])
def test_bad_lines_are_rejected_with_line_number(line):
    steps, errs = A.parse_script("click \"Next\"\n" + line)
    assert errs and errs[0].startswith("Line 2")


def test_validation_rules(env):
    conn, data, _ = env
    wf = {"app": "tally.exe", "data_path": str(data)}
    cols = ["Party", "Amount"]

    def errs(script, w=wf, c=cols):
        s, pe = A.parse_script(script)
        return [p.text for p in A.validate(w, s, pe, c) if p.level == "error"]
    assert errs(SCRIPT) == []
    assert any("TODO" in e for e in errs('todo: later'))
    assert any("password" in e for e in errs('fill "Password" with abc'))
    assert any("password" in e for e in errs('click "Card number"'))
    assert any("no column 'Nope'" in e for e in errs('fill "Amount" with {Nope}'))
    assert any("no data file" in e for e in errs('fill "Amount" with {Amount}', {"app": "x"}, None))
    assert any("no steps" in e for e in errs(""))
    assert any("program" in e for e in errs(SCRIPT, {"app": " "}))
    s, pe = A.parse_script('click "Next"')
    assert any(p.level == "warning" and "expect screen" in p.text for p in A.validate(wf, s, pe, cols))


def test_data_files(env, tmp_path):
    conn, data, _ = env
    cols, rows = A.load_rows(str(data), 10)
    assert cols == ["Party", "Amount"] and rows[0] == {"Party": "Acme Ltd", "Amount": "100"} and len(rows) == 3
    with pytest.raises(ValueError, match="limit is 2"):
        A.load_rows(str(data), 2)
    with pytest.raises(ValueError):
        A.load_rows(str(tmp_path / "nope.csv"), 5)
    (tmp_path / "x.txt").write_text("a")
    with pytest.raises(ValueError, match=".csv or .xlsx"):
        A.load_rows(str(tmp_path / "x.txt"), 5)
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    wb.active.append(["Party", "Amount"])
    wb.active.append(["Xylo", 5])
    wb.save(tmp_path / "v.xlsx")
    assert A.load_rows(str(tmp_path / "v.xlsx"), 5)[1] == [{"Party": "Xylo", "Amount": "5"}]


# ---------------------------------------------------------------------- storage
def test_lifecycle_versions_and_approval_gate(env):
    conn, data, _ = env
    wid = make(conn, data)
    with pytest.raises(ValueError):
        A.create_workflow(conn, "receipts", "tally.exe", SCRIPT, "admin")           # duplicate name
    with pytest.raises(ValueError, match="dry run"):
        A.approve_workflow(conn, wid, "admin")                                      # dry-run first
    assert A.dry_run(conn, CFG, wid, "admin").status == "completed"
    A.approve_workflow(conn, wid, "admin")
    wf = A.get_workflow(conn, "RECEIPTS")
    assert wf["status"] == "approved" and wf["approved_by"] == "admin" and wf["version"] == 1
    A.update_workflow(conn, wid, "admin", script=SCRIPT + "wait 1s\n")              # any edit = draft again
    wf = A.get_workflow(conn, wid)
    assert wf["status"] == "draft" and wf["version"] == 2 and wf["approved_hash"] is None
    with pytest.raises(ValueError, match="dry run"):
        A.approve_workflow(conn, wid, "admin")                                      # needs a dry run of v2
    A.update_workflow(conn, wid, "admin", script=SCRIPT + "wait 1s\n")              # no change: no new version
    assert A.get_workflow(conn, wid)["version"] == 2
    A.disable_workflow(conn, wid, "admin")
    assert A.get_workflow(conn, wid)["status"] == "disabled"
    acts = {r[0] for r in conn.execute("SELECT action FROM audit_log")}
    assert {"workflow_created", "workflow_dry_run", "workflow_approved", "workflow_edited", "workflow_disabled"} <= acts


def test_cannot_approve_with_errors(env):
    conn, data, _ = env
    wid = make(conn, data, 'todo: finish me\n')
    A.dry_run(conn, CFG, wid, "admin")
    with pytest.raises(ValueError, match="TODO"):
        A.approve_workflow(conn, wid, "admin")


# ---------------------------------------------------------------------- dry run
def test_dry_run_touches_nothing_and_explains(env):
    conn, data, _ = env
    wid = make(conn, data)
    res = A.dry_run(conn, CFG, wid, "admin")
    rep = res.report
    assert res.status == "completed" and rep["rows"] == 3 and rep["steps_per_row"] == 4
    assert rep["risky_steps_per_row"] == 1 and rep["approvals_needed"] == 3
    assert rep["preview_first_rows"][0][1] == 'fill "Party" with "Acme Ltd"'
    assert all(r["result"] == "planned" for r in A.run_log(conn, res.run_id))
    assert not any("Acme" in (r["detail"] or "") for r in A.run_log(conn, res.run_id))   # no values stored
    bad = A.dry_run(conn, CFG, make_second(conn, data, 'fill "Amount" with {Missing}'), "admin")
    assert bad.status == "failed" and "Missing" in bad.message


def make_second(conn, data, script):
    return A.create_workflow(conn, "Second", "tally.exe", script, "admin", data_path=str(data))


# ---------------------------------------------------------------------- live runs
def test_live_run_happy_path_with_per_row_approval(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()
    r = runner(conn, clk, fake)
    res = r.run(wid)
    assert res.status == "completed" and res.rows_done == 3 and res.rows_total == 3
    assert fake.typed == [("Party", "Acme Ltd"), ("Amount", "100"), ("Party", "Beta Co"), ("Amount", "250"),
                          ("Party", "Gamma"), ("Amount", "75")]
    assert fake.clicks == ["Save"] * 3 and len(r.asked) == 3 and "Save" in r.asked[0]
    log = " ".join((x["detail"] or "") for x in A.run_log(conn, res.run_id))
    assert not any(v in log for v in ("Acme", "Beta", "Gamma", "250"))              # typed values never logged
    assert "Amount: 3 character(s)" in log or "Amount: 2 character(s)" in log
    assert conn.execute("SELECT status FROM workflow_runs WHERE id=?", (res.run_id,)).fetchone()[0] == "completed"


def test_approve_all_asks_once(env):
    conn, data, clk = env
    wid = approved(conn, data)
    r = runner(conn, clk, Fake())
    res = r.run(wid, approve_all=True)
    assert res.status == "completed" and len(r.asked) == 1 and "3 risky action" in r.asked[0]
    r2 = runner(conn, clk, Fake(), answers=[False])
    res = r2.run(wid, approve_all=True)
    assert res.status == "declined" and res.rows_done == 0


def test_declined_approval_stops_everything(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()
    res = runner(conn, clk, fake, answers=[True, False]).run(wid)
    assert res.status == "declined" and res.rows_done == 1 and fake.clicks == ["Save"]
    assert fake.typed[-2:] == [("Party", "Beta Co"), ("Amount", "250")]                # stopped before row 2's Save


def test_draft_changed_or_tampered_workflow_never_runs(env):
    conn, data, clk = env
    wid = approved(conn, data)
    conn.execute("UPDATE workflows SET script = script || 'click \"Next\"\n' WHERE id=?", (wid,))   # tamper in the DB
    conn.commit()
    fake = Fake()
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "failed" and "not approved" in res.message and fake.calls == 0
    wid2 = make_second(conn, data, SCRIPT)
    assert runner(conn, clk, fake).run(wid2).status == "failed" and fake.calls == 0           # draft
    A.disable_workflow(conn, wid, "admin")
    assert runner(conn, clk, fake).run(wid).status == "failed" and fake.calls == 0


def test_wrong_window_in_front_stops_unless_refocus_fixes_it(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake(app="chrome.exe")
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "failed" and "Unexpected window" in res.message and fake.calls == 0 and fake.refocused == 1
    fake2 = Fake(app="cmd.exe")
    fake2.refocus_to = "tally.exe"                                       # e.g. after the console approval prompt
    assert runner(conn, clk, fake2).run(wid).status == "completed"


@pytest.mark.parametrize("words,title", [({"receipt", "voucher", "cash", "password"}, "Tally"),
                                          ({"receipt", "voucher", "cash"}, "Tally - Incognito"),
                                          ({"receipt", "voucher", "cash", "otp"}, "Tally")])
def test_private_or_sensitive_screens_stop_the_run(env, words, title):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()
    fake.words, fake.title = words, title
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "failed" and fake.calls == 0 and not fake.typed


def test_screen_turning_sensitive_mid_run_stops_immediately(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()

    def flip(f):
        if len(f.typed) == 0:
            f.words = {"enter", "your", "password"}
    fake.after_call = flip
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "failed" and len(fake.typed) == 1 and "banking/password" in res.message


def test_password_fields_are_never_filled(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()
    fake.password = {"Amount"}                                           # a field that turns out to be a secret box
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "failed" and "password field" in res.message and ("Amount", "100") not in fake.typed


def test_missing_control_stops_run_and_skips_later_steps(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()
    fake.buttons = set()
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "failed" and 'button "Save" was not found' in res.message and res.rows_done == 0


def test_expect_screen_waits_then_times_out(env):
    conn, data, clk = env
    wid = approved(conn, data, 'expect screen: voucher alteration within 5s\nclick "Next"\n', data_path=None)
    fake = Fake()
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "failed" and "expected screen did not appear" in res.message and clk.t >= 5
    assert fake.clicks == []
    fake2 = Fake()
    fake2.words |= {"alteration"}
    assert runner(conn, clk, fake2).run(wid).status == "completed" and fake2.clicks == ["Next"]


def test_stop_key_halts_between_actions(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()
    sw = A.StopSwitch()
    fake.after_call = lambda f: sw.request() if len(f.typed) == 0 else None
    res = runner(conn, clk, fake, stop=sw).run(wid)
    assert res.status == "stopped" and "stop key" in res.message and len(fake.typed) == 1


def test_time_limit(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()
    fake.after_call = lambda f: setattr(clk, "t", clk.t + 4000)          # each action 'takes' over an hour
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "stopped" and "Time limit" in res.message and len(fake.typed) <= 1


def test_unexpected_exception_stops_run(env):
    conn, data, clk = env
    wid = approved(conn, data)
    fake = Fake()
    fake.fill = lambda *a: (_ for _ in ()).throw(RuntimeError("boom"))
    res = runner(conn, clk, fake).run(wid)
    assert res.status == "failed" and "boom" in res.message and fake.clicks == []


def test_audit_trail_of_runs(env):
    conn, data, clk = env
    wid = approved(conn, data)
    runner(conn, clk, Fake()).run(wid)
    acts = [r[0] for r in conn.execute("SELECT action FROM audit_log ORDER BY id")]
    assert "workflow_run_started" in acts and acts[-1] == "workflow_run_ended"


# -------------------------------------------------------------------------- drafts
def test_draft_from_observed_process_needs_human_completion(home):
    conn = init_db(Paths().db_file)
    w = World(conn)
    for i in range(3):
        w.run("alice", WEEK - dt.timedelta(days=i), 500, ptype="Posting", offset=i * 900)
    tid = conn.execute("SELECT id FROM process_types WHERE name='Posting'").fetchone()[0]
    script, app = A.draft_script(conn, tid)
    assert app == "excel.exe" and "todo:" in script and "3 observed run(s)" in script
    wid = A.create_workflow(conn, "Posting", app, script, "admin", process_type_id=tid)
    assert any("TODO" in p.text for p in A.check_workflow(conn, wid) if p.level == "error")
    with pytest.raises(ValueError):
        A.draft_script(conn, 9999)


# --------------------------------------------------------------------------- CLI
def test_cli_workflow_and_suggestions(home, tmp_path, capsys):
    from aidw.cli import main
    data = tmp_path / "d.csv"
    data.write_text("Party,Amount\nAcme,10\n")
    script = tmp_path / "s.txt"
    script.write_text(SCRIPT)
    assert main(["workflow", "new", "Rcpt", "--app", "tally.exe", "--data", str(data)]) == 0
    assert main(["workflow", "set", "Rcpt", "--script", str(script)]) == 0
    assert main(["workflow", "validate", "Rcpt"]) == 0
    assert main(["workflow", "approve", "Rcpt"]) == 1                      # no dry run yet
    assert main(["workflow", "dryrun", "Rcpt"]) == 0
    assert main(["workflow", "approve", "Rcpt"]) == 0
    out = capsys.readouterr().out
    assert "Row 1 would do" in out and "Approved version" in out
    assert main(["workflow", "list"]) == 0 and "approved" in capsys.readouterr().out
    assert main(["workflow", "show", "Rcpt"]) == 0
    assert main(["workflow", "run", "Rcpt"]) == 1                          # live runs: Windows only
    assert main(["workflow", "disable", "Rcpt"]) == 0
    assert main(["workflow", "log", "Rcpt"]) == 0
    assert main(["suggestions"]) == 0
    assert main(["suggestions", "reject", "1", "--kind", "automate"]) == 1  # reason required / no such process


# ------------------------------------------------------- 7d: recording + learning
def _rig(home, clicks_map):
    from aidw.recorder.core import RecorderCore
    from test_core import Fake as CoreFake
    paths = Paths()
    paths.ensure_dirs()
    conn = init_db(paths.db_file)
    fake = CoreFake()
    prov = fake.providers()
    prov.click_target = lambda x, y: clicks_map.get((x, y))
    core = RecorderCore(Config(), conn, prov, paths.screenshots_dir, username="alice", hostname="PC",
                        clock=lambda: fake.t)
    core.start()
    return conn, fake, core


def _adv(fake, core, n=1):
    for _ in range(n):
        fake.t += 1
        core.tick()


def test_recorder_stores_captions_only_and_skips_data_and_secrets(home):
    from aidw.recorder.core import ClickEvent, UiInfo
    conn, fake, core = _rig(home, {(1, 1): ("Button", "Save"), (2, 2): ("Button", "Card 4111 1111 1111 1111"),
                                    (3, 3): ("ListItem", "Acme Ltd"), (4, 4): ("Button", "Account 12345678")})
    for label in ("Party", "Party", "Amount", "john@x.com", "Narration"):
        fake.ui = UiInfo(name=label, control_type="Edit")
        _adv(fake, core)
    fake.ui = UiInfo(name="Password", control_type="Edit", is_password=True)
    _adv(fake, core)
    fake.ui = UiInfo(name="Pin entry", control_type="Edit")
    _adv(fake, core)
    fake.clicks = [ClickEvent(fake.t, x, x, "left") for x in (1, 2, 3, 4)]
    _adv(fake, core)
    rows = [(r["kind"], r["label"]) for r in conn.execute("SELECT kind,label FROM ui_actions ORDER BY id")]
    assert rows == [("field", "Party"), ("field", "Amount"), ("field", "Narration"), ("click", "Save")]
    allv = " ".join(l for _, l in rows)
    assert not any(x in allv for x in ("4111", "john", "12345678", "Acme", "Password", "Pin"))


def test_recording_can_be_switched_off(home):
    from aidw.recorder.core import UiInfo
    paths = Paths()
    conn, fake, core = _rig(home, {})
    core.cfg.actions_enabled = False
    fake.ui = UiInfo(name="Party", control_type="Edit")
    _adv(fake, core, 3)
    assert conn.execute("SELECT COUNT(*) FROM ui_actions").fetchone()[0] == 0


def test_action_label_rules():
    from aidw.privacy import action_label as al
    assert al("  Party's  A/c Name ") == "Party's A/c Name"
    for bad in (None, "", "x", "a" * 31, "Order 123456", "bob@mail.com", 'He said "hi"', "{Amount}", "OTP code",
                "4111111111111111"):
        assert al(bad) is None


def _seed_runs(conn, w, n, seqs, ptype="Receipt"):
    """n runs; seqs[i] = list of (kind, label) the person did in run i."""
    for i in range(n):
        d = WEEK - dt.timedelta(days=i)
        w.run("alice", d, 300, ptype=ptype, offset=7000 if ptype != "Receipt" else 0)
        row = conn.execute("SELECT start_ts, end_ts FROM process_instances ORDER BY id DESC LIMIT 1").fetchone()
        sid = w.session("alice")
        for k, (kind, label) in enumerate(seqs[i]):
            conn.execute("INSERT INTO ui_actions(session_id, ts, kind, control_type, label) VALUES (?,?,?,?,?)",
                         (sid, row[0] + 10 + k, kind, "Edit" if kind == "field" else "button", label))
    conn.commit()


def test_learning_keeps_repeating_steps_in_usual_order(home):
    conn = init_db(Paths().db_file)
    w = World(conn)
    base = [("field", "Party"), ("field", "Amount"), ("click", "Save")]
    seqs = [base, base, [("field", "Party"), ("field", "Amount"), ("field", "Narration"), ("click", "Save")],
            [("field", "Party"), ("field", "Rare thing"), ("field", "Amount"), ("click", "Save")], base]
    _seed_runs(conn, w, 5, seqs)
    tid = conn.execute("SELECT id FROM process_types WHERE name='Receipt'").fetchone()[0]
    L = A.learn_steps(conn, CFG, tid)
    assert L.steps == [("field", "Party"), ("field", "Amount"), ("click", "Save")]       # one-offs dropped
    assert L.runs_with_actions == 5 and L.agreement > 0.95
    script, _ = A.draft_script(conn, tid)
    assert 'fill "Party" with {Party}' in script and 'click "Save"' in script and "todo:" not in script
    wid = A.create_workflow(conn, "Receipt", "excel.exe", script, "admin")
    errs = [p.text for p in A.check_workflow(conn, wid) if p.level == "error"]
    assert errs == ["The script uses {columns} but no data file is set."]               # only the data file is missing


def test_learning_needs_enough_runs_and_ignores_secret_names(home):
    conn = init_db(Paths().db_file)
    w = World(conn)
    _seed_runs(conn, w, 2, [[("field", "Party")]] * 2)
    tid = conn.execute("SELECT id FROM process_types WHERE name='Receipt'").fetchone()[0]
    assert A.learn_steps(conn, CFG, tid).steps == []
    assert "todo:" in A.draft_script(conn, tid)[0]
    _seed_runs(conn, w, 4, [[("field", "Password"), ("field", "Party")]] * 4, ptype="Other")
    tid2 = conn.execute("SELECT id FROM process_types WHERE name='Other'").fetchone()[0]
    assert A.learn_steps(conn, CFG, tid2).steps == [("field", "Party")]


def test_retention_purges_actions(home):
    from aidw.retention import purge
    conn = init_db(Paths().db_file)
    sid = World(conn).session("alice")
    conn.execute("INSERT INTO ui_actions(session_id, ts, kind, control_type, label) VALUES (?,?,?,?,?)",
                 (sid, 1.0, "click", "button", "Save"))
    conn.commit()
    purge(conn, CFG, Paths().screenshots_dir)
    assert conn.execute("SELECT COUNT(*) FROM ui_actions").fetchone()[0] == 0


# ------------------------------------------------------------------ Stage 8
RISKY = SCRIPT                                     # has click "Save" (risky)
SAFE = 'expect screen: receipt voucher cash\nfill "Party" with {Party}\nclick "Next"\n'


def approved_named(conn, data, name, script=RISKY, **kw):
    wid = A.create_workflow(conn, name, "tally.exe", script, "admin", data_path=str(data), **kw)
    A.dry_run(conn, CFG, wid, "admin")
    A.approve_workflow(conn, wid, "admin")
    return wid


def test_template_has_needed_columns_and_sets_data_file(env, tmp_path):
    conn, data, _ = env
    wid = A.create_workflow(conn, "T1", "tally.exe", SCRIPT, "admin")
    out = A.make_template(conn, wid, tmp_path / "tpl")
    assert out.read_text(encoding="utf-8-sig").strip() == "Party,Amount"
    assert A.get_workflow(conn, wid)["data_path"] == str(out)
    assert A.make_template(conn, wid, tmp_path / "tpl") != out                         # never overwrites
    w2 = A.create_workflow(conn, "T2", "tally.exe", 'click "Next"\n', "admin")
    with pytest.raises(ValueError, match="needs no data file"):
        A.make_template(conn, w2, tmp_path)


def test_schedule_rules(env, tmp_path):
    conn, data, _ = env
    wid = make(conn, data)
    with pytest.raises(ValueError, match="approved"):
        A.set_schedule(conn, wid, "admin", "daily", at_time="18:30")                    # not approved yet
    wid = approved_named(conn, data, "S1")
    for bad in ("25:00", "6pm", None):
        with pytest.raises(ValueError, match="HH:MM"):
            A.set_schedule(conn, wid, "admin", "daily", at_time=bad)
    with pytest.raises(ValueError, match="5 to 1440"):
        A.set_schedule(conn, wid, "admin", "interval", every_min=1)
    with pytest.raises(ValueError, match="standing approval"):
        A.set_schedule(conn, wid, "admin", "daily", at_time="18:30", unattended=True)   # risky, no grant
    s = A.set_schedule(conn, wid, "admin", "daily", at_time="18:30", unattended=True, grant_standing=True)
    assert s["standing_hash"] and s["task_name"] == "AIDW-S1" and s["unattended"] == 1
    s = A.set_schedule(conn, wid, "admin", "inbox", inbox_dir=str(tmp_path / "inbox"))
    assert (tmp_path / "inbox" / "done").is_dir() and (tmp_path / "inbox" / "failed").is_dir() and s["every_min"] == 10
    s = A.set_schedule(conn, wid, "admin", "daily", at_time="09:00")
    assert not s["unattended"] and not s["standing_hash"]                                # attended: asks YES
    w2 = approved_named(conn, data, "S2", 'approve "ok?"\nclick "Next"\n')
    with pytest.raises(ValueError, match="need a person"):
        A.set_schedule(conn, w2, "admin", "daily", at_time="09:00", unattended=True)
    A.clear_schedule(conn, wid, "admin")
    assert A.get_schedule(conn, wid) is None
    acts = {r[0] for r in conn.execute("SELECT action FROM audit_log")}
    assert {"workflow_scheduled", "workflow_unscheduled"} <= acts


def test_windows_task_commands_and_failure(env, tmp_path):
    conn, data, _ = env
    wid = approved_named(conn, data, "Nightly Post")
    A.set_schedule(conn, wid, "admin", "daily", at_time="18:30")
    calls = []

    class R:
        returncode, stdout, stderr = 0, "", ""
    paths = Paths()
    task = A.install_task(conn, wid, paths, "C:/x/run.bat", runner=lambda a, **k: calls.append(a) or R())
    a = calls[0]
    assert task == "AIDW-Nightly_Post" and a[:2] == ["schtasks", "/Create"] and "/IT" in a and "LIMITED" in a
    assert a[a.index("/SC") + 1] == "DAILY" and a[a.index("/ST") + 1] == "18:30"
    bat = (paths.workflows_dir / "schedules" / "AIDW-Nightly_Post.bat").read_text()
    assert 'workflow scheduled "Nightly Post"' in bat and "run.bat" in bat
    A.set_schedule(conn, wid, "admin", "interval", every_min=15)
    A.install_task(conn, wid, paths, "C:/x/run.bat", runner=lambda a, **k: calls.append(a) or R())
    assert calls[1][calls[1].index("/SC") + 1] == "MINUTE" and calls[1][calls[1].index("/MO") + 1] == "15"
    A.remove_task(conn, wid, runner=lambda a, **k: calls.append(a) or R())
    assert calls[2][:3] == ["schtasks", "/Delete", "/TN"]

    class Bad:
        returncode, stdout, stderr = 1, "", "Access is denied"
    with pytest.raises(ValueError, match="Access is denied"):
        A.install_task(conn, wid, paths, "C:/x/run.bat", runner=lambda a, **k: Bad())


def _inbox(conn, tmp_path, name="Inbox1", script=RISKY, unattended=False):
    folder = tmp_path / "in"
    data = tmp_path / "sample.csv"
    data.write_text("Party,Amount\nSample,1\n")
    wid = approved_named(conn, data, name, script)
    A.set_schedule(conn, wid, "admin", "inbox", inbox_dir=str(folder), unattended=unattended,
                   grant_standing=unattended)
    return wid, folder


def test_inbox_run_processes_file_and_moves_it(env, tmp_path):
    conn, _, clk = env
    wid, folder = _inbox(conn, tmp_path)
    assert A.run_scheduled(conn, CFG, wid, Fake(), approver=lambda m: True, sleep=clk.sleep, clock=clk) is None   # empty
    (folder / "jobs.csv").write_text("Party,Amount\nAcme,10\nBeta,20\n")
    fake = Fake()
    res = A.run_scheduled(conn, CFG, wid, fake, approver=lambda m: True, sleep=clk.sleep, clock=clk)
    assert res.status == "completed" and res.rows_done == 2 and fake.clicks == ["Save", "Save"]
    assert not (folder / "jobs.csv").exists() and len(list((folder / "done").glob("*_jobs.csv"))) == 1
    row = conn.execute("SELECT trigger_kind, source_file FROM workflow_runs WHERE id=?", (res.run_id,)).fetchone()
    assert tuple(row) == ("inbox", "jobs.csv")
    assert A.run_scheduled(conn, CFG, wid, Fake(), approver=lambda m: True, sleep=clk.sleep, clock=clk) is None  # nothing left


def test_failed_inbox_run_is_not_retried_and_file_is_set_aside(env, tmp_path):
    conn, _, clk = env
    wid, folder = _inbox(conn, tmp_path)
    (folder / "jobs.csv").write_text("Party,Amount\nAcme,10\nBeta,20\n")
    fake = Fake()
    fake.buttons = set()                                                   # Save button vanished
    res = A.run_scheduled(conn, CFG, wid, fake, approver=lambda m: True, sleep=clk.sleep, clock=clk)
    assert res.status == "failed"
    failed = list((folder / "failed").glob("*_jobs.csv"))
    assert len(failed) == 1 and "Nothing was retried" in (folder / "failed" / (failed[0].name + ".why.txt")).read_text()
    assert A.run_scheduled(conn, CFG, wid, Fake(), approver=lambda m: True, sleep=clk.sleep, clock=clk) is None


def test_bad_column_file_goes_to_failed_without_touching_screen(env, tmp_path):
    conn, _, clk = env
    wid, folder = _inbox(conn, tmp_path)
    (folder / "bad.csv").write_text("Name,Value\nx,1\n")
    fake = Fake()
    res = A.run_scheduled(conn, CFG, wid, fake, approver=lambda m: True, sleep=clk.sleep, clock=clk)
    assert res.status == "failed" and fake.calls == 0 and len(list((folder / "failed").glob("*bad.csv"))) == 1


def test_unattended_standing_approval(env, tmp_path):
    conn, _, clk = env
    wid, folder = _inbox(conn, tmp_path, "Un1", unattended=True)
    (folder / "j.csv").write_text("Party,Amount\nAcme,10\nBeta,20\n")
    asked = []
    res = A.run_scheduled(conn, CFG, wid, Fake(), approver=lambda m: asked.append(m) or True, sleep=clk.sleep, clock=clk)
    assert res.status == "completed" and res.rows_done == 2 and asked == []             # nobody was asked
    assert any(r["detail"] and "standing approval" in r["detail"] for r in A.run_log(conn, res.run_id))
    # editing the workflow cancels everything: it is a draft again, nothing runs
    A.update_workflow(conn, wid, "admin", script=RISKY + "wait 1s\n")
    (folder / "k.csv").write_text("Party,Amount\nZed,5\n")
    fake = Fake()
    res = A.run_scheduled(conn, CFG, wid, fake, approver=lambda m: True, sleep=clk.sleep, clock=clk)
    assert res.status == "failed" and fake.calls == 0 and "not approved" in res.message


def test_unattended_without_standing_approval_or_with_person_step_stops(env, tmp_path):
    conn, data, clk = env
    wid = approved_named(conn, data, "U2")
    r = A.Runner(conn, CFG, Fake(), lambda m: True, actor="s", sleep=clk.sleep, clock=clk, unattended=True)
    res = r.run(wid)
    assert res.status == "failed" and "no standing approval" in res.message
    w2 = approved_named(conn, data, "U3", 'expect screen: receipt voucher cash\napprove "go?"\nclick "Next"\n')
    fake = Fake()
    r = A.Runner(conn, CFG, fake, lambda m: True, actor="s", sleep=clk.sleep, clock=clk, unattended=True)
    res = r.run(w2)
    assert res.status == "declined" and "needs a person" in res.message and fake.clicks == []


def test_scheduled_run_skips_when_already_running_or_disabled(env, tmp_path):
    conn, _, clk = env
    wid, folder = _inbox(conn, tmp_path, "Busy")
    (folder / "j.csv").write_text("Party,Amount\nA,1\n")
    conn.execute("INSERT INTO workflow_runs(workflow_id, version, mode, started_by, started_at, status, trigger_kind) "
                 "VALUES (?,?,?,?,?,?,?)", (wid, 1, "live", "x", __import__("time").time(), "running", "inbox"))
    assert A.run_scheduled(conn, CFG, wid, Fake(), approver=lambda m: True, sleep=clk.sleep, clock=clk) is None
    assert (folder / "j.csv").exists()
    conn.execute("DELETE FROM workflow_runs")
    conn.execute("UPDATE workflow_schedules SET enabled=0")
    assert A.run_scheduled(conn, CFG, wid, Fake(), approver=lambda m: True, sleep=clk.sleep, clock=clk) is None


def test_failed_scheduled_run_shows_on_dashboard(env, tmp_path):
    import datetime as dt2
    from aidw import dashboard
    conn, data, _ = env
    wid = approved_named(conn, data, "Dash")
    A.record_failed_run(conn, wid, "daily", "tally.exe is not open. Open it before the scheduled time.")
    d = dashboard.build(conn, CFG, "week", dt2.date.today())
    texts = " | ".join(i["text"] + " " + i["why"] for i in d["attention"])
    assert "Scheduled workflow 'Dash' failed" in texts and "never retried" in texts


def test_inspect_verdicts_and_no_data_leak():
    from aidw import uia_driver as U
    good = U.analyse_controls("x.exe", [("Edit", "Party", False), ("Edit", "Amount", False), ("Button", "Save", False),
                                        ("Edit", "Password", True)])
    assert good.verdict == "GOOD" and good.password_fields == 1 and good.sample_fields == ["Party", "Amount"]
    part = U.analyse_controls("x.exe", [("Edit", "", False)] * 5 + [("Edit", "Party", False), ("Button", "Save", False)])
    assert part.verdict == "PARTIAL"
    none = U.analyse_controls("x.exe", [("Edit", "", False), ("Button", "", False), ("Pane", "x", False)])
    assert none.verdict == "NOT SUITABLE"
    leak = U.analyse_controls("x.exe", [("Edit", "john@x.com", False), ("Edit", "Order 123456", False),
                                        ("Button", "Save", False)])
    text = U.inspect_text(leak)
    assert "john" not in text and "123456" not in text and leak.rejected_names == 2
    assert "never values" in text


def test_cli_stage8(home, tmp_path, capsys):
    from aidw.cli import main
    data = tmp_path / "d.csv"
    data.write_text("Party,Amount\nAcme,10\n")
    script = tmp_path / "s.txt"
    script.write_text(SAFE)
    assert main(["workflow", "new", "Cli8", "--app", "tally.exe", "--data", str(data)]) == 0
    assert main(["workflow", "set", "Cli8", "--script", str(script)]) == 0
    assert main(["workflow", "schedule", "Cli8", "--daily", "18:30"]) == 1               # not approved
    assert main(["workflow", "dryrun", "Cli8"]) == 0 and main(["workflow", "approve", "Cli8"]) == 0
    assert main(["workflow", "template", "Cli8"]) == 0
    assert main(["workflow", "schedule", "Cli8"]) == 1                                   # no kind given
    assert main(["workflow", "schedule", "Cli8", "--daily", "18:30"]) == 0
    assert main(["workflow", "scheduled", "Cli8"]) == 1                                  # Windows-only live part
    assert main(["workflow", "unschedule", "Cli8"]) == 0
    assert main(["inspect", "--app", "x.exe"]) == 1                                      # Windows only
    out = capsys.readouterr().out
    assert "Created:" in out and "Schedule saved" in out


# ------------------------------------------------------------------ demo data
def test_demo_data_is_separate_labelled_and_analysed(tmp_path):
    from aidw import demo, screens
    from aidw.db import connect
    paths = demo.demo_paths(tmp_path / "demo")
    info = demo.generate(paths, days=3, shot_rate=0.2, end=dt.date(2026, 11, 27), progress=lambda *_: None)
    assert info["days"] == 3 and info["staff"] == 6 and info["screenshots"] > 20
    assert (paths.root / demo.MARKER).exists() and demo.last_demo_day(paths) == dt.date(2026, 11, 27)
    c = connect(paths.db_file)
    names = {g["name"] for g in screens.list_groups(c)}
    assert {"Receipt voucher entry", "Sales invoice entry", "Bank reconciliation"} <= names
    assert c.execute("SELECT status FROM workflows WHERE name='Receipt voucher entry'").fetchone()[0] == "approved"
    assert c.execute("SELECT COUNT(*) FROM process_instances").fetchone()[0] > 50
    c.close()
    demo.touch(paths)
    demo.generate(paths, days=2, shot_rate=0.1, end=dt.date(2026, 11, 27), progress=lambda *_: None)     # re-run replaces it
    # never overwrites a real data folder
    real = tmp_path / "real"
    real.mkdir()
    (real / "aidw.db").write_text("x")
    with pytest.raises(ValueError, match="not a demo folder"):
        demo.generate(demo.demo_paths(real), days=2, progress=lambda *_: None)
    assert (real / "aidw.db").read_text() == "x"
