"""Bank-statement reading and reconciliation to the trial-balance cash balance."""
from __future__ import annotations

import re

import pandas as pd

NUM = r"[+-]?\d[\d,]*\.\d{1,3}"


def parse_bank_statement(text: str) -> dict:
    t = re.sub(r"\.{2,}", " ", text)
    g = lambda pat: (lambda m: float(m.group(1).replace(",", "")) if m else None)(re.search(pat, t, re.I))
    opening = g(r"Opening\s*balance\W{0,3}(" + NUM + ")")
    closing = g(r"Closing\s*balance\W{0,3}(" + NUM + ")")
    tx = []
    for m in re.finditer(r"(\d{1,2}-[A-Za-z]{3}-\d{4})\s+([A-Za-z ]+?)\s+([A-Za-z0-9&.\- ]+?)\s+([+-][\d,]+\.\d{1,3})", t):
        tx.append({"Date": pd.to_datetime(m.group(1), format="%d-%b-%Y"), "Type": m.group(2).strip(), "Narration": m.group(3).strip(),
                   "Amount": float(m.group(4).replace(",", ""))})
    return {"opening": opening, "closing": closing, "transactions": pd.DataFrame(tx)}


def reconcile(stmt: dict, ledger_cash: float, tol: float = 1.0) -> dict:
    tx = stmt["transactions"]
    moves = float(tx["Amount"].sum()) if len(tx) else 0.0
    closing = stmt.get("closing")
    diff = None if closing is None else round(ledger_cash - closing, 3)
    return {"statement_closing": closing, "ledger_cash": ledger_cash, "difference": diff,
            "reconciled": diff is not None and abs(diff) <= tol, "listed_movements": moves,
            "unlisted_movements": None if (closing is None or stmt.get("opening") is None) else round(closing - stmt["opening"] - moves, 3)}
