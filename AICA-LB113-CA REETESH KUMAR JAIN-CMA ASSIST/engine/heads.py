"""
Standard CMA heads used across the tool (all amounts in Rs. lakhs).

Every financial statement in the tool (audited actuals, estimates and
projections) is held as a dict {head_key: value}. Derived figures such as
PBT, TNW, NWC and ratios are computed by `derive()` so that every module
(project report, CC renewal, Excel/Word writers) uses one consistent logic.
"""

OPERATING_HEADS = [
    ("sales", "Net Sales / Revenue from Operations"),
    ("other_income", "Other Income"),
    ("raw_material", "Raw Material / Purchases Consumed"),
    ("power_fuel", "Power & Fuel"),
    ("wages", "Wages, Salaries & Employee Cost"),
    ("other_mfg_exp", "Other Manufacturing / Direct Expenses"),
    ("depreciation", "Depreciation & Amortisation"),
    ("admin_selling_exp", "Administrative, Selling & Other Expenses"),
    ("interest", "Interest & Finance Charges"),
    ("tax", "Provision for Tax"),
]

LIABILITY_HEADS = [
    ("share_capital", "Share / Partners' / Proprietor's Capital"),
    ("reserves", "Reserves & Surplus"),
    ("unsecured_loans", "Unsecured Loans (Promoters / Quasi-equity)"),
    ("term_loans", "Term Loans (excl. current maturities)"),
    ("other_lt_liab", "Other Long-term Liabilities & Provisions"),
    ("bank_borrowings_wc", "Short-term Bank Borrowings (CC / OD / WCDL)"),
    ("creditors", "Sundry Creditors (Trade Payables)"),
    ("current_maturities", "Current Maturities of Term Loans"),
    ("other_current_liab", "Other Current Liabilities & Provisions"),
]

ASSET_HEADS = [
    ("net_fixed_assets", "Net Fixed Assets (incl. CWIP)"),
    ("investments", "Investments"),
    ("other_nca", "Other Non-current Assets (incl. debtors > 6 months)"),
    ("inventory", "Inventory (Stock)"),
    ("receivables", "Receivables (Sundry Debtors)"),
    ("cash_bank", "Cash & Bank Balances"),
    ("other_current_assets", "Other Current Assets / Loans & Advances"),
]

ALL_HEADS = OPERATING_HEADS + LIABILITY_HEADS + ASSET_HEADS
HEAD_KEYS = [k for k, _ in ALL_HEADS]
HEAD_LABEL = dict(ALL_HEADS)


def blank_statement():
    return {k: 0.0 for k in HEAD_KEYS}


def _div(a, b):
    return a / b if b else None


def derive(fs):
    """Return a dict of derived totals and ratios for one year's statement."""
    g = lambda k: float(fs.get(k, 0) or 0)
    d = {}
    d["direct_cost"] = g("raw_material") + g("power_fuel") + g("wages") + g("other_mfg_exp")
    d["total_cost_excl_dep_int"] = d["direct_cost"] + g("admin_selling_exp")
    d["pbdit"] = g("sales") + g("other_income") - d["total_cost_excl_dep_int"]
    d["pbit"] = d["pbdit"] - g("depreciation")
    d["pbt"] = d["pbit"] - g("interest")
    d["pat"] = d["pbt"] - g("tax")
    d["cash_accruals"] = d["pat"] + g("depreciation")

    d["tnw"] = g("share_capital") + g("reserves")
    d["atnw"] = d["tnw"] + g("unsecured_loans")  # adjusted TNW (quasi-equity)
    d["tca"] = g("inventory") + g("receivables") + g("cash_bank") + g("other_current_assets")
    d["ocl"] = g("creditors") + g("current_maturities") + g("other_current_liab")
    d["tcl"] = d["ocl"] + g("bank_borrowings_wc")
    d["nwc"] = d["tca"] - d["tcl"]
    d["wcg"] = d["tca"] - d["ocl"]
    d["tol"] = g("unsecured_loans") + g("term_loans") + g("other_lt_liab") + d["tcl"]
    d["total_liabilities"] = d["tnw"] + d["tol"]
    d["total_assets"] = g("net_fixed_assets") + g("investments") + g("other_nca") + d["tca"]
    d["bs_difference"] = round(d["total_assets"] - d["total_liabilities"], 2)
    d["lt_sources"] = d["tnw"] + g("unsecured_loans") + g("term_loans") + g("other_lt_liab")
    d["lt_uses"] = g("net_fixed_assets") + g("investments") + g("other_nca")

    sales = g("sales")
    d["current_ratio"] = _div(d["tca"], d["tcl"])
    d["tol_tnw"] = _div(d["tol"], d["tnw"])
    d["tol_atnw"] = _div(d["tol"] - g("unsecured_loans"), d["atnw"])
    d["interest_coverage"] = _div(d["pbdit"], g("interest"))
    d["pbdit_margin"] = _div(d["pbdit"] * 100, sales)
    d["pat_margin"] = _div(d["pat"] * 100, sales)
    d["inventory_days"] = _div(g("inventory") * 365, d["direct_cost"])
    d["debtor_days"] = _div(g("receivables") * 365, sales)
    d["creditor_days"] = _div(g("creditors") * 365, g("raw_material"))
    d["bank_finance_to_tca"] = _div(g("bank_borrowings_wc") * 100, d["tca"])
    d["asset_turnover"] = _div(sales, d["total_assets"])
    return d


RATIO_ROWS = [
    ("current_ratio", "Current Ratio (times)", "{:.2f}"),
    ("tol_tnw", "TOL / TNW (times)", "{:.2f}"),
    ("tol_atnw", "TOL / Adjusted TNW (times)", "{:.2f}"),
    ("interest_coverage", "Interest Coverage - PBDIT/Interest (times)", "{:.2f}"),
    ("pbdit_margin", "PBDIT Margin (%)", "{:.2f}"),
    ("pat_margin", "PAT Margin (%)", "{:.2f}"),
    ("inventory_days", "Inventory Holding (days of direct cost)", "{:.0f}"),
    ("debtor_days", "Debtors Collection Period (days)", "{:.0f}"),
    ("creditor_days", "Creditors Payment Period (days)", "{:.0f}"),
    ("bank_finance_to_tca", "Bank Finance to Current Assets (%)", "{:.1f}"),
    ("asset_turnover", "Sales / Total Assets (times)", "{:.2f}"),
]


def fmt(v, pattern="{:,.2f}"):
    if v is None:
        return "-"
    try:
        return pattern.format(v)
    except (ValueError, TypeError):
        return str(v)


def funds_flow(prev, cur):
    """CMA Form VI style funds flow between two consecutive statements."""
    g0 = lambda k: float(prev.get(k, 0) or 0)
    g1 = lambda k: float(cur.get(k, 0) or 0)
    d1 = derive(cur)
    d0 = derive(prev)
    pat = d1["pat"]
    dep = g1("depreciation")
    other_reserve_change = (g1("reserves") - g0("reserves")) - pat
    delta = lambda k: g1(k) - g0(k)

    src = {
        "Net Profit after Tax": pat,
        "Depreciation": dep,
        "Increase in Capital / Other Reserves": max(0, delta("share_capital") + other_reserve_change),
        "Increase in Term Loans": max(0, delta("term_loans")),
        "Increase in Unsecured Loans": max(0, delta("unsecured_loans")),
        "Increase in Other LT Liabilities": max(0, delta("other_lt_liab")),
    }
    capex = delta("net_fixed_assets") + dep
    uses = {
        "Capital Expenditure (net)": max(0, capex),
        "Decrease in Capital / Drawings": max(0, -(delta("share_capital") + other_reserve_change)),
        "Decrease in Term Loans": max(0, -delta("term_loans")),
        "Decrease in Unsecured Loans": max(0, -delta("unsecured_loans")),
        "Decrease in Other LT Liabilities": max(0, -delta("other_lt_liab")),
        "Increase in Investments / Other Non-current Assets": max(0, delta("investments") + delta("other_nca")),
    }
    # negative movements on the asset side are a source
    if capex < 0:
        src["Sale / Reduction of Fixed Assets"] = -capex
    if delta("investments") + delta("other_nca") < 0:
        src["Reduction in Investments / Other NCA"] = -(delta("investments") + delta("other_nca"))
    lt_surplus = sum(src.values()) - sum(uses.values())
    return {
        "sources": src,
        "uses": uses,
        "lt_surplus": lt_surplus,
        "increase_tca": d1["tca"] - d0["tca"],
        "increase_ocl": d1["ocl"] - d0["ocl"],
        "increase_bank": g1("bank_borrowings_wc") - g0("bank_borrowings_wc"),
        "increase_nwc": d1["nwc"] - d0["nwc"],
    }


def mpbf(fs, min_nwc_pct=25.0):
    """CMA Form V - Maximum Permissible Bank Finance, Tandon Method II."""
    d = derive(fs)
    tca = d["tca"]
    ocl = d["ocl"]
    wcg = tca - ocl
    min_nwc = tca * min_nwc_pct / 100
    actual_nwc = d["nwc"]
    item7 = wcg - min_nwc
    item8 = wcg - actual_nwc
    return {
        "tca": tca,
        "ocl": ocl,
        "wcg": wcg,
        "min_nwc": min_nwc,
        "actual_nwc": actual_nwc,
        "item7": item7,
        "item8": item8,
        "mpbf": max(0.0, min(item7, item8)),
        "excess_borrowing": fs.get("bank_borrowings_wc", 0) - max(0.0, min(item7, item8)),
    }


def turnover_method(projected_sales, projected_nwc, wc_pct=25.0, margin_pct=5.0):
    """Nayak Committee turnover method (MSME limits up to Rs. 5 crore)."""
    wc_req = projected_sales * wc_pct / 100
    min_margin = projected_sales * margin_pct / 100
    margin_used = max(min_margin, projected_nwc)
    eligible = max(0.0, wc_req - margin_used)
    return {
        "projected_sales": projected_sales,
        "wc_requirement": wc_req,
        "min_margin": min_margin,
        "actual_nwc": projected_nwc,
        "margin_used": margin_used,
        "eligible": eligible,
        "twenty_pct": projected_sales * (wc_pct - margin_pct) / 100,
        "req_less_nwc": wc_req - projected_nwc,
    }
