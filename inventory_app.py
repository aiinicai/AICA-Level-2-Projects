"""StockSense: inventory management and valuation dashboard for an MSME manufacturer.

Install : pip install streamlit pandas numpy plotly openpyxl
Run     : streamlit run inventory_app.py
Test    : python inventory_app.py
"""
import datetime as dt
import io
import os
import re
import xml.etree.ElementTree as ET
from collections import Counter, deque
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ITEM_COLS = ["item_code", "item_name", "category", "lead_time_days", "safety_stock",
             "ordering_cost", "holding_cost_per_unit_year", "selling_price",
             "cost_to_sell_per_unit"]
TXN_COLS = ["date", "item_code", "type", "quantity", "unit_cost"]
TXN_OPTIONAL = ["ref_no", "party", "kind", "sale_price", "reason", "remarks"]
ALLOWED_KINDS = {"opening": ["opening"], "purchase": ["purchase", "stock gain", "production receipt"],
                 "issue": ["sale", "consumption", "wastage", "return to supplier", "stock loss"]}
DATA_FILE = Path(os.environ.get("INVENTORY_DATA_FILE",
                                Path(__file__).with_name("inventory_data.xlsx")))
TYPE_ORDER = {"opening": 0, "purchase": 1, "issue": 2}  # order within one date
METHODS = ["FIFO", "Weighted average"]
CATEGORIES = ["Raw material", "Work in progress", "Finished goods", "Stores & spares"]
CATEGORY_ALIASES = {"raw material": "Raw material", "raw materials": "Raw material",
                    "wip": "Work in progress", "work in progress": "Work in progress",
                    "finished goods": "Finished goods", "stores & spares": "Stores & spares",
                    "stores and spares": "Stores & spares"}
PERIODS = {"Monthly": "M", "Quarterly": "Q-MAR", "Yearly": "Y-MAR"}  # April-March year


# ---------------------------------------------------------------- formatting
def inr(value, decimals=0):
    """Rupees with Indian digit grouping: 1234567 -> Rs 12,34,567."""
    if pd.isna(value):
        return "-"
    text = f"{abs(value):.{decimals}f}"
    whole, _, frac = text.partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    out = ",".join(groups + [tail]) + (f".{frac}" if frac else "")
    return ("-" if value < 0 and float(text) != 0 else "") + "₹" + out


# ---------------------------------------------------------------- data
def sample_data(seed=7):
    """20 items and 24 months of transactions, including slow and dead stock."""
    rng = np.random.default_rng(seed)
    rm, wip, fg, ss = CATEGORIES
    catalogue = [
        ("MS Sheet", rm, 950), ("SS Rod", rm, 620), ("Aluminium Billet", rm, 1400),
        ("Copper Wire", rm, 780), ("Bearing 6204", ss, 160), ("Hex Bolt M10", ss, 12),
        ("Lock Nut M10", ss, 6), ("Gear Blank", wip, 540), ("Gear Box Unit", fg, 4200),
        ("Hydraulic Cylinder", fg, 3100), ("Paint Primer", ss, 260), ("Enamel Paint", ss, 330),
        ("Cutting Oil", ss, 190), ("Welding Rod", ss, 145), ("Machined Shaft", wip, 520),
        ("Control Valve", fg, 1750), ("Pallet", ss, 650), ("Pump Assembly", fg, 6800),
        ("Welded Frame", wip, 2300), ("Old Model Flange", fg, 480)]
    items, txns = [], []
    for i, (name, cat, cost) in enumerate(catalogue):
        code = f"ITM{i + 1:03d}"
        daily = rng.uniform(1, 12)
        lead = int(rng.integers(5, 30))
        # Items 7 and 20 sell below cost so that an NRV write-down appears.
        price = round(cost * (0.92 if i in (6, 19) else rng.uniform(1.2, 1.5)), 2)
        items.append([code, name, cat, lead, round(daily * 7), int(rng.integers(300, 1500)),
                      round(max(cost * 0.2, 1), 2), price, round(price * 0.04, 2)])
        stock = round(daily * 45)
        txns.append(["2024-12-01", code, "opening", stock, cost])
        for m, month in enumerate(pd.date_range("2024-12-01", periods=24, freq="MS")):
            demand = round(daily * 30 * rng.uniform(0.7, 1.3))
            if i == 19 and m > 13:     # non-moving item
                continue
            if i == 16 and m > 20:     # slow-moving item
                continue
            buy = max(round(demand * rng.uniform(0.85, 1.2)), demand - stock)
            price_now = round(cost * (1 + 0.004 * m) * rng.uniform(0.97, 1.03), 2)
            txns.append([month + pd.Timedelta(days=4), code, "purchase", buy, price_now])
            stock += buy
            for day in (11, 26):
                qty = demand // 2
                txns.append([month + pd.Timedelta(days=day), code, "issue", qty, np.nan])
                stock -= qty
        if i in (1, 7):            # demand spike: stock falls below the reorder point
            spike = stock - round(daily * 3)
            if spike > 0:
                txns.append([pd.Timestamp("2026-11-29"), code, "issue", spike, np.nan])
    items = pd.DataFrame(items, columns=ITEM_COLS)
    txns = pd.DataFrame(txns, columns=TXN_COLS)
    txns["date"] = pd.to_datetime(txns["date"])
    return items, txns


def to_excel(sheets):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name[:31], index=False)
            ws = writer.sheets[name[:31]]
            ws.freeze_panes = "A2"
            for column in ws.columns:
                ws.column_dimensions[column[0].column_letter].width = 20
                for cell in column[1:]:
                    if cell.is_date:
                        cell.number_format = "dd-mmm-yyyy"
    return buffer.getvalue()


def load_excel(file):
    try:
        book = pd.read_excel(file, sheet_name=None)
    except Exception as exc:
        raise ValueError(f"Could not read the Excel file: {exc}")
    missing = [s for s in ("Items", "Transactions") if s not in book]
    if missing:
        raise ValueError(f"Missing sheet(s): {', '.join(missing)}")
    return book["Items"], book["Transactions"]


def validate(items, txns):
    """Return cleaned copies, or raise ValueError listing every problem found."""
    errors = []
    items, txns = items.copy(), txns.copy()
    for label, frame, cols in (("Items", items, ITEM_COLS), ("Transactions", txns, TXN_COLS)):
        absent = [c for c in cols if c not in frame.columns]
        if absent:
            errors.append(f"{label}: missing columns {', '.join(absent)}")
        if frame.empty:
            errors.append(f"{label}: no rows")
    if errors:
        raise ValueError("\n".join(errors))

    for col in TXN_OPTIONAL:
        if col not in txns.columns:
            txns[col] = np.nan
    for frame in (items, txns):
        if frame["item_code"].isna().any():
            errors.append("Blank item_code found")
        frame["item_code"] = frame["item_code"].astype(str).str.strip()
    items["category"] = items["category"].astype(str).str.strip().str.lower().map(CATEGORY_ALIASES)
    if items["category"].isna().any():
        errors.append("Items: category must be one of " + ", ".join(CATEGORIES))
    if items["item_code"].duplicated().any():
        errors.append("Items: duplicate item_code")
    for col in ITEM_COLS[3:]:
        items[col] = pd.to_numeric(items[col], errors="coerce")
        if items[col].isna().any() or (items[col] < 0).any():
            errors.append(f"Items: {col} must be a number, zero or more")
    if (items["holding_cost_per_unit_year"] <= 0).any():
        errors.append("Items: holding_cost_per_unit_year must be above zero (EOQ divides by it)")

    txns["date"] = pd.to_datetime(txns["date"], errors="coerce", format="mixed", dayfirst=False)
    if txns["date"].isna().any():
        rows = ", ".join(str(i + 2) for i in txns.index[txns["date"].isna()][:5])
        errors.append(f"Transactions: bad or blank date in Excel row(s) {rows}")
    txns["type"] = txns["type"].astype(str).str.strip().str.lower()
    if not txns["type"].isin(TYPE_ORDER).all():
        errors.append("Transactions: type must be opening, purchase or issue")
    txns["quantity"] = pd.to_numeric(txns["quantity"], errors="coerce")
    if txns["quantity"].isna().any() or (txns["quantity"] <= 0).any():
        errors.append("Transactions: quantity must be above zero")
    txns["unit_cost"] = pd.to_numeric(txns["unit_cost"], errors="coerce")
    inward = txns["type"].isin(["opening", "purchase"])
    if txns.loc[inward, "unit_cost"].isna().any() or (txns.loc[inward, "unit_cost"] < 0).any():
        errors.append("Transactions: opening and purchase rows need a unit_cost")
    txns["sale_price"] = pd.to_numeric(txns["sale_price"], errors="coerce")
    if (txns["sale_price"] < 0).any():
        errors.append("Transactions: sale_price cannot be negative")
    for col in ("ref_no", "party", "reason", "remarks"):
        txns[col] = (txns[col].fillna("").astype(str).str.strip()
                     .str.replace(r"\.0$", "", regex=True))
    category = txns["item_code"].map(items.set_index("item_code")["category"])
    default = np.where(txns["type"] == "opening", "opening", np.where(
        txns["type"] == "purchase", "purchase",
        np.where(category == "Finished goods", "sale", "consumption")))
    kind = txns["kind"].astype("string").str.strip().str.lower()
    txns["kind"] = kind.where(kind.notna() & (kind != ""),
                              pd.Series(default, index=txns.index)).astype(object)
    wrong = [k not in ALLOWED_KINDS.get(t, []) for k, t in zip(txns["kind"], txns["type"])]
    if any(wrong):
        errors.append("Transactions: kind does not match type. Allowed: " + "; ".join(
            f"{t}: {', '.join(k)}" for t, k in ALLOWED_KINDS.items()))
    unknown = sorted(set(txns["item_code"]) - set(items["item_code"]))
    if unknown:
        errors.append(f"Transactions: unknown item_code {', '.join(unknown[:5])}")
    if errors:
        raise ValueError("\n".join(errors))

    txns = txns[TXN_COLS + TXN_OPTIONAL]
    txns["_order"] = txns["type"].map(TYPE_ORDER)
    txns = txns.sort_values(["item_code", "date", "_order"], kind="stable")
    txns = txns.drop(columns="_order").reset_index(drop=True)
    signed = np.where(txns["type"] == "issue", -txns["quantity"], txns["quantity"])
    running = pd.Series(signed).groupby(txns["item_code"]).cumsum()
    bad = txns[running < -1e-9]
    if not bad.empty:
        first = bad.iloc[0]
        raise ValueError(f"Negative stock: {first['item_code']} on {first['date']:%d-%b-%Y}")
    return items, txns


# ---------------------------------------------------------------- valuation
def value_stock(txns, method):
    """One row per transaction with its issue cost and the balance after it."""
    rows = []
    txns = txns.copy()
    for col in ("kind", "sale_price", "reason"):
        if col not in txns.columns:
            txns[col] = np.nan
    for code, group in txns.groupby("item_code", sort=False):
        layers, qty, value = deque(), 0.0, 0.0
        for t in group.itertuples(index=False):
            issue_cost = 0.0
            if t.type != "issue":
                layers.append([t.quantity, t.unit_cost])
                qty += t.quantity
                value += t.quantity * t.unit_cost
            else:
                if method == "FIFO":       # consume the oldest layers first
                    left = t.quantity
                    while left > 1e-9:
                        take = min(left, layers[0][0])
                        issue_cost += take * layers[0][1]
                        layers[0][0] -= take
                        left -= take
                        if layers[0][0] <= 1e-9:
                            layers.popleft()
                else:                      # average after the latest purchase
                    issue_cost = t.quantity * value / qty
                qty -= t.quantity
                value -= issue_cost
                if qty <= 1e-9:
                    qty, value = 0.0, 0.0
                    layers.clear()
            rows.append((t.date, code, t.type, t.quantity, issue_cost, qty, value,
                         t.kind, t.sale_price, t.reason))
    return pd.DataFrame(rows, columns=["date", "item_code", "type", "quantity",
                                       "issue_cost", "balance_qty", "balance_value",
                                       "kind", "sale_price", "reason"])


def valuation_report(items, ledger):
    """Closing stock, COGS, gross profit and lower of cost and NRV per item."""
    last = ledger.groupby("item_code").tail(1).set_index("item_code")
    out = items.set_index("item_code")[["item_name", "category", "selling_price",
                                     "cost_to_sell_per_unit"]]
    issues = ledger[ledger["type"] == "issue"].groupby("item_code")
    out = out.assign(
        closing_qty=last["balance_qty"], cost_value=last["balance_value"],
        issued_qty=issues["quantity"].sum(), cogs=issues["issue_cost"].sum()).fillna(0)
    # Revenue comes from sale issues, at the invoice price (standard price if blank).
    sales = ledger[(ledger["type"] == "issue") & (ledger["kind"] == "sale")]
    unit = sales["sale_price"].fillna(sales["item_code"].map(out["selling_price"]))
    by_item = sales.assign(revenue=sales["quantity"] * unit).groupby("item_code")
    out["revenue"] = by_item["revenue"].sum().reindex(out.index).fillna(0)
    out["gross_profit"] = out["revenue"] - by_item["issue_cost"].sum().reindex(out.index).fillna(0)
    waste = ledger[ledger["kind"] == "wastage"].groupby("item_code")["issue_cost"].sum()
    out["wastage_cost"] = waste.reindex(out.index).fillna(0)
    nrv = (out["selling_price"] - out["cost_to_sell_per_unit"]).clip(lower=0)
    out["nrv_value"] = out["closing_qty"] * nrv
    out["carrying_value"] = np.minimum(out["cost_value"], out["nrv_value"])
    out["write_down"] = out["cost_value"] - out["carrying_value"]
    return out.drop(columns=["selling_price", "cost_to_sell_per_unit"]).reset_index()


def monthly_values(ledger):
    """Month-end stock value at cost."""
    frame = ledger.assign(month=ledger["date"].dt.to_period("M"))
    table = frame.pivot_table(index="month", columns="item_code",
                              values="balance_value", aggfunc="last")
    months = pd.period_range(frame["month"].min(), frame["month"].max(), freq="M")
    total = table.reindex(months).ffill().fillna(0).sum(axis=1)
    return pd.DataFrame({"month": total.index.strftime("%b %Y"), "stock_value": total.values})


# ---------------------------------------------------------------- controls
def abc_class(values):
    """A = first 70% of value, B = next 20%, C = the rest."""
    ranked = values.sort_values(ascending=False)
    total = ranked.sum()
    before = (ranked.cumsum() - ranked) / total if total else ranked * 0 + 1
    abc = pd.Series(np.select([before < 0.70, before < 0.90], ["A", "B"], "C"), ranked.index)
    return abc.where(ranked > 0, "C").reindex(values.index)


def control_report(items, txns):
    """Reorder point, EOQ, ABC, FSN and JIT view. As-of date is the latest date."""
    as_of = txns["date"].max()
    days = max((as_of - txns["date"].min()).days + 1, 1)
    issues = txns[txns["type"] == "issue"]
    inward = txns[txns["type"] != "issue"]
    out = items.set_index("item_code").copy()

    issued = issues.groupby("item_code")["quantity"].sum().reindex(out.index, fill_value=0)
    bought = inward.assign(v=inward["quantity"] * inward["unit_cost"]).groupby("item_code")[
        ["v", "quantity"]].sum()
    signed = txns["quantity"].where(txns["type"] != "issue", -txns["quantity"])
    out["closing_qty"] = signed.groupby(txns["item_code"]).sum().reindex(out.index, fill_value=0)

    out["daily_demand"] = issued / days
    out["annual_demand"] = out["daily_demand"] * 365
    out["reorder_point"] = out["daily_demand"] * out["lead_time_days"] + out["safety_stock"]
    out["reorder_now"] = np.where(out["closing_qty"] <= out["reorder_point"], "Yes", "No")
    out["eoq"] = np.sqrt(2 * out["annual_demand"] * out["ordering_cost"]
                         / out["holding_cost_per_unit_year"])

    avg_cost = (bought["v"] / bought["quantity"]).reindex(out.index).fillna(0)
    out["consumption_value"] = out["annual_demand"] * avg_cost
    out["abc"] = abc_class(out["consumption_value"])

    out["last_issue"] = issues.groupby("item_code")["date"].max().reindex(out.index)
    since = (as_of - out["last_issue"]).dt.days
    out["days_since_issue"] = since
    out["fsn"] = np.select([since <= 30, since <= 180], ["Fast", "Slow"], "Non-moving")

    out["days_of_stock"] = out["closing_qty"] / out["daily_demand"].replace(0, np.nan)
    out["excess_above_rop"] = (out["closing_qty"] - out["reorder_point"]).clip(lower=0)
    return out.reset_index(), as_of


def cycle_schedule(controls, as_of):
    months = controls["abc"].map({"A": 1, "B": 3, "C": 6})
    plan = controls[["item_code", "item_name", "abc", "closing_qty"]].copy()
    plan["frequency"] = controls["abc"].map({"A": "Monthly", "B": "Quarterly", "C": "Half-yearly"})
    plan["next_count_date"] = [(as_of + pd.DateOffset(months=int(m))).date() for m in months]
    plan["physical_count"] = np.nan
    return plan.sort_values(["abc", "item_code"]).reset_index(drop=True)


# ---------------------------------------------------------------- dashboard
def period_label(period, freq):
    if freq == "M":
        return period.strftime("%b %Y")
    year = period.end_time.year if freq == "Y-MAR" else period.qyear
    fy = f"FY{year - 1}-{year % 100:02d}"
    return fy if freq == "Y-MAR" else f"Q{period.quarter} {fy}"


def movement(ledger, freq):
    """Stock roll-forward at cost: opening + additions - deletions = closing."""
    rows = ledger.copy()
    change = rows.groupby("item_code")["balance_value"].diff().fillna(rows["balance_value"])
    rows["loaded"] = change.where(rows["type"] == "opening", 0)
    rows["additions"] = change.where(rows["type"] == "purchase", 0)
    rows["deletions"] = rows["issue_cost"]
    rows["period"] = rows["date"].dt.to_period(freq)
    table = rows.groupby("period")[["loaded", "additions", "deletions"]].sum()
    table = table.reindex(pd.period_range(rows["period"].min(), rows["period"].max(),
                                          freq=freq), fill_value=0)
    closing = (table["loaded"] + table["additions"] - table["deletions"]).cumsum()
    previous = closing.shift(1)
    table["opening"] = previous.fillna(0) + table["loaded"]
    table["closing"] = closing
    table["variance"] = closing - previous
    table["variance_pct"] = table["variance"] / previous.replace(0, np.nan) * 100
    start, end = ledger["date"].min(), ledger["date"].max()
    table["period_status"] = ["Part period" if p.start_time < start or p.end_time.normalize() > end
                              else "Full" for p in table.index]
    table.insert(0, "period", [period_label(p, freq) for p in table.index])
    return table[["period", "period_status", "opening", "additions", "deletions", "closing",
                  "variance", "variance_pct"]].reset_index(drop=True)


def category_movement(ledger, items, freq, label):
    """Roll-forward of one period for each inventory category."""
    rows = []
    for category in CATEGORIES:
        codes = items.loc[items["category"] == category, "item_code"]
        part = ledger[ledger["item_code"].isin(codes)]
        row = {"category": category, "opening": 0, "additions": 0, "deletions": 0, "closing": 0}
        if not part.empty:
            table = movement(part, freq)
            match = table[table["period"] == label]
            if not match.empty:
                row.update(match.iloc[0][["opening", "additions", "deletions", "closing"]])
            elif pd.Period(part["date"].max(), freq) < pd.Period(ledger["date"].max(), freq):
                last = table.iloc[-1]           # no activity since: balance carries forward
                if label in movement(ledger, freq)["period"].tail(
                        len(pd.period_range(part["date"].max(), ledger["date"].max(),
                                            freq=freq)) - 1).values:
                    row.update(opening=last["closing"], closing=last["closing"])
        rows.append(row)
    total = pd.DataFrame(rows)[["opening", "additions", "deletions", "closing"]].sum()
    rows.append({"category": "Total", **total})
    return pd.DataFrame(rows)


def profit_report(items, ledger, years):
    """Gross profit of finished goods for the chosen financial years."""
    years_of = ledger["date"].dt.to_period("Y-MAR").map(lambda p: period_label(p, "Y-MAR"))
    sales = ledger[(ledger["type"] == "issue") & (ledger["kind"] == "sale") & years_of.isin(years)]
    standard = items.set_index("item_code")["selling_price"]
    unit = sales["sale_price"].fillna(sales["item_code"].map(standard))
    totals = sales.assign(revenue=sales["quantity"] * unit).groupby("item_code")[
        ["quantity", "revenue", "issue_cost"]].sum()
    out = items[items["category"] == "Finished goods"].set_index("item_code")[["item_name"]]
    out = out.join(totals).fillna(0)
    out["gross_profit"] = out["revenue"] - out["issue_cost"]
    out["margin_pct"] = out["gross_profit"] / out["revenue"].replace(0, np.nan) * 100
    out["average_price"] = out["revenue"] / out["quantity"].replace(0, np.nan)
    out = out.rename(columns={"quantity": "quantity_sold", "issue_cost": "cost_of_goods_sold"})
    return out.sort_values("gross_profit", ascending=False).reset_index()


def stock_status(controls, report):
    """Ordering levels and the reasons an item needs attention."""
    out = controls.merge(report[["item_code", "carrying_value", "write_down"]], on="item_code")
    out["minimum_level"] = out["safety_stock"]
    out["reorder_level"] = out["reorder_point"]
    out["maximum_level"] = out["safety_stock"] + out["eoq"]
    out["maximum_level"] = out[["maximum_level", "reorder_level"]].max(axis=1)
    qty = out["closing_qty"]
    out["status"] = np.select(
        [qty < out["minimum_level"], qty <= out["reorder_level"], qty > out["maximum_level"]],
        ["Below minimum", "Order now", "Above maximum"], "Within range")
    out["suggested_order_qty"] = np.ceil(out["eoq"]).where(qty <= out["reorder_level"], 0)
    checks = [(qty <= out["reorder_level"], "At or below reorder level"),
              (out["fsn"] == "Non-moving", "Non-moving"),
              (out["fsn"] == "Slow", "Slow-moving"),
              (out["days_of_stock"] > 90, "Over 90 days of stock"),
              (out["write_down"] > 0.5, "NRV below cost")]
    out["concern"] = [", ".join(text for flag, text in checks if flag.iloc[i])
                      for i in range(len(out))]
    return out


# ---------------------------------------------------------------- self test
def self_test():
    txns = pd.DataFrame([["2026-01-01", "X", "opening", 100, 10],
                         ["2026-01-02", "X", "purchase", 200, 12],
                         ["2026-01-03", "X", "issue", 150, np.nan]], columns=TXN_COLS)
    txns["date"] = pd.to_datetime(txns["date"])
    results = []
    for method, expected_cogs, expected_stock in (("FIFO", 1600, 1800),
                                                  ("Weighted average", 1700, 1700)):
        ledger = value_stock(txns, method)
        cogs, stock = ledger["issue_cost"].sum(), ledger["balance_value"].iloc[-1]
        results.append((method, expected_cogs, round(cogs, 2), expected_stock, round(stock, 2),
                        bool(np.isclose(cogs, expected_cogs) and np.isclose(stock, expected_stock))))
    return pd.DataFrame(results, columns=["method", "expected_cogs", "actual_cogs",
                                          "expected_closing", "actual_closing", "passed"])


# ---------------------------------------------------------------- screen
LABELS = {"abc": "ABC class", "fsn": "Movement", "eoq": "EOQ", "FIFO": "FIFO",
          "variance_pct": "Variance %", "margin_pct": "Margin %"}
MENU = [("A. Inventory holding report", ["Inventory holding report"]),
        ("B. CFO dashboard", ["1. Inventory walkthrough", "2. Variance analysis",
                              "3. ABC analysis", "4. Best performing inventory",
                              "5. Concerning stock", "6. Ordering level",
                              "7. Slow, non-moving, fast"]),
        ("C. Check points", ["Reorder point", "EOQ", "Just in time view",
                             "Cycle counting schedule"]),
        ("D. Input data", ["Material: add, edit, delete", "Purchase invoice", "Sales invoice",
                           "Wastage", "Others", "Tally import"]),
        ("Reference", ["Valuation: FIFO vs weighted average", "Data and test"])]


def show(frame, money=(), decimals=()):
    view = frame.copy()
    for col in money:
        view[col] = view[col].map(inr)
    for col in decimals:
        view[col] = view[col].round(1)
    view.columns = [LABELS.get(c, c.replace("_", " ").capitalize()) for c in view.columns]
    st.dataframe(view, hide_index=True, width="stretch")


def choose(label, options, key, index=0):
    return st.radio(label, options, index=index, horizontal=True, key=key)


def page_holding(d):
    category = choose("Inventory category", ["All"] + CATEGORIES, "holding_cat")
    report = d["report"]
    summary = report.groupby("category")[["closing_qty", "cost_value", "write_down",
                                          "carrying_value"]].sum()
    summary.insert(0, "items", report.groupby("category").size())
    summary = summary.reindex(CATEGORIES, fill_value=0)
    total = summary["carrying_value"].sum()
    summary["share_pct"] = summary["carrying_value"] / (total or 1) * 100
    cards = st.columns(4)
    for card, name in zip(cards, CATEGORIES):
        card.metric(name, inr(summary.loc[name, "carrying_value"]))
    st.caption(f"Total holding: {inr(total)}, at the lower of cost and NRV.")
    picked = summary if category == "All" else summary.loc[[category]]
    show(picked.reset_index(), money=["cost_value", "write_down", "carrying_value"],
         decimals=["share_pct"])
    st.subheader("Item details")
    detail = report if category == "All" else report[report["category"] == category]
    show(detail[["item_code", "item_name", "category", "closing_qty", "cost_value",
                 "write_down", "carrying_value"]],
         money=["cost_value", "write_down", "carrying_value"])


def page_walkthrough(d):
    a, b, c, e = st.columns(4)
    a.metric("Inventory value", inr(d["report"]["carrying_value"].sum()))
    b.metric("Turnover (times a year)", f"{d['turnover']:.1f}")
    c.metric("Days of inventory", f"{365 / d['turnover']:.0f}" if d["turnover"] else "-")
    e.metric("Items to reorder", int((d["controls"]["reorder_now"] == "Yes").sum()))
    kind = choose("Period type", list(PERIODS), "walk_kind")
    freq = PERIODS[kind]
    table = movement(d["ledger"], freq)
    label = st.selectbox("Period", table["period"].tolist()[::-1], key=f"walk_{freq}")
    by_category = category_movement(d["ledger"], d["items"], freq, label)
    money = ["opening", "additions", "deletions", "closing"]
    st.subheader(f"Opening to closing by category: {label}")
    show(by_category, money=money)
    st.caption("At cost, before NRV write-down. Additions = receipts, including receipts into "
               "work in progress. Deletions = issues at " + d["method"] + " cost. "
               "Work in progress balance is the 'Work in progress' row.")
    total = by_category.iloc[-1]
    fig = go.Figure(go.Waterfall(
        x=["Opening", "Additions", "Deletions", "Closing"],
        measure=["absolute", "relative", "relative", "total"],
        y=[total["opening"], total["additions"], -total["deletions"], total["closing"]]))
    fig.update_layout(title="Inventory walkthrough (₹)")
    st.plotly_chart(fig, width="stretch")
    st.subheader("All periods")
    show(table[["period", "period_status"] + money], money=money)


def page_variance(d):
    kind = choose("View", list(PERIODS), "var_kind")
    category = st.selectbox("Category", ["All"] + CATEGORIES, key="var_cat")
    ledger = d["ledger"]
    if category != "All":
        codes = d["items"].loc[d["items"]["category"] == category, "item_code"]
        ledger = ledger[ledger["item_code"].isin(codes)]
    if ledger.empty:
        st.info("No transactions in this category.")
        return
    table = movement(ledger, PERIODS[kind])
    money = ["opening", "additions", "deletions", "closing", "variance"]
    show(table, money=money, decimals=["variance_pct"])
    st.caption("Variance = closing stock at cost minus the previous period's closing. "
               "Year runs April to March. Treat part periods with care when comparing "
               "additions and deletions.")
    st.plotly_chart(px.bar(table.dropna(subset=["variance"]), x="period", y="variance",
                           title=f"{kind} variance in closing stock (₹)",
                           labels={"period": "Period", "variance": "Variance (₹)"}),
                    width="stretch")


def page_abc(d):
    basis = choose("Classify by", ["Value of stock held", "Annual consumption value"], "abc_basis")
    if basis == "Value of stock held":
        data = d["report"][["item_code", "item_name", "category", "carrying_value"]].rename(
            columns={"carrying_value": "value"})
    else:
        data = d["controls"][["item_code", "item_name", "category", "consumption_value"]].rename(
            columns={"consumption_value": "value"})
    data = data.assign(abc=abc_class(data["value"])).sort_values("value", ascending=False)
    total = data["value"].sum() or 1
    data["cumulative_pct"] = data["value"].cumsum() / total * 100
    summary = data.groupby("abc")["value"].agg(["size", "sum"]).reindex(["A", "B", "C"],
                                                                        fill_value=0)
    summary.columns = ["items", "value"]
    summary["share_pct"] = summary["value"] / total * 100
    show(summary.reset_index(), money=["value"], decimals=["share_pct"])
    fig = go.Figure()
    fig.add_bar(x=data["item_name"], y=data["value"], name="Value (₹)")
    fig.add_scatter(x=data["item_name"], y=data["cumulative_pct"], name="Cumulative %",
                    yaxis="y2")
    fig.update_layout(title="ABC Pareto", yaxis2=dict(overlaying="y", side="right",
                      range=[0, 105], dtick=20, showgrid=False),
                      legend=dict(orientation="h", y=1.12))
    st.plotly_chart(fig, width="stretch")
    show(data, money=["value"], decimals=["cumulative_pct"])
    st.caption("A = first 70% of value, B = next 20%, C = the rest. The cycle counting "
               "schedule uses the annual consumption basis.")


def page_best(d):
    years = movement(d["ledger"], "Y-MAR")["period"].tolist()
    picked = st.multiselect("Financial years", years, default=years[-1:], key="best_years")
    if not picked:
        st.info("Choose at least one financial year.")
        return
    table = profit_report(d["items"], d["ledger"], picked)
    if table.empty:
        st.info("There are no finished goods in the data.")
        return
    st.plotly_chart(px.bar(table, x="item_name", y="gross_profit",
                           title="Gross profit by finished good (₹)",
                           labels={"item_name": "Item", "gross_profit": "Gross profit (₹)"}),
                    width="stretch")
    show(table, money=["average_price", "cost_of_goods_sold", "revenue", "gross_profit"],
         decimals=["margin_pct"])
    st.caption("Finished goods only. Revenue = quantity × price on each sales invoice (excluding "
               "GST). A sale entered without a price uses the item's standard selling price.")


def page_concern(d):
    status = d["status"]
    flagged = status[status["concern"] != ""].sort_values("carrying_value", ascending=False)
    a, b = st.columns(2)
    a.metric("Items needing attention", len(flagged))
    b.metric("Stock value of these items", inr(flagged["carrying_value"].sum()))
    show(flagged[["item_code", "item_name", "category", "closing_qty", "carrying_value",
                  "concern"]], money=["carrying_value"])


def page_ordering(d):
    status = d["status"]
    show(status[["item_code", "item_name", "closing_qty", "minimum_level", "reorder_level",
                 "maximum_level", "status", "suggested_order_qty"]],
         decimals=["reorder_level", "maximum_level"])
    st.caption("Minimum = safety stock. Reorder level = daily demand × lead time + safety "
               "stock. Maximum = safety stock + EOQ, never below the reorder level. Suggested "
               "order = EOQ. Open purchase orders are not in the data, so check them first.")


def page_movement(d):
    status = d["status"]
    classes = ["Fast", "Slow", "Non-moving"]
    cards = st.columns(3)
    for card, name in zip(cards, classes):
        part = status[status["fsn"] == name]
        card.metric(f"{name}: {len(part)} items", inr(part["carrying_value"].sum()))
    pick = choose("Show", ["All"] + classes, "fsn_pick")
    data = status if pick == "All" else status[status["fsn"] == pick]
    show(data[["item_code", "item_name", "category", "days_since_issue", "fsn",
               "closing_qty", "carrying_value"]], money=["carrying_value"])
    st.caption("Days since last issue: Fast 0-30, Slow 31-180, Non-moving over 180 or never.")


def page_reorder(d):
    show(d["controls"][["item_code", "item_name", "daily_demand", "lead_time_days",
                        "safety_stock", "closing_qty", "reorder_point", "reorder_now"]],
         decimals=["daily_demand", "reorder_point"])
    st.caption("Reorder point = average daily demand × lead time + safety stock. "
               f"Demand is averaged over {d['days']} days.")


def page_eoq(d):
    show(d["controls"][["item_code", "item_name", "annual_demand", "ordering_cost",
                        "holding_cost_per_unit_year", "eoq"]],
         decimals=["annual_demand", "eoq"])
    st.caption("EOQ = √(2 × annual demand × ordering cost ÷ holding cost per unit per year).")


def page_jit(d):
    show(d["controls"][["item_code", "item_name", "days_of_stock", "lead_time_days",
                        "excess_above_rop"]], decimals=["days_of_stock", "excess_above_rop"])
    st.caption("Days of stock = closing quantity ÷ daily demand. "
               "Excess = closing quantity above the reorder point.")


def page_cycle(d):
    st.caption("A monthly, B quarterly, C half-yearly, from the as-of date. Enter physical "
               "counts; variance = physical count − book quantity. Export to keep them.")
    counts = st.session_state.setdefault("counts", {})
    if "cycle_editor" not in st.session_state:      # rebuild when the screen is reopened
        base = cycle_schedule(d["controls"], d["as_of"])
        base["physical_count"] = base["item_code"].map(counts).astype(float)
        st.session_state["cycle_base"] = base
    base = st.session_state["cycle_base"]

    def remember():
        for row, change in st.session_state["cycle_editor"]["edited_rows"].items():
            counts[base.loc[int(row), "item_code"]] = change.get("physical_count")

    st.data_editor(
        base, key="cycle_editor", on_change=remember, hide_index=True, width="stretch",
        disabled=[c for c in base.columns if c != "physical_count"],
        column_config={
            "item_code": "Item code", "item_name": "Item name", "abc": "ABC class",
            "closing_qty": "Book quantity", "frequency": "Frequency",
            "next_count_date": st.column_config.DateColumn("Next count date",
                                                           format="DD-MMM-YYYY"),
            "physical_count": st.column_config.NumberColumn("Physical count", min_value=0.0)})
    entered = counted_plan(d).dropna(subset=["physical_count"])
    if not entered.empty:
        st.subheader("Variances")
        show(entered[["item_code", "item_name", "closing_qty", "physical_count", "variance"]])


def counted_plan(d):
    plan = cycle_schedule(d["controls"], d["as_of"])
    plan["physical_count"] = plan["item_code"].map(st.session_state.get("counts", {})).astype(float)
    plan["variance"] = plan["physical_count"] - plan["closing_qty"]
    return plan


def comparison(reports):
    keys = {"Closing stock at cost": "cost_value", "Cost of issues": "cogs",
            "Gross profit (finished goods)": "gross_profit", "Wastage cost": "wastage_cost",
            "NRV write-down": "write_down",
            "Closing stock (lower of cost and NRV)": "carrying_value"}
    table = pd.DataFrame(
        [(label, reports["FIFO"][k].sum(), reports["Weighted average"][k].sum())
         for label, k in keys.items()], columns=["measure", "FIFO", "Weighted average"])
    table["difference"] = table["FIFO"] - table["Weighted average"]
    return table


def page_valuation(d):
    show(comparison(d["reports"]), money=["FIFO", "Weighted average", "difference"])
    st.caption("Difference = FIFO minus weighted average. NRV = selling price − cost to sell. "
               "Confirm the NRV treatment of raw materials and stores with your auditor.")


def page_data(d):
    st.subheader("Items")
    st.dataframe(d["items"], hide_index=True, width="stretch")
    st.subheader("Transactions")
    st.dataframe(d["txns"], hide_index=True, width="stretch",
                 column_config={"date": st.column_config.DateColumn(format="DD-MMM-YYYY")})
    st.subheader("Valuation method test")
    st.caption("Opening 100 units at ₹10, purchase 200 at ₹12, issue 150.")
    st.dataframe(self_test(), hide_index=True, width="stretch")


# ---------------------------------------------------------------- data entry
WASTAGE_REASONS = ["Scrap / process loss", "Damaged in handling", "Expired / deteriorated",
                   "Rejected in quality check", "Theft / missing", "Other"]
OTHER_ENTRIES = {  # label: (type, kind)
    "Issue to production / consumption": ("issue", "consumption"),
    "Return to supplier": ("issue", "return to supplier"),
    "Stock count shortage (loss)": ("issue", "stock loss"),
    "Stock count excess (gain)": ("purchase", "stock gain"),
    "Production receipt (finished goods / WIP)": ("purchase", "production receipt"),
    "Opening balance": ("opening", "opening")}


def save_store(items, txns):
    try:
        DATA_FILE.write_bytes(to_excel({"Items": items, "Transactions": txns}))
        st.session_state["save_error"] = ""
    except OSError as exc:
        st.session_state["save_error"] = f"Could not save to {DATA_FILE.name}: {exc}"


def commit(items, txns):
    """Validate and keep the data. Raises ValueError and keeps the old data if invalid."""
    items, txns = validate(items, txns)
    st.session_state.update(items=items, txns=txns, is_sample=False)
    st.session_state["fv"] = st.session_state.get("fv", 0) + 1   # resets the entry forms
    st.session_state.pop("cycle_editor", None)
    save_store(items, txns)


def flash(message):
    st.session_state["flash"] = message
    st.rerun()


def fv():
    return st.session_state.get("fv", 0)


def labels_for(items):
    return {r.item_code: f"{r.item_code} · {r.item_name}" for r in items.itertuples()}


def add_entry(d, row, message):
    """Append one transaction, then save and refresh. Shows the error if it is invalid."""
    try:
        new = pd.DataFrame([row])
        commit(d["items"], pd.concat([d["txns"], new], ignore_index=True))
    except ValueError as exc:
        st.error(str(exc))
        return
    flash(message)


def entries_panel(d, kinds, key, title="Saved entries"):
    st.subheader(title)
    names = d["items"].set_index("item_code")["item_name"]
    view = d["txns"][d["txns"]["kind"].isin(kinds)].copy()
    if view.empty:
        st.caption("No entries yet.")
        return
    view = view.sort_values("date", ascending=False, kind="stable").head(100)
    view.insert(0, "entry_no", view.index)
    view.insert(4, "item_name", view["item_code"].map(names))
    view = view.drop(columns="type")
    for col in view.columns:               # hide columns that are empty
        if view[col].isna().all() or (view[col].astype(str) == "").all():
            view = view.drop(columns=col)
    st.dataframe(view.rename(columns=lambda c: LABELS.get(c, c.replace("_", " ").capitalize())),
                 hide_index=True, width="stretch",
                 column_config={"Date": st.column_config.DateColumn(format="DD-MMM-YYYY")})
    pick = st.selectbox("Delete an entry", view["entry_no"].tolist(), key=f"del_pick_{key}_{fv()}",
                        format_func=lambda n: f"No. {n}: {view.loc[n, 'date']:%d-%b-%Y} · "
                                              f"{view.loc[n, 'item_code']} · {view.loc[n, 'kind']}"
                                              f" · {view.loc[n, 'quantity']:g}")
    if st.button("Delete this entry", key=f"del_btn_{key}_{fv()}"):
        try:
            commit(d["items"], d["txns"].drop(index=pick))
        except ValueError as exc:
            st.error(f"Cannot delete: {exc}")
        else:
            flash(f"Entry {pick} deleted.")


def stock_expander(d, only=None):
    table = d["controls"][["item_code", "item_name", "category", "closing_qty"]]
    if only is not None:
        table = table[table["category"] == only]
    with st.expander("Current stock quantities"):
        show(table.rename(columns={"closing_qty": "stock_in_hand"}))


def next_code(items):
    nums = pd.to_numeric(items["item_code"].str.extract(r"(\d+)$")[0], errors="coerce")
    return f"ITM{int(nums.max()) + 1 if nums.notna().any() else 1:03d}"


# ---------------------------------------------------------------- bulk upload
def read_table(file):
    """Read an uploaded Excel or CSV file into a frame with tidy column names."""
    try:
        frame = pd.read_csv(file) if file.name.lower().endswith(".csv") else pd.read_excel(file)
    except Exception as exc:
        raise ValueError(f"Could not read the file: {exc}")
    frame.columns = [str(c).strip().lower().replace(" ", "_") for c in frame.columns]
    return frame.dropna(how="all")


def cell_num(row, col, default=None):
    value = pd.to_numeric(row.get(col), errors="coerce")
    if pd.isna(value):
        if default is None:
            raise ValueError(f"{col} is missing or not a number")
        return default
    return float(value)


def cell_text(row, col):
    value = row.get(col)
    return "" if pd.isna(value) else str(value).strip()


def cell_date(row, col="date"):
    value = pd.to_datetime(row.get(col), errors="coerce")
    if pd.isna(value):
        raise ValueError(f"{col} is missing or not a valid date")
    return value


def collect_rows(frame, builder):
    """Run builder on each row. Every problem is reported with its Excel row number."""
    built, errors = [], []
    for position, row in frame.iterrows():
        try:
            built.append(builder(row))
        except (ValueError, KeyError) as exc:
            errors.append(f"Row {position + 2}: {exc}")
    if errors:
        more = f"\n...and {len(errors) - 10} more" if len(errors) > 10 else ""
        raise ValueError("Nothing was imported.\n" + "\n".join(errors[:10]) + more)
    return built


def need_columns(frame, columns):
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ValueError("Missing columns: " + ", ".join(missing))
    if frame.empty:
        raise ValueError("The file has no rows.")


def known_item(row, d, category=None):
    code = cell_text(row, "item_code")
    match = d["items"][d["items"]["item_code"] == code]
    if match.empty:
        raise ValueError(f"unknown item_code '{code}'")
    if category and match.iloc[0]["category"] != category:
        raise ValueError(f"{code} is not in the {category} category")
    return code


def import_purchases(frame, d):
    need_columns(frame, ["date", "item_code", "quantity", "rate_excl_gst"])

    def build(r):
        qty, rate = cell_num(r, "quantity"), cell_num(r, "rate_excl_gst")
        if qty <= 0 or rate <= 0:
            raise ValueError("quantity and rate_excl_gst must be above zero")
        recoverable = cell_text(r, "gst_recoverable").lower() not in ("no", "n", "false", "0")
        gst = cell_num(r, "gst_percent", 0.0)
        unit = rate + cell_num(r, "freight_other", 0.0) / qty + (0 if recoverable else rate * gst / 100)
        return dict(date=cell_date(r), item_code=known_item(r, d), type="purchase", quantity=qty,
                    unit_cost=unit, kind="purchase", ref_no=cell_text(r, "invoice_no"),
                    party=cell_text(r, "supplier"))
    return d["items"], pd.DataFrame(collect_rows(frame, build))


def import_sales(frame, d):
    need_columns(frame, ["date", "item_code", "quantity"])

    def build(r):
        qty = cell_num(r, "quantity")
        if qty <= 0:
            raise ValueError("quantity must be above zero")
        return dict(date=cell_date(r), item_code=known_item(r, d, "Finished goods"), type="issue",
                    quantity=qty, kind="sale", sale_price=cell_num(r, "selling_price", np.nan),
                    ref_no=cell_text(r, "invoice_no"), party=cell_text(r, "customer"))
    return d["items"], pd.DataFrame(collect_rows(frame, build))


def import_wastage(frame, d):
    need_columns(frame, ["date", "item_code", "quantity"])

    def build(r):
        qty = cell_num(r, "quantity")
        if qty <= 0:
            raise ValueError("quantity must be above zero")
        return dict(date=cell_date(r), item_code=known_item(r, d), type="issue", quantity=qty,
                    kind="wastage", reason=cell_text(r, "reason") or "Other",
                    remarks=cell_text(r, "remarks"))
    return d["items"], pd.DataFrame(collect_rows(frame, build))


def import_others(frame, d):
    need_columns(frame, ["date", "entry_type", "item_code", "quantity"])
    lookup = {k.lower(): v for k, v in OTHER_ENTRIES.items()}

    def build(r):
        label = cell_text(r, "entry_type").lower()
        if label not in lookup:
            raise ValueError("entry_type must be one of: " + "; ".join(OTHER_ENTRIES))
        kind_type, kind = lookup[label]
        qty = cell_num(r, "quantity")
        if qty <= 0:
            raise ValueError("quantity must be above zero")
        row = dict(date=cell_date(r), item_code=known_item(r, d), type=kind_type, quantity=qty,
                   kind=kind, ref_no=cell_text(r, "reference"), remarks=cell_text(r, "remarks"))
        if kind_type != "issue":
            cost = cell_num(r, "unit_cost")
            if cost <= 0:
                raise ValueError("unit_cost must be above zero")
            row["unit_cost"] = cost
        return row
    return d["items"], pd.DataFrame(collect_rows(frame, build))


def import_materials(frame, d):
    need_columns(frame, ITEM_COLS[:3] + ["selling_price"])
    existing = set(d["items"]["item_code"])
    defaults = {"lead_time_days": 7, "safety_stock": 0, "ordering_cost": 500,
                "holding_cost_per_unit_year": 1, "cost_to_sell_per_unit": 0}

    def build(r):
        code = cell_text(r, "item_code")
        if not code or not cell_text(r, "item_name"):
            raise ValueError("item_code and item_name are required")
        if code in existing:
            raise ValueError(f"item_code {code} already exists")
        category = CATEGORY_ALIASES.get(cell_text(r, "category").lower())
        if category is None:
            raise ValueError("category must be one of " + ", ".join(CATEGORIES))
        item = dict(item_code=code, item_name=cell_text(r, "item_name"), category=category,
                    selling_price=cell_num(r, "selling_price"))
        item.update({k: cell_num(r, k, v) for k, v in defaults.items()})
        opening = None
        if cell_num(r, "opening_quantity", 0.0) > 0:
            opening = dict(date=cell_date(r, "opening_date"), item_code=code, type="opening",
                           quantity=cell_num(r, "opening_quantity"), kind="opening",
                           unit_cost=cell_num(r, "opening_unit_cost"))
        return item, opening

    built = collect_rows(frame, build)
    new_items = pd.DataFrame([b[0] for b in built])[ITEM_COLS]
    codes = new_items["item_code"]
    if codes.duplicated().any():
        raise ValueError("Nothing was imported.\nDuplicate item_code in the file.")
    openings = [b[1] for b in built if b[1]]
    txns = pd.DataFrame(openings)
    return pd.concat([d["items"], new_items], ignore_index=True), txns


def upload_box(d, key, noun, importer, columns, example):
    """Expander with a template download and an Import button for one input page."""
    v = fv()
    with st.expander(f"Upload {noun} from an Excel or CSV file"):
        st.caption("Download the template, fill it in, then upload it. The whole file is checked "
                   "first and nothing is saved if any row has a problem. Some columns, such as "
                   "freight or selling price, can be left blank.")
        st.download_button("Download template", to_excel({"Template": pd.DataFrame(
            [example], columns=columns)}), f"{key}_template.xlsx", key=f"tpl_{key}_{v}")
        file = st.file_uploader("Choose a file", type=["xlsx", "csv"], key=f"up_{key}_{v}")
        if file is not None and st.button("Import file", key=f"imp_{key}_{v}"):
            try:
                frame = read_table(file)
                items, new = importer(frame, d)
                txns = d["txns"] if new.empty else pd.concat([d["txns"], new], ignore_index=True)
                commit(items, txns)
            except ValueError as exc:
                st.error(str(exc))
            else:
                flash(f"Imported {len(frame)} row(s) from {file.name}.")


def first_code(d, category=None):
    items = d["items"] if category is None else d["items"][d["items"]["category"] == category]
    return items["item_code"].iloc[0] if len(items) else "ITM001"


def page_materials(d):
    items, txns, v = d["items"], d["txns"], fv()
    labels = labels_for(items)
    st.caption(f"Changes are saved automatically to {DATA_FILE.name}, next to the app.")
    upload_box(d, "materials", "materials", import_materials,
               ITEM_COLS + ["opening_quantity", "opening_unit_cost", "opening_date"],
               ["ITM100", "Sample Item", "Raw material", 7, 10, 500, 2, 120, 0, 100, 90,
                dt.date.today().isoformat()])
    add_tab, edit_tab, delete_tab = st.tabs(["Add material", "Edit material", "Delete material"])

    with add_tab:
        with st.form(f"add_item_{v}"):
            c1, c2, c3 = st.columns(3)
            code = c1.text_input("Item code", next_code(items), key=f"a_code_{v}")
            name = c2.text_input("Item name", key=f"a_name_{v}")
            category = c3.selectbox("Category", CATEGORIES, key=f"a_cat_{v}")
            c4, c5, c6 = st.columns(3)
            lead = c4.number_input("Lead time (days)", 0, 365, 7, 1, key=f"a_lead_{v}")
            safety = c5.number_input("Safety stock", 0.0, value=0.0, step=1.0, key=f"a_safe_{v}")
            order_cost = c6.number_input("Ordering cost per order (₹)", 0.0, value=500.0,
                                         step=50.0, key=f"a_oc_{v}")
            c7, c8, c9 = st.columns(3)
            holding = c7.number_input("Holding cost per unit per year (₹)", 0.01, value=1.0,
                                      key=f"a_hc_{v}")
            price = c8.number_input("Selling price per unit (₹)", 0.01, value=1.0, key=f"a_sp_{v}",
                                    help="Used for net realisable value. A very low price "
                                         "writes the stock down.")
            sell_cost = c9.number_input("Cost to sell per unit (₹)", 0.0, value=0.0,
                                        key=f"a_cs_{v}")
            st.markdown("**Opening stock (optional)**")
            c10, c11, c12 = st.columns(3)
            open_qty = c10.number_input("Opening quantity", 0.0, value=0.0, step=1.0,
                                        key=f"a_oq_{v}")
            open_cost = c11.number_input("Opening cost per unit (₹)", 0.0, value=0.0,
                                         key=f"a_oc2_{v}")
            open_date = c12.date_input("Opening date", dt.date.today(), key=f"a_od_{v}")
            saved = st.form_submit_button("Add material")
        if saved:
            code = code.strip()
            try:
                if not code or not name.strip():
                    raise ValueError("Item code and item name are required.")
                if code in set(items["item_code"]):
                    raise ValueError(f"Item code {code} already exists.")
                if open_qty > 0 and open_cost <= 0:
                    raise ValueError("Enter the opening cost per unit.")
                row = dict(item_code=code, item_name=name.strip(), category=category,
                           lead_time_days=lead, safety_stock=safety, ordering_cost=order_cost,
                           holding_cost_per_unit_year=holding, selling_price=price,
                           cost_to_sell_per_unit=sell_cost)
                new_items = pd.concat([items, pd.DataFrame([row])], ignore_index=True)
                new_txns = txns
                if open_qty > 0:
                    opening = dict(date=pd.Timestamp(open_date), item_code=code, type="opening",
                                   quantity=open_qty, unit_cost=open_cost, kind="opening")
                    new_txns = pd.concat([txns, pd.DataFrame([opening])], ignore_index=True)
                commit(new_items, new_txns)
            except ValueError as exc:
                st.error(str(exc))
            else:
                flash(f"Material {code} added.")

    with edit_tab:
        code = st.selectbox("Material to edit", items["item_code"].tolist(),
                            format_func=labels.get, key=f"e_sel_{v}")
        row = items.set_index("item_code").loc[code]
        k = f"{code}_{v}"
        with st.form(f"edit_item_{k}"):
            c1, c2 = st.columns(2)
            name = c1.text_input("Item name", row["item_name"], key=f"e_name_{k}")
            category = c2.selectbox("Category", CATEGORIES, CATEGORIES.index(row["category"]),
                                    key=f"e_cat_{k}")
            c4, c5, c6 = st.columns(3)
            lead = c4.number_input("Lead time (days)", 0, 365, int(row["lead_time_days"]), 1,
                                   key=f"e_lead_{k}")
            safety = c5.number_input("Safety stock", 0.0, value=float(row["safety_stock"]),
                                     step=1.0, key=f"e_safe_{k}")
            order_cost = c6.number_input("Ordering cost per order (₹)", 0.0,
                                         value=float(row["ordering_cost"]), key=f"e_oc_{k}")
            c7, c8, c9 = st.columns(3)
            holding = c7.number_input("Holding cost per unit per year (₹)", 0.01,
                                      value=max(float(row["holding_cost_per_unit_year"]), 0.01),
                                      key=f"e_hc_{k}")
            price = c8.number_input("Selling price per unit (₹)", 0.0,
                                    value=float(row["selling_price"]), key=f"e_sp_{k}")
            sell_cost = c9.number_input("Cost to sell per unit (₹)", 0.0,
                                        value=float(row["cost_to_sell_per_unit"]), key=f"e_cs_{k}")
            saved = st.form_submit_button("Save changes")
        if saved:
            try:
                if not name.strip():
                    raise ValueError("Item name is required.")
                changed = items.copy()
                changed.loc[changed["item_code"] == code, ITEM_COLS[1:]] = [
                    name.strip(), category, lead, safety, order_cost, holding, price, sell_cost]
                commit(changed, txns)
            except ValueError as exc:
                st.error(str(exc))
            else:
                flash(f"Material {code} updated.")

    with delete_tab:
        code = st.selectbox("Material to delete", items["item_code"].tolist(),
                            format_func=labels.get, key=f"x_sel_{v}")
        count = int((txns["item_code"] == code).sum())
        if count:
            st.warning(f"{labels[code]} has {count} stock entries. Deleting the material also "
                       "deletes all of them.")
        sure = st.checkbox("Yes, delete this material" + (" and its entries" if count else ""),
                           key=f"x_ok_{code}_{v}")
        if st.button("Delete material", disabled=not sure, key=f"x_btn_{v}"):
            try:
                commit(items[items["item_code"] != code], txns[txns["item_code"] != code])
            except ValueError as exc:
                st.error(f"Cannot delete: {exc}")
            else:
                flash(f"Material {code} deleted.")

    st.subheader("All materials")
    show(items)


def page_purchase(d):
    items, v = d["items"], fv()
    labels = labels_for(items)
    st.caption("One line per entry. For an invoice with several materials, enter each line with "
               "the same invoice number.")
    upload_box(d, "purchases", "purchase invoices", import_purchases,
               ["date", "invoice_no", "supplier", "item_code", "quantity", "rate_excl_gst",
                "gst_percent", "freight_other", "gst_recoverable"],
               [dt.date.today().isoformat(), "PI-001", "ABC Metals", first_code(d), 100, 950, 18,
                0, "Yes"])
    with st.form(f"purchase_{v}"):
        c1, c2, c3 = st.columns(3)
        date = c1.date_input("Invoice date", dt.date.today(), key=f"p_date_{v}")
        invoice = c2.text_input("Invoice number", key=f"p_inv_{v}")
        supplier = c3.text_input("Supplier", key=f"p_sup_{v}")
        code = st.selectbox("Material", items["item_code"].tolist(), format_func=labels.get,
                            key=f"p_item_{v}")
        c4, c5, c6 = st.columns(3)
        qty = c4.number_input("Quantity", 0.0, value=0.0, step=1.0, key=f"p_qty_{v}")
        rate = c5.number_input("Rate per unit (₹, excluding GST)", 0.0, value=0.0,
                               key=f"p_rate_{v}")
        gst = c6.selectbox("GST rate %", [0, 5, 12, 18, 28], 3, key=f"p_gst_{v}")
        c7, c8 = st.columns(2)
        extra = c7.number_input("Freight and other charges for this line (₹)", 0.0, value=0.0,
                                key=f"p_extra_{v}")
        recoverable = c8.checkbox("GST is recoverable (input tax credit)", True, key=f"p_rec_{v}")
        saved = st.form_submit_button("Save purchase")
    if saved:
        if qty <= 0 or rate <= 0:
            st.error("Quantity and rate must be above zero.")
        else:
            unit_cost = rate + extra / qty + (0 if recoverable else rate * gst / 100)
            add_entry(d, dict(date=pd.Timestamp(date), item_code=code, type="purchase",
                              quantity=qty, unit_cost=unit_cost, kind="purchase",
                              ref_no=invoice, party=supplier),
                      f"Purchase saved: {qty:g} × {labels[code]} at {inr(unit_cost, 2)} per unit "
                      "(cost excluding recoverable GST).")
    stock_expander(d)
    entries_panel(d, ["purchase"], "purchase", "Purchase entries")


def page_sales(d):
    items, v = d["items"], fv()
    goods = items[items["category"] == "Finished goods"]
    if goods.empty:
        st.info("Add a material in the Finished goods category first.")
        return
    labels = labels_for(goods)
    st.caption("Sales are recorded for finished goods. The cost of the goods sold comes from "
               "the valuation method you have selected, so profit is not typed in.")
    upload_box(d, "sales", "sales invoices", import_sales,
               ["date", "invoice_no", "customer", "item_code", "quantity", "selling_price"],
               [dt.date.today().isoformat(), "SI-001", "XYZ Traders",
                first_code(d, "Finished goods"), 5, ""])
    with st.form(f"sales_{v}"):
        c1, c2, c3 = st.columns(3)
        date = c1.date_input("Invoice date", dt.date.today(), key=f"s_date_{v}")
        invoice = c2.text_input("Invoice number", key=f"s_inv_{v}")
        customer = c3.text_input("Customer", key=f"s_cust_{v}")
        code = st.selectbox("Finished good", goods["item_code"].tolist(), format_func=labels.get,
                            key=f"s_item_{v}")
        c4, c5 = st.columns(2)
        qty = c4.number_input("Quantity", 0.0, value=0.0, step=1.0, key=f"s_qty_{v}")
        price = c5.number_input("Selling price per unit (₹, excluding GST)", 0.0, value=0.0,
                                key=f"s_price_{v}",
                                help="Leave at 0 to use the item's standard selling price.")
        saved = st.form_submit_button("Save sale")
    if saved:
        standard = float(goods.set_index("item_code").loc[code, "selling_price"])
        used = price if price > 0 else standard
        if qty <= 0:
            st.error("Quantity must be above zero.")
        else:
            add_entry(d, dict(date=pd.Timestamp(date), item_code=code, type="issue",
                              quantity=qty, kind="sale", sale_price=used, ref_no=invoice,
                              party=customer),
                      f"Sale saved: {qty:g} × {labels[code]} at {inr(used, 2)}. "
                      f"Revenue {inr(qty * used)} excluding GST.")
    stock_expander(d, "Finished goods")
    entries_panel(d, ["sale"], "sales", "Sales entries")


def page_wastage(d):
    items, v = d["items"], fv()
    labels = labels_for(items)
    upload_box(d, "wastage", "wastage", import_wastage,
               ["date", "item_code", "quantity", "reason", "remarks"],
               [dt.date.today().isoformat(), first_code(d), 2, WASTAGE_REASONS[0], ""])
    with st.form(f"waste_{v}"):
        c1, c2 = st.columns(2)
        date = c1.date_input("Date", dt.date.today(), key=f"w_date_{v}")
        code = c2.selectbox("Material", items["item_code"].tolist(), format_func=labels.get,
                            key=f"w_item_{v}")
        c3, c4 = st.columns(2)
        qty = c3.number_input("Quantity wasted", 0.0, value=0.0, step=1.0, key=f"w_qty_{v}")
        reason = c4.selectbox("Reason", WASTAGE_REASONS, key=f"w_reason_{v}")
        remarks = st.text_input("Remarks", key=f"w_rem_{v}")
        saved = st.form_submit_button("Save wastage")
    if saved:
        if qty <= 0:
            st.error("Quantity must be above zero.")
        else:
            add_entry(d, dict(date=pd.Timestamp(date), item_code=code, type="issue", quantity=qty,
                              kind="wastage", reason=reason, remarks=remarks),
                      f"Wastage saved: {qty:g} × {labels[code]} ({reason}).")
    waste = d["ledger"][d["ledger"]["kind"] == "wastage"]
    total_issues = d["ledger"].loc[d["ledger"]["type"] == "issue", "issue_cost"].sum()
    a, b, c = st.columns(3)
    a.metric("Wastage cost", inr(waste["issue_cost"].sum()))
    b.metric("Wastage entries", len(waste))
    c.metric("Share of all issues at cost",
             f"{waste['issue_cost'].sum() / total_issues * 100:.2f}%" if total_issues else "-")
    if not waste.empty:
        by_reason = waste.groupby("reason")["issue_cost"].sum().sort_values(ascending=False)
        st.plotly_chart(px.bar(by_reason.reset_index(), x="reason", y="issue_cost",
                               title="Wastage cost by reason (₹)",
                               labels={"reason": "Reason", "issue_cost": "Cost (₹)"}),
                        width="stretch")
        names = d["items"].set_index("item_code")["item_name"]
        by_item = waste.groupby("item_code")[["quantity", "issue_cost"]].sum().reset_index()
        by_item.insert(1, "item_name", by_item["item_code"].map(names))
        show(by_item.sort_values("issue_cost", ascending=False), money=["issue_cost"])
        st.caption(f"Wastage is valued at {d['method']} cost and is included in deletions.")
    stock_expander(d)
    entries_panel(d, ["wastage"], "wastage", "Wastage entries")


def page_others(d):
    items, v = d["items"], fv()
    labels = labels_for(items)
    upload_box(d, "others", "other entries", import_others,
               ["date", "entry_type", "item_code", "quantity", "unit_cost", "reference", "remarks"],
               [dt.date.today().isoformat(), "Issue to production / consumption", first_code(d),
                3, "", "", ""])
    st.caption("entry_type must be one of: " + "; ".join(OTHER_ENTRIES) +
               ". unit_cost is needed only for stock count excess and opening balance.")
    choice = st.selectbox("Type of entry", list(OTHER_ENTRIES), key=f"o_type_{v}")
    kind_type, kind = OTHER_ENTRIES[choice]
    with st.form(f"other_{v}_{choice}"):
        c1, c2, c3 = st.columns(3)
        date = c1.date_input("Date", dt.date.today(), key=f"o_date_{v}_{choice}")
        code = c2.selectbox("Material", items["item_code"].tolist(), format_func=labels.get,
                            key=f"o_item_{v}_{choice}")
        qty = c3.number_input("Quantity", 0.0, value=0.0, step=1.0, key=f"o_qty_{v}_{choice}")
        cost = 0.0
        if kind_type != "issue":
            cost = st.number_input("Cost per unit (₹, excluding recoverable GST)", 0.0, value=0.0,
                                   key=f"o_cost_{v}_{choice}")
        c4, c5 = st.columns(2)
        ref = c4.text_input("Reference (document number)", key=f"o_ref_{v}_{choice}")
        remarks = c5.text_input("Remarks", key=f"o_rem_{v}_{choice}")
        saved = st.form_submit_button("Save entry")
    if saved:
        if qty <= 0:
            st.error("Quantity must be above zero.")
        elif kind_type != "issue" and cost <= 0:
            st.error("Enter the cost per unit.")
        else:
            row = dict(date=pd.Timestamp(date), item_code=code, type=kind_type, quantity=qty,
                       kind=kind, ref_no=ref, remarks=remarks)
            if kind_type != "issue":
                row["unit_cost"] = cost
            add_entry(d, row, f"{choice} saved: {qty:g} × {labels[code]}.")
    st.caption("Consumption, returns and stock count losses reduce stock at cost and count as "
               "deletions. Stock count excess, production receipts and opening balances add stock.")
    stock_expander(d)
    entries_panel(d, ["consumption", "return to supplier", "stock loss", "stock gain",
                   "production receipt", "opening"],
                  "others", "Other entries")


# ---------------------------------------------------------------- Tally import
GROUP_WORDS = [(("raw",), "Raw material"), (("wip", "work in", "semi"), "Work in progress"),
               (("finished", "fg", "product"), "Finished goods"),
               (("store", "spare", "consumable", "packing", "tool"), "Stores & spares")]
TALLY_COLUMN_GUESS = {
    "date": ["date"], "vtype": ["voucher type", "vch type", "vchtype", "voucher_type"],
    "vno": ["voucher no", "vch no", "voucher number", "vchno", "voucher no."],
    "party": ["party", "party name", "particulars", "ledger"],
    "item": ["stock item", "item name", "name of item", "item"],
    "qty": ["billed quantity", "quantity", "qty", "actual quantity"],
    "rate": ["rate"], "amount": ["amount", "value", "taxable value"]}


def tally_number(value):
    """Number from Tally text such as '100 Nos', '950.00/Nos' or '1,23,456.50 Dr'."""
    if isinstance(value, (int, float, np.number)):
        return float(value)
    match = re.search(r"-?\d[\d,]*\.?\d*|-?\.\d+", "" if value is None else str(value))
    return float(match.group().replace(",", "")) if match else np.nan


def xml_text(element, tag):
    child = element.find(tag)
    return (child.text or "").strip() if child is not None else ""


def parse_tally_xml(raw):
    """Read stock item masters and vouchers from a Tally XML export (UTF-8 or UTF-16)."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16", errors="ignore")
    else:
        text = raw.decode("utf-8-sig", errors="ignore")
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)
    text = re.sub(r"&#(\d+);", lambda m: "" if int(m.group(1)) < 32 and int(m.group(1)) not in
                  (9, 10, 13) else m.group(0), text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"This does not look like a valid XML file: {exc}")
    masters, vouchers = [], []
    for el in root.iter():
        tag = el.tag.upper()
        if tag == "STOCKITEM":
            name = (el.get("NAME") or xml_text(el, "NAME")
                    or xml_text(el, "LANGUAGENAME.LIST/NAME.LIST/NAME")).strip()
            if not name:
                continue
            masters.append(dict(name=name, group=xml_text(el, "PARENT"),
                                qty=tally_number(xml_text(el, "OPENINGBALANCE")),
                                value=tally_number(xml_text(el, "OPENINGVALUE")),
                                rate=tally_number(xml_text(el, "OPENINGRATE"))))
        elif tag == "VOUCHER":
            lines = []
            for entry in el.iter():
                etag = entry.tag.upper()
                if not etag.startswith(("ALLINVENTORYENTRIES", "INVENTORYENTRIES")):
                    continue
                name = xml_text(entry, "STOCKITEMNAME")
                if not name:
                    continue
                direction = ("in" if etag.startswith("INVENTORYENTRIESIN") else
                             "out" if etag.startswith("INVENTORYENTRIESOUT") else None)
                qty = tally_number(xml_text(entry, "ACTUALQTY") or xml_text(entry, "BILLEDQTY"))
                lines.append(dict(name=name, qty=qty, amount=tally_number(xml_text(entry, "AMOUNT")),
                                  rate=tally_number(xml_text(entry, "RATE")), direction=direction))
            vtype = xml_text(el, "VOUCHERTYPENAME") or (el.get("VCHTYPE") or "").strip()
            vouchers.append(dict(
                vtype=vtype, date=pd.to_datetime(xml_text(el, "DATE"), format="%Y%m%d",
                                                 errors="coerce"),
                vno=xml_text(el, "VOUCHERNUMBER"),
                party=xml_text(el, "PARTYLEDGERNAME") or xml_text(el, "PARTYNAME"),
                skip=("cancelled or optional voucher"
                      if "yes" in (xml_text(el, "ISCANCELLED") + xml_text(el, "ISOPTIONAL")).lower()
                      else ""), lines=lines))
    if not masters and not vouchers:
        raise ValueError("No stock items or vouchers were found in this XML file.")
    return masters, vouchers


def flat_vouchers(frame, mapping, default_vtype, dayfirst=True):
    """One voucher per row from a flat Excel or CSV table."""
    dates = (frame[mapping["date"]] if mapping["date"] else pd.Series(pd.NaT, index=frame.index))
    dates = pd.to_datetime(dates, errors="coerce", dayfirst=dayfirst)
    pick = lambda key: frame[mapping[key]] if mapping[key] else pd.Series(np.nan, index=frame.index)
    vouchers = []
    for i in frame.index:
        vtype = pick("vtype")[i]
        vouchers.append(dict(
            vtype=default_vtype if pd.isna(vtype) or not str(vtype).strip() else str(vtype).strip(),
            date=dates[i], vno="" if pd.isna(pick("vno")[i]) else str(pick("vno")[i]).strip(),
            party="" if pd.isna(pick("party")[i]) else str(pick("party")[i]).strip(), skip="",
            lines=[dict(name="" if pd.isna(pick("item")[i]) else str(pick("item")[i]).strip(),
                        qty=tally_number(pick("qty")[i]), amount=tally_number(pick("amount")[i]),
                        rate=tally_number(pick("rate")[i]), direction=None)]))
    return [], vouchers


def classify_voucher(vtype, direction):
    """Map a Tally voucher type to (type, kind), or (None, reason) when not imported."""
    v = vtype.lower()
    if "opening" in v:
        return "opening", "opening"
    if "order" in v:
        return None, "order, not a stock movement"
    if "purchase" in v:
        return "purchase", "purchase"
    if "sales" in v:
        return "issue", "sale"
    if "debit note" in v:
        return "issue", "return to supplier"
    if "stock journal" in v or "manufactur" in v:
        if direction == "out":
            return "issue", "consumption"
        if direction == "in":
            return "purchase", "production receipt"
        return None, "stock journal direction not found"
    if "credit note" in v:
        return None, "credit note (sales return) not imported, enter it under Others if needed"
    return None, "voucher type not used for stock"


def guess_category(group, default, sold):
    low = group.lower()
    for words, category in GROUP_WORDS:
        if any(w in low for w in words):
            return category
    return "Finished goods" if sold else default


def tally_plan(masters, vouchers, d, default_category, opening_date=None):
    """Turn parsed Tally data into new items and transactions, plus a summary table."""
    items, txns = d["items"], d["txns"]
    known = {str(n).strip().lower(): c for c, n in zip(items["item_code"], items["item_name"])}
    imported, skipped = Counter(), {}
    lines = []

    def skip(vtype, reason, count=1):
        skipped.setdefault(vtype or "(no voucher type)", Counter())[reason] += count

    for v in vouchers:
        if v["skip"]:
            skip(v["vtype"], v["skip"], max(len(v["lines"]), 1))
            continue
        for e in v["lines"]:
            kind_type, kind = classify_voucher(v["vtype"] or "", e["direction"])
            if kind_type is None:
                skip(v["vtype"], kind)
                continue
            qty = abs(e["qty"]) if not pd.isna(e["qty"]) else 0
            if not e["name"] or qty <= 0:
                skip(v["vtype"], "missing item name or quantity")
                continue
            if pd.isna(v["date"]) and kind_type != "opening":
                skip(v["vtype"], "missing or invalid date")
                continue
            amount = abs(e["amount"]) if not pd.isna(e["amount"]) else 0
            rate = abs(e["rate"]) if not pd.isna(e["rate"]) else 0
            unit = amount / qty if amount > 0 else rate
            if kind_type != "issue" and unit <= 0:
                skip(v["vtype"], "no amount or rate, so no cost")
                continue
            lines.append(dict(vtype=v["vtype"], date=v["date"], name=e["name"].strip(), type=kind_type,
                              kind=kind, qty=qty, unit=unit, vno=v["vno"], party=v["party"]))
    group_of = {m["name"].strip(): m["group"] for m in masters}
    for m in masters:
        qty = abs(m["qty"]) if not pd.isna(m["qty"]) else 0
        if qty <= 0:
            continue
        value = abs(m["value"]) if not pd.isna(m["value"]) else 0
        rate = abs(m["rate"]) if not pd.isna(m["rate"]) else 0
        unit = value / qty if value > 0 else rate
        if unit <= 0:
            skip("Stock item opening balance", "no opening value or rate")
            continue
        lines.append(dict(vtype="Stock item opening balance", date=pd.NaT, name=m["name"].strip(),
                          type="opening", kind="opening", qty=qty, unit=unit, vno="", party=""))
    valid_dates = [x["date"] for x in lines if not pd.isna(x["date"])]
    opening_date = pd.Timestamp(opening_date) if opening_date is not None else (
        min(valid_dates) if valid_dates else pd.Timestamp.today().normalize())
    for x in lines:
        if pd.isna(x["date"]):
            x["date"] = opening_date

    sold = {x["name"] for x in lines if x["kind"] == "sale"}
    names = list(dict.fromkeys([x["name"] for x in lines] + [m["name"].strip() for m in masters]))
    new_rows, codes = [], dict(known)
    number = int(next_code(items)[3:])
    for name in names:
        if name.lower() in known:
            continue
        mine = sorted([x for x in lines if x["name"] == name], key=lambda x: x["date"])
        sales = [x["unit"] for x in mine if x["kind"] == "sale" and x["unit"] > 0]
        costs = [x["unit"] for x in mine if x["type"] != "issue" and x["unit"] > 0]
        cost = costs[-1] if costs else 1.0
        price = sales[-1] if sales else cost
        code = f"ITM{number:03d}"
        number += 1
        codes[name.lower()] = code
        new_rows.append(dict(
            item_code=code, item_name=name, category=guess_category(group_of.get(name, ""),
                                                                    default_category, name in sold),
            lead_time_days=7, safety_stock=0, ordering_cost=500,
            holding_cost_per_unit_year=max(round(cost * 0.2, 2), 0.01),
            selling_price=round(price, 2), cost_to_sell_per_unit=0))
    new_items = pd.DataFrame(new_rows, columns=ITEM_COLS)

    have = {(r.date.normalize(), r.item_code, r.type, r.kind, round(float(r.quantity), 4), r.ref_no)
            for r in txns.itertuples()}
    has_opening = set(txns.loc[txns["type"] == "opening", "item_code"])
    out = []
    for x in lines:
        code = codes[x["name"].lower()]
        key = (x["date"].normalize(), code, x["type"], x["kind"], round(x["qty"], 4), x["vno"])
        if (x["type"] == "opening" and code in has_opening) or key in have:
            skip(x["vtype"], "already in StockSense")
            continue
        if x["type"] == "opening":
            has_opening.add(code)
        imported[x["vtype"]] += 1
        out.append(dict(date=x["date"], item_code=code, type=x["type"], quantity=x["qty"],
                        unit_cost=x["unit"] if x["type"] != "issue" else np.nan, kind=x["kind"],
                        sale_price=x["unit"] if x["kind"] == "sale" and x["unit"] > 0 else np.nan,
                        ref_no=x["vno"], party=x["party"], remarks="Imported from Tally"))
    new_txns = pd.DataFrame(out)
    rows = []
    for vtype in dict.fromkeys(list(imported) + list(skipped)):
        why = "; ".join(f"{n} × {r}" for r, n in skipped.get(vtype, Counter()).items())
        rows.append({"voucher type": vtype or "(no voucher type)",
                     "lines imported": imported.get(vtype, 0),
                     "lines skipped": sum(skipped.get(vtype, Counter()).values()), "why skipped": why})
    return dict(items=new_items, txns=new_txns, summary=pd.DataFrame(rows),
                opening_date=opening_date)


def show_tally_plan(plan, d, key):
    new_items, new_txns = plan["items"], plan["txns"]
    st.markdown("**Preview. Nothing is saved until you press Import.**")
    a, b, c = st.columns(3)
    a.metric("Stock entries to import", len(new_txns))
    b.metric("New materials", len(new_items))
    c.metric("Lines skipped", int(plan["summary"]["lines skipped"].sum()) if len(plan["summary"]) else 0)
    if len(plan["summary"]):
        st.dataframe(plan["summary"], hide_index=True, width="stretch")
    if new_items.empty and new_txns.empty:
        st.warning("There is nothing new to import from this file.")
        return
    if not new_items.empty:
        with st.expander("New materials that will be created"):
            show(new_items)
            st.caption("Tally does not hold lead time, safety stock, ordering cost or holding "
                       "cost, so defaults are used: 7 days, 0, ₹500 and 20% of cost. Selling price "
                       "is the last sale rate, else the last purchase cost. Update them under "
                       "Material: add, edit, delete.")
    if st.button("Import into StockSense", key=f"tally_go_{key}_{fv()}"):
        try:
            txns = d["txns"] if new_txns.empty else pd.concat([d["txns"], new_txns], ignore_index=True)
            commit(pd.concat([d["items"], new_items], ignore_index=True), txns)
        except ValueError as exc:
            st.error(str(exc))
            if "Negative stock" in str(exc):
                st.info("Tally allows stock to go negative, StockSense does not. Add the missing "
                        "purchase or opening stock for that item, or correct the date, then "
                        "import again.")
        else:
            flash(f"Imported {len(new_txns)} stock entries and {len(new_items)} new materials "
                  "from Tally.")


def pick_columns(columns):
    options = ["(none)"] + list(columns)
    lower = {str(c).strip().lower(): c for c in columns}
    chosen = {}
    labels = {"date": "Date", "vtype": "Voucher type", "vno": "Voucher number", "party": "Party",
              "item": "Stock item", "qty": "Quantity", "rate": "Rate", "amount": "Amount"}
    cols = st.columns(4)
    for i, (key, label) in enumerate(labels.items()):
        guess = next((lower[g] for g in TALLY_COLUMN_GUESS[key] if g in lower), None) or next(
            (lower[c] for c in lower for g in TALLY_COLUMN_GUESS[key] if g in c), None)
        pick = cols[i % 4].selectbox(label, options, options.index(guess) if guess else 0,
                                     key=f"tally_col_{key}_{fv()}")
        chosen[key] = None if pick == "(none)" else pick
    return chosen


def page_tally(d):
    st.caption("Bring stock items, purchases, sales and stock journals from Tally into StockSense. "
               "The cost of each entry is taken from the stock line amount, which excludes GST.")
    c1, c2 = st.columns(2)
    category = c1.selectbox("Category for items Tally does not classify", CATEGORIES,
                            key=f"tally_cat_{fv()}",
                            help="Items with sales are made Finished goods. Tally group names "
                                 "containing raw, wip, finished, store, spare or packing are matched.")
    use_first = c2.checkbox("Opening balances dated on the earliest voucher in the file", True,
                            key=f"tally_first_{fv()}")
    opening = None if use_first else c2.date_input("Opening balance date", dt.date.today(),
                                                   key=f"tally_od_{fv()}")
    xml_tab, flat_tab, help_tab = st.tabs(["Tally XML export", "Excel or CSV export",
                                           "How to export from Tally"])
    with xml_tab:
        file = st.file_uploader("Tally XML file", type=["xml"], key=f"tally_xml_{fv()}")
        if file is not None:
            try:
                masters, vouchers = parse_tally_xml(file.getvalue())
                plan = tally_plan(masters, vouchers, d, category, opening)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.caption(f"Read {len(masters)} stock items and {len(vouchers)} vouchers. "
                           f"Opening balances dated {plan['opening_date']:%d-%b-%Y}.")
                show_tally_plan(plan, d, "xml")
    with flat_tab:
        st.caption("Use a flat table with one row per stock item line, for example an item-wise "
                   "voucher register exported to Excel. Dates are read day first.")
        file = st.file_uploader("Excel or CSV file", type=["xlsx", "xls", "csv"],
                                key=f"tally_flat_{fv()}")
        header = st.number_input("Header row number", 1, 50, 1, key=f"tally_head_{fv()}")
        if file is not None:
            try:
                frame = (pd.read_csv(file, header=int(header) - 1) if file.name.lower().endswith(".csv")
                         else pd.read_excel(file, header=int(header) - 1)).dropna(how="all")
                frame.columns = [str(c).strip() for c in frame.columns]
            except Exception as exc:
                st.error(f"Could not read the file: {exc}")
            else:
                st.dataframe(frame.head(5), hide_index=True, width="stretch")
                mapping = pick_columns(frame.columns)
                default_type = st.selectbox(
                    "Voucher type to use when a row has none", ["Purchase", "Sales", "Debit Note",
                                                                "Opening balance"],
                    key=f"tally_vt_{fv()}")
                if not mapping["item"] or not mapping["qty"]:
                    st.warning("Choose the Stock item and Quantity columns.")
                else:
                    _, vouchers = flat_vouchers(frame, mapping, default_type)
                    show_tally_plan(tally_plan([], vouchers, d, category, opening), d, "flat")
    with help_tab:
        st.markdown(
            "**XML (recommended).** In Tally, open *Display More Reports → Day Book* (or the "
            "Stock Item master list), press *Alt+E* (Export), choose *XML* and save. Export the "
            "Day Book with inventory details and the Stock Items list for opening balances.\n\n"
            "**Excel.** Export an item-wise register as Excel. It needs the stock item, "
            "quantity and amount or rate on each row, and ideally the date and voucher type.\n\n"
            "**What is imported:** Purchase, Sales, Debit Note (purchase return), Stock Journal "
            "and Manufacturing Journal lines. Credit notes, orders, receipt notes, delivery notes, "
            "cancelled and optional vouchers are skipped and listed in the preview. "
            "Importing the same file again does not create duplicates.\n\n"
            "Menu names differ slightly between Tally ERP 9 and Tally Prime.")


PAGES = {"Inventory holding report": page_holding,
         "1. Inventory walkthrough": page_walkthrough, "2. Variance analysis": page_variance,
         "3. ABC analysis": page_abc, "4. Best performing inventory": page_best,
         "5. Concerning stock": page_concern, "6. Ordering level": page_ordering,
         "7. Slow, non-moving, fast": page_movement,
         "Reorder point": page_reorder, "EOQ": page_eoq, "Just in time view": page_jit,
         "Cycle counting schedule": page_cycle,
         "Material: add, edit, delete": page_materials, "Purchase invoice": page_purchase,
         "Sales invoice": page_sales, "Wastage": page_wastage, "Others": page_others,
         "Tally import": page_tally,
         "Valuation: FIFO vs weighted average": page_valuation, "Data and test": page_data}


def open_page(name):
    st.session_state["page"] = name


@st.cache_data
def sample_cached():
    return validate(*sample_data())


def use_data(items, txns, sample):
    st.session_state.update(items=items, txns=txns, is_sample=sample, counts={})
    st.session_state.pop("cycle_editor", None)


def reset_data():
    try:
        DATA_FILE.unlink(missing_ok=True)
    except OSError:
        pass
    use_data(*sample_cached(), True)


def main():
    st.set_page_config(page_title="StockSense", layout="wide",
                       initial_sidebar_state="expanded")
    current = st.session_state.setdefault("page", "Inventory holding report")
    st.session_state.setdefault("fv", 0)
    sample_items, sample_txns = sample_cached()

    with st.sidebar:
        st.markdown("## StockSense")
        st.caption("Inventory management and valuation")
        for heading, names in MENU:
            st.markdown(f"**{heading}**")
            for name in names:
                st.button(name, key=f"nav_{name}", on_click=open_page, args=(name,),
                          type="primary" if name == current else "secondary", width="stretch")
        st.divider()
        method = st.radio("Valuation method", METHODS)
        upload = st.file_uploader("Excel file (Items and Transactions sheets)", type=["xlsx"])
        st.download_button("Download sample template",
                           to_excel({"Items": sample_items, "Transactions": sample_txns}),
                           "inventory_template.xlsx")
        st.button("Reset to sample data", on_click=reset_data)

    try:
        if upload is not None and st.session_state.get("upload_id") != upload.file_id:
            items, txns = validate(*load_excel(upload))
            st.session_state["upload_id"] = upload.file_id
            use_data(items, txns, False)
            save_store(items, txns)
        elif "items" not in st.session_state:
            if DATA_FILE.exists():
                use_data(*validate(*load_excel(DATA_FILE)), False)
            else:
                use_data(sample_items, sample_txns, True)
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
    items, txns = st.session_state["items"], st.session_state["txns"]

    st.markdown("<div style='font-size:0.9rem;font-weight:700;letter-spacing:0.16em;"
                "text-transform:uppercase;color:#c8374a;margin-bottom:-0.5rem'>StockSense</div>",
                unsafe_allow_html=True)
    st.title(current)
    message = st.session_state.pop("flash", None)
    if message:
        st.success(message)
    if st.session_state.get("save_error"):
        st.warning(st.session_state["save_error"])

    ledgers = {m: value_stock(txns, m) for m in METHODS}
    reports = {m: valuation_report(items, ledgers[m]) for m in METHODS}
    report, ledger = reports[method], ledgers[method]
    controls, as_of = control_report(items, txns)
    days = (as_of - txns["date"].min()).days + 1
    average_stock = monthly_values(ledger)["stock_value"].mean()
    turnover = report["cogs"].sum() * 365 / days / average_stock if average_stock else 0
    d = dict(items=items, txns=txns, ledger=ledger, report=report, reports=reports,
             controls=controls, as_of=as_of, days=days, turnover=turnover, method=method,
             status=stock_status(controls, report))

    st.caption(f"As of {as_of:%d %b %Y} · {method} · amounts exclude recoverable GST")
    PAGES[current](d)

    status = d["status"]
    st.sidebar.download_button("Export all reports to Excel", to_excel({
        "Holding": report.round({c: 2 for c in report.select_dtypes("number")}),
        "Monthly variance": movement(ledger, "M").round(2),
        "Quarterly variance": movement(ledger, "Q-MAR").round(2),
        "Yearly variance": movement(ledger, "Y-MAR").round(2),
        "Controls and levels": status.round({c: 2 for c in status.select_dtypes("number")}),
        "Profit": profit_report(items, ledger,
                                movement(ledger, "Y-MAR")["period"].tolist()).round(2),
        "Comparison": comparison(reports).round(2),
        "Cycle count": counted_plan(d),
        "Items": items, "Transactions": txns}), "inventory_reports.xlsx")


if st.runtime.exists():
    main()
elif __name__ == "__main__":
    result = self_test()
    print(result.to_string(index=False))
    raise SystemExit(0 if result["passed"].all() else 1)
