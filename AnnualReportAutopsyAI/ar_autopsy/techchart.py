"""The technical chart: candles, overlays, pattern marks, volume, RSI and MACD on any chart surface."""
from .charts import AMBER, BLUE, GREEN, GRID, INK, MUTED, NAVY, PURPLE, RED, SLATE, TEAL, nice_ticks
from .technical import BEAR, BULL

COLOURS = {BULL: GREEN, BEAR: RED}
OVERLAYS = {"sma20": ("SMA 20", AMBER), "sma50": ("SMA 50", BLUE), "sma200": ("SMA 200", PURPLE),
            "ema20": ("EMA 20", TEAL)}


def view(total: int, bars: int, offset: int) -> tuple[int, int]:
    """Visible slice (start, end); offset = how many candles back from the newest."""
    bars = max(20, min(bars, total)) if total else 0
    offset = max(0, min(offset, total - bars))
    return total - offset - bars, total - offset


def _scale(lo, hi, top, bottom):
    span = (hi - lo) or 1
    return lambda v: bottom - (v - lo) / span * (bottom - top)


def draw(s, candles, a, x, y, w, h, start, end, show) -> dict:
    """show: set of names from {sma20, sma50, sma200, ema20, bollinger, volume, rsi, macd, candles, patterns, levels}.

    Returns the geometry needed for a crosshair."""
    s.rect(x, y, x + w, y + h, "white", GRID)
    part = candles[start:end]
    if not part:
        s.text(x + w / 2, y + h / 2, "No candles to show", 13, MUTED)
        return {}
    ind = a["indicators"]
    left, right = x + 8, x + w - 64
    step = (right - left) / len(part)
    xpos = lambda i: left + (i - start + 0.5) * step
    panes = [p for p in ("volume", "rsi", "macd") if p in show and (p != "volume" or any(c[5] for c in part))]
    pane_h = min(90, (h - 40) * 0.17)
    top, bottom = y + 24, y + h - 20 - pane_h * len(panes)

    lo, hi = min(c[3] for c in part), max(c[2] for c in part)
    extra = [v for k in OVERLAYS if k in show for v in ind[k][start:end] if v is not None]
    if "bollinger" in show:
        extra += [v for k in ("bb_upper", "bb_lower") for v in ind[k][start:end] if v is not None]
    lo, hi = min([lo] + extra), max([hi] + extra)
    pad = (hi - lo) * 0.06 or hi * 0.01
    lo, hi = lo - pad, hi + pad
    py = _scale(lo, hi, top, bottom)

    ticks = nice_ticks(lo, hi, 6)
    fine = len(ticks) > 1 and ticks[1] - ticks[0] < 1
    for value in ticks:
        if lo < value < hi:
            s.line([(left, py(value)), (right, py(value))], GRID)
            s.text(right + 6, py(value), f"{value:,.2f}" if fine else f"{value:,.0f}", 10, MUTED, "start")
    every = max(1, len(part) // 7)
    for k in range(every // 2, len(part), every):
        t = part[k][0]
        label = t[11:] if " " in t else f"{t[8:10]}-{t[5:7]}-{t[2:4]}"
        s.text(xpos(start + k), y + h - 10, label, 10, MUTED)

    def clipped(p0, p1, colour, width=1, dash=False):
        """Draw a line between (index, price) points, cut to the visible area."""
        (i0, v0), (i1, v1) = p0, p1
        if i1 == i0:
            return
        slope = (v1 - v0) / (i1 - i0)
        a0, a1 = max(i0, start), min(i1, end - 1)
        if slope:
            edges = sorted(((lo - v0) / slope + i0, (hi - v0) / slope + i0))
            a0, a1 = max(a0, edges[0]), min(a1, edges[1])
        elif not lo <= v0 <= hi:
            return
        if a1 > a0:
            s.line([(xpos(a0), py(v0 + slope * (a0 - i0))), (xpos(a1), py(v0 + slope * (a1 - i0)))], colour, width, dash)

    def curve(values, colour, scale, width=1.4):
        run = []
        for i in range(start, end):
            if values[i] is None:
                continue
            run.append((xpos(i), scale(values[i])))
        if len(run) > 1:
            s.line(run, colour, width)

    if "bollinger" in show:
        curve(ind["bb_upper"], SLATE, py, 1)
        curve(ind["bb_lower"], SLATE, py, 1)
    body = max(1.0, step * 0.68)
    for i in range(start, end):
        _, o, hi_, lo_, c, _ = candles[i]
        colour = GREEN if c >= o else RED
        cx = xpos(i)
        s.line([(cx, py(hi_)), (cx, py(lo_))], colour, 1)
        y0, y1 = sorted((py(o), py(c)))
        s.rect(cx - body / 2, y0, cx + body / 2, max(y1, y0 + 1), colour)
    for key, (_, colour) in OVERLAYS.items():
        if key in show:
            curve(ind[key], colour, py)

    if "levels" in show:
        for kind, colour in (("support", GREEN), ("resistance", RED)):
            for price, touches in a["levels"][kind]:
                if lo < price < hi:
                    s.line([(left, py(price)), (right, py(price))], colour, 1, True)
                    s.text(left + 4, py(price) - 7, f"{kind.title()} {price:,.1f} ({touches} touches)", 10, colour, "start")
        for t in a["trendlines"]:
            clipped(t["from"], t["to"], NAVY, 1)
    if "patterns" in show:
        for p in a["chart_patterns"][:2]:
            colour = COLOURS.get(p["bias"], NAVY)
            for p0, p1 in zip(p["points"], p["points"][1:]):
                clipped(p0, p1, colour, 2)
            if p["neckline"] is not None:
                clipped((p["points"][0][0], p["neckline"]), (len(candles) - 1, p["neckline"]), colour, 1, True)
            i, v = p["points"][-1]
            if start <= i < end and lo < v < hi:
                s.text(min(xpos(i), right - 70), max(top + 8, py(v) - 24), p["name"], 11, colour, "middle", True)
    if "candles" in show:
        stacked = {}
        for m in a["candle_patterns"]:
            i = m["i"]
            if not start <= i < end:
                continue
            k = stacked[i] = stacked.get(i, -1) + 1
            cx = xpos(i)
            if m["bias"] == BULL:
                tip = py(candles[i][3]) + 5 + k * 9
                s.polygon([(cx, tip), (cx - 4, tip + 7), (cx + 4, tip + 7)], GREEN)
            elif m["bias"] == BEAR:
                tip = py(candles[i][2]) - 5 - k * 9
                s.polygon([(cx, tip), (cx - 4, tip - 7), (cx + 4, tip - 7)], RED)
            else:
                s.circle(cx, py(candles[i][2]) - 8 - k * 9, 2.5, SLATE)

    at = x + 10
    for key, (label, colour) in list(OVERLAYS.items()) + [("bollinger", ("Bollinger 20,2", SLATE))]:
        if key in show:
            s.line([(at, y + 12), (at + 14, y + 12)], colour, 2)
            s.text(at + 18, y + 12, label, 10, INK, "start")
            at += 30 + len(label) * 6

    base = bottom
    for pane in panes:
        ptop, pbottom = base + 6, base + pane_h
        base += pane_h
        s.line([(left, ptop - 3), (right, ptop - 3)], GRID)
        s.text(left + 2, ptop + 6, {"volume": "Volume", "rsi": "RSI 14", "macd": "MACD 12,26,9"}[pane], 10, MUTED, "start", True)
        if pane == "volume":
            vmax = max(c[5] for c in part) or 1
            for i in range(start, end):
                c = candles[i]
                s.rect(xpos(i) - body / 2, pbottom - c[5] / vmax * (pbottom - ptop - 6), xpos(i) + body / 2, pbottom,
                       "#9fd8cb" if c[4] >= c[1] else "#f2b3ad")
            s.text(right + 6, ptop + 8, f"{vmax / 1e5:,.1f} L" if vmax >= 1e5 else f"{vmax:,.0f}", 10, MUTED, "start")
        elif pane == "rsi":
            ry = _scale(0, 100, ptop, pbottom)
            for level in (30, 70):
                s.line([(left, ry(level)), (right, ry(level))], GRID, 1, True)
                s.text(right + 6, ry(level), str(level), 10, MUTED, "start")
            curve(ind["rsi"], PURPLE, ry)
        else:
            values = [v for k in ("macd", "macd_signal", "macd_hist") for v in ind[k][start:end] if v is not None]
            if values:
                m = max(abs(v) for v in values) or 1
                my = _scale(-m, m, ptop, pbottom)
                for i in range(start, end):
                    v = ind["macd_hist"][i]
                    if v is not None:
                        y0, y1 = sorted((my(0), my(v)))
                        s.rect(xpos(i) - body / 2, y0, xpos(i) + body / 2, max(y1, y0 + 1), "#9fd8cb" if v >= 0 else "#f2b3ad")
                curve(ind["macd"], BLUE, my)
                curve(ind["macd_signal"], AMBER, my)

    last = candles[-1][4]
    if lo < last < hi:
        colour = GREEN if last >= candles[-1][1] else RED
        s.rect(right + 2, py(last) - 9, x + w - 3, py(last) + 9, colour)
        s.text(right + 6, py(last), f"{last:,.1f}", 10, "#ffffff", "start", True)
    return {"left": left, "right": right, "step": step, "start": start, "end": end, "top": y + 24, "bottom": y + h - 20}
