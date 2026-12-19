"""AiVi Audit-to-Budget - automated back-test.

    python backtest.py raw_pre_covid.json

For every company in the raw file (public annual figures, Rs crore):
  1. maps the raw lines automatically into the app's 23 input lines (INR '000),
     fixing rounding differences with documented plugs so every year balances;
  2. writes 3 audited + 1 estimate input files in the app's Excel format;
  3. reads them back with the app's own reader and runs the app's budget engine;
  4. compares the budget for the next year with that year's actual figures.
Three budget methods are compared: app defaults, every assumption from the estimate year,
and a flat budget (next year = estimate year) as the benchmark.
Output: one folder of input files per company, and one summary workbook.
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
APP = next(p for p in (os.path.join(HERE, "..", "app"), os.path.join(HERE, "..", "python")) if os.path.isdir(p))
sys.path.insert(0, APP)
import engine as E, excel_io as X
X.NO_OPENING = False
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

CR = 10000                                    # 1 crore = 10,000 thousand
K = E.KEYS


def nums(s):
    return [float(x.replace(",", "").replace("%", "")) for x in s.split()]


def map_company(c, years):
    """Raw Screener lines -> app lines per year (Rs crore). Returns {year: {key: value}}, notes."""
    g = lambda sec, k: nums(c[sec][k]) if k in c.get(sec, {}) else [0.0] * len(years)
    pl, bs = c["pl"], c["bs"]
    sales, exp, oi, fin, dep, pbt, pat = (nums(pl[k]) for k in ("Sales", "Expenses", "Other Income", "Interest", "Depreciation", "Profit before tax", "Net Profit"))
    mat, emp = g("Expenses", "Material Cost %"), g("Expenses", "Employee Cost %")
    out = {}
    for i, y in enumerate(years):
        v = dict.fromkeys(K, 0.0)
        v["rev"], v["oi"], v["dep"], v["fin"] = sales[i], oi[i], dep[i], fin[i]
        v["cogs"] = round(sales[i] * mat[i] / 100)
        v["emp"] = round(sales[i] * emp[i] / 100)
        v["admin"] = exp[i] - v["cogs"] - v["emp"]                     # other expenses = the rest of total expenses
        model_pbt = sales[i] - exp[i] + oi[i] - dep[i] - fin[i]
        v["admin"] += model_pbt - pbt[i]                               # plug: rounding so PBT matches the published figure
        v["tax"] = pbt[i] - pat[i]
        B = {k: nums(bs[k])[i] for k in bs}
        v["nfa"] = B["Fixed Assets"] + B["CWIP"]
        v["inv"] = g("Other Assets", "Inventories")[i]
        v["ar"] = g("Other Assets", "Trade receivables")[i]
        v["cash"] = g("Other Assets", "Cash Equivalents")[i] + B["Investments"]   # investments held as liquid funds
        v["oca"] = B["Total Assets"] - v["nfa"] - v["inv"] - v["ar"] - v["cash"]  # plug: everything else
        v["cap"], v["re"] = B["Equity Capital"], B["Reserves"]
        v["debtc"] = min(round(g("Borrowings", "Short term Borrowings")[i]), B["Borrowings"])
        v["debtl"] = B["Borrowings"] - v["debtc"]
        v["ap"] = g("Other Liabilities", "Trade Payables")[i]
        v["ocl"] = B["Total Liabilities"] - v["cap"] - v["re"] - B["Borrowings"] - v["ap"]   # plug: everything else
        out[y] = {k: x * CR for k, x in v.items()}
    return out


def write_inputs(name, Y, years, folder):
    first = years[1]                                           # years[0] is only the opening balance
    E.SAMPLE_COMPANY, E.SAMPLE_CCY, E.SAMPLE_PROCEEDS = name, "INR '000", {}
    E.SAMPLE = {k: [Y[y][k] for y in years[1:4]] for k in K}
    E.SAMPLE_EST = dict(Y[years[4]])
    E.OPENING = {k: Y[years[0]][k] for k in E.OPENING}
    src = open(os.path.join(APP, "excel_io.py"), encoding="utf8").read()
    code = src[src.index("def write_sample"):src.index("def write_template")]
    code = (code.replace("yr, est = 2023 + i, i == 3", f"yr, est = {first} + i, i == 3")
                .replace('f"31 December {yr}"', 'f"31 March {yr}"')
                .replace("Fictional company, for training only.", "Public figures (Screener.in), Rs crore shown in INR '000.")
                .replace("path = os.path.join(folder, sample_name(i))",
                         f"path = os.path.join(folder, f\"{name.split(' (')[0].replace(' Ltd', '')} FY{{yr}} {{'Estimate' if est else 'Audited'}}.xlsx\")")
                .replace("for name, title, lines in sheets:", "for name, title, lines in (sheets[:2] if i == 0 and NO_OPENING else sheets):"))
    ns = vars(X).copy()
    exec(code, ns)
    os.makedirs(folder, exist_ok=True)
    return [ns["write_sample"](i, folder) for i in range(4)]


def run_company(name, Y, years, folder):
    files = write_inputs(name, Y, years, folder)
    got = {}
    for p in files:                                            # read back exactly as the app does
        for m in X.read_file(p):
            got.update(m["years"])
    asm = X.assemble(got)
    assert asm["ok"], asm
    for y in years[1:5]:
        assert all(abs(got[y]["vals"].get(k, 0) - Y[y][k]) < 1e-6 for k in K), f"{name} {y} read-back differs"
    s = E.new_state()
    s.update(company=name, currency="INR '000", last=asm["last"], end_month=3, loaded=True,
             aud={k: [got[y]["vals"].get(k, 0) for y in asm["need"]] for k in K}, est={k: got[asm["est"]]["vals"].get(k, 0) for k in K})
    r1 = E.run(s)
    for k in E.DKEYS:
        if s["drv"][k]["basis"] != "manual":
            s["drv"][k]["basis"] = "est"
    r2 = E.run(s)
    flat = E.derive(dict(Y[years[4]]), Y[years[3]])
    act = E.derive(dict(Y[years[5]]), Y[years[4]])
    return dict(default=r1["bud"], est=r2["bud"], flat=flat, actual=act, d1=r1["d"], d2=r2["d"], files=files, budget_year=asm["budget"])


LINES = [("Revenue", "rev"), ("Cost of goods sold", "cogs"), ("Gross profit", "gp"), ("Employee costs", "emp"), ("Other expenses", "admin"),
         ("EBITDA", "ebitda"), ("Depreciation", "dep"), ("Profit before tax", "pbt"), ("Profit for the year", "pat"), None,
         ("Inventories", "inv"), ("Trade receivables", "ar"), ("Trade payables", "ap"), ("Cash and liquid investments", "cash"), ("Total assets", "ta")]
METHODS = [("default", "App defaults"), ("est", "Estimate year basis"), ("flat", "Flat (= estimate year)")]
val = lambda y, k: y[k]
err = lambda b, a: (b - a) / abs(a) if a else None


def report(raw, results, path, label):
    H, HF, B = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="152226"), Font(bold=True)
    NUM, PCT = '#,##0;(#,##0);"-"', '0.0%;-0.0%;"-"'
    wb = Workbook(); ws = wb.active; ws.title = "Summary"
    ws["A1"] = f"AiVi Audit-to-Budget - automated back-test, {label}"; ws["A1"].font = Font(bold=True, size=14)
    yrs = raw["years"]
    ws["A2"] = f"Inputs FY{yrs[1]}-FY{yrs[3]} audited + FY{yrs[4]} estimate; budget FY{yrs[5] if len(yrs) > 5 else yrs[4] + 1} compared with actual. Error = budget minus actual, as % of actual."
    ws["A3"] = raw["source"] + ". Amounts in INR '000."
    hd = ["Company", "Line"] + [m[1] for m in METHODS]
    for j, h in enumerate(hd, 1):
        c = ws.cell(5, j, h); c.font = H; c.fill = HF; c.alignment = Alignment(wrap_text=True, horizontal="center")
    r = 6
    for name, R in results.items():
        for lab, k in (("Revenue", "rev"), ("Gross profit", "gp"), ("EBITDA", "ebitda"), ("Profit for the year", "pat"), ("Total assets", "ta")):
            ws.cell(r, 1, name if lab == "Revenue" else None).font = B
            ws.cell(r, 2, lab)
            for j, (m, _) in enumerate(METHODS, 3):
                ws.cell(r, j, err(val(R[m], k), val(R["actual"], k))).number_format = PCT
            r += 1
        r += 1
    ws.cell(r, 1, "Average absolute revenue error").font = B
    for j, (m, _) in enumerate(METHODS, 3):
        e = [abs(err(R[m]["rev"], R["actual"]["rev"])) for R in results.values()]
        c = ws.cell(r, j, sum(e) / len(e)); c.number_format = PCT; c.font = B
    r += 1
    ws.cell(r, 1, "Average absolute profit error").font = B
    for j, (m, _) in enumerate(METHODS, 3):
        e = [abs(err(R[m]["pat"], R["actual"]["pat"])) for R in results.values()]
        c = ws.cell(r, j, sum(e) / len(e)); c.number_format = PCT; c.font = B
    ws.column_dimensions["A"].width = 32; ws.column_dimensions["B"].width = 22
    for col in "CDE": ws.column_dimensions[col].width = 18
    ws.row_dimensions[5].height = 32

    for name, R in results.items():
        w = wb.create_sheet(name.split(" ")[0])
        w["A1"] = name; w["A1"].font = Font(bold=True, size=13)
        hd = ["Line (INR '000)", "Actual"] + [x for _, m in METHODS for x in (m, "Error %")]
        for j, h in enumerate(hd, 1):
            c = w.cell(3, j, h); c.font = H; c.fill = HF; c.alignment = Alignment(wrap_text=True, horizontal="center")
        rr = 4
        for ln in LINES:
            if ln is None:
                rr += 1; continue
            lab, k = ln
            a = val(R["actual"], k)
            w.cell(rr, 1, lab); w.cell(rr, 2, a).number_format = NUM
            for j, (m, _) in enumerate(METHODS):
                b = val(R[m], k)
                w.cell(rr, 3 + 2 * j, b).number_format = NUM
                w.cell(rr, 4 + 2 * j, err(b, a)).number_format = PCT
            rr += 1
        rr += 1
        w.cell(rr, 1, "Assumption").font = B; w.cell(rr, 2, "App defaults").font = B; w.cell(rr, 3, "Estimate year").font = B
        for k, lab in (("g", "Revenue growth"), ("cogs", "Cost of goods sold, % of revenue"), ("emp", "Employee cost growth"), ("admin", "Other expenses growth"),
                       ("tax", "Effective tax rate"), ("dso", "Debtor days"), ("dio", "Stock days"), ("dpo", "Creditor days")):
            rr += 1
            w.cell(rr, 1, lab)
            for j, d in ((2, R["d1"]), (3, R["d2"])):
                w.cell(rr, j, d[k]).number_format = "0.0" if k in ("dso", "dio", "dpo") else "0.0%"
        w.column_dimensions["A"].width = 34
        for col in "BCDEFGH": w.column_dimensions[col].width = 14
        w.row_dimensions[3].height = 32

    n = wb.create_sheet("Method")
    for i, t in enumerate([
        "Automatic mapping of public figures into the app's input lines:",
        "Revenue = Sales. Cost of goods sold and employee costs = Screener's % of sales x sales. Other expenses = total expenses less those two.",
        "Other expenses also absorb the rounding difference, so profit before tax equals the published figure. Tax = profit before tax less net profit.",
        "Other income is all treated as recurring. Investments are added to cash (liquid funds).",
        "Property, plant and equipment = fixed assets + capital work in progress. Other current assets = total assets less all the lines above.",
        "Current borrowings = short-term borrowings; the rest is non-current. Other liabilities = total liabilities less all the lines above.",
        "Budget methods: 'App defaults' = settings as the app opens; 'Estimate year basis' = every assumption taken from the estimate year;",
        "'Flat' = the estimate year repeated, used as the benchmark any budget method should beat.",
        "Figures are whole Rs crore, so small lines carry rounding error."], 1):
        n.cell(i, 1, t)
    n.column_dimensions["A"].width = 130
    wb.save(path)


def main(raw_path):
    raw = json.load(open(raw_path, encoding="utf8"))
    years = raw["years"]
    # 6 years = opening balance, 3 audited, estimate, actual.
    # 5 years = no opening balance: the first audited file then holds only profit or loss and financial position.
    if len(years) not in (5, 6):
        raise SystemExit("The raw file needs 5 or 6 consecutive years: [opening], 3 audited, estimate, actual.")
    label = raw.get("label", f"budget FY{years[-1]}")
    results = {}
    for name, c in raw["companies"].items():
        Y = map_company(c, years)
        if len(years) == 5:
            Y = {years[0] - 1: Y[years[0]], **Y}
            X.NO_OPENING = True
        else:
            X.NO_OPENING = False
        years6 = sorted(Y)
        folder = os.path.join(HERE, os.path.splitext(os.path.basename(raw_path))[0], name.split(" (")[0].replace(" Ltd", ""))
        results[name] = run_company(name, Y, years6, folder)
        R = results[name]
        print(f"{name:30} revenue error: " + "  ".join(f"{m}: {err(R[m]['rev'], R['actual']['rev']):+.1%}" for m, _ in METHODS)
              + " | profit: " + "  ".join(f"{err(R[m]['pat'], R['actual']['pat']):+.1%}" for m, _ in METHODS))
    out = os.path.join(HERE, f"Back-test {os.path.splitext(os.path.basename(raw_path))[0].replace('raw_', '').replace('_', ' ')}.xlsx")
    report({**raw, "years": years6}, results, out, label)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "raw_pre_covid.json"))
