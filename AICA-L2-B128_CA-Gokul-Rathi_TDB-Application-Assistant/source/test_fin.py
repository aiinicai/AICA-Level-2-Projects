"""Tests for fincore: analysis, projection arithmetic, balance, TDB mapping, Excel template."""
import os, tempfile
import fincore as fc
import tdb_core as core

def close(a, b, tol=1e-6):
    assert abs(a - b) < tol, (a, b)

def series(**kw):
    return {k: [float(x) for x in v] for k, v in kw.items()}

# ---- hand-checked single year, no project ----
pl = series(sales=[800, 900, 1000], materials=[0, 0, 0], employee=[0, 0, 0], other_exp=[0, 0, 0])
bs = series(share_cap=[0, 0, 100], reserves=[0, 0, 100], fixed=[0, 0, 200])
asm = {"scalars": {k: d for k, _, d in fc.ASM_SCALARS}, "grid": [[10.0, 60.0, 200.0, 0.0, 0.0] for _ in range(8)]}
asm["scalars"].update(tax=25.0, dep_rate=10.0, dd=0.0, idays=0.0, cd=0.0)
fr = core.funding(0, 50, 2)
r = fc.project(pl, bs, asm, fr, 0, 2)
y = r["years"][0]
close(y["sales"], 1100); close(y["var"], 660); close(y["dep"], 20)
close(y["pbt"], 220); close(y["tax"], 55); close(y["pat"], 165)
close(y["cash"], 185); close(y["net_block"], 180); close(y["nw"], 365); close(y["diff"], 0)
assert all(abs(x["diff"]) < 1e-6 for x in r["years"])
assert r["error"] is None and len(r["rows"]) == 8

# ---- project with TDB loan: cost 1000, 50% loan, 2 years ----
pl2 = series(sales=[800, 900, 1000], materials=[480, 540, 600], employee=[100, 100, 100], other_exp=[60, 60, 60],
             dep=[20, 20, 20], fin=[10, 10, 10], tax=[30, 40, 50], repay=[10, 10, 10])
bs2 = series(share_cap=[0, 0, 200], reserves=[0, 0, 150], term_debt=[0, 0, 100], wc_debt=[0, 0, 50], payables=[0, 0, 80],
             other_cl=[0, 0, 20], other_ncl=[0, 0, 0], fixed=[0, 0, 300], other_nca=[0, 0, 30], inventory=[0, 0, 100],
             receivables=[0, 0, 150], cash=[0, 0, 20], other_ca=[0, 0, 0])
assert abs(fc.bs_totals(bs2, 2)["diff"]) < 1e-9
sc, grid = fc.suggest(pl2, bs2)
asm2 = {"scalars": sc, "grid": grid}
asm2["grid"][2][3] = 300.0     # project sales from year 3
fr2 = core.funding(1000, 50, 2)
r2 = fc.project(pl2, bs2, asm2, fr2, 1000, 2)
assert r2["error"] is None
for x in r2["years"]:
    close(x["diff"], 0, 1e-6)
# loan: drawn 250 in each of years 1-2 (50% of 500 capex a year); outstanding after year 2 = 500
close(r2["years"][1]["tdb_bal"] + 0, 500 - r2["years"][1]["tdb_repay"])
assert r2["years"][1]["tdb_repay"] == 0
# instalments: 9 x 500/9 over years 3..7 for a 2-year project, nothing in year 8
pr, it = fc.tdb_by_year(fr2, 2)
close(sum(pr), 500); close(sum(it), fr2["total_interest"])
assert [round(p, 3) for p in pr] == [0, 0, 55.556, 111.111, 111.111, 111.111, 111.111, 0]
assert abs(r2["years"][7]["tdb_bal"]) < 1e-6 and r2["last_repay_year"] == 7
# 3-year project reaches year 8
fr3 = core.funding(1000, 50, 3)
pr3, _ = fc.tdb_by_year(fr3, 3)
assert pr3[7] > 0 and pr3[0] == 0
r3 = fc.project(pl2, bs2, asm2, fr3, 1000, 3)
assert r3["last_repay_year"] == 8 and abs(r3["years"][7]["tdb_bal"]) < 1e-6
# mapping to Projections rows
m = r2["rows"][3]; y4 = r2["years"][3]
close(m["pat"], y4["pat"]); close(m["repay"], y4["term_rep"]); close(m["interest"], y4["term_int"])
close(m["fixed"], y4["fixed_cash"] + y4["wc_int"] + y4["dep"] + y4["term_int"])
close(y4["dscr"], (y4["pat"] + y4["dep"] + y4["term_int"]) / (y4["term_int"] + y4["term_rep"]))
# equity mode
fe = core.funding(1000, 50, 2, mode="Equity", equity_share=25)
re = fc.project(pl2, bs2, asm2, fe, 1000, 2)
assert all(abs(x["diff"]) < 1e-6 for x in re["years"]) and all(x["tdb_bal"] == 0 for x in re["years"])
# unbalanced opening is refused
bad = {k: list(v) for k, v in bs2.items()}; bad["cash"][2] += 10
assert "does not balance" in fc.project(pl2, bad, asm2, fr2, 1000, 2)["error"]
# new company: no past data at all still balances
z = fc.project({}, {}, asm2, fr2, 1000, 2)
assert z["error"] is None and all(abs(x["diff"]) < 1e-6 for x in z["years"])

# ---- analysis ----
a = fc.analyse(pl2, bs2, ["A", "B", "C"])
rows = {l: v for l, v, _ in a["rows"]}
close(rows["Sales growth"][2], 1000 / 900 - 1)
close(rows["EBITDA"][2], 1000 - 600 - 100 - 60)
close(rows["Current ratio"][2], 270 / 150)
close(rows["Debt-equity (borrowings / net worth)"][2], 150 / 350)
close(rows["Receivable days"][2], 150 / 1000 * 365)
close(rows["Debt service coverage (PAT + depreciation + interest) / (interest + repayment)"][2], (160 + 20 + 10) / 20)
spike = series(sales=[100, 100, 200], materials=[50, 50, 50])
fl = fc.analyse(spike, {}, ["A", "B", "C"])["flags"]
assert any("sales moved 100%" in f for f in fl)

# ---- parsing and case data ----
assert fc.parse_num("1,234.5") == (1234.5, True) and fc.parse_num("(50)") == (-50.0, True) and fc.parse_num("abc")[1] is False
case = {"fin": {"years": ["x", "", "z"], "pl": {"sales": ["100", "1,000", "abc"]}, "bs": {}}, "fund": {"cost": 0}}
mod = fc.model(case)
assert mod["labels"] == ["x", "Year 2", "z"] and any("not a number" in p for p in mod["problems"]) and mod["proj"] is None

# ---- Excel template round trip ----
tmp = os.path.join(tempfile.mkdtemp(), "t.xlsx")
fc.make_template(tmp)
from openpyxl import load_workbook
wb = load_workbook(tmp)
ws = wb["Balance Sheet"]; ws["B2"] = "Rs crore"
ws["A5"].value  # Share capital
ws["D5"] = 2.0; ws["D6"] = 1.5
ws["A17"].value
wp = wb["P&L"]; wp["B2"] = "Rs"; wp["D5"] = 5000000; wp["D6"] = "n/a"
wb.save(tmp)
data, msgs = fc.import_template(tmp)
close(data["bs"]["share_cap"][2], 200.0); close(data["bs"]["reserves"][2], 150.0)
close(data["pl"]["sales"][2], 50.0)
assert any("not a number" in m for m in msgs) and data["years"][2] == "FY 2025-26"
print("fin tests passed")
