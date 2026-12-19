"""The audit tests. Plain, deterministic rules - NO AI here.
Each test returns {entry_id: reason}. run_all() combines them into a risk-ranked list.
"""
import math

import numpy as np
import pandas as pd
from scipy.stats import chisquare

APPROVAL_LIMIT = 500000
ROUND_STEP = 50000   # multiples of Rs 50,000 (and at least Rs 50,000) count as round sums
BACKDATE_DAYS = 30
DUPLICATE_WINDOW_DAYS = 5

# weight = how serious we treat each exception (documented in the report)
WEIGHTS = {
    "same_creator_approver": 5,
    "duplicate_payment": 4,
    "just_below_limit": 4,
    "back_dated": 3,
    "round_sum": 2,
    "weekend_posting": 1,
}

CRITERIA = {
    "same_creator_approver": "Segregation of duties: the person who creates an entry must not approve it.",
    "duplicate_payment": "The same vendor should not be paid the same amount twice within a short period.",
    "just_below_limit": f"Amounts should not be structured just below the approval limit of Rs {APPROVAL_LIMIT:,}.",
    "back_dated": f"Entries should be posted within {BACKDATE_DAYS} days of the document date.",
    "round_sum": "Genuine vendor invoices are rarely exact round amounts; round sums need supporting evidence.",
    "weekend_posting": "Postings should be made on working days unless specifically authorised.",
}


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["posting_date"] = pd.to_datetime(df["posting_date"])
    df["doc_date"] = pd.to_datetime(df["doc_date"])
    df["amount"] = pd.to_numeric(df["amount"])
    return df


def test_same_creator_approver(df):
    m = df["created_by"].str.lower() == df["approved_by"].str.lower()
    return {e: "Created and approved by the same user" for e in df.loc[m, "entry_id"]}


def test_duplicate_payment(df):
    out = {}
    d = df.sort_values("posting_date")
    for (_, _), g in d.groupby(["vendor_id", "amount"]):
        if len(g) < 2:
            continue
        prev = None
        for _, r in g.iterrows():
            if prev is not None and (r.posting_date - prev.posting_date).days <= DUPLICATE_WINDOW_DAYS:
                # flag the LATER entry, refer to the earlier one
                out[r.entry_id] = f"Same vendor and amount as {prev.entry_id} within {DUPLICATE_WINDOW_DAYS} days"
            prev = r
    return out


def test_just_below_limit(df):
    m = (df["amount"] >= APPROVAL_LIMIT * 0.95) & (df["amount"] < APPROVAL_LIMIT)
    return {e: f"Amount is within 5% below the approval limit of Rs {APPROVAL_LIMIT:,}"
            for e in df.loc[m, "entry_id"]}


def test_back_dated(df):
    gap = (df["posting_date"] - df["doc_date"]).dt.days
    m = gap > BACKDATE_DAYS
    return {e: f"Posted {g} days after the document date" for e, g in zip(df.loc[m, "entry_id"], gap[m])}


def test_round_sum(df):
    m = (df["amount"] >= ROUND_STEP) & (df["amount"] % ROUND_STEP == 0)
    return {e: "Exact round-sum amount" for e in df.loc[m, "entry_id"]}


def test_weekend(df):
    m = df["posting_date"].dt.dayofweek >= 5
    return {e: "Posted on a weekend" for e in df.loc[m, "entry_id"]}


TESTS = {
    "same_creator_approver": test_same_creator_approver,
    "duplicate_payment": test_duplicate_payment,
    "just_below_limit": test_just_below_limit,
    "back_dated": test_back_dated,
    "round_sum": test_round_sum,
    "weekend_posting": test_weekend,
}


def benford_by_vendor(df, min_entries=100):
    """Population-level check (not per entry): does the vendor's first-digit pattern look natural?
    Returns vendors ranked by chi-square p-value (small p = unusual). Advisory only."""
    exp = np.array([math.log10(1 + 1 / d) for d in range(1, 10)])
    res = []
    for (vid, vname), g in df.groupby(["vendor_id", "vendor_name"]):
        a = g["amount"][g["amount"] >= 1]
        if len(a) < min_entries:
            continue
        first = a.astype(str).str.replace(".", "", regex=False).str.lstrip("0").str[0].astype(int)
        obs = np.array([(first == d).sum() for d in range(1, 10)])
        p = chisquare(obs, exp * obs.sum()).pvalue
        res.append({"vendor_id": vid, "vendor_name": vname, "entries": int(len(a)), "p_value": round(float(p), 4)})
    return sorted(res, key=lambda r: r["p_value"])


def run_all(df: pd.DataFrame, top_n=None):
    df = prepare(df)
    flags = {}  # entry_id -> list of (test, reason)
    for name, fn in TESTS.items():
        for eid, reason in fn(df).items():
            flags.setdefault(eid, []).append((name, reason))
    lookup = df.set_index("entry_id")
    flagged = []
    for eid, items in flags.items():
        r = lookup.loc[eid]
        flagged.append({
            "entry_id": eid,
            "posting_date": r.posting_date.strftime("%Y-%m-%d"),
            "doc_date": r.doc_date.strftime("%Y-%m-%d"),
            "vendor_id": r.vendor_id,
            "vendor_name": r.vendor_name,
            "account": f"{r.account_code} {r.account_name}",
            "amount": float(r.amount),
            "created_by": r.created_by,
            "approved_by": r.approved_by,
            "tests_failed": [t for t, _ in items],
            "reasons": [x for _, x in items],
            "criteria": [CRITERIA[t] for t, _ in items],
            "risk_score": sum(WEIGHTS[t] for t, _ in items),
        })
    flagged.sort(key=lambda x: (-x["risk_score"], -x["amount"]))
    if top_n:
        flagged = flagged[:top_n]
    return {
        "total_entries": int(len(df)),
        "total_flagged": len(flags),
        "flagged": flagged,
        "benford_vendors": benford_by_vendor(df)[:5],
    }
