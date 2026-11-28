import json
import sqlite3

import pytest

from aidw import privacy
from aidw.config import Config, ConfigError
from aidw.db import SCHEMA_VERSION, init_db
from aidw.paths import Paths


# ------------------------------------------------------------------ config
def test_default_config_is_valid():
    assert Config().validate() == []


@pytest.mark.parametrize("field,value", [
    ("screenshot_interval_sec", 1), ("jpeg_quality", 100), ("idle_threshold_sec", "x"),
    ("mask_titles", "yes"), ("excluded_title_patterns", ["(unclosed"]),
])
def test_invalid_values_rejected(field, value):
    with pytest.raises(ConfigError):
        Config.from_dict({field: value})


def test_load_write_roundtrip(tmp_path):
    f = tmp_path / "c" / "config.json"
    assert Config.write_default(f) is True
    assert Config.write_default(f) is False          # never overwrites silently
    assert Config.load(f) == Config()


def test_bad_json_message(tmp_path):
    f = tmp_path / "config.json"
    f.write_text("{oops", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid JSON"):
        Config.load(f)


def test_unknown_key_ignored(tmp_path):
    f = tmp_path / "config.json"
    f.write_text(json.dumps({"nonsense": 1, "jpeg_quality": 70}), encoding="utf-8")
    assert Config.load(f).jpeg_quality == 70


def test_config_hash_changes():
    assert Config().hash() != Config(jpeg_quality=61).hash()


# ---------------------------------------------------------------------- db
def test_init_db_idempotent_and_fk(home):
    paths = Paths()
    c1 = init_db(paths.db_file)
    c1.close()
    c2 = init_db(paths.db_file)
    assert c2.execute("SELECT MAX(version) v FROM schema_version").fetchone()["v"] == SCHEMA_VERSION
    assert c2.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with pytest.raises(sqlite3.IntegrityError):
        c2.execute("INSERT INTO events(session_id, ts, type) VALUES (999, 1, 'x')")
    with pytest.raises(sqlite3.IntegrityError):
        c2.execute("INSERT INTO alerts(ts, severity, kind, message) VALUES (1,'bad','k','m')")


def test_newer_schema_refused(home):
    paths = Paths()
    conn = init_db(paths.db_file)
    conn.execute("INSERT INTO schema_version(version) VALUES (99)")
    conn.commit()
    conn.close()
    with pytest.raises(RuntimeError, match="newer"):
        init_db(paths.db_file)


# ----------------------------------------------------------------- privacy
def test_mask_text():
    assert privacy.mask_text("Invoice 1234567890 - Excel") == "Invoice [number] - Excel"
    assert privacy.mask_text("Card 4111 1111 1111 1111") == "Card [number]"
    assert privacy.mask_text("mail raj@example.com") == "mail [email]"
    assert privacy.mask_text("Report 2026 Q3") == "Report 2026 Q3"


def test_exclusions():
    cfg = Config()
    assert privacy.is_excluded("KeePass.exe", "x", cfg)
    assert privacy.is_excluded("chrome.exe", "Sign in - Enter Password", cfg)
    assert privacy.is_excluded("msedge.exe", "New tab - InPrivate", cfg)
    assert not privacy.is_excluded("EXCEL.EXE", "Sales.xlsx - Excel", cfg)


def test_ui_sensitive():
    cfg = Config()
    assert privacy.ui_is_sensitive(privacy.UiInfo(is_password=True), cfg)
    assert privacy.ui_is_sensitive(privacy.UiInfo(name="Enter password"), cfg)
    assert not privacy.ui_is_sensitive(privacy.UiInfo(name="Customer name"), cfg)
    assert not privacy.ui_is_sensitive(None, cfg)


@pytest.mark.parametrize("title", [
    "Manage Limit - Google Chrome", "Send Money - Google Chrome", "Debit Cards - Google Chrome",
    "Scheduled Transfers - Google Chrome", "Welcome to HDFC Bank NetBanking - Google Chrome",
    "Sign in to HDFC Net Banking - Google Chrome", "Additional verification - Chrome",
])
def test_banking_titles_always_excluded(title):
    # even if an administrator removes every pattern from config.json
    cfg = Config(excluded_title_patterns=[], excluded_processes=[])
    assert privacy.is_excluded("chrome.exe", title, cfg)


@pytest.mark.parametrize("title", ["Sales.xlsx - Excel", "Gateway of Tally", "Payment Voucher - Tally",
                                    "Bank Reconciliation - Tally", "Inbox - Outlook"])
def test_normal_work_not_excluded(title):
    assert not privacy.is_excluded("x.exe", title, Config())
