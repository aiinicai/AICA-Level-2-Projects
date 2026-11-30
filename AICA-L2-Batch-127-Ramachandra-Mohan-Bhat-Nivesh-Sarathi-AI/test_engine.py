"""End-to-end check of the engine without the web app. Run: python test_engine.py"""
import pandas as pd
from profiler import Investor, profile_investor
from data import load_sample
from scoring import run_screen
from portfolio import build_portfolio, deployment_plan
from risk import risk_metrics, monte_carlo, backtest
from explain import explain_stock

pd.set_option("display.width", 160)

ramesh = Investor(age=38, lump_sum=500_000, monthly=15_000, horizon="5-10 years",
                  goal="Wealth creation", fall_reaction="Hold and wait",
                  emergency_fund=True, experience="Some experience")
prof = profile_investor(ramesh)
print("PROFILE:", prof)

fund, prices, idx = load_sample()
ranked, rejected = run_screen(fund, prices, idx, prof.risk_profile)
print(f"\nScreened {len(fund)} -> {len(ranked)} clean, {len(rejected)} rejected")
print(rejected.head(8).to_string())

picks, core = build_portfolio(ranked, prof, ramesh.lump_sum)
print(f"\nPORTFOLIO ({len(picks)} stocks), index-fund core Rs {core:,.0f}")
print(picks[["ticker", "sector", "cap_bucket", "composite", "weight", "amount", "shares"]].to_string())
assert abs(picks["weight"].sum() - 1) < 1e-6
print("max stock wt", picks["weight"].max().round(3),
      "max sector wt", picks.groupby("sector")["weight"].sum().max().round(3))

view, ratio, sched, entry = deployment_plan(picks, ramesh.lump_sum, ramesh.monthly, 22.0, 20.0)
print("\n", view); print(sched.to_string()); print(entry.head().to_string())

w = dict(zip(picks["ticker"], picks["weight"]))
print("\nRISK:", {k: round(v, 3) for k, v in risk_metrics(prices, w, idx, ramesh.lump_sum).items()})
mc, mu, sig = monte_carlo(prices, w, ramesh.lump_sum, ramesh.monthly, prof.horizon_years)
print(mc.tail(3).to_string())
curve, yearly, stats = backtest(prices, w, idx)
print(stats.round(3)); print(yearly)
print("\n", explain_stock(picks.iloc[0], prof.risk_profile, use_llm=False))

# Edge case: unsuitable investor
bad = Investor(25, 50_000, 2_000, "Less than 3 years", "Other", "Sell everything", False, "New to stocks")
p2 = profile_investor(bad)
assert not p2.suitable and len(p2.warnings) >= 3
print("\nUnsuitable investor correctly gated:", p2.warnings[0][:60], "...")
for rp in ["Conservative", "Aggressive"]:
    r, _ = run_screen(fund, prices, idx, rp)
    p = profile_investor(ramesh); p.risk_profile = rp
    pk, _ = build_portfolio(r, p, 500_000)
    print(rp, "->", len(pk), "stocks, top:", pk["ticker"].head(3).tolist())
print("\nALL CHECKS PASSED")
