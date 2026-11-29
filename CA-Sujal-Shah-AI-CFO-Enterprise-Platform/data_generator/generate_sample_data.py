"""
Dummy-company generator for the AI CFO Enterprise Platform.

Company (fictional): "Gulf Equipment Trading LLC" - Oman. Four business units + corporate:
    HES  Heavy Equipment Sales        SPA  Spare Parts & Aftermarket
    REN  Equipment Rental             SVC  Service & Maintenance        COR  Corporate & Shared

A month-by-month simulation posts balanced double-entry journals (integer baisa), tagged by business unit,
and writes (to sample_data/):
    Sample_TrialBalance.xlsx     monthly TBs Dec-2024 .. Oct-2026, with a Business Unit column
    Sample_Budget.xlsx           P&L budget Jan-2025 .. Dec-2026 by account and business unit
    Sample_Subledgers.xlsx       AR / AP open items, inventory listing, customer & vendor masters (as at latest TB)
    Sample_Payment_History.xlsx  ~1,000 settled customer invoices (days-to-pay behaviour) for predictive models

Built-in stories (so the platform has real findings to discover):
  * HES: discounting erodes margin; collections slowing (DSO 80 -> 95); stock building up
  * SPA: strong growth, but slow-moving stock and ageing inventory
  * REN: fleet expansion, higher utilisation, best margin; heavy depreciation
  * SVC: stable; professional-fee spike in Q2-2026 (audit/ERP) at corporate
  * A few customers pay later and later; two customers exceed their credit limits; borrowing creeping up
Run:  python data_generator/generate_sample_data.py
"""
from __future__ import annotations

import calendar
import datetime as dt
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 2026
rng = np.random.default_rng(SEED)
OUT = Path(__file__).resolve().parents[1] / "sample_data"
OUT.mkdir(exist_ok=True)
COMPANY = "Gulf Equipment Trading LLC (Sample Data)"

BUS = {"HES": "Heavy Equipment Sales", "SPA": "Spare Parts & Aftermarket", "REN": "Equipment Rental",
       "SVC": "Service & Maintenance", "COR": "Corporate & Shared"}
OPS_BUS = ["HES", "SPA", "REN", "SVC"]

COA = {
    1001: ("Petty Cash", "D"), 1010: ("Bank - Operating Account", "D"), 1020: ("Bank - Collection Account", "D"),
    1100: ("Trade Receivables", "D"), 1110: ("Allowance for Expected Credit Loss", "C"),
    1120: ("Other Receivables & Deposits", "D"), 1130: ("Prepayments", "D"),
    1200: ("Inventory - Equipment", "D"), 1210: ("Inventory - Spare Parts", "D"),
    1220: ("Provision for Slow-moving Inventory", "C"),
    1500: ("Land & Buildings - Cost", "D"), 1510: ("Plant & Machinery - Cost", "D"),
    1520: ("Motor Vehicles - Cost", "D"), 1530: ("Furniture & IT Equipment - Cost", "D"),
    1540: ("Rental Fleet - Cost", "D"),
    1590: ("Accumulated Depreciation", "C"), 1591: ("Accumulated Depreciation - Rental Fleet", "C"),
    2001: ("Trade Payables", "C"), 2010: ("Accrued Expenses", "C"), 2020: ("Other Payables", "C"),
    2040: ("Income Tax Payable", "C"), 2100: ("Short-term Bank Borrowings (Working Capital)", "C"),
    2110: ("Term Loan - Current Portion", "C"), 2200: ("Term Loan - Non-current", "C"),
    2300: ("Employee End-of-Service Benefits Provision", "C"),
    3001: ("Share Capital", "C"), 3010: ("Legal Reserve", "C"), 3100: ("Retained Earnings", "C"),
    4001: ("Sales - Equipment", "C"), 4002: ("Sales - Spare Parts", "C"), 4003: ("Service & Maintenance Income", "C"),
    4004: ("Equipment Rental Income", "C"),
    5001: ("Cost of Sales - Equipment", "D"), 5002: ("Cost of Sales - Spare Parts", "D"),
    5003: ("Direct Service Costs", "D"), 5004: ("Rental Fleet Operating Costs", "D"),
    5010: ("Freight & Clearing Charges", "D"), 5020: ("Inventory Provision Charge", "D"),
    6001: ("Salaries & Wages", "D"), 6002: ("Staff Benefits & EOSB Charge", "D"), 6010: ("Rent", "D"),
    6020: ("Utilities", "D"), 6030: ("Marketing & Promotion", "D"), 6040: ("Travel & Entertainment", "D"),
    6050: ("Professional & Legal Fees", "D"), 6060: ("Insurance", "D"), 6070: ("Repairs & Maintenance", "D"),
    6080: ("IT & Communication", "D"), 6090: ("Expected Credit Loss Charge", "D"),
    6100: ("Depreciation Expense", "D"), 6110: ("Depreciation Expense - Rental Fleet", "D"),
    6200: ("General & Other Administrative", "D"),
    7001: ("Other Income", "C"), 7100: ("Interest Expense", "D"), 7101: ("Bank Charges", "D"),
    8001: ("Income Tax Expense", "D"),
}
PL_CODES = {c for c in COA if c >= 4000}

SEASON = {
    "HES": [0.90, 0.92, 0.88, 0.96, 1.00, 0.94, 0.90, 0.95, 1.06, 1.12, 1.15, 1.22],
    "SPA": [0.97, 0.96, 0.94, 0.98, 1.00, 0.99, 0.97, 0.99, 1.03, 1.05, 1.06, 1.06],
    "REN": [1.10, 1.08, 1.04, 1.00, 0.94, 0.88, 0.84, 0.88, 0.98, 1.06, 1.10, 1.10],
    "SVC": [1.00, 1.00, 0.98, 1.00, 1.01, 1.00, 0.99, 1.00, 1.01, 1.01, 1.00, 1.00],
}
REV = {"HES": (4001, 600_000), "SPA": (4002, 460_000), "REN": (4004, 270_000), "SVC": (4003, 230_000)}
PLAN_G = {"HES": 0.10, "SPA": 0.10, "REN": 0.12, "SVC": 0.09}
ACT_G = {"HES": 0.03, "SPA": 0.11, "REN": 0.14, "SVC": 0.08}
PLAN_GM = {"HES": 0.17, "SPA": 0.33, "REN": 0.58, "SVC": 0.44}
COGS_ACC = {"HES": 5001, "SPA": 5002, "SVC": 5003, "REN": 5004}
TAX_RATE, MIN_CASH, MAX_CASH = 0.15, 300_000, 1_000_000

OPEX_BASE = {6001: 175_000, 6002: 33_000, 6010: 28_000, 6020: 11_000, 6030: 16_000, 6040: 10_000,
             6050: 8_000, 6060: 8_000, 6070: 9_000, 6080: 8_500, 6200: 12_000}
SHARES = {
    6001: {"HES": .17, "SPA": .14, "REN": .12, "SVC": .37, "COR": .20},
    6002: {"HES": .17, "SPA": .14, "REN": .12, "SVC": .37, "COR": .20},
    6010: {"HES": .20, "SPA": .25, "REN": .25, "SVC": .10, "COR": .20},
    6020: {"HES": .15, "SPA": .20, "REN": .35, "SVC": .10, "COR": .20},
    6030: {"HES": .55, "SPA": .30, "REN": .10, "SVC": .05},
    6040: {"HES": .35, "SPA": .15, "REN": .10, "SVC": .25, "COR": .15},
    6050: {"COR": 1.0},
    6060: {"HES": .10, "SPA": .10, "REN": .40, "SVC": .10, "COR": .30},
    6070: {"HES": .10, "SPA": .10, "REN": .50, "SVC": .20, "COR": .10},
    6080: {"COR": 1.0}, 6200: {"COR": 1.0},
}
CAPEX_ACTUAL = {(2025, 3): (1540, 350_000), (2025, 6): (1520, 110_000), (2025, 9): (1540, 420_000),
                (2026, 2): (1530, 90_000), (2026, 4): (1540, 380_000), (2026, 9): (1540, 450_000)}
CAPEX_PLAN = {(2025, 3): (1540, 350_000), (2025, 6): (1520, 110_000), (2025, 9): (1540, 420_000),
              (2026, 2): (1530, 90_000), (2026, 4): (1540, 380_000), (2026, 7): (1540, 450_000)}
DIVIDENDS = {(2025, 5): 450_000, (2026, 5): 500_000}

ACTUAL_MONTHS = [(2025 + (m // 12), m % 12 + 1) for m in range(22)]    # Jan-25 .. Oct-26
BUDGET_MONTHS = [(2025 + (m // 12), m % 12 + 1) for m in range(24)]    # Jan-25 .. Dec-26


def month_end(y, m):
    return dt.date(y, m, calendar.monthrange(y, m)[1])


def tidx(y, m):
    return (y - 2025) * 12 + (m - 1)


def revenue(bu, t, month, actual, noise):
    g = (ACT_G if actual else PLAN_G)[bu]
    v = REV[bu][1] * (1 + g) ** (t / 12) * SEASON[bu][month - 1]
    return v * (1 + rng.normal(0, 0.03)) if (actual and noise) else v


def gm_actual(bu, t):
    adj = {"HES": -0.012 - 0.0004 * max(t - 4, 0), "SPA": -0.004, "REN": +0.010, "SVC": -0.006}[bu]
    return PLAN_GM[bu] + adj


def opex_plan(code, t, month):
    v = OPEX_BASE[code]
    if code in (6001, 6002):
        v *= 1.004 ** t
    if code == 6010 and t >= 12:
        v *= 1.04
    if code == 6020 and month in (6, 7, 8, 9):
        v *= 1.35
    return v


def opex_actual(code, t, month, year):
    v = opex_plan(code, t, month)
    if year >= 2026:
        v *= {6001: 1.02, 6030: 1.14, 6020: 1.08, 6070: 1.06, 6080: 1.10}.get(code, 1.0)
    if code == 6050 and (year, month) in {(2026, 4), (2026, 5), (2026, 6)}:
        v *= 2.6
    return v * (1 + rng.normal(0, 0.03))


DSO0 = {"HES": (80, 0.70), "SPA": (48, 0.20), "REN": (55, 0.25), "SVC": (62, 0.30)}


def drivers(t, noise):
    n = (lambda s: rng.normal(0, s)) if noise else (lambda s: 0.0)
    d = {f"dso_{b}": DSO0[b][0] + DSO0[b][1] * t + n(1.5) for b in OPS_BUS}
    d.update({"dio_HES": 105 + 0.5 * t + n(2.5), "dio_SPA": 150 + 0.3 * t + n(3.0), "dpo": 58 - 0.12 * t + n(1.5)})
    return d


# ----------------------------------------------------------------- ledger
bal: dict[tuple[int, str], int] = defaultdict(int)


def post(dr, cr, amount, bu=None, dr_bu=None, cr_bu=None):
    a = int(round(amount * 1000))
    bal[(dr, dr_bu or bu or "COR")] += a
    bal[(cr, cr_bu or bu or "COR")] -= a


def omr(code, bu=None):
    if bu is None:
        return sum(v for (c, b), v in bal.items() if c == code) / 1000
    return bal[(code, bu)] / 1000


def total_bal():
    return sum(bal.values())


def opening():
    d = drivers(-1, False)
    rev = {b: revenue(b, -1, 12, True, False) for b in OPS_BUS}
    cogs = {b: rev[b] * (1 - gm_actual(b, -1)) for b in OPS_BUS}
    ar = {b: d[f"dso_{b}"] / 30 * rev[b] for b in OPS_BUS}
    inv = {"HES": d["dio_HES"] / 30 * cogs["HES"], "SPA": d["dio_SPA"] / 30 * cogs["SPA"]}
    ap = d["dpo"] / 30 * (cogs["HES"] + cogs["SPA"] + 0.013 * (rev["HES"] + rev["SPA"]))
    for b in OPS_BUS:
        bal[(1100, b)] = int(round(ar[b] * 1000))
        bal[(1110, b)] = int(round(-0.04 * ar[b] * 1000))
    bal[(1200, "HES")] = int(round(inv["HES"] * 1000))
    bal[(1210, "SPA")] = int(round(inv["SPA"] * 1000))
    bal[(1220, "HES")] = int(round(-0.03 * inv["HES"] * 1000))
    bal[(1220, "SPA")] = int(round(-0.05 * inv["SPA"] * 1000))
    fixed = {1001: 6_500, 1010: 380_000, 1020: 140_000, 1120: 140_000, 1130: 25_500, 1500: 2_400_000,
             1510: 900_000, 1520: 700_000, 1530: 500_000, 1590: -1_600_000, 2001: -ap, 2010: -230_000,
             2020: -85_000, 2040: -300_000, 2100: -600_000, 2110: -240_000, 2200: -1_560_000, 2300: -430_000,
             3001: -3_000_000, 3010: -550_000}
    for c, v in fixed.items():
        bal[(c, "COR")] = int(round(v * 1000))
    bal[(1540, "REN")] = 3_400_000_000
    bal[(1591, "REN")] = -1_100_000_000
    bal[(3100, "COR")] = -total_bal()
    assert total_bal() == 0 and bal[(3100, "COR")] < 0


def tb_rows(period):
    rows = []
    for (c, b), v in sorted(bal.items()):
        if v == 0:
            continue
        rows.append({"Period": period, "Account Code": c, "Account Name": COA[c][0], "Business Unit": b,
                     "Debit": v / 1000 if v > 0 else 0.0, "Credit": -v / 1000 if v < 0 else 0.0})
    return rows


def simulate():
    opening()
    tb = tb_rows(month_end(2024, 12))
    tax_base = -omr(2040)
    for (y, m) in ACTUAL_MONTHS:
        t = tidx(y, m)
        if m == 1:
            net = sum(v for (c, b), v in bal.items() if c in PL_CODES)
            bal[(3100, "COR")] += net
            for k in [k for k in bal if k[0] in PL_CODES]:
                bal[k] = 0
            tax_base = -omr(2040)
        d = drivers(t, True)
        rev = {b: revenue(b, t, m, True, True) for b in OPS_BUS}
        cogs = {b: rev[b] * (1 - gm_actual(b, t)) for b in OPS_BUS}
        goods = rev["HES"] + rev["SPA"]
        freight = {"HES": 0.013 * rev["HES"], "SPA": 0.013 * rev["SPA"]}
        opex = {c: opex_actual(c, t, m, y) for c in OPEX_BASE}
        gross_other = sum(omr(c) for c in (1500, 1510, 1520, 1530))
        dep_other, dep_fleet = gross_other * 0.10 / 12, omr(1540) * 0.12 / 12
        debt = -(omr(2100) + omr(2110) + omr(2200))
        interest = debt * 0.075 / 12
        bank_chg = 3_000 * (1 + rng.normal(0, 0.05))
        other_inc = 11_000 * (1 + rng.normal(0, 0.25))
        ar_close = {b: d[f"dso_{b}"] / 30 * rev[b] for b in OPS_BUS}
        ecl_t = {b: (0.04 + 0.0007 * t) * ar_close[b] for b in OPS_BUS}
        inv_t = {"HES": d["dio_HES"] / 30 * cogs["HES"], "SPA": d["dio_SPA"] / 30 * cogs["SPA"]}
        prov_t = {"HES": (0.03 + 0.0006 * t) * inv_t["HES"], "SPA": (0.05 + 0.0009 * t) * inv_t["SPA"]}
        ecl_chg = {b: ecl_t[b] - (-omr(1110, b)) for b in OPS_BUS}
        prov_chg = {b: prov_t[b] - (-omr(1220, b)) for b in ("HES", "SPA")}
        pbt = (sum(rev.values()) - sum(cogs.values()) - sum(freight.values()) - sum(prov_chg.values())
               - sum(opex.values()) - sum(ecl_chg.values()) - dep_other - dep_fleet - interest - bank_chg + other_inc)
        tax = TAX_RATE * pbt

        for b in OPS_BUS:
            post(1100, REV[b][0], rev[b], bu=b)
            post(COGS_ACC[b], 1200 if b == "HES" else 1210 if b == "SPA" else 1010, cogs[b],
                 dr_bu=b, cr_bu=b if b in ("HES", "SPA") else "COR")
        for b, f in freight.items():
            post(5010, 2001, f, dr_bu=b, cr_bu="COR")
        for b in ("HES", "SPA"):
            post(1200 if b == "HES" else 1210, 2001, inv_t[b] - omr(1200 if b == "HES" else 1210, b), dr_bu=b, cr_bu="COR")
        ap_target = d["dpo"] / 30 * (cogs["HES"] + cogs["SPA"] + sum(freight.values()))
        post(2001, 1010, -omr(2001) - ap_target)
        for b in OPS_BUS:
            post(1010, 1100, omr(1100, b) - ar_close[b], dr_bu="COR", cr_bu=b)
            post(6090, 1110, ecl_chg[b], dr_bu=b, cr_bu=b)
        for b in ("HES", "SPA"):
            post(5020, 1220, prov_chg[b], bu=b)
        for c, v in opex.items():
            for b, s in SHARES[c].items():
                if c == 6002:
                    post(c, 2300, 0.4 * v * s, dr_bu=b, cr_bu="COR"); post(c, 2010, 0.6 * v * s, dr_bu=b, cr_bu="COR")
                else:
                    post(c, 2010, v * s, dr_bu=b, cr_bu="COR")
        cash_opex = sum(opex.values())
        post(2010, 1010, -omr(2010) - (0.55 * cash_opex + rng.normal(0, 4_000)))
        post(6100, 1590, dep_other, dr_bu="COR", cr_bu="COR")
        post(6110, 1591, dep_fleet, bu="REN")
        post(1010, 7001, other_inc)
        post(7100, 1010, interest); post(7101, 1010, bank_chg)
        post(8001, 2040, tax)
        post(1120, 1010, 140_000 * (1 + 0.003 * t) - omr(1120))
        post(1130, 1010, (22_000 + 6_000 * (13 - m)) - omr(1130))
        post(1010, 2020, 85_000 + rng.normal(0, 6_000) - (-omr(2020)))
        if (y, m) in CAPEX_ACTUAL:
            code, amt = CAPEX_ACTUAL[(y, m)]
            post(code, 1010, amt, dr_bu="REN" if code == 1540 else "COR")
        post(2110, 1010, 20_000); post(2200, 2110, 20_000)
        if m == 4:
            post(2040, 1010, tax_base)
        if (y, m) in DIVIDENDS:
            post(3100, 1010, DIVIDENDS[(y, m)])
        if m in (3, 9):
            post(2300, 1010, 12_000)
        cash = omr(1001) + omr(1010) + omr(1020)
        if cash < MIN_CASH:
            post(1010, 2100, np.ceil((MIN_CASH - cash) / 10_000) * 10_000)
        elif cash > MAX_CASH and omr(2100) < 0:
            post(2100, 1010, min(-omr(2100), np.floor((cash - MAX_CASH) / 10_000) * 10_000))
        banks = omr(1010) + omr(1020)
        post(1020, 1010, round(banks * 0.25) - omr(1020))
        assert total_bal() == 0
        tb += tb_rows(month_end(y, m))
    return pd.DataFrame(tb)


def build_budget():
    rows, gross_o, fleet = [], 4_500_000.0, 3_400_000.0
    for (y, m) in BUDGET_MONTHS:
        t = tidx(y, m)
        v = {}                                   # (code, bu) -> amount
        for b in OPS_BUS:
            r = revenue(b, t, m, False, False)
            v[(REV[b][0], b)] = r
            v[(COGS_ACC[b], b)] = r * (1 - PLAN_GM[b])
        v[(5010, "HES")] = 0.013 * v[(4001, "HES")]; v[(5010, "SPA")] = 0.013 * v[(4002, "SPA")]
        v[(5020, "HES")] = 0.0015 * v[(5001, "HES")]; v[(5020, "SPA")] = 0.0025 * v[(5002, "SPA")]
        for c in OPEX_BASE:
            for b, s in SHARES[c].items():
                v[(c, b)] = opex_plan(c, t, m) * s
        for b in OPS_BUS:
            v[(6090, b)] = 0.0035 * v[(REV[b][0], b)]
        ev = CAPEX_PLAN.get((y, m))
        if ev:
            if ev[0] == 1540: fleet += ev[1]
            else: gross_o += ev[1]
        v[(6100, "COR")] = gross_o * 0.10 / 12
        v[(6110, "REN")] = fleet * 0.12 / 12
        v[(7001, "COR")] = 11_000
        v[(7100, "COR")] = max(16_500 - 150 * t, 11_000)
        v[(7101, "COR")] = 3_000
        inc = sum(a for (c, b), a in v.items() if COA[c][1] == "C")
        cost = sum(a for (c, b), a in v.items() if COA[c][1] == "D")
        v[(8001, "COR")] = TAX_RATE * (inc - cost)
        for (c, b), a in v.items():
            rows.append({"Period": month_end(y, m), "Account Code": c, "Business Unit": b, "Account Name": COA[c][0],
                         "Budget Amount": round(a, 3)})
    return pd.DataFrame(rows)


# --------------------------------------------------------- masters & sub-ledgers
def split_total(total, weights):
    w = np.asarray(weights, float)
    raw = total * w / w.sum()
    out = np.floor(raw).astype(np.int64)
    rem = int(total - out.sum())
    for i in np.argsort(-(raw - out))[:rem]:
        out[i] += 1
    return out


# customer: (name, BUs, terms, mean_delay_days, sd, drift_per_month, size)
CUSTOMERS = [
    ("Alpha Roadworks LLC", ["HES", "REN", "SVC"], 60, 22, 14, 1.6, 9), ("Bravo Quarry Co", ["HES", "SPA", "REN"], 45, 8, 6, 0.1, 5),
    ("Cedar Contracting LLC", ["HES", "SPA"], 60, 12, 8, 0.2, 6), ("Delta Port Services", ["SVC", "SPA", "REN"], 30, 5, 4, 0.0, 4),
    ("Echo Logistics Hub", ["SPA", "SVC"], 45, 28, 15, 1.1, 4), ("Falcon Civil Works", ["HES", "REN"], 60, 9, 7, 0.1, 6),
    ("Granite Mining Supplies", ["SPA", "HES"], 45, 6, 5, 0.0, 3), ("Harbor Marine Works", ["SVC", "SPA"], 30, 4, 3, 0.0, 3),
    ("Indigo Agri Machinery", ["SPA", "SVC"], 30, 10, 6, 0.1, 2), ("Jasper Concrete Products", ["REN", "SPA"], 45, 14, 9, 0.3, 3),
    ("Kestrel Earthmoving Co", ["HES", "REN"], 60, 30, 18, 1.4, 4), ("Lotus Facilities Mgmt", ["SVC"], 30, 3, 3, 0.0, 2),
    ("Mirage Energy Services", ["SVC", "REN", "SPA"], 45, 7, 5, 0.1, 4), ("Nimbus Development Co", ["HES"], 60, 11, 8, 0.2, 4),
    ("Orion Plant Hire", ["SPA", "SVC"], 30, 6, 4, 0.0, 2), ("Pearl Aggregates LLC", ["REN", "SPA"], 45, 5, 4, 0.0, 3),
    ("Quartz Industrial Services", ["SVC", "SPA"], 30, 9, 6, 0.2, 2), ("Ridge Cement Works", ["HES", "SPA", "REN"], 45, 13, 8, 0.2, 4),
    ("Summit Utilities Contracting", ["SVC", "REN"], 30, 4, 3, 0.0, 3), ("Topaz Civil Projects", ["HES", "REN"], 60, 16, 10, 0.6, 3),
    ("Umber Heavy Haulage", ["SPA", "SVC"], 30, 18, 12, 0.9, 2), ("Vertex Construction Group", ["HES", "REN", "SVC"], 60, 10, 7, 0.1, 5),
    ("Willow Estates Dev", ["HES"], 60, 20, 12, 0.8, 2), ("Zenith Infrastructure", ["HES", "SVC", "REN"], 60, 7, 5, 0.1, 5),
]
CUST = {c[0]: dict(bus=c[1], terms=c[2], mean=c[3], sd=c[4], drift=c[5], size=c[6]) for c in CUSTOMERS}
VENDORS = [("Global Machinery Mfg (Intl)", 60, "Equipment OEM"), ("Eastern Heavy Equipment Co", 45, "Equipment"),
           ("Precision Parts Trading", 45, "Spare parts"), ("Hydraulic Components Ltd", 45, "Spare parts"),
           ("Tyre & Wheel Importers", 30, "Spare parts"), ("Engine Systems Supply", 60, "Spare parts"),
           ("Lubricants & Filters Co", 30, "Consumables"), ("Steel Fabrication Works", 30, "Fabrication"),
           ("Electrical Controls Trading", 45, "Spare parts"), ("Logistics & Clearing Agency", 30, "Freight"),
           ("Shipping Line Services", 30, "Freight"), ("Safety Equipment Suppliers", 30, "Consumables"),
           ("Bearings & Seals Co", 45, "Spare parts"), ("Attachment Tools Mfg", 60, "Equipment"),
           ("Cabin & Glass Parts", 45, "Spare parts"), ("Battery & Power Supply Co", 30, "Spare parts")]

AR_BUCKETS = {
    "HES": [("Not due", (-50, 0), .38), ("1-30", (1, 30), .20), ("31-60", (31, 60), .15), ("61-90", (61, 90), .11), ("91-180", (91, 180), .11), (">180", (181, 380), .05)],
    "SPA": [("Not due", (-40, 0), .58), ("1-30", (1, 30), .22), ("31-60", (31, 60), .10), ("61-90", (61, 90), .05), ("91-180", (91, 180), .04), (">180", (181, 380), .01)],
    "REN": [("Not due", (-40, 0), .55), ("1-30", (1, 30), .22), ("31-60", (31, 60), .12), ("61-90", (61, 90), .06), ("91-180", (91, 180), .04), (">180", (181, 380), .01)],
    "SVC": [("Not due", (-45, 0), .50), ("1-30", (1, 30), .22), ("31-60", (31, 60), .13), ("61-90", (61, 90), .08), ("91-180", (91, 180), .06), (">180", (181, 380), .01)],
}
AP_BUCKETS = [("Not due", (-60, 0), .60), ("1-30", (1, 30), .24), ("31-60", (31, 60), .10), ("61-90", (61, 90), .05), ("91-180", (91, 180), .01)]
EQUIP = ["Excavator 20T", "Wheel Loader 3T", "Backhoe Loader", "Skid Steer Loader", "Motor Grader", "Vibratory Roller",
         "Mini Excavator 3T", "Rigid Dump Truck", "Forklift 3T", "Concrete Mixer 9m3", "Diesel Generator 100kVA",
         "Mobile Light Tower", "Plate Compactor", "Telehandler 4T", "Crawler Dozer", "Boom Lift 18m"]
PARTS = ["Oil Filter", "Hydraulic Hose", "Bucket Teeth Set", "Wheel Bearing", "Tyre 17.5-25", "Engine Gasket Kit", "Seal Kit",
         "Fan Belt", "Battery 12V", "Work Light LED", "Cabin Glass", "Control Valve", "Hydraulic Pump", "Track Chain",
         "Air Filter", "Fuel Filter", "Alternator", "Starter Motor", "Radiator", "Turbocharger"]
WAREHOUSES = ["Muscat WH", "Sohar WH", "Nizwa WH"]
INV_BUCKETS = [("0-90", (0, 90)), ("91-180", (91, 180)), ("181-365", (181, 365)), (">365", (366, 700))]


def ar_open_items(asof):
    rows, k = [], 1
    for b in OPS_BUS:
        total = bal[(1100, b)]
        members = [(n, c) for n, c in CUST.items() if b in c["bus"]]
        bt = split_total(total, np.array([x[2] for x in AR_BUCKETS[b]]))
        for (name, (lo, hi), _), btot in zip(AR_BUCKETS[b], bt):
            n_items = int(rng.integers(3, 6)) if btot > 0 else 0
            amts = split_total(int(btot), rng.lognormal(0, 0.7, n_items)) if n_items else []
            overdue = lo > 0
            w = np.array([c["size"] * (1 + (c["mean"] / 6 if overdue else 0)) ** 1.5 for _, c in members], float)
            for a in amts:
                cn, c = members[int(rng.choice(len(members), p=w / w.sum()))]
                dpd = int(rng.integers(lo, hi + 1))
                due = asof - dt.timedelta(days=dpd)
                rows.append({"Business Unit": b, "Customer": cn, "Invoice No": f"INV-{due.year}-{k:05d}",
                             "Invoice Date": due - dt.timedelta(days=c["terms"]), "Due Date": due, "Amount": a / 1000})
                k += 1
    df = pd.DataFrame(rows)
    assert round(df["Amount"].sum() * 1000) == sum(bal[(1100, b)] for b in OPS_BUS)
    return df


def customer_master(ar):
    exp = ar.groupby("Customer")["Amount"].sum()
    rows = []
    for n, c in CUST.items():
        e = float(exp.get(n, 0.0))
        limit = max(round((c["size"] * 60_000 + 40_000) / 5_000) * 5_000, 50_000)
        rows.append({"Customer": n, "Credit Limit": float(limit), "Terms (days)": c["terms"], "Risk Rating": "",
                     "Primary Business Unit": c["bus"][0], "Customer Since": 2016 + int(rng.integers(0, 8))})
    cm = pd.DataFrame(rows)
    # two customers deliberately above limit; the rest comfortably below
    for i, r in cm.iterrows():
        e = float(exp.get(r["Customer"], 0.0))
        if r["Customer"] in ("Alpha Roadworks LLC", "Kestrel Earthmoving Co"):
            cm.loc[i, "Credit Limit"] = float(round(e * 0.82 / 5_000) * 5_000)
        else:
            cm.loc[i, "Credit Limit"] = float(max(r["Credit Limit"], round(e * 1.35 / 5_000) * 5_000))
    cm["Risk Rating"] = [("C" if CUST[n]["mean"] >= 20 else "B" if CUST[n]["mean"] >= 10 else "A") for n in cm["Customer"]]
    return cm


def ap_open_items(asof):
    total = -bal[(2001, "COR")]
    w = 1 / np.arange(1, len(VENDORS) + 1) ** 1.05
    w /= w.sum()
    bt = split_total(total, np.array([b[2] for b in AP_BUCKETS]))
    rows, k = [], 1
    for (name, (lo, hi), _), btot in zip(AP_BUCKETS, bt):
        n = int(rng.integers(3, 6))
        for a in split_total(int(btot), rng.lognormal(0, 0.8, n)):
            v = VENDORS[int(rng.choice(len(VENDORS), p=w))]
            dpd = int(rng.integers(lo, hi + 1))
            due = asof - dt.timedelta(days=dpd)
            rows.append({"Business Unit": "COR", "Vendor": v[0], "Bill No": f"{''.join(x[0] for x in v[0].split()[:3]).upper()}-{due.year}-{k:05d}",
                         "Bill Date": due - dt.timedelta(days=v[1]), "Due Date": due, "Amount": a / 1000})
            k += 1
    df = pd.DataFrame(rows)
    assert round(df["Amount"].sum() * 1000) == total
    return df


def inventory_listing(asof):
    rows = []
    specs = [("Equipment", "HES", bal[(1200, "HES")], list(EQUIP), [0.55, 0.25, 0.13, 0.07], "EQ", 1200),
             ("Spare parts", "SPA", bal[(1210, "SPA")], [f"{PARTS[i % len(PARTS)]} - Type {chr(65 + i // len(PARTS))}{i % 7 + 1}" for i in range(54)],
              [0.40, 0.25, 0.22, 0.13], "SP", 1210)]
    for cat, bu, total, names, probs, pre, ctrl in specs:
        vals = split_total(total, rng.lognormal(0, 0.9, len(names)))
        target, got = np.array(probs) * total, np.zeros(4)
        assign = {}
        for i in sorted(range(len(names)), key=lambda j: -vals[j]):
            bkt = int(np.argmax(target - got)); assign[i] = bkt; got[bkt] += vals[i]
        for i, (nm, v) in enumerate(zip(names, vals)):
            lo, hi = INV_BUCKETS[assign[i]][1]
            qty = max(int(round(v / 1000 / (rng.uniform(900, 4200) if cat == "Spare parts" else rng.uniform(25_000, 70_000)))), 1)
            rows.append({"Item Code": f"{pre}-{i + 1:03d}", "Description": nm, "Category": cat, "Business Unit": bu,
                         "Control Account": ctrl, "Warehouse": str(rng.choice(WAREHOUSES)), "Quantity": qty, "Value": v / 1000,
                         "Last Movement Date": asof - dt.timedelta(days=int(rng.integers(lo, hi + 1)))})
    return pd.DataFrame(rows)


def payment_history(asof):
    rows, k = [], 1
    start = dt.date(2025, 1, 1)
    for n, c in CUST.items():
        for b in c["bus"]:
            for mth in range(22):
                y, m = 2025 + mth // 12, mth % 12 + 1
                lam = c["size"] * 0.30 * (1 if b != "HES" else 0.55)
                for _ in range(rng.poisson(lam)):
                    inv = dt.date(y, m, int(rng.integers(1, 28)))
                    amt = float(np.round(rng.lognormal(10.0 if b in ("HES", "REN") else 8.9, 0.9), 3))
                    delay = c["mean"] + c["drift"] * mth * (0.5 if c["drift"] else 0) + rng.normal(0, c["sd"])
                    if rng.random() < 0.06: delay += rng.exponential(35)
                    delay = int(round(max(delay, -c["terms"] * 0.25)))
                    due = inv + dt.timedelta(days=c["terms"])
                    paid = due + dt.timedelta(days=delay)
                    if paid >= asof:           # still open -> not part of settled history
                        continue
                    rows.append({"Invoice No": f"H-{k:05d}", "Customer": n, "Business Unit": b, "Invoice Date": inv, "Due Date": due,
                                 "Paid Date": paid, "Amount": amt, "Terms (days)": c["terms"], "Days Late": delay})
                    k += 1
    return pd.DataFrame(rows)


def main():
    tb = simulate()
    budget = build_budget()
    asof = tb["Period"].max()
    ar = ar_open_items(asof)
    ap = ap_open_items(asof)
    inv = inventory_listing(asof)
    cm = customer_master(ar)
    vm = pd.DataFrame([{"Vendor": v[0], "Terms (days)": v[1], "Category": v[2], "Status": "Approved", "Bank Verified": "Yes"} for v in VENDORS])
    hist = payment_history(asof)
    for df in (ar, ap, inv):
        df.insert(0, "As Of", asof)
    kw = dict(engine="xlsxwriter", datetime_format="yyyy-mm-dd", date_format="yyyy-mm-dd")
    with pd.ExcelWriter(OUT / "Sample_TrialBalance.xlsx", **kw) as xw:
        tb.to_excel(xw, sheet_name="TrialBalance", index=False)
    with pd.ExcelWriter(OUT / "Sample_Budget.xlsx", **kw) as xw:
        budget.to_excel(xw, sheet_name="Budget", index=False)
    with pd.ExcelWriter(OUT / "Sample_Subledgers.xlsx", **kw) as xw:
        ar.to_excel(xw, sheet_name="AR_Open_Items", index=False)
        ap.to_excel(xw, sheet_name="AP_Open_Items", index=False)
        inv.to_excel(xw, sheet_name="Inventory", index=False)
        cm.to_excel(xw, sheet_name="Customer_Master", index=False)
        vm.to_excel(xw, sheet_name="Vendor_Master", index=False)
    with pd.ExcelWriter(OUT / "Sample_Payment_History.xlsx", **kw) as xw:
        hist.to_excel(xw, sheet_name="Payment_History", index=False)
    chk = tb.groupby("Period")[["Debit", "Credit"]].sum()
    assert (chk["Debit"] - chk["Credit"]).abs().max() < 0.0005
    print(f"TB rows {len(tb)} | periods {tb['Period'].nunique()} | budget rows {len(budget)} | AR items {len(ar)} | AP {len(ap)} | stock {len(inv)} | history {len(hist)}")
    print(f"Cash {omr(1001)+omr(1010)+omr(1020):,.0f} | ST borrowings {-omr(2100):,.0f} | AR {omr(1100):,.0f} | Inventory {omr(1200)+omr(1210):,.0f}")


if __name__ == "__main__":
    main()
