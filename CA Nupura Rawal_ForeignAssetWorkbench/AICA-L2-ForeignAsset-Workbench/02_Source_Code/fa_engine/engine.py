"""Schedule FA / FSI / TR / Black Money Act computation. Deterministic; Decimal arithmetic.

Rupee figures are rounded once, per reported cell, half-up to the nearest rupee.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

D0 = Decimal(0)
ACQUIRE = {"opening_lot", "vest", "espp_purchase", "buy"}
CASH_IN = {"sell", "dividend", "interest", "rent", "deposit", "transfer_in"}
CASH_OUT = {"buy", "withdrawal", "transfer_out", "fee", "property_tax", "loan_interest"}
PROPERTY_TYPES = {"rent", "property_tax"}    # "security" column holds the property id; account may be blank
ALL_TYPES = ACQUIRE | CASH_IN | CASH_OUT | {"opening_balance", "account_closed"}


def rupees(x):
    return int(Decimal(x).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def num(x):
    if x is None or str(x).strip() in ("", "nan", "None"):
        return D0
    return Decimal(str(x).replace(",", "").strip())


def as_date(x):
    return x if type(x) is date else date.fromisoformat(str(x)[:10])


def days(start, end):
    while start <= end:
        yield start
        start += timedelta(days=1)


def prev_month_end(d):
    return d.replace(day=1) - timedelta(days=1)


@dataclass
class Case:
    profile: dict                 # taxpayer, residential_status, avg_tax_rate, accounts[], securities[]
    transactions: list            # dicts: date,type,account,security,quantity,price,amount,currency,tax_withheld,lot_ref

    def normalised(self):
        out = []
        for i, t in enumerate(self.transactions):
            kind = str(t["type"]).strip().lower()
            if kind not in ALL_TYPES:
                raise ValueError(f"Row {i + 1}: unknown transaction type '{kind}'.")
            out.append(dict(
                seq=i, date=as_date(t["date"]), type=kind, account=str(t.get("account") or "").strip().replace("nan", ""),
                security=str(t.get("security") or "").strip().replace("nan", ""),
                quantity=num(t.get("quantity")), price=num(t.get("price")), amount=num(t.get("amount")),
                currency=str(t.get("currency") or "USD").strip().upper(), tax=num(t.get("tax_withheld")),
                lot_ref=str(t.get("lot_ref") or "").strip().replace("nan", "")))
        return sorted(out, key=lambda r: (r["date"], r["seq"]))


@dataclass
class Lot:
    ref: str
    security: str
    account: str
    currency: str
    acquired: date
    quantity: Decimal
    fmv: Decimal
    paid: Decimal
    sales: list = field(default_factory=list)      # (date, qty, price)

    def held_end(self, d):
        if d < self.acquired:
            return D0
        return self.quantity - sum((q for sd, q, _ in self.sales if sd <= d), D0)

    def held_during(self, d):                      # before that day's sales
        if d < self.acquired:
            return D0
        return self.quantity - sum((q for sd, q, _ in self.sales if sd < d), D0)


def build_lots(txns, method, warnings):
    lots = []
    counter = defaultdict(int)
    for t in txns:
        if t["type"] in ACQUIRE:
            counter[t["security"]] += 1
            ref = t["lot_ref"] or f"{t['security']}-{counter[t['security']]:02d}"
            paid = t["amount"] / t["quantity"] if t["type"] in ("espp_purchase", "buy") and t["amount"] else t["price"]
            lots.append(Lot(ref, t["security"], t["account"], t["currency"], t["date"], t["quantity"], t["price"], paid))
        elif t["type"] == "sell":
            left = t["quantity"]
            candidates = [l for l in lots if l.security == t["security"] and l.account == t["account"]]
            candidates.sort(key=lambda l: l.acquired)
            if method == "specified_lot_then_fifo" and t["lot_ref"]:
                candidates.sort(key=lambda l: l.ref != t["lot_ref"])
            for lot in candidates:
                take = min(left, lot.held_end(t["date"]))
                if take > 0:
                    lot.sales.append((t["date"], take, t["price"]))
                    left -= take
                if left <= 0:
                    break
            if left > 0:
                warnings.append(f"{t['date']}: sale of {t['security']} exceeds holdings by {left}. "
                                "Add the missing opening lot or purchase.")
    return lots


def cash_history(txns, warnings, no_cash=()):
    """account -> list of (date, running balance) in statement order."""
    bal, hist, currency = defaultdict(lambda: D0), defaultdict(list), {}
    for t in txns:
        a, kind = t["account"], t["type"]
        if not a or a in no_cash:          # fund folios and receipts outside foreign accounts hold no cash
            continue
        currency.setdefault(a, t["currency"])
        if t["currency"] != currency[a]:
            raise ValueError(f"Account {a} has transactions in two currencies; split it into two account ids.")
        if kind == "opening_balance":
            bal[a] = t["amount"]
        elif kind == "sell":
            bal[a] += t["amount"] - t["tax"]
        elif kind in ("dividend", "interest", "rent"):
            bal[a] += t["amount"] - t["tax"]
        elif kind in CASH_IN:
            bal[a] += t["amount"]
        elif kind == "buy":
            bal[a] -= t["amount"]
        elif kind in CASH_OUT:
            bal[a] -= t["amount"]
        else:                      # vest / espp / opening lot / closure: no broker cash movement
            continue
        if bal[a] < 0:
            warnings.append(f"{a}: cash balance turns negative on {t['date']} - check for missing rows.")
        hist[a].append((t["date"], bal[a]))
    return hist, currency


def balance_on(history, d):
    value = D0
    for when, bal in history:
        if when > d:
            break
        value = bal
    return value


def compute(case, rules, fx, prices):
    ch = rules["choices"]
    start, end = rules["periods"]["fa_start"], rules["periods"]["fa_end"]
    fy0, fy1 = rules["periods"]["fsi_start"], rules["periods"]["fsi_end"]
    warnings, txns = [], case.normalised()
    prof = case.profile
    status = prof.get("residential_status", "ROR")
    if status != "ROR":
        warnings.append(f"Residential status is {status}. Schedule FA and the s.43 penalty apply to "
                        "resident and ordinarily resident persons only; the tables are for information.")

    lots = build_lots(txns, ch["lot_method"], warnings)
    accounts = {a["id"]: a for a in prof["accounts"]}
    folios = {aid for aid, a in accounts.items() if a["table"] == "Folio"}
    hist, acct_cur = cash_history(txns, warnings, folios)
    securities = {s["id"]: s for s in prof.get("securities", [])}
    for aid in {t["account"] for t in txns if t["account"] or t["type"] not in PROPERTY_TYPES}:
        if aid not in accounts:
            raise ValueError(f"Account '{aid}' is in the transactions but not in the account master.")
    for lot in lots:
        if lot.security not in securities:
            raise ValueError(f"Security '{lot.security}' is not in the security master.")

    def cell(fc, currency, on, note=""):
        rate, rdate = fx.rate(currency, on)
        return dict(inr=rupees(fc * rate), fc=fc, currency=currency, rate=rate, rate_date=rdate,
                    required_date=on, note=note)

    def total(parts):
        """Sum (fc, date) parts; one rate if all share a date."""
        if not parts:
            return None
        inr, fc, used = D0, D0, set()
        for value, currency, on in parts:
            rate, rdate = fx.rate(currency, on)
            inr += value * rate
            fc += value
            used.add((rate, rdate, on, currency))
        if len(used) == 1:
            rate, rdate, on, currency = used.pop()
            return dict(inr=rupees(inr), fc=fc, currency=currency, rate=rate, rate_date=rdate,
                        required_date=on, note="")
        return dict(inr=rupees(inr), fc=fc, currency=parts[0][1], rate=None, rate_date=None, required_date=None,
                    note="; ".join(f"{v:f} @ {fx.rate(c, d)[0]} ({fx.rate(c, d)[1]})" for v, c, d in parts))

    def gross(items, mode):
        """items: (date, amount, currency)"""
        return total([(amt, cur, end if mode == "closing_date" else d) for d, amt, cur in items])

    def peak(series):
        """series: list of (date, fc value, currency). Returns a cell for the peak."""
        if not series:
            return None
        if ch["peak_method"] == "inr_daily_max":
            best = max(series, key=lambda s: s[1] * fx.rate(s[2], s[0])[0])
        else:
            best = max(series, key=lambda s: s[1])          # first date of the maximum
        return cell(best[1], best[2], best[0])

    def zero(currency):
        return dict(inr=0, fc=D0, currency=currency, rate=None, rate_date=None, required_date=None, note="")

    def closing_cell(fc, currency):
        return cell(fc, currency, end) if fc else zero(currency)

    def market_value(d, account, during=False):
        """Value of securities in an account, in the account currency."""
        value = D0
        for lot in lots:
            if lot.account == account:
                q = lot.held_during(d) if during else lot.held_end(d)
                if q:
                    value += q * prices.close(lot.security, d)
        return value

    def info(acc):
        code = str(acc["country_code"])
        return {"Country name": acc["country"], "Country code": code}

    # ---------------- A1 and A2 -----------------------------------------------------------
    A1, A2 = [], []
    for aid, acc in accounts.items():
        h = hist.get(aid, [])
        currency = acct_cur.get(aid, acc.get("currency", "USD"))
        opened = as_date(acc["open_date"])
        closed = [t["date"] for t in txns if t["account"] == aid and t["type"] == "account_closed"]
        closed = closed[0] if closed else None
        if acc["table"] == "Folio":        # units held directly with a fund house: Table A3 only
            continue
        if opened > end or (closed and closed < start):
            continue
        mine = [t for t in txns if t["account"] == aid and start <= t["date"] <= end]
        status_txt = "Closed" if closed and closed <= end else acc.get("status", "Active")
        row = dict(info(acc), **{
            "Name of financial institution": acc["institution"], "Address of financial institution": acc["address"],
            "ZIP code": acc["zip"], "Account number": acc["account_no"], "Status": status_txt,
            "Account opening date": opened.isoformat()})
        running = [(max(start, opened), balance_on(h, max(start, opened) - timedelta(days=1)), currency)]
        running += [(d, b, currency) for d, b in h if start <= d <= end]

        if acc["table"] == "A1":
            interest = [(t["date"], t["amount"], currency) for t in mine if t["type"] == "interest"]
            row["Peak balance during the period"] = peak(running)
            row["Closing balance"] = closing_cell(balance_on(h, end), currency)
            row["Gross interest paid/credited during the period"] = gross(interest, ch["gross_amount_rate"]) or zero(currency)
            A1.append(row)
        else:
            if ch["a2_balance_basis"] == "cash_only":
                series, closing_fc = running, balance_on(h, end)
            else:
                series = [(d, balance_on(h, d) + market_value(d, aid), currency)
                          for d in days(max(start, opened), end)]
                closing_fc = balance_on(h, end) + market_value(end, aid)
            income = [(t["date"], t["amount"], currency) for t in mine if t["type"] in ("interest", "dividend")]
            sales = [(t["date"], t["quantity"] * t["price"], currency) for t in mine if t["type"] == "sell"]
            parts = {
                "of which: Interest": gross([(t["date"], t["amount"], currency) for t in mine if t["type"] == "interest"],
                                            ch["gross_amount_rate"]),
                "of which: Dividend": gross([(t["date"], t["amount"], currency) for t in mine if t["type"] == "dividend"],
                                            ch["gross_amount_rate"]),
                "of which: Proceeds from sale/redemption": gross(sales, ch["proceeds_rate"]),
            }
            all_parts = [(amt, cur, end if ch["gross_amount_rate"] == "closing_date" else d) for d, amt, cur in income]
            all_parts += [(amt, cur, end if ch["proceeds_rate"] == "closing_date" else d) for d, amt, cur in sales]
            row["Peak balance during the period"] = peak(series)
            row["Closing balance"] = closing_cell(closing_fc, currency)
            row["Gross amount paid/credited during the period"] = total(all_parts) or zero(currency)
            row.update({k: v or zero(currency) for k, v in parts.items()})
            A2.append(row)

    # ---------------- A3 (one row per acquisition lot) -------------------------------------
    A3 = []
    dividends = [t for t in txns if t["type"] == "dividend" and start <= t["date"] <= end]
    for lot in lots:
        if lot.acquired > end or (lot.acquired < start and lot.held_end(start - timedelta(days=1)) <= 0):
            continue
        sec = securities[lot.security]
        series = []
        for d in days(max(start, lot.acquired), end):
            q = lot.held_during(d) if ch["peak_includes_same_day_sales"] else lot.held_end(d)
            if q:
                series.append((d, q * prices.close(lot.security, d), lot.currency))
        basis = lot.fmv if ch["espp_initial_value"] == "fmv" else lot.paid
        shares = []
        for t in dividends:
            if t["security"] != lot.security:
                continue
            # entitlement: shares held at the start of the payment date
            prior = t["date"] - timedelta(days=1)
            held_total = sum((l.held_end(prior) for l in lots if l.security == lot.security), D0)
            mine_q = lot.held_end(prior)
            if held_total and mine_q:
                shares.append((t["date"], t["amount"] * mine_q / held_total, lot.currency))
        sales = [(d, q * p, lot.currency) for d, q, p in lot.sales if start <= d <= end]
        closing_fc = lot.held_end(end) * prices.close(lot.security, end) if lot.held_end(end) else D0
        A3.append({
            "Country name": sec["country"], "Country code": str(sec["country_code"]),
            "Name of entity": sec["name"], "Address of entity": sec["address"], "ZIP code": sec["zip"],
            "Nature of entity": sec["nature"], "Date of acquiring the interest": lot.acquired.isoformat(),
            "Initial value of the investment": cell(lot.quantity * basis, lot.currency, lot.acquired),
            "Peak value of investment during the period": peak(series) or zero(lot.currency),
            "Closing value": closing_cell(closing_fc, lot.currency),
            "Total gross amount paid/credited with respect to the holding":
                gross(shares, ch["gross_amount_rate"]) or zero(lot.currency),
            "Total gross proceeds from sale or redemption": gross(sales, ch["proceeds_rate"]) or zero(lot.currency),
            "_lot": lot.ref, "_qty_acquired": lot.quantity, "_qty_closing": lot.held_end(end),
        })

    # ---------------- FSI / TR (financial year) --------------------------------------------
    cap_table = rules["fsi"]["treaty_cap"]
    avg_rate = num(prof.get("avg_tax_rate", "0.312"))
    lines, buckets = [], defaultdict(lambda: dict(income=D0, tax=D0, tax_capped=D0))
    for t in txns:
        if t["type"] not in ("dividend", "interest") or not fy0 <= t["date"] <= fy1:
            continue
        acc = accounts[t["account"]]
        code = str(acc["country_code"])
        income_date = prev_month_end(t["date"]) if t["type"] == "dividend" else fy1
        rate, rdate = fx.rate(t["currency"], income_date)
        t_rate, t_rdate = fx.rate(t["currency"], prev_month_end(t["date"]))
        income, tax = t["amount"] * rate, t["tax"] * t_rate
        cap = Decimal(str(cap_table.get(code, {}).get(t["type"], 1)))
        capped = min(t["tax"], t["amount"] * cap) * t_rate
        if capped < tax:
            warnings.append(f"{t['date']}: foreign tax on {t['type']} exceeds the treaty rate; excess not creditable.")
        lines.append(dict(date=t["date"].isoformat(), type=t["type"], account=t["account"], currency=t["currency"],
                          amount_fc=t["amount"], rate=rate, rate_date=rdate.isoformat(), income_inr=rupees(income),
                          tax_fc=t["tax"], tax_rate=t_rate if t["tax"] else None,
                          tax_rate_date=t_rdate.isoformat() if t["tax"] else "", tax_inr=rupees(tax)))
        b = buckets[(code, acc["country"], t["type"])]
        b["income"] += income
        b["tax"] += tax
        b["tax_capped"] += capped

    FSI, tr = [], defaultdict(lambda: dict(paid=0, relief=0, country=""))
    tin = prof.get("foreign_tin", "Passport number (if no foreign TIN)")
    for (code, country, kind), b in sorted(buckets.items()):
        income, tax_paid = rupees(b["income"]), rupees(b["tax"])
        indian = rupees(Decimal(income) * avg_rate)
        relief = min(rupees(b["tax_capped"]), indian)
        FSI.append({"Country code": code, "Country": country, "TIN": tin,
                    "Head of income": f"Other sources - {kind}", "(b) Income from outside India": income,
                    "(c) Tax paid outside India": tax_paid, "(d) Tax payable in India": indian,
                    "(e) Tax relief available": relief,
                    "(f) DTAA article": cap_table.get(code, {}).get("article", "") if relief else ""})
        tr[(code, country)]["paid"] += tax_paid
        tr[(code, country)]["relief"] += relief
    TR = [{"Country code": code, "Country": country, "TIN": tin, "Total taxes paid outside India": v["paid"],
           "Total tax relief available": v["relief"],
           "Section": rules["fsi"]["relief_section"] if v["relief"] else ""}
          for (code, country), v in sorted(tr.items())]
    # ---------------- Immovable property: Table C and house-property income ----------------
    TC, HP = [], []
    props = prof.get("properties") or []
    flag = bool(prof.get("foreign_immovable_property"))
    if flag and not props:
        raise ValueError("'Also holds property abroad' is ticked. Enter the property details in tab 2, or untick it.")
    if not flag:
        props = []
    known = {p["id"] for p in props}
    for t in txns:
        if t["type"] in PROPERTY_TYPES and t["security"] not in known:
            raise ValueError(f"A {t['type']} row refers to property '{t['security']}', which is not in the property list "
                             "(tick 'Also holds property abroad' and add it).")
    hp_buckets = defaultdict(lambda: dict(income=D0, tax=D0, country=""))
    hp_date = fy1                                   # Rule 115: last day of the previous year
    for item, p in enumerate(props, 1):
        pid, cur, code = p["id"], str(p.get("currency") or "USD").upper(), str(p["country_code"])
        bought = as_date(p["acquisition_date"])
        if bought > end:
            continue
        let_out = str(p.get("use", "Let out")).lower().startswith("let")
        mine = [t for t in txns if t["security"] == pid and t["type"] in PROPERTY_TYPES]
        for t in mine:
            if t["currency"] != cur:
                raise ValueError(f"Property {pid}: rows must be in {cur}.")
        override = num(p.get("cost_inr"))
        cost = (dict(inr=rupees(override), fc=num(p.get("cost")), currency=cur, rate=None, rate_date=None,
                     required_date=None, note="Rupee cost entered by the preparer")
                if override else cell(num(p.get("cost")), cur, bought))
        cy_rent = [(t["date"], t["amount"], cur) for t in mine if t["type"] == "rent" and start <= t["date"] <= end]

        fy_rows = [t for t in mine if fy0 <= t["date"] <= fy1]
        rent_fc = sum((t["amount"] for t in fy_rows if t["type"] == "rent"), D0)
        muni_fc = sum((t["amount"] for t in fy_rows if t["type"] == "property_tax"), D0)
        interest_fc = num(p.get("loan_interest_fy"))
        rate, rdate = fx.rate(cur, hp_date)
        if let_out:
            gross_rent, muni = rupees(rent_fc * rate), rupees(muni_fc * rate)
            nav = gross_rent - muni
            std = rupees(Decimal(nav) * Decimal("0.30")) if nav > 0 else 0
            interest = rupees(interest_fc * rate)
            income = nav - std - interest
        else:
            gross_rent = muni = nav = std = interest = income = 0
            if rent_fc:
                warnings.append(f"Property {pid} is marked self-occupied but rent rows exist. Check the usage.")
        tax_paid = D0
        for t in fy_rows:
            if t["type"] == "rent" and t["tax"]:
                tax_paid += t["tax"] * fx.rate(cur, prev_month_end(t["date"]))[0]
        HP.append({"Property": pid, "Use": "Let out" if let_out else "Self-occupied", "Currency": cur,
                   "Rent received (FY)": rent_fc, "Rate (31-03-2026)": rate, "Gross annual value (Rs)": gross_rent,
                   "Municipal tax paid (Rs)": muni, "Net annual value (Rs)": nav,
                   "Standard deduction 30% (Rs)": std, "Interest on loan (Rs)": interest,
                   "Income from house property (Rs)": income, "Foreign tax paid (Rs)": rupees(tax_paid)})
        if income < 0:
            warnings.append(f"Property {pid}: house-property loss of Rs {-income}. Set-off is restricted "
                            "(not against other heads in the new regime). Apply in the return.")
        TC.append({
            "Country name": p["country"], "Country code": code, "ZIP code": p["zip"],
            "Address of the property": p["address"], "Ownership": p.get("ownership", "Direct"),
            "Date of acquisition": bought.isoformat(), "Total investment (at cost)": cost,
            "Income derived from the property": gross(cy_rent, ch["gross_amount_rate"]) or zero(cur),
            "Nature of income": "Rent" if let_out else "No income (self-occupied)",
            "Income taxable and offered in this return (Rs)": max(income, 0),
            "Schedule where offered": "HP" if let_out else "NI", "Item number of schedule": item if let_out else "",
        })
        if let_out:
            h = hp_buckets[code]
            h["income"] += income
            h["tax"] += tax_paid
            h["country"] = p["country"]
    if props:
        warnings.append("Table C 'income derived' is for calendar year 2025; the amount offered to tax is the "
                        "FY 2025-26 house-property income. The two will not tie.")
    if sum(1 for p in props if not str(p.get("use", "Let out")).lower().startswith("let")) > 2:
        warnings.append("More than two self-occupied properties: the excess is deemed let out u/s 23(4). Not computed.")

    for code, h in sorted(hp_buckets.items()):
        income, tax_paid = max(rupees(h["income"]), 0), rupees(h["tax"])
        indian = rupees(Decimal(income) * avg_rate)
        relief = min(tax_paid, indian)
        FSI.append({"Country code": code, "Country": h["country"], "TIN": tin, "Head of income": "House property",
                    "(b) Income from outside India": income, "(c) Tax paid outside India": tax_paid,
                    "(d) Tax payable in India": indian, "(e) Tax relief available": relief,
                    "(f) DTAA article": "6" if relief and code in ("2", "971", "44", "65") else ""})
        for r in TR:
            if r["Country code"] == code:
                r["Total taxes paid outside India"] += tax_paid
                r["Total tax relief available"] += relief
                r["Section"] = rules["fsi"]["relief_section"] if r["Total tax relief available"] else ""
                break
        else:
            TR.append({"Country code": code, "Country": h["country"], "TIN": tin,
                       "Total taxes paid outside India": tax_paid, "Total tax relief available": relief,
                       "Section": rules["fsi"]["relief_section"] if relief else ""})

    sold = [t for t in txns if t["type"] == "sell" and fy0 <= t["date"] <= fy1]
    if sold:
        warnings.append(f"{len(sold)} foreign sale(s) fall in FY 2025-26. Capital gains are NOT computed here: "
                        "report them in Schedule CG (and Schedule FSI). Rule 115 uses the rate on the last day of "
                        "the month before transfer, so it will not tie to Schedule FA proceeds.")

    # ---------------- Black Money Act ------------------------------------------------------
    best, best_day = D0, None
    for d in days(start, end):
        value = D0
        for aid, acc in accounts.items():
            h = hist.get(aid, [])
            currency = acct_cur.get(aid, acc.get("currency", "USD"))
            held = balance_on(h, d) + market_value(d, aid)
            if held:
                value += held * fx.rate(currency, d)[0]
        if value > best:
            best, best_day = value, d
    sum_peaks = sum(r["Peak balance during the period"]["inr"] for r in A1)
    sum_peaks += sum(r["Peak value of investment during the period"]["inr"] for r in A3)
    for aid, acc in accounts.items():          # custodial CASH only, so shares are not counted twice
        if acc["table"] == "A2":
            vals = [b * fx.rate(acct_cur[aid], max(d, start))[0] for d, b in hist.get(aid, []) if d <= end]
            sum_peaks += rupees(max(vals, default=D0))
    limit = rules["black_money"]["threshold_inr"]
    aggregate = rupees(best)
    if aggregate > limit:
        verdict = "Relaxation NOT available"
    elif sum_peaks > limit:
        verdict = "Borderline - not available on the conservative basis"
    else:
        verdict = "Relaxation available"
    exposure = 0 if verdict == "Relaxation available" else rules["black_money"]["penalty_inr"]
    if status != "ROR":
        exposure = 0
    movable = verdict
    if TC and status == "ROR":
        warnings.append("Foreign immovable property is outside the Rs 20 lakh relaxation whatever its value.")
        exposure = rules["black_money"]["penalty_inr"]
        if verdict == "Relaxation available":
            verdict = "Relaxation available for other assets, NOT for the immovable property"
    bma = {"Highest simultaneous aggregate value (Rs)": aggregate,
           "Date of highest aggregate": best_day.isoformat() if best_day else "",
           "Conservative test: sum of individual peaks (Rs)": sum_peaks,
           "Threshold (Rs)": limit, "Status": verdict, "Status of assets other than immovable property": movable,
           "Foreign immovable property (cost, Rs)": sum(r["Total investment (at cost)"]["inr"] for r in TC),
           "Penalty exposure per assessment year (Rs)": exposure,
           "Disclosure in Schedule FA": "Mandatory irrespective of value" if status == "ROR" else "Not required"}

    return dict(taxpayer=prof["taxpayer"], A1=A1, A2=A2, A3=A3, C=TC, HP=HP, FSI=FSI, TR=TR, fsi_lines=lines, BMA=bma,
                warnings=list(dict.fromkeys(warnings)))
