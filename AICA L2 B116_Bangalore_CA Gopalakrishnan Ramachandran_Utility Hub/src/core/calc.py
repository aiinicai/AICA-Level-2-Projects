"""Pure calculation helpers for Utility Hub (no UI code here)."""
from __future__ import annotations

import math
from datetime import date

# ---------------------------------------------------------------- formatting

def parse_num(text, default=None):
    """Parse user input such as '1,00,000' or ' 12.5 ' into float."""
    if text is None:
        return default
    s = str(text).replace(",", "").replace("_", "").strip()
    if s in ("", "-", ".", "-."):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def _group_indian(int_part: str) -> str:
    if len(int_part) <= 3:
        return int_part
    head, tail = int_part[:-3], int_part[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def fmt(x, decimals=2, indian=True, strip=False):
    """Format number with Indian (12,34,567.89) or international grouping."""
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    neg = x < 0
    s = f"{abs(x):.{decimals}f}"
    int_part, _, frac = s.partition(".")
    int_part = _group_indian(int_part) if indian else f"{int(int_part):,}"
    out = int_part + ("." + frac if frac else "")
    if strip and "." in out:
        out = out.rstrip("0").rstrip(".")
    return ("-" if neg else "") + out


def smart(x, indian=True):
    """Format with sensible significant digits for unit conversions."""
    if x is None:
        return "—"
    ax = abs(x)
    if ax == 0:
        return "0"
    if ax >= 1e15 or ax < 1e-6:
        return f"{x:.6e}"
    if ax >= 1000:
        return fmt(x, 2, indian, strip=True)
    if ax >= 1:
        return fmt(x, 4, indian, strip=True)
    digits = min(10, 4 - int(math.floor(math.log10(ax))))
    return fmt(x, digits, indian, strip=True)


def words_short(x, indian=True):
    """12500000 -> '1.25 Crore' (Indian) or '12.5 Million'."""
    ax = abs(x)
    if indian:
        for v, n in ((1e7, "Crore"), (1e5, "Lakh"), (1e3, "Thousand")):
            if ax >= v:
                return f"{x / v:.2f}".rstrip("0").rstrip(".") + " " + n
    else:
        for v, n in ((1e12, "Trillion"), (1e9, "Billion"), (1e6, "Million"), (1e3, "Thousand")):
            if ax >= v:
                return f"{x / v:.2f}".rstrip("0").rstrip(".") + " " + n
    return ""

# ---------------------------------------------------------------- interest

FREQUENCIES = {  # label -> compounding periods per year
    "Yearly": 1,
    "Half-yearly": 2,
    "Quarterly": 4,
    "Monthly": 12,
    "Daily": 365,
}


def si_maturity(p, rate, years):
    return p * (1 + rate / 100 * years)


def si_rate(p, target, years):
    return (target / p - 1) / years * 100


def si_years(p, target, rate):
    return (target / p - 1) / (rate / 100)


def si_principal(target, rate, years):
    return target / (1 + rate / 100 * years)


def ci_maturity(p, rate, years, n=1):
    return p * (1 + rate / 100 / n) ** (n * years)


def ci_rate(p, target, years, n=1):
    return n * ((target / p) ** (1 / (n * years)) - 1) * 100


def ci_years(p, target, rate, n=1):
    return math.log(target / p) / (n * math.log(1 + rate / 100 / n))


def ci_principal(target, rate, years, n=1):
    return target / (1 + rate / 100 / n) ** (n * years)


def effective_annual_rate(rate, n):
    return ((1 + rate / 100 / n) ** n - 1) * 100

# ---------------------------------------------------------------- loans / EMI

def emi(p, annual_rate, months):
    r = annual_rate / 12 / 100
    if months <= 0:
        raise ValueError("Tenure must be positive")
    if r == 0:
        return p / months
    f = (1 + r) ** months
    return p * r * f / (f - 1)


def emi_principal(e, annual_rate, months):
    r = annual_rate / 12 / 100
    if r == 0:
        return e * months
    f = (1 + r) ** months
    return e * (f - 1) / (r * f)


def emi_months(p, e, annual_rate):
    """Months needed to repay p with EMI e. Returns inf if EMI too small."""
    r = annual_rate / 12 / 100
    if r == 0:
        return p / e
    if e <= p * r:
        return math.inf
    return -math.log(1 - r * p / e) / math.log(1 + r)


def emi_rate(p, e, months):
    """Goal seek the annual interest rate (%) for a given EMI (bisection)."""
    if e * months < p:
        raise ValueError("EMI × months is less than the loan amount")
    if abs(e * months - p) < 1e-9:
        return 0.0
    lo, hi = 0.0, 1.0
    while emi(p, hi, months) < e:
        hi *= 2
        if hi > 10000:
            raise ValueError("No realistic rate gives this EMI")
    for _ in range(200):
        mid = (lo + hi) / 2
        if emi(p, mid, months) < e:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def amortization_yearly(p, annual_rate, months, e=None):
    """Yearly schedule: list of (year, principal_paid, interest_paid, balance)."""
    r = annual_rate / 12 / 100
    e = e if e is not None else emi(p, annual_rate, months)
    bal = p
    rows, yp, yi, m = [], 0.0, 0.0, 0
    total_months = int(math.ceil(months))
    while bal > 0.005 and m < total_months + 1200:
        m += 1
        interest = bal * r
        principal = min(e - interest, bal)
        bal -= principal
        yp += principal
        yi += interest
        if m % 12 == 0 or bal <= 0.005:
            rows.append((math.ceil(m / 12), yp, yi, max(bal, 0.0)))
            yp = yi = 0.0
    return rows

# ---------------------------------------------------------------- SIP / lumpsum

def sip_fv(monthly, annual_rate, years, step_up=0.0):
    """Future value of a monthly SIP (investment at start of month).

    step_up: annual % increase in the SIP amount.
    """
    i = annual_rate / 12 / 100
    months = int(round(years * 12))
    fv, amt, invested = 0.0, monthly, 0.0
    for m in range(months):
        if m and m % 12 == 0:
            amt *= 1 + step_up / 100
        fv = (fv + amt) * (1 + i)
        invested += amt
    return fv, invested


def sip_needed(target, annual_rate, years, step_up=0.0):
    fv1, _ = sip_fv(1.0, annual_rate, years, step_up)
    return target / fv1 if fv1 else math.inf


def sip_years_needed(monthly, target, annual_rate, step_up=0.0, max_years=100):
    for m in range(1, max_years * 12 + 1):
        fv, _ = sip_fv(monthly, annual_rate, m / 12, step_up)
        if fv >= target:
            return m / 12
    return math.inf

# ---------------------------------------------------------------- GST / misc

def gst_add(amount, rate):
    tax = amount * rate / 100
    return amount, tax, amount + tax


def gst_remove(gross, rate):
    base = gross * 100 / (100 + rate)
    return base, gross - base, gross


def date_diff(d1: date, d2: date):
    """Return (years, months, days, total_days) between two dates (d1 <= d2)."""
    sign = 1
    if d2 < d1:
        d1, d2, sign = d2, d1, -1
    y = d2.year - d1.year
    m = d2.month - d1.month
    d = d2.day - d1.day
    if d < 0:
        m -= 1
        pm = d2.month - 1 or 12
        py = d2.year if d2.month != 1 else d2.year - 1
        import calendar
        d += calendar.monthrange(py, pm)[1]
    if m < 0:
        y -= 1
        m += 12
    return y, m, d, sign * (d2 - d1).days

# ---------------------------------------------------------------- inflation

def inflate(amount, rate, years):
    """Future cost of something that costs `amount` today."""
    return amount * (1 + rate / 100) ** years


def deflate(amount, rate, years):
    """Today's value of `amount` received after `years`."""
    return amount / (1 + rate / 100) ** years

# ---------------------------------------------------------------- working days

WEEKEND_RULES = {
    "satsun": "Saturday & Sunday",
    "sun": "Sunday only",
    "bank": "Sunday + 2nd & 4th Saturday (banks)",
    "friday": "Friday & Saturday (Gulf)",
}


def is_weekend(d: date, rule="satsun"):
    wd = d.weekday()  # Mon=0 .. Sun=6
    if rule == "sun":
        return wd == 6
    if rule == "friday":
        return wd in (4, 5)
    if rule == "bank":
        if wd == 6:
            return True
        if wd == 5:
            nth = (d.day - 1) // 7 + 1
            return nth in (2, 4)
        return False
    return wd >= 5


def working_days(start: date, end: date, rule="satsun", holidays=(), include_end=True):
    """Count working / weekend / holiday days between two dates (inclusive by default).

    Returns dict(working, weekend, holidays, calendar).
    """
    from datetime import timedelta
    if end < start:
        start, end = end, start
    hol = set(holidays)
    last = end if include_end else end - timedelta(days=1)
    work = wkend = hols = cal = 0
    d = start
    while d <= last:
        cal += 1
        if is_weekend(d, rule):
            wkend += 1
        elif d in hol:
            hols += 1
        else:
            work += 1
        d += timedelta(days=1)
    return {"working": work, "weekend": wkend, "holidays": hols, "calendar": cal}


def add_working_days(start: date, n: int, rule="satsun", holidays=()):
    """Date that is n working days after (n>0) or before (n<0) start."""
    from datetime import timedelta
    hol = set(holidays)
    step = 1 if n >= 0 else -1
    d, left = start, abs(n)
    while left:
        d += timedelta(days=step)
        if not is_weekend(d, rule) and d not in hol:
            left -= 1
    return d

# ---------------------------------------------------------------- safe calculator

import ast as _ast
import operator as _op
import re as _re

_BIN = {_ast.Add: _op.add, _ast.Sub: _op.sub, _ast.Mult: _op.mul, _ast.Div: _op.truediv,
        _ast.Pow: None, _ast.Mod: _op.mod}


def _translate(expr: str) -> str:
    s = (expr.replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
         .replace("π", "pi").replace("√", "sqrt"))
    s = _re.sub(r"(\d+(?:\.\d+)?|\))!", r"fact(\1)", s)
    s = _re.sub(r"(\d+(?:\.\d+)?)%", r"pct(\1)", s)
    # implicit multiplication: 2pi, 2(3), )(, )2, pi2, 2sqrt(
    s = _re.sub(r"(\d|\))\s*(?=\(|pi\b|e\b|[a-z])", r"\1*", s)
    s = _re.sub(r"(\)|\bpi\b|\be\b)\s*(?=\d|\()", r"\1*", s)
    return s


def safe_eval(expr: str, degrees=True) -> float:
    """Evaluate a calculator expression safely (no names other than whitelisted)."""
    if not expr.strip():
        raise ValueError("empty")
    to_rad = (lambda x: math.radians(x)) if degrees else (lambda x: x)
    from_rad = (lambda x: math.degrees(x)) if degrees else (lambda x: x)

    def fact(x):
        if x < 0 or x != int(x) or x > 170:
            raise ValueError("n! needs a whole number 0-170")
        return float(math.factorial(int(x)))

    funcs = {
        "sin": lambda x: math.sin(to_rad(x)), "cos": lambda x: math.cos(to_rad(x)),
        "tan": lambda x: math.tan(to_rad(x)),
        "asin": lambda x: from_rad(math.asin(x)), "acos": lambda x: from_rad(math.acos(x)),
        "atan": lambda x: from_rad(math.atan(x)),
        "ln": math.log, "log": math.log10, "sqrt": math.sqrt, "fact": fact,
        "abs": abs,
    }
    consts = {"pi": math.pi, "e": math.e}
    tree = _ast.parse(_translate(expr), mode="eval")

    def ev(n):
        if isinstance(n, _ast.Expression):
            return ev(n.body)
        if isinstance(n, _ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, _ast.Name) and n.id in consts:
            return consts[n.id]
        if isinstance(n, _ast.UnaryOp) and isinstance(n.op, (_ast.UAdd, _ast.USub)):
            v = ev(n.operand)
            return -v if isinstance(n.op, _ast.USub) else v
        if isinstance(n, _ast.Call) and isinstance(n.func, _ast.Name) and len(n.args) == 1 and not n.keywords:
            if n.func.id == "pct":
                return ev(n.args[0]) / 100
            if n.func.id in funcs:
                return float(funcs[n.func.id](ev(n.args[0])))
        if isinstance(n, _ast.BinOp) and type(n.op) in _BIN:
            left = ev(n.left)
            r = n.right
            # calculator-style percent: 200 + 10% = 220 ; 200 - 10% = 180
            if (isinstance(n.op, (_ast.Add, _ast.Sub)) and isinstance(r, _ast.Call)
                    and isinstance(r.func, _ast.Name) and r.func.id == "pct"):
                p = left * ev(r.args[0]) / 100
                return left + p if isinstance(n.op, _ast.Add) else left - p
            right = ev(r)
            if isinstance(n.op, _ast.Pow):
                if abs(right) > 10000 or (abs(left) > 1e6 and abs(right) > 100):
                    raise OverflowError("too large")
                return float(left ** right) if not (left < 0 and right != int(right)) else math.nan
            return float(_BIN[type(n.op)](left, right))
        raise ValueError("invalid expression")

    res = ev(tree)
    if isinstance(res, complex) or math.isnan(res) or math.isinf(res):
        raise ValueError("undefined")
    return res

# ---------------------------------------------------------------- loan prepayment

def prepayment_plan(p, annual_rate, months, lump=0.0, lump_month=12, extra_monthly=0.0, mode="tenure"):
    """Simulate a loan with part-prepayments.

    mode="tenure": EMI stays the same, loan finishes earlier.
    mode="emi":    tenure stays the same, EMI is recalculated after each prepayment.
    Returns dict(months, interest, paid, emi_start, emi_end, yearly=[(year, interest, principal, balance)]).
    """
    i = annual_rate / 12 / 100
    e = emi(p, annual_rate, months)
    bal, m = p, 0
    tot_int = tot_paid = 0.0
    yearly, yi, yp = [], 0.0, 0.0
    while bal > 0.005 and m < months + 600:
        m += 1
        interest = bal * i
        principal = min(e - interest, bal)
        bal -= principal
        pay = interest + principal
        extra = 0.0
        if bal > 0.005:
            extra += min(extra_monthly, bal)
            if m == lump_month and lump > 0:
                extra += min(lump, bal - extra)
        bal -= extra
        tot_int += interest
        tot_paid += pay + extra
        yi += interest
        yp += principal + extra
        if mode == "emi" and extra > 0 and bal > 0.005 and months - m > 0:
            e = emi(bal, annual_rate, months - m)
        if m % 12 == 0 or bal <= 0.005:
            yearly.append(((m + 11) // 12, yi, yp, max(bal, 0.0)))
            yi = yp = 0.0
    return {"months": m, "interest": tot_int, "paid": tot_paid,
            "emi_start": emi(p, annual_rate, months), "emi_end": e, "yearly": yearly}

# ---------------------------------------------------------------- savings schemes

def rd_maturity(monthly, annual_rate, months):
    """Recurring deposit, interest compounded quarterly (bank / post office method)."""
    q = annual_rate / 400
    return sum(monthly * (1 + q) ** (4 * (months - k) / 12) for k in range(months))


def annual_deposit_fv(yearly, annual_rate, years, deposit_years=None):
    """Yearly deposit at the start of each year, compounded annually (PPF, Sukanya).

    deposit_years: deposits stop after this many years (Sukanya: 15 of 21).
    Returns (maturity, total_deposited).
    """
    r = annual_rate / 100
    dy = years if deposit_years is None else min(deposit_years, years)
    bal = dep = 0.0
    for y in range(int(years)):
        if y < dy:
            bal += yearly
            dep += yearly
        bal *= 1 + r
    return bal, dep


def epf_projection(basic, years, annual_rate=8.25, raise_pct=5.0, opening=0.0, wage_ceiling=15000.0):
    """EPF corpus: employee 12% + employer (12% minus 8.33% EPS on wages up to the ceiling).

    Interest is calculated monthly on the running balance and credited yearly.
    Returns (corpus, employee_total, employer_total).
    """
    bal, emp_t, er_t = opening, 0.0, 0.0
    i = annual_rate / 12 / 100
    for y in range(int(years)):
        emp = basic * 0.12
        er = basic * 0.12 - min(basic, wage_ceiling) * 0.0833
        accrued = 0.0
        for _ in range(12):
            bal += emp + er
            emp_t += emp
            er_t += er
            accrued += bal * i
        bal += accrued
        basic *= 1 + raise_pct / 100
    return bal, emp_t, er_t

# ---------------------------------------------------------------- retirement

def retirement_plan(age, retire_age, life, monthly_expense, inflation, pre_return, post_return,
                    savings=0.0, step_up=0.0):
    """Corpus needed at retirement and the monthly SIP to build it.

    Expenses grow with inflation; the corpus earns post_return during retirement
    (withdrawals at the start of each year).
    """
    yrs = retire_age - age
    n = life - retire_age
    if yrs <= 0 or n <= 0:
        raise ValueError("Check ages: retirement must be after today and before life expectancy")
    exp_at_ret = monthly_expense * (1 + inflation / 100) ** yrs
    annual = exp_at_ret * 12
    g, rp = inflation / 100, post_return / 100
    if abs(rp - g) < 1e-9:
        corpus = annual * n
    else:
        corpus = annual * (1 - ((1 + g) / (1 + rp)) ** n) / (rp - g) * (1 + rp)
    savings_fv = savings * (1 + pre_return / 100) ** yrs
    gap = max(corpus - savings_fv, 0.0)
    sip = sip_needed(gap, pre_return, yrs, step_up) if gap > 0 else 0.0
    return {"years": yrs, "retire_years": n, "expense_at_retirement": exp_at_ret,
            "corpus": corpus, "savings_fv": savings_fv, "gap": gap, "sip": sip}
