"""Export the back-test cases for the app's 'Tested on 3 companies' tab, and score the app's default method on them."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, next(p for p in (os.path.join(HERE, "..", "app"), os.path.join(HERE, "..", "python")) if os.path.isdir(p)))
import backtest as B, engine as E

cases = []
for f in ("raw_pre_covid.json", "raw_covid.json"):
    raw = json.load(open(os.path.join(HERE, f), encoding="utf8"))
    for name, c in raw["companies"].items():
        Y = B.map_company(c, raw["years"])
        yy = sorted(Y)[-5:]                       # 3 audited, estimate, actual
        cases.append(dict(company=name.replace(" Ltd", ""), period="Pre-COVID" if yy[-1] < 2020 else "COVID and after", last=yy[2],
                          audit={k: [Y[y][k] for y in yy[:3]] for k in E.KEYS}, est={k: Y[yy[3]][k] for k in E.KEYS},
                          actual={k: Y[yy[4]][k] for k in E.KEYS}))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "cases.json")
json.dump(cases, open(out, "w"))

hits = 0
for c in cases:
    s = E.new_state()
    s.update(last=c["last"], end_month=3, loaded=True, aud=c["audit"], est=c["est"])
    b, a = E.run(s)["bud"], E.derive(dict(c["actual"]), c["est"])
    es = [(b[k] - a[k]) / abs(a[k]) for k in ("rev", "gp", "ebitda", "pat", "ta")]
    hits += sum(abs(e) <= E.TOL for e in es)
    print(f"{c['company'][:16]:16} FY{c['last'] + 2}  " + "  ".join(f"{e:+7.1%}" for e in es))
print("within 10%:", hits, "of", 5 * len(cases))
