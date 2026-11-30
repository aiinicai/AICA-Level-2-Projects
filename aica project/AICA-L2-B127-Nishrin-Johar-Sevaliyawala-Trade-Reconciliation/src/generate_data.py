"""Synthetic data generator for the GCC trade reconciliation capstone.

Creates a realistic, fully fictional week of trading for a GCC asset manager across
seven exchanges, then deliberately injects known errors into the broker and custodian
files. The injected errors are written to data/ground_truth_injected_breaks.csv so the
tests can prove the engine finds every one of them (and raises no false alarms).

No real client, security or broker data is used anywhere.
"""
import argparse
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from common import (ROOT, add_business_days, calc_fee, is_business_day, load_config,
                    to_date)

SEED = 127

PRICE_DECIMALS = {"MSX": 3, "ADX": 3, "DFM": 3, "TADAWUL": 2, "BOURSA_KW": 3, "QSE": 3, "BHB": 3}
PRICE_RANGE = {"MSX": (0.10, 1.40), "ADX": (1.0, 40.0), "DFM": (0.6, 30.0), "TADAWUL": (10.0, 120.0),
               "BOURSA_KW": (0.10, 1.20), "QSE": (1.0, 20.0), "BHB": (0.10, 1.00)}
MARKET_WEIGHT = {"TADAWUL": 25, "ADX": 15, "DFM": 15, "MSX": 15, "QSE": 12, "BOURSA_KW": 10, "BHB": 8}
SECTORS = ["Bank", "Telecom", "Energy", "Cement", "Insurance", "Utilities"]
ACCOUNTS = [("FUND-GULF-EQ", "Gulf Equity Fund"), ("FUND-INCOME", "Income Fund"),
            ("DPM-001", "Discretionary Client 001"), ("DPM-002", "Discretionary Client 002"),
            ("DPM-003", "Discretionary Client 003")]
TRADE_DATES = ["2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12",
               "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19"]
TRADES_PER_DAY = 80
FAIL_REASONS = ["Insufficient securities at counterparty", "Insufficient cash",
                "Counterparty instruction not matched", "Account restriction"]


def isin_check_digit(body):
    digits = "".join(str(int(c, 36)) for c in body)
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return str((10 - total % 10) % 10)


def make_isin(country, serial):
    body = f"{country}{serial:09d}"
    return body + isin_check_digit(body)


def build_security_master(rng, cfg):
    rows = []
    serial = 100
    for mk, mcfg in cfg["markets"].items():
        lo, hi = PRICE_RANGE[mk]
        for n in range(1, 7):
            serial += 7
            sector = SECTORS[(n - 1) % len(SECTORS)]
            rows.append({
                "market": mk, "ticker": f"{mk[:3]}{sector[:3].upper()}{n}",
                "security_name": f"Sample {sector} Co {mcfg['country']}-{n}",
                "isin": make_isin(mcfg["country"], serial), "currency": mcfg["currency"],
                "base_price": round(rng.uniform(lo, hi), PRICE_DECIMALS[mk]),
            })
    return pd.DataFrame(rows)


def other_choice(rng, items, current):
    pool = [i for i in items if i != current]
    return rng.choice(pool)


def main(out_dir=None, seed=SEED, trade_dates=None, as_of_date=None, trades_per_day=None,
         truth_path=None, err=1.0):
    """Generate one synthetic dataset.

    trade_dates / as_of_date / trades_per_day / truth_path / err let the same generator build the
    separate daily sample folders (see generate_daily_samples.py). err scales how many errors are
    injected (1.0 = the default week, 0.4 = a quiet day, 1.8 = a bad day). Defaults reproduce the
    original week exactly.
    """
    rng = random.Random(seed)
    cfg = load_config()
    if as_of_date:
        cfg["as_of_date"] = as_of_date
    TRADE_DATES = list(trade_dates) if trade_dates else list(globals()["TRADE_DATES"])
    TRADES_PER_DAY = trades_per_day or globals()["TRADES_PER_DAY"]
    out_dir = Path(out_dir) if out_dir else ROOT / "data" / "input"
    out_dir.mkdir(parents=True, exist_ok=True)
    as_of = to_date(cfg["as_of_date"])
    fx = cfg["fx_reference_per_usd"]
    markets = list(cfg["markets"])
    truth = []  # injected breaks

    secs = build_security_master(rng, cfg)
    sec_by_mk = {mk: secs[secs.market == mk].reset_index(drop=True) for mk in markets}

    # ---------------- opening positions (same at books and custodian, then perturbed) -------------
    opening = {}
    for acc, _ in ACCOUNTS:
        for idx in rng.sample(range(len(secs)), 16):
            s = secs.iloc[idx]
            opening[(acc, s["isin"])] = rng.choice(range(10, 301)) * 1000
    holdings = dict(opening)  # trade-date running holdings, to avoid shorting

    # ---------------- trades (internal books / OMS) ---------------------------------------------
    price_walk = {r["isin"]: r["base_price"] for _, r in secs.iterrows()}
    trades = []
    seq = 0
    for ds in TRADE_DATES:
        d = to_date(ds)
        open_mks = [m for m in markets if is_business_day(d, cfg["markets"][m])]
        weights = [MARKET_WEIGHT[m] for m in open_mks]
        for isin in price_walk:
            price_walk[isin] *= 1 + rng.gauss(0, 0.008)
        for _ in range(TRADES_PER_DAY):
            mk = rng.choices(open_mks, weights)[0]
            mcfg = cfg["markets"][mk]
            s = sec_by_mk[mk].iloc[rng.randrange(len(sec_by_mk[mk]))]
            acc = rng.choice(ACCOUNTS)[0]
            qty = rng.choice(range(1, 41)) * 500
            held = holdings.get((acc, s["isin"]), 0)
            side = "SELL" if (held >= qty and rng.random() < 0.45) else "BUY"
            holdings[(acc, s["isin"])] = held + (qty if side == "BUY" else -qty)
            price = round(price_walk[s["isin"]] * (1 + rng.gauss(0, 0.003)), PRICE_DECIMALS[mk])
            price = max(price, 10 ** -PRICE_DECIMALS[mk])
            gross = round(qty * price, mcfg["decimals"])
            fee = calc_fee(gross, mcfg)
            net = round(gross + fee if side == "BUY" else gross - fee, mcfg["decimals"])
            seq += 1
            trades.append({
                "trade_id": f"T-{d:%Y%m%d}-{seq:05d}", "trade_date": d.isoformat(), "market": mk,
                "broker": f"{mcfg['country']}-BRK-{rng.choice([1, 2])}", "account_code": acc,
                "ticker": s["ticker"], "isin": s["isin"], "side": side, "quantity": qty, "price": price,
                "currency": mcfg["currency"], "gross_amount": gross, "commission": fee, "net_amount": net,
                "settle_date": add_business_days(d, mcfg["settlement_days"], mcfg).isoformat(),
            })
    tr = pd.DataFrame(trades)
    tr["key"] = list(zip(tr.trade_date, tr.market, tr["isin"], tr.side, tr.account_code))
    key_counts = tr["key"].value_counts()

    # ---------------- broker confirmations with injected errors ---------------------------------
    broker_rows = []
    brk_seq = 0

    def add_conf(t, ref, fill_no, fill_cnt, **ov):
        nonlocal brk_seq
        brk_seq += 1
        mcfg = cfg["markets"][t["market"]]
        row = {"broker_ref": f"BRK-{brk_seq:06d}", "client_ref": ref, "fill_no": fill_no, "fill_count": fill_cnt,
               "trade_date": t["trade_date"], "market": t["market"], "broker": t["broker"],
               "account_code": t["account_code"], "isin": t["isin"], "side": t["side"],
               "quantity": t["quantity"], "price": t["price"], "currency": t["currency"],
               "commission": t["commission"], "settle_date": t["settle_date"]}
        row.update(ov)
        row["gross_amount"] = round(row["quantity"] * row["price"], mcfg["decimals"])
        if "net_amount" not in ov:
            sign = 1 if row["side"] == "BUY" else -1
            row["net_amount"] = round(row["gross_amount"] + sign * row["commission"], mcfg["decimals"])
        broker_rows.append(row)

    for _, t in tr.iterrows():
        mcfg = cfg["markets"][t["market"]]
        dec = mcfg["decimals"]
        unique_key = key_counts[t["key"]] == 1
        has_ref = (rng.random() < 0.88) or not unique_key
        ref = t["trade_id"] if has_ref else None
        r = rng.random()
        tid = t["trade_id"]
        base = dict(t)

        def mark(btype):
            truth.append({"recon": "TRADE_VS_BROKER", "key": tid, "expected_break": btype})

        # thresholds (cumulative)
        c = 0.0
        def hit(p):
            nonlocal c
            c += p if p >= 0.06 else p * err  # 0.07 split fills / 0.06 rounding noise are legitimate, not errors
            return r < c

        if hit(0.025):  # price mismatch
            tick = 10 ** -PRICE_DECIMALS[t["market"]]
            shift = rng.choice([3, 5, 8, 12]) * tick * rng.choice([-1, 1])
            newp = round(max(t["price"] + shift, tick), PRICE_DECIMALS[t["market"]])
            if abs(newp / t["price"] - 1) * 1e4 <= cfg["tolerances"]["price_bps"]:
                newp = round(t["price"] * 1.01, PRICE_DECIMALS[t["market"]])
            fee_b = calc_fee(round(t["quantity"] * newp, dec), mcfg)
            add_conf(base, ref, 1, 1, price=newp, commission=fee_b)
            mark("PRICE_MISMATCH")
        elif hit(0.015):  # quantity mismatch
            newq = max(500, int(round(t["quantity"] * rng.choice([0.8, 0.9, 1.1, 1.25]) / 500.0)) * 500)
            if newq == t["quantity"]:
                newq += 500
            fee_b = calc_fee(round(newq * t["price"], dec), mcfg)
            add_conf(base, ref, 1, 1, quantity=newq, commission=fee_b)
            mark("QUANTITY_MISMATCH")
        elif hit(0.02):  # fee difference
            fee_b = round(t["commission"] * rng.choice([1.25, 1.5, 0.6]) + 5 * 10 ** -dec * 1000, dec)
            # the 0.6x case can nearly cancel the offset; an injected error must exceed the fee tolerance
            if abs(fee_b - t["commission"]) / fx[t["currency"]] <= cfg["tolerances"]["fee_usd"] * 1.0001:
                fee_b = round(t["commission"] + 5 * fx[t["currency"]], dec)
            add_conf(base, ref, 1, 1, commission=fee_b)
            mark("FEE_DIFFERENCE")
        elif hit(0.015):  # missing at broker
            mark("MISSING_AT_BROKER")
        elif hit(0.015):  # settle date mismatch
            wrong = add_business_days(to_date(t["settle_date"]), 1, mcfg).isoformat()
            add_conf(base, ref, 1, 1, settle_date=wrong)
            mark("SETTLE_DATE_MISMATCH")
        elif hit(0.010) and has_ref:  # wrong security
            wrong_isin = other_choice(rng, list(sec_by_mk[t["market"]]["isin"]), t["isin"])
            add_conf(base, ref, 1, 1, isin=wrong_isin)
            mark("SECURITY_MISMATCH")
        elif hit(0.010) and has_ref:  # wrong account allocation
            wrong_acc = other_choice(rng, [a for a, _ in ACCOUNTS], t["account_code"])
            add_conf(base, ref, 1, 1, account_code=wrong_acc)
            mark("ACCOUNT_MISMATCH")
        elif hit(0.005) and has_ref:  # side flipped
            add_conf(base, ref, 1, 1, side="SELL" if t["side"] == "BUY" else "BUY")
            mark("SIDE_MISMATCH")
        elif hit(0.015) and has_ref:  # duplicate confirm
            add_conf(base, ref, 1, 1)
            add_conf(base, ref, 1, 1)
            mark("DUPLICATE_BROKER_CONFIRM")
        elif hit(0.07) and t["quantity"] >= 1500:  # legitimate split fills, same price
            n = rng.choice([2, 3])
            cuts = sorted(rng.sample(range(1, t["quantity"] // 500), n - 1))
            parts = [b - a for a, b in zip([0] + cuts, cuts + [t["quantity"] // 500])]
            for i, p in enumerate(parts, 1):
                q = p * 500
                add_conf(base, ref, i, n, quantity=q,
                         commission=round(t["commission"] * q / t["quantity"], dec), net_amount=None)
            # fix rounding on the split commission so total equals internal commission exactly
            last = len(broker_rows)
            tot = sum(rw["commission"] for rw in broker_rows[last - n:last])
            broker_rows[last - 1]["commission"] = round(broker_rows[last - 1]["commission"] + t["commission"] - tot, dec)
            for rw in broker_rows[last - n:last]:
                sign = 1 if rw["side"] == "BUY" else -1
                rw["gross_amount"] = round(rw["quantity"] * rw["price"], dec)
                rw["net_amount"] = round(rw["gross_amount"] + sign * rw["commission"], dec)
        elif hit(0.06):  # clean but with 1-unit rounding noise in the net amount
            sign = 1 if t["side"] == "BUY" else -1
            noise = rng.choice([-1, 1]) * 10 ** -dec
            add_conf(base, ref, 1, 1, net_amount=round(t["net_amount"] + noise, dec))
        else:  # perfectly clean
            add_conf(base, ref, 1, 1)

    # confirms for trades that are NOT in our books (unbooked / unknown trades at the broker)
    existing_keys = set(tr["key"])
    for i in range(max(1, round(6 * err))):
        for _ in range(50):
            mk = rng.choice(markets)
            d = rng.choice(TRADE_DATES)
            if not is_business_day(to_date(d), cfg["markets"][mk]):
                continue
            s = sec_by_mk[mk].iloc[rng.randrange(6)]
            acc = rng.choice(ACCOUNTS)[0]
            side = rng.choice(["BUY", "SELL"])
            if (d, mk, s["isin"], side, acc) in existing_keys:
                continue
            mcfg = cfg["markets"][mk]
            qty = rng.choice(range(2, 30)) * 500
            price = round(price_walk[s["isin"]] * (1 + rng.gauss(0, 0.004)), PRICE_DECIMALS[mk])
            fee = calc_fee(round(qty * price, mcfg["decimals"]), mcfg)
            fake = {"trade_date": d, "market": mk, "broker": f"{mcfg['country']}-BRK-1", "account_code": acc,
                    "isin": s["isin"], "side": side, "quantity": qty, "price": price, "currency": mcfg["currency"],
                    "commission": fee, "settle_date": add_business_days(to_date(d), mcfg["settlement_days"], mcfg).isoformat()}
            ref = None if i % 2 == 0 else f"ORD-UNKNOWN-{i:03d}"
            add_conf(fake, ref, 1, 1)
            brk_row = broker_rows[-1]
            truth.append({"recon": "TRADE_VS_BROKER", "key": brk_row["broker_ref"], "expected_break": "UNBOOKED_BROKER_TRADE"})
            existing_keys.add((d, mk, s["isin"], side, acc))
            break

    brk = pd.DataFrame(broker_rows)
    brk = brk.sample(frac=1.0, random_state=seed).reset_index(drop=True)  # shuffle like a real file

    # ---------------- custodian settlement instructions with injected errors ---------------------
    cust_rows = []
    fx_flag = {}
    for _, t in tr.iterrows():
        mcfg = cfg["markets"][t["market"]]
        dec = mcfg["decimals"]
        sd = to_date(t["settle_date"])
        due = sd <= as_of
        tid = t["trade_id"]
        row = {"instruction_ref": tid, "custodian_account": "CUST-" + t["account_code"],
               "trade_date": t["trade_date"], "market": t["market"], "isin": t["isin"], "side": t["side"],
               "quantity": t["quantity"], "contractual_settle_date": t["settle_date"],
               "actual_settle_date": t["settle_date"] if due else "", "status": "SETTLED" if due else "PENDING",
               "settle_ccy": t["currency"], "settle_amount": t["net_amount"], "custodian_fx_rate": 1.0,
               "fail_reason": ""}
        r = rng.random()
        acc_p = [0.0]

        def hit(p):
            acc_p[0] += p * err
            return r < acc_p[0]

        def mark(btype):
            truth.append({"recon": "TRADE_VS_CUSTODIAN", "key": tid, "expected_break": btype})

        fx_settled = rng.random() < 0.05 and t["currency"] != "USD"
        if hit(0.020) and due:
            row.update(status="FAILED", actual_settle_date="", fail_reason=rng.choice(FAIL_REASONS))
            mark("SETTLEMENT_FAIL")
        elif hit(0.010) and due:
            row.update(status="PENDING", actual_settle_date="")
            mark("OVERDUE_SETTLEMENT")
        elif hit(0.018) and due and add_business_days(sd, 1, mcfg) <= as_of:
            late = add_business_days(sd, rng.choice([1, 1, 2]), mcfg)
            late = min(late, as_of) if is_business_day(as_of, mcfg) else add_business_days(sd, 1, mcfg)
            row.update(actual_settle_date=late.isoformat())
            mark("LATE_SETTLEMENT")
        elif hit(0.015):
            row = None
            mark("MISSING_AT_CUSTODIAN_DUE" if due else "MISSING_AT_CUSTODIAN")
        elif hit(0.010):
            newq = t["quantity"] + rng.choice([-1, 1]) * 500
            gross = round(newq * t["price"], dec)
            net = round(gross + (1 if t["side"] == "BUY" else -1) * calc_fee(gross, mcfg), dec)
            row.update(quantity=newq, settle_amount=net)
            mark("CUSTODIAN_QTY_MISMATCH")
        elif hit(0.005):
            row.update(isin=other_choice(rng, list(sec_by_mk[t["market"]]["isin"]), t["isin"]))
            mark("CUSTODIAN_SECURITY_MISMATCH")
        elif hit(0.015):
            extra = round(max(t["net_amount"] * rng.choice([0.0008, 0.0015, 0.003]), 5 * fx[t["currency"]]), dec)
            row.update(settle_amount=round(t["net_amount"] + (extra if t["side"] == "BUY" else -extra), dec))
            mark("AMOUNT_MISMATCH")
        elif fx_settled:
            rate = fx[t["currency"]]
            if rng.random() < 0.18:
                rate = rate * (1 + rng.choice([-1, 1]) * rng.choice([0.012, 0.02]))
                mark("FX_RATE_DEVIATION")
            row.update(settle_ccy="USD", custodian_fx_rate=round(rate, 6),
                       settle_amount=round(t["net_amount"] / rate, 2))
        if row is not None:
            cust_rows.append(row)

    # settlements at the custodian that we never instructed (unexpected)
    for i in range(max(1, round(5 * err))):
        mk = rng.choice(markets)
        mcfg = cfg["markets"][mk]
        s = sec_by_mk[mk].iloc[rng.randrange(6)]
        acc = rng.choice(ACCOUNTS)[0]
        d = rng.choice(TRADE_DATES[:max(1, len(TRADE_DATES) // 2)])
        qty = rng.choice(range(2, 20)) * 500
        price = round(price_walk[s["isin"]], PRICE_DECIMALS[mk])
        gross = round(qty * price, mcfg["decimals"])
        side = rng.choice(["BUY", "SELL"])
        net = round(gross + (1 if side == "BUY" else -1) * calc_fee(gross, mcfg), mcfg["decimals"])
        sdt = add_business_days(to_date(d), 2, mcfg)
        ref = f"CUST-UNK-{i + 1:03d}"
        cust_rows.append({"instruction_ref": ref, "custodian_account": "CUST-" + acc, "trade_date": d, "market": mk,
                          "isin": s["isin"], "side": side, "quantity": qty, "contractual_settle_date": sdt.isoformat(),
                          "actual_settle_date": sdt.isoformat() if sdt <= as_of else "",
                          "status": "SETTLED" if sdt <= as_of else "PENDING", "settle_ccy": mcfg["currency"],
                          "settle_amount": net, "custodian_fx_rate": 1.0, "fail_reason": ""})
        truth.append({"recon": "TRADE_VS_CUSTODIAN", "key": ref, "expected_break": "UNEXPECTED_CUSTODIAN_SETTLEMENT"})
    cust = pd.DataFrame(cust_rows).sample(frac=1.0, random_state=seed + 1).reset_index(drop=True)

    # ---------------- positions: books vs custodian (settled basis at as_of) ---------------------
    def signed_qty(side, q):
        return q if side == "BUY" else -q

    books_pos = dict(opening)
    for _, t in tr.iterrows():
        if to_date(t["settle_date"]) <= as_of:
            k = (t["account_code"], t["isin"])
            books_pos[k] = books_pos.get(k, 0) + signed_qty(t["side"], t["quantity"])

    cust_pos = dict(opening)
    for _, c_ in cust.iterrows():
        if c_["status"] == "SETTLED" and c_["actual_settle_date"] and to_date(c_["actual_settle_date"]) <= as_of:
            k = (c_["custodian_account"].replace("CUST-", ""), c_["isin"])
            cust_pos[k] = cust_pos.get(k, 0) + signed_qty(c_["side"], c_["quantity"])

    # position-only differences (not explained by any trade): corporate actions and an opening-balance error
    pos_keys = [k for k in opening if books_pos.get(k, 0) > 20000]
    rng.shuffle(pos_keys)
    n_bonus = max(1, round(3 * err))
    for k in pos_keys[:n_bonus]:  # bonus shares credited at custodian, never booked
        bonus = int(books_pos[k] * 0.1 // 100 * 100) or 1000
        cust_pos[k] = cust_pos.get(k, 0) + bonus
        truth.append({"recon": "POSITION", "key": f"{k[0]}|{k[1]}", "expected_break": "POSITION_BREAK"})
    for k in pos_keys[n_bonus:n_bonus + 1]:  # custodian opening balance short
        cust_pos[k] = cust_pos.get(k, 0) - 5000
        truth.append({"recon": "POSITION", "key": f"{k[0]}|{k[1]}", "expected_break": "POSITION_BREAK"})

    # ---------------- cash: books vs custodian (local-currency ledgers) --------------------------
    currencies = sorted({m["currency"] for m in cfg["markets"].values()})
    opening_cash = {(acc, ccy): round(rng.uniform(15e6, 40e6) * fx[ccy], 2) for acc, _ in ACCOUNTS for ccy in currencies}
    books_cash = dict(opening_cash)
    for _, t in tr.iterrows():
        if to_date(t["settle_date"]) <= as_of:
            k = (t["account_code"], t["currency"])
            books_cash[k] += -t["net_amount"] if t["side"] == "BUY" else t["net_amount"]
    cust_cash = dict(opening_cash)
    for _, c_ in cust.iterrows():
        if c_["status"] == "SETTLED" and c_["actual_settle_date"] and to_date(c_["actual_settle_date"]) <= as_of:
            ccy = cfg["markets"][c_["market"]]["currency"]
            local = c_["settle_amount"] if c_["settle_ccy"] == ccy else c_["settle_amount"] * c_["custodian_fx_rate"]
            k = (c_["custodian_account"].replace("CUST-", ""), ccy)
            cust_cash[k] += -local if c_["side"] == "BUY" else local
    cash_keys = list(opening_cash)
    rng.shuffle(cash_keys)
    n_div = max(1, round(4 * err))
    n_chg = max(1, round(3 * err))
    for k in cash_keys[:n_div]:  # dividends received at custodian but not booked
        amt = round(rng.uniform(8000, 60000) * fx[k[1]], 2)
        cust_cash[k] += amt
        truth.append({"recon": "CASH", "key": f"{k[0]}|{k[1]}", "expected_break": "CASH_BREAK"})
    for k in cash_keys[n_div:n_div + n_chg]:  # custody / bank charges debited at custodian
        amt = round(rng.uniform(600, 4000) * fx[k[1]], 2)
        cust_cash[k] -= amt
        truth.append({"recon": "CASH", "key": f"{k[0]}|{k[1]}", "expected_break": "CASH_BREAK"})

    # ---------------- write files ---------------------------------------------------------------
    tr.drop(columns=["key"]).to_csv(out_dir / "internal_trades.csv", index=False)
    brk.drop(columns=[], errors="ignore").to_csv(out_dir / "broker_confirmations.csv", index=False)
    cust.to_csv(out_dir / "custodian_settlements.csv", index=False)
    pd.DataFrame([{"account_code": a, "isin": i, "quantity": q} for (a, i), q in sorted(books_pos.items()) if q != 0]) \
        .to_csv(out_dir / "positions_books.csv", index=False)
    pd.DataFrame([{"custodian_account": "CUST-" + a, "isin": i, "quantity": q} for (a, i), q in sorted(cust_pos.items()) if q != 0]) \
        .to_csv(out_dir / "positions_custodian.csv", index=False)
    pd.DataFrame([{"account_code": a, "currency": c, "closing_balance": round(v, 2)} for (a, c), v in sorted(books_cash.items())]) \
        .to_csv(out_dir / "cash_books.csv", index=False)
    pd.DataFrame([{"custodian_account": "CUST-" + a, "currency": c, "closing_balance": round(v, 2)} for (a, c), v in sorted(cust_cash.items())]) \
        .to_csv(out_dir / "cash_custodian.csv", index=False)
    pd.DataFrame([{"as_of_date": cfg["as_of_date"], "currency": c, "units_per_usd": r} for c, r in fx.items()]) \
        .to_csv(out_dir / "fx_rates.csv", index=False)
    secs.drop(columns=["base_price"]).to_csv(out_dir / "security_master.csv", index=False)
    truth_file = Path(truth_path) if truth_path else ROOT / "data" / "ground_truth_injected_breaks.csv"
    pd.DataFrame(truth).to_csv(truth_file, index=False)

    print(f"Generated {len(tr)} internal trades, {len(brk)} broker confirms, {len(cust)} custodian records")
    print(f"Injected {len(truth)} known breaks -> {truth_file}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate synthetic GCC reconciliation data")
    ap.add_argument("--out", default=None, help="output folder (default data/input)")
    ap.add_argument("--seed", type=int, default=SEED)
    a = ap.parse_args()
    main(a.out, a.seed)
