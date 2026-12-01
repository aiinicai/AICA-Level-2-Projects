"""Command line use:  python -m jet.cli ledger.csv --out report.xlsx"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import Settings
from .engine import run_tests
from .loader import DATE_ORDERS, LoadError, load_ledger, reconcile
from .report import to_csv, to_excel
from .summary import build_summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Journal Entry Testing Tool")
    p.add_argument("ledger", type=Path, help="General ledger file (.csv or .xlsx)")
    p.add_argument("--out", type=Path, default=Path("JE_Working_Paper.xlsx"))
    p.add_argument("--settings", type=Path, help="JSON settings file")
    p.add_argument("--mapping", type=Path, help='JSON {"field": "Column heading"}')
    p.add_argument("--date-order", choices=DATE_ORDERS, default="auto")
    p.add_argument("--sheet", help="Excel sheet name (default: first sheet)")
    p.add_argument("--trial-balance", type=Path, help="File with account, opening and closing balances")
    p.add_argument("--exclude-bad-rows", action="store_true", help="Exclude unreadable entries and report them")
    p.add_argument("--force", action="store_true", help="Overwrite an existing output file")
    a = p.parse_args(argv)
    try:
        inputs = [f.resolve() for f in (a.ledger, a.settings, a.mapping, a.trial_balance) if f]
        if a.out.resolve() in inputs:
            raise ValueError("The output file must be different from the input files.")
        if a.out.suffix.lower() != ".xlsx":
            raise ValueError("The output file name must end in .xlsx")
        if a.out.exists() and not a.force:
            raise ValueError(f"{a.out} already exists. Use --force to overwrite it.")
        settings = Settings.from_dict(json.loads(a.settings.read_text("utf-8-sig"))) if a.settings else Settings()
        mapping = json.loads(a.mapping.read_text("utf-8-sig")) if a.mapping else None
        ledger = load_ledger(a.ledger.read_bytes(), a.ledger.name, settings.decimals, mapping,
                             a.date_order, a.sheet, a.exclude_bad_rows)
        results = run_tests(ledger, settings)
        if a.trial_balance:
            results.reconciliation = reconcile(ledger, a.trial_balance.read_bytes(), a.trial_balance.name)
        results.commentary = build_summary(results)
        results.commentary_source = "Automated summary (rule-based)"
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_bytes(to_excel(results))
        if len(results.details) > 1_000_000:
            a.out.with_suffix(".exceptions.csv").write_bytes(to_csv(results.details))
    except (LoadError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    for w in ledger.warnings:
        print(f"WARNING: {w}")
    print(results.tests[["code", "test", "status", "exceptions", "note"]].to_string(index=False))
    counts = results.flagged["risk"].value_counts()
    print(f"\nEntries tested: {ledger.stats['entries']:,} | flagged: {len(results.flagged):,} "
          f"(High {counts.get('High', 0)}, Medium {counts.get('Medium', 0)}, Low {counts.get('Low', 0)})")
    print(f"Working paper: {a.out}")
    return 1 if results.incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
