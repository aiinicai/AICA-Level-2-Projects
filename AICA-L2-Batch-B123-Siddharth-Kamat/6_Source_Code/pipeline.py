"""pipeline.py - the one place that runs: map columns -> clean -> settings -> calculate -> checks -> words.

The command line, the browser app and the tests all call this, so they cannot drift apart."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import commentary as C
import engine as E


@dataclass
class Bundle:
    df: object
    cfg: dict
    res: dict
    story: dict
    checks: list
    assumptions: list
    notes: list = field(default_factory=list)


def run_pipeline(raw, mapping, base_cfg, overrides=None, filename="") -> Bundle:
    base = dict(base_cfg or {})
    divide = float((overrides or {}).get("divide_amounts_by") or base.get("divide_amounts_by") or 1)
    df, notes = E.prepare(raw, mapping, divide, int((overrides or {}).get("fy_start_month") or base.get("fy_start_month") or 1))
    ov = dict(overrides or {})
    ov["divide_amounts_by"] = divide
    cfg, assumptions = E.resolve_config(df, base, ov)
    if not (cfg.get("last_closed_month") and 1 <= cfg["last_closed_month"] <= 12):
        raise ValueError("Last closed month must be a number from 1 to 12 (1 is the first month of the financial year).")
    res = E.compute(df, cfg)
    checks = E.run_checks(df, cfg, notes) + [E.reconcile_check(res)]
    story = C.story(res)
    return Bundle(df, cfg, res, story, checks, assumptions, notes)
