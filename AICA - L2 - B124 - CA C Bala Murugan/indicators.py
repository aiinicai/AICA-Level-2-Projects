"""Technical indicators. Most accept one series or a whole table of companies."""
import numpy as np
import pandas as pd

RSI_HIGH, RSI_LOW = 70, 30
STOCH_HIGH, STOCH_LOW = 80, 20


def sma(x, n):
    return x.rolling(n, min_periods=n).mean()


def ema(x, n):
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


def wilder(x, n):
    """Wilder's average: starts from the simple average of the first n values."""
    seen = x.notna().cumsum()
    seeded = x.where(seen > n).mask(seen == n, x.rolling(n, min_periods=n).mean())
    return seeded.ewm(alpha=1 / n, adjust=False).mean()


# ---------- trend ----------
def macd(close):
    line = ema(close, 12) - ema(close, 26)
    signal = line.ewm(span=9, adjust=False, min_periods=9).mean()
    return line, signal, line - signal


def true_range(high, low, close):
    prev = close.shift()
    return np.fmax(high - low, np.fmax((high - prev).abs(), (low - prev).abs()))


def atr(high, low, close, n=14):
    return wilder(true_range(high, low, close), n)


def adx(high, low, close, n=14):
    up, down = high.diff(), -low.diff()
    plus = up.where((up > down) & (up > 0), 0.0)
    minus = down.where((down > up) & (down > 0), 0.0)
    tr = atr(high, low, close, n)
    pdi, mdi = 100 * wilder(plus, n) / tr, 100 * wilder(minus, n) / tr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi)
    return wilder(dx, n), pdi, mdi


def supertrend(high, low, close, n=10, k=3.0):
    """Returns (line, direction) for one company; direction is +1 up, -1 down."""
    a, mid = atr(high, low, close, n), (high + low) / 2
    ub, lb = (mid + k * a).to_numpy(copy=True), (mid - k * a).to_numpy(copy=True)
    c = close.to_numpy()
    line, side = np.full(len(c), np.nan), np.full(len(c), np.nan)
    start = next((i for i in range(len(c)) if np.isfinite(ub[i])), len(c))
    for i in range(start, len(c)):
        if i == start:
            side[i] = 1 if c[i] >= mid.iloc[i] else -1
        else:
            if not (ub[i] < ub[i - 1] or c[i - 1] > ub[i - 1]):
                ub[i] = ub[i - 1]
            if not (lb[i] > lb[i - 1] or c[i - 1] < lb[i - 1]):
                lb[i] = lb[i - 1]
            side[i] = (1 if c[i] > ub[i] else -1) if side[i - 1] < 0 else (-1 if c[i] < lb[i] else 1)
        line[i] = lb[i] if side[i] > 0 else ub[i]
    return pd.Series(line, close.index), pd.Series(side, close.index)


# ---------- momentum ----------
def rsi(close, n=14):
    d = close.diff()
    gain, loss = wilder(d.clip(lower=0), n), wilder(-d.clip(upper=0), n)
    return 100 * gain / (gain + loss)


def stochastic(high, low, close, n=14, smooth=3):
    lo, hi = low.rolling(n, min_periods=n).min(), high.rolling(n, min_periods=n).max()
    k = sma(100 * (close - lo) / (hi - lo).replace(0, np.nan), smooth)
    return k, sma(k, smooth)


def roc(close, n=12):
    return (close / close.shift(n) - 1) * 100


def zone(value, high=RSI_HIGH, low=RSI_LOW):
    if value is None or not np.isfinite(value):
        return "n/a"
    return "Overbought" if value >= high else "Oversold" if value <= low else "Neutral"


# ---------- volatility and volume ----------
def bollinger(close, n=20, k=2):
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    return mid - k * sd, mid, mid + k * sd


def obv(close, volume):
    return (np.sign(close.diff()).fillna(0) * volume.fillna(0)).cumsum()


# ---------- price levels ----------
def pivots(high, low, close):
    """Classic pivot levels for the next session, from this session's prices."""
    p = (high + low + close) / 3
    return {"S2": p - (high - low), "S1": 2 * p - high, "Pivot": p,
            "R1": 2 * p - low, "R2": p + (high - low)}


def support_resistance(high, low, close, window=None, lookback=250, tolerance=0.015, count=2):
    """Nearest swing levels: (supports below the close, resistances above it).

    A swing low is the lowest low of the sessions either side of it; swing highs likewise. That is
    5 sessions each side, or 3 when less than 60 sessions are stored. Swings within 1.5% of each
    other are merged into one level.
    """
    if len(close) < 15:
        return [], []
    window = window or (5 if len(close) >= 60 else 3)
    h, l = high.to_numpy()[-lookback:], low.to_numpy()[-lookback:]
    last = close.iloc[-1]
    points = []
    for i in range(window, len(h) - window):
        if l[i] == l[i - window:i + window + 1].min():
            points.append(l[i])
        if h[i] == h[i - window:i + window + 1].max():
            points.append(h[i])
    clusters = []
    for p in sorted(points):
        if clusters and p / clusters[-1][0] - 1 <= tolerance:
            clusters[-1].append(p)
        else:
            clusters.append([p])
    levels = [float(np.mean(c)) for c in clusters]
    return [x for x in levels if x < last][::-1][:count], [x for x in levels if x > last][:count]


def period_range(high, low, lookback=250):
    """Lowest and highest price of the stored sessions: (low, its date, high, its date, sessions)."""
    h, l = high.iloc[-lookback:].dropna(), low.iloc[-lookback:].dropna()
    return l.min(), l.idxmin(), h.max(), h.idxmax(), len(l)
