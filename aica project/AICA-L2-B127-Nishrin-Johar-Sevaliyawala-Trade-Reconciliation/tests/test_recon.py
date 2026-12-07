"""Automated checks. Run from the project root:  python -m pytest -q"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from common import add_business_days, is_business_day, load_config, expected_settle_date  # noqa: E402
from recon_engine import run_reconciliation, validate_inputs, load_inputs  # noqa: E402


@pytest.fixture(scope="module")
def result():
    return run_reconciliation(ROOT / "data" / "input")


@pytest.fixture(scope="module")
def truth():
    return pd.read_csv(ROOT / "data" / "ground_truth_injected_breaks.csv")


def test_every_injected_break_is_found(result, truth):
    found = set(zip(result["breaks"]["key"], result["breaks"]["break_type"]))
    missed = [(k, t) for k, t in zip(truth["key"], truth["expected_break"]) if (k, t) not in found]
    assert not missed, f"engine missed {len(missed)} injected breaks: {missed[:5]}"


def test_no_false_positives(result, truth):
    expected = set(zip(truth["key"], truth["expected_break"]))
    extra = [(k, t) for k, t in zip(result["breaks"]["key"], result["breaks"]["break_type"]) if (k, t) not in expected]
    assert not extra, f"unexpected breaks raised: {extra[:5]}"


def test_split_fills_are_matched_not_broken(result):
    tb = result["trade_broker"]
    assert (tb["status"] == "MATCHED_SPLIT_FILLS").sum() > 0
    assert tb[tb["status"] == "MATCHED_SPLIT_FILLS"]["break_types"].eq("").all()


def test_rounding_noise_is_within_tolerance(result):
    assert (result["trade_broker"]["status"] == "MATCHED_WITHIN_TOLERANCE").sum() > 0


def test_every_trade_has_exactly_one_status(result):
    assert result["trade_broker"]["trade_id"].is_unique


def test_break_fields_complete(result):
    b = result["breaks"]
    for col in ["break_id", "severity", "owner", "suggested_action", "aging_bucket", "value_usd"]:
        assert b[col].notna().all() and (b[col].astype(str) != "").all()
    assert set(b["severity"]) <= {"High", "Medium", "Low"}
    assert b["break_id"].is_unique


def test_always_high_types_are_high(result):
    cfg = result["cfg"]
    b = result["breaks"]
    sub = b[b["break_type"].isin(cfg["severity"]["always_high_types"])]
    assert (sub["severity"] == "High").all()


def test_pending_not_due_trades_are_not_breaks(result):
    tc = result["trade_custodian"]
    pend = tc[tc["status"] == "PENDING_NOT_DUE"]["trade_id"]
    br = result["breaks"]
    assert not br[(br["recon_type"] == "TRADE_VS_CUSTODIAN") & br["key"].isin(pend)].shape[0]


def test_calendar_uses_each_markets_own_weekend():
    cfg = load_config()
    # Wednesday 2026-11-18: Saudi (Fri/Sat weekend) settles T+2 on Sunday; UAE (Sat/Sun weekend) on Friday
    assert str(expected_settle_date("2026-11-18", cfg["markets"]["TADAWUL"])) == "2026-11-22"
    assert str(expected_settle_date("2026-11-18", cfg["markets"]["ADX"])) == "2026-11-20"
    assert not is_business_day("2026-11-18", cfg["markets"]["MSX"])  # illustrative holiday


def test_input_validation_rejects_bad_files():
    data = load_inputs(ROOT / "data" / "input")
    data["internal"] = data["internal"].drop(columns=["isin"])
    with pytest.raises(ValueError):
        validate_inputs(data)


def test_dashboards_are_written(tmp_path):
    from report import write_all
    res = run_reconciliation(ROOT / "data" / "input")
    write_all(res, tmp_path)
    html = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert "__DATA__" not in html and "BRK-0001" in html
    assert (tmp_path / "reconciliation_report.xlsx").stat().st_size > 10000
    assert (tmp_path / "dashboard.png").exists()


# ---------------------------------------------------------------------------------------------
# five separate daily sample folders (data/daily_samples/dayN_YYYY-MM-DD)
# ---------------------------------------------------------------------------------------------
DAILY_DIRS = sorted((ROOT / "data" / "daily_samples").glob("day*_*"))


def test_five_daily_sample_folders_exist():
    assert len(DAILY_DIRS) == 5
    for d in DAILY_DIRS:
        for f in ["internal_trades.csv", "broker_confirmations.csv", "custodian_settlements.csv", "positions_books.csv",
                  "positions_custodian.csv", "cash_books.csv", "cash_custodian.csv", "fx_rates.csv",
                  "security_master.csv", "config.json", "answer_key_injected_breaks.csv"]:
            assert (d / f).exists(), f"{d.name} is missing {f}"


@pytest.mark.parametrize("folder", DAILY_DIRS, ids=[d.name for d in DAILY_DIRS])
def test_each_daily_folder_reconciles_exactly(folder):
    res = run_reconciliation(folder, folder / "config.json")
    truth = pd.read_csv(folder / "answer_key_injected_breaks.csv")
    exp = set(zip(truth["key"], truth["expected_break"]))
    got = set(zip(res["breaks"]["key"], res["breaks"]["break_type"]))
    assert not exp - got, f"{folder.name}: missed {sorted(exp - got)[:5]}"
    assert not got - exp, f"{folder.name}: false alarms {sorted(got - exp)[:5]}"
    assert str(res["as_of"]) == folder.name.split("_")[1]


def test_daily_folders_are_genuinely_different():
    keys = []
    for d in DAILY_DIRS:
        t = pd.read_csv(d / "internal_trades.csv")
        keys.append((len(t), t["trade_date"].min(), t["trade_date"].max()))
    assert len(set(keys)) == 5
