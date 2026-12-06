"""Recorder core tested with fake Windows providers and a fake clock."""
import json

import pytest
from PIL import Image

from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths
from aidw.privacy import UiInfo
from aidw.recorder.core import ClickEvent, Providers, RecorderCore, WindowInfo


class Fake:
    def __init__(self):
        self.t = 1_800_000_000.0
        self.win = WindowInfo(1, "EXCEL.EXE", "Sales.xlsx - Excel")
        self.idle = 0.0
        self.locked = False
        self.ui = UiInfo(name="Cell", control_type="Edit")
        self.clicks = []
        self.keys = 0
        self.captures = 0

    def providers(self):
        def capture():
            self.captures += 1
            return Image.new("RGB", (200, 100), "white")

        def drain():
            c, k = self.clicks, self.keys
            self.clicks, self.keys = [], 0
            return c, k
        return Providers(foreground=lambda: self.win, idle_seconds=lambda: self.idle,
                         is_locked=lambda: self.locked, capture=capture,
                         focused_ui=lambda: self.ui, drain_input=drain)


@pytest.fixture
def rig(home):
    paths = Paths()
    paths.ensure_dirs()
    conn = init_db(paths.db_file)
    fake = Fake()
    cfg = Config(screenshot_interval_sec=30, event_screenshot_delay_sec=1,
                 event_screenshot_min_gap_sec=5, heartbeat_sec=15, key_summary_sec=10)
    core = RecorderCore(cfg, conn, fake.providers(), paths.screenshots_dir,
                        username="alice", hostname="PC1", clock=lambda: fake.t)
    core.start()

    def advance(seconds, step=1.0):
        n = int(seconds / step)
        for _ in range(n):
            fake.t += step
            core.tick()
    rig_obj = type("Rig", (), dict(conn=conn, fake=fake, core=core, cfg=cfg,
                                   paths=paths, advance=staticmethod(advance)))
    return rig_obj


def q(rig, sql, *a):
    return rig.conn.execute(sql, a).fetchall()


def test_segments_and_app_switch_screenshots(rig):
    rig.advance(10)
    rig.fake.win = WindowInfo(2, "Tally.exe", "Gateway of Tally")
    rig.advance(10)
    segs = q(rig, "SELECT app_name, window_title FROM app_segments ORDER BY id")
    assert [s["app_name"] for s in segs] == ["EXCEL.EXE", "Tally.exe"]
    shots = q(rig, "SELECT trigger FROM screenshots")
    assert [s["trigger"] for s in shots] == ["app_switch", "app_switch"]
    for s in q(rig, "SELECT file_path FROM screenshots"):
        assert (rig.paths.screenshots_dir / s["file_path"]).exists()


def test_title_change_in_same_app_is_new_segment(rig):
    rig.advance(5)
    rig.fake.win = WindowInfo(1, "EXCEL.EXE", "Payroll.xlsx - Excel")
    rig.advance(5)
    assert len(q(rig, "SELECT * FROM app_segments")) == 2


def test_periodic_screenshots(rig):
    rig.advance(95)
    triggers = [r["trigger"] for r in q(rig, "SELECT trigger FROM screenshots ORDER BY ts")]
    assert triggers[0] == "app_switch"
    assert triggers.count("interval") >= 2


def test_excluded_window_not_captured_and_title_hidden(rig):
    rig.fake.win = WindowInfo(3, "chrome.exe", "Bank login - password reset")
    rig.advance(70)
    assert rig.fake.captures == 0
    seg = q(rig, "SELECT * FROM app_segments")[0]
    assert seg["excluded"] == 1 and seg["window_title"] == "[excluded]"
    assert "password" not in json.dumps([dict(r) for r in q(rig, "SELECT * FROM events")])
    rig.fake.clicks = [ClickEvent(rig.fake.t, 5, 5, "left")]
    rig.advance(2)
    assert q(rig, "SELECT * FROM events WHERE type='click'") == []   # not logged in detail


def test_password_field_skips_screenshot(rig):
    rig.fake.ui = UiInfo(name="Pwd", is_password=True)
    rig.advance(40)
    assert rig.fake.captures == 0
    skipped = q(rig, "SELECT detail FROM events WHERE type='screenshot_skipped'")
    assert len(skipped) == 1                                   # logged once per segment
    assert json.loads(skipped[0]["detail"])["reason"] == "sensitive_field"


def test_title_masking(rig):
    rig.fake.win = WindowInfo(1, "EXCEL.EXE", "Acct 123456789012 - Excel")
    rig.advance(3)
    assert q(rig, "SELECT window_title FROM app_segments")[0][0] == "Acct [number] - Excel"


def test_clicks_and_key_counts_only(rig):
    rig.advance(3)
    rig.fake.clicks = [ClickEvent(rig.fake.t, 10, 20, "left")]
    rig.fake.keys = 42
    rig.advance(12)
    click = q(rig, "SELECT detail FROM events WHERE type='click'")
    assert json.loads(click[0]["detail"]) == {"x": 10, "y": 20, "button": "left"}
    ks = q(rig, "SELECT detail FROM events WHERE type='key_summary'")
    assert json.loads(ks[0]["detail"]) == {"count": 42}
    rig.core.stop()
    seg = q(rig, "SELECT click_count, key_count FROM app_segments")[0]
    assert (seg["click_count"], seg["key_count"]) == (1, 42)


def test_idle_and_resume(rig):
    rig.advance(300)
    rig.fake.idle = 130.0
    rig.advance(5)
    assert len(q(rig, "SELECT * FROM events WHERE type='idle_start'")) == 1
    seg = q(rig, "SELECT start_ts, end_ts FROM app_segments")[0]
    assert seg["end_ts"] < rig.fake.t - 125          # closed at idle start, not now
    shots_before = rig.fake.captures
    rig.advance(60)
    assert rig.fake.captures == shots_before          # nothing captured while idle
    rig.fake.idle = 0.0
    rig.advance(3)
    assert len(q(rig, "SELECT * FROM events WHERE type='idle_end'")) == 1
    assert len(q(rig, "SELECT * FROM app_segments")) == 2


def test_lock_screen_pauses_everything(rig):
    rig.advance(5)
    rig.fake.locked = True
    rig.fake.keys = 99
    rig.advance(40)
    assert rig.fake.captures == 1                     # only the pre-lock app_switch shot
    rig.fake.locked = False
    rig.advance(3)
    types = [r["type"] for r in q(rig, "SELECT type FROM events")]
    assert "locked" in types and "unlocked" in types
    assert not q(rig, "SELECT * FROM events WHERE type='key_summary'")


def test_time_gap_detected(rig):
    rig.advance(5)
    rig.fake.t += 600                                  # laptop slept 10 minutes
    rig.core.tick()
    gap = q(rig, "SELECT detail FROM events WHERE type='time_gap'")
    assert len(gap) == 1 and json.loads(gap[0]["detail"])["gap_sec"] >= 600
    segs = q(rig, "SELECT start_ts, end_ts FROM app_segments ORDER BY id")
    assert segs[0]["end_ts"] - segs[0]["start_ts"] < 10     # sleep time not credited


def test_unclean_previous_session_is_marked_interrupted(rig):
    rig.advance(20)
    first = rig.core.session_id
    # simulate a crash: no stop(); a new agent starts later
    rig.fake.t += 3600
    core2 = RecorderCore(rig.cfg, rig.conn, rig.fake.providers(), rig.paths.screenshots_dir,
                         username="ALICE", hostname="pc1", clock=lambda: rig.fake.t)
    core2.start()
    old = q(rig, "SELECT end_reason FROM sessions WHERE id=?", first)[0]
    assert old["end_reason"] == "interrupted"
    ev = q(rig, "SELECT detail FROM events WHERE type='interruption'")
    assert len(ev) == 1 and json.loads(ev[0]["detail"])["gap_sec"] >= 3500


def test_clean_stop(rig):
    rig.advance(5)
    rig.core.stop()
    s = q(rig, "SELECT ended_at, end_reason FROM sessions")[0]
    assert s["end_reason"] == "shutdown" and s["ended_at"] is not None


def test_heartbeat_updates(rig):
    start_hb = q(rig, "SELECT last_heartbeat FROM sessions")[0][0]
    rig.advance(20)
    assert q(rig, "SELECT last_heartbeat FROM sessions")[0][0] > start_hb


def test_screenshot_downscaled(rig):
    rig.cfg.max_screenshot_width = 640
    rig.fake.providers()                                # no-op; keep fixture shape
    big = Image.new("RGB", (1280, 720), "blue")
    rig.core.p.capture = lambda: big
    rig.advance(3)
    row = q(rig, "SELECT width, height FROM screenshots")[0]
    assert (row["width"], row["height"]) == (640, 360)
