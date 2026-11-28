import json
import sqlite3

import pytest
from PIL import Image

from aidw import privacy
from aidw.config import Config
from aidw.db import _MIGRATIONS, init_db
from aidw.paths import Paths
from aidw.recorder.core import RecorderCore, WindowInfo
from test_core import Fake


# ------------------------------------------------------------ pure functions
@pytest.mark.parametrize("raw,expected", [
    ("https://now.hdfc.bank.in/retail-app/transfers?x=1", "now.hdfc.bank.in"),
    ("now.hdfc.bank.in/retail-app", "now.hdfc.bank.in"),
    ("docs.google.com/spreadsheets/d/SECRET#gid=0", "docs.google.com"),
    ("user:pw@example.com:8080/a", "example.com"),
    ("how to cook rice", None), ("", None), (None, None), ("localhost:3000", None),
])
def test_extract_domain(raw, expected):
    assert privacy.extract_domain(raw) == expected


def test_domain_rules():
    cfg = Config(excluded_domains=["secret.example.com"])
    for d in ("now.hdfc.bank.in", "netbanking.hdfcbank.com", "www.onlinesbi.sbi.co.in",
              "pay.paytm.com", "checkout.razorpay.com", "a.secret.example.com", "secret.example.com"):
        assert privacy.domain_is_sensitive(d, cfg), d
    for d in ("mail.google.com", "docs.google.com", "example.com", None):
        assert not privacy.domain_is_sensitive(d, cfg), d
    # built-in rules cannot be disabled by an empty config
    assert privacy.domain_is_sensitive("now.hdfc.bank.in", Config(excluded_domains=[]))


def test_ocr_sensitive_detection():
    screen = "Additional verification using Debit Card\nDebit Card 4160 **** **** 5008\nExpiry Date PIN Submit"
    assert privacy.ocr_is_sensitive(screen)
    assert privacy.ocr_is_sensitive("Card: 4111 1111 1111 1111")          # valid Luhn
    assert privacy.ocr_is_sensitive("Enter the OTP sent to your phone")
    assert not privacy.ocr_is_sensitive("Invoice 1234567890123457 total 5000")   # fails Luhn
    assert not privacy.ocr_is_sensitive("Quarterly sales summary for the northern region")
    assert not privacy.ocr_is_sensitive("")


def test_luhn():
    assert privacy.luhn_ok("4111111111111111") and not privacy.luhn_ok("4111111111111112")


def test_ocr_terms_are_a_safe_bag_of_words():
    text = "Sales report for Rajesh 9876543210 raj@example.com sales sales invoice total click here"
    terms = privacy.ocr_terms(text)
    assert terms[0] == "sales"
    assert "9876543210" not in " ".join(terms) and "example" not in terms
    assert "click" not in terms and len(privacy.ocr_terms("word " * 1000 + " ".join(f"abc{chr(97+i%26)}x" * 1 for i in range(500)))) <= 80


# ------------------------------------------------------------ recorder core
@pytest.fixture
def rig(home):
    paths = Paths()
    paths.ensure_dirs()
    conn = init_db(paths.db_file)
    fake = Fake()
    state = {"domain": "mail.google.com", "ocr": "Quarterly sales summary region", "ocr_boom": False}
    prov = fake.providers()
    prov.browser_domain = lambda w: state["domain"]
    def ocr(img):
        if state["ocr_boom"]:
            raise RuntimeError("ocr down")
        return state["ocr"]
    prov.ocr = ocr
    fake.win = WindowInfo(9, "chrome.exe", "Inbox - Google Chrome", hwnd=77)
    core = RecorderCore(Config(domain_check_sec=1), conn, prov, paths.screenshots_dir,
                        username="alice", hostname="PC1", clock=lambda: fake.t)
    core.start()

    def adv(sec):
        for _ in range(int(sec)):
            fake.t += 1
            core.tick()
    return type("R", (), dict(conn=conn, fake=fake, core=core, state=state, adv=staticmethod(adv),
                              paths=paths))


def rows(r, sql):
    return r.conn.execute(sql).fetchall()


def test_normal_site_domain_and_terms_stored(rig):
    rig.adv(5)
    seg = rows(rig, "SELECT url_domain FROM app_segments")[0]
    assert seg["url_domain"] == "mail.google.com"
    shot = rows(rig, "SELECT ocr_terms FROM screenshots")[0]
    assert "quarterly" in shot["ocr_terms"] and "sales" in shot["ocr_terms"]


def test_banking_domain_with_innocent_title_is_excluded(rig):
    rig.state["domain"] = "now.hdfc.bank.in"
    rig.fake.win = WindowInfo(9, "chrome.exe", "Home - Google Chrome", hwnd=77)
    rig.adv(40)
    assert rig.fake.captures == 0
    seg = rows(rig, "SELECT * FROM app_segments")[0]
    assert seg["excluded"] == 1 and seg["window_title"] == "[excluded]" and seg["url_domain"] is None


def test_domain_changes_in_same_tab_start_new_segment_and_stop_capture(rig):
    rig.adv(5)
    before = rig.fake.captures
    rig.state["domain"] = "netbanking.hdfcbank.com"        # same title, navigated to a bank
    rig.adv(40)
    assert rig.fake.captures == before
    assert [s["excluded"] for s in rows(rig, "SELECT excluded FROM app_segments ORDER BY id")] == [0, 1]


def test_ocr_sensitive_screenshot_discarded(rig):
    rig.state["ocr"] = "Enter your PIN to continue"
    rig.adv(40)
    assert rows(rig, "SELECT COUNT(*) c FROM screenshots")[0]["c"] == 0
    assert not list(rig.paths.screenshots_dir.rglob("*.jpg"))              # nothing on disk
    ev = rows(rig, "SELECT detail FROM events WHERE type='screenshot_skipped'")
    assert json.loads(ev[0]["detail"])["reason"] == "ocr_sensitive"


def test_ocr_failure_keeps_recording_and_ocr_can_be_disabled(rig):
    rig.state["ocr_boom"] = True
    rig.adv(5)
    assert rows(rig, "SELECT COUNT(*) c FROM screenshots")[0]["c"] >= 1
    assert rows(rig, "SELECT ocr_terms FROM screenshots")[0]["ocr_terms"] is None


def test_store_terms_off(rig):
    rig.core.cfg.store_ocr_terms = False
    rig.adv(5)
    assert rows(rig, "SELECT ocr_terms FROM screenshots")[0]["ocr_terms"] is None


def test_unreadable_address_bar_noted_once(rig):
    rig.core.p.browser_domain = lambda w: None
    rig.adv(10)
    notes = rows(rig, "SELECT * FROM events WHERE type='agent_note'")
    assert len(notes) == 1


# ------------------------------------------------------------ migration
def test_upgrade_from_v1_database(home):
    paths = Paths()
    paths.data_dir.mkdir(parents=True)
    conn = sqlite3.connect(paths.db_file)
    conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
    conn.executescript("BEGIN;" + _MIGRATIONS[1] + "INSERT INTO schema_version VALUES (1);COMMIT;")
    conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version)"
                 " VALUES ('a','b',1,1,'t')")
    conn.commit()
    conn.close()
    up = init_db(paths.db_file)
    from aidw.db import SCHEMA_VERSION
    assert up.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == SCHEMA_VERSION
    assert up.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1     # data kept
    cols = [r[1] for r in up.execute("PRAGMA table_info(app_segments)")]
    assert "url_domain" in cols
