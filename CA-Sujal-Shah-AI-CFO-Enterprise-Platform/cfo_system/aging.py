"""Receivable, payable and inventory aging analysis from sub-ledger listings."""
from __future__ import annotations

import numpy as np
import pandas as pd

BUCKETS = ["Not due", "1-30", "31-60", "61-90", "91-180", ">180"]
INV_BUCKETS = ["0-90", "91-180", "181-365", ">365"]
DEFAULT_ECL_RATES = {"Not due": 0.5, "1-30": 1.0, "31-60": 3.0, "61-90": 8.0, "91-180": 20.0, ">180": 50.0}
DEFAULT_INV_RATES = {"0-90": 0.0, "91-180": 5.0, "181-365": 20.0, ">365": 50.0}


def _bucket_dpd(d: int) -> str:
    return ("Not due" if d <= 0 else "1-30" if d <= 30 else "31-60" if d <= 60 else
            "61-90" if d <= 90 else "91-180" if d <= 180 else ">180")


def _bucket_inv(d: int) -> str:
    return "0-90" if d <= 90 else "91-180" if d <= 180 else "181-365" if d <= 365 else ">365"


def open_item_aging(df: pd.DataFrame, asof) -> dict:
    asof = pd.Timestamp(asof)
    d = df.copy()
    d["Days past due"] = (asof - d["Due Date"]).dt.days
    d["Bucket"] = d["Days past due"].map(_bucket_dpd)
    total = d["Amount"].sum()
    summ = d.groupby("Bucket")["Amount"].sum().reindex(BUCKETS).fillna(0.0).to_frame("Amount")
    summ["% of total"] = summ["Amount"] / total * 100 if total else 0.0
    party = d.pivot_table(index="Party", columns="Bucket", values="Amount", aggfunc="sum").reindex(columns=BUCKETS).fillna(0.0)
    party["Total"] = party.sum(axis=1)
    party["Overdue"] = party["Total"] - party["Not due"]
    party["% overdue"] = np.where(party["Total"] > 0, party["Overdue"] / party["Total"] * 100, 0.0)
    party["Max days past due"] = d.groupby("Party")["Days past due"].max().clip(lower=0)
    party = party.sort_values("Total", ascending=False)
    party["% of total"] = party["Total"] / total * 100 if total else 0.0
    party["Cumulative %"] = party["% of total"].cumsum()
    od = d[d["Days past due"] > 0]
    kpi = {
        "total": float(total), "overdue": float(od["Amount"].sum()),
        "overdue_pct": float(od["Amount"].sum() / total * 100) if total else 0.0,
        "over90": float(d.loc[d["Days past due"] > 90, "Amount"].sum()),
        "over90_pct": float(d.loc[d["Days past due"] > 90, "Amount"].sum() / total * 100) if total else 0.0,
        "wtd_days_overdue": float((od["Amount"] * od["Days past due"]).sum() / od["Amount"].sum()) if len(od) else 0.0,
        "top5_pct": float(party["Total"].head(5).sum() / total * 100) if total else 0.0,
        "top1_name": party.index[0] if len(party) else "", "top1_pct": float(party["% of total"].iloc[0]) if len(party) else 0.0,
        "parties": int(len(party)), "items": int(len(d)),
    }
    # due-date schedule (cash in / cash out planning)
    due = d.copy()
    due["Days to due"] = -due["Days past due"]
    sched = {
        "Already overdue": due.loc[due["Days to due"] <= 0, "Amount"].sum(),
        "Due in 1-7 days": due.loc[due["Days to due"].between(1, 7), "Amount"].sum(),
        "Due in 8-14 days": due.loc[due["Days to due"].between(8, 14), "Amount"].sum(),
        "Due in 15-30 days": due.loc[due["Days to due"].between(15, 30), "Amount"].sum(),
        "Due after 30 days": due.loc[due["Days to due"] > 30, "Amount"].sum(),
    }
    return {"items": d.sort_values("Days past due", ascending=False), "summary": summ, "by_party": party,
            "kpi": kpi, "schedule": pd.Series(sched, name="Amount").to_frame(), "asof": asof}


def indicative_provision(summary: pd.DataFrame, rates: dict) -> pd.DataFrame:
    out = summary[["Amount"]].copy()
    out["Rate %"] = [rates.get(b, 0.0) for b in out.index]
    out["Indicative provision"] = out["Amount"] * out["Rate %"] / 100
    return out


def inventory_aging(df: pd.DataFrame, asof) -> dict:
    asof = pd.Timestamp(asof)
    d = df.copy()
    d["Days since movement"] = (asof - d["Last Movement"]).dt.days.clip(lower=0)
    d["Bucket"] = d["Days since movement"].map(_bucket_inv)
    total = d["Value"].sum()
    summ = d.groupby("Bucket")["Value"].sum().reindex(INV_BUCKETS).fillna(0.0).to_frame("Amount")
    summ["% of total"] = summ["Amount"] / total * 100 if total else 0.0
    cat = d.pivot_table(index="Category", columns="Bucket", values="Value", aggfunc="sum").reindex(columns=INV_BUCKETS).fillna(0.0)
    cat["Total"] = cat.sum(axis=1)
    cat["% over 180 days"] = np.where(cat["Total"] > 0, (cat["181-365"] + cat[">365"] + 0) / cat["Total"] * 100, 0.0)
    slow = d[d["Days since movement"] > 180].sort_values("Value", ascending=False)
    over180 = float(d.loc[d["Days since movement"] > 180, "Value"].sum())
    kpi = {"total": float(total), "over180": over180, "over180_pct": over180 / total * 100 if total else 0.0,
           "over365": float(d.loc[d["Days since movement"] > 365, "Value"].sum()),
           "items": int(len(d)), "slow_items": int(len(slow))}
    return {"items": d, "summary": summ, "by_category": cat, "slow": slow, "kpi": kpi, "asof": asof}


def reconcile(subledger_total: float, tb_total: float, tol: float = 1.0) -> dict:
    diff = subledger_total - tb_total
    return {"subledger": subledger_total, "tb": tb_total, "difference": diff, "ok": abs(diff) <= tol}
