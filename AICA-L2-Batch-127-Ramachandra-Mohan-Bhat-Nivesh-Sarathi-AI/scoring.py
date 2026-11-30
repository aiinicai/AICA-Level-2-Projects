"""Steps 3-4 - Universe filter, red-flag gates and the multi-guru scoring engine.

Each guru model returns a 0-100 score per stock. Thresholds are starting points
taken from each investor's published approach; calibrate them during the build.
"""
import numpy as np
import pandas as pd


def scale(x, bad, good):
    """Linear 0-1 score: `bad` or worse -> 0, `good` or better -> 1 (works both directions)."""
    x = np.asarray(x, dtype=float)
    s = (x - bad) / (good - bad)
    return np.clip(np.nan_to_num(s, nan=0.0), 0, 1)


# ---------------------------------------------------------------- filters
def universe_filter(f, min_mcap_cr=500, min_daily_value_cr=1.0):
    keep = (f["mcap_cr"] >= min_mcap_cr) & (f["avg_daily_value_cr"] >= min_daily_value_cr) \
        & (f["profit_years10"] >= 6)
    return f[keep].copy(), f[~keep].assign(reason="Too small, illiquid or loss-making")


def red_flags(f):
    """Pass/fail forensic + governance gates. Returns a list of reasons per stock."""
    reasons = []
    for _, r in f.iterrows():
        why = []
        # Altman, Beneish and cash-conversion tests are built for industrial companies,
        # not banks/NBFCs, so financials skip them.
        financial = any(w in str(r["sector"]) for w in ("Bank", "Financ"))
        if r["altman_z"] < 1.8 and not financial:
            why.append(f"Altman Z {r['altman_z']:.2f} in distress zone (<1.8)")
        if r["beneish_m"] > -1.78 and not financial:
            why.append(f"Beneish M {r['beneish_m']:.2f} signals possible earnings manipulation (>-1.78)")
        if r["promoter_pledge"] > 25:
            why.append(f"Promoter pledge {r['promoter_pledge']:.0f}% (>25%)")
        if r["auditor_flag"] == 1:
            why.append("Auditor resignation or qualification")
        if r["cfo_pat"] < 0.5 and not financial:
            why.append(f"Weak cash conversion: CFO/PAT {r['cfo_pat']:.2f} (<0.5)")
        reasons.append(why)
    return pd.Series(reasons, index=f.index)


# ---------------------------------------------------------------- guru models
def graham(f):
    s = (20 * scale(f["pe"], 25, 15)
         + 20 * np.maximum(scale(f["pb"], 3, 1.5), scale(f["pe"] * f["pb"], 40, 22.5))
         + 15 * scale(f["current_ratio"], 1.0, 2.0)
         + 15 * scale(f["profit_years10"], 7, 10)
         + 15 * scale(f["dividend_years10"], 5, 10)
         + 15 * scale(f["eps_cagr5"], 0, 3))
    return s


def buffett(f):
    pe_vs_hist = f["pe"] / f["pe_5y_avg"]
    return (30 * scale(f["roe_avg10"], 10, 20)
            + 15 * scale(f["roe_min10"], 8, 15)
            + 20 * scale(f["debt_equity"], 1.0, 0.2)
            + 10 * scale(f["opm_change3"], -3, 1)
            + 15 * scale(f["fcf_positive_years10"], 5, 10)
            + 10 * scale(pe_vs_hist, 1.5, 0.9))


def lynch(f):
    growth = f["eps_cagr5"].clip(lower=0.1)
    peg = f["pe"] / growth
    too_hot = (f["eps_cagr5"] > 35).astype(float) * 10     # very high growth rarely lasts
    return 50 * scale(peg, 2.0, 0.8) + 30 * scale(f["eps_cagr5"], 5, 15) \
        + 20 * scale(f["debt_equity"], 1.0, 0.3) - too_hot


def magic_formula(f):
    ey_rank = (1 / f["ev_ebit"]).rank(ascending=False)
    roc_rank = f["roc_greenblatt"].rank(ascending=False)
    combined = (ey_rank + roc_rank).rank()
    return 100 * (1 - (combined - 1) / max(len(f) - 1, 1))


def piotroski(f):
    return 100 * f["piotroski"] / 9


def coffee_can(f):
    passes = (f["rev_growth_min10"] >= 10) & (f["roce_min10"] >= 15)
    partial = 50 * scale(f["rev_growth_min10"], 0, 10) + 50 * scale(f["roce_min10"], 5, 15)
    return np.where(passes, 100, np.minimum(partial, 85))


def neff(f):
    tr = (f["eps_cagr5"].clip(lower=0) + f["dividend_yield"]) / f["pe"]
    return 70 * scale(tr, 0.7, 2.0) + 30 * scale(f["pe"], 25, 10)


def qglp(f):
    return (30 * scale(f["roce_avg10"], 10, 25)
            + 30 * scale(f["eps_cagr5"], 8, 20)
            + 20 * scale(f["rev_cagr10"], 5, 15)
            + 20 * scale(f["pe"] / f["pe_5y_avg"], 1.4, 0.9))


def canslim(f, prices, index_col):
    """Growth + momentum proxy (CAN SLIM). Needs price history."""
    last = prices.iloc[-1]
    yr_ago = prices.iloc[-252] if len(prices) > 252 else prices.iloc[0]
    rel = (last / yr_ago - 1) - (last[index_col] / yr_ago[index_col] - 1)
    hi52 = prices.iloc[-252:].max()
    near_high = last / hi52
    rel_s = f["ticker"].map(rel * 100).fillna(0)
    near_s = f["ticker"].map(near_high).fillna(0)
    return (40 * scale(f["eps_cagr5"], 10, 25) + 40 * scale(rel_s, -10, 20)
            + 20 * scale(near_s, 0.7, 0.95))


GURUS = {
    "Graham": "Benjamin Graham - margin of safety",
    "Buffett": "Warren Buffett - quality at a fair price",
    "Lynch": "Peter Lynch - growth at a reasonable price",
    "MagicFormula": "Joel Greenblatt - Magic Formula",
    "Piotroski": "Joseph Piotroski - F-Score",
    "CANSLIM": "William O'Neil - CAN SLIM (growth + momentum)",
    "Neff": "John Neff - low P/E plus yield",
    "CoffeeCan": "Saurabh Mukherjea - Coffee Can",
    "QGLP": "Raamdeo Agrawal - QGLP",
}

PROFILE_WEIGHTS = {
    "Conservative": {"Graham": 20, "Buffett": 20, "CoffeeCan": 20, "Neff": 15, "Piotroski": 10,
                     "QGLP": 10, "MagicFormula": 5, "Lynch": 0, "CANSLIM": 0},
    "Moderate": {"Buffett": 20, "QGLP": 20, "Lynch": 15, "MagicFormula": 15, "CoffeeCan": 10,
                 "Piotroski": 10, "Graham": 5, "Neff": 5, "CANSLIM": 0},
    "Aggressive": {"Lynch": 20, "CANSLIM": 20, "QGLP": 20, "MagicFormula": 15, "Buffett": 10,
                   "Piotroski": 10, "CoffeeCan": 5, "Graham": 0, "Neff": 0},
}


def score_all(f, prices, index_col):
    s = pd.DataFrame(index=f.index)
    s["Graham"] = graham(f)
    s["Buffett"] = buffett(f)
    s["Lynch"] = lynch(f)
    s["MagicFormula"] = magic_formula(f)
    s["Piotroski"] = piotroski(f)
    s["CANSLIM"] = canslim(f, prices, index_col)
    s["Neff"] = neff(f)
    s["CoffeeCan"] = coffee_can(f)
    s["QGLP"] = qglp(f)
    return s.clip(0, 100).round(1)


def composite(scores, risk_profile):
    w = PROFILE_WEIGHTS[risk_profile]
    total = sum(w.values())
    return sum(scores[k] * v for k, v in w.items()) / total


def run_screen(fund, prices, index_col, risk_profile, exclude_sectors=()):
    """Full pipeline: filter -> red flags -> guru scores -> composite. Returns (ranked, rejected)."""
    f, small = universe_filter(fund)
    f = f[~f["sector"].isin(exclude_sectors)]
    f = f[f["ticker"].isin(prices.columns)]
    flags = red_flags(f)
    flagged = f[flags.str.len() > 0].assign(reason=flags[flags.str.len() > 0].str.join("; "))
    clean = f[flags.str.len() == 0].copy()

    scores = score_all(clean, prices, index_col)
    out = pd.concat([clean, scores], axis=1)
    out["composite"] = composite(scores, risk_profile).round(1)
    out["models_passed"] = (scores >= 60).sum(axis=1)
    out = out.sort_values("composite", ascending=False).reset_index(drop=True)
    rejected = pd.concat([small[["ticker", "name", "reason"]], flagged[["ticker", "name", "reason"]]])
    return out, rejected.reset_index(drop=True)
