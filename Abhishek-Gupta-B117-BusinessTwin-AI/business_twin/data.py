"""Historical ledger, import templates and profile-scoped storage."""
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

from .model import Assumptions, Opening, change, forecast

BALANCES = list(Opening.model_fields)
LEDGER = ["period", "revenue", "materials", "payroll", "opex", "depreciation", "interest",
          "tax", "opening_cash", "cfo", "cfi", "cff", "principal", "capex", "draw", *BALANCES]
SCHEMAS = {
    "Linked monthly ledger": LEDGER,
    "Profit and loss": ["period", "revenue", "materials", "payroll", "opex", "depreciation", "interest", "tax"],
    "Balance sheet": ["period", *BALANCES],
    "Cash flow": ["period", "opening_cash", "cfo", "cfi", "cff", "cash"],
    "Monthly sales": ["period", "revenue"],
    "Monthly expenses": ["period", "category", "amount"],
    "Receivables ageing": ["period", "customer", "age_days", "amount"],
    "Payables ageing": ["period", "supplier", "age_days", "amount"],
    "Inventory": ["period", "item", "amount"],
    "Loan schedules": ["period", "facility", "debt", "principal", "interest", "draw"],
    "Capital expenditure": ["period", "asset", "capex"],
    "Customer-wise revenue": ["period", "customer", "revenue"],
}
LABELS = {"category", "customer", "supplier", "item", "facility", "asset"}
SIGNED = {"opening_cash", "cash", "cfo", "cfi", "cff", "equity"}
SAMPLES = {
    "Manufacturing": (4_600_000, .40, 450_000, 720_000, 52, 34, 40, 3_300_000, 9_000_000, 5_000_000),
    "Trading": (3_600_000, .27, 235_000, 390_000, 30, 25, 32, 2_500_000, 2_400_000, 2_000_000),
    "Professional services": (2_100_000, .83, 310_000, 870_000, 42, 18, 0, 2_000_000, 1_200_000, 800_000),
}


def sample(industry):
    revenue, margin, opex, payroll, debtor, creditor, inventory, cash, ppe, debt = SAMPLES[industry]
    ar = revenue * debtor / 30
    stock = revenue * (1 - margin) * inventory / 30
    ap = revenue * (1 - margin) * creditor / 30
    opening = Opening(cash=cash, receivables=ar, inventory=stock, payables=ap, gross_ppe=ppe,
                      net_ppe=ppe * .8, debt=debt, equity=cash + ar + stock + ppe * .8 - ap - debt)
    assumptions = Assumptions(revenue=revenue, gross_margin=margin, opex=opex, payroll=payroll,
                              debtor_days=debtor, creditor_days=creditor, inventory_days=inventory,
                              growth=.07, repayment=debt / 55, reserve=1_000_000)
    periods = pd.period_range("2024-04", periods=24, freq="M")
    rows = []
    for index, period in enumerate(periods):
        monthly = change(assumptions, revenue=revenue * 1.07 ** (index / 12)
                         * (1 + .08 * np.sin(index * np.pi / 6)))
        row = forecast(opening, monthly, 1).iloc[0].to_dict()
        opening = Opening(**{name: row[name] for name in BALANCES})
        rows.append(dict(period=str(period), **row))
    return pd.DataFrame(rows)[LEDGER]


def baseline(history, reserve, interest_rate, depreciation_rate, tax, repayment):
    recent = history.tail(12)
    last = recent.iloc[-1]
    revenue, costs = recent[["revenue", "materials"]].mean()
    if revenue <= 0 or (costs == 0 and (last.inventory > 0 or last.payables > 0)):
        raise ValueError("The history cannot calibrate sales or working capital days.")
    opening = Opening(**{name: last[name] for name in BALANCES})
    assumptions = Assumptions(
        revenue=revenue, gross_margin=1 - costs / revenue, opex=recent.opex.mean(),
        payroll=recent.payroll.mean(), debtor_days=last.receivables * 30 / revenue,
        creditor_days=last.payables * 30 / costs if costs else 0,
        inventory_days=last.inventory * 30 / costs if costs else 0,
        reserve=reserve, repayment=repayment, tax=tax, interest_rate=interest_rate,
        depreciation_rate=depreciation_rate)
    return opening, assumptions


def read_file(upload, sheet=0):
    raw = upload.getvalue()
    if len(raw) > 10_000_000:
        raise ValueError("File exceeds the 10 MB import limit.")
    if upload.name.lower().endswith(".csv"):
        return pd.read_csv(io.BytesIO(raw), nrows=50_001)
    import zipfile
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(part.file_size for part in archive.infolist()) > 100_000_000:
            raise ValueError("Expanded workbook exceeds the import limit.")
    return pd.read_excel(io.BytesIO(raw), sheet_name=sheet, nrows=50_001)


def validate(raw, kind, units):
    fields = SCHEMAS[kind]
    if len(raw) == 0 or len(raw) > 50_000 or not set(fields).issubset(raw):
        raise ValueError("Provide 1–50,000 rows with every required column.")
    frame = raw[fields].copy()
    if frame.isna().any().any():
        raise ValueError("Required data contains blank cells.")
    periods = pd.to_datetime(frame.period.astype(str), format="mixed", errors="coerce")
    if periods.isna().any():
        raise ValueError("Invalid financial period. Use YYYY-MM.")
    frame["period"] = periods.dt.to_period("M").astype(str)
    labels = [name for name in fields if name in LABELS]
    for name in labels:
        frame[name] = frame[name].astype(str).str.strip()
        if frame[name].eq("").any():
            raise ValueError(f"{name} contains blank labels.")
    for name in set(fields) - {"period", *labels}:
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
        if name != "age_days":
            frame[name] *= units
        if not np.isfinite(frame[name]).all():
            raise ValueError(f"{name} contains invalid numeric values.")
        if name not in SIGNED and frame[name].lt(0).any():
            raise ValueError(f"{name} contains unexpected negative amounts.")
    keys = ["period", *labels, *(["age_days"] if "age_days" in fields else [])]
    if frame.duplicated(keys).any():
        raise ValueError("Duplicate period or period/category records.")
    frame = frame.sort_values(keys).reset_index(drop=True)
    periods = pd.PeriodIndex(frame.period.unique(), freq="M")
    if len(periods) > 1 and (np.diff(periods.asi8) != 1).any() and not labels:
        raise ValueError("Monthly periods must be consecutive.")
    if set(BALANCES).issubset(fields):
        for row in frame.to_dict("records"):
            Opening(**{name: row[name] for name in BALANCES})
    if {"opening_cash", "cfo", "cfi", "cff", "cash"}.issubset(fields):
        def check(left, right, message):
            if not np.allclose(left, right, rtol=0, atol=.05):
                raise ValueError(message)
        check(frame.opening_cash + frame.cfo + frame.cfi + frame.cff, frame.cash,
              "Cash flow does not reconcile. Check amounts, signs and units.")
        check(frame.opening_cash.iloc[1:], frame.cash.iloc[:-1], "Opening and prior closing cash differ.")
        if kind == "Linked monthly ledger":
            wc = frame.receivables + frame.inventory - frame.payables
            cash_profit = frame.revenue - frame.materials - frame.payroll - frame.opex - frame.interest - frame.tax
            check(frame.cfo.iloc[1:], (cash_profit - wc.diff()).iloc[1:], "Operating cash flow and working capital do not reconcile.")
            check(frame.cfi, -frame.capex, "Investing cash flow differs from capex.")
            check(frame.cff, frame.draw - frame.principal, "Financing cash flow and debt movements differ.")
            check(frame.debt.diff().iloc[1:], frame.cff.iloc[1:], "Debt balances do not reconcile.")
            check(frame.net_ppe.diff().iloc[1:], (frame.capex - frame.depreciation).iloc[1:], "Net PPE balances do not reconcile.")
            check(frame.gross_ppe.diff().iloc[1:], frame.capex.iloc[1:], "Gross PPE balances do not reconcile.")
            check(frame.equity.diff().iloc[1:], (cash_profit - frame.depreciation).iloc[1:], "Equity and retained profit do not reconcile.")
    return frame


class Store:
    def __init__(self, path="local_data/business_twin.sqlite"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles(id INTEGER PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS records(
                    profile_id INTEGER REFERENCES profiles(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL, name TEXT NOT NULL, body TEXT NOT NULL,
                    PRIMARY KEY(profile_id,kind,name));
            """)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def profiles(self):
        with closing(self.connect()) as db:
            return {key: json.loads(body) for key, body in db.execute("SELECT id,body FROM profiles")}

    def save(self, body, key=None):
        encoded = json.dumps(body, allow_nan=False)
        with closing(self.connect()) as db, db:
            if key is None:
                return db.execute("INSERT INTO profiles(body) VALUES(?)", (encoded,)).lastrowid
            db.execute("UPDATE profiles SET body=? WHERE id=?", (encoded, key))
        return key

    def delete(self, key):
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM profiles WHERE id=?", (key,))

    def put(self, key, kind, name, data):
        with closing(self.connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?,?)",
                       (key, kind, name, json.dumps(data, allow_nan=False)))

    def records(self, key, kind):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT name,body FROM records WHERE profile_id=? AND kind=?", (key, kind))
            return {name: json.loads(body) for name, body in rows}
