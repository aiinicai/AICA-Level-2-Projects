"""Generate realistic sample inputs (deterministic). Run:  python scripts/make_sample_data.py

FY 2026-27 (Apr-26 .. Mar-27). Budget: 12 months. Actuals: Apr-26 .. Nov-26 (8 months). LY: Apr-25 .. Mar-26.
Deliberate cases (see README):
  * zero-budget line ................ IT / 6504 IT Consultancy (budget 0, actuals every month)
  * GL only in actuals, not budget .. IT / 6599 Cyber Insurance (from Jun-26)
  * sustained 3-month overspend ..... Plant-A / 5002 Freight & Logistics (Sep, Oct, Nov)
  * line with no LY history ......... Sales & Marketing / 4101 Service Revenue
  * strongly seasonal lines ......... Plant-A / 4002 Export Sales; Sales & Marketing / 6202 Advertising
  * messy actuals export ............ different headers/category words, text amounts, a split duplicate row, one stray row to reject
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data"
ENTITY = "Parent Co"
FY_START = pd.Timestamp("2026-04-01")
N_ACTUAL = 8

FLAT = [1.0] * 12
EXPORT = [0.5, 0.5, 0.6, 0.7, 0.8, 1.0, 1.4, 1.8, 1.8, 1.5, 1.0, 0.6]
FESTIVE = [0.6, 0.6, 0.7, 0.7, 0.8, 1.0, 1.9, 2.0, 1.0, 0.7, 0.6, 0.6]
MILD = [0.9, 0.9, 0.95, 0.95, 1.0, 1.0, 1.1, 1.15, 1.1, 1.0, 0.95, 1.0]
POWER = [1.1, 1.15, 1.1, 1.0, 0.95, 0.95, 0.9, 0.9, 0.95, 1.0, 1.0, 1.05]

# (cost_centre, gl_code, gl_name, group, monthly base, season, noise sd)
LINES = [
    ("Plant-A", "4001", "Domestic Sales", "Revenue", 28_000_000, MILD, 0.03),
    ("Plant-A", "4002", "Export Sales", "Revenue", 9_000_000, EXPORT, 0.05),
    ("Plant-A", "5001", "Raw Materials", "COGS", 12_500_000, MILD, 0.03),
    ("Plant-A", "5002", "Freight & Logistics", "COGS", 1_800_000, FLAT, 0.02),
    ("Plant-A", "5003", "Packing Material", "COGS", 900_000, MILD, 0.03),
    ("Plant-A", "5004", "Power & Fuel", "COGS", 1_600_000, POWER, 0.03),
    ("Plant-A", "6001", "Salaries & Wages", "OpEx", 3_200_000, FLAT, 0.01),
    ("Plant-A", "6002", "Repairs & Maintenance", "OpEx", 450_000, FLAT, 0.10),
    ("Plant-B", "4001", "Domestic Sales", "Revenue", 22_000_000, MILD, 0.03),
    ("Plant-B", "5001", "Raw Materials", "COGS", 9_800_000, MILD, 0.03),
    ("Plant-B", "5002", "Freight & Logistics", "COGS", 1_300_000, FLAT, 0.03),
    ("Plant-B", "5004", "Power & Fuel", "COGS", 1_300_000, POWER, 0.03),
    ("Plant-B", "5005", "Job Work Charges", "COGS", 700_000, FLAT, 0.06),
    ("Plant-B", "6001", "Salaries & Wages", "OpEx", 2_500_000, FLAT, 0.01),
    ("Plant-B", "6002", "Repairs & Maintenance", "OpEx", 380_000, FLAT, 0.10),
    ("Plant-B", "6101", "Insurance", "OpEx", 150_000, FLAT, 0.0),
    ("Sales & Marketing", "4101", "Service Revenue", "Revenue", 3_000_000, FLAT, 0.04),
    ("Sales & Marketing", "6001", "Salaries & Wages", "OpEx", 2_200_000, FLAT, 0.01),
    ("Sales & Marketing", "6201", "Sales Commission", "OpEx", 1_100_000, MILD, 0.03),
    ("Sales & Marketing", "6202", "Advertising & Promotion", "OpEx", 900_000, FESTIVE, 0.06),
    ("Sales & Marketing", "6203", "Travel & Conveyance", "OpEx", 500_000, FLAT, 0.08),
    ("Sales & Marketing", "6204", "Marketing Events", "OpEx", 600_000, FLAT, 0.12),
    ("Finance & Admin", "6001", "Salaries & Wages", "OpEx", 1_800_000, FLAT, 0.01),
    ("Finance & Admin", "6301", "Office Rent", "OpEx", 700_000, FLAT, 0.0),
    ("Finance & Admin", "6302", "Audit & Legal Fees", "OpEx", 250_000, FLAT, 0.15),
    ("Finance & Admin", "6303", "Office Expenses", "OpEx", 180_000, FLAT, 0.07),
    ("Finance & Admin", "6304", "Bank Charges", "OpEx", 90_000, FLAT, 0.05),
    ("Finance & Admin", "6305", "Depreciation", "OpEx", 1_200_000, FLAT, 0.0),
    ("Finance & Admin", "6306", "Insurance", "OpEx", 140_000, FLAT, 0.0),
    ("Finance & Admin", "7001", "Interest Expense", "Other", 650_000, FLAT, 0.02),
    ("Finance & Admin", "7002", "Forex Loss", "Other", 100_000, FLAT, 0.40),
    ("HR", "6001", "Salaries & Wages", "OpEx", 1_100_000, FLAT, 0.01),
    ("HR", "6401", "Recruitment Costs", "OpEx", 300_000, FLAT, 0.25),
    ("HR", "6402", "Training & Development", "OpEx", 200_000, FLAT, 0.15),
    ("HR", "6403", "Staff Welfare", "OpEx", 220_000, FLAT, 0.05),
    ("IT", "6001", "Salaries & Wages", "OpEx", 1_500_000, FLAT, 0.01),
    ("IT", "6501", "Software Licences", "OpEx", 600_000, FLAT, 0.02),
    ("IT", "6502", "AMC & Support", "OpEx", 280_000, FLAT, 0.03),
    ("IT", "6503", "Cloud Hosting", "OpEx", 350_000, FLAT, 0.04),
    ("IT", "6504", "IT Consultancy", "OpEx", 0, FLAT, 0.0),           # zero-budget line
]
NO_LY = {("Sales & Marketing", "4101"), ("IT", "6504")}
HEADCOUNT_START = {"Plant-A": 120, "Plant-B": 95, "Sales & Marketing": 40, "Finance & Admin": 18, "HR": 8, "IT": 22}
CATEGORY_WORDS = {"Revenue": "Sales", "COGS": "Direct Cost", "OpEx": "Overheads", "Other": "Other"}


def _round(x: float) -> float:
    return float(round(x / 100.0) * 100.0)


def build() -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(2026)
    cy = list(pd.date_range(FY_START, periods=12, freq="MS"))
    ly = list(pd.date_range(FY_START - pd.DateOffset(years=1), periods=12, freq="MS"))
    bud, act, lyr = [], [], []
    for cc, gl, name, grp, base, season, sd in LINES:
        s = np.array(season) / np.mean(season)
        for i in range(12):
            b = _round(base * s[i])
            row = dict(period=cy[i], entity=ENTITY, cost_centre=cc, gl_code=gl, gl_name=name, account_group=grp)
            bud.append({**row, "amount": b})
            if (cc, gl) not in NO_LY:
                lyr.append({**{**row, "period": ly[i]}, "amount": _round(base / 1.09 * s[i] * (1 + rng.normal(0, 0.02)))})
            if i < N_ACTUAL:
                drift = 0.025 if grp == "Revenue" else 0.0
                if (cc, gl) == ("Plant-A", "5002"):
                    drift = {5: 0.12, 6: 0.18, 7: 0.24}.get(i, 0.0)       # Sep, Oct, Nov
                if (cc, gl) == ("Plant-B", "5001"):
                    drift = 0.03
                if (cc, gl) == ("IT", "6503"):
                    drift = 0.02 * i                                       # creeping cloud cost
                a = b * (1 + drift + rng.normal(0, sd))
                if (cc, gl) == ("IT", "6504"):
                    a = 120_000 * (1 + rng.normal(0, 0.1))
                act.append({**row, "amount": _round(a)})
        # end months
    # GL only in actuals (no budget): Cyber Insurance, IT, from Jun-26
    for i in range(2, N_ACTUAL):
        act.append(dict(period=cy[i], entity=ENTITY, cost_centre="IT", gl_code="6599", gl_name="Cyber Insurance", account_group="OpEx", amount=_round(85_000 * (1 + rng.normal(0, 0.02)))))
    budget, actual, ly_df = pd.DataFrame(bud), pd.DataFrame(act), pd.DataFrame(lyr)

    # Messy actuals export: different headers, category words, text month, Indian-style text amounts
    messy = actual.copy()
    messy["period"] = messy["period"].dt.strftime("%b-%y")
    messy["account_group"] = messy["account_group"].map(CATEGORY_WORDS)
    messy["amount"] = messy["amount"].map(lambda v: f"{v:,.0f}")
    messy = messy.rename(columns={"period": "Month", "entity": "Company", "cost_centre": "Cost Center", "gl_code": "GL Account",
                                  "gl_name": "GL Description", "account_group": "Category", "amount": "Amt"})
    rent = (messy["Cost Center"] == "Finance & Admin") & (messy["GL Account"] == "6301") & (messy["Month"] == "Nov-26")
    split = messy[rent].copy()                                     # split Nov rent into two rows -> aggregated + warned
    messy.loc[rent, "Amt"] = "350,000"
    split["Amt"] = "350,000"
    stray = pd.DataFrame([{"Month": "Nov-26", "Company": ENTITY, "Cost Center": "", "GL Account": "9999", "GL Description": "Unallocated", "Category": "Overheads", "Amt": "5,000"}])
    messy = pd.concat([messy, split, stray], ignore_index=True)

    heads, units = [], []
    rng2 = np.random.default_rng(7)
    for cc, h0 in HEADCOUNT_START.items():
        h = h0
        for i in range(N_ACTUAL):
            add = int(rng2.integers(0, 3)) if cc in ("Plant-A", "Plant-B", "IT", "Sales & Marketing") else int(rng2.integers(0, 2))
            att = int(rng2.integers(0, 2))
            heads.append(dict(cost_centre=cc, period=cy[i], opening=h, additions=add, attrition=att))
            h = h + add - att
    base_units = 52_000
    for i, p in enumerate(ly):
        units.append(dict(period=p, units=int(base_units / 1.07 * np.array(MILD)[i] * (1 + rng2.normal(0, 0.02)))))
    for i in range(N_ACTUAL):
        units.append(dict(period=cy[i], units=int(base_units * np.array(MILD)[i] * (1 + rng2.normal(0, 0.02)))))
    return {"sample_budget": budget, "sample_actuals": messy, "sample_ly_actuals": ly_df,
            "sample_headcount": pd.DataFrame(heads), "sample_volume": pd.DataFrame(units)}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, df in build().items():
        d = df.copy()
        for c in d.columns:
            if pd.api.types.is_datetime64_any_dtype(d[c]):
                d[c] = d[c].dt.strftime("%Y-%m")
        d.to_excel(OUT / f"{name}.xlsx", index=False)
        print(f"wrote {OUT / (name + '.xlsx')}  ({len(d)} rows)")


if __name__ == "__main__":
    main()
