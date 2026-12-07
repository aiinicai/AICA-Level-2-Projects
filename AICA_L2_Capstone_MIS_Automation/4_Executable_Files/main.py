#!/usr/bin/env python3
"""Orion Peak MIS Automation - one-command entry point.

Usage
    python main.py                       # run on the bundled sample TB
    python main.py --input my_tb.xlsx    # run on your own TB (same layout as the sample)
    python main.py --generate-sample     # regenerate the sample TB first
Libraries are installed automatically on first run.
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from mis_automation.bootstrap import ensure_packages  # noqa: E402  (stdlib only - safe before install)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Generate MIS Excel, Financial Statements and PPT from a trial balance.")
    default_in = HERE.parent / "3_Example_Files" / "Input" / "Sample_TB_Nov2026.xlsx"
    default_out = HERE.parent / "3_Example_Files" / "Output"
    ap.add_argument("--input", "-i", default=str(default_in), help="Trial balance workbook (xlsx)")
    ap.add_argument("--output", "-o", default=str(default_out), help="Output folder")
    ap.add_argument("--generate-sample", action="store_true", help="(Re)generate the fictitious sample TB at --input")
    ap.add_argument("--seed", type=int, default=2026, help="Seed for the sample generator")
    ap.add_argument("--no-ppt", action="store_true", help="Skip the PowerPoint")
    ap.add_argument("--skip-install", action="store_true", help="Do not auto-install libraries")
    args = ap.parse_args(argv)

    if not args.skip_install:
        ensure_packages()

    from mis_automation import loader, pipeline, sample_data
    inp = Path(args.input)
    if args.generate_sample or not inp.exists():
        print(f"[sample] Generating fictitious sample TB -> {inp}")
        sample_data.write_sample(inp, args.seed)
    try:
        pipeline.run(inp, args.output, make_ppt=not args.no_ppt)
    except loader.ValidationError as exc:
        print(f"\nERROR: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
