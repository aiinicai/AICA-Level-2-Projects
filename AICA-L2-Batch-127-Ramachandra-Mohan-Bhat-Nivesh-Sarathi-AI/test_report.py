"""Builds the story and every report format from the sample data. Run: python test_report.py"""
import time
from profiler import Investor, profile_investor
from data import load_sample
from scoring import run_screen, GURUS, PROFILE_WEIGHTS
from portfolio import build_portfolio, deployment_plan
from risk import risk_metrics, monte_carlo, backtest
import report

inv = Investor(38, 500_000, 15_000, "5-10 years", "Wealth creation", "Hold and wait", True,
               "Some experience", "NRI")
prof = profile_investor(inv)
fund, prices, idx = load_sample()
ranked, rejected = run_screen(fund, prices, idx, prof.risk_profile)
picks, core = build_portfolio(ranked, prof, inv.lump_sum)
tw = {t: w * (1 - prof.core_index_share) for t, w in zip(picks["ticker"], picks["weight"])}
tw[idx] = prof.core_index_share
rm = risk_metrics(prices, tw, idx, inv.lump_sum)
mc, _, _ = monte_carlo(prices, tw, inv.lump_sum, inv.monthly, prof.horizon_years)
curve, yearly, bt = backtest(prices, tw, idx)
view, ratio, sched, entry = deployment_plan(picks, inv.lump_sum - core, inv.monthly, 22, 20)
ctx = report.build_context(inv, prof, fund, prices, ranked, rejected, picks, core, rm, mc, bt,
                           curve, yearly, view, ratio, sched, entry, 22, 20,
                           "Sample data (offline)", PROFILE_WEIGHTS[prof.risk_profile], GURUS)
chapters = report.story(ctx)
for c in chapters:
    print(f"{c['no']:>2}. {c['title']:<26} | {c['headline']}")
t = time.time(); charts = report.make_charts(ctx); print(f"charts {time.time()-t:.1f}s")
for fmt in ["pdf", "pptx", "docx", "xlsx", "html"]:
    t = time.time(); b = report.build_report(fmt, ctx, chapters, charts)
    open(f"out_report.{fmt}", "wb").write(b)
    print(f"{fmt}: {len(b)/1024:.0f} KB in {time.time()-t:.1f}s")
print("ALL REPORTS BUILT")
