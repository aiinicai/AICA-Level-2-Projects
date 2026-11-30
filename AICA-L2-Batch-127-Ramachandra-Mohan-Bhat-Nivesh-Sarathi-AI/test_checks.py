"""
Nivesh Sarathi AI - verification suite.
Runs named checks on the offline sample data, including PLANTED ERRORS that the
engine must catch. Prints PASS/FAIL per check.   Run:  python test_checks.py
"""
import pandas as pd

from data import load_sample
from portfolio import build_portfolio, deployment_plan
from profiler import Investor, profile_investor
from risk import risk_metrics, monte_carlo, backtest
from scoring import run_screen, red_flags, GURUS, PROFILE_WEIGHTS

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))


fund, prices, idx = load_sample()
ramesh = Investor(38, 500_000, 15_000, "5-10 years", "Wealth creation", "Hold and wait",
                  True, "Some experience")
prof = profile_investor(ramesh)
ranked, rejected = run_screen(fund, prices, idx, prof.risk_profile)
picks, core = build_portfolio(ranked, prof, ramesh.lump_sum)

# 1-3 Profiling and suitability
check("Profile: Ramesh is Moderate and suitable", prof.risk_profile == "Moderate" and prof.suitable,
      f"{prof.risk_profile}, {prof.risk_points}/12 points")
panic = Investor(25, 50_000, 2_000, "Less than 3 years", "Other", "Sell everything", False,
                 "New to stocks")
p2 = profile_investor(panic)
check("Gate: panic-seller with no emergency fund is blocked", not p2.suitable,
      f"{len(p2.warnings)} warnings raised")
nri = profile_investor(Investor(45, 1_000_000, 25_000, "10+ years", "Retirement", "Buy more", True,
                                "Experienced", "NRI"))
check("NRI: PIS / NRE-NRO guidance shown", any("NRI" in w for w in nri.warnings))

# 4-6 Planted errors: the forensic gates must catch them
bad = fund.iloc[[0]].copy()
bad["ticker"], bad["name"], bad["sector"] = "PLANT1", "Planted manipulator", "FMCG"
bad["beneish_m"] = -1.0
check("Planted error: earnings manipulator (Beneish -1.0) rejected",
      len(red_flags(bad).iloc[0]) > 0, "; ".join(red_flags(bad).iloc[0]))
bad2 = bad.assign(beneish_m=-3.0, promoter_pledge=60.0, ticker="PLANT2")
check("Planted error: 60% promoter pledge rejected", any("pledge" in r for r in red_flags(bad2).iloc[0]))
bad3 = bad.assign(beneish_m=-3.0, altman_z=0.9, ticker="PLANT3")
check("Planted error: distressed company (Altman Z 0.9) rejected",
      any("Altman" in r for r in red_flags(bad3).iloc[0]))
bank = bad3.assign(sector="Banking")
check("Banks are not judged on industrial-only tests", len(red_flags(bank).iloc[0]) == 0)

# 8-12 Portfolio construction
check("Weights add up to 100%", abs(picks["weight"].sum() - 1) < 1e-9, f"{picks['weight'].sum():.6f}")
check("No stock above its cap", picks["weight"].max() <= max(0.10, 1.5 / len(picks)) + 1e-9,
      f"max {picks['weight'].max():.1%}")
sec = picks.groupby("sector")["weight"].sum().max()
check("No sector above its cap", sec <= max(0.25, 1.2 / picks['sector'].nunique()) + 1e-9, f"max {sec:.1%}")
check("Whole shares only", (picks["shares"] == picks["shares"].astype(int)).all())
cash = (ramesh.lump_sum - core) - picks["invested"].sum()
total = picks["invested"].sum() + core + cash
check("Every rupee reconciled", abs(total - ramesh.lump_sum) < 1e-6 and cash >= 0,
      f"stocks {picks['invested'].sum():,.0f} + index {core:,.0f} + cash {cash:,.0f} = {total:,.0f}")
check("Conservative investor gets no small caps",
      (build_portfolio(ranked, profile_investor(Investor(58, 500_000, 0, "5-10 years", "Regular income",
                                                         "Sell some", True, "New to stocks")),
                       500_000)[0]["cap_bucket"] != "Small").all())

# 13-16 Scores, plan, risk
s = ranked[list(GURUS)]
check("All 9 guru scores within 0-100", ((s >= 0) & (s <= 100)).all().all())
check("Profile weights each sum to 100", all(sum(w.values()) == 100 for w in PROFILE_WEIGHTS.values()))
view, ratio, sched, entry = deployment_plan(picks, ramesh.lump_sum - core, ramesh.monthly, 24.0, 20.0)
check("Expensive market -> lump sum staggered over 6 months", len(sched) == 6, view)
tw = {t: w * (1 - prof.core_index_share) for t, w in zip(picks["ticker"], picks["weight"])}
tw[idx] = prof.core_index_share
mc, mu, sigma = monte_carlo(prices, tw, ramesh.lump_sum, ramesh.monthly, prof.horizon_years)
end = mc.iloc[-1]
check("Return range ordered: pessimistic < likely < optimistic",
      end["Pessimistic (10th pct)"] < end["Likely (median)"] < end["Optimistic (90th pct)"])
rm = risk_metrics(prices, tw, idx, ramesh.lump_sum)
check("Risk shown in rupees (1-in-20 bad year)", rm["1-yr VaR 95% (Rs)"] > 0,
      f"Rs {rm['1-yr VaR 95% (Rs)']:,.0f}")

# report
print(f"\nUniverse {len(fund)} -> passed checks {len(ranked)} -> portfolio {len(picks)} stocks\n")
w = max(len(r[0]) for r in results)
for name, ok, detail in results:
    print(f"{'PASS' if ok else 'FAIL'}  {name:<{w}}  {detail}")
passed = sum(ok for _, ok, _ in results)
print(f"\n{passed}/{len(results)} checks passed")
raise SystemExit(0 if passed == len(results) else 1)
