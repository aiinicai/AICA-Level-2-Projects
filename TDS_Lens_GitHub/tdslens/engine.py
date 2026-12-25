"""
engine.py - the rule engine. Plain arithmetic, no AI.

For every ledger line it works out: was TDS required, how much, was it deducted, was it
deposited in time, and what does the gap cost. Every answer carries its reason and section.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from . import law

PAN_RE = re.compile(r"^[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z]$")
INPUT_COLUMNS = ["Date", "Voucher No", "Party", "PAN", "Ledger", "Narration", "Amount",
                 "TDS Deducted", "TDS Deposit Date", "Section Quoted", "Declaration", "Certificate Rate %"]
REQUIRED = ["Date", "Party", "Narration", "Amount"]


@dataclass
class Profile:
    """Who is deducting. These answers switch parts of section 393 on or off."""
    name: str = "Client"
    entity: str = "Company"                 # Company, Firm / LLP, Individual / HUF, Trust / Society / Other
    turnover_above_limit: bool = True       # preceding year above Rs 1 crore (business) / 50 lakh (profession)
    turnover_above_10cr: bool = True        # needed for purchase of goods
    as_on: date = field(default_factory=date.today)
    return_due: date = date(2027, 10, 31)   # section 263(1), for section 35(b)
    tax_rate: float = 25.17                 # to show the tax cost of a disallowance
    month_method: str = "calendar"          # calendar | elapsed
    statements_filed: dict = field(default_factory=dict)   # {"Q1": date or None}

    @property
    def specified(self):
        """'Specified person' s.402(37) and 'designated person' s.402(11), for the entities offered."""
        return self.entity != "Individual / HUF" or self.turnover_above_limit


def clean_pan(v):
    s = re.sub(r"\s", "", str(v or "")).upper()
    return s if PAN_RE.match(s) else ""


def payee_type(pan):
    return law.PAN_STATUS.get(pan[3], "Unknown") if pan else "Unknown"


def months(start: date, end: date, method="calendar") -> int:
    """Months or part of a month. Rule 269(b): any fraction of a month is a full month.
    calendar = counts each calendar month touched; elapsed = counts from date to date."""
    if end <= start:
        return 0
    m = (end.year - start.year) * 12 + end.month - start.month
    return m + 1 if method == "calendar" else m + (1 if end.day > start.day else 0)


def floor100(x):
    """Rule 269(c): ignore any fraction of Rs 100 before charging interest."""
    return int(x // 100) * 100


def _num(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return 0.0
    if isinstance(v, str):
        s = re.sub(r"[₹,\s]|Rs\.?|INR", "", v, flags=re.I)
        neg = s.startswith("(") and s.endswith(")")
        s = s.strip("()")
        if not s or s == "-":
            return 0.0
        return -float(s) if neg else float(s)
    return float(v)


def _date(v):
    if v is None or v == "" or pd.isna(v):
        return None
    if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v.strip()):
        d = pd.to_datetime(v.strip()[:10], format="%Y-%m-%d", errors="coerce")   # ISO first
    else:
        d = pd.to_datetime(v, dayfirst=True, errors="coerce")                     # Indian dd-mm-yyyy
    return None if pd.isna(d) else d.date()


def prepare(raw: pd.DataFrame):
    """Clean the upload. Returns (clean frame, list of problems in plain words)."""
    df, problems = raw.copy(), []
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError("These columns are missing: " + ", ".join(missing))
    for c in INPUT_COLUMNS:
        if c not in df.columns:
            df[c] = None
    df = df[INPUT_COLUMNS]
    df = df[~df[["Date", "Party", "Narration", "Amount"]].isna().all(axis=1)].reset_index(drop=True)
    rows = []
    for i, r in df.iterrows():
        d = _date(r["Date"])
        try:
            amt, tds = _num(r["Amount"]), _num(r["TDS Deducted"])
            cert_blank = r["Certificate Rate %"] is None or pd.isna(r["Certificate Rate %"]) or r["Certificate Rate %"] == ""
            cert = None if cert_blank else _num(str(r["Certificate Rate %"]).replace("%", ""))
        except ValueError:
            problems.append(f"Row {i + 2}: amount is not a number. Row skipped.")
            continue
        if d is None:
            problems.append(f"Row {i + 2}: date could not be read. Row skipped.")
            continue
        if d < law.TAX_YEAR_START:
            problems.append(f"Row {i + 2}: dated {d:%d-%m-%Y}, before 1 April 2026. The 1961 Act applies. Row skipped.")
            continue
        if d > date(2027, 3, 31):
            problems.append(f"Row {i + 2}: dated {d:%d-%m-%Y}, after tax year 2026-27. Row skipped.")
            continue
        if amt <= 0:
            problems.append(f"Row {i + 2}: amount is zero or negative. Reversals need manual review. Row skipped.")
            continue
        text = lambda c: "" if r[c] is None or pd.isna(r[c]) else str(r[c]).strip()
        dep_text = text("TDS Deposit Date")
        dep = _date(r["TDS Deposit Date"])
        if dep_text and dep is None:
            problems.append(f"Row {i + 2}: deposit date could not be read. Treated as not deposited.")
        pan_raw, pan = text("PAN"), clean_pan(r["PAN"])
        if pan_raw and not pan:
            problems.append(f"Row {i + 2}: PAN '{pan_raw}' is not in a valid format. Treated as no PAN.")
        rows.append({"Row": i + 2, "Date": d, "Voucher No": text("Voucher No"), "Party": text("Party"), "PAN": pan,
                     "Ledger": text("Ledger"), "Narration": text("Narration"), "Amount": amt, "TDS Deducted": max(tds, 0.0),
                     "TDS Deposit Date": dep, "Section Quoted": text("Section Quoted").replace(".0", ""),
                     "Declaration": re.sub(r"[^A-Z0-9]", "", text("Declaration").upper()), "Certificate Rate %": cert})
    out = pd.DataFrame(rows)
    if out.empty:
        raise ValueError("No usable rows were found. " + (" ".join(problems[:5]) or "The sheet is empty."))
    return out, problems


REVIEW_BELOW = 0.50        # AI confidence below this goes to the Review Desk


def classify(df, model):
    """AI step: adds suggested nature, confidence and the words behind it."""
    res = [model.predict(f"{l} {n}") for l, n in zip(df["Ledger"], df["Narration"])]
    df = df.copy()
    df["AI Nature"], df["Confidence"], df["AI Reason"] = zip(*res)
    df["Nature"] = df["AI Nature"]
    df["Reviewed"] = False
    return df


def _applies(nature, prof: Profile):
    """Does this part of section 393 apply to this deductor?"""
    if nature == "PARTNER" and prof.entity != "Firm / LLP":
        return False, "Section 393(3) Sl. 7 applies only when the payer is a firm."
    if nature == "GOODS" and not prof.turnover_above_10cr:
        return False, "Buyer's preceding-year turnover is not above ₹10 crore [s.402(6)]."
    if nature not in ("GOODS", "PARTNER") and not prof.specified:
        return False, "Payer is not a 'specified person' [s.402(37)]. Check section 393(1) Sl. 2(i) and 6(ii) by hand."
    return True, ""


def run(df: pd.DataFrame, prof: Profile):
    """Main calculation. df needs a 'Nature' column (from classify or typed by the user)."""
    d = df.copy()
    d["_o"] = range(len(d))
    d = d.sort_values(["Date", "_o"]).reset_index(drop=True)
    d["Payee Type"] = d["PAN"].map(payee_type)
    d["_payee"] = [p if p else "NAME:" + n.upper().strip() for p, n in zip(d["PAN"], d["Party"])]
    state = defaultdict(lambda: [0.0, 0.0])          # key -> [credited so far, base already covered]
    out = []
    for i, r in d.iterrows():
        n, amt = r["Nature"], r["Amount"]
        nat = law.NATURES[n]
        normal, code = law.rate_and_code(n, r["Payee Type"])
        base, remark, why = 0.0, "", ""
        ok, reason = _applies(n, prof) if nat.basis not in ("none", "outside") else (True, "")
        if nat.basis == "none":
            why = "Not in a TDS category."
        elif nat.basis == "outside":
            why = nat.note
        elif not ok:
            why = reason
        else:
            decl = [k for k in law.DECLARATIONS if k in r["Declaration"] and n in law.DECLARATIONS[k]]
            if "FORM121" in decl and r["Payee Type"] in ("Company", "Firm / LLP"):
                decl.remove("FORM121")               # s.393(6): not open to a company or firm
            if decl and r["PAN"]:
                remark = "T" if decl[0] == "TRANSPORTER" else "B"
                why = ("Transporter's declaration with PAN on record [s.393(4) Sl. 8]." if remark == "T"
                       else "Form 121 declaration on record [s.393(6)].")
            else:
                key = (r["_payee"], n) + ((r["Date"].year, r["Date"].month) if nat.basis == "monthly" else ())
                s = state[key]
                s[0] += amt
                total, covered, T = s[0], s[1], nat.threshold
                if nat.basis == "nil":
                    base, why = amt, "No threshold for this payment."
                elif nat.basis == "excess":
                    base = max(0.0, total - T) - covered
                    why = f"Purchases so far ₹{total:,.0f}. Tax applies on the excess over ₹50 lakh." if base > 0 else ""
                elif total > T:
                    base = total - covered
                    span = "this month" if nat.basis == "monthly" else "this year"
                    why = f"Total {span} is ₹{total:,.0f}, above the limit of ₹{T:,.0f}."
                    if base > amt + 0.5:
                        why += f" Earlier untaxed sums of ₹{base - amt:,.0f} are picked up here."
                elif nat.basis == "contract" and amt > law.CONTRACT_SINGLE:
                    base, why = amt, "Single sum is above ₹30,000."
                if base <= 0:
                    base, remark = 0.0, "Y"
                    why = f"Total so far ₹{total:,.0f} is within the limit of ₹{T:,.0f}."
                s[1] += base
        rate = 0.0
        if base > 0:
            rate = normal
            if not r["PAN"]:
                rate, remark = law.rate_without_pan(n, normal), "C"
                why += f" No valid PAN, so {rate:g}% applies [s.397(2)(b)]."
            elif r["Certificate Rate %"] is not None and not pd.isna(r["Certificate Rate %"]) and r["Certificate Rate %"] < normal:
                rate, remark = r["Certificate Rate %"], "A"
                why += f" Lower rate certificate at {rate:g}% [s.395(1)]."
        out.append({"Normal Rate %": normal, "Rate %": rate, "Payment Code": code if nat.basis not in ("none", "outside") else "-",
                    "Taxable Base": round(base, 2), "TDS Required": float(int(base * rate / 100 + 0.5)),
                    "Remark Code": remark, "Why": why, "Section": nat.ref})
    d = pd.concat([d, pd.DataFrame(out)], axis=1)
    d, interest = _match(d, prof)
    d["Status"] = [_status(r) for _, r in d.iterrows()]
    d["Code Check"] = [_code_check(r) for _, r in d.iterrows()]
    if "Confidence" in d:
        d["Needs Review"] = (d["Confidence"] < REVIEW_BELOW) & ~d["Reviewed"]
    else:
        d["Needs Review"] = False
    # Section 35(b)(i): 30% where tax has not been deducted. Short deduction is reported separately because
    # courts have differed on it under the 1961 Act.
    d["Disallowance 30%"] = [round(r["Taxable Base"] * 0.30, 2) if r["Status"] in ("Not deducted", "Deducted, not deposited")
                             else 0.0 for _, r in d.iterrows()]
    d["Short-deduction Exposure"] = [round(r["Taxable Base"] * r["Shortfall"] / r["TDS Required"] * 0.30, 2)
                                     if r["Status"] == "Short deducted" else 0.0 for _, r in d.iterrows()]
    fees = late_fees(d, prof)
    return {"lines": d.drop(columns=["_o", "_payee"]), "interest": interest, "fees": fees,
            "summary": summarise(d, interest, fees, prof), "profile": prof}


def _match(d, prof):
    """Match tax deducted with tax required, payee by payee: same voucher first, then oldest first."""
    n = len(d)
    short, late, rows = [0.0] * n, [False] * n, []
    excess, notdep = [0.0] * n, [0.0] * n
    I1, I2 = [0.0] * n, [0.0] * n

    def add(i, kind, tax, rate, start, end):
        m = months(start, end, prof.month_method)
        amt = floor100(tax) * rate / 100 * m
        if amt > 0:
            (I1 if rate == 1.0 else I2)[i] += amt
            r = d.loc[i]
            rows.append({"Date": r["Date"], "Voucher No": r["Voucher No"], "Party": r["Party"], "Payment Code": r["Payment Code"],
                         "Type": kind, "Tax": round(tax, 2), "Tax rounded (rule 269)": floor100(tax), "From": start, "To": end,
                         "Months": m, "Rate %": rate, "Interest": round(amt, 2)})

    for _, g in d.groupby(["_payee", "Nature"], sort=False):
        need = {i: d.at[i, "TDS Required"] for i in g.index}
        have = {i: d.at[i, "TDS Deducted"] for i in g.index}
        pieces = []
        for i in g.index:
            t = min(need[i], have[i])
            if t > 0:
                pieces.append((i, i, t)); need[i] -= t; have[i] -= t
        for i in g.index:
            for j in g.index:
                if need[i] <= 0.5:
                    break
                t = min(need[i], have[j])
                if t > 0:
                    pieces.append((i, j, t)); need[i] -= t; have[j] -= t
        # add up what each voucher owes before rounding, so that rounding is done once per spell
        spells = defaultdict(float)
        for i, j, t in pieces:
            dd = max(d.at[j, "Date"], d.at[i, "Date"])
            if dd > d.at[i, "Date"]:
                late[i] = True
                spells[(i, "Late deduction", 1.0, d.at[i, "Date"], dd)] += t
        for i in g.index:
            if need[i] > 1:                                  # up to Re 1 is a rounding difference
                short[i] = round(need[i], 2)
                spells[(i, "Not / short deducted", 1.0, d.at[i, "Date"], prof.as_on)] += need[i]
            ded = d.at[i, "TDS Deducted"]
            if ded > 0:
                due, dep = law.deposit_due(d.at[i, "Date"]), d.at[i, "TDS Deposit Date"]
                if dep is not None and not pd.isna(dep) and dep <= prof.as_on:
                    if dep > due:
                        late[i] = True
                        spells[(i, "Late deposit", 1.5, d.at[i, "Date"], dep)] += ded
                elif prof.as_on > due:
                    notdep[i] = ded
                    spells[(i, "Not deposited", 1.5, d.at[i, "Date"], prof.as_on)] += ded
            if have[i] > 1:
                excess[i] = round(have[i], 2)
        for (i, kind, rate, a, b), t in spells.items():
            add(i, kind, t, rate, a, b)
    d["Shortfall"], d["Late"], d["Excess Deducted"], d["Not Deposited"] = short, late, excess, notdep
    d["Interest 1%"], d["Interest 1.5%"] = I1, I2
    cols = ["Date", "Voucher No", "Party", "Payment Code", "Type", "Tax", "Tax rounded (rule 269)", "From", "To", "Months", "Rate %", "Interest"]
    return d, pd.DataFrame(rows, columns=cols)


def _status(r):
    if r["Nature"] == "SALARY":
        return "Outside scope"
    if law.NATURES[r["Nature"]].basis == "outside":
        return "Manual review"
    if r["TDS Required"] <= 0:
        return "Excess deducted" if r["Excess Deducted"] > 0 else "No TDS needed"
    if r["Shortfall"] > 0:
        return "Not deducted" if r["Shortfall"] >= r["TDS Required"] - 1 else "Short deducted"
    if r["Not Deposited"] > 0:
        return "Deducted, not deposited"
    if r["Late"]:
        return "Late"
    return "Excess deducted" if r["Excess Deducted"] > 0 else "Correct"


def _code_check(r):
    q = r["Section Quoted"].upper().replace(" ", "").replace("SEC", "").replace("U/S", "")
    if not q or r["Payment Code"] == "-":
        return ""
    if re.match(r"^19[2-6]", q):
        return f"Old section {r['Section Quoted']} quoted. Use code {r['Payment Code']}."
    if re.match(r"^10\d\d$", q) and q != r["Payment Code"]:
        return f"Code {q} quoted. The law table gives {r['Payment Code']}."
    return ""


def late_fees(d, prof):
    """Section 427: Rs 200 a day, limited to the tax deductible for the quarter."""
    rows = []
    for q, label, a, b, due in law.QUARTERS:
        tax = d.loc[(d["Date"] >= a) & (d["Date"] <= b), "TDS Required"].sum()
        filed = prof.statements_filed.get(q)
        end = min(filed, prof.as_on) if filed else prof.as_on
        days = max(0, (end - due).days) if tax > 0 else 0
        rows.append({"Quarter": q, "Period": label, "Due Date": due, "Filed On": filed, "Days Late": days,
                     "Tax Deductible": tax, "Fee u/s 427": min(200.0 * days, tax),
                     "Position": "No TDS" if tax == 0 else ("Not yet due" if not filed and due >= prof.as_on else
                                 ("Filed late" if filed and days else "Filed in time" if filed else "Pending"))})
    return pd.DataFrame(rows)


def summarise(d, interest, fees, prof):
    act = d["TDS Required"] > 0
    correct = d.loc[act, "Status"].isin(["Correct", "Excess deducted"])
    dis = d["Disallowance 30%"].sum()
    return {
        "lines": len(d), "payees": d["_payee"].nunique(), "amount": d["Amount"].sum(),
        "required": d["TDS Required"].sum(), "deducted": d["TDS Deducted"].sum(),
        "shortfall": d["Shortfall"].sum(), "not_deposited": d["Not Deposited"].sum(),
        "excess": d["Excess Deducted"].sum(),
        "interest": float(interest["Interest"].sum()) if len(interest) else 0.0,
        "fee": fees["Fee u/s 427"].sum(), "disallowance": dis, "short_exposure": d["Short-deduction Exposure"].sum(),
        "tax_on_disallowance": dis * prof.tax_rate / 100,
        "liable_lines": int(act.sum()), "correct_lines": int(correct.sum()),
        "score": round(100 * correct.mean()) if act.any() else 100,
        "code_errors": int(d["Code Check"].ne("").sum()), "old_sections": int(d["Code Check"].str.startswith("Old").sum()),
        "no_pan": int(d.loc[act & (d["PAN"] == ""), "_payee"].nunique()),
        "needs_review": int(d["Needs Review"].sum()), "needs_review_amount": d.loc[d["Needs Review"], "Amount"].sum(),
        "manual": int((d["Status"] == "Manual review").sum()),
    }


EXCEPTIONS = ["Not deducted", "Short deducted", "Deducted, not deposited", "Late", "Excess deducted", "Manual review"]


def money(x):
    """Indian digit grouping: 12,34,567"""
    neg, s = x < 0, f"{abs(round(x)):d}"
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        s = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head) + "," + tail
    return ("-" if neg else "") + "₹" + s
