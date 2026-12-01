"""Command-line entry point.

    python src/run_recon.py                      # uses data/input and writes to output/
    python src/run_recon.py --input my_files/ --output results/
    python src/run_recon.py --generate           # regenerate the synthetic data first
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import ROOT  # noqa: E402
from recon_engine import run_reconciliation  # noqa: E402
from report import write_all  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Multi-market GCC trade reconciliation")
    ap.add_argument("--input", default=str(ROOT / "data" / "input"), help="folder with the input CSV files")
    ap.add_argument("--output", default=str(ROOT / "output"), help="folder for reports")
    ap.add_argument("--config", default=None, help="path to config.json (default config/config.json)")
    ap.add_argument("--generate", action="store_true", help="regenerate synthetic data before running")
    a = ap.parse_args()

    if a.generate:
        import generate_data
        generate_data.main(a.input)

    res = run_reconciliation(a.input, a.config)
    kp = write_all(res, a.output)

    print("=" * 66)
    print(f" TRADE RECONCILIATION  |  as of {kp['as_of_date']}")
    print("=" * 66)
    print(f" Trades in books            : {kp['trades_in_books']}")
    print(f" Broker match rate          : {kp['broker_match_rate_pct']}%  (exact {kp['broker_exact_match_pct']}%)")
    print(f" Clean settlement rate      : {kp['settlement_clean_rate_pct']}%  of {kp['settlement_due_trades']} due trades")
    print(f" Pending, not yet due       : {kp['trades_pending_not_due']}")
    print(f" Total breaks               : {kp['total_breaks']}  "
          f"(High {kp['high_severity']}, Medium {kp['medium_severity']}, Low {kp['low_severity']})")
    print(f" Gross value in break (USD) : {kp['gross_value_in_break_usd']:,.0f}")
    print(f" Breaks aged over 3 days    : {kp['breaks_aged_over_3_days']}")
    print("-" * 66)
    for k, v in kp["breaks_by_type"].items():
        print(f"   {k:<34}{v:>4}")
    print("-" * 66)
    print(f" Reports written to {a.output}")


if __name__ == "__main__":
    main()
