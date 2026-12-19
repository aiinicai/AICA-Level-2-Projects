"""Share price series: adjust for splits and bonus issues, and summarise."""
import re
from datetime import date, datetime

SPLIT = re.compile(r"(?:split|sub-?division).*?from\s+r[se]\.?\s*([\d.]+).*?to\s+r[se]\.?\s*([\d.]+)", re.I)
BONUS = re.compile(r"bonus\s+(\d+)\s*:\s*(\d+)", re.I)


def adjustment_events(actions: list[dict]) -> list[tuple[str, float, str]]:
    """[(ex_date_iso, factor, subject)]: earlier prices are multiplied by the factor."""
    events = []
    for a in actions:
        subject = a.get("subject", "")
        try:
            ex = datetime.strptime(a.get("ex_date", ""), "%d-%b-%Y").date().isoformat()
        except ValueError:
            continue
        factor = 1.0
        if (m := BONUS.search(subject)) and "debenture" not in subject.lower() and "preference" not in subject.lower():
            new, held = int(m[1]), int(m[2])
            factor *= held / (new + held)
        if m := SPLIT.search(subject):
            old, now = float(m[1].rstrip(".")), float(m[2].rstrip("."))
            if old > 0 and 0 < now < old:
                factor *= now / old
        if factor != 1.0:
            events.append((ex, factor, subject.strip()))
    return sorted(set(events))


def build(closes: list, actions: list[dict], frequency: str) -> dict:
    every = events = adjustment_events(actions)
    if closes:
        events = [e for e in events if closes[0][0] < e[0] <= closes[-1][0]]
    series = []
    for day, close in closes:
        factor = 1.0
        for ex, f, _ in events:
            if day < ex:
                factor *= f
        series.append([day, round(close * factor, 2)])
    return {"series": series, "raw": [list(c) for c in closes], "frequency": frequency,
            "events": every, "actions_ok": True,
            "adjustments": [f"{ex}: {subject}" for ex, _, subject in events]}


def window(series: list, years: float | None) -> list:
    if not years or not series:
        return series
    last = date.fromisoformat(series[-1][0])
    cutoff = date.fromordinal(last.toordinal() - int(years * 365.25) - 5).isoformat()
    return [p for p in series if p[0] >= cutoff]


def stats(series: list) -> dict | None:
    if len(series) < 2:
        return None
    values = [v for _, v in series]
    span = (date.fromisoformat(series[-1][0]) - date.fromisoformat(series[0][0])).days / 365.25
    peak, drawdown = values[0], 0.0
    for v in values:
        peak = max(peak, v)
        drawdown = min(drawdown, v / peak - 1)
    change = values[-1] / values[0] - 1
    return {"first": values[0], "last": values[-1], "high": max(values), "low": min(values),
            "change": change, "cagr": (values[-1] / values[0]) ** (1 / span) - 1 if span >= 1 else None,
            "drawdown": drawdown, "from": series[0][0], "to": series[-1][0]}


def describe(p: dict, series: list | None = None) -> str:
    s = stats(series or p["series"])
    if not s:
        return "Not enough price data."
    cagr = "" if s["cagr"] is None else f" ({s['cagr']:.1%} a year)"
    return (f"Rs {s['last']:,.2f} on {s['to']}. Change since {s['from']}: {s['change']:+.1%}{cagr}. "
            f"High Rs {s['high']:,.0f}, low Rs {s['low']:,.0f}, worst fall from a peak {s['drawdown']:.0%} "
            f"({p['frequency']} closes).")
