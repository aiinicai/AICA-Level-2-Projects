"""Calculation and rules engine for the TDB Application Assistant.

Rules are taken from TDB's Project Funding Guidelines and FAQ pages
(tdb.gov.in). They are a screening aid only: TDB decides each
application on merit, and the current guidelines must be re-checked
before every submission.
"""

INTEREST_RATE = 0.05          # simple interest per annum
EARNEST_FEE = 0.01            # 1% of assistance sought
MAX_LOAN_SHARE = 50.0         # normal ceiling, % of project cost
MAX_LOAN_SHARE_SPECIAL = 70.0 # committee discretion / DPIIT startups up to Rs 5 cr
MAX_EQUITY_SHARE = 25.0
MAX_PROJECT_YEARS = 3.0
INSTALMENTS = 9               # half-yearly, over 4.5 years

ELIGIBILITY_QUESTIONS = [
    ("entity", "Applicant is a company (Companies Act 1956/2013), cooperative or other eligible agency",
     "Sole proprietorships, partnerships and sole entrepreneurs are not eligible."),
    ("tech", "The project is a technology-based product or service",
     "The project must be technology based."),
    ("commercial", "The aim is development and commercial use of technology, not basic research",
     "Basic research and new R&D centres are not funded."),
    ("not_sick", "The concern is not sick or incipiently sick",
     "Sick or incipiently sick concerns are not eligible."),
    ("projects", "The concern will have no more than two projects with TDB at one time",
     "No more than two projects with TDB at a time."),
    ("balance", "The balance of project cost can be arranged and shown",
     "The enterprise must show arrangements for the remaining cost."),
    ("collateral", "Collateral and guarantees can be offered for loan, interest and royalty",
     "Collateral and guarantees are mandatory for the loan."),
    ("transfer", "If the technology comes from a domestic R&D institution, a signed transfer agreement is available (tick if not applicable)",
     "A technology transfer agreement signed by the R&D institution is needed."),
]

DOCUMENTS = [
    "Memorandum and articles of association (constitution documents)",
    "Certificate of registration or incorporation",
    "Certificate of commencement of business",
    "Names, addresses and phone numbers of directors",
    "Background of promoters",
    "DSIR recognition letter (if in-house R&D unit is recognised)",
    "Techno-economic feasibility report",
    "Technology transfer agreement (if technology is sourced externally)",
    "Project duration and milestone chart",
    "Annual reports with audited accounts, three years (and parent's, if a subsidiary)",
    "Income-tax returns, three years",
    "Loan details, including rescheduled loans and defaults",
    "CIBIL reports: organisation, promoters and directors",
    "Insurance details of property to be hypothecated",
    "Three-year balance sheet and profit and loss summary",
    "Land documents (sale deed)",
    "Architectural drawings and plant design (can follow later)",
    "Form 2.10 financial workings: debt-equity, IRR, DSCR, payback, break-even, sensitivity",
    "Form 2.14 security details: guarantees, hypothecation, mortgage",
    "Signed and sealed declaration; acknowledgment form",
]

REVIEW_CHECKS = [
    "Project cost and means of finance tally",
    "Source of the funds not provided by TDB is evidenced (commitment letter helps)",
    "Audited accounts for three years agree with tax returns",
    "Projections, DSCR, IRR, break-even and sensitivity are supported by workings",
    "Debt-equity position is reasonable",
    "Existing loans, rescheduling and defaults are fully disclosed",
    "Net worth and cash flow show no sign of sickness",
    "Security offered is identified, with title and insurance",
    "Promoters' track record and CIBIL position reviewed",
    "Earnest fee (1%) arranged and understood to be forfeitable",
]

FINDINGS = ["Not checked", "Satisfactory", "Query to client", "Not applicable"]


def eligibility(answers):
    """answers: dict key -> bool. Returns (eligible, [reasons for failing])."""
    reasons = [r for key, _, r in ELIGIBILITY_QUESTIONS if not answers.get(key, False)]
    return (not reasons), reasons


def funding(cost, loan_share, years, dpiit_special=False, mode="Loan", equity_share=25.0):
    """All amounts in the same unit as cost (e.g. Rs lakh). Returns dict + warnings."""
    warnings = []
    cap = MAX_LOAN_SHARE_SPECIAL if dpiit_special else MAX_LOAN_SHARE
    cost = max(0.0, float(cost))
    if mode == "Equity":
        share = float(equity_share)
        if share > MAX_EQUITY_SHARE:
            warnings.append("Equity limited to %.0f%% of project cost." % MAX_EQUITY_SHARE)
            share = MAX_EQUITY_SHARE
        assist = cost * share / 100
        return {"mode": mode, "assist": assist, "own": cost - assist, "fee": assist * EARNEST_FEE,
                "schedule": [], "total_interest": 0.0, "warnings": warnings, "share": share}
    share = float(loan_share)
    if share > cap:
        warnings.append("Loan share limited to %.0f%%." % cap)
        share = cap
    if dpiit_special:
        warnings.append("Above 50%% needs committee recommendation; for DPIIT startups it applies to projects up to Rs 5 crore.")
    years = float(years)
    if years > MAX_PROJECT_YEARS:
        warnings.append("Project duration normally not more than 3 years.")
        years = MAX_PROJECT_YEARS
    loan = cost * share / 100
    if dpiit_special and loan > 500:
        warnings.append("Loan exceeds Rs 5 crore (500 lakh) cap mentioned in TDB FAQ; check applicability.")
    principal = loan / INSTALMENTS
    # Interest accrued before first instalment: drawn evenly over the project, full amount for the 1-year moratorium.
    accrued = loan * INTEREST_RATE * (years / 2.0 + 1.0)
    spread = accrued / 6.0       # spread over instalments 3 to 8 (repayment years 2 to 4)
    sched = []
    for k in range(INSTALMENTS):
        current = 0.0 if k == 0 else (loan - principal * k) * INTEREST_RATE / 2.0
        extra = spread if 2 <= k <= 7 else 0.0
        sched.append({"no": k + 1, "principal": principal, "interest": current + extra,
                      "total": principal + current + extra})
    total_interest = sum(r["interest"] for r in sched)
    return {"mode": mode, "assist": loan, "own": cost - loan, "fee": loan * EARNEST_FEE,
            "schedule": sched, "total_interest": total_interest, "warnings": warnings, "share": share}


def dscr_rows(rows):
    """rows: list of dict(pat, dep, interest, repay). Returns list of DSCR (None if no obligation) and average."""
    out = []
    for r in rows:
        obligation = r["interest"] + r["repay"]
        out.append(None if obligation <= 0 else (r["pat"] + r["dep"] + r["interest"]) / obligation)
    vals = [v for v in out if v is not None]
    return out, (sum(vals) / len(vals) if vals else None)


def irr(cashflows, lo=-0.99, hi=10.0):
    """Bisection IRR on annual cash flows (year 0 first). None if no sign change."""
    def npv(rate):
        return sum(cf / (1 + rate) ** t for t, cf in enumerate(cashflows))
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def payback(cashflows):
    """Years to recover year-0 outlay, with linear interpolation. None if never recovered."""
    cum = 0.0
    for t, cf in enumerate(cashflows):
        prev = cum
        cum += cf
        if t > 0 and cum >= 0 > prev:
            return (t - 1) + (-prev / cf if cf else 0)
    return None


def debt_equity(debt, net_worth):
    return None if net_worth <= 0 else debt / net_worth


# ---------------- break-even and sensitivity ----------------
# Projection row keys: pat, dep, interest, repay, cf (net project cash flow),
# sales, var (variable costs), fixed (fixed costs including depreciation and interest).

STANDARD_SCENARIOS = [
    ("Base case", {}),
    ("Selling price -5%", {"price": -5}),
    ("Selling price -10%", {"price": -10}),
    ("Sales volume -10%", {"volume": -10}),
    ("Sales volume -20%", {"volume": -20}),
    ("Variable costs +10%", {"var": 10}),
    ("Fixed cash costs +10%", {"fixed": 10}),
    ("Interest rate +2 points", {"rate": 2}),
    ("Project cost overrun +10%", {"overrun": 10}),
    ("Project cost overrun +20%", {"overrun": 20}),
    ("Delay of 1 year in operations", {"delay": 1}),
    ("Combined: price -5%, variable costs +5%, rate +1 point", {"price": -5, "var": 5, "rate": 1}),
]
SCENARIO_FIELDS = [("price", "Selling price change %"), ("volume", "Sales volume change %"),
                   ("var", "Variable cost change %"), ("fixed", "Fixed cash cost change %"),
                   ("rate", "Interest rate change (percentage points)"), ("overrun", "Project cost overrun %"),
                   ("delay", "Delay in operations (years)")]


def break_even(row):
    """Break-even and cash break-even as % of capacity (sales); None if no contribution."""
    contrib = row.get("sales", 0) - row.get("var", 0)
    if contrib <= 0 or row.get("fixed", 0) <= 0:
        return None, None
    return row["fixed"] / contrib * 100, max(0.0, row["fixed"] - row.get("dep", 0)) / contrib * 100


def apply_scenario(rows, cost, sc, tax_rate=25.17, base_rate=10.0):
    """Returns (new rows, new year-0 outlay). Changes in profit are taken after tax.
    Assumptions: price change moves sales only; volume change moves sales and variable costs;
    fixed cash costs exclude depreciation and interest; interest scales with the rate;
    overrun is met by promoters (affects IRR and payback, not DSCR); delayed years earn nothing
    while interest and repayment fall due as scheduled, and income after the horizon is ignored."""
    t = tax_rate / 100.0
    p, v, vc, fc = (sc.get(k, 0) / 100.0 for k in ("price", "volume", "var", "fixed"))
    rate_f = (base_rate + sc.get("rate", 0)) / base_rate if base_rate > 0 else 1.0
    out = []
    for r in rows:
        sales, var = r.get("sales", 0), r.get("var", 0)
        new_sales = sales * (1 + p) * (1 + v)
        new_var = var * (1 + v) * (1 + vc)
        cash_fixed = r.get("fixed", 0) - r.get("dep", 0) - r["interest"]
        d_fixed = cash_fixed * fc if cash_fixed > 0 else 0.0
        new_int = r["interest"] * rate_f
        d_oper = (new_sales - sales) - (new_var - var) - d_fixed
        d_pbt = d_oper - (new_int - r["interest"])
        out.append({"pat": r["pat"] + d_pbt * (1 - t), "dep": r["dep"], "interest": new_int, "repay": r["repay"],
                    "cf": r.get("cf", 0) + d_oper * (1 - t), "sales": new_sales, "var": new_var,
                    "fixed": r.get("fixed", 0) + d_fixed + (new_int - r["interest"])})
    delay = int(sc.get("delay", 0))
    if delay > 0:
        shifted = []
        for i, r in enumerate(out):
            if i < delay:
                shifted.append({"pat": 0.0, "dep": 0.0, "interest": r["interest"], "repay": r["repay"], "cf": 0.0,
                                "sales": 0.0, "var": 0.0, "fixed": 0.0})
            else:
                src = dict(out[i - delay])
                src["interest"], src["repay"] = r["interest"], r["repay"]
                shifted.append(src)
        out = shifted
    return out, cost * (1 + sc.get("overrun", 0) / 100.0)


def evaluate(rows, cost):
    dscr, avg = dscr_rows(rows)
    vals = [x for x in dscr if x is not None]
    flows = [-cost] + [r.get("cf", 0) for r in rows]
    bes = [break_even(r) for r in rows]
    be_vals = [b[0] for b in bes if b[0] is not None]
    cbe_vals = [b[1] for b in bes if b[1] is not None]
    return {"dscr": dscr, "avg": avg, "min": min(vals) if vals else None,
            "irr": irr(flows) if cost > 0 else None, "payback": payback(flows) if cost > 0 else None,
            "be": bes, "be_avg": sum(be_vals) / len(be_vals) if be_vals else None,
            "cbe_avg": sum(cbe_vals) / len(cbe_vals) if cbe_vals else None}


def sensitivity(rows, cost, scenarios, tax_rate=25.17, base_rate=10.0, min_ok=1.25, avg_ok=1.5):
    results = []
    for name, sc in scenarios:
        new_rows, new_cost = apply_scenario(rows, cost, sc, tax_rate, base_rate)
        m = evaluate(new_rows, new_cost)
        if m["avg"] is None:
            verdict = "No debt service entered"
        elif m["min"] >= min_ok and m["avg"] >= avg_ok:
            verdict = "Comfortable"
        elif m["min"] >= 1.0:
            verdict = "Below your threshold"
        else:
            verdict = "Cannot service debt in some year"
        m.update({"name": name, "verdict": verdict})
        results.append(m)
    return results
