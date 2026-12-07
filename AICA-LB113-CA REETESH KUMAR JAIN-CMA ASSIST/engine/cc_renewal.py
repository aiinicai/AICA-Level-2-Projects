"""
Module 2 - Cash Credit renewal / enhancement assessment from audited
financials (Rs. lakhs).

Takes 1-3 years of audited statements, projects the current year
(estimate) and next year (projection), and assesses working capital
limits by the Turnover (Nayak) method and MPBF Method II (Tandon),
with drawing power, holding period analysis and red flags.
"""
from .heads import blank_statement, derive, mpbf, turnover_method

CC_DEFAULTS = {
    "borrower_name": "XYZ Traders",
    "constitution": "Partnership firm",
    "activity": "Wholesale trading of electrical goods",
    "bank_name": "",
    "existing_limit": 50.0,
    "requested_limit": 75.0,
    "est_sales": 0.0,          # current year estimate; 0 = auto (+ growth)
    "proj_sales": 0.0,         # next year projection; 0 = auto
    "auto_growth_pct": 15.0,
    "cc_rate": 10.0,
    "tax_rate": 25.0,
    "drawings": 0.0,
    "capex": 0.0,
    "inventory_days": 0.0,      # 0 = keep last actual holding
    "debtor_days": 0.0,
    "creditor_days": 0.0,
    "method": "Auto",           # Auto / Turnover / MPBF
    # drawing power (latest stock statement)
    "dp_stock": 0.0,
    "dp_debtors_upto_90": 0.0,
    "dp_debtors_above_90": 0.0,
    "dp_creditors": 0.0,
    "stock_margin_pct": 25.0,
    "debtor_margin_pct": 40.0,
    # account conduct (optional)
    "credit_summation": 0.0,
    "avg_utilisation_pct": 0.0,
    "overdrawn_days": 0,
    "cheque_returns": 0,
    "gst_turnover": 0.0,
}

CC_FIELDS = [
    ("Borrower", [
        ("borrower_name", "Borrower name", "text"),
        ("constitution", "Constitution", "text"),
        ("activity", "Activity", "text"),
        ("bank_name", "Bank / Branch", "text"),
    ]),
    ("Limits (Rs. lakhs)", [
        ("existing_limit", "Existing CC limit", "num"),
        ("requested_limit", "Limit requested", "num"),
        ("cc_rate", "CC interest rate %", "num"),
        ("method", "Method (Auto: Turnover if limit up to Rs 5 cr)", "choice:Auto,Turnover,MPBF"),
    ]),
    ("Projection Assumptions", [
        ("est_sales", "Current year estimated sales (0 = auto)", "num"),
        ("proj_sales", "Next year projected sales (0 = auto)", "num"),
        ("auto_growth_pct", "Auto growth % if sales left 0", "num"),
        ("inventory_days", "Inventory days (0 = last actual)", "num"),
        ("debtor_days", "Debtor days (0 = last actual)", "num"),
        ("creditor_days", "Creditor days (0 = last actual)", "num"),
        ("tax_rate", "Tax rate %", "num"),
        ("drawings", "Drawings / dividend per year", "num"),
        ("capex", "Capital expenditure per year", "num"),
    ]),
    ("Latest Stock Statement (Drawing Power)", [
        ("dp_stock", "Stock (paid + unpaid)", "num"),
        ("dp_debtors_upto_90", "Debtors up to 90 days", "num"),
        ("dp_debtors_above_90", "Debtors above 90 days", "num"),
        ("dp_creditors", "Sundry creditors for goods", "num"),
        ("stock_margin_pct", "Margin on stock %", "num"),
        ("debtor_margin_pct", "Margin on debtors %", "num"),
    ]),
    ("Account Conduct (last 12 months, optional)", [
        ("credit_summation", "Credit summation in CC account", "num"),
        ("avg_utilisation_pct", "Average utilisation of limit %", "num"),
        ("overdrawn_days", "Number of days overdrawn", "int"),
        ("cheque_returns", "Inward cheque returns (count)", "int"),
        ("gst_turnover", "Turnover as per GST returns (latest year)", "num"),
    ]),
]


def _f(x):
    return float(x or 0)


def project_year(last, sales, limit, p, days):
    """Project one year from the previous statement at a given sales level."""
    d_last = derive(last)
    ratio = sales / last["sales"] if last.get("sales") else 1.0
    fs = blank_statement()
    for k in ("other_income", "raw_material", "power_fuel", "other_mfg_exp", "admin_selling_exp"):
        fs[k] = _f(last.get(k)) * ratio
    fs["wages"] = _f(last.get("wages")) * (1 + (ratio - 1) * 0.5)  # semi-variable
    fs["sales"] = sales
    fs["depreciation"] = _f(last.get("depreciation"))
    other_interest = max(0.0, _f(last.get("interest")) - _f(last.get("bank_borrowings_wc")) * _f(p["cc_rate"]) / 100)
    fs["interest"] = other_interest + limit * _f(p["cc_rate"]) / 100
    pbt = fs["sales"] + fs["other_income"] - (fs["raw_material"] + fs["power_fuel"] + fs["wages"]
                                             + fs["other_mfg_exp"] + fs["admin_selling_exp"]
                                             + fs["depreciation"] + fs["interest"])
    fs["tax"] = max(0.0, pbt) * _f(p["tax_rate"]) / 100
    pat = pbt - fs["tax"]

    fs["share_capital"] = _f(last.get("share_capital"))
    fs["reserves"] = _f(last.get("reserves")) + pat - _f(p["drawings"])
    fs["unsecured_loans"] = _f(last.get("unsecured_loans"))
    fs["term_loans"] = max(0.0, _f(last.get("term_loans")) - _f(last.get("current_maturities")))
    fs["current_maturities"] = min(_f(last.get("current_maturities")), _f(last.get("term_loans")))
    fs["other_lt_liab"] = _f(last.get("other_lt_liab"))
    direct = fs["raw_material"] + fs["power_fuel"] + fs["wages"] + fs["other_mfg_exp"]
    fs["inventory"] = direct * days["inventory"] / 365
    fs["receivables"] = sales * days["debtor"] / 365
    fs["creditors"] = fs["raw_material"] * days["creditor"] / 365
    fs["other_current_liab"] = _f(last.get("other_current_liab")) * ratio
    fs["other_current_assets"] = _f(last.get("other_current_assets")) * ratio
    fs["net_fixed_assets"] = max(0.0, _f(last.get("net_fixed_assets")) - fs["depreciation"] + _f(p["capex"]))
    fs["investments"] = _f(last.get("investments"))
    fs["other_nca"] = _f(last.get("other_nca"))
    fs["cash_bank"] = _f(last.get("cash_bank")) * ratio

    # Bank borrowing is the balancing figure: the working capital gap left after
    # creditors and the borrower's own long-term funds (NWC) = finance required.
    # If funds are surplus, borrowing is nil and the surplus sits in cash.
    fs["bank_borrowings_wc"] = 0.0
    d = derive(fs)
    gap = d["total_assets"] - d["total_liabilities"]
    if gap >= 0:
        fs["bank_borrowings_wc"] = gap
    else:
        fs["cash_bank"] += -gap
    return fs


def run_cc(actuals, year_labels, inp, qualifications=None):
    """
    actuals      : list of statements (oldest first) - audited figures
    year_labels  : labels for the actual years, e.g. ['FY 2023-24', 'FY 2024-25']
    inp          : dict of proposal inputs (see CC_DEFAULTS)
    """
    p = dict(CC_DEFAULTS)
    p.update(inp or {})
    if not actuals:
        raise ValueError("At least one year of audited financials is required.")
    last = actuals[-1]
    d_last = derive(last)
    if not last.get("sales"):
        raise ValueError("Sales of the latest audited year is zero - please check the extracted figures.")

    growth = 1 + _f(p["auto_growth_pct"]) / 100
    est_sales = _f(p["est_sales"]) or last["sales"] * growth
    proj_sales = _f(p["proj_sales"]) or est_sales * growth
    days = {
        "inventory": _f(p["inventory_days"]) or (d_last["inventory_days"] or 0),
        "debtor": _f(p["debtor_days"]) or (d_last["debtor_days"] or 0),
        "creditor": _f(p["creditor_days"]) or (d_last["creditor_days"] or 0),
    }
    existing = _f(p["existing_limit"])
    requested = _f(p["requested_limit"])
    est = project_year(last, est_sales, existing, p, days)
    proj = project_year(est, proj_sales, requested, p, days)

    labels = list(year_labels)
    try:
        y = int(labels[-1].replace("FY", "").strip().split("-")[0])
        est_label = f"FY {y + 1}-{str(y + 2)[-2:]} (Est.)"
        proj_label = f"FY {y + 2}-{str(y + 3)[-2:]} (Proj.)"
    except (ValueError, IndexError):
        est_label, proj_label = "Current Year (Est.)", "Next Year (Proj.)"
    statements = list(actuals) + [est, proj]
    all_labels = labels + [est_label, proj_label]
    kinds = ["Audited"] * len(actuals) + ["Estimated", "Projected"]

    tm = turnover_method(proj_sales, derive(proj)["nwc"])
    mp = mpbf(proj)
    method = p["method"]
    method_note = ""
    if method == "Auto":
        # Nayak Committee / RBI: turnover method applies to working-capital CREDIT LIMITS up to Rs. 5 crore
        # (the limit, not the turnover). Larger limits are assessed by MPBF (second method of lending).
        method = "Turnover" if max(requested, existing) <= 500 else "MPBF"
        method_note = ("Turnover method applied as the working capital limit does not exceed Rs. 5 crore "
                       "(Nayak Committee)." if method == "Turnover" else
                       "MPBF (second method of lending) applied as the limit exceeds Rs. 5 crore.")
    eligible = tm["eligible"] if method == "Turnover" else mp["mpbf"]
    recommended = float(int(min(requested, eligible)))  # round down to whole lakh

    dp = drawing_power(p, recommended or existing)
    holding = [{"label": l, **{k: derive(s)[k] for k in ("inventory_days", "debtor_days", "creditor_days")}}
               for l, s in zip(all_labels, statements)]

    result = {
        "inputs": p, "labels": all_labels, "kinds": kinds, "statements": statements,
        "n_actual": len(actuals), "days_used": days,
        "turnover": tm, "mpbf": mp, "method_used": method, "method_note": method_note,
        "eligible": eligible, "requested": requested, "existing": existing,
        "recommended": recommended, "dp": dp, "holding": holding,
        "qualifications": qualifications or [],
    }
    result["flags"] = cc_flags(result)
    return result


def drawing_power(p, sanctioned):
    stock = _f(p["dp_stock"])
    cred = _f(p["dp_creditors"])
    paid_stock = max(0.0, stock - cred)
    stock_dp = paid_stock * (1 - _f(p["stock_margin_pct"]) / 100)
    debt_dp = _f(p["dp_debtors_upto_90"]) * (1 - _f(p["debtor_margin_pct"]) / 100)
    total = stock_dp + debt_dp
    return {
        "stock": stock, "creditors": cred, "paid_stock": paid_stock, "stock_dp": stock_dp,
        "debtors_eligible": _f(p["dp_debtors_upto_90"]),
        "debtors_excluded": _f(p["dp_debtors_above_90"]), "debtor_dp": debt_dp,
        "total_dp": total, "sanctioned": sanctioned, "available": min(total, sanctioned),
        "provided": stock > 0 or _f(p["dp_debtors_upto_90"]) > 0,
    }


def cc_flags(r):
    flags = []
    st, n = r["statements"], r["n_actual"]
    ds = [derive(s) for s in st]
    p = r["inputs"]

    # trend in actuals
    if n >= 2:
        if st[n - 1]["sales"] < st[n - 2]["sales"]:
            flags.append(("HIGH", "Sales declined in the latest audited year "
                                  f"({st[n - 2]['sales']:.2f} -> {st[n - 1]['sales']:.2f})."))
        if ds[n - 1]["pbdit_margin"] is not None and ds[n - 2]["pbdit_margin"] is not None \
                and ds[n - 1]["pbdit_margin"] < ds[n - 2]["pbdit_margin"] - 1:
            flags.append(("MEDIUM", f"PBDIT margin fell from {ds[n - 2]['pbdit_margin']:.1f}% "
                                    f"to {ds[n - 1]['pbdit_margin']:.1f}%."))
        for key, name in (("debtor_days", "Debtor days"), ("inventory_days", "Inventory days")):
            a, b = ds[n - 2][key], ds[n - 1][key]
            if a and b and (b - a > 15 or b > a * 1.2):
                flags.append(("MEDIUM", f"{name} increased from {a:.0f} to {b:.0f} - "
                                        "possible slow-moving stock / collection issues."))
    for i in range(n):
        if ds[i]["pat"] < 0:
            flags.append(("HIGH", f"{r['labels'][i]}: net loss of Rs. {-ds[i]['pat']:.2f} lakhs."))
        if ds[i]["nwc"] < 0:
            flags.append(("HIGH", f"{r['labels'][i]}: negative NWC (Rs. {ds[i]['nwc']:.2f} lakhs) - "
                                  "short-term funds used for long-term purposes (possible diversion)."))
        if abs(ds[i]["bs_difference"]) > 0.5:
            flags.append(("MEDIUM", f"{r['labels'][i]}: balance sheet does not tally "
                                    f"(difference Rs. {ds[i]['bs_difference']:.2f} lakhs) - check extraction."))

    last_d = ds[n - 1]
    for key, dkey, name in (("inventory", "inventory_days", "Inventory"), ("debtor", "debtor_days", "Debtor"),
                            ("creditor", "creditor_days", "Creditor")):
        used, actual = r["days_used"][key], last_d[dkey]
        if actual and abs(used - actual) > max(10, 0.15 * actual):
            flags.append(("LOW", f"{name} days assumed at {used:.0f} against {actual:.0f} in the last audited "
                                 "year - keep supporting evidence (ageing, terms of trade) for the bank."))

    dp_ = ds[-1]
    if dp_["current_ratio"] is not None and dp_["current_ratio"] < 1.33:
        flags.append(("MEDIUM", f"Projected current ratio {dp_['current_ratio']:.2f} is below 1.33."))
    if dp_["tol_tnw"] is not None and dp_["tol_tnw"] > 4:
        flags.append(("MEDIUM", f"Projected TOL/TNW {dp_['tol_tnw']:.2f} exceeds 4."))
    growth = (st[-1]["sales"] / st[n - 1]["sales"] - 1) * 100 if st[n - 1]["sales"] else 0
    if growth > 50:
        flags.append(("MEDIUM", f"Projected sales are {growth:.0f}% above last audited sales over two years - "
                                "projections look aggressive; obtain order book / support."))
    tm = r["turnover"]
    if r["method_used"] == "Turnover" and tm["actual_nwc"] > tm["min_margin"] + 0.005:
        flags.append(("INFO", f"Projected NWC Rs. {tm['actual_nwc']:.2f} lakhs is more than the 5% minimum margin; "
                              f"eligibility is 25% of turnover less NWC (Rs. {tm['eligible']:.2f} lakhs) instead of "
                              f"20% of turnover (Rs. {tm['twenty_pct']:.2f} lakhs)."))
    if r["requested"] > r["eligible"]:
        flags.append(("MEDIUM", f"Requested limit Rs. {r['requested']:.2f} lakhs exceeds assessed eligibility "
                                f"Rs. {r['eligible']:.2f} lakhs ({r['method_used']} method)."))

    cs = _f(p["credit_summation"])
    if cs and st[n - 1]["sales"]:
        pct = cs / st[n - 1]["sales"] * 100
        if pct < 70:
            flags.append(("HIGH", f"Credit summation is only {pct:.0f}% of audited sales - "
                                  "sales may be routed through other accounts."))
    util = _f(p["avg_utilisation_pct"])
    if util and util < 50:
        flags.append(("LOW", f"Average utilisation {util:.0f}% is low - enhancement need not evident."))
    if util and util > 95:
        flags.append(("INFO", f"Average utilisation {util:.0f}% - limit fully used, supports enhancement."))
    if int(_f(p["overdrawn_days"])) > 30:
        flags.append(("HIGH", f"Account overdrawn for {int(_f(p['overdrawn_days']))} days in the year."))
    if int(_f(p["cheque_returns"])) > 3:
        flags.append(("MEDIUM", f"{int(_f(p['cheque_returns']))} inward cheque returns."))
    gst = _f(p["gst_turnover"])
    if gst and st[n - 1]["sales"] and abs(gst - st[n - 1]["sales"]) / st[n - 1]["sales"] > 0.10:
        flags.append(("HIGH", f"GST turnover Rs. {gst:.2f} lakhs differs from audited sales "
                              f"Rs. {st[n - 1]['sales']:.2f} lakhs by more than 10%."))
    dp = r["dp"]
    if dp["provided"] and dp["total_dp"] < r["recommended"]:
        flags.append(("MEDIUM", f"Present drawing power Rs. {dp['total_dp']:.2f} lakhs is below the "
                                f"recommended limit Rs. {r['recommended']:.2f} lakhs."))
    if dp["provided"] and dp["debtors_excluded"] > 0.25 * (dp["debtors_eligible"] + dp["debtors_excluded"]):
        flags.append(("MEDIUM", "More than 25% of debtors are older than 90 days."))
    for q in r["qualifications"]:
        sev = "MEDIUM" if q.startswith("'emphasis of matter'") else "HIGH"
        flags.append((sev, f"Audit report: {q}"))
    if not flags:
        flags.append(("OK", "No red flags on standard bank benchmarks."))
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3, "OK": 4}
    return sorted(flags, key=lambda f: order[f[0]])
