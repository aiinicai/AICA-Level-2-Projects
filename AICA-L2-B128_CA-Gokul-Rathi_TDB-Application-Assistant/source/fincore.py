"""Financial statements: analysis of past accounts and driver-based projections.
All amounts in Rs lakh. No screens here, so everything can be tested without Qt."""
import math

import tdb_core as core

N_PAST = 3
PROJ_YEARS = 8   # TDB loan life: a 3-year project runs to year 8 (3 + 1 moratorium + 4 of instalments)

PL_LINES = [
    ("sales", "Revenue from operations"),
    ("other_inc", "Other income"),
    ("materials", "Cost of materials and direct costs (including change in stock)"),
    ("employee", "Employee benefit expenses"),
    ("other_exp", "Other expenses"),
    ("dep", "Depreciation and amortisation"),
    ("fin", "Finance costs"),
    ("tax", "Tax expense (current and deferred)"),
    ("repay", "Repayment of term loans during the year (from cash flow statement)"),
]
BS_LINES = [
    ("share_cap", "Share capital"),
    ("reserves", "Reserves and surplus (negative for accumulated loss)"),
    ("term_debt", "Long-term borrowings (including current maturities)"),
    ("wc_debt", "Short-term borrowings (working capital)"),
    ("payables", "Trade payables"),
    ("other_cl", "Other current liabilities and provisions"),
    ("other_ncl", "Other non-current liabilities (including deferred tax)"),
    ("fixed", "Net fixed assets (including capital work in progress and intangibles)"),
    ("other_nca", "Investments and other non-current assets"),
    ("inventory", "Inventories"),
    ("receivables", "Trade receivables"),
    ("cash", "Cash and bank balances"),
    ("other_ca", "Other current assets, loans and advances"),
]
LIABILITY_KEYS = [k for k, _ in BS_LINES[:7]]
ASSET_KEYS = [k for k, _ in BS_LINES[7:]]

# per-year assumption columns (projection years 1 to 8)
ASM_COLS = [("growth", "Growth in existing business sales %"),
            ("var_pct", "Variable (material) costs % of sales"),
            ("fixed", "Fixed cash costs (Rs lakh)"),
            ("psales", "Extra sales from the TDB project (Rs lakh)"),
            ("ocapex", "Other capex, not part of project cost (Rs lakh)")]
ASM_SCALARS = [("tax", "Tax rate %", 25.17), ("rate_ex", "Interest on existing term loans %", 11.0),
               ("rate_wc", "Interest on working capital borrowings %", 11.0),
               ("dep_rate", "Depreciation % on written-down value", 15.0),
               ("ex_repay", "Yearly repayment of existing term loans (Rs lakh)", 0.0),
               ("payout", "Dividend % of profit", 0.0),
               ("other_inc", "Other income per year (Rs lakh)", 0.0),
               ("dd", "Receivable days (on sales)", 60.0),
               ("idays", "Inventory days (on materials cost)", 60.0),
               ("cd", "Payable days (on materials cost)", 45.0)]


def parse_num(text):
    """Returns (value, ok). Blank is 0 and ok."""
    t = str(text).replace(",", "").strip()
    if not t:
        return 0.0, True
    neg = t.startswith("(") and t.endswith(")")
    if neg:
        t = t[1:-1]
    try:
        v = float(t)
    except ValueError:
        return 0.0, False
    return (-v if neg else v), True


def _g(series, key, i):
    try:
        return float(series.get(key, [])[i])
    except (IndexError, TypeError, ValueError):
        return 0.0


def pl_totals(pl, i):
    sales = _g(pl, "sales", i)
    ebitda = sales - _g(pl, "materials", i) - _g(pl, "employee", i) - _g(pl, "other_exp", i)
    pbt = ebitda + _g(pl, "other_inc", i) - _g(pl, "dep", i) - _g(pl, "fin", i)
    return {"ebitda": ebitda, "pbt": pbt, "pat": pbt - _g(pl, "tax", i)}


def bs_totals(bs, i):
    liab = sum(_g(bs, k, i) for k in LIABILITY_KEYS)
    assets = sum(_g(bs, k, i) for k in ASSET_KEYS)
    return {"liab": liab, "assets": assets, "diff": assets - liab,
            "nw": _g(bs, "share_cap", i) + _g(bs, "reserves", i)}


# ---------------- analysis of past accounts ----------------

def analyse(pl, bs, labels):
    """Returns {"rows": [(label, [value per year], kind)], "flags": [text]}; kind in pct, x, days, amt."""
    n = len(labels)
    rows, flags = [], []

    def add(label, kind, f):
        vals = []
        for i in range(n):
            try:
                vals.append(f(i))
            except ZeroDivisionError:
                vals.append(None)
        rows.append((label, vals, kind))
        return vals

    sales = add("Sales", "amt", lambda i: _g(pl, "sales", i))
    growth = add("Sales growth", "pct", lambda i: None if i == 0 else (sales[i] - sales[i - 1]) / sales[i - 1])
    add("EBITDA", "amt", lambda i: pl_totals(pl, i)["ebitda"])
    ebm = add("EBITDA margin", "pct", lambda i: pl_totals(pl, i)["ebitda"] / sales[i])
    add("Profit after tax", "amt", lambda i: pl_totals(pl, i)["pat"])
    add("Net profit margin", "pct", lambda i: pl_totals(pl, i)["pat"] / sales[i])
    nw = add("Net worth", "amt", lambda i: bs_totals(bs, i)["nw"])
    debt = add("Total borrowings", "amt", lambda i: _g(bs, "term_debt", i) + _g(bs, "wc_debt", i))
    de = add("Debt-equity (borrowings / net worth)", "x", lambda i: debt[i] / nw[i])
    add("Total outside liabilities / net worth", "x",
        lambda i: (bs_totals(bs, i)["liab"] - nw[i]) / nw[i])
    cr = add("Current ratio", "x", lambda i: (_g(bs, "inventory", i) + _g(bs, "receivables", i) + _g(bs, "cash", i)
                                            + _g(bs, "other_ca", i))
             / (_g(bs, "wc_debt", i) + _g(bs, "payables", i) + _g(bs, "other_cl", i)))
    ic = add("Interest cover (profit before interest and tax / finance costs)", "x",
             lambda i: (pl_totals(pl, i)["pbt"] + _g(pl, "fin", i)) / _g(pl, "fin", i))
    add("Receivable days", "days", lambda i: _g(bs, "receivables", i) / sales[i] * 365)
    add("Inventory days (on materials cost)", "days", lambda i: _g(bs, "inventory", i) / _g(pl, "materials", i) * 365)
    add("Payable days (on materials cost)", "days", lambda i: _g(bs, "payables", i) / _g(pl, "materials", i) * 365)
    add("Debt service coverage (PAT + depreciation + interest) / (interest + repayment)", "x",
        lambda i: (pl_totals(pl, i)["pat"] + _g(pl, "dep", i) + _g(pl, "fin", i)) / (_g(pl, "fin", i) + _g(pl, "repay", i)))

    for i, lab in enumerate(labels):
        t = bs_totals(bs, i)
        if abs(t["diff"]) > 0.5:
            flags.append("%s: balance sheet does not balance (assets less liabilities = %.2f). Check the entries." % (lab, t["diff"]))
        if t["nw"] < 0 and (t["assets"] or t["liab"]):
            flags.append("%s: net worth is negative." % lab)
        if growth[i] is not None and abs(growth[i]) > 0.30:
            flags.append("%s: sales moved %.0f%% from the previous year. Ask for the reason." % (lab, growth[i] * 100))
        if i and ebm[i] is not None and ebm[i - 1] is not None and abs(ebm[i] - ebm[i - 1]) > 0.05:
            flags.append("%s: EBITDA margin moved by %.1f points. Check cost classification." % (lab, (ebm[i] - ebm[i - 1]) * 100))
        if cr[i] is not None and cr[i] < 1.0:
            flags.append("%s: current ratio is below 1.0." % lab)
        if de[i] is not None and de[i] > 2.0:
            flags.append("%s: debt-equity is above 2.0." % lab)
        if ic[i] is not None and ic[i] < 1.5:
            flags.append("%s: interest cover is below 1.5." % lab)
        if pl_totals(pl, i)["pat"] < 0:
            flags.append("%s: the year shows a loss." % lab)
    # receivable days jump
    rd = [r for r in rows if r[0] == "Receivable days"][0][1]
    for i in range(1, n):
        if rd[i] is not None and rd[i - 1] is not None and rd[i] - rd[i - 1] > 30:
            flags.append("%s: receivable days rose by more than 30 days." % labels[i])
    return {"rows": rows, "flags": flags}


# ---------------- driver-based projection ----------------

def suggest(pl, bs):
    """Starting values from the last audited year. The user must review every one."""
    i = N_PAST - 1
    sales = _g(pl, "sales", i)
    mat = _g(pl, "materials", i)
    fixed0 = _g(pl, "employee", i) + _g(pl, "other_exp", i)
    var_pct = mat / sales * 100 if sales > 0 else 60.0
    scalars = {k: d for k, _, d in ASM_SCALARS}
    if sales > 0:
        scalars["dd"] = round(_g(bs, "receivables", i) / sales * 365, 0)
    if mat > 0:
        scalars["idays"] = round(_g(bs, "inventory", i) / mat * 365, 0)
        scalars["cd"] = round(_g(bs, "payables", i) / mat * 365, 0)
    gross = _g(bs, "fixed", i) + _g(pl, "dep", i)
    if gross > 0 and _g(pl, "dep", i) > 0:
        scalars["dep_rate"] = min(40.0, max(5.0, round(_g(pl, "dep", i) / gross * 100, 0)))
    debt = _g(bs, "term_debt", i) + _g(bs, "wc_debt", i)
    if debt > 0 and _g(pl, "fin", i) > 0:
        scalars["rate_ex"] = scalars["rate_wc"] = min(18.0, max(6.0, round(_g(pl, "fin", i) / debt * 100, 1)))
    grid = [[10.0, round(var_pct, 1), round(fixed0 * 1.05 ** (t + 1), 2), 0.0, 0.0] for t in range(PROJ_YEARS)]
    return scalars, grid


def tdb_by_year(fr, years):
    """Maps the TDB instalments to model years. Returns (principal[], interest[])."""
    years = min(float(years), core.MAX_PROJECT_YEARS)
    pr, it = [0.0] * PROJ_YEARS, [0.0] * PROJ_YEARS
    for k, row in enumerate(fr.get("schedule", [])):
        t = years + 1 + 0.5 * k
        y = min(PROJ_YEARS, max(1, math.ceil(t - 1e-9)))
        pr[y - 1] += row["principal"]
        it[y - 1] += row["interest"]
    return pr, it


def project(pl, bs, asm, fr, cost, years):
    """Driver-based projection for PROJ_YEARS. Opening position = last past year.
    Returns dict: years (list of dicts), rows (for the Projections tab), debt, nw, warnings, error."""
    i0 = N_PAST - 1
    op = {k: _g(bs, k, i0) for k in LIABILITY_KEYS + ASSET_KEYS}
    t0 = bs_totals(bs, i0)
    if abs(t0["diff"]) > 0.5:
        return {"error": "The last audited balance sheet does not balance (difference %.2f). Correct it on the Past statements tab first." % t0["diff"]}
    sc = asm["scalars"]
    g, vp, fx, ps, oc = ([asm["grid"][t][c] for t in range(PROJ_YEARS)] for c in range(5))
    tdb_pr, tdb_int = tdb_by_year(fr, years)
    cost = max(0.0, float(cost))
    n_cap = max(1, math.ceil(min(float(years), core.MAX_PROJECT_YEARS) - 1e-9))
    is_loan = fr.get("mode") == "Loan"
    loan_total = fr.get("assist", 0.0) if is_loan else 0.0
    equity_total = (cost - loan_total) if cost > 0 else 0.0   # own funds and TDB equity both enter as equity

    core_sales = _g(pl, "sales", i0)
    net_block, tdb_bal = op["fixed"], 0.0
    ex_debt, wc_debt = op["term_debt"], op["wc_debt"]
    nw = t0["nw"]
    deb, inv, cred = op["receivables"], op["inventory"], op["payables"]
    cash = op["cash"]
    out, warnings = [], []
    for t in range(PROJ_YEARS):
        core_sales *= 1 + g[t] / 100.0
        sales = core_sales + ps[t]
        var = sales * vp[t] / 100.0
        proj_capex = cost / n_cap if t < n_cap else 0.0
        capex = proj_capex + oc[t]
        dep = min(net_block + capex, sc["dep_rate"] / 100.0 * (net_block + capex))
        net_block += capex - dep
        draw = loan_total * proj_capex / cost if cost > 0 else 0.0
        eq_in = equity_total * proj_capex / cost if cost > 0 else 0.0
        tdb_bal += draw - tdb_pr[t]
        ex_rep = min(ex_debt, sc["ex_repay"])
        ex_int = sc["rate_ex"] / 100.0 * ex_debt
        wc_int = sc["rate_wc"] / 100.0 * wc_debt
        ex_debt -= ex_rep
        interest = tdb_int[t] + ex_int + wc_int
        pbt = sales + sc["other_inc"] - var - fx[t] - dep - interest
        tax = max(0.0, pbt) * sc["tax"] / 100.0
        pat = pbt - tax
        div = max(0.0, pat) * sc["payout"] / 100.0
        n_deb, n_inv, n_cred = sales * sc["dd"] / 365.0, var * sc["idays"] / 365.0, var * sc["cd"] / 365.0
        d_nwc = (n_deb - deb) + (n_inv - inv) - (n_cred - cred)
        deb, inv, cred = n_deb, n_inv, n_cred
        cfo = pat + dep - d_nwc
        cff = draw + eq_in - tdb_pr[t] - ex_rep - div
        cash += cfo - capex + cff
        nw += eq_in + pat - div
        assets = net_block + op["other_nca"] + inv + deb + cash + op["other_ca"]
        liab = nw + tdb_bal + ex_debt + wc_debt + cred + op["other_cl"] + op["other_ncl"]
        term_int = tdb_int[t] + ex_int
        term_rep = tdb_pr[t] + ex_rep
        out.append({
            "sales": sales, "var": var, "fixed_cash": fx[t], "ebitda": sales - var - fx[t], "dep": dep,
            "tdb_int": tdb_int[t], "ex_int": ex_int, "wc_int": wc_int, "interest": interest, "pbt": pbt, "tax": tax, "pat": pat,
            "net_block": net_block, "other_nca": op["other_nca"], "inventory": inv, "receivables": deb, "cash": cash,
            "other_ca": op["other_ca"], "assets": assets, "nw": nw, "tdb_bal": tdb_bal, "ex_debt": ex_debt, "wc_debt": wc_debt,
            "payables": cred, "other_cl": op["other_cl"], "other_ncl": op["other_ncl"], "liab": liab, "diff": assets - liab,
            "cfo": cfo, "capex": capex, "cff": cff, "d_nwc": d_nwc, "tdb_repay": tdb_pr[t], "ex_repay": ex_rep,
            "term_int": term_int, "term_rep": term_rep, "proj_capex": proj_capex, "other_capex": oc[t],
            "dscr": (pat + dep + term_int) / (term_int + term_rep) if term_int + term_rep > 0 else None,
            "cur": ((inv + deb + cash + op["other_ca"]) / (wc_debt + cred + op["other_cl"])
                    if wc_debt + cred + op["other_cl"] > 0 else None),
            "de": ((tdb_bal + ex_debt + wc_debt) / nw) if nw > 0 else None,
            "pre_fin_cf": pat + dep + interest - d_nwc - oc[t],
        })
    rows = [{"pat": y["pat"], "dep": y["dep"], "interest": y["term_int"], "repay": y["term_rep"], "cf": y["pre_fin_cf"],
             "sales": y["sales"], "var": y["var"], "fixed": y["fixed_cash"] + y["wc_int"] + y["dep"] + y["term_int"]} for y in out]
    for t, y in enumerate(out):
        if abs(y["diff"]) > 0.5:
            warnings.append("Year %d: projected balance sheet does not balance (difference %.2f)." % (t + 1, y["diff"]))
        if y["cash"] < -0.005:
            warnings.append("Year %d: cash is negative (%.2f). More working capital or promoter funds would be needed." % (t + 1, y["cash"]))
        if y["nw"] <= 0:
            warnings.append("Year %d: net worth is not positive." % (t + 1))
        if y["dscr"] is not None and y["dscr"] < 1.0:
            warnings.append("Year %d: DSCR %.2f is below 1.0." % (t + 1, y["dscr"]))
    last_pay = max([t + 1 for t in range(PROJ_YEARS) if tdb_pr[t] > 0] or [0])
    if is_loan and loan_total > 0 and out[-1]["tdb_bal"] > 0.01:
        warnings.append("TDB loan is not fully repaid within %d years." % PROJ_YEARS)
    k = min(PROJ_YEARS, n_cap) - 1
    return {"error": None, "years": out, "rows": rows, "last_repay_year": last_pay, "warnings": warnings,
            "debt": out[k]["tdb_bal"] + out[k]["ex_debt"] + out[k]["wc_debt"], "nw": out[k]["nw"]}


# ---------------- case data in and out ----------------

def case_inputs(d):
    """Reads the case's 'fin' section. Returns (labels, pl, bs, asm or None, problems)."""
    f = d.get("fin", {})
    problems = []
    labels = [(f.get("years") or [])[i] if i < len(f.get("years") or []) and (f.get("years") or [])[i] else "Year %d" % (i + 1)
              for i in range(N_PAST)]

    def series(block, lines, title):
        out = {}
        for key, label in lines:
            vals = []
            cells = (f.get(block) or {}).get(key, [])
            for i in range(N_PAST):
                v, ok = parse_num(cells[i] if i < len(cells) else "")
                if not ok:
                    problems.append("%s, %s, %s is not a number" % (title, label, labels[i]))
                vals.append(v)
            out[key] = vals
        return out
    pl = series("pl", PL_LINES, "P&L")
    bs = series("bs", BS_LINES, "Balance sheet")
    a = f.get("asm") or {}
    asm = None
    if a.get("filled"):
        sc = {}
        for k, label, dflt in ASM_SCALARS:
            v, ok = parse_num((a.get("scalars") or {}).get(k, dflt))
            if not ok:
                problems.append("Assumption '%s' is not a number" % label)
            sc[k] = v
        grid = []
        raw = a.get("grid") or []
        for t in range(PROJ_YEARS):
            row = []
            for c, (_, label) in enumerate(ASM_COLS):
                cell = raw[t][c] if t < len(raw) and c < len(raw[t]) else ""
                v, ok = parse_num(cell)
                if not ok:
                    problems.append("Assumption '%s', year %d is not a number" % (label, t + 1))
                row.append(v)
            grid.append(row)
        asm = {"scalars": sc, "grid": grid}
    return labels, pl, bs, asm, problems


def has_past(pl, bs):
    return any(v for s in (pl, bs) for vals in s.values() for v in vals)


def model(d):
    """Everything the screens and the report need, from the case data."""
    labels, pl, bs, asm, problems = case_inputs(d)
    fd = d.get("fund", {})
    cost = fd.get("cost", 0)
    years = fd.get("years", 2)
    fr = core.funding(cost, fd.get("share", 50), years, fd.get("special", False), fd.get("mode", "Loan"), fd.get("eq", 25))
    res = {"labels": labels, "pl": pl, "bs": bs, "problems": problems, "has_past": has_past(pl, bs), "fr": fr,
           "cost": cost, "years": years, "analysis": analyse(pl, bs, labels), "proj": None, "asm": asm}
    if asm is not None:
        res["proj"] = project(pl, bs, asm, fr, cost, years)
    return res


# ---------------- Excel template ----------------

UNITS = {"Rs": 1e-5, "Rs thousand": 1e-2, "Rs lakh": 1.0, "Rs crore": 100.0}
DEFAULT_LABELS = ["FY 2023-24", "FY 2024-25", "FY 2025-26"]


def make_template(path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ws0 = wb.active
    ws0.title = "Instructions"
    notes = ["TDB Application Assistant: past financial statements template",
             "",
             "1. Fill the Balance Sheet and P&L sheets with three audited years, oldest year first.",
             "2. Change the year names in row 4 of each sheet if needed (the Balance Sheet names are used).",
             "3. Choose the unit in cell B2 of each sheet. The app converts everything to Rs lakh.",
             "4. Do not change the wording in column A, delete rows or move them. Leave a line blank if it is nil.",
             "5. Enter expenses as positive numbers. Enter a loss in Reserves as a negative number.",
             "6. The balance sheet must balance: total liabilities equal total assets. The app checks this on import.",
             "7. Group the lines of your own accounts into these headings. Keep your own working for the CA's review.",
             "8. In the app, open Financials > Past statements > Import filled template."]
    for r, t in enumerate(notes, 1):
        ws0.cell(r, 1, t)
    ws0["A1"].font = Font(bold=True, size=13)
    ws0.column_dimensions["A"].width = 110
    head = PatternFill("solid", fgColor="DDE6F0")
    for title, lines in (("Balance Sheet", BS_LINES), ("P&L", PL_LINES)):
        ws = wb.create_sheet(title)
        ws["A1"] = title
        ws["A1"].font = Font(bold=True, size=13)
        ws["A2"] = "Amounts in"
        ws["B2"] = "Rs lakh"
        dv = DataValidation(type="list", formula1='"%s"' % ",".join(UNITS), allow_blank=False)
        ws.add_data_validation(dv)
        dv.add("B2")
        ws["A4"] = "Particulars"
        for c, lab in enumerate(DEFAULT_LABELS):
            ws.cell(4, 2 + c, lab)
        for c in range(1, 5):
            ws.cell(4, c).font = Font(bold=True)
            ws.cell(4, c).fill = head
            ws.cell(4, c).alignment = Alignment(horizontal="center" if c > 1 else "left")
        for r, (_, label) in enumerate(lines, 5):
            ws.cell(r, 1, label)
            for c in range(2, 5):
                ws.cell(r, c).number_format = "#,##0.00;(#,##0.00)"
        ws.column_dimensions["A"].width = 78
        for col in "BCD":
            ws.column_dimensions[col].width = 16
        ws.freeze_panes = "B5"
    wb.save(path)


def import_template(path):
    """Reads a filled template. Returns (data, messages). data = {"years", "pl", "bs"} with values in Rs lakh."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    msgs = []
    sheets = {ws.title.strip().lower(): ws for ws in wb.worksheets}

    def norm(s):
        return " ".join(str(s).lower().split())
    out = {"years": None, "pl": {}, "bs": {}}
    for sheet_name, block, lines in (("balance sheet", "bs", BS_LINES), ("p&l", "pl", PL_LINES)):
        ws = sheets.get(sheet_name)
        if ws is None:
            msgs.append("Sheet '%s' not found." % sheet_name)
            continue
        unit = str(ws["B2"].value or "Rs lakh").strip()
        factor = UNITS.get(unit)
        if factor is None:
            msgs.append("%s: unit '%s' not recognised, taken as Rs lakh." % (ws.title, unit))
            factor = 1.0
        if out["years"] is None or block == "bs":
            labs = [str(ws.cell(4, 2 + c).value or "").strip() for c in range(N_PAST)]
            if any(labs):
                out["years"] = [l or DEFAULT_LABELS[i] for i, l in enumerate(labs)]
        wanted = {norm(label): key for key, label in lines}
        seen = set()
        for r in range(5, ws.max_row + 1):
            lab = ws.cell(r, 1).value
            if lab is None:
                continue
            key = wanted.get(norm(lab))
            if key is None:
                if any(ws.cell(r, c).value not in (None, "") for c in range(2, 5)):
                    msgs.append("%s row %d: '%s' not recognised, ignored." % (ws.title, r, lab))
                continue
            seen.add(key)
            vals = []
            for c in range(N_PAST):
                raw = ws.cell(r, 2 + c).value
                if raw in (None, ""):
                    vals.append(0.0)
                    continue
                try:
                    vals.append(float(raw) * factor)
                except (TypeError, ValueError):
                    v, ok = parse_num(raw)
                    if not ok:
                        msgs.append("%s row %d: '%s' is not a number, taken as 0." % (ws.title, r, raw))
                    vals.append(v * factor)
            out[block][key] = vals
        for key, label in lines:
            if key not in seen:
                msgs.append("%s: line '%s' missing from the sheet, taken as 0." % (ws.title, label))
                out[block][key] = [0.0] * N_PAST
    if out["years"] is None:
        out["years"] = list(DEFAULT_LABELS)
    return out, msgs
