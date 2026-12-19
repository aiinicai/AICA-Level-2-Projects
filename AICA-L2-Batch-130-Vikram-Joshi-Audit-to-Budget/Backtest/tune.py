"""Score candidate budget methods on every back-test case: how many key lines land within +/-10% of actual."""
import json, os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, next(p for p in (os.path.join(HERE, "..", "app"), os.path.join(HERE, "..", "python")) if os.path.isdir(p)))
import engine as E, backtest as B

CASES = []
for f in ("raw_pre_covid.json", "raw_covid.json"):
    raw = json.load(open(os.path.join(HERE, f), encoding="utf8"))
    for name, c in raw["companies"].items():
        Y = B.map_company(c, raw["years"])
        if len(raw["years"]) == 5:
            Y = {raw["years"][0] - 1: Y[raw["years"][0]], **Y}
        ys = sorted(Y)
        CASES.append((f"{name.split()[0]} FY{ys[5]}", Y, ys))

RATIOS = ("cogs", "dso", "dio", "dpo", "oca", "ocl", "tax", "capex", "dep", "pay")


def state(Y, ys):
    s = E.new_state()
    s.update(last=ys[3], end_month=3, loaded=True, aud={k: [Y[y][k] for y in ys[1:4]] for k in E.KEYS}, est=dict(Y[ys[4]]))
    return s


def method(s, growth, costs, ratios):
    for k in ("emp", "rent", "sm", "admin"):
        if costs in ("pct_est", "pct_avg4"):
            s["drv"][k].update(mode="pct", basis="est")
    for k in E.DKEYS:
        if s["drv"][k]["basis"] != "manual":
            s["drv"][k]["basis"] = (ratios if ratios != "avg4" else "avg") if k in RATIOS else s["drv"][k]["basis"]
    avg4 = lambda k: (lambda h: sum(h) / len(h) if h else 0.0)([v for i in range(4) if (v := E.hist(s, k, i)) is not None])
    if ratios == "avg4":
        for k in RATIOS:
            if k != "pay": s["drv"][k].update(basis="manual", man=avg4(k))
    if costs == "pct_avg4":
        for k in ("emp", "rent", "sm", "admin"): s["drv"][k].update(basis="manual", man=avg4(k))
    # growth
    if growth in ("avg", "weighted", "latest", "est"):
        s["drv"]["g"]["basis"] = growth
    else:
        hist = [E.hist(s, "g", i) for i in range(1, 4)]
        hist = [h for h in hist if h is not None]
        if growth == "zero":
            v = 0.0
        elif growth == "median":
            v = sorted(hist)[len(hist) // 2]
        elif growth.startswith("cap"):                       # weighted, capped at +/- cap
            cap = float(growth[3:]) / 100
            w = sum(h * (i + 1) for i, h in enumerate(hist)) / sum(range(1, len(hist) + 1))
            v = max(-cap, min(cap, w))
        elif growth == "half_est":
            v = E.hist(s, "g", 3) / 2
        s["drv"]["g"].update(basis="manual", man=v)
    s["drv"]["oi"].update(basis="manual", man=0.0)
    return E.run(s)["bud"]


KEY = [("Revenue", "rev"), ("Gross profit", "gp"), ("EBITDA", "ebitda"), ("Profit", "pat"), ("Total assets", "ta")]
grid = list(itertools.product(["avg", "weighted", "latest", "est", "zero", "median", "cap5", "cap10", "half_est"],
                              ["growth", "pct_est", "pct_avg4"], ["latest", "est", "avg", "weighted", "avg4"]))
scores = []
for g, c, r in grid:
    hits, errs = 0, {k: [] for _, k in KEY}
    for _, Y, ys in CASES:
        b = method(state(Y, ys), g, c, r)
        a = E.derive(dict(Y[ys[5]]), Y[ys[4]])
        for _, k in KEY:
            e = (b[k] - a[k]) / abs(a[k])
            errs[k].append(e); hits += abs(e) <= 0.10
    scores.append((hits, -sum(abs(x) for x in errs["rev"]), (g, c, r), errs))
scores.sort(reverse=True)
default = ("default",)
print("cases:", [c[0] for c in CASES])
print(f"{'growth':9}{'costs':9}{'ratios':9} hits/{len(CASES) * len(KEY)}  " + "  ".join(f"{l[:7]:>7}" for l, _ in KEY) + "   (mean abs error)")
for h, _, (g, c, r), errs in scores[:12]:
    print(f"{g:9}{c:9}{r:9} {h:4}       " + "  ".join(f"{sum(abs(x) for x in errs[k]) / len(errs[k]):7.1%}" for _, k in KEY))
best = scores[0]
json.dump(dict(best=best[2], errs=best[3], cases=[c[0] for c in CASES]), open(os.path.join(HERE, "tune_best.json"), "w"), indent=1)
print("\nBest method, per case (error %):")
for i, (n, _, _) in enumerate(CASES):
    print(f"  {n:18}" + "  ".join(f"{l[:7]}: {best[3][k][i]:+6.1%}" for l, k in KEY))
