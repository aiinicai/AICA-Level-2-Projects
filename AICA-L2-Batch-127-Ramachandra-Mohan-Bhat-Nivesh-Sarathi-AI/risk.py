"""Step 7 - Risk metrics, return ranges (Monte Carlo) and historical backtest."""
import numpy as np
import pandas as pd

TRADING_DAYS = 252


def portfolio_returns(prices, weights: dict, years=None):
    p = prices if years is None else prices.iloc[-TRADING_DAYS * years:]
    rets = p[list(weights)].pct_change().dropna()
    w = np.array(list(weights.values()))
    return rets @ (w / w.sum())


def max_drawdown(daily_ret):
    curve = (1 + daily_ret).cumprod()
    return float((curve / curve.cummax() - 1).min())


def risk_metrics(prices, weights, index_col, amount, years=5, rf=0.065):
    port = portfolio_returns(prices, weights, years)
    idx = prices[index_col].iloc[-TRADING_DAYS * years:].pct_change().dropna()
    port, idx = port.align(idx, join="inner")
    ann_ret = (1 + port).prod() ** (TRADING_DAYS / len(port)) - 1
    ann_vol = port.std() * np.sqrt(TRADING_DAYS)
    beta = np.cov(port, idx)[0, 1] / idx.var()
    var95 = 1.645 * ann_vol - ann_ret            # one-year parametric 95% VaR (as a loss fraction)
    return {
        "Annual return (hist.)": ann_ret,
        "Annual volatility": ann_vol,
        "Beta vs index": beta,
        "Max drawdown": max_drawdown(port),
        "Sharpe ratio": (ann_ret - rf) / ann_vol if ann_vol else np.nan,
        "1-yr VaR 95% (Rs)": max(var95, 0) * amount,
    }


def monte_carlo(prices, weights, lump_sum, monthly, years, n_paths=5000, seed=7,
                cap_return=0.15):
    """Simulate yearly outcomes. Drift is capped so history doesn't promise too much."""
    port = portfolio_returns(prices, weights, None)
    mu = min(port.mean() * TRADING_DAYS, cap_return)
    sigma = port.std() * np.sqrt(TRADING_DAYS)
    rng = np.random.default_rng(seed)
    months = years * 12
    m_ret = rng.normal(mu / 12 - 0.5 * sigma ** 2 / 12, sigma / np.sqrt(12), (n_paths, months))
    value = np.full(n_paths, float(lump_sum))
    yearly = []
    for m in range(months):
        value = value * np.exp(m_ret[:, m]) + monthly
        if (m + 1) % 12 == 0:
            yearly.append(np.percentile(value, [10, 50, 90]))
    invested = [lump_sum + monthly * 12 * (y + 1) for y in range(years)]
    out = pd.DataFrame(yearly, columns=["Pessimistic (10th pct)", "Likely (median)",
                                        "Optimistic (90th pct)"])
    out.insert(0, "Amount invested", invested)
    out.index = [f"Year {y + 1}" for y in range(years)]
    return out.round(0), mu, sigma


def backtest(prices, weights, index_col, years=5):
    """Buy-and-hold of today's selection over past years vs index.
    Caveat: uses today's picks on past prices (look-ahead bias) - a walk-forward
    backtest with point-in-time fundamentals is the next build step."""
    p = prices.iloc[-TRADING_DAYS * years:]
    port = portfolio_returns(p, weights)
    idx = p[index_col].pct_change().dropna()
    curve = pd.DataFrame({"Portfolio": (1 + port).cumprod() * 100,
                          "Index": (1 + idx).cumprod() * 100}).dropna()
    yearly = curve.resample("YE").last().pct_change().dropna() * 100
    yearly.index = yearly.index.year
    stats = {}
    for col, r in (("Portfolio", port), ("Index", idx)):
        cagr = (1 + r).prod() ** (TRADING_DAYS / len(r)) - 1
        stats[col] = {"CAGR": cagr, "Volatility": r.std() * np.sqrt(TRADING_DAYS),
                      "Max drawdown": max_drawdown(r)}
    return curve, yearly.round(1), pd.DataFrame(stats).T
