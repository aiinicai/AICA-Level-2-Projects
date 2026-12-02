"""
Module 1 - New project report: projections, term loan schedule,
depreciation, DSCR, break-even, IRR/NPV and payback (Rs. lakhs).
"""
from .heads import blank_statement, derive

PROJECT_DEFAULTS = {
    # business profile
    "business_name": "ABC Industries",
    "constitution": "Proprietorship",
    "promoters": "Mr. A (Proprietor)",
    "activity": "Manufacturing of packaging material",
    "location": "Pune, Maharashtra",
    "first_year": "2026-27",
    "years": 7,
    # project cost
    "land": 10.0,
    "building": 40.0,
    "plant_machinery": 80.0,
    "other_assets": 10.0,
    "preliminary_exp": 3.0,
    # means of finance
    "term_loan_pct": 75.0,
    "subsidy": 0.0,
    # operations
    "capacity_sales": 400.0,
    "utilisation": "60,65,70,75,80,80,80",
    "rm_pct": 55.0,
    "power_pct": 4.0,
    "other_mfg_pct": 3.0,
    "selling_pct": 3.0,
    "wages": 24.0,
    "admin": 8.0,
    "cost_growth_pct": 5.0,
    # depreciation (WDV, % p.a.)
    "dep_building": 10.0,
    "dep_pm": 15.0,
    "dep_other": 15.0,
    "prelim_years": 5,
    # finance
    "tl_rate": 10.5,
    "tenure_years": 7,
    "moratorium_months": 6,
    "cc_rate": 10.0,
    "cc_margin_pct": 25.0,
    "stock_days": 45,
    "debtor_days": 60,
    "creditor_days": 30,
    "tax_rate": 25.0,
    "discount_rate": 12.0,
}

PROJECT_FIELDS = [
    ("Business Profile", [
        ("business_name", "Business name", "text"),
        ("constitution", "Constitution", "text"),
        ("promoters", "Promoter(s)", "text"),
        ("activity", "Activity / Product", "text"),
        ("location", "Location", "text"),
        ("first_year", "First operating year (e.g. 2026-27)", "text"),
        ("years", "Projection years", "int"),
    ]),
    ("Project Cost (Rs. lakhs)", [
        ("land", "Land", "num"),
        ("building", "Building / Civil works", "num"),
        ("plant_machinery", "Plant & Machinery", "num"),
        ("other_assets", "Furniture, vehicles & other assets", "num"),
        ("preliminary_exp", "Preliminary & pre-operative expenses", "num"),
    ]),
    ("Means of Finance", [
        ("term_loan_pct", "Term loan as % of project cost", "num"),
        ("subsidy", "Capital subsidy (Rs. lakhs)", "num"),
    ]),
    ("Operations", [
        ("capacity_sales", "Sales at 100% capacity (Rs. lakhs)", "num"),
        ("utilisation", "Capacity utilisation % by year (comma separated)", "text"),
        ("rm_pct", "Raw material % of sales", "num"),
        ("power_pct", "Power & fuel % of sales", "num"),
        ("other_mfg_pct", "Other direct expenses % of sales", "num"),
        ("selling_pct", "Selling expenses % of sales", "num"),
        ("wages", "Wages & salaries - year 1 (Rs. lakhs)", "num"),
        ("admin", "Administrative expenses - year 1 (Rs. lakhs)", "num"),
        ("cost_growth_pct", "Annual increase in fixed costs %", "num"),
    ]),
    ("Depreciation (WDV % p.a.)", [
        ("dep_building", "Building", "num"),
        ("dep_pm", "Plant & Machinery", "num"),
        ("dep_other", "Other assets", "num"),
        ("prelim_years", "Write-off period for preliminary exp (years)", "int"),
    ]),
    ("Finance & Working Capital", [
        ("tl_rate", "Term loan interest rate %", "num"),
        ("tenure_years", "Term loan tenure (years, incl. moratorium)", "int"),
        ("moratorium_months", "Moratorium (months)", "int"),
        ("cc_rate", "Cash credit interest rate %", "num"),
        ("cc_margin_pct", "Margin on working capital %", "num"),
        ("stock_days", "Stock holding (days of direct cost)", "int"),
        ("debtor_days", "Debtors (days of sales)", "int"),
        ("creditor_days", "Creditors (days of purchases)", "int"),
        ("tax_rate", "Income tax rate %", "num"),
        ("discount_rate", "Discount rate for NPV %", "num"),
    ]),
]


def _f(x):
    return float(x or 0)


def parse_utilisation(text, years):
    vals = [float(v) for v in str(text).replace(";", ",").split(",") if str(v).strip()]
    if not vals:
        vals = [70.0]
    while len(vals) < years:
        vals.append(vals[-1])
    return vals[:years]


def loan_schedule(amount, rate, tenure_years, moratorium_months):
    """Monthly equated principal after moratorium; aggregated yearly."""
    total_months = int(tenure_years) * 12
    repay_months = max(1, total_months - int(moratorium_months))
    emi_principal = amount / repay_months
    bal = amount
    rows = []
    for y in range(1, int(tenure_years) + 1):
        opening, interest, principal = bal, 0.0, 0.0
        for m in range(12 * (y - 1) + 1, 12 * y + 1):
            interest += bal * rate / 100 / 12
            if m > moratorium_months and bal > 1e-9:
                p = min(emi_principal, bal)
                principal += p
                bal -= p
        rows.append({"year": y, "opening": opening, "interest": interest,
                     "principal": principal, "closing": bal})
    return rows


def irr(cashflows, lo=-0.99, hi=1.0):
    def npv(r):
        return sum(cf / (1 + r) ** i for i, cf in enumerate(cashflows))
    if npv(lo) * npv(hi) > 0:
        hi = 5.0
        if npv(lo) * npv(hi) > 0:
            return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def run_project(inp):
    p = dict(PROJECT_DEFAULTS)
    p.update(inp or {})
    n = int(p["years"])
    util = parse_utilisation(p["utilisation"], n)
    t = _f(p["tax_rate"]) / 100

    # --- working capital for year 1 decides margin money in project cost
    def wc_for(sales, year):
        growth = (1 + _f(p["cost_growth_pct"]) / 100) ** (year - 1)
        rm = sales * _f(p["rm_pct"]) / 100
        direct = rm + sales * (_f(p["power_pct"]) + _f(p["other_mfg_pct"])) / 100 + _f(p["wages"]) * growth
        inv = direct * _f(p["stock_days"]) / 365
        deb = sales * _f(p["debtor_days"]) / 365
        cred = rm * _f(p["creditor_days"]) / 365
        return inv, deb, cred

    s1 = _f(p["capacity_sales"]) * util[0] / 100
    inv1, deb1, cred1 = wc_for(s1, 1)
    wc_margin = max(0.0, (inv1 + deb1 - cred1) * _f(p["cc_margin_pct"]) / 100)

    fixed_cost = _f(p["land"]) + _f(p["building"]) + _f(p["plant_machinery"]) + _f(p["other_assets"])
    project_cost = fixed_cost + _f(p["preliminary_exp"]) + wc_margin
    term_loan = round(project_cost * _f(p["term_loan_pct"]) / 100, 2)
    subsidy = _f(p["subsidy"])
    promoter = project_cost - term_loan - subsidy

    cost_table = [
        ("Land", _f(p["land"])),
        ("Building / Civil works", _f(p["building"])),
        ("Plant & Machinery", _f(p["plant_machinery"])),
        ("Furniture, vehicles & other assets", _f(p["other_assets"])),
        ("Preliminary & pre-operative expenses", _f(p["preliminary_exp"])),
        ("Margin money for working capital", wc_margin),
    ]
    means_table = [
        ("Promoter's contribution", promoter),
        ("Term loan from bank", term_loan),
        ("Capital subsidy", subsidy),
    ]

    sched = loan_schedule(term_loan, _f(p["tl_rate"]), int(p["tenure_years"]), int(p["moratorium_months"]))
    sched_by_year = {r["year"]: r for r in sched}

    blocks = {
        "Building": (_f(p["building"]), _f(p["dep_building"])),
        "Plant & Machinery": (_f(p["plant_machinery"]), _f(p["dep_pm"])),
        "Other assets": (_f(p["other_assets"]), _f(p["dep_other"])),
    }
    wdv = {k: v[0] for k, v in blocks.items()}
    prelim_years = max(1, int(p["prelim_years"]))
    prelim_wo_each = _f(p["preliminary_exp"]) / prelim_years

    statements, extra, dep_rows = [], [], []
    cum_pat = 0.0
    for y in range(1, n + 1):
        growth = (1 + _f(p["cost_growth_pct"]) / 100) ** (y - 1)
        sales = _f(p["capacity_sales"]) * util[y - 1] / 100
        rm = sales * _f(p["rm_pct"]) / 100
        power = sales * _f(p["power_pct"]) / 100
        other_mfg = sales * _f(p["other_mfg_pct"]) / 100
        selling = sales * _f(p["selling_pct"]) / 100
        wages = _f(p["wages"]) * growth
        admin = _f(p["admin"]) * growth

        inv, deb, cred = wc_for(sales, y)
        wcg = inv + deb - cred
        cc = max(0.0, wcg * (1 - _f(p["cc_margin_pct"]) / 100))
        int_wc = cc * _f(p["cc_rate"]) / 100

        dep_detail = {}
        for k, (_, rate) in blocks.items():
            dep_detail[k] = wdv[k] * rate / 100
            wdv[k] -= dep_detail[k]
        dep = sum(dep_detail.values())
        dep_rows.append({"year": y, **dep_detail, "total": dep,
                         **{f"wdv_{k}": v for k, v in wdv.items()}})
        prelim_wo = prelim_wo_each if y <= prelim_years else 0.0

        s = sched_by_year.get(y, {"interest": 0, "principal": 0, "closing": 0})
        int_tl = s["interest"]
        principal = s["principal"]
        tl_closing = s["closing"]
        next_principal = sched_by_year.get(y + 1, {"principal": 0})["principal"]

        pbt = sales - (rm + power + other_mfg + selling + wages + admin) - dep - prelim_wo - int_wc - int_tl
        tax = max(0.0, pbt) * t
        pat = pbt - tax
        cum_pat += pat

        fs = blank_statement()
        fs.update({
            "sales": sales, "raw_material": rm, "power_fuel": power, "wages": wages,
            "other_mfg_exp": other_mfg, "depreciation": dep + prelim_wo,
            "admin_selling_exp": admin + selling, "interest": int_tl + int_wc, "tax": tax,
            "share_capital": promoter, "reserves": cum_pat + subsidy,
            "term_loans": max(0.0, tl_closing - next_principal),
            "current_maturities": min(next_principal, tl_closing),
            "bank_borrowings_wc": cc, "creditors": cred,
            "net_fixed_assets": _f(p["land"]) + sum(wdv.values()),
            "other_nca": _f(p["preliminary_exp"]) - prelim_wo_each * min(y, prelim_years),
            "inventory": inv, "receivables": deb,
        })
        d = derive(fs)
        fs["cash_bank"] = d["total_liabilities"] - d["total_assets"]  # balancing figure
        statements.append(fs)

        debt_service = int_tl + principal
        dscr = (pat + dep + prelim_wo + int_tl) / debt_service if debt_service > 0.0001 else None
        variable = rm + power + other_mfg + selling
        fixed = wages + admin + dep + prelim_wo + int_tl + int_wc
        contribution = sales - variable
        bep_pct = fixed / contribution * 100 if contribution > 0 else None
        cash_bep_pct = (fixed - dep - prelim_wo) / contribution * 100 if contribution > 0 else None
        extra.append({
            "year": y, "utilisation": util[y - 1], "selling_exp": selling, "admin_exp": admin,
            "int_tl": int_tl, "int_wc": int_wc, "principal": principal, "prelim_wo": prelim_wo,
            "dep": dep, "pat": pat, "cash_accrual": pat + dep + prelim_wo,
            "dscr": dscr, "variable_cost": variable, "fixed_cost": fixed,
            "contribution": contribution, "bep_pct": bep_pct,
            "bep_capacity": bep_pct * util[y - 1] / 100 if bep_pct is not None else None,
            "bep_sales": sales * bep_pct / 100 if bep_pct is not None else None,
            "cash_bep_pct": cash_bep_pct, "wcg": wcg, "cc": cc,
        })

    dscrs = [e["dscr"] for e in extra if e["dscr"] is not None and e["principal"] > 0]
    avg_dscr = None
    if dscrs:
        num = sum(e["pat"] + e["dep"] + e["prelim_wo"] + e["int_tl"] for e in extra if e["principal"] > 0)
        den = sum(e["int_tl"] + e["principal"] for e in extra if e["principal"] > 0)
        avg_dscr = num / den if den else None

    # project IRR: cash accruals + post-tax term-loan interest; terminal = residual block + WC margin
    cfs = [-project_cost]
    for i, e in enumerate(extra):
        cf = e["cash_accrual"] + e["int_tl"] * (1 - t)
        if i == n - 1:
            cf += statements[-1]["net_fixed_assets"] + wc_margin
        cfs.append(cf)
    project_irr = irr(cfs)
    r = _f(p["discount_rate"]) / 100
    npv = sum(cf / (1 + r) ** i for i, cf in enumerate(cfs))

    payback, cum = None, 0.0
    for e in extra:
        if cum + e["cash_accrual"] >= project_cost and e["cash_accrual"] > 0:
            payback = e["year"] - 1 + (project_cost - cum) / e["cash_accrual"]
            break
        cum += e["cash_accrual"]

    fy_labels = []
    try:
        start = int(str(p["first_year"]).split("-")[0])
        fy_labels = [f"FY {start + i}-{str(start + i + 1)[-2:]}" for i in range(n)]
    except ValueError:
        fy_labels = [f"Year {i + 1}" for i in range(n)]

    return {
        "inputs": p, "years": fy_labels, "statements": statements, "extra": extra,
        "schedule": sched, "dep_rows": dep_rows,
        "project_cost": project_cost, "cost_table": cost_table, "means_table": means_table,
        "term_loan": term_loan, "promoter": promoter, "subsidy": subsidy, "wc_margin": wc_margin,
        "avg_dscr": avg_dscr, "min_dscr": min(dscrs) if dscrs else None,
        "irr": project_irr, "npv": npv, "cashflows": cfs, "payback": payback,
        "flags": project_flags(statements, extra, avg_dscr, dscrs, promoter, project_cost),
    }


def project_flags(statements, extra, avg_dscr, dscrs, promoter, project_cost):
    flags = []
    if avg_dscr is not None and avg_dscr < 1.25:
        flags.append(("HIGH", f"Average DSCR {avg_dscr:.2f} is below the usual bank benchmark of 1.25."))
    if dscrs and min(dscrs) < 1.10:
        flags.append(("MEDIUM", f"Minimum DSCR {min(dscrs):.2f} is below 1.10 in at least one year."))
    if promoter / project_cost < 0.20:
        flags.append(("MEDIUM", f"Promoter contribution is {promoter / project_cost * 100:.1f}% "
                                "of project cost; banks usually expect 20-25%."))
    for i, fs in enumerate(statements):
        d = derive(fs)
        if fs["cash_bank"] < 0:
            flags.append(("HIGH", f"Year {i + 1}: cash balance is negative (Rs. {fs['cash_bank']:.2f} lakhs) - "
                                  "funding gap; review moratorium, tenure or promoter funding."))
        if d["pat"] < 0:
            flags.append(("MEDIUM", f"Year {i + 1}: projected net loss of Rs. {-d['pat']:.2f} lakhs."))
        if d["current_ratio"] is not None and d["current_ratio"] < 1.33 and i > 0:
            flags.append(("LOW", f"Year {i + 1}: current ratio {d['current_ratio']:.2f} below 1.33."))
    bep = [e["bep_pct"] for e in extra if e["bep_pct"] is not None]
    if bep and bep[min(2, len(bep) - 1)] > 75:
        flags.append(("MEDIUM", "Break-even exceeds 75% of operating sales in year 3 - thin safety margin."))
    if not flags:
        flags.append(("OK", "No red flags on standard bank benchmarks."))
    return flags
