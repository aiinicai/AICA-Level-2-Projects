"""
cli.py - the no-window version: reads an ERP file and writes the Excel report and the management deck.

  python app.py --cli --data ../2_Excel_To_Load/ERP_Sales_Data_FY2026-27.xlsx --deck
"""
from __future__ import annotations

import argparse
import os

import commentary as C
import deck_builder as DB
import engine as E
import excel_report as X
from pipeline import run_pipeline

HERE = os.path.dirname(os.path.abspath(__file__))


def run(args):
    cfg = E.load_config(args.config) if os.path.exists(args.config) else {}
    with open(args.data, "rb") as fh:
        raw = E.read_raw(fh.read(), os.path.basename(args.data))
    ov = {}
    if args.year:
        ov["current_year"] = args.year
    if args.month:
        ov["last_closed_month"] = args.month
    if not args.presenter:
        args.presenter = cfg.get("presenter_name", "")
    b = run_pipeline(raw, E.suggest_mapping(raw.columns), cfg, ov, args.data)
    os.makedirs(args.out, exist_ok=True)
    X.write_workbook(b.res, b.story, b.checks, b.assumptions, os.path.join(args.out, "report.xlsx"))
    print(b.story["headline"])
    made = ["report.xlsx"]
    if args.deck:
        deck = os.path.join(args.out, "management_deck.pptx")
        DB.build_deck(b.res, b.story, deck, args.presenter, args.presenter_title)
        made.append("management_deck.pptx")
    for c in b.checks:
        if c["level"] in ("warn", "fail"):
            print(f"  CHECK: {c['check']} - {c['detail']}")
    print("Made: " + ", ".join(made) + f" in {args.out}")
    return b


def parser():
    ap = argparse.ArgumentParser(description="Sales Performance Studio (no window)")
    ap.add_argument("--cli", action="store_true", help="run without the window")
    ap.add_argument("--data", help="the ERP extract (.xlsx or .csv)")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "3_Your_Reports"))
    ap.add_argument("--year", type=int)
    ap.add_argument("--month", type=int)
    ap.add_argument("--deck", action="store_true")
    ap.add_argument("--presenter", default="")
    ap.add_argument("--presenter-title", default="")
    return ap
