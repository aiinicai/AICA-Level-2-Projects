"""
Generate a SYNTHETIC demo dataset for Nivesh Sarathi AI.

All companies and numbers produced here are fictitious. They exist only so the
app can run offline (no internet, no data subscription) during development
and as a fallback for the live demo. Replace with real data via
nivesh/data.py (yfinance prices + Screener.in fundamentals export) for the
final submission.

Run:  python make_sample_data.py
Out:  fundamentals_sample.csv, prices_sample.csv
"""
import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)

SECTORS = ["Banking", "IT Services", "FMCG", "Pharma", "Auto", "Capital Goods",
           "Chemicals", "Energy", "Metals", "Consumer Durables", "Telecom", "Realty"]

PREFIXES = ["Aarav", "Bharat", "Chandra", "Deccan", "Eklavya", "Ganga", "Himalaya",
            "Indus", "Jyoti", "Kaveri", "Lakshya", "Meru", "Narmada", "Orbit",
            "Prithvi", "Rudra", "Sagar", "Tapti", "Udaan", "Vayu", "Yamuna",
            "Zenith", "Arjun", "Saraswati", "Kesar", "Nilgiri", "Konark", "Sahyadri",
            "Vindhya", "Godavari", "Ajanta", "Ellora", "Thar", "Malabar", "Coromandel",
            "Aravalli", "Brahma", "Chola", "Dhruv", "Garuda"]


def make_fundamentals(n=40):
    rows = []
    for i in range(n):
        sector = SECTORS[i % len(SECTORS)]
        quality = RNG.beta(2, 2)                 # hidden "true quality" 0-1
        mcap = float(np.round(np.exp(RNG.uniform(np.log(300), np.log(900000))), 0))
        price = float(np.round(np.exp(RNG.uniform(np.log(40), np.log(6000))), 1))
        roe_avg = 6 + 22 * quality + RNG.normal(0, 3)
        roce_avg = roe_avg + RNG.normal(2, 3)
        eps_cagr5 = -2 + 26 * quality + RNG.normal(0, 5)
        rev_cagr10 = 3 + 14 * quality + RNG.normal(0, 3)
        pe_5y = float(np.clip(10 + 40 * quality + RNG.normal(0, 6), 6, 90))
        pe = float(np.clip(pe_5y * RNG.uniform(0.7, 1.4), 4, 120))
        eps = price / pe
        pb = float(np.clip(pe * roe_avg / 100 * RNG.uniform(0.8, 1.2), 0.4, 25))
        div_yield = float(np.clip(RNG.normal(1.2, 0.9), 0, 6))
        de = float(np.clip(RNG.gamma(1.5, 0.45) * (1.4 - quality), 0, 4))
        if sector == "Banking":
            de = float(np.clip(RNG.normal(0.3, 0.1), 0, 1))   # leverage not comparable; treated separately
        rows.append({
            "ticker": f"SAMPLE{i+1:02d}",
            "name": f"{PREFIXES[i]} {sector.split()[0]} Ltd (synthetic)",
            "sector": sector,
            "mcap_cr": mcap,
            "price": price,
            "eps": round(eps, 2),
            "bvps": round(price / pb, 2),
            "dividend_yield": round(div_yield, 2),
            "pe": round(pe, 1),
            "pe_5y_avg": round(pe_5y, 1),
            "pb": round(pb, 2),
            "roe_avg10": round(roe_avg, 1),
            "roe_min10": round(roe_avg - abs(RNG.normal(5, 3)), 1),
            "roce_avg10": round(roce_avg, 1),
            "roce_min10": round(roce_avg - abs(RNG.normal(5, 3)), 1),
            "rev_cagr10": round(rev_cagr10, 1),
            "rev_growth_min10": round(rev_cagr10 - abs(RNG.normal(8, 4)), 1),
            "eps_cagr5": round(eps_cagr5, 1),
            "opm": round(float(np.clip(8 + 20 * quality + RNG.normal(0, 4), 2, 45)), 1),
            "opm_change3": round(RNG.normal(0, 2.5), 1),
            "debt_equity": round(de, 2),
            "interest_cover": round(float(np.clip(RNG.gamma(2, 4) * (0.5 + quality), 0.5, 80)), 1),
            "current_ratio": round(float(np.clip(RNG.normal(1.6, 0.6) + 0.5 * quality, 0.5, 5)), 2),
            "cfo_pat": round(float(np.clip(RNG.normal(0.6 + 0.5 * quality, 0.25), -0.5, 2)), 2),
            "fcf_positive_years10": int(np.clip(round(4 + 6 * quality + RNG.normal(0, 1.5)), 0, 10)),
            "profit_years10": int(np.clip(round(7 + 3 * quality + RNG.normal(0, 1)), 3, 10)),
            "dividend_years10": int(np.clip(round(3 + 7 * quality + RNG.normal(0, 2)), 0, 10)),
            "ev_ebit": round(float(np.clip(pe * RNG.uniform(0.6, 0.95) + de * 2, 3, 90)), 1),
            "roc_greenblatt": round(float(np.clip(roce_avg * RNG.uniform(1.0, 2.2), 1, 150)), 1),
            "promoter_holding": round(float(np.clip(RNG.normal(52, 15), 0, 75)), 1),
            "promoter_holding_change1y": round(RNG.normal(0, 1.5), 1),
            "promoter_pledge": round(float(np.clip(RNG.exponential(4) * (1.3 - quality), 0, 80)), 1),
            "auditor_flag": int(RNG.random() < 0.06 * (1.5 - quality)),
            "altman_z": round(float(np.clip(1.2 + 4 * quality + RNG.normal(0, 0.9), -1, 12)), 2),
            "beneish_m": round(float(-3.2 + 1.6 * (1 - quality) + RNG.normal(0, 0.45)), 2),
            "piotroski": int(np.clip(round(3 + 5 * quality + RNG.normal(0, 1.2)), 0, 9)),
            "avg_daily_value_cr": round(float(mcap / 2500 * RNG.uniform(0.3, 2.0)), 2),
        })
    return pd.DataFrame(rows)


def make_prices(fund, years=10):
    days = 252 * years
    dates = pd.bdate_range(end="2026-10-30", periods=days)
    market = RNG.normal(0.11 / 252, 0.16 / np.sqrt(252), days)
    prices = {"NIFTY_SAMPLE": 10000 * np.exp(np.cumsum(market))}
    for _, r in fund.iterrows():
        beta = RNG.uniform(0.6, 1.4)
        idio_vol = RNG.uniform(0.15, 0.35)
        drift = RNG.normal(0.03, 0.06) / 252
        ret = beta * market + drift + RNG.normal(0, idio_vol / np.sqrt(252), days)
        path = np.exp(np.cumsum(ret))
        prices[r["ticker"]] = r["price"] * path / path[-1]   # end at today's price
    df = pd.DataFrame(prices, index=dates)
    df.index.name = "date"
    return df.round(2)


if __name__ == "__main__":
    f = make_fundamentals()
    p = make_prices(f)
    f.to_csv("fundamentals_sample.csv", index=False)
    p.to_csv("prices_sample.csv")
    print(f"Wrote {len(f)} synthetic companies and {len(p)} days of prices.")
