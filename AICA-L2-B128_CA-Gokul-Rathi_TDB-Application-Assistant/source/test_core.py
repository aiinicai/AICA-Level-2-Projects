import math
import tdb_core as c

# eligibility
ok, why = c.eligibility({k: True for k, _, _ in c.ELIGIBILITY_QUESTIONS})
assert ok and not why
ok, why = c.eligibility({})
assert not ok and len(why) == len(c.ELIGIBILITY_QUESTIONS)

# funding: Rs 1000 lakh, 50%, 2 years
f = c.funding(1000, 50, 2)
assert abs(f["assist"] - 500) < 1e-9 and abs(f["own"] - 500) < 1e-9 and abs(f["fee"] - 5) < 1e-9
p = sum(r["principal"] for r in f["schedule"])
assert abs(p - 500) < 1e-9 and len(f["schedule"]) == 9
# accrued interest before first instalment = 500*5%*(1+1)=50, all recovered through spread
cur = sum(((500 - (500 / 9) * k) * 0.025) for k in range(1, 9))
assert abs(f["total_interest"] - (cur + 50)) < 1e-6, f["total_interest"]
# caps
f2 = c.funding(1000, 80, 5)
assert f2["share"] == 50 and len(f2["warnings"]) == 2
f3 = c.funding(400, 70, 2, dpiit_special=True)
assert f3["share"] == 70
eq = c.funding(1000, 0, 2, mode="Equity", equity_share=40)
assert eq["assist"] == 250

# DSCR / IRR / payback
d, avg = c.dscr_rows([{"pat": 50, "dep": 20, "interest": 10, "repay": 30}, {"pat": 0, "dep": 0, "interest": 0, "repay": 0}])
assert abs(d[0] - 2.0) < 1e-9 and d[1] is None and abs(avg - 2.0) < 1e-9
r = c.irr([-100, 60, 60])
assert abs(r - 0.1306623) < 1e-5, r
assert c.irr([-100, -10]) is None
assert abs(c.payback([-100, 60, 60]) - (1 + 40 / 60)) < 1e-9
assert c.payback([-100, 10]) is None
assert c.debt_equity(100, 0) is None and c.debt_equity(100, 50) == 2
print("core tests passed")

# sensitivity
rows = [{"pat": 70, "dep": 20, "interest": 30, "repay": 50, "cf": 120, "sales": 1000, "var": 600, "fixed": 250}] * 3
be, cbe = c.break_even(rows[0])
assert abs(be - 62.5) < 1e-9 and abs(cbe - 57.5) < 1e-9
assert c.break_even({"sales": 100, "var": 120, "fixed": 10}) == (None, None)
base = c.evaluate(rows, 300)
same, cost = c.apply_scenario(rows, 300, {})
assert same == [dict(r) for r in rows] and cost == 300
# price -10%: sales down 100, PAT down 100*(1-0.25)=75 with 25% tax
r2, _ = c.apply_scenario(rows, 300, {"price": -10}, tax_rate=25)
assert abs(r2[0]["pat"] - (70 - 75)) < 1e-9 and abs(r2[0]["cf"] - (120 - 75)) < 1e-9 and r2[0]["var"] == 600
# volume -10%: contribution down 40 -> PAT down 30
r3, _ = c.apply_scenario(rows, 300, {"volume": -10}, tax_rate=25)
assert abs(r3[0]["pat"] - 40) < 1e-9 and abs(r3[0]["var"] - 540) < 1e-9
# rate 10% -> 12%: interest 30 -> 36; DSCR numerator includes new interest
r4, _ = c.apply_scenario(rows, 300, {"rate": 2}, tax_rate=25, base_rate=10)
assert abs(r4[0]["interest"] - 36) < 1e-9 and abs(r4[0]["pat"] - (70 - 4.5)) < 1e-9 and abs(r4[0]["fixed"] - 256) < 1e-9
# fixed cash costs (250-20-30=200) +10% -> PAT down 15
r5, _ = c.apply_scenario(rows, 300, {"fixed": 10}, tax_rate=25)
assert abs(r5[0]["pat"] - 55) < 1e-9
# overrun touches only outlay
r6, cost6 = c.apply_scenario(rows, 300, {"overrun": 20})
assert cost6 == 360 and r6 == [dict(r) for r in rows]
# delay: first year earns nothing, obligations stay
r7, _ = c.apply_scenario(rows, 300, {"delay": 1})
assert r7[0]["pat"] == 0 and r7[0]["repay"] == 50 and r7[1]["pat"] == 70
res = c.sensitivity(rows, 300, c.STANDARD_SCENARIOS, tax_rate=25)
assert res[0]["name"] == "Base case" and res[0]["verdict"] == "Comfortable"
assert res[2]["min"] < res[1]["min"] < res[0]["min"]          # deeper price cut, worse DSCR
assert res[10]["verdict"] == "Cannot service debt in some year"  # delay
assert res[9]["irr"] < res[8]["irr"] < res[0]["irr"]          # overruns lower IRR
print("sensitivity tests passed")
