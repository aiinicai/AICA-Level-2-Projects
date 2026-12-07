"""Reconciliation engine for a multi-market GCC asset manager.

Four reconciliations are run in one pass:

  1. Trades vs Broker confirmations   (front-to-middle office, trade date)
  2. Trades vs Custodian settlements  (settlement date)
  3. Positions: books vs custodian    (settled basis, only unexplained differences become breaks)
  4. Cash: books vs custodian         (same logic, per account and currency)

Matching order for 1: reference match -> key match -> unmatched. Split fills are aggregated and
checked at VWAP, true duplicates are detected on (reference, fill number), and every break is
classified, valued in USD, aged, given a severity, an owner and a suggested action.
"""
from pathlib import Path

import pandas as pd

from common import expected_settle_date, fx_tolerance_bps, load_config, to_date

SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}

ACTIONS = {
    "PRICE_MISMATCH": "Check execution price on the broker contract note vs OMS; amend the wrong side and request a corrected confirmation.",
    "QUANTITY_MISMATCH": "Confirm filled quantity with the broker; check partial fills or a cancelled/amended order; correct the books or ask for a revised confirm.",
    "SIDE_MISMATCH": "URGENT: buy/sell direction differs. Stop settlement, call the broker, and cancel and rebook the trade.",
    "SECURITY_MISMATCH": "Different ISIN on the confirm. Verify ticker/ISIN mapping and static data, ask the broker to correct.",
    "ACCOUNT_MISMATCH": "Allocation differs. Confirm the allocation with the portfolio manager and fix before settlement instructions go out.",
    "FEE_DIFFERENCE": "Compare against the agreed commission schedule and exchange/CCP fees; request a fee credit or update the rate card.",
    "SETTLE_DATE_MISMATCH": "Check the market calendar (weekends and holidays) and the broker's value date; agree one settlement date.",
    "MISSING_AT_BROKER": "No confirmation received. Chase the broker and check the order was actually executed and not rejected.",
    "UNBOOKED_BROKER_TRADE": "Broker reports a trade we do not have. Check for an unbooked order, wrong client reference or an error trade.",
    "DUPLICATE_BROKER_CONFIRM": "Duplicate confirmation. Ask the broker to cancel the duplicate so it is not settled twice.",
    "SETTLEMENT_FAIL": "Trade failed at the custodian. Get the fail reason, cure it (cash or stock), agree a new date, and track penalties or buy-in risk.",
    "OVERDUE_SETTLEMENT": "Past the settlement date and still pending. Ask the custodian for status and the counterparty for the blocking issue.",
    "LATE_SETTLEMENT": "Settled after the contractual date. Quantify any cash-opportunity cost or penalty and log it against the broker.",
    "MISSING_AT_CUSTODIAN_DUE": "Settlement is due but the custodian has no instruction. Send or re-send the instruction immediately.",
    "MISSING_AT_CUSTODIAN": "Instruction not yet at the custodian. Send it before the market cut-off.",
    "CUSTODIAN_QTY_MISMATCH": "Instruction quantity differs. Re-instruct with the correct quantity before the cut-off.",
    "CUSTODIAN_SECURITY_MISMATCH": "Instruction carries a different ISIN. Cancel and re-instruct.",
    "AMOUNT_MISMATCH": "Settlement cash differs from booked net amount. Check taxes, stamp duty and fees applied by the custodian.",
    "FX_RATE_DEVIATION": "Custodian FX rate is outside tolerance. Ask for the rate source, compare with the treasury rate, and claim the difference.",
    "UNEXPECTED_CUSTODIAN_SETTLEMENT": "Settlement we never instructed. Check for an unbooked trade, a transfer, or a wrong-account settlement and query the custodian.",
    "POSITION_BREAK": "Quantity difference not explained by any trade. Check corporate actions (bonus, split, rights), transfers and opening balances.",
    "CASH_BREAK": "Cash difference not explained by any trade. Check dividends, coupons, custody fees, bank charges and taxes not booked.",
}


# ----------------------------------------------------------------------------------------------------
# loading and helpers
# ----------------------------------------------------------------------------------------------------
def load_inputs(input_dir):
    d = Path(input_dir)
    data = {
        "internal": pd.read_csv(d / "internal_trades.csv"),
        "broker": pd.read_csv(d / "broker_confirmations.csv"),
        "custodian": pd.read_csv(d / "custodian_settlements.csv"),
        "pos_books": pd.read_csv(d / "positions_books.csv"),
        "pos_cust": pd.read_csv(d / "positions_custodian.csv"),
        "cash_books": pd.read_csv(d / "cash_books.csv"),
        "cash_cust": pd.read_csv(d / "cash_custodian.csv"),
        "fx": pd.read_csv(d / "fx_rates.csv"),
        "secmaster": pd.read_csv(d / "security_master.csv"),
    }
    for k in ("internal", "broker", "custodian"):
        for col in [c for c in data[k].columns if c.endswith("date")]:
            data[k][col] = pd.to_datetime(data[k][col], errors="coerce").dt.date
    return data


def validate_inputs(data):
    """Basic data-quality gate before matching. Raises ValueError with all issues found."""
    issues = []
    required = {
        "internal": ["trade_id", "trade_date", "market", "account_code", "isin", "side", "quantity", "price",
                     "currency", "gross_amount", "commission", "net_amount", "settle_date"],
        "broker": ["broker_ref", "client_ref", "fill_no", "trade_date", "market", "account_code", "isin", "side",
                   "quantity", "price", "commission", "net_amount", "settle_date"],
        "custodian": ["instruction_ref", "custodian_account", "isin", "side", "quantity", "contractual_settle_date",
                      "actual_settle_date", "status", "settle_ccy", "settle_amount", "custodian_fx_rate"],
    }
    for name, cols in required.items():
        missing = [c for c in cols if c not in data[name].columns]
        if missing:
            issues.append(f"{name}: missing columns {missing}")
    if not issues:
        if data["internal"]["trade_id"].duplicated().any():
            issues.append("internal: duplicate trade_id values in the books")
        for name in ("internal", "broker"):
            bad = data[name][~data[name]["side"].isin(["BUY", "SELL"])]
            if len(bad):
                issues.append(f"{name}: {len(bad)} rows with side not BUY/SELL")
        if (data["internal"]["quantity"] <= 0).any():
            issues.append("internal: non-positive quantity found")
    if issues:
        raise ValueError("Input validation failed:\n - " + "\n - ".join(issues))


def _bucket(age, cfg):
    for lo, hi, label in cfg["aging_buckets_days"]:
        if lo <= age <= hi:
            return label
    return cfg["aging_buckets_days"][-1][2]


def _severity(btype, value_usd, cfg):
    if btype in cfg["severity"]["always_high_types"]:
        return "High"
    if value_usd >= cfg["severity"]["value_usd_high"]:
        return "High"
    if value_usd >= cfg["severity"]["value_usd_medium"]:
        return "Medium"
    return "Low"


class BreakLog:
    def __init__(self, cfg, fx, as_of):
        self.cfg, self.fx, self.as_of = cfg, fx, as_of
        self.rows = []

    def usd(self, amount, ccy):
        return abs(amount) / self.fx[ccy]

    def add(self, recon, btype, key, ref_date, value_local, ccy, internal_val="", external_val="", detail="",
            trade_id="", trade_date=None, settle_date=None, market="", account="", isin="", side=""):
        value_usd = self.usd(value_local, ccy) if ccy else 0.0
        sev = _severity(btype, value_usd, self.cfg)
        age = max((self.as_of - to_date(ref_date)).days, 0) if ref_date else 0
        esc = self.cfg["escalation_rules"][sev]
        self.rows.append({
            "recon_type": recon, "break_type": btype, "key": key, "trade_id": trade_id,
            "trade_date": trade_date, "settle_date": settle_date, "market": market, "account": account,
            "isin": isin, "side": side, "currency": ccy, "value_local": round(abs(value_local), 3),
            "value_usd": round(value_usd, 2), "severity": sev, "reference_date": ref_date, "age_days": age,
            "aging_bucket": _bucket(age, self.cfg), "owner": self.cfg["owners"].get(btype, "Operations"),
            "sla_hours": esc["sla_hours"], "escalate_to": esc["escalate_to"],
            "internal_value": internal_val, "external_value": external_val, "detail": detail,
            "suggested_action": ACTIONS.get(btype, ""), "status": "OPEN",
        })

    def frame(self):
        df = pd.DataFrame(self.rows)
        if df.empty:
            return df
        df["_s"] = df["severity"].map(SEVERITY_ORDER)
        df = df.sort_values(["_s", "value_usd"], ascending=[True, False]).drop(columns="_s").reset_index(drop=True)
        df.insert(0, "break_id", [f"BRK-{i + 1:04d}" for i in range(len(df))])
        return df


# ----------------------------------------------------------------------------------------------------
# 1. trades vs broker
# ----------------------------------------------------------------------------------------------------
def _aggregate_broker(b):
    g = b.groupby("_gid", sort=False)
    agg = g.agg(
        client_ref=("client_ref", "first"), trade_date=("trade_date", "first"), market=("market", "first"),
        broker=("broker", "first"), account_code=("account_code", "first"), isin=("isin", "first"),
        side=("side", "first"), quantity=("quantity", "sum"), gross_amount=("gross_amount", "sum"),
        commission=("commission", "sum"), net_amount=("net_amount", "sum"), currency=("currency", "first"),
        settle_date=("settle_date", "first"), fills=("broker_ref", "count"),
        broker_refs=("broker_ref", lambda s: ",".join(s)),
    ).reset_index()
    agg["vwap"] = agg["gross_amount"] / agg["quantity"]
    return agg


def recon_trades_vs_broker(data, cfg, log):
    internal = data["internal"].copy()
    internal["key"] = list(zip(internal["trade_date"], internal["market"], internal["isin"], internal["side"],
                               internal["account_code"]))
    key_count = internal["key"].value_counts()
    broker = data["broker"].copy()
    broker["client_ref"] = broker["client_ref"].where(broker["client_ref"].notna(), None)
    broker["key"] = list(zip(broker["trade_date"], broker["market"], broker["isin"], broker["side"],
                             broker["account_code"]))
    ids = set(internal["trade_id"])
    broker["_ref_ok"] = broker["client_ref"].isin(ids)

    def gid(row):
        if row["_ref_ok"]:
            return "REF|" + row["client_ref"]
        if key_count.get(row["key"], 0) > 1:  # ambiguous key: never aggregate
            return "ROW|" + row["broker_ref"]
        return "KEY|" + "|".join(map(str, row["key"]))

    broker["_gid"] = broker.apply(gid, axis=1)

    # true duplicates: same group and same fill number seen more than once
    dup_mask = broker.duplicated(subset=["_gid", "fill_no"], keep="first")
    dups = broker[dup_mask]
    for _, r in dups.iterrows():
        has_ref = pd.notna(r["client_ref"]) and r["client_ref"] is not None
        log.add("TRADE_VS_BROKER", "DUPLICATE_BROKER_CONFIRM", r["client_ref"] if has_ref else r["broker_ref"],
                r["trade_date"], r["gross_amount"],
                r["currency"], "1 confirm expected", f"extra confirm {r['broker_ref']}",
                "Same reference and fill number received twice.", trade_id=r["client_ref"] if has_ref else "",
                trade_date=r["trade_date"], settle_date=r["settle_date"], market=r["market"],
                account=r["account_code"], isin=r["isin"], side=r["side"])
    groups = _aggregate_broker(broker[~dup_mask])

    by_id = internal.set_index("trade_id")
    used_internal, results = set(), []

    def compare(t, g, method):
        """Compare one internal trade (t) with one aggregated broker group (g)."""
        ccy = t["currency"]
        found = []
        common = dict(trade_id=t["trade_id"], trade_date=t["trade_date"], settle_date=t["settle_date"],
                      market=t["market"], account=t["account_code"], isin=t["isin"], side=t["side"])
        qty_tol = cfg["tolerances"]["quantity"]
        price_dev_bps = abs(g["vwap"] / t["price"] - 1) * 1e4
        fee_diff = g["commission"] - t["commission"]
        net_diff = g["net_amount"] - t["net_amount"]
        gross_usd = log.usd(t["gross_amount"], ccy)

        if g["isin"] != t["isin"]:
            found.append(("SECURITY_MISMATCH", t["gross_amount"], t["isin"], g["isin"], "Broker confirm is against a different ISIN."))
        elif g["side"] != t["side"]:
            found.append(("SIDE_MISMATCH", t["gross_amount"], t["side"], g["side"], "Buy/sell direction differs."))
        elif g["account_code"] != t["account_code"]:
            found.append(("ACCOUNT_MISMATCH", t["gross_amount"], t["account_code"], g["account_code"], "Allocated to a different account."))
        elif abs(g["quantity"] - t["quantity"]) > qty_tol:
            diff = abs(g["quantity"] - t["quantity"])
            found.append(("QUANTITY_MISMATCH", diff * t["price"], f"{t['quantity']:,}", f"{int(g['quantity']):,}",
                          f"Quantity differs by {diff:,.0f} ({'+' if g['quantity'] > t['quantity'] else '-'})."))
        elif price_dev_bps > cfg["tolerances"]["price_bps"]:
            found.append(("PRICE_MISMATCH", abs(g["gross_amount"] - t["gross_amount"]), f"{t['price']}", f"{g['vwap']:.4f}",
                          f"Price differs by {price_dev_bps:.1f} bps."))
        elif log.usd(fee_diff, ccy) > cfg["tolerances"]["fee_usd"]:
            found.append(("FEE_DIFFERENCE", abs(fee_diff), f"{t['commission']}", f"{g['commission']:.3f}",
                          f"Commission differs by {fee_diff:+.3f} {ccy}."))
        elif log.usd(net_diff, ccy) > cfg["tolerances"]["amount_usd"]:
            found.append(("AMOUNT_MISMATCH", abs(net_diff), f"{t['net_amount']}", f"{g['net_amount']:.3f}",
                          "Net amount differs with no other cause found."))
        if g["settle_date"] != t["settle_date"]:
            found.append(("SETTLE_DATE_MISMATCH", t["net_amount"], str(t["settle_date"]), str(g["settle_date"]),
                          f"Broker value date differs from the {t['market']} calendar date."))
        for btype, val, iv, ev, detail in found:
            log.add("TRADE_VS_BROKER", btype, t["trade_id"], t["trade_date"], val, ccy, iv, ev, detail, **common)
        if found:
            status = "BREAK"
        elif g["fills"] > 1:
            status = "MATCHED_SPLIT_FILLS"
        elif abs(net_diff) > 0:
            status = "MATCHED_WITHIN_TOLERANCE"
        else:
            status = "MATCHED"
        results.append({
            "trade_id": t["trade_id"], "trade_date": t["trade_date"], "market": t["market"],
            "account_code": t["account_code"], "isin": t["isin"], "side": t["side"], "quantity": t["quantity"],
            "price": t["price"], "currency": ccy, "net_amount": t["net_amount"], "broker_quantity": g["quantity"],
            "broker_vwap": round(g["vwap"], 6), "broker_net": g["net_amount"], "fills": g["fills"],
            "match_method": method, "status": status, "break_types": ", ".join(b[0] for b in found),
        })

    # pass 1: reference match
    ref_groups = groups[groups["_gid"].str.startswith("REF|")]
    for _, g in ref_groups.iterrows():
        tid = g["client_ref"]
        used_internal.add(tid)
        t = by_id.loc[tid].to_dict()
        t["trade_id"] = tid
        compare(t, g, "REFERENCE")

    # pass 2: key match for confirms without a usable reference
    rest = groups[~groups["_gid"].str.startswith("REF|")]
    open_by_key = {}
    for _, t in internal[~internal["trade_id"].isin(used_internal)].iterrows():
        open_by_key.setdefault(t["key"], []).append(t.to_dict())
    unmatched_groups = []
    for _, g in rest.iterrows():
        key = (g["trade_date"], g["market"], g["isin"], g["side"], g["account_code"])
        cands = [c for c in open_by_key.get(key, []) if c["trade_id"] not in used_internal]
        if not cands:
            unmatched_groups.append(g)
            continue
        best = min(cands, key=lambda c: (abs(c["quantity"] - g["quantity"]), abs(c["price"] - g["vwap"])))
        used_internal.add(best["trade_id"])
        compare(best, g, "KEY")

    # leftovers
    for _, t in internal[~internal["trade_id"].isin(used_internal)].iterrows():
        log.add("TRADE_VS_BROKER", "MISSING_AT_BROKER", t["trade_id"], t["trade_date"], t["gross_amount"], t["currency"],
                f"{t['side']} {t['quantity']:,} @ {t['price']}", "no confirmation",
                "No broker confirmation found by reference or by trade key.", trade_id=t["trade_id"],
                trade_date=t["trade_date"], settle_date=t["settle_date"], market=t["market"],
                account=t["account_code"], isin=t["isin"], side=t["side"])
        results.append({"trade_id": t["trade_id"], "trade_date": t["trade_date"], "market": t["market"],
                        "account_code": t["account_code"], "isin": t["isin"], "side": t["side"],
                        "quantity": t["quantity"], "price": t["price"], "currency": t["currency"],
                        "net_amount": t["net_amount"], "match_method": "NONE", "status": "BREAK",
                        "break_types": "MISSING_AT_BROKER"})
    for g in unmatched_groups:
        log.add("TRADE_VS_BROKER", "UNBOOKED_BROKER_TRADE", g["broker_refs"], g["trade_date"], g["gross_amount"],
                g["currency"], "not in books", f"{g['side']} {int(g['quantity']):,} @ {g['vwap']:.4f}",
                "Broker confirmed a trade that is not in our books.", trade_date=g["trade_date"],
                settle_date=g["settle_date"], market=g["market"], account=g["account_code"], isin=g["isin"],
                side=g["side"])
    return pd.DataFrame(results)


# ----------------------------------------------------------------------------------------------------
# 2. trades vs custodian
# ----------------------------------------------------------------------------------------------------
def recon_trades_vs_custodian(data, cfg, log, fx, as_of):
    internal = data["internal"].copy()
    cust = data["custodian"].copy()
    cust["trade_date"] = pd.to_datetime(cust["trade_date"]).dt.date
    by_ref = cust.set_index("instruction_ref", drop=False)
    results = []
    for _, t in internal.iterrows():
        ccy, tid = t["currency"], t["trade_id"]
        due = t["settle_date"] <= as_of
        common = dict(trade_id=tid, trade_date=t["trade_date"], settle_date=t["settle_date"], market=t["market"],
                      account=t["account_code"], isin=t["isin"], side=t["side"])
        found = []
        if tid not in by_ref.index:
            btype = "MISSING_AT_CUSTODIAN_DUE" if due else "MISSING_AT_CUSTODIAN"
            ref_date = t["settle_date"] if due else t["trade_date"]
            log.add("TRADE_VS_CUSTODIAN", btype, tid, ref_date, t["net_amount"], ccy, "instruction expected",
                    "no record", "No settlement instruction at the custodian.", **common)
            results.append({"trade_id": tid, "market": t["market"], "account_code": t["account_code"],
                            "settle_date": t["settle_date"], "due": due, "custodian_status": "NOT FOUND",
                            "status": "BREAK", "break_types": btype})
            continue
        c = by_ref.loc[tid]
        local_equiv = c["settle_amount"] if c["settle_ccy"] == ccy else c["settle_amount"] * c["custodian_fx_rate"]
        amt_diff = local_equiv - t["net_amount"]
        if c["isin"] != t["isin"]:
            found.append(("CUSTODIAN_SECURITY_MISMATCH", t["gross_amount"], t["isin"], c["isin"], "Instruction carries a different ISIN.", t["trade_date"]))
        elif c["quantity"] != t["quantity"]:
            found.append(("CUSTODIAN_QTY_MISMATCH", abs(c["quantity"] - t["quantity"]) * t["price"], f"{t['quantity']:,}",
                          f"{int(c['quantity']):,}", "Instruction quantity differs from the books.", t["trade_date"]))
        elif log.usd(amt_diff, ccy) > cfg["tolerances"]["amount_usd"]:
            found.append(("AMOUNT_MISMATCH", abs(amt_diff), f"{t['net_amount']}", f"{local_equiv:.3f}",
                          f"Settlement cash differs by {amt_diff:+.3f} {ccy}.", t["settle_date"] if due else t["trade_date"]))
        if c["settle_ccy"] != ccy:
            ref_rate = fx[c["settle_ccy"]] / fx[ccy] if c["settle_ccy"] != "USD" else fx[ccy]
            dev_bps = abs(c["custodian_fx_rate"] / ref_rate - 1) * 1e4
            if dev_bps > fx_tolerance_bps(ccy, cfg):
                expected_usd = t["net_amount"] / fx[ccy]
                found.append(("FX_RATE_DEVIATION", abs(c["settle_amount"] - expected_usd) * fx[ccy],
                              f"{ref_rate:.4f}", f"{c['custodian_fx_rate']:.4f}",
                              f"Custodian FX rate is {dev_bps:.0f} bps from the reference rate.", t["settle_date"]))
        if due and c["status"] == "FAILED":
            found.append(("SETTLEMENT_FAIL", t["net_amount"], "due " + str(t["settle_date"]), "FAILED",
                          f"Failed: {c['fail_reason']}.", t["settle_date"]))
        elif due and c["status"] == "PENDING":
            found.append(("OVERDUE_SETTLEMENT", t["net_amount"], "due " + str(t["settle_date"]), "PENDING",
                          "Past the settlement date, still pending.", t["settle_date"]))
        elif c["status"] == "SETTLED" and pd.notna(c["actual_settle_date"]) and c["actual_settle_date"] != "":
            actual = to_date(c["actual_settle_date"])
            if actual > t["settle_date"]:
                found.append(("LATE_SETTLEMENT", t["net_amount"], str(t["settle_date"]), str(actual),
                              f"Settled {(actual - t['settle_date']).days} calendar day(s) late.", t["settle_date"]))
        for btype, val, iv, ev, detail, rdate in found:
            log.add("TRADE_VS_CUSTODIAN", btype, tid, rdate, val, ccy, iv, ev, detail, **common)
        if found:
            status = "BREAK"
        elif c["status"] == "PENDING":
            status = "PENDING_NOT_DUE"
        else:
            status = "SETTLED_MATCHED"
        results.append({"trade_id": tid, "market": t["market"], "account_code": t["account_code"],
                        "settle_date": t["settle_date"], "due": due, "custodian_status": c["status"],
                        "status": status, "break_types": ", ".join(f[0] for f in found)})

    # custodian settlements with no matching internal trade
    for _, c in cust[~cust["instruction_ref"].isin(set(internal["trade_id"]))].iterrows():
        ccy = data["secmaster"].set_index("isin")["currency"].get(c["isin"], c["settle_ccy"])
        acc = c["custodian_account"].replace("CUST-", "")
        log.add("TRADE_VS_CUSTODIAN", "UNEXPECTED_CUSTODIAN_SETTLEMENT", c["instruction_ref"], c["trade_date"],
                c["settle_amount"], c["settle_ccy"], "no trade in books",
                f"{c['side']} {int(c['quantity']):,} {c['status']}", "Custodian holds a settlement we never booked.",
                trade_date=c["trade_date"], settle_date=c["contractual_settle_date"], market=c["market"],
                account=acc, isin=c["isin"], side=c["side"])
        results.append({"trade_id": c["instruction_ref"], "market": c["market"], "account_code": acc,
                        "settle_date": c["contractual_settle_date"], "due": True,
                        "custodian_status": c["status"], "status": "BREAK",
                        "break_types": "UNEXPECTED_CUSTODIAN_SETTLEMENT"})
    return pd.DataFrame(results)


# ----------------------------------------------------------------------------------------------------
# 3. positions and 4. cash
# ----------------------------------------------------------------------------------------------------
def _signed(side, q):
    return q if side == "BUY" else -q


def _custodian_settled(cust, as_of):
    c = cust[(cust["status"] == "SETTLED") & cust["actual_settle_date"].notna()].copy()
    c = c[c["actual_settle_date"].apply(lambda x: x != "" and to_date(x) <= as_of)]
    c["account_code"] = c["custodian_account"].str.replace("CUST-", "", regex=False)
    return c


def recon_positions(data, cfg, log, fx, as_of):
    internal, cust = data["internal"], data["custodian"]
    ib = internal[internal["settle_date"] <= as_of].copy()
    ib["sq"] = [_signed(s, q) for s, q in zip(ib["side"], ib["quantity"])]
    books_flow = ib.groupby(["account_code", "isin"])["sq"].sum()
    cs = _custodian_settled(cust, as_of)
    cs["sq"] = [_signed(s, q) for s, q in zip(cs["side"], cs["quantity"])]
    cust_flow = cs.groupby(["account_code", "isin"])["sq"].sum()

    pb = data["pos_books"].set_index(["account_code", "isin"])["quantity"]
    pc = data["pos_cust"].copy()
    pc["account_code"] = pc["custodian_account"].str.replace("CUST-", "", regex=False)
    pc = pc.set_index(["account_code", "isin"])["quantity"]
    keys = sorted(set(pb.index) | set(pc.index))
    sec = data["secmaster"].set_index("isin")
    last_price = internal.sort_values("trade_date").groupby("isin")["price"].last()
    rows = []
    for k in keys:
        b, c = float(pb.get(k, 0)), float(pc.get(k, 0))
        diff = b - c
        explained = float(books_flow.get(k, 0)) - float(cust_flow.get(k, 0))
        resid = diff - explained
        ccy = sec["currency"].get(k[1], "USD")
        status = "MATCHED"
        if abs(resid) > cfg["tolerances"]["position_quantity"]:
            status = "BREAK"
            hint = ("Custodian holds more than the books: probable corporate action (bonus/split/rights) not booked."
                    if resid < 0 else "Custodian holds less than the books: check transfers or opening balance.")
            log.add("POSITION", "POSITION_BREAK", f"{k[0]}|{k[1]}", as_of, abs(resid) * float(last_price.get(k[1], 0)), ccy,
                    f"{b:,.0f}", f"{c:,.0f}", f"Unexplained difference of {resid:+,.0f}. {hint}", account=k[0], isin=k[1],
                    market=sec["market"].get(k[1], ""))
        elif abs(diff) > 0:
            status = "EXPLAINED_BY_TRADE_BREAKS"
        rows.append({"account_code": k[0], "isin": k[1], "security": sec["security_name"].get(k[1], ""),
                     "market": sec["market"].get(k[1], ""), "books_qty": b, "custodian_qty": c,
                     "difference": diff, "explained_by_trade_breaks": explained, "unexplained": resid, "status": status})
    return pd.DataFrame(rows)


def recon_cash(data, cfg, log, fx, as_of):
    internal, cust = data["internal"], data["custodian"]
    ib = internal[internal["settle_date"] <= as_of].copy()
    ib["flow"] = [(-n if s == "BUY" else n) for s, n in zip(ib["side"], ib["net_amount"])]
    books_flow = ib.groupby(["account_code", "currency"])["flow"].sum()
    mk_ccy = {m: v["currency"] for m, v in cfg["markets"].items()}
    cs = _custodian_settled(cust, as_of)
    cs["ccy"] = cs["market"].map(mk_ccy)
    cs["local"] = [a if sc == cc else a * r for a, sc, cc, r in zip(cs["settle_amount"], cs["settle_ccy"], cs["ccy"], cs["custodian_fx_rate"])]
    cs["flow"] = [(-v if s == "BUY" else v) for s, v in zip(cs["side"], cs["local"])]
    cust_flow = cs.groupby(["account_code", "ccy"])["flow"].sum()

    cb = data["cash_books"].set_index(["account_code", "currency"])["closing_balance"]
    cc = data["cash_cust"].copy()
    cc["account_code"] = cc["custodian_account"].str.replace("CUST-", "", regex=False)
    cc = cc.set_index(["account_code", "currency"])["closing_balance"]
    rows = []
    for k in sorted(set(cb.index) | set(cc.index)):
        b, c = float(cb.get(k, 0)), float(cc.get(k, 0))
        diff = b - c
        explained = float(books_flow.get(k, 0)) - float(cust_flow.get(k, 0))
        resid = diff - explained
        status = "MATCHED"
        if log.usd(resid, k[1]) > cfg["tolerances"]["cash_usd"]:
            status = "BREAK"
            hint = ("Custodian has more cash: probable dividend, coupon or refund not booked." if resid < 0
                    else "Custodian has less cash: probable custody fee, bank charge or tax not booked.")
            log.add("CASH", "CASH_BREAK", f"{k[0]}|{k[1]}", as_of, resid, k[1], f"{b:,.2f}", f"{c:,.2f}",
                    f"Unexplained difference of {resid:+,.2f} {k[1]}. {hint}", account=k[0])
        elif log.usd(diff, k[1]) > cfg["tolerances"]["cash_usd"]:
            status = "EXPLAINED_BY_TRADE_BREAKS"
        rows.append({"account_code": k[0], "currency": k[1], "books_balance": b, "custodian_balance": c,
                     "difference": round(diff, 3), "explained_by_trade_breaks": round(explained, 3),
                     "unexplained": round(resid, 3), "status": status})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------------------------
# orchestration
# ----------------------------------------------------------------------------------------------------
def run_reconciliation(input_dir, config_path=None):
    cfg = load_config(config_path)
    data = load_inputs(input_dir)
    validate_inputs(data)
    fx_df = data["fx"]
    fx = dict(zip(fx_df["currency"], fx_df["units_per_usd"]))
    as_of = to_date(cfg["as_of_date"])
    log = BreakLog(cfg, fx, as_of)

    internal = data["internal"].copy()
    internal["expected_settle_date"] = [expected_settle_date(d, cfg["markets"][m]) for d, m in zip(internal["trade_date"], internal["market"])]
    cal_bad = internal[internal["expected_settle_date"] != internal["settle_date"]]
    data["internal"] = internal

    res = {
        "cfg": cfg, "fx": fx, "as_of": as_of, "data": data,
        "trade_broker": recon_trades_vs_broker(data, cfg, log),
        "trade_custodian": recon_trades_vs_custodian(data, cfg, log, fx, as_of),
        "positions": recon_positions(data, cfg, log, fx, as_of),
        "cash": recon_cash(data, cfg, log, fx, as_of),
        "calendar_exceptions": cal_bad,
    }
    res["breaks"] = log.frame()
    return res
