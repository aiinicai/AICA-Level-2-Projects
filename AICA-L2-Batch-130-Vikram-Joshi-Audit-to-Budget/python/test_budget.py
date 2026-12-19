"""Run: python test_budget.py   (checks the calculations, the import and the sample files)"""
import itertools
import os
import tempfile

import engine as E
import excel_io as X

fails = 0


def ok(name, cond, extra=""):
    global fails
    fails += not cond
    print("PASS" if cond else "FAIL", name, extra)


near = lambda a, b, e=1e-6: abs(a - b) < e
S = E.new_state(True)
R = E.run(S)
ok("sample balance sheets balance", all(y["chk"] == 0 for y in R["years"][:4]))
# revenue growth: weighted to recent years (estimate year included), capped at +/-5%
g = ((20650 / 18400 - 1) * 2 + (23900 / 20650 - 1) * 3 + (27000 / 23900 - 1) * 4) / 9
ok("revenue by hand", near(R["bud"]["rev"], 27000 * (1 + max(-E.CAP, min(E.CAP, g)))), f"{R['bud']['rev']:.1f}")
# cost of goods sold: average % of revenue over the audited and estimate years
ok("cost of goods sold by hand", near(R["bud"]["cogs"], R["bud"]["rev"] * (11408 / 18400 + 13010 / 20650 + 15296 / 23900 + 17415 / 27000) / 4))
ok("employee costs by hand", near(R["bud"]["emp"], 3810 * (1 + ((3050 / 2760 - 1) + (3420 / 3050 - 1)) / 2)))
ok("one-offs not repeated", R["bud"]["gain"] == R["bud"]["restr"] == 0)

n = bad = 0
for mode, basis, est, sc in itertools.product(("pct", "growth"), ("avg", "weighted", "latest", "est"), (0, 1), ("cons", "base", "str")):
    s = E.new_state(True)
    s["active"], s["season"] = sc, [1, 2, 3, 0, 5, 1, 1, 1, 1, 1, 1, 4]
    if not est:
        s["est"] = None
    for k in E.DKEYS:
        s["drv"][k]["basis"] = basis
    for k in E.COSTS:
        s["drv"][k]["mode"] = mode
    r = E.run(s)
    n += 1
    b = r["bud"]
    bad += any(abs(y["chk"]) > 1e-6 for y in r["years"])
    bad += not near(sum(v for _, v in E.bridge(r)) + r["last"]["pbt"], b["pbt"])
    for fw in E.STATEMENTS:
        st = {k: rows for _, k, rows in E.STATEMENTS[fw]}
        for y in r["years"][1:]:
            v = {l: E.value(y, t) for _, l, t in st["cf"]}
            bad += not near([x for l, x in v.items() if l.startswith("Cash at end")][0], y["cash"])          # closing cash ties to balance sheet
            q = [E.value(y, t) for kd, l, t in st["eq"] if kd == "t"]
            bad += not near(q[0] + q[1], q[2])                                                               # equity statement ties
        for y in r["years"]:                                                                                 # each total equals the lines above it
            run = 0
            for kd, l, t in st["pl"]:
                if kd == "r":
                    run += E.value(y, t)
                elif kd == "t":
                    bad += not near(run, E.value(y, t))
            t = [E.value(y, t) for kd, l, t in st["bs"] if l.startswith("Total assets") or l.startswith("Total equity and") or l.startswith("Total liabilities and")]
            bad += not near(t[0], t[1])
    for key in ("rev", "op", "pat"):
        sign = {"rev": {"rev": 1}, "op": E._OP, "pat": E._PAT}[key]
        bad += not near(sum(E.value(m, sign) for m in E.monthly(s, b)), b[key])
ok("statements tie in every setting", bad == 0, f"{n} settings, IFRS and US GAAP")
b = R["bud"]
ok("IFRS and US GAAP operating cash differ only by interest", near(b["cfo_if"] - b["cfo_us"], b["fin"]))
z = E.new_state()
z["est"] = {k: 0.0 for k in E.KEYS}
E.findings(z, E.run(z)), E.backtest(z), E.sensitivity(z), E.monthly(z, E.run(z)["bud"])
ok("blank company does not crash", True)

with tempfile.TemporaryDirectory() as d:
    years = {}
    for i in range(4):
        m = X.read_file(X.write_sample(i, d))[0]
        years.update(m["years"])
        ok(f"sample {i + 1} reads cleanly", m["skip"] == [] and m["company"] == E.SAMPLE_COMPANY and m["currency"] == E.SAMPLE_CCY, str(m["skip"]))
    a = X.assemble(years)
    ok("samples give FY2027 budget", a["ok"] and a["budget"] == 2027 and a["est"] == 2026)
    ok("uploaded figures equal the source", all([years[2023 + i]["vals"][k] for i in range(3)] == E.SAMPLE[k] and years[2026]["vals"][k] == E.SAMPLE_EST[k] for k in E.KEYS))
    p = os.path.join(d, "x.pdf")
    open(p, "w").close()
    try:
        X.read_file(p)
        ok("PDF refused", False)
    except ValueError as e:
        ok("PDF refused with explanation", "cannot read PDFs" in str(e))
t = X.map_sheets([("", X.parse_text('Line item,2025,2024,2023\nNet sales,"23,900","20,650","18,400"\nCost of sales,(15296),(13010),(11408)\nSalaries,3000,2700,2500\nStaff benefits,420,350,260\n'
                                    'Accounts payable,5,5,5\nCurrent liabilities,,,\nBank loans,7,7,7\nNon-current liabilities,,,\nBank loans,9,9,9\nMystery,1,2,3'))])
v = t["years"]
ok("US-style names, newest year first, mixed signs", v[2023]["vals"]["cogs"] == 11408 and v[2025]["vals"]["emp"] == 3420 and v[2024]["vals"]["debtc"] == 7 and v[2024]["vals"]["debtl"] == 9 and t["skip"] == ["Mystery"])
ok("missing years explained", "one more" in X.assemble({2023: dict(est=False), 2024: dict(est=False)})["msg"])
print("fails", fails)
if __name__ == "__main__":
    print({k: [round(y[k]) for y in R["years"]] for k in ("rev", "op", "pbt", "pat", "cash")})
    print("backtest", [round(x, 4) for x in E.backtest(S)[1:]])
