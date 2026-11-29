"""One-call helper that turns uploaded files (or the bundled sample files) into a fully built World for the agents."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .agents import World
from .bu import BUModel, has_bu, load_budget_bu, load_tb_bu
from .data_loader import load_ar_ap, load_budget, load_inventory, load_trial_balance, read_any
from .engine import build_model
from .predict import load_ar_bu, load_history
from .rag import load_default_kb

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample_data"


def _sheet(sheets, key):
    return next((d for n, d in sheets.items() if key in n.lower().replace("_", "").replace(" ", "")), None)


def load_world(tb_file, budget_file=None, sub_file=None, hist_file=None, docs: dict | None = None, kb=None, company="Company",
               min_cash=300_000, facility_limit=None, overrides=None) -> tuple[World, dict]:
    msgs = {"warnings": [], "errors": []}
    tb_sheets = read_any(tb_file)
    tb = load_trial_balance(tb_sheets)
    msgs["errors"] += tb.errors; msgs["warnings"] += tb.warnings
    bud_sheets = read_any(budget_file) if budget_file is not None else None
    bud = load_budget(bud_sheets) if bud_sheets else None
    if bud is not None:
        msgs["errors"] += bud.errors
    fm = build_model(tb.data, bud.data if bud and bud.data is not None else None, overrides, company=company)
    p = fm.periods[-1]
    bum = None
    if has_bu(tb_sheets):
        bum = BUModel(load_tb_bu(tb_sheets).data, (load_budget_bu(bud_sheets).data if bud_sheets else None), overrides)
    w = World(fm=fm, bum=bum, kb=kb or load_default_kb(), period=p, min_cash=min_cash, facility_limit=facility_limit, docs=docs or {})
    if sub_file is not None:
        sub = read_any(sub_file)
        w.ar, w.ap = load_ar_bu(sub), None
        ap = load_ar_ap(sub, "AP", p)
        if ap.data is not None:
            w.ap = ap.data.rename(columns={"Party": "Vendor"})
        inv = load_inventory(sub, p)
        w.inv = inv.data
        w.cust_master, w.vendor_master = _sheet(sub, "customermaster"), _sheet(sub, "vendormaster")
    if hist_file is not None:
        w.history = load_history(read_any(hist_file))
    w.build()
    return w, msgs


def load_sample_world(with_docs=True, **kw):
    docs = {}
    if with_docs:
        for f in sorted((SAMPLE / "documents").glob("*")):
            docs[f.name] = f.read_bytes()
    return load_world(SAMPLE / "Sample_TrialBalance.xlsx", SAMPLE / "Sample_Budget.xlsx", SAMPLE / "Sample_Subledgers.xlsx",
                      SAMPLE / "Sample_Payment_History.xlsx", docs, company="Gulf Equipment Trading LLC", **kw)
