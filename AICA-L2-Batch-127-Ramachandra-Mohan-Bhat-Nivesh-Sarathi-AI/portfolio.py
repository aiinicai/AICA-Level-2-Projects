"""Steps 5-6 - Portfolio construction, rupee amounts and the deployment (timing) plan."""
import math
import numpy as np
import pandas as pd


def mcap_bucket(mcap_cr):
    if mcap_cr >= 20000:
        return "Large"
    if mcap_cr >= 5000:
        return "Mid"
    return "Small"


def _cap_weights(w, groups, stock_cap, group_cap, iters=200):
    """Proportional weights with a per-stock cap and a per-sector cap (iterative)."""
    w = w / w.sum()
    for _ in range(iters):
        changed = False
        over = w > stock_cap + 1e-9
        if over.any():
            excess = (w[over] - stock_cap).sum()
            w[over] = stock_cap
            free = ~over & (w < stock_cap)
            if free.any():
                w[free] += excess * w[free] / w[free].sum()
            changed = True
        sec = w.groupby(groups).sum()
        for g in sec[sec > group_cap + 1e-9].index:
            m = groups == g
            excess = w[m].sum() - group_cap
            w[m] *= group_cap / w[m].sum()
            free = ~groups.isin(sec[sec >= group_cap - 1e-9].index)
            if free.any():
                w[free] += excess * w[free] / w[free].sum()
            changed = True
        if not changed:
            break
    return w / w.sum()


def build_portfolio(ranked, profile, invest_amount, stock_cap=0.10, sector_cap=0.25):
    """Pick the top names for the profile, weight by score, cap, and convert to rupees and shares."""
    df = ranked.copy()
    df["cap_bucket"] = df["mcap_cr"].apply(mcap_bucket)
    if profile.risk_profile == "Conservative":
        df = df[df["cap_bucket"] != "Small"]
    n = min(profile.n_stocks, len(df))
    # Sector diversity: take best names but at most 3 per sector
    picks = df.groupby("sector", group_keys=False).head(3).head(n).copy()

    stock_cap = max(stock_cap, 1.5 / len(picks))
    n_sectors = picks["sector"].nunique()
    sector_cap = max(sector_cap, 1.2 / n_sectors)
    raw = picks["composite"].clip(lower=1) ** 2
    picks["weight"] = _cap_weights(raw.astype(float), picks["sector"], stock_cap, sector_cap).values

    equity_money = invest_amount * (1 - profile.core_index_share)
    picks["amount"] = (picks["weight"] * equity_money).round(0)
    picks["shares"] = (picks["amount"] / picks["price"]).apply(math.floor)
    picks["invested"] = (picks["shares"] * picks["price"]).round(0)
    core = invest_amount * profile.core_index_share
    return picks.reset_index(drop=True), core


def fair_value(row):
    """Simple fair value: EPS x the lower of current and 5-year average P/E, nudged by growth."""
    pe_fair = min(row["pe_5y_avg"], 12 + 1.2 * max(row["eps_cagr5"], 0))
    return row["eps"] * pe_fair


def deployment_plan(picks, lump_sum, monthly, market_pe, market_pe_avg, start="2026-12-01"):
    ratio = market_pe / market_pe_avg if market_pe_avg else 1.0
    if ratio > 1.15:
        tranches, view = 6, "Market looks expensive vs. its long-term average: stagger over 6 months."
    elif ratio > 1.0:
        tranches, view = 3, "Market slightly above average: stagger over 3 months."
    else:
        tranches, view = 2, "Market at or below average: deploy over 2 months."
    dates = pd.date_range(start, periods=max(tranches, 1), freq="MS")
    schedule = pd.DataFrame({
        "month": dates.strftime("%b %Y"),
        "lump_sum_tranche": round(lump_sum / tranches, 0),
        "monthly_sip": monthly,
    })
    schedule["total_to_invest"] = schedule["lump_sum_tranche"] + schedule["monthly_sip"]

    entry = picks[["ticker", "name", "price", "weight"]].copy()
    entry["fair_value"] = picks.apply(fair_value, axis=1).round(1)
    entry["buy_below"] = (entry["fair_value"] * 1.05).round(1)
    entry["action"] = np.where(entry["price"] <= entry["buy_below"], "Buy in tranches",
                               "Wait / buy small - above fair-value zone")
    entry["monthly_sip_amount"] = (entry["weight"] * monthly).round(0)
    return view, ratio, schedule, entry
