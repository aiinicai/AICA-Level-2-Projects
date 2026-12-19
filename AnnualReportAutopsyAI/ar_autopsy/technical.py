"""Candles, indicators and pattern detection. Textbook rules on past prices; nothing here predicts.

A candle is [time, open, high, low, close, volume]; time is "YYYY-MM-DD" or "YYYY-MM-DD HH:MM".
"""
from datetime import date, datetime, timedelta, timezone
from statistics import mean, pstdev

BULL, BEAR, NEUTRAL = "bullish", "bearish", "neutral"


# ----- candles -----
def adjust(candles: list, events: list) -> list:
    """Restate candles before a bonus or split (events from prices.adjustment_events)."""
    out = []
    for t, o, h, l, c, v in candles:
        f = 1.0
        for ex, factor, _ in events:
            if t[:10] < ex:
                f *= factor
        out.append([t, o * f, h * f, l * f, c * f, v / f])
    return out


def _merge(groups: dict) -> list:
    return [[key, g[0][1], max(x[2] for x in g), min(x[3] for x in g), g[-1][4], sum(x[5] for x in g)]
            for key, g in sorted(groups.items())]


def weekly(candles: list) -> list:
    groups = {}
    for c in candles:
        d = date.fromisoformat(c[0])
        groups.setdefault((d - timedelta(days=d.weekday())).isoformat(), []).append(c)
    return _merge(groups)


def intraday_candles(points: list, minutes: int) -> list:
    """NSE intraday points [ms, price, session] -> candles. NSE's milliseconds are already IST.

    There is about one price a minute and no volume, so highs and lows are approximate.
    """
    groups = {}
    for point in points:
        ms, price = point[0], float(point[1])
        if len(point) > 2 and point[2] == "PO":  # pre-open auction
            continue
        t = datetime.fromtimestamp(ms / 1000, timezone.utc)
        t = t.replace(minute=t.minute - t.minute % minutes, second=0, microsecond=0)
        groups.setdefault(f"{t:%Y-%m-%d %H:%M}", []).append([None, price, price, price, price, 0])
    return _merge(groups)


# ----- indicators (lists aligned with the input, None until there is enough data) -----
def sma(values: list, n: int) -> list:
    return [None if i + 1 < n else sum(values[i + 1 - n:i + 1]) / n for i in range(len(values))]


def ema(values: list, n: int) -> list:
    out, prev, k = [None] * len(values), None, 2 / (n + 1)
    for i, v in enumerate(values):
        if i + 1 < n:
            continue
        prev = mean(values[:n]) if prev is None else prev + k * (v - prev)
        out[i] = prev
    return out


def rsi(values: list, n: int = 14) -> list:
    """Wilder's relative strength index."""
    out = [None] * len(values)
    if len(values) <= n:
        return out
    changes = [b - a for a, b in zip(values, values[1:])]
    up = mean(max(c, 0) for c in changes[:n])
    down = mean(max(-c, 0) for c in changes[:n])
    for i in range(n, len(values)):
        if i > n:
            up = (up * (n - 1) + max(changes[i - 1], 0)) / n
            down = (down * (n - 1) + max(-changes[i - 1], 0)) / n
        out[i] = 50.0 if up == down == 0 else 100.0 if down == 0 else 100 - 100 / (1 + up / down)
    return out


def macd(values: list, fast: int = 12, slow: int = 26, signal: int = 9):
    a, b = ema(values, fast), ema(values, slow)
    line = [None if x is None or y is None else x - y for x, y in zip(a, b)]
    start = next((i for i, v in enumerate(line) if v is not None), len(line))
    sig = [None] * start + ema(line[start:], signal)
    hist = [None if x is None or y is None else x - y for x, y in zip(line, sig)]
    return line, sig, hist


def bollinger(values: list, n: int = 20, k: float = 2.0):
    mid = sma(values, n)
    band = [None if m is None else k * pstdev(values[i + 1 - n:i + 1]) for i, m in enumerate(mid)]
    return ([None if m is None else m + b for m, b in zip(mid, band)], mid,
            [None if m is None else m - b for m, b in zip(mid, band)])


def atr(candles: list, n: int = 14) -> float:
    ranges = [max(c[2] - c[3], abs(c[2] - p[4]), abs(c[3] - p[4])) for p, c in zip(candles, candles[1:])]
    return mean(ranges[-n:]) if ranges else 0.0


def indicators(candles: list) -> dict:
    close = [c[4] for c in candles]
    upper, mid, lower = bollinger(close)
    line, sig, hist = macd(close)
    return {"sma20": sma(close, 20), "sma50": sma(close, 50), "sma200": sma(close, 200),
            "ema20": ema(close, 20), "bb_upper": upper, "bb_lower": lower, "rsi": rsi(close),
            "macd": line, "macd_signal": sig, "macd_hist": hist}


# ----- swing points, levels, trendlines -----
def pivots(candles: list, span: int = 4) -> list:
    """[(index, price, "H"|"L")] swing points, alternating high and low.

    A swing needs `span` candles on each side, so the newest ones are never confirmed yet.
    """
    found = []
    for i in range(span, len(candles) - span):
        near = candles[i - span:i + span + 1]
        if candles[i][2] == max(c[2] for c in near):
            found.append((i, candles[i][2], "H"))
        if candles[i][3] == min(c[3] for c in near):
            found.append((i, candles[i][3], "L"))
    out = []
    for p in found:
        if out and out[-1][2] == p[2]:
            if (p[1] > out[-1][1]) == (p[2] == "H"):
                out[-1] = p
        else:
            out.append(p)
    return out


def levels(candles: list, swings: list, limit: int = 3) -> dict:
    """Support and resistance: clusters of swing prices touched at least twice."""
    if not candles:
        return {"support": [], "resistance": []}
    tolerance = max(atr(candles) * 0.6, candles[-1][4] * 0.004)
    clusters = []
    for _, price, _ in sorted(swings, key=lambda p: p[1]):
        if clusters and price - mean(clusters[-1]) <= tolerance:
            clusters[-1].append(price)
        else:
            clusters.append([price])
    last = candles[-1][4]
    found = [(mean(c), len(c)) for c in clusters if len(c) >= 2]
    return {"support": sorted((x for x in found if x[0] < last), key=lambda x: last - x[0])[:limit],
            "resistance": sorted((x for x in found if x[0] >= last), key=lambda x: x[0] - last)[:limit]}


def trendlines(candles: list, swings: list) -> list:
    """Lines through the last two swing highs and the last two swing lows, extended to now."""
    out = []
    for kind, name in (("H", "Swing-high trendline"), ("L", "Swing-low trendline")):
        pts = [p for p in swings if p[2] == kind][-2:]
        if len(pts) == 2 and pts[1][0] > pts[0][0]:
            (i, a, _), (j, b, _) = pts
            slope = (b - a) / (j - i)
            out.append({"name": name, "kind": kind, "from": (i, a), "to": (len(candles) - 1, b + slope * (len(candles) - 1 - j)),
                        "slope": slope})
    return out


# ----- candlestick patterns -----
def candle_patterns(candles: list, lookback: int = 60) -> list:
    """Each match: {"i", "name", "bias", "kind": "candle", "note"}."""
    out = []
    size = atr(candles) or 1e-9
    for i in range(max(5, len(candles) - lookback), len(candles)):
        _, o, h, l, c, _ = candles[i]
        rng = h - l
        if rng <= 0:
            continue
        body, upper, lower = abs(c - o), h - max(o, c), min(o, c) - l
        _, po, ph, pl, pc, _ = candles[i - 1]
        _, qo, _, _, qc, _ = candles[i - 2]
        trend = candles[i - 1][4] - candles[i - 5][4]
        downtrend, uptrend = trend < -size, trend > size
        found = []
        long_body = lambda a, b: abs(a - b) > size * 0.6
        if body <= rng * 0.1:
            found.append(("Doji", NEUTRAL, "Open and close almost equal: indecision."))
        elif body >= rng * 0.9 and body > size:
            found.append(("Bullish marubozu", BULL, "Buyers in control from open to close.") if c > o
                         else ("Bearish marubozu", BEAR, "Sellers in control from open to close."))
        if body > rng * 0.1 and lower >= 2 * body and upper <= body * 0.5:
            if downtrend:
                found.append(("Hammer", BULL, "Long lower shadow after a fall."))
            elif uptrend:
                found.append(("Hanging man", BEAR, "Long lower shadow after a rise."))
        if body > rng * 0.1 and upper >= 2 * body and lower <= body * 0.5:
            if uptrend:
                found.append(("Shooting star", BEAR, "Long upper shadow after a rise."))
            elif downtrend:
                found.append(("Inverted hammer", BULL, "Long upper shadow after a fall."))
        if pc < po and c > o and c >= po and o <= pc and body > abs(pc - po) and downtrend:
            found.append(("Bullish engulfing", BULL, "Up candle swallows the previous down body."))
        if pc > po and c < o and o >= pc and c <= po and body > abs(pc - po) and uptrend:
            found.append(("Bearish engulfing", BEAR, "Down candle swallows the previous up body."))
        if long_body(po, pc) and body < abs(pc - po) * 0.5 and max(o, c) < max(po, pc) and min(o, c) > min(po, pc):
            if pc < po and c > o and downtrend:
                found.append(("Bullish harami", BULL, "Small up body inside a large down body."))
            elif pc > po and c < o and uptrend:
                found.append(("Bearish harami", BEAR, "Small down body inside a large up body."))
        if pc < po and long_body(po, pc) and c > o and o < pc and (po + pc) / 2 < c < po and downtrend:
            found.append(("Piercing line", BULL, "Recovers more than half of the previous fall."))
        if pc > po and long_body(po, pc) and c < o and o > pc and po < c < (po + pc) / 2 and uptrend:
            found.append(("Dark cloud cover", BEAR, "Gives back more than half of the previous rise."))
        if long_body(qo, qc) and abs(pc - po) < abs(qc - qo) * 0.4:
            if qc < qo and c > o and c > (qo + qc) / 2 and max(po, pc) <= qc + size * 0.3:
                found.append(("Morning star", BULL, "Fall, pause, then a strong recovery."))
            if qc > qo and c < o and c < (qo + qc) / 2 and min(po, pc) >= qc - size * 0.3:
                found.append(("Evening star", BEAR, "Rise, pause, then a strong fall."))
        three = [(qo, qc), (po, pc), (o, c)]
        if all(long_body(a, b) for a, b in three):
            if all(b > a for a, b in three) and qc < pc < c:
                found.append(("Three white soldiers", BULL, "Three strong up candles in a row."))
            if all(b < a for a, b in three) and qc > pc > c:
                found.append(("Three black crows", BEAR, "Three strong down candles in a row."))
        out += [{"i": i, "name": n, "bias": b, "kind": "candle", "note": note} for n, b, note in found]
    return out


# ----- chart patterns -----
def chart_patterns(candles: list, swings: list) -> list:
    """Double top/bottom, head and shoulders, triangles, wedges and channels from swing points."""
    out = []
    if not candles or len(swings) < 3:
        return out
    n, last = len(candles), candles[-1][4]
    tol = max(atr(candles) * 1.2, last * 0.015)
    recent = swings[-9:]

    def add(name, bias, pts, note, neck=None, broke=False):
        state = "" if neck is None else (" Confirmed: price has closed past the neckline." if broke
                                         else " Not confirmed: the neckline has not broken.")
        out.append({"name": name, "bias": bias, "kind": "chart", "i": pts[-1][0], "note": note + state,
                    "points": [(p[0], p[1]) for p in pts], "neckline": neck, "confirmed": broke})

    for a, b, c in zip(recent, recent[1:], recent[2:]):
        if c[0] < n - 80 or c[0] - a[0] < 8 or abs(a[1] - c[1]) > tol or abs(b[1] - a[1]) < 2 * tol:
            continue
        after = [x[4] for x in candles[c[0] + 1:]]
        if a[2] == "H" and not any(x > max(a[1], c[1]) + tol for x in after):
            add("Double top", BEAR, [a, b, c], "Two highs at about the same level.", b[1], any(x < b[1] for x in after))
        if a[2] == "L" and not any(x < min(a[1], c[1]) - tol for x in after):
            add("Double bottom", BULL, [a, b, c], "Two lows at about the same level.", b[1], any(x > b[1] for x in after))

    for five in zip(*(recent[k:] for k in range(5))):
        s1, t1, head, t2, s2 = five
        if s2[0] < n - 80 or abs(s1[1] - s2[1]) > tol * 1.5 or abs(t1[1] - t2[1]) > tol * 2:
            continue
        neck = (t1[1] + t2[1]) / 2
        after = [x[4] for x in candles[s2[0] + 1:]]
        if s1[2] == "H" and head[1] > max(s1[1], s2[1]) + tol:
            add("Head and shoulders", BEAR, list(five), "Middle peak higher than both shoulders.", neck,
                any(x < neck for x in after))
        if s1[2] == "L" and head[1] < min(s1[1], s2[1]) - tol:
            add("Inverse head and shoulders", BULL, list(five), "Middle trough lower than both shoulders.", neck,
                any(x > neck for x in after))

    highs = [p for p in swings if p[2] == "H"][-3:]
    lows = [p for p in swings if p[2] == "L"][-3:]
    if len(highs) == 3 and len(lows) == 3 and min(highs[0][0], lows[0][0]) > n - 160:
        def drift(pts):  # total change along three swings; 0 when flat within tolerance
            d = pts[-1][1] - pts[0][1]
            steps = [b[1] - a[1] for a, b in zip(pts, pts[1:])]
            if abs(d) <= tol and all(abs(s) <= tol for s in steps):
                return 0
            return d if all(s * d > 0 for s in steps) else None
        up, down = drift(highs), drift(lows)
        narrowing = highs[-1][1] - lows[-1][1] < (highs[0][1] - lows[0][1]) * 0.7
        if up is not None and down is not None:
            shape = None
            if up == 0 and down > 0:
                shape = ("Ascending triangle", BULL, "Flat highs with rising lows.")
            elif down == 0 and up < 0:
                shape = ("Descending triangle", BEAR, "Flat lows with falling highs.")
            elif up < 0 < down:
                shape = ("Symmetrical triangle", NEUTRAL, "Falling highs and rising lows.")
            elif up > 0 and down > 0:
                shape = (("Rising wedge", BEAR, "Both rising but converging.") if narrowing
                         else ("Rising channel", BULL, "Higher highs and higher lows."))
            elif up < 0 and down < 0:
                shape = (("Falling wedge", BULL, "Both falling but converging.") if narrowing
                         else ("Falling channel", BEAR, "Lower highs and lower lows."))
            elif up == 0 and down == 0:
                shape = ("Sideways range", NEUTRAL, "Highs and lows both flat.")
            if shape:
                add(*shape[:2], sorted(highs + lows), shape[2])

    newest = {}
    for p in out:  # keep only the latest occurrence of each pattern
        newest[p["name"]] = p
    return sorted(newest.values(), key=lambda p: -p["i"])


def readings(candles: list, ind: dict) -> list:
    """[(indicator, reading, bias)] for the newest candle."""
    if not candles:
        return []
    last, out = candles[-1][4], []
    for key, label in (("sma20", "SMA 20"), ("sma50", "SMA 50"), ("sma200", "SMA 200")):
        v = ind[key][-1]
        if v is not None:
            out.append((label, f"price {'above' if last > v else 'below'} {v:,.1f}", BULL if last > v else BEAR))
    fast, slow = ind["sma50"], ind["sma200"]
    cross = next((("Golden cross" if fast[i] > slow[i] else "Death cross", len(candles) - 1 - i)
                  for i in range(len(candles) - 1, 0, -1)
                  if slow[i - 1] is not None and (fast[i] > slow[i]) != (fast[i - 1] > slow[i - 1])), None)
    if cross and cross[1] <= 60:
        out.append(("50/200 cross", f"{cross[0]} {cross[1]} candles ago", BULL if cross[0].startswith("G") else BEAR))
    r = ind["rsi"][-1]
    if r is not None:
        text, bias = (("overbought", BEAR) if r >= 70 else ("oversold", BULL) if r <= 30 else ("neutral", NEUTRAL))
        out.append(("RSI 14", f"{r:.0f} ({text})", bias))
    m, s = ind["macd"][-1], ind["macd_signal"][-1]
    if m is not None and s is not None:
        out.append(("MACD", f"{'above' if m > s else 'below'} its signal line", BULL if m > s else BEAR))
    up, low = ind["bb_upper"][-1], ind["bb_lower"][-1]
    if up is not None:
        if last > up:
            out.append(("Bollinger", "closed above the upper band", BEAR))
        elif last < low:
            out.append(("Bollinger", "closed below the lower band", BULL))
        else:
            out.append(("Bollinger", "inside the bands", NEUTRAL))
    return out


def lean(rows: list) -> str:
    """One-line technical lean from the indicator readings (not a recommendation)."""
    up, down = sum(r[2] == BULL for r in rows), sum(r[2] == BEAR for r in rows)
    if not rows:
        return "Not enough candles for indicator readings."
    word = "Bullish" if up >= down + 2 else "Bearish" if down >= up + 2 else "Mixed"
    return f"Technical lean: {word} ({up} bullish, {down} bearish, {len(rows) - up - down} neutral)"


def analyse(candles: list) -> dict:
    ind = indicators(candles)
    swings = pivots(candles)
    rows = readings(candles, ind)
    return {"indicators": ind, "swings": swings, "levels": levels(candles, swings),
            "trendlines": trendlines(candles, swings), "candle_patterns": candle_patterns(candles),
            "chart_patterns": chart_patterns(candles, swings), "readings": rows, "lean": lean(rows)}
