"""Fundamental figures that can be worked out from NSE's free public files."""
from datetime import date, timedelta

import numpy as np
import pandas as pd

import nse_data as nse


def index_valuation(hist: pd.DataFrame, name: str) -> pd.DataFrame:
    d = hist[hist["name"] == name].drop_duplicates("date").set_index("date").sort_index()
    out = d[["pe", "pb", "dy"]].where(d[["pe", "pb", "dy"]] > 0)
    out["roe"] = out["pb"] / out["pe"] * 100  # price/book divided by price/earnings
    return out


def share_below(series: pd.Series) -> float:
    """% of past readings that were lower than the latest one."""
    s = series.dropna()
    return np.nan if len(s) < 20 else (s.iloc[:-1] < s.iloc[-1]).mean() * 100


def pe_history(end: date) -> pd.DataFrame:
    """Weekly P/E: dates by symbols. Loss-making companies are blank."""
    long = nse.read_all(nse.PE, end)
    if long.empty:
        return pd.DataFrame()
    return long[long["pe"] > 0].pivot(index="day", columns="symbol", values="pe")


def dividends(end: date) -> pd.Series | None:
    """Rupees per share with an ex-date in the last 12 months, or None if the notices do not cover a year."""
    files = [d for d in nse.stored_days(nse.ACT) if d <= end]
    start = end - timedelta(days=365)
    if not files or files[0] > start + timedelta(days=7) or (end - files[-1]).days > 10:
        return None
    if any((b - a).days > 14 for a, b in zip(files, files[1:]) if b > start):
        return None
    acts = nse.all_actions()
    acts = acts[acts["ex"] <= pd.Timestamp(end)]
    paid = acts[(acts["dividend"] > 0) & (acts["ex"] > pd.Timestamp(start))].copy()
    changes = acts[acts["factor"] < 1].drop_duplicates(["symbol", "ex", "factor"])
    paid["adjust"] = [changes.loc[(changes["symbol"] == r.symbol) & (changes["ex"] > r.ex), "factor"].prod()
                      for r in paid.itertuples()]
    return (paid["dividend"] * paid["adjust"]).groupby(paid["symbol"]).sum()


def company_table(wide, people: pd.DataFrame, end: date) -> pd.DataFrame:
    df = people.set_index("symbol")
    df = df[df.index.isin(wide["close"].columns)].copy()
    close = wide["close"][df.index].ffill(limit=5)
    df["close"] = close.iloc[-1]
    pe = pe_history(end)
    recent = len(pe) and (pd.Timestamp(end) - pe.index[-1]).days <= 10
    blank = pd.Series(np.nan, index=df.index)
    df["pe"] = pe.iloc[-1].reindex(df.index) if recent else blank
    df["industry_pe"] = df.groupby("industry")["pe"].transform("median")
    df["pe_gap"] = (df["pe"] / df["industry_pe"] - 1) * 100
    # Earnings per share implied by price and P/E, on today's share count.
    df["eps"], df["eps_change"], df["pe_median"] = blank, blank, blank
    if recent:
        priced = close.reindex(pe.index)
        eps = priced / pe.reindex(columns=df.index)
        df["eps"] = eps.iloc[-1]
        old = eps[eps.index <= pe.index[-1] - pd.Timedelta(days=358)]
        if len(old):
            df["eps_change"] = (eps.iloc[-1] / old.iloc[-1] - 1) * 100
        year = pe.reindex(columns=df.index)[pe.index > pe.index[-1] - pd.Timedelta(days=365)]
        df["pe_median"] = year.median().where(year.notna().sum() >= 26)
    cap = nse.read_all(nse.CAP, end)
    fresh = not cap.empty and (pd.Timestamp(end) - cap["day"].max()).days <= 10
    df["market_cap"] = (cap[cap["day"] == cap["day"].max()].set_index("symbol")["market_cap"]
                        .reindex(df.index) / 1e7 if fresh else blank)  # rupees crore
    paid = dividends(end)
    df["dividend"] = blank if paid is None else paid.reindex(df.index).fillna(0)
    df["yield"] = df["dividend"] / df["close"] * 100
    return df


def events(symbol: str, end: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(corporate actions, board meetings) for one company, latest first."""
    acts = nse.all_actions()
    acts = acts[(acts["symbol"] == symbol) & (acts["ex"] <= pd.Timestamp(end) + pd.Timedelta(days=45))]
    meet = nse.read_all(nse.MEET, end)
    if not meet.empty:
        meet = meet[meet["symbol"] == symbol].drop_duplicates(["date", "topic"]).sort_values("date", ascending=False)
    return acts.drop_duplicates(["ex", "purpose"]).sort_values("ex", ascending=False), meet
