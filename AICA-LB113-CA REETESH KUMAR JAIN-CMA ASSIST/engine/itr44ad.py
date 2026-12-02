"""
Module 4 - Provisional financial statements for assessees under the
presumptive scheme (Section 44AD) who do not maintain full books.

The ITR figures (turnover, presumptive income, stock, debtors, creditors,
cash & bank) are LOCKED - the tool never changes them. The P&L is built by
working back from an assumed gross profit ratio to the declared net profit,
and the balance sheet from the ITR's financial particulars plus the
assessee's own schedules of fixed assets, investments and current assets.
The capital account ties the years together; any gap is shown openly.

All amounts in Rs. lakhs.
"""
import json
import re

from .heads import blank_statement, derive

TEMPLATES = {
    "Trader": {"gp_pct": 10.0, "cogs_materials": 100.0, "cogs_wages": 0.0, "cogs_power": 0.0, "cogs_other": 0.0,
               "ind_salaries": 40.0, "ind_rent": 20.0, "ind_admin": 40.0},
    "Manufacturer": {"gp_pct": 22.0, "cogs_materials": 78.0, "cogs_wages": 12.0, "cogs_power": 6.0, "cogs_other": 4.0,
                     "ind_salaries": 40.0, "ind_rent": 15.0, "ind_admin": 45.0},
    "Service provider": {"gp_pct": 40.0, "cogs_materials": 20.0, "cogs_wages": 60.0, "cogs_power": 5.0,
                         "cogs_other": 15.0, "ind_salaries": 45.0, "ind_rent": 20.0, "ind_admin": 35.0},
}

BALANCING_OPTIONS = ["Capital account (derive drawings)", "Loans & advances / other liabilities"]

GENERAL_DEFAULTS = {
    "assessee_name": "Sharma Traders",
    "constitution": "Proprietorship",
    "proprietor": "Mr. R. Sharma",
    "activity": "Retail trading of hardware",
    "activity_type": "Trader",
    "balancing": BALANCING_OPTIONS[0],
    "opening_capital": 0.0,      # first year; 0 = derive from first year's drawings
    "opening_stock": 0.0,        # first year; 0 = same as closing stock
    "min_drawings": 3.0,         # household drawings expected per year
    "dep_rate": 15.0,            # used only when no fixed-asset schedule is given
    **TEMPLATES["Trader"],
}

GENERAL_FIELDS = [
    ("Assessee", [
        ("assessee_name", "Name of the assessee / business", "text"),
        ("constitution", "Constitution", "choice:Proprietorship,Partnership firm,HUF"),
        ("proprietor", "Proprietor / partners", "text"),
        ("activity", "Nature of business", "text"),
        ("activity_type", "Activity type (sets default ratios)", "choice:Trader,Manufacturer,Service provider"),
    ]),
    ("Gross profit & expense ratios (editable)", [
        ("gp_pct", "Gross profit % of turnover", "num"),
        ("cogs_materials", "Cost of sales: materials / purchases %", "num"),
        ("cogs_wages", "Cost of sales: direct wages %", "num"),
        ("cogs_power", "Cost of sales: power & fuel %", "num"),
        ("cogs_other", "Cost of sales: other direct expenses %", "num"),
        ("ind_salaries", "Indirect expenses: salaries %", "num"),
        ("ind_rent", "Indirect expenses: rent %", "num"),
        ("ind_admin", "Indirect expenses: admin, selling & others %", "num"),
    ]),
    ("Opening position & method", [
        ("opening_capital", "Opening capital - first year (0 = derive)", "num"),
        ("opening_stock", "Opening stock - first year (0 = same as closing)", "num"),
        ("balancing", "Balancing figure goes to", "choice:" + ",".join(BALANCING_OPTIONS)),
        ("min_drawings", "Minimum household drawings expected per year", "num"),
        ("dep_rate", "Depreciation % (only if no fixed-asset schedule)", "num"),
    ]),
]

# (key, label, section) - one column per year in the GUI
YEAR_FIELDS = [
    ("fy", "Financial year (e.g. FY 2024-25)", "ITR - turnover & income", "text"),
    ("turnover_digital", "Turnover received by bank / digital (6%)", "ITR - turnover & income", "num"),
    ("turnover_cash", "Turnover received in cash / other mode (8%)", "ITR - turnover & income", "num"),
    ("net_profit", "Presumptive income declared u/s 44AD", "ITR - turnover & income", "num"),
    ("opening_stock_y", "Opening stock (0 = previous year's closing)", "Trading account (fill if known)", "num"),
    ("purchases", "Purchases (0 = derive from GP %)", "Trading account (fill if known)", "num"),
    ("itr_capital", "Own capital as per ITR (closing, optional)", "ITR - financial particulars", "num"),
    ("cc_balance", "Secured loan: CC / OD closing balance", "ITR - financial particulars", "num"),
    ("tl_balance", "Secured loan: term / vehicle loan balance", "ITR - financial particulars", "num"),
    ("unsecured_loans", "Unsecured loans", "ITR - financial particulars", "num"),
    ("creditors", "Sundry creditors", "ITR - financial particulars", "num"),
    ("other_liab", "Advances received / other liabilities", "ITR - financial particulars", "num"),
    ("fixed_assets", "Fixed assets as per ITR (used if no schedule)", "ITR - financial particulars", "num"),
    ("investments", "Investments (if no schedule entered)", "ITR - financial particulars", "num"),
    ("stock", "Stock-in-trade (closing)", "ITR - financial particulars", "num"),
    ("debtors", "Sundry debtors", "ITR - financial particulars", "num"),
    ("bank", "Balance with banks", "ITR - financial particulars", "num"),
    ("cash", "Cash in hand", "ITR - financial particulars", "num"),
    ("loans_adv", "Loans, advances & other assets (if no schedule)", "ITR - financial particulars", "num"),
    ("cc_interest", "Interest paid on CC / OD (bank statement)", "Bank & assessee information", "num"),
    ("tl_interest", "Interest paid on term / vehicle loans", "Bank & assessee information", "num"),
    ("drawings", "Drawings (used when balancing to loans & advances)", "Bank & assessee information", "num"),
    ("capital_introduced", "Fresh capital introduced", "Bank & assessee information", "num"),
    ("gp_override", "GP % for this year (0 = general GP %)", "Bank & assessee information", "num"),
    ("gst_turnover", "Turnover as per GST returns", "Cross-checks (optional)", "num"),
    ("credit_summation", "Credits in bank / CC account", "Cross-checks (optional)", "num"),
    ("stock_statement", "Stock as per stock statement given to bank", "Cross-checks (optional)", "num"),
]
YEAR_DEFAULT = {k: (0.0 if t == "num" else "") for k, _, _, t in YEAR_FIELDS}

FA_COLUMNS = [("year", "Year"), ("asset", "Asset"), ("opening", "Opening WDV"), ("add_full", "Additions (180+ days)"),
              ("add_half", "Additions (< 180 days)"), ("deletions", "Sale / deletion"), ("rate", "Dep. rate %")]
INV_COLUMNS = [("year", "Year"), ("particulars", "Particulars"), ("kind", "Non-current / Current"),
               ("amount", "Amount")]
CA_CATEGORIES = ["Stock (breakup)", "Debtors up to 6 months", "Debtors over 6 months", "Loans & advances",
                 "Deposits (non-current)", "Other current assets"]
CA_COLUMNS = [("year", "Year"), ("particulars", "Particulars"), ("category", "Category"), ("amount", "Amount")]


def _f(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def fa_detail(r):
    """Income-tax style WDV: full rate on (opening + additions used 180 days or more - deletions),
    half rate on additions used less than 180 days. Deletions beyond the full-rate block reduce the
    half-rate additions."""
    rate = _f(r.get("rate")) / 100
    opening, add_full, add_half, dels = (_f(r.get(k)) for k in ("opening", "add_full", "add_half", "deletions"))
    total = opening + add_full + add_half - dels
    full_base = max(0.0, opening + add_full - dels)
    half_base = max(0.0, add_half - max(0.0, dels - opening - add_full))
    dep_full = full_base * rate
    dep_half = half_base * rate / 2
    dep = dep_full + dep_half
    return {"total": total, "dep_full": dep_full, "dep_half": dep_half, "dep": dep, "closing": total - dep}


def fa_row_calc(r):
    d = fa_detail(r)
    return d["dep"], d["closing"]


def sample_case():
    """Dummy 2-year proprietor case used for demos and tests."""
    years = [
        {**YEAR_DEFAULT, "fy": "FY 2023-24", "turnover_digital": 142.0, "turnover_cash": 18.0, "net_profit": 11.2,
         "cc_balance": 24.6, "unsecured_loans": 4.0, "creditors": 14.5, "stock": 32.0,
         "debtors": 21.0, "bank": 2.1, "cash": 1.4, "cc_interest": 2.35, "gst_turnover": 158.5,
         "credit_summation": 151.0, "stock_statement": 33.0},
        {**YEAR_DEFAULT, "fy": "FY 2024-25", "turnover_digital": 171.0, "turnover_cash": 19.0, "net_profit": 13.6,
         "cc_balance": 24.9, "tl_balance": 3.2, "unsecured_loans": 4.0, "creditors": 17.8, "other_liab": 0.6,
         "stock": 38.5, "debtors": 26.0, "bank": 2.6, "cash": 1.2, "cc_interest": 2.5, "tl_interest": 0.3,
         "gst_turnover": 189.2, "credit_summation": 182.0, "stock_statement": 39.0},
    ]
    schedules = {
        "fixed_assets": [
            {"year": "FY 2023-24", "asset": "Furniture & fixtures", "opening": 3.2, "add_full": 0, "add_half": 0,
             "deletions": 0, "rate": 10},
            {"year": "FY 2023-24", "asset": "Computer", "opening": 0.6, "add_full": 0, "add_half": 0.4,
             "deletions": 0, "rate": 40},
            {"year": "FY 2024-25", "asset": "Delivery vehicle", "opening": 0, "add_full": 4.5, "add_half": 0,
             "deletions": 0, "rate": 15},
        ],
        "investments": [
            {"year": "FY 2023-24", "particulars": "Fixed deposit (lien to bank)", "kind": "Non-current", "amount": 2.0},
            {"year": "FY 2024-25", "particulars": "Fixed deposit (lien to bank)", "kind": "Non-current", "amount": 2.0},
        ],
        "current_assets": [
            {"year": "FY 2024-25", "particulars": "Debtors - up to 6 months", "category": "Debtors up to 6 months",
             "amount": 23.5},
            {"year": "FY 2024-25", "particulars": "Debtors - over 6 months", "category": "Debtors over 6 months",
             "amount": 2.5},
            {"year": "FY 2024-25", "particulars": "Advance to suppliers", "category": "Loans & advances", "amount": 1.8},
            {"year": "FY 2024-25", "particulars": "Shop rent deposit", "category": "Deposits (non-current)",
             "amount": 1.0},
            {"year": "FY 2024-25", "particulars": "GST input credit", "category": "Other current assets",
             "amount": 0.7},
            {"year": "FY 2023-24", "particulars": "Advance to suppliers", "category": "Loans & advances", "amount": 1.2},
            {"year": "FY 2023-24", "particulars": "Shop rent deposit", "category": "Deposits (non-current)",
             "amount": 1.0},
        ],
    }
    general = dict(GENERAL_DEFAULTS)
    general.update({"opening_capital": 15.0, "opening_stock": 29.0, "gp_pct": 12.0})
    return {"general": general, "years": years, "schedules": schedules}


# ------------------------------------------------------------------ engine
def run_44ad(case):
    g = dict(GENERAL_DEFAULTS)
    g.update(case.get("general") or {})
    years = case.get("years") or []
    sch = case.get("schedules") or {}
    if not years:
        raise ValueError("Enter at least one year's ITR figures.")
    out_years, statements, labels, flags = [], [], [], []
    prev_capital, prev_stock = None, None
    fa_register = {}  # asset -> closing WDV carried to the next year

    for i, y0 in enumerate(years):
        y = dict(YEAR_DEFAULT)
        y.update(y0)
        fy = str(y.get("fy") or f"Year {i + 1}").strip()
        tag = fy
        sales = _f(y["turnover_digital"]) + _f(y["turnover_cash"])
        np_ = _f(y["net_profit"])
        if sales <= 0:
            raise ValueError(f"{fy}: turnover is zero - enter the turnover as per ITR.")

        # ---------------- schedules for this year
        user_rows = [dict(r) for r in sch.get("fixed_assets", []) if str(r.get("year")).strip() == fy]
        fa_notes, fa_rows, seen = [], [], set()
        for r in user_rows:
            key = str(r.get("asset", "")).strip().lower()
            if key in fa_register:
                prev = fa_register[key]
                if abs(_f(r.get("opening")) - prev["closing"]) > 0.005:
                    fa_notes.append(f"Opening WDV of {r.get('asset')} taken as last year's closing "
                                    f"Rs. {prev['closing']:.2f} lakhs (entered {_f(r.get('opening')):.2f}).")
                r["opening"] = round(prev["closing"], 4)
                if not _f(r.get("rate")):
                    r["rate"] = prev["rate"]
            r["carried"] = False
            fa_rows.append(r)
            seen.add(key)
        for key, prev in fa_register.items():
            if key not in seen and prev["closing"] > 0.0001:
                fa_rows.append({"year": fy, "asset": prev["asset"], "opening": round(prev["closing"], 4),
                                "add_full": 0.0, "add_half": 0.0, "deletions": 0.0, "rate": prev["rate"],
                                "carried": True})
        fa_calc = [{**r, **fa_detail(r)} for r in fa_rows]
        if fa_rows:
            dep = sum(r["dep"] for r in fa_calc)
            fixed_assets = sum(r["closing"] for r in fa_calc)
            dep_basis = "schedule of fixed assets (WDV, income-tax rates)"
            fa_register = {str(r.get("asset", "")).strip().lower(): {"asset": r.get("asset"), "rate": _f(r.get("rate")),
                                                                       "closing": r["closing"]} for r in fa_calc}
            itr_fa = _f(y["fixed_assets"])
            if itr_fa and abs(itr_fa - fixed_assets) > 0.05:
                fa_notes.append(f"MEDIUM|Fixed assets as per ITR Rs. {itr_fa:.2f} lakhs differ from the schedule "
                                f"Rs. {fixed_assets:.2f} lakhs.")
        else:
            fixed_assets = _f(y["fixed_assets"])
            rate = _f(g["dep_rate"])
            dep = fixed_assets * rate / (100 - rate) if 0 < rate < 100 else 0.0
            dep_basis = f"estimated at {rate:g}% WDV on ITR fixed assets"
        inv_rows = [r for r in sch.get("investments", []) if str(r.get("year")).strip() == fy]
        if inv_rows:
            inv_nc = sum(_f(r["amount"]) for r in inv_rows if not str(r.get("kind", "")).lower().startswith("current"))
            inv_cur = sum(_f(r["amount"]) for r in inv_rows if str(r.get("kind", "")).lower().startswith("current"))
        else:
            inv_nc, inv_cur = _f(y["investments"]), 0.0
        ca_rows = [r for r in sch.get("current_assets", []) if str(r.get("year")).strip() == fy]
        cat = lambda c: sum(_f(r["amount"]) for r in ca_rows if r.get("category") == c)
        has = lambda c: any(r.get("category") == c for r in ca_rows)

        # ---------------- profit & loss
        stock_close = _f(y["stock"])
        stock_open_given = _f(y["opening_stock_y"])
        stock_open = stock_open_given or (prev_stock if prev_stock is not None
                                          else (_f(g["opening_stock"]) or stock_close))
        if stock_open_given and prev_stock is not None and abs(stock_open_given - prev_stock) > 0.005:
            fa_notes.append(f"MEDIUM|Opening stock Rs. {stock_open_given:.2f} lakhs differs from last year's closing "
                            f"stock Rs. {prev_stock:.2f} lakhs.")
        gp_pct = _f(y["gp_override"]) or _f(g["gp_pct"])
        interest = _f(y["cc_interest"]) + _f(y["tl_interest"])
        tot_c = sum(_f(g[k]) for k in ("cogs_materials", "cogs_wages", "cogs_power", "cogs_other")) or 100
        purchases_given = _f(y["purchases"])
        other_income = 0.0
        gp_raised = False
        if purchases_given > 0:
            purchases = purchases_given
            materials = stock_open + purchases - stock_close
            m_share = _f(g["cogs_materials"]) or tot_c
            d_wages = materials * _f(g["cogs_wages"]) / m_share
            power = materials * _f(g["cogs_power"]) / m_share
            other_direct = materials * _f(g["cogs_other"]) / m_share
            cogs = materials + d_wages + power + other_direct
            gp = sales - cogs
            gp_basis = "purchases as furnished by the assessee"
            indirect = gp - np_ - interest - dep
            if indirect < 0:
                other_income = -indirect
                indirect = 0.0
                fa_notes.append(f"HIGH|With the purchases given, gross profit Rs. {gp:.2f} lakhs is less than declared "
                                f"profit + interest + depreciation; Rs. {other_income:.2f} lakhs shown as other income "
                                "(balancing) - check purchases and stock.")
        else:
            gp = sales * gp_pct / 100
            min_indirect = sales * 0.005
            need = np_ + interest + dep + min_indirect
            gp_raised = gp < need
            if gp_raised:
                gp = need
            cogs = sales - gp
            materials = cogs * _f(g["cogs_materials"]) / tot_c
            d_wages = cogs * _f(g["cogs_wages"]) / tot_c
            power = cogs * _f(g["cogs_power"]) / tot_c
            other_direct = cogs * _f(g["cogs_other"]) / tot_c
            purchases = materials + stock_close - stock_open
            gp_basis = f"gross profit estimated at {gp / sales * 100:.2f}% of turnover"
            indirect = gp - np_ - interest - dep
        tot_i = sum(_f(g[k]) for k in ("ind_salaries", "ind_rent", "ind_admin")) or 100
        salaries = indirect * _f(g["ind_salaries"]) / tot_i
        rent = indirect * _f(g["ind_rent"]) / tot_i
        admin = indirect * _f(g["ind_admin"]) / tot_i

        # ---------------- balance sheet
        debtors_total = _f(y["debtors"])
        over6 = min(cat("Debtors over 6 months"), debtors_total)
        receivables = debtors_total - over6
        if has("Loans & advances") or has("Other current assets"):
            other_ca = cat("Loans & advances") + cat("Other current assets")
        else:
            other_ca = _f(y["loans_adv"])
        other_ca += inv_cur
        deposits = cat("Deposits (non-current)")
        other_nca = over6 + deposits
        cash_bank = _f(y["bank"]) + _f(y["cash"])
        outside = (_f(y["unsecured_loans"]) + _f(y["tl_balance"]) + _f(y["cc_balance"]) + _f(y["creditors"])
                   + _f(y["other_liab"]))
        assets = fixed_assets + inv_nc + other_nca + stock_close + receivables + cash_bank + other_ca
        introduced = _f(y["capital_introduced"])
        opening_cap = prev_capital if prev_capital is not None else (_f(g["opening_capital"]) or None)
        balancing_head, balancing_amt = None, 0.0
        extra_cl, extra_ca = 0.0, 0.0

        if g["balancing"] == BALANCING_OPTIONS[0] or opening_cap is None and not _f(y["drawings"]):
            closing_cap = assets - outside
            if opening_cap is None:
                drawings = _f(y["drawings"])
                opening_cap = closing_cap - np_ - introduced + drawings
                cap_note = "opening capital derived from closing capital"
            else:
                drawings = opening_cap + np_ + introduced - closing_cap
                cap_note = "drawings derived as the balancing figure"
        else:
            drawings = _f(y["drawings"])
            if opening_cap is None:
                opening_cap = (_f(y["itr_capital"]) or (assets - outside)) - np_ - introduced + drawings
            closing_cap = opening_cap + np_ + introduced - drawings
            diff = assets - outside - closing_cap
            if diff > 0.005:
                extra_cl, balancing_head = diff, "Other liabilities (balancing figure)"
            elif diff < -0.005:
                extra_ca, balancing_head = -diff, "Loans & advances (balancing figure)"
            balancing_amt = abs(diff)
            cap_note = "drawings as given; difference taken to " + (balancing_head or "nil")

        fs = blank_statement()
        fs.update({
            "sales": sales, "other_income": other_income, "raw_material": materials, "power_fuel": power, "wages": d_wages + salaries,
            "other_mfg_exp": other_direct, "depreciation": dep, "admin_selling_exp": rent + admin,
            "interest": interest, "tax": 0.0,
            "share_capital": closing_cap, "reserves": 0.0, "unsecured_loans": _f(y["unsecured_loans"]),
            "term_loans": _f(y["tl_balance"]), "bank_borrowings_wc": _f(y["cc_balance"]),
            "creditors": _f(y["creditors"]), "other_current_liab": _f(y["other_liab"]) + extra_cl,
            "net_fixed_assets": fixed_assets, "investments": inv_nc, "other_nca": other_nca,
            "inventory": stock_close, "receivables": receivables, "cash_bank": cash_bank,
            "other_current_assets": other_ca + extra_ca,
        })
        d = derive(fs)

        yr = {
            "fy": fy, "sales": sales, "digital": _f(y["turnover_digital"]), "cash_receipts": _f(y["turnover_cash"]),
            "net_profit": np_, "gp_pct_used": gp / sales * 100, "gp_pct_assumed": gp_pct, "gp": gp,
            "gp_raised": gp_raised, "gp_basis": gp_basis, "other_income": other_income, "stock_open": stock_open, "stock_close": stock_close, "purchases": purchases,
            "materials": materials, "direct_wages": d_wages, "power": power, "other_direct": other_direct,
            "cogs": cogs, "salaries": salaries, "rent": rent, "admin": admin, "indirect": indirect,
            "interest_cc": _f(y["cc_interest"]), "interest_tl": _f(y["tl_interest"]), "depreciation": dep,
            "dep_basis": dep_basis, "opening_capital": opening_cap, "capital_introduced": introduced,
            "drawings": drawings, "closing_capital": closing_cap, "cap_note": cap_note,
            "balancing_head": balancing_head, "balancing_amt": balancing_amt,
            "fa_rows": fa_calc, "inv_rows": inv_rows, "ca_rows": ca_rows,
            "debtors_total": debtors_total, "debtors_over6": over6, "deposits": deposits,
            "investments_nc": inv_nc, "investments_cur": inv_cur, "other_ca": other_ca + extra_ca,
            "cash": _f(y["cash"]), "bank": _f(y["bank"]), "outside": outside, "assets": assets + extra_ca,
            "raw": y,
        }
        yr["recon"] = [
            ("Turnover", sales, sales),
            ("Net profit (presumptive income)", np_, d["pat"]),
            ("Closing stock", stock_close, fs["inventory"]),
            ("Sundry debtors (incl. over 6 months)", debtors_total, fs["receivables"] + over6),
            ("Sundry creditors", _f(y["creditors"]), fs["creditors"]),
            ("Cash & bank", cash_bank, fs["cash_bank"]),
        ]
        if _f(y["itr_capital"]):
            yr["recon"].append(("Own capital", _f(y["itr_capital"]), closing_cap))
        yr["flags"] = year_flags(yr, y, g, d, has, cat, fa_rows)
        for n in fa_notes:
            sev, _, msg = n.partition("|") if "|" in n else ("INFO", "", n)
            yr["flags"].append((sev, msg))
        flags += [(s, f"{fy}: {m}") for s, m in yr["flags"]]
        out_years.append(yr)
        statements.append(fs)
        labels.append(fy)
        prev_capital, prev_stock = closing_cap, stock_close

    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3, "OK": 4}
    flags.sort(key=lambda f: order[f[0]])
    if not flags:
        flags = [("OK", "No red flags - figures reconcile with the ITR and look consistent.")]
    return {"general": g, "years": out_years, "statements": statements, "labels": labels, "flags": flags}


def year_flags(yr, y, g, d, has, cat, fa_rows):
    f = []
    sales, np_ = yr["sales"], yr["net_profit"]
    min_np = 0.06 * yr["digital"] + 0.08 * yr["cash_receipts"]
    if np_ < min_np - 0.005:
        f.append(("HIGH", f"Net profit Rs. {np_:.2f} lakhs is below the presumptive minimum Rs. {min_np:.2f} lakhs "
                          "(6% digital / 8% cash) - 44AD(4) / tax audit u/s 44AB(e) implications; verify."))
    cash_share = yr["cash_receipts"] / sales * 100 if sales else 0
    limit = 300.0 if cash_share <= 5 else 200.0
    if sales > limit:
        f.append(("HIGH", f"Turnover Rs. {sales:.2f} lakhs exceeds the 44AD limit of Rs. {limit:.0f} lakhs "
                          "(Rs. 3 crore only where cash receipts are within 5%) - verify eligibility under current law."))
    if yr["gp_raised"]:
        f.append(("MEDIUM", f"Assumed GP {yr['gp_pct_assumed']:.1f}% could not cover declared profit, interest and "
                            f"depreciation; GP raised to {yr['gp_pct_used']:.1f}%. Review the GP assumption."))
    if yr["purchases"] < 0:
        f.append(("HIGH", "Derived purchases are negative - check opening/closing stock or the GP %."))
    if yr["drawings"] < -0.005:
        f.append(("HIGH", f"Derived drawings are negative (Rs. {yr['drawings']:.2f} lakhs): unexplained capital "
                          "introduction - obtain source, or enter it as 'fresh capital introduced'."))
    elif yr["drawings"] < _f(g["min_drawings"]):
        f.append(("MEDIUM", f"Drawings Rs. {yr['drawings']:.2f} lakhs are below the expected household expenses of "
                            f"Rs. {_f(g['min_drawings']):.2f} lakhs - banks commonly question this."))
    if yr["closing_capital"] < 0:
        f.append(("HIGH", "Closing capital is negative."))
    if yr["assets"] and yr["cash"] > 0.10 * yr["assets"]:
        f.append(("MEDIUM", f"Cash in hand Rs. {yr['cash']:.2f} lakhs is more than 10% of total assets."))
    gst = _f(y.get("gst_turnover"))
    if gst and abs(gst - sales) / sales > 0.10:
        f.append(("HIGH", f"GST turnover Rs. {gst:.2f} lakhs differs from ITR turnover by more than 10%."))
    cs = _f(y.get("credit_summation"))
    if cs and cs < 0.70 * sales:
        f.append(("HIGH", f"Bank credits Rs. {cs:.2f} lakhs are below 70% of turnover - sales may be routed "
                          "elsewhere or largely in cash."))
    ss = _f(y.get("stock_statement"))
    if ss and yr["stock_close"] and abs(ss - yr["stock_close"]) / yr["stock_close"] > 0.10:
        f.append(("HIGH", f"Stock in the stock statement to the bank (Rs. {ss:.2f} lakhs) differs from ITR stock "
                          f"(Rs. {yr['stock_close']:.2f} lakhs) by more than 10%."))
    ccb, cci = _f(y.get("cc_balance")), _f(y.get("cc_interest"))
    if ccb and cci and not (0.06 <= cci / ccb <= 0.16):
        f.append(("LOW", f"CC interest is {cci / ccb * 100:.1f}% of the closing CC balance - check the figures."))
    if has("Stock (breakup)") and abs(cat("Stock (breakup)") - yr["stock_close"]) > 0.01:
        f.append(("MEDIUM", f"Stock breakup totals Rs. {cat('Stock (breakup)'):.2f} lakhs against ITR stock "
                            f"Rs. {yr['stock_close']:.2f} lakhs."))
    deb_sched = cat("Debtors up to 6 months") + cat("Debtors over 6 months")
    if (has("Debtors up to 6 months") or has("Debtors over 6 months")) and abs(deb_sched - yr["debtors_total"]) > 0.01:
        f.append(("MEDIUM", f"Debtors schedule totals Rs. {deb_sched:.2f} lakhs against ITR debtors "
                            f"Rs. {yr['debtors_total']:.2f} lakhs."))
    if yr["debtors_over6"] > 0:
        f.append(("LOW", f"Debtors over 6 months Rs. {yr['debtors_over6']:.2f} lakhs shown as non-current "
                         "(not eligible for drawing power)."))
    itr_cap = _f(y.get("itr_capital"))
    if itr_cap and abs(itr_cap - yr["closing_capital"]) > 0.05:
        f.append(("MEDIUM", f"Capital as per ITR Rs. {itr_cap:.2f} lakhs differs from the reconstructed capital "
                            f"Rs. {yr['closing_capital']:.2f} lakhs - check the ITR financial particulars."))
    if yr["balancing_amt"] and yr["assets"] and yr["balancing_amt"] > 0.05 * yr["assets"]:
        f.append(("MEDIUM", f"Balancing figure Rs. {yr['balancing_amt']:.2f} lakhs ({yr['balancing_head']}) is more "
                            "than 5% of total assets - obtain details from the assessee."))
    if abs(d["bs_difference"]) > 0.01:
        f.append(("HIGH", f"Balance sheet does not tally (difference {d['bs_difference']:.2f})."))
    return f


# ------------------------------------------------------------------ ITR JSON import
_JSON_RULES = [
    ("turnover_digital", lambda k, p: ("trnover" in k or "turnover" in k) and ("bank" in k or "digit" in k)),
    ("turnover_cash", lambda k, p: ("trnover" in k or "turnover" in k) and ("oth" in k or "cash" in k)),
    ("_turnover_total", lambda k, p: ("trnover" in k or "turnover" in k) and ("44ad" in p) and "tot" in k),
    ("net_profit", lambda k, p: ("persumptiveinc" in k or "presumptiveinc" in k) and "tot" in k and "44ad" in k + p),
    ("_np6", lambda k, p: ("persumptiveinc" in k or "presumptiveinc" in k) and "6" in k),
    ("_np8", lambda k, p: ("persumptiveinc" in k or "presumptiveinc" in k) and "8" in k),
    ("itr_capital", lambda k, p: "capital" in k and "financ" in p),
    ("unsecured_loans", lambda k, p: "unsec" in k and "loan" in k),
    ("cc_balance", lambda k, p: "securedloan" in k and "unsec" not in k),
    ("other_liab", lambda k, p: ("othrcurrliab" in k or "othercurrliab" in k or k in ("advances", "advance"))
                                and "financ" in p),
    ("creditors", lambda k, p: "creditor" in k),
    ("fixed_assets", lambda k, p: "fixedasset" in k),
    ("stock", lambda k, p: "stockintrade" in k or "inventor" in k or k.startswith("stock")),
    ("debtors", lambda k, p: "debtor" in k),
    ("bank", lambda k, p: "balwithbank" in k or "bankbal" in k or "balancewithbank" in k),
    ("cash", lambda k, p: "cashinhand" in k or "cashbal" in k or "cashinhnd" in k),
    ("loans_adv", lambda k, p: ("loansandadv" in k or "loanadv" in k or "othrasset" in k or "otherasset" in k)
                               and "financ" in p),
]


def parse_itr_json(path):
    """Best-effort import of an ITR-4 JSON downloaded from the e-filing portal.
    Returns (fy_label or None, {field: value in lakhs}, [matched paths])."""
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    leaves = []

    def walk(o, p):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, p + "/" + str(k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, p + f"/{i}")
        else:
            leaves.append((p, o))
    walk(data, "")
    fy = None
    for p, v in leaves:
        k = p.rsplit("/", 1)[-1].lower()
        if k in ("assessmentyear", "assessmentyr", "ay") and re.match(r"^\d{4}", str(v)):
            ay = int(str(v)[:4])
            fy = f"FY {ay - 1}-{str(ay)[-2:]}"
            break
    vals, matched = {}, []
    for p, v in leaves:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        k = p.rsplit("/", 1)[-1].lower()
        pl = p.lower()
        for field, test in _JSON_RULES:
            if test(k, pl):
                if field in vals and field.startswith("_") is False and field not in ("loans_adv",):
                    break
                vals[field] = vals.get(field, 0) + v / 1e5 if field == "loans_adv" else v / 1e5
                matched.append(f"{p}  ->  {field} = {v:,.0f}")
                break
    if "net_profit" not in vals and ("_np6" in vals or "_np8" in vals):
        vals["net_profit"] = vals.get("_np6", 0) + vals.get("_np8", 0)
    if "turnover_digital" not in vals and "turnover_cash" not in vals and "_turnover_total" in vals:
        vals["turnover_digital"] = vals["_turnover_total"]
    out = {k: round(v, 4) for k, v in vals.items() if not k.startswith("_")}
    if not out:
        raise ValueError("No 44AD figures were recognised in this JSON. Please enter the figures manually.")
    return fy, out, matched
