"""Build five separate daily sample datasets, each in its own folder.

    python src/generate_daily_samples.py            # generate + reconcile + verify all five days

Each folder under data/daily_samples/ is a self-contained "end of day" file set (internal trades,
broker confirms, custodian settlements, positions, cash, FX, security master), a config.json with
that day's as-of date, and an answer key of the errors that were injected. Each day uses a different
seed, volume and error level so the days look different:

    day1  Sun 01 Nov 2026  normal
    day2  Mon 02 Nov 2026  quiet day (few errors)
    day3  Tue 03 Nov 2026  bad day (many errors, more settlement fails)
    day4  Wed 04 Nov 2026  normal, slightly busier
    day5  Thu 05 Nov 2026  busy day (high volume, more errors)

Run any single day through the tool with, for example:

    python src/run_recon.py --input data/daily_samples/day3_2026-11-03 \
        --config data/daily_samples/day3_2026-11-03/config.json --output output/daily/day3_2026-11-03

All data is synthetic. No real client, security or broker data is used.
"""
import json
import sys
from datetime import timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import generate_data  # noqa: E402
from common import ROOT, is_business_day, load_config, to_date  # noqa: E402
from recon_engine import run_reconciliation  # noqa: E402
from report import write_all  # noqa: E402

DAYS = [
    # label, as-of date, seed, trades per trade-date, error level, description
    ("day1", "2026-11-01", 201, 60, 1.0, "Normal day"),
    ("day2", "2026-11-02", 202, 50, 0.4, "Quiet day - few errors"),
    ("day3", "2026-11-03", 203, 70, 1.8, "Bad day - many errors and settlement fails"),
    ("day4", "2026-11-04", 204, 70, 1.0, "Normal day, slightly busier"),
    ("day5", "2026-11-05", 205, 100, 1.3, "Busy day - high volume, more errors"),
]
TRADE_DATES_PER_FOLDER = 4  # the as-of day plus the three trading days before it, so T+2 settlements fall due


def trade_dates_for(as_of_str, cfg):
    """The last four calendar days up to as_of on which at least one GCC market is open."""
    d = to_date(as_of_str)
    out = []
    while len(out) < TRADE_DATES_PER_FOLDER:
        if any(is_business_day(d, m) for m in cfg["markets"].values()):
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return sorted(out)


def build_all(root=ROOT, quiet=False):
    base = Path(root) / "data" / "daily_samples"
    out_base = Path(root) / "output" / "daily"
    summary = []
    for label, as_of, seed, per_day, err, desc in DAYS:
        folder = base / f"{label}_{as_of}"
        base_cfg = load_config()
        dates = trade_dates_for(as_of, base_cfg)

        generate_data.main(out_dir=folder, seed=seed, trade_dates=dates, as_of_date=as_of,
                           trades_per_day=per_day, truth_path=folder / "answer_key_injected_breaks.csv", err=err)

        cfg = load_config()
        cfg["as_of_date"] = as_of
        with open(folder / "config.json", "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)

        res = run_reconciliation(folder, folder / "config.json")
        kp = write_all(res, out_base / f"{label}_{as_of}")

        truth = pd.read_csv(folder / "answer_key_injected_breaks.csv")
        exp = set(zip(truth["key"], truth["expected_break"]))
        got = set(zip(res["breaks"]["key"], res["breaks"]["break_type"]))
        missed, extra = exp - got, got - exp
        summary.append({
            "day": label, "as_of_date": as_of, "description": desc,
            "trade_dates": " ".join(d[5:] for d in dates),
            "trades": kp["trades_in_books"], "broker_match_pct": kp["broker_match_rate_pct"],
            "settlement_clean_pct": kp["settlement_clean_rate_pct"], "pending_not_due": kp["trades_pending_not_due"],
            "total_breaks": kp["total_breaks"], "high": kp["high_severity"], "medium": kp["medium_severity"],
            "low": kp["low_severity"], "gross_value_in_break_usd": round(kp["gross_value_in_break_usd"]),
            "injected": len(exp), "missed": len(missed), "false_alarms": len(extra),
        })
        if not quiet:
            print(f"{label} {as_of}: {kp['trades_in_books']} trades, {kp['total_breaks']} breaks, "
                  f"injected {len(exp)}, missed {len(missed)}, false alarms {len(extra)}")

    df = pd.DataFrame(summary)
    out_base.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_base / "daily_summary.csv", index=False)
    return df


if __name__ == "__main__":
    build_all()
