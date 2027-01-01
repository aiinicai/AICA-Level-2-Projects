"""Builds the figures shown on screen from the stored history."""
from collections import namedtuple

import numpy as np
import pandas as pd

import indicators as ta


def filled(wide):
    """Carry prices over odd days without trades, so one gap does not blank a 200-day average."""
    close = wide["close"].ffill(limit=5)
    return close, wide["high"].fillna(close), wide["low"].fillna(close)


def _last(table):
    return table.iloc[-1]


def snapshot(wide, symbols) -> pd.DataFrame:
    """One row per company for the last session in `wide`."""
    symbols = [s for s in symbols if s in wide["close"].columns]
    w = {k: v[symbols] for k, v in wide.items()}
    close, high, low = filled(w)
    line, signal, _ = ta.macd(close)
    k, _ = ta.stochastic(high, low, close)
    lower, _, upper = ta.bollinger(close)
    tr = ta.atr(high, low, close)
    out = pd.DataFrame({f: _last(w[f]) for f in ("open", "high", "low", "close", "last", "prev",
                                                 "volume", "deliv", "deliv_pct")})
    for n in (10, 20, 50, 200):
        out[f"sma{n}"] = _last(ta.sma(close, n))
    out["macd"], out["macd_signal"] = _last(line), _last(signal)
    out["adx"] = _last(ta.adx(high, low, close)[0])
    out["rsi"], out["stoch"], out["roc"] = _last(ta.rsi(close)), _last(k), _last(ta.roc(close))
    out["bb_low"], out["bb_high"] = _last(lower), _last(upper)
    out["atr_pct"] = _last(tr) / out["close"] * 100
    out["vol_ratio"] = out["volume"] / _last(ta.sma(w["volume"], 20))
    out["deliv_avg"] = _last(ta.sma(w["deliv_pct"], 20))
    out = out.dropna(subset=["close"])

    levels = {}
    for s in out.index:
        h, l, c = high[s].dropna(), low[s].dropna(), close[s].dropna()
        sup, res = ta.support_resistance(h, l, c)
        _, side = ta.supertrend(h, l, c) if len(c) >= 11 else (None, pd.Series([np.nan]))
        year = len(c) >= 240
        levels[s] = {"support": sup[0] if sup else np.nan, "resistance": res[0] if res else np.nan,
                     "super": side.iloc[-1], "low_all": l.iloc[-250:].min(), "high_all": h.iloc[-250:].max(),
                     "hi52": h.iloc[-250:].max() if year else np.nan,
                     "lo52": l.iloc[-250:].min() if year else np.nan}
    return out.join(pd.DataFrame.from_dict(levels, orient="index",
                                           columns=["support", "resistance", "super", "low_all", "high_all", "hi52", "lo52"]))


def period_prices(wide, symbols, rows) -> pd.DataFrame:
    """Several sessions as one: first open, highest high, lowest low, totals, and the close before the period."""
    w = {k: v.loc[rows, [s for s in symbols if s in v.columns]] for k, v in wide.items()}
    first = lambda d: d.bfill().iloc[0]
    out = pd.DataFrame({"open": first(w["open"]), "high": w["high"].max(), "low": w["low"].min(), "prev": first(w["prev"]),
                        "volume": w["volume"].sum(min_count=1), "deliv": w["deliv"].sum(min_count=1)})
    out["deliv_pct"] = out["deliv"] / w["volume"].where(w["deliv"].notna()).sum(min_count=1) * 100
    out["sessions"] = w["close"].notna().sum()
    return out


def period_index(hist: pd.DataFrame, rows) -> pd.DataFrame:
    """The same for indices. Open, high and low stay blank where NSE publishes only the closing value."""
    d = hist[hist["date"].isin(rows)].drop_duplicates(["date", "name"]).sort_values("date")
    d = d.assign(before=d["close"] - d["change"])
    g = d.groupby("name")
    out = g.agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), before=("before", "first"),
                close=("close", "last"), sessions=("close", "count"))
    out["change"] = out["close"] - out["before"]
    out["pct"] = (out["close"] / out["before"] - 1) * 100
    return out.drop(columns=["before", "close"])


def breadth(wide, symbols) -> pd.DataFrame:
    symbols = [s for s in symbols if s in wide["close"].columns]
    close = wide["close"][symbols].ffill(limit=5)
    move = wide["close"][symbols] - wide["prev"][symbols]
    out = pd.DataFrame({"Advances": (move > 0).sum(axis=1), "Declines": (move < 0).sum(axis=1)})
    for n in (10, 20, 50, 200):
        avg = ta.sma(close, n)
        known = avg.notna().sum(axis=1)
        out[f"above{n}"] = ((close > avg).sum(axis=1) / known.where(known > 0)) * 100
    return out


def returns(series_or_table, sessions):
    x = series_or_table
    if len(x) <= sessions:
        return x.iloc[-1] * np.nan
    return (x.iloc[-1] / x.iloc[-1 - sessions] - 1) * 100


def relative_strength(wide, people: pd.DataFrame, index_close: pd.Series, nifty_close: pd.Series, sessions):
    """Return over the period, minus the index, the NIFTY 50 and the company's industry median."""
    symbols = [s for s in people["symbol"] if s in wide["close"].columns]
    ret = returns(wide["close"][symbols].ffill(limit=5), sessions)
    df = people.set_index("symbol").loc[symbols].assign(ret=ret)
    df["vs_index"] = df["ret"] - returns(index_close, sessions)
    df["vs_nifty"] = df["ret"] - returns(nifty_close, sessions)
    df["vs_industry"] = df["ret"] - df.groupby("industry")["ret"].transform("median")
    return df.dropna(subset=["ret"]).sort_values("vs_index", ascending=False)


def index_snapshot(hist: pd.DataFrame) -> pd.DataFrame:
    """One row per index for the last session, with RSI and the 200-day average where possible."""
    last = hist["date"].max()
    today = hist[hist["date"] == last].drop_duplicates("name").set_index("name")
    close = hist.drop_duplicates(["date", "name"]).pivot(index="date", columns="name", values="close")
    close = close[today.index]
    today["rsi"] = _last(ta.rsi(close))
    today["sma200"] = _last(ta.sma(close, 200))
    return today


# ---------- sector rotation ----------
def rotation(hist: pd.DataFrame, names, base="Nifty 50", span=50, step=10):
    """Relative strength and its momentum, both centred on 100.

    Strength: the sector/base price ratio against its own `span`-session average.
    Momentum: how far strength has moved over the last `step` sessions.
    """
    close = hist.drop_duplicates(["date", "name"]).pivot(index="date", columns="name", values="close")
    names = [n for n in names if n in close.columns and n != base]
    if base not in close.columns or len(close) < span + step:
        return pd.DataFrame(), pd.DataFrame()
    ratio = close[names].div(close[base], axis=0)
    strength = ratio / ta.sma(ratio, span) * 100
    return strength, 100 + strength - strength.shift(step)


def quadrant(x, y):
    if x >= 100:
        return "Leading" if y >= 100 else "Weakening"
    return "Improving" if y >= 100 else "Lagging"


# ---------- scorecard ----------
Check = namedtuple("Check", "group text reading met short value form")


def checks(r, chosen, index_name):
    """Factual conditions for one company.

    met is None when a figure is missing. short, value and form are the column heading, number and format for the list.
    """
    ok = lambda *xs: all(x is not None and np.isfinite(x) for x in xs)
    out = []

    def add(group, text, reading, known, met, short, value, form):
        out.append(Check(group, text, reading if known else "Not available", bool(met) if known else None,
                         short, value if known else np.nan, form))

    for label, col in (("10-day average", "sma10"), ("20-day average", "sma20"), ("50-day average", "sma50"), ("200-day average", "sma200")):
        if label in chosen:
            v = r[col]
            add("Trend", f"Price is above its {label}", f"{r['close']:,.2f} against {v:,.2f}",
                ok(v), r["close"] > v, f"Price against {label}", (r["close"] / v - 1) * 100, "{:+.2f}%")
    if "MACD" in chosen:
        add("Trend", "MACD is above its 9-day line", f"{r['macd']:.2f} against {r['macd_signal']:.2f}",
            ok(r["macd"], r["macd_signal"]), r["macd"] > r["macd_signal"], "MACD minus 9-day line", r["macd"] - r["macd_signal"], "{:+.2f}")
    if "ADX" in chosen:
        add("Trend", "ADX is 25 or more", f"{r['adx']:.1f}", ok(r["adx"]), r["adx"] >= 25, "ADX", r["adx"], "{:.1f}")
    add("Momentum", "RSI is 50 or more", f"{r['rsi']:.1f}", ok(r["rsi"]), r["rsi"] >= 50, "RSI", r["rsi"], "{:.1f}")
    add("Momentum", "Price is higher than 12 sessions ago", f"{r['roc']:+.2f}%", ok(r["roc"]), r["roc"] > 0,
        "12-session change", r["roc"], "{:+.2f}%")
    add("Momentum", f"{r['rs_label']} return is above {index_name}", f"{r['rs']:+.2f} points", ok(r["rs"]), r["rs"] > 0,
        f"{r['rs_label']} return minus index", r["rs"], "{:+.2f}")
    add("Participation", "Volume is above its 20-day average", f"{r['vol_ratio']:.2f}x", ok(r["vol_ratio"]),
        r["vol_ratio"] > 1, "Volume against average", r["vol_ratio"], "{:.2f}x")
    add("Participation", "Delivery % is above its 20-day average",
        f"{r['deliv_pct']:.2f}% against {r['deliv_avg']:.2f}%", ok(r["deliv_pct"], r["deliv_avg"]),
        r["deliv_pct"] > r["deliv_avg"], "Delivery % minus average", r["deliv_pct"] - r["deliv_avg"], "{:+.2f}")
    add("Fundamental", "P/E is below its industry median", f"{r['pe']:.2f} against {r['industry_pe']:.2f}",
        ok(r["pe"], r["industry_pe"]), r["pe"] < r["industry_pe"], "P/E against industry", (r["pe"] / r["industry_pe"] - 1) * 100, "{:+.1f}%")
    add("Fundamental", "P/E is below its own 1-year median", f"{r['pe']:.2f} against {r['pe_median']:.2f}",
        ok(r["pe"], r["pe_median"]), r["pe"] < r["pe_median"], "P/E against own year", (r["pe"] / r["pe_median"] - 1) * 100, "{:+.1f}%")
    add("Fundamental", "Implied EPS is higher than a year ago", f"{r['eps_change']:+.2f}%", ok(r["eps_change"]),
        r["eps_change"] > 0, "Implied EPS, 1-year change", r["eps_change"], "{:+.1f}%")
    add("Fundamental", "Dividend went ex in the last 12 months", f"₹{r['dividend']:.2f} a share",
        ok(r["dividend"]), r["dividend"] > 0, "Dividend, 12 months", r["dividend"], "₹{:.2f}")
    return out


# ---------- backtest ----------
RULES = ["Price above its moving average", "MACD above its 9-day line", "Supertrend rising",
         "RSI recovering from 30 to 50"]


def rule_state(d, rule, n=50):
    """1 while the condition holds at the close, 0 when it does not, blank before there is enough history."""
    c = d["close"]
    h, l = d["high"].fillna(c), d["low"].fillna(c)
    if rule == RULES[0]:
        avg = ta.sma(c, n)
        return (c > avg).astype(float).where(avg.notna())
    if rule == RULES[1]:
        line, signal, _ = ta.macd(c)
        return (line > signal).astype(float).where(signal.notna())
    if rule == RULES[2]:
        side = ta.supertrend(h, l, c)[1]
        return (side > 0).astype(float).where(side.notna())
    r = ta.rsi(c)
    state = pd.Series(np.nan, c.index).mask(r <= 30, 1.0).mask(r >= 50, 0.0)
    return state.ffill().fillna(0.0).where(r.notna())


BACKTEST_DAYS = 40  # fewest days a rule must be followed before a result is shown


def backtest(d, rule, n=50, cost_pct=0.2):
    """Invested from the open after the condition is met until the open after it ends; otherwise in cash.

    Costs are charged on each entry and exit. Returns (daily values starting at 100, summary).
    """
    d = d.dropna(subset=["open", "close"])
    state = rule_state(d, rule, n)
    held = state.shift(1).dropna()  # yesterday's close decides today's opening trade
    if len(held) < BACKTEST_DAYS:
        return None, None
    opens = d["open"].loc[held.index]
    move = (opens.shift(-1) / opens - 1).iloc[:-1]
    held = held.iloc[:-1]
    trade = held.diff().abs().fillna(held.iloc[0])
    fee = cost_pct / 100
    rule_growth = (1 - trade * fee) * (1 + held * move)
    hold_growth = 1 + move
    hold_growth.iloc[0] *= 1 - fee
    curve = pd.DataFrame({"Rule": rule_growth.cumprod() * 100, "Held throughout": hold_growth.cumprod() * 100})
    curve.index = opens.index[1:]
    summary = {}
    for col in curve:
        v = pd.concat([pd.Series([100.0]), curve[col]])
        summary[col] = {"ret": v.iloc[-1] - 100, "fall": (v / v.cummax() - 1).min() * 100}
    summary["invested"] = held.mean() * 100
    summary["entries"] = int((held.diff() > 0).sum() + held.iloc[0])
    return curve, summary
