"""Generates a realistic sample data set (FY 2024-25) in the standard input
format, with planted exceptions so every criterion has something to find.

    python tools/generate_sample_data.py [output_dir]
"""

import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

random.seed(42)

ACCOUNTS = [
    ("1001", "Cash in Hand", "A"), ("1002", "HDFC Bank Current A/c", "A"), ("1003", "SBI Bank Current A/c", "A"),
    ("1101", "Trade Receivables", "A"), ("1201", "Inventory - Raw Material", "A"), ("1202", "Inventory - Finished Goods", "A"),
    ("1301", "GST Input Credit", "A"), ("1401", "Prepaid Expenses", "A"), ("1501", "Plant & Machinery", "A"),
    ("1502", "Accumulated Depreciation", "L"), ("2001", "Trade Payables", "L"), ("2101", "GST Output Liability", "L"),
    ("2102", "TDS Payable", "L"), ("2201", "Salary Payable", "L"), ("2301", "Provision for Expenses", "L"),
    ("2401", "Term Loan - HDFC", "L"), ("3001", "Share Capital", "L"), ("3101", "Retained Earnings", "L"),
    ("4001", "Sales - Domestic", "I"), ("4002", "Sales - Export", "I"), ("4101", "Other Income", "I"),
    ("5001", "Purchases - Raw Material", "E"), ("5101", "Salaries & Wages", "E"), ("5201", "Rent", "E"),
    ("5202", "Power & Fuel", "E"), ("5203", "Repairs & Maintenance", "E"), ("5204", "Professional Fees", "E"),
    ("5205", "Travelling Expenses", "E"), ("5301", "Depreciation", "E"), ("5401", "Interest on Term Loan", "E"),
    ("5501", "Miscellaneous Expenses", "E"),
]
NAME = {a: n for a, n, _ in ACCOUNTS}
USERS_SYS = ["sys_batch"]
USERS = ["accts_priya", "accts_rahul", "accts_neha", "fin_mgr_iyer"]
START, END = datetime(2024, 4, 1), datetime(2025, 3, 31)

# (source, prefix, debit acct choices, credit acct choices, amount range, narration)
TEMPLATES = [
    ("Sales", "SAL", ["1101"], ["4001", "4002"], (5000, 450000), "Sales invoice {n} raised"),
    ("Purchase", "PUR", ["5001"], ["2001"], (8000, 600000), "Purchase bill {n} booked"),
    ("Bank Receipt", "BRV", ["1002", "1003"], ["1101"], (5000, 500000), "Receipt from customer ref {n}"),
    ("Bank Payment", "BPV", ["2001"], ["1002", "1003"], (5000, 500000), "Payment to vendor ref {n}"),
    ("Bank Payment", "BPV", ["5201", "5202", "5203", "5204", "5205"], ["1002"], (2000, 150000), "Expense paid ref {n}"),
    ("Journal", "JV", ["5101"], ["2201"], (300000, 900000), "Salary provision for the month"),
    ("Journal", "JV", ["5301"], ["1502"], (50000, 120000), "Depreciation for the month"),
    ("Journal", "JV", ["5204", "5202"], ["2301"], (10000, 200000), "Expense accrual {n}"),
    ("Cash", "CPV", ["5205", "5501"], ["1001"], (200, 20000), "Petty cash expense {n}"),
]


def rand_time(after_hours=False):
    if after_hours:
        h = random.choice([0, 1, 2, 22, 23])
    else:
        h = random.randint(9, 18)
    return f"{h:02d}:{random.randint(0, 59):02d}"


def rand_workday():
    while True:
        d = START + timedelta(days=random.randint(0, (END - START).days))
        if d.weekday() < 5:
            return d


def amt(lo, hi):
    return round(random.uniform(lo, hi), 2)


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    lines, seq = [], {}

    def jno(prefix):
        seq[prefix] = seq.get(prefix, 0) + 1
        return f"{prefix}/24-25/{seq[prefix]:05d}"

    def post(src, prefix, date, legs, narr, user, t=None, no=None):
        no = no or jno(prefix)
        t = t or rand_time()
        for acc, dr, cr in legs:
            lines.append({"Journal_No": no, "Posting_Date": date.strftime("%d-%m-%Y"), "Entry_Time": t,
                          "Account_Code": acc, "Account_Name": NAME.get(acc, "Suspense Account"),
                          "Debit": dr, "Credit": cr, "Narration": narr, "Source": src, "User": user})
        return no

    # Routine population
    for _ in range(4200):
        src, pre, drs, crs, rng, narr = random.choice(TEMPLATES)
        d = rand_workday()
        a = amt(*rng)
        dr, cr = random.choice(drs), random.choice(crs)
        user = "sys_batch" if src in ("Sales", "Purchase") else random.choice(USERS)
        n = random.randint(1000, 9999)
        if src in ("Sales", "Purchase") and random.random() < 0.7:
            gst = round(a * 0.18, 2)
            if src == "Sales":
                legs = [(dr, round(a + gst, 2), 0), (cr, 0, a), ("2101", 0, gst)]
            else:
                legs = [(dr, a, 0), ("1301", gst, 0), (crs[0], 0, round(a + gst, 2))]
        else:
            legs = [(dr, a, 0), (cr, 0, a)]
        post(src, pre, d, legs, narr.format(n=n), user)

    # ---- Planted exceptions ----
    for _ in range(25):   # after hours
        a = amt(20000, 300000)
        post("Journal", "JV", rand_workday(), [("5204", a, 0), ("2301", 0, a)],
             "Professional fee accrual", random.choice(USERS), t=rand_time(True))
    for _ in range(30):   # weekends
        d = rand_workday() + timedelta(days=(5 - rand_workday().weekday()) % 7)
        while d.weekday() < 5:
            d += timedelta(days=1)
        if d > END:
            d -= timedelta(days=7)
        a = amt(10000, 250000)
        post("Journal", "JV", d, [("5203", a, 0), ("2301", 0, a)], "Repairs accrual", "accts_rahul")
    for _ in range(40):   # round amounts
        a = random.choice([50000, 100000, 200000, 250000, 500000, 1000000])
        post("Journal", "JV", rand_workday(), [("5501", a, 0), ("2301", 0, a)],
             "Provision as discussed", "fin_mgr_iyer")
    for _ in range(15):   # amounts ending 999
        a = random.choice([49999, 99999, 199999, 9999, 149999]) + 0.0
        post("Bank Payment", "BPV", rand_workday(), [("5204", a, 0), ("1002", 0, a)],
             "Consultancy fee paid", "accts_neha")
    for _ in range(8):    # very large
        a = amt(5_000_000, 12_000_000)
        post("Journal", "JV", rand_workday(), [("1501", a, 0), ("2401", 0, a)],
             "Capitalisation of machinery", "fin_mgr_iyer")
    for d in (datetime(2024, 8, 15), datetime(2024, 10, 2), datetime(2025, 1, 26), datetime(2025, 3, 31),
              datetime(2025, 3, 31), datetime(2025, 3, 31)):   # holidays / year-end
        a = amt(100000, 900000)
        post("Journal", "JV", d, [("1101", a, 0), ("4001", 0, a)], "Year end sales adjustment", "fin_mgr_iyer",
             t=rand_time(True))
    for kw in ("Reversal of earlier entry", "Correction of error", "Write off of old balance",
               "Adjusted per CFO instruction", "Transfer to suspense", ""):   # comments
        a = amt(5000, 80000)
        post("Journal", "JV", rand_workday(), [("5501", a, 0), ("1101", 0, a)], kw, "accts_priya")
    # duplicates: same account/amount/date in a second journal
    for _ in range(6):
        d, a = rand_workday(), amt(20000, 400000)
        for _k in range(2):
            post("Purchase", "PUR", d, [("5001", a, 0), ("2001", 0, a)], "Purchase bill INV-7781", "accts_neha")
    # rare account combination
    a = amt(150000, 300000)
    post("Journal", "JV", rand_workday(), [("3101", a, 0), ("4101", 0, a)], "Transfer from reserves", "accts_rahul")
    a = amt(50000, 90000)
    post("Journal", "JV", rand_workday(), [("1001", a, 0), ("4002", 0, a)], "Cash sale export", "temp_user01")

    gl = pd.DataFrame(lines)

    # Out of balance journals (credit side short) -> also creates recon differences
    oob = []
    for _ in range(3):
        a = amt(10000, 60000)
        oob.append(post("Journal", "JV", rand_workday(), [("5202", a + 1500, 0), ("2301", 0, a)],
                        "Power cost accrual", "accts_priya"))
    # Account not in TB (suspense) - balanced journal
    a = 35000.0
    post("Journal", "JV", rand_workday(), [("9999", a, 0), ("1002", 0, a)], "Misc transfer", "accts_rahul")
    # Out of period entries (April 2025)
    oop = []
    for _ in range(2):
        a = amt(50000, 150000)
        oop.append(post("Sales", "SAL", datetime(2025, 4, random.randint(1, 5)),
                        [("1101", a, 0), ("4001", 0, a)], "Sales invoice next year", "sys_batch"))
    gl = pd.DataFrame(lines)

    # Missing journal numbers - delete a few vouchers from sequences
    drop = ["JV/24-25/00120", "JV/24-25/00121", "JV/24-25/00122", "BPV/24-25/00450", "SAL/24-25/00077"]
    gl = gl[~gl["Journal_No"].isin(drop)]

    # ---- Trial balances ----
    opening = {"1001": 85000, "1002": 4250000, "1003": 1800000, "1101": 6200000, "1201": 3100000,
               "1202": 2400000, "1301": 450000, "1401": 120000, "1501": 18500000, "1502": -4200000,
               "2001": -5100000, "2101": -380000, "2102": -95000, "2201": -650000, "2301": -420000,
               "2401": -9000000, "3001": -10000000}
    opening["3101"] = -sum(opening.values())     # balancing figure
    tb = pd.DataFrame([(a, n) for a, n, _ in ACCOUNTS], columns=["Account_Code", "Account_Name"])
    tb["Open"] = tb["Account_Code"].map(opening).fillna(0.0)

    # Closing TB as the ERP would show it: only balanced, in-period entries
    valid = gl[~gl["Journal_No"].isin(oob + oop) & (gl["Account_Code"] != "9999")]
    mv = (valid["Debit"] - valid["Credit"]).groupby(valid["Account_Code"]).sum()
    tb["Close"] = tb["Open"] + tb["Account_Code"].map(mv).fillna(0.0)
    # The balanced suspense journal hit bank but suspense is not in TB -> show bank without it
    # Manual TB error: Rent overstated in closing TB, compensated in Misc Exp so TB still balances
    tb.loc[tb["Account_Code"] == "5201", "Close"] += 25000
    tb.loc[tb["Account_Code"] == "5501", "Close"] -= 25000

    def split(col):
        return pd.DataFrame({"Account_Code": tb["Account_Code"], "Account_Name": tb["Account_Name"],
                             "Debit": tb[col].clip(lower=0).round(2), "Credit": (-tb[col]).clip(lower=0).round(2)})

    split("Open").to_csv(out / "TB_Opening.csv", index=False)
    split("Close").to_csv(out / "TB_Closing.csv", index=False)
    gl = gl.sample(frac=1, random_state=1)   # ERP dumps are rarely sorted
    gl.to_csv(out / "GL_Dump.csv", index=False)
    print(f"Written to {out}: GL lines {len(gl):,}, journals {gl['Journal_No'].nunique():,}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "sample_data")
