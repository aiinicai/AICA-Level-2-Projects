"""Valuation, DuPont, growth, and a transparent rule-based BUY / HOLD / SELL signal.

The signal is arithmetic on filed figures and past prices. It is not back-tested, knows nothing
about future business, and is not a recommendation.
"""
from datetime import date, timedelta
from statistics import mean, median

from . import prices
from .analysis import CRITICAL, analyse, div

REQUIRED_RETURN = 0.12  # used for the "growth the price assumes" figure
WEIGHTS = {"Quality": 25, "Growth": 20, "Financial strength": 20, "Valuation": 25, "Momentum": 10}
BUY_AT, HOLD_AT = 68, 48
CAVEAT = ("Mechanical screen on past data: not back-tested and not a recommendation. Sharing buy/sell "
          "calls with others may require SEBI Research Analyst registration.")


def cagr(series: list[tuple[int, float | None]]) -> float | None:
    pts = [(y, v) for y, v in series if v is not None]
    if len(pts) < 2 or pts[0][1] <= 0 or pts[-1][1] <= 0:
        return None
    return (pts[-1][1] / pts[0][1]) ** (1 / (pts[-1][0] - pts[0][0])) - 1


def growth_table(result: dict) -> dict:
    years, m = result["years"], result["metrics"]
    out = {}
    for label, key in (("Revenue", "Revenue"), ("EBITDA", "EBITDA"), ("Net profit", "Net profit"),
                       ("Operating cash flow", "Operating cash flow")):
        series = [(y, m[y].get(key)) for y in years]
        out[label] = {"all": cagr(series), "3y": cagr([p for p in series if p[0] >= years[-1] - 3])}
    return out


def dupont(result: dict) -> dict:
    """ROE = net margin x asset turnover x equity multiplier."""
    out = {}
    for y in result["years"]:
        v, m = result["data"][y], result["metrics"][y]
        equity = None if v.get("Equity") is None else v["Equity"] - (v.get("NonControllingInterest") or 0)
        owners = v.get("ProfitOrLossAttributableToOwnersOfParent") or v.get("ProfitLossForPeriod")
        margin = div(owners, m.get("Revenue"))
        turnover = m.get("Asset turnover")
        multiplier = div(v.get("Assets"), equity)
        if None not in (margin, turnover, multiplier):
            out[y] = {"Net margin": margin, "Asset turnover": turnover, "Equity multiplier": multiplier,
                      "ROE": margin * turnover * multiplier}
    return out


def _close_on_or_before(series, day: str, tolerance: int = 40):
    best = None
    for d, v in series:
        if d > day:
            break
        best = (d, v)
    if best and (date.fromisoformat(day) - date.fromisoformat(best[0])).days <= tolerance:
        return best[1]
    return None


def _adjusted_eps(v: dict, year: int, events: list) -> float | None:
    eps = v.get("BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations")
    if not eps:
        return None
    for ex, factor, _ in events:  # restate for splits/bonuses after that year end
        if ex > f"{year}-03-31":
            eps *= factor
    return eps


def valuation(result: dict, price: dict) -> dict | None:
    years = result["years"]
    if not price or not price.get("series") or not years:
        return None
    day, last = price["series"][-1]
    y = years[-1]
    v, m = result["data"][y], result["metrics"][y]
    events = price.get("events", [])
    eps = _adjusted_eps(v, y, events)
    owners = v.get("ProfitOrLossAttributableToOwnersOfParent") or v.get("ProfitLossForPeriod")
    if eps is None or not owners or (eps > 0) != (owners > 0):
        return None
    mcap = last * owners / eps  # Rs crore: price x (profit / earnings per share)
    equity = None if v.get("Equity") is None else v["Equity"] - (v.get("NonControllingInterest") or 0)
    ev = None if m.get("Net debt") is None else mcap + m["Net debt"] + (v.get("NonControllingInterest") or 0)
    fcf = m.get("Free cash flow")
    history = {}
    for yr in years:
        e = _adjusted_eps(result["data"][yr], yr, events)
        p = _close_on_or_before(price["series"], f"{yr}-03-31")
        if e and e > 0 and p:
            history[yr] = p / e
    implied = None
    if fcf and fcf > 0:
        implied = (REQUIRED_RETURN * mcap - fcf) / (mcap + fcf)
    return {
        "price": last, "price_date": day, "market_cap": mcap,
        "pe": last / eps if eps > 0 else None,
        "pb": div(mcap, equity) if equity and equity > 0 else None,
        "ev_ebitda": div(ev, m.get("EBITDA")) if m.get("EBITDA") and m["EBITDA"] > 0 else None,
        "earnings_yield": eps / last,
        "fcf_yield": None if fcf is None else fcf / mcap,
        "dividend_yield": div(m.get("Dividends paid"), mcap),
        "pe_history": history,
        "pe_median": median(history.values()) if len(history) >= 3 else None,
        "implied_growth": implied,
    }


def momentum(price: dict) -> dict | None:
    series = price.get("series") if price else None
    if not series or len(series) < 6:
        return None
    end = date.fromisoformat(series[-1][0])
    start = (end - timedelta(days=366)).isoformat()
    window = [v for d, v in series if d >= start]
    then = _close_on_or_before(series, (end - timedelta(days=365)).isoformat())
    return {"vs_average": series[-1][1] / mean(window) - 1,
            "one_year": None if then is None else series[-1][1] / then - 1}


def _band(x, bands, otherwise=0.0):
    """bands = [(minimum, points)] checked from the top."""
    if x is None:
        return None
    return next((p for floor, p in bands if x >= floor), otherwise)


def _ceiling(x, bands, otherwise=0.0):
    if x is None:
        return None
    return next((p for cap, p in bands if x <= cap), otherwise)


def _pillars(result, val, mom, growth) -> dict:
    y = result["years"][-1]
    m = result["metrics"][y]
    pct = lambda x: "n/a" if x is None else f"{x:.1%}"
    num = lambda x: "n/a" if x is None else f"{x:.2f}x"
    earlier = [result["metrics"][k]["EBITDA margin"] for k in result["years"][:-1]
               if result["metrics"][k].get("EBITDA margin") is not None]
    margin_change = (m["EBITDA margin"] - mean(earlier)) if earlier and m.get("EBITDA margin") is not None else None
    returns = [(.20, 1), (.15, .75), (.10, .5), (.05, .25)]
    speeds = [(.15, 1), (.10, .75), (.05, .5), (0, .25)]
    out = {
        "Quality": [
            ("Return on equity", pct(m.get("ROE")), _band(m.get("ROE"), returns)),
            ("Return on capital employed", pct(m.get("ROCE")), _band(m.get("ROCE"), returns)),
            ("EBITDA margin vs earlier years", "n/a" if margin_change is None else f"{margin_change * 100:+.1f} pts",
             _band(margin_change, [(-.01, 1), (-.03, .5)])),
            ("Cash flow / profit", num(m.get("Cash flow / profit")),
             _band(m.get("Cash flow / profit"), [(1, 1), (.8, .7), (.5, .3)])),
        ],
        "Growth": [
            ("Revenue growth a year", pct(growth["Revenue"]["all"]), _band(growth["Revenue"]["all"], speeds)),
            ("Profit growth a year", pct(growth["Net profit"]["all"]), _band(growth["Net profit"]["all"], speeds)),
            ("Latest-year profit growth", pct(m.get("Net profit growth")), _band(m.get("Net profit growth"), speeds)),
        ],
        "Financial strength": [
            ("Debt / equity", num(m.get("Debt / equity")), _ceiling(m.get("Debt / equity"), [(.3, 1), (.75, .7), (1.5, .35)])),
            ("Interest coverage", num(m.get("Interest coverage")), _band(m.get("Interest coverage"), [(8, 1), (4, .7), (2, .35)])),
            ("Current ratio", num(m.get("Current ratio")), _band(m.get("Current ratio"), [(1.5, 1), (1, .6), (.8, .3)])),
            ("Altman Z'' zone", (result["altman"] or {}).get("zone", "n/a"),
             {"safe": 1.0, "grey": .5, "distress": 0.0}.get((result["altman"] or {}).get("zone"))),
        ],
        "Valuation": [], "Momentum": [],
    }
    if val:
        relative = div(val["pe"], val["pe_median"])
        profit = growth["Net profit"]["all"]
        gap = None if val["implied_growth"] is None or profit is None else val["implied_growth"] - profit
        out["Valuation"] = [
            ("P/E", "loss" if val["pe"] is None else f"{val['pe']:.1f}x",
             0.0 if val["pe"] is None else _ceiling(val["pe"], [(15, 1), (22, .7), (35, .4), (50, .2)])),
            ("P/E vs its own median", num(relative), _ceiling(relative, [(.8, 1), (1.0, .7), (1.2, .4)], .1)),
            ("Free cash flow yield", pct(val["fcf_yield"]),
             _band(val["fcf_yield"], [(.06, 1), (.04, .7), (.02, .4), (0, .15)])),
            ("Growth the price assumes", pct(val["implied_growth"]), _ceiling(gap, [(-.03, 1), (.01, .6)], .2)),
        ]
    if mom:
        out["Momentum"] = [
            ("Price vs 1-year average", pct(mom["vs_average"]), _band(mom["vs_average"], [(.05, 1), (-.05, .5)])),
            ("1-year price change", pct(mom["one_year"]), _band(mom["one_year"], [(.15, 1), (0, .6), (-.15, .3)])),
        ]
    return out


def _period_check(result: dict, price: dict | None) -> None:
    """Re-run the signal on shorter periods (3 years and up); warn if the call changes."""
    years, verdict = result["years"], result["verdict"]
    if verdict["score"] is None or len(years) <= 3:
        return
    calls = {}
    for n in range(3, len(years)):
        company = dict(result["company"], years={y: result["data"][y] for y in years[-n:]})
        other = analyse(company)
        other["text"] = result["text"]
        other["flags"] += [f for f in result["flags"] if f["source"] == "annual report"]
        evaluate(other, price, check_period=False)
        calls[n] = other["verdict"]["call"]
    calls[len(years)] = verdict["call"]
    if len(set(calls.values())) > 1:
        verdict["limits"].insert(0, "The call depends on the period chosen: "
                                 + ", ".join(f"{n} years {c}" for n, c in calls.items()) + ".")
        verdict["confidence"] = "Low"


def evaluate(result: dict, price: dict | None, check_period: bool = True) -> None:
    """Fill result['valuation'], ['growth'], ['dupont'] and ['verdict']."""
    result.update(valuation=None, growth=None, dupont=None)
    verdict = {"call": "NO SIGNAL", "score": None, "confidence": "-", "pillars": {}, "for": [], "against": [],
               "limits": [], "why": "", "caveat": CAVEAT}
    result["verdict"] = verdict
    if not result["metrics"]:
        verdict["why"] = ("Banks and NBFCs file a different format that these rules do not cover."
                          if result["company"].get("bank_format") else "No financial figures were available.")
        return
    result["growth"] = growth_table(result)
    result["dupont"] = dupont(result)
    usable = price if price and price.get("actions_ok", True) else None
    val = result["valuation"] = valuation(result, usable) if usable else None
    tests = _pillars(result, val, momentum(usable) if usable else None, result["growth"])

    for name, rows in tests.items():
        known = [r for r in rows if r[2] is not None]
        score = round(100 * mean(r[2] for r in known)) if len(known) >= min(2, len(rows)) and known else None
        verdict["pillars"][name] = {"score": score, "tests": rows}
        for label, shown, points in known:
            if points >= .7:
                verdict["for"].append(f"{label}: {shown}")
            elif points <= .35:
                verdict["against"].append(f"{label}: {shown}")

    missing = [n for n, p in verdict["pillars"].items() if p["score"] is None]
    essential = [n for n in ("Quality", "Financial strength", "Valuation") if n in missing]
    if essential:
        reason = "share price or corporate-action data" if "Valuation" in essential else "balance-sheet data"
        verdict["why"] = f"Not enough {reason} to score: " + ", ".join(essential) + "."
        return
    have = {n: p["score"] for n, p in verdict["pillars"].items() if p["score"] is not None}
    score = round(sum(WEIGHTS[n] * s for n, s in have.items()) / sum(WEIGHTS[n] for n in have))
    call = "BUY" if score >= BUY_AT else "HOLD" if score >= HOLD_AT else "SELL"

    critical = [f["title"] for f in result["flags"] if f["title"] in CRITICAL]
    if critical:
        call = "SELL"
        verdict["limits"].append("Forced to SELL by the annual report: " + ", ".join(critical) + ".")
    elif call == "BUY" and any(f["severity"] == "high" for f in result["flags"]):
        call = "HOLD"
        verdict["limits"].append("Held back from BUY: there is a high-severity red flag.")
    elif call == "BUY" and have["Valuation"] < 35:
        call = "HOLD"
        verdict["limits"].append("Held back from BUY: the price looks expensive.")

    cut = min((BUY_AT, HOLD_AT), key=lambda c: abs(score - (c - .5)))
    if not critical and abs(score - (cut - .5)) <= 3:
        verdict["limits"].append(f"Borderline: the score is close to the {cut}-point cut-off, so a small "
                                 "change in price or figures can flip the call.")
    read = bool(result["text"]) and not result["text"].get("scanned")
    borderline = any(x.startswith("Borderline") for x in verdict["limits"])
    if len(result["years"]) >= 4 and not missing and read and not borderline:
        confidence = "High"
    elif len(result["years"]) >= 3 and not missing and not borderline:
        confidence = "Medium"
    else:
        confidence = "Low"
    if not read:
        verdict["limits"].append("The auditor's report was not examined.")
    if len(result["years"]) < 3:
        verdict["limits"].append("Fewer than three years of figures.")
    verdict.update(call=call, score=score, confidence=confidence,
                   why=f"Weighted score {score}/100 ({BUY_AT}+ is BUY, {HOLD_AT}-{BUY_AT - 1} HOLD, below that SELL).")
    if check_period:
        _period_check(result, price)


def lines(result: dict) -> list[tuple[str, str]]:
    """(label, value) rows for the valuation, growth and DuPont sections."""
    pct = lambda x: "n/a" if x is None else f"{x:.1%}"
    times = lambda x: "n/a" if x is None else f"{x:.1f}x"
    out = []
    val = result.get("valuation")
    if val:
        out += [("VALUATION", ""), (f"Share price ({val['price_date']})", f"Rs {val['price']:,.2f}"),
                ("Market value (estimated)", f"Rs {val['market_cap']:,.0f} crore"), ("P/E", times(val["pe"])),
                ("Own median P/E at year ends", times(val["pe_median"])), ("Price / book", times(val["pb"])),
                ("EV / EBITDA", times(val["ev_ebitda"])), ("Earnings yield", pct(val["earnings_yield"])),
                ("Free cash flow yield", pct(val["fcf_yield"])), ("Dividend yield", pct(val["dividend_yield"])),
                (f"Yearly FCF growth the price assumes (at {REQUIRED_RETURN:.0%} return)", pct(val["implied_growth"]))]
    if result.get("growth"):
        out.append(("GROWTH A YEAR (all years / last 3)", ""))
        out += [(k, f"{pct(g['all'])} / {pct(g['3y'])}") for k, g in result["growth"].items()]
    if result.get("dupont"):
        out.append(("DUPONT: margin x turnover x leverage = ROE", ""))
        out += [(f"FY{y}", f"{d['Net margin']:.1%} x {d['Asset turnover']:.2f} x {d['Equity multiplier']:.2f} = {d['ROE']:.1%}")
                for y, d in result["dupont"].items()]
    return out
