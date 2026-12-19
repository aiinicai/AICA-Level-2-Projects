"""Step 1: create a DUMMY journal-entry file with known errors planted in it.

Run:  python generate_data.py
Creates: data/journal_entries.csv   (what the tool will audit)
         data/answer_key.csv        (which entries we planted errors in - used only to score the tool)
All names and amounts are made up. No real company data.
"""
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

random.seed(42)
np.random.seed(42)

APPROVAL_LIMIT = 500000  # entries at/above this need senior approval
OUT = Path("data")
OUT.mkdir(exist_ok=True)

vendors = [(f"V{i:03d}", n) for i, n in enumerate([
    "Shree Ganesh Traders", "Kaveri Logistics", "Om Sai Packaging", "Bharat Stationers",
    "Sunrise Engineering", "Maruti Transport Co", "Anand Chemicals", "Patel Hardware",
    "Lakshmi Textiles", "Delta Office Supplies", "Rudra Industrial Services", "Navkar Electricals",
    "Metro Power Utilities", "Zenith IT Solutions", "Gupta Printing Press", "Krishna Foods",
    "Vijay Safety Equipments", "Orion Consultants", "Raj Cleaning Services", "Tara Steel Works"], 1)]
accounts = [("5010", "Raw Material Purchase"), ("5020", "Freight Inward"), ("6010", "Repairs & Maintenance"),
            ("6020", "Office Expenses"), ("6030", "Professional Fees"), ("6040", "Electricity"),
            ("6050", "Printing & Stationery")]
users = ["amit", "bhavna", "chetan", "deepa", "esha"]
approvers = ["mgr_rao", "mgr_iyer", "mgr_shah"]

rows = []
start = date(2025, 4, 1)
for i in range(1, 5001):
    d = start + timedelta(days=random.randint(0, 364))
    while d.weekday() >= 5:                      # normal entries are on working days
        d += timedelta(days=1)
    v = random.choice(vendors)
    a = random.choice(accounts)
    # log-normal gives a natural (Benford-like) spread of amounts
    amt = round(float(np.random.lognormal(mean=9.2, sigma=1.3)), 2)
    if amt < 500:          # spread the extremes instead of piling them on one value
        amt = round(random.uniform(500, 5000), 2)
    elif amt > 450000:
        amt = round(random.uniform(300000, 450000), 2)
    # make sure normal amounts are not accidentally round
    if amt % 1000 == 0:
        amt += 37.5
    cb = random.choice(users)
    ab = random.choice([x for x in approvers])
    rows.append(dict(entry_id=f"JE{i:05d}", posting_date=d, doc_date=d - timedelta(days=random.randint(0, 5)),
                     account_code=a[0], account_name=a[1], vendor_id=v[0], vendor_name=v[1], amount=amt,
                     narration=f"{a[1]} - {v[1]}", created_by=cb, approved_by=ab, entry_type="Payment"))

df = pd.DataFrame(rows)
planted = []  # (entry_id, anomaly_type)


def pick(n, exclude=()):
    idx = [i for i in df.index if df.at[i, "entry_id"] not in exclude]
    return random.sample(idx, n)


used = set()

# 1. Duplicate payments: copy an entry, same vendor+amount, 1-3 days later
dup_rows = []
for i in pick(15, used):
    r = df.loc[i].copy()
    used.add(r.entry_id)
    new = r.copy()
    new["entry_id"] = f"JD{len(dup_rows)+1:05d}"
    new["posting_date"] = r.posting_date + timedelta(days=random.randint(1, 3))
    while new["posting_date"].weekday() >= 5:
        new["posting_date"] += timedelta(days=1)
    new["doc_date"] = new["posting_date"]
    dup_rows.append(new)
    used.add(new["entry_id"])   # so later planted errors cannot overwrite this duplicate
    planted.append((new["entry_id"], "duplicate_payment"))
df = pd.concat([df, pd.DataFrame(dup_rows)], ignore_index=True)

# 2. Round-sum entries
for i in pick(20, used):
    df.at[i, "amount"] = random.choice([100000, 200000, 250000, 300000, 400000, 150000])
    used.add(df.at[i, "entry_id"]); planted.append((df.at[i, "entry_id"], "round_sum"))

# 3. Just below approval limit
for i in pick(15, used):
    df.at[i, "amount"] = round(random.uniform(0.95, 0.999) * APPROVAL_LIMIT, 2)
    used.add(df.at[i, "entry_id"]); planted.append((df.at[i, "entry_id"], "just_below_limit"))

# 4. Weekend postings
for i in pick(10, used):
    d = df.at[i, "posting_date"]
    df.at[i, "posting_date"] = d + timedelta(days=(5 - d.weekday()) % 7 or 7)  # next Saturday
    df.at[i, "doc_date"] = df.at[i, "posting_date"]
    used.add(df.at[i, "entry_id"]); planted.append((df.at[i, "entry_id"], "weekend_posting"))

# 5. Same person created and approved (segregation of duties)
for i in pick(10, used):
    df.at[i, "approved_by"] = df.at[i, "created_by"]
    used.add(df.at[i, "entry_id"]); planted.append((df.at[i, "entry_id"], "same_creator_approver"))

# 6. Back-dated entries (posted long after the document date)
for i in pick(10, used):
    df.at[i, "doc_date"] = df.at[i, "posting_date"] - timedelta(days=random.randint(45, 120))
    used.add(df.at[i, "entry_id"]); planted.append((df.at[i, "entry_id"], "back_dated"))

df = df.sort_values("posting_date").reset_index(drop=True)
df.to_csv(OUT / "journal_entries.csv", index=False)
pd.DataFrame(planted, columns=["entry_id", "anomaly_type"]).to_csv(OUT / "answer_key.csv", index=False)
print(f"Created {len(df)} entries, {len(planted)} planted errors -> data/")
