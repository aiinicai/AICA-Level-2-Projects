"""Template-driven commentary. Only facts derivable from the data; no causes are invented."""
from __future__ import annotations

import pandas as pd

from .format import ADV, FAV, fmt_amount, fmt_pct


def ordinal(n: int) -> str:
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _verb(group: str, direction: str) -> str:
    if group == "Revenue":
        return "fell short of budget by" if direction == ADV else "exceeded budget by"
    return "overspent by" if direction == ADV else "underspent by"


def _noun(group: str, direction: str) -> str:
    if group == "Revenue":
        return "shortfall" if direction == ADV else "outperformance"
    return "overspend" if direction == ADV else "underspend"


def sentence(row: pd.Series, period: pd.Timestamp, share: float, number_mode: str = "indian") -> str:
    """One commentary sentence for a MTD line row (needs the columns produced by variance.line_table)."""
    direction = row["direction"]
    mag = fmt_amount(abs(row["variance_abs"]), number_mode, 1)
    pct = fmt_pct(row["variance_pct"], 1) if pd.notna(row["variance_pct"]) else "n/m, no budget"
    n = int(row.get("run_months", 1) or 1)
    if n >= 3:
        persist = f"the {ordinal(n)} consecutive month of {_noun(row['account_group'], direction)}"
    elif n == 2:
        persist = f"the 2nd consecutive month of {_noun(row['account_group'], direction)}"
    else:
        persist = f"a one-off this month (previous month was not {direction.lower()})"
    scope = "adverse" if direction == ADV else "favourable"
    return (f"{row['gl_name']} ({row['cost_centre']}) {_verb(row['account_group'], direction)} {mag} ({pct}) in "
            f"{period:%b-%y}, {persist}; it accounts for {share:.0%} of total {scope} variance this month.")


def commentary(mtd: pd.DataFrame, period: pd.Timestamp, n_adv: int = 5, n_fav: int = 3,
               number_mode: str = "indian") -> dict[str, list[str]]:
    """Top adverse and favourable commentary from a MTD line table."""
    if mtd is None or mtd.empty:
        return {"adverse": [], "favourable": []}
    adv = mtd[mtd["fav_impact"] < 0].copy()
    fav = mtd[mtd["fav_impact"] > 0].copy()
    adv_total = float((-adv["fav_impact"]).sum())
    fav_total = float(fav["fav_impact"].sum())
    out = {"adverse": [], "favourable": []}
    for _, r in adv.sort_values("fav_impact").head(n_adv).iterrows():
        if r["direction"] == ADV:
            out["adverse"].append(sentence(r, period, (-r["fav_impact"]) / adv_total if adv_total else 0.0, number_mode))
    for _, r in fav.sort_values("fav_impact", ascending=False).head(n_fav).iterrows():
        if r["direction"] == FAV:
            out["favourable"].append(sentence(r, period, r["fav_impact"] / fav_total if fav_total else 0.0, number_mode))
    return out
