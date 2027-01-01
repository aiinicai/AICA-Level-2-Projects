"""Layer 1.5 of the AI analyst: understands free-text questions about anything in the app and answers them
deterministically from the model's own tables. No API key, no network.

How it works: a question is parsed into (1) scope: cost centres, GL lines, account groups and entities it names;
(2) a time window: month, last month, quarter, last N months, year to date, full year; (3) an intent: look-up, ranking,
comparison, trend, explain, forecast, FY+1, headcount / volume, audit, data quality, settings or "how is X calculated".
Every figure comes from the same monthly ledger the tabs use, so answers agree with the screens. Where a question cannot
be mapped, the engine says so and lists what it can answer; it never guesses a number and never asserts a cause.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import get_close_matches

import numpy as np
import pandas as pd

from . import forecast as F
from . import variance as V
from .qa_curated import LABEL_COMPUTED, QACtx, QAResult

KEY = ["entity", "cost_centre", "gl_code"]
GROUPS = {"revenue": ["Revenue"], "income": ["Revenue"], "sales": ["Revenue"], "cogs": ["COGS"], "cost of goods": ["COGS"], "cost of sales": ["COGS"],
          "opex": ["OpEx"], "operating expense": ["OpEx"], "operating expenses": ["OpEx"], "overheads": ["OpEx"], "other": ["Other"],
          "costs": ["COGS", "OpEx", "Other"], "cost": ["COGS", "OpEx", "Other"], "expenses": ["COGS", "OpEx", "Other"], "expense": ["COGS", "OpEx", "Other"],
          "spend": ["COGS", "OpEx", "Other"], "spending": ["COGS", "OpEx", "Other"]}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTHS.update({"january": 1, "february": 2, "march": 3, "april": 4, "june": 6, "july": 7, "august": 8, "september": 9, "sept": 9, "october": 10, "november": 11, "december": 12})
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}

GLOSSARY = {
    "sign convention": "Amounts are stored as positive magnitudes with an account group. Revenue above budget is favourable; COGS, OpEx and Other above budget are adverse. Variance = Actual - Budget; the favourable/adverse impact on profit is the sign-adjusted version of it.",
    "favourable": "Favourable means better for profit: revenue above budget, or costs below budget. Adverse is the opposite. Within 0.5% of budget counts as on target.",
    "adverse": "Adverse means worse for profit: revenue below budget, or costs above budget. Within 0.5% of budget counts as on target.",
    "variance": "Variance = Actual - Budget. Variance % = variance / |Budget| (shown as n/m when budget is zero). The favourable/adverse label applies the sign rule for the account group.",
    "net result": "When a selection mixes Revenue and costs (for example a whole cost centre or the total), amounts are shown as net result: Revenue less costs. A cost-only selection shows cost magnitudes.",
    "materiality": "A line is material when it is adverse and either its absolute variance reaches the rupee threshold or its variance % reaches the percent threshold (set in the filter bar). It is an OR, so raising only one threshold may not reduce the count.",
    "material": "A line is material when it is adverse and either its absolute variance reaches the rupee threshold or its variance % reaches the percent threshold (set in the filter bar).",
    "persistence": "A line is persistent when it has been adverse for three or more consecutive months up to the selected period.",
    "pareto": "The Pareto view ranks adverse lines by size and shows the cumulative share of all adverse variance, so you can see how few lines explain most of the overspend.",
    "run-rate": "Run-rate forecast: the average of the last N actual months for each line (N is the look-back setting), repeated for every remaining month, added to year-to-date actuals.",
    "run rate": "Run-rate forecast: the average of the last N actual months for each line (N is the look-back setting), repeated for every remaining month, added to year-to-date actuals.",
    "seasonal": "Seasonal forecast: the remaining-month budget total is reshaped across the remaining months using the last-year seasonality index (flat where there is no last-year basis).",
    "ly-growth": "LY-growth forecast: last year's actual for each remaining month times (1 + year-to-date year-on-year growth). Lines with no last-year basis fall back to another method.",
    "budget-remaining": "Budget-remaining forecast: year-to-date actuals plus the budget for the months still to come.",
    "blended": "Blended forecast: a weighted mix of the other methods using the weights set on the Forecast tab.",
    "forecast": "The full-year estimate (FYE) is year-to-date actual plus a forecast of the remaining months. Five methods are available (Run-rate, Seasonal, LY-growth, Budget-remaining, Blended); each is back-tested on the last three months, and manual overrides replace a line's estimate.",
    "fye": "FYE (full-year estimate) = year-to-date actual + forecast for the remaining months. It is an estimate, not a fact, and it is the base for the FY+1 budget.",
    "mape": "MAPE is the mean absolute percentage error of a forecast method when back-tested on the last three actual months. Lower is more accurate.",
    "fy+1": "The FY+1 budget starts from this year's full-year estimate (not this year's budget) and applies a driver to each line: fixed escalation, revenue-linked, volume-linked, headcount-linked, step-fixed, manual or zero-based. Monthly phasing re-adds exactly to the annual figure.",
    "driver": "FY+1 drivers: fixed escalation, revenue-linked, volume-linked, headcount-linked, step-fixed, manual and zero-based. Each line gets one, set on the FY+1 tab.",
    "zero-based": "A zero-based line has no automatic driver; it stays blank until you enter a value, and the app lists it as unfilled.",
    "yoy": "Year-on-year compares actuals with the same months last year. Last-year rows are shifted forward one year, so the last-year file must hold the previous year's months.",
    "ly": "Year-on-year compares actuals with the same months last year. Last-year rows are shifted forward one year, so the last-year file must hold the previous year's months.",
    "audit": "The Audit tab re-computes the headline numbers a second way from the accepted ledger rows and compares them with the app. PASS means they agree within Rs 0.50. It also lists file fingerprints and an activity log.",
    "headroom": "Headroom is the full-year budget less year-to-date actual: what is left to spend if the year is to land on budget.",
}
SYN = {"lacs": "lac", "lakhs": "lakh"}


def _n(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9+%]+", " ", str(s).lower()).split())


def _has(q: str, *words: str) -> bool:
    return any(f" {_n(w)} " in f" {q} " for w in words)


@dataclass
class Window:
    start: pd.Timestamp
    end: pd.Timestamp
    label: str
    single: bool = False
    full_year: bool = False


@dataclass
class Scope:
    cc: list[str] = field(default_factory=list)
    gl: list[tuple[str, str]] = field(default_factory=list)       # (gl_code, gl_name)
    groups: list[str] = field(default_factory=list)
    entity: list[str] = field(default_factory=list)
    group_words: list[str] = field(default_factory=list)

    def empty(self) -> bool:
        return not (self.cc or self.gl or self.groups or self.entity)

    def label(self) -> str:
        bits = [*self.cc, *[g[1] for g in self.gl], *self.group_words, *self.entity]
        return " · ".join(bits) if bits else "all selected data"


class Engine:
    def __init__(self, ws: object, ctx: QACtx) -> None:
        self.ws, self.ctx, self.m = ws, ctx, ctx.model
        self.s = self.m.settings
        d = self.m.monthly.copy()
        if self.s.entities:
            d = d[d["entity"].isin(self.s.entities)]
        if self.s.cost_centres:
            d = d[d["cost_centre"].isin(self.s.cost_centres)]
        if self.s.groups:
            d = d[d["account_group"].isin(self.s.groups)]
        for c in ("budget", "actual", "ly_actual"):
            d[c] = pd.to_numeric(d[c], errors="coerce")
        self.d = d
        self.p = self.s.period
        self.fy0 = V.fiscal_year_start(self.p, self.s.fy_start_month)
        self.fy1 = self.fy0 + pd.DateOffset(months=11)
        self.mode = ctx.number_mode

    # ------------------------------------------------------------------ parsing
    def scope(self, q: str) -> Scope:
        sc = Scope()
        names = lambda col: sorted(self.d[col].dropna().astype(str).unique(), key=len, reverse=True)  # noqa: E731
        for c in names("cost_centre"):
            if _has(q, c):
                sc.cc.append(c)
        for e in names("entity"):
            if e and _has(q, e) and len(self.d["entity"].unique()) > 1:
                sc.entity.append(e)
        gl = self.d[["gl_code", "gl_name"]].drop_duplicates().astype(str)
        for r in gl.sort_values("gl_name", key=lambda s: s.str.len(), ascending=False).itertuples():
            if _has(q, r.gl_name) or re.search(rf"\b{re.escape(r.gl_code)}\b", q):
                if all(r.gl_name != x[1] for x in sc.gl):
                    sc.gl.append((r.gl_code, r.gl_name))
        if not (sc.cc or sc.gl):                                    # tolerate typos in names
            toks = q.split()
            grams = {" ".join(toks[i:i + n]) for n in (1, 2, 3) for i in range(len(toks) - n + 1)}
            for col, store in (("cost_centre", sc.cc), ("gl_name", None)):
                pool = {_n(x): x for x in names(col) if len(x) > 3}
                for g in grams:
                    if len(g) > 3:
                        hit = get_close_matches(g, list(pool), n=1, cutoff=0.86)
                        if hit:
                            if store is not None:
                                store.append(pool[hit[0]])
                            else:
                                r = gl[gl["gl_name"] == pool[hit[0]]].iloc[0]
                                sc.gl.append((r.gl_code, r.gl_name))
        named = " ".join(_n(x) for x in [*sc.cc, *[g[1] for g in sc.gl]])
        for w, gs in sorted(GROUPS.items(), key=lambda kv: -len(kv[0])):
            if f" {_n(w)} " in f" {named} ":                      # "Sales" inside the cost centre "Sales & Marketing" is a name, not a group
                continue
            if _has(q, w) and w not in ("other", "cost", "spend", "spending") or (w == "other" and _has(q, "other group", "other costs", "other income", "account group other")):
                if not sc.group_words or w not in " ".join(sc.group_words):
                    sc.groups = list(dict.fromkeys(sc.groups + [g for g in gs if g in set(self.d["account_group"])]))
                    sc.group_words.append(gs[0] if len(gs) == 1 else "All costs")
        if not (sc.cc or sc.gl or sc.groups) and _has(q, "cost", "costs", "spend", "spent", "spending", "expense", "expenses", "cogs"):
            sc.groups = [g for g in ("COGS", "OpEx", "Other") if g in set(self.d["account_group"])]
            sc.group_words = ["All costs"]
        # a cost centre or GL name beats a generic word like "cost" in "cost centre"
        if sc.cc and "costs" in [w.lower() for w in sc.group_words] and not _has(q, "costs", "expenses"):
            sc.groups, sc.group_words = [], []
        return sc

    def window(self, q: str) -> Window:
        p = self.p
        fm = lambda ts: f"{ts:%b-%y}"  # noqa: E731
        if _has(q, "last month", "previous month", "prior month"):
            t = p - pd.DateOffset(months=1)
            return Window(t, t, fm(t), True)
        m_ = re.search(r"(?:last|past|previous) (\d+|one|two|three|four|five|six|seven|eight|nine|ten) months?", q)
        if m_:
            n = int(NUMW.get(m_.group(1), m_.group(1)) if not m_.group(1).isdigit() else m_.group(1))
            return Window(p - pd.DateOffset(months=n - 1), p, f"last {n} months to {fm(p)}")
        qm = re.search(r"\bq([1-4])\b", q)
        if qm:
            i = int(qm.group(1)) - 1
            a = self.fy0 + pd.DateOffset(months=3 * i)
            return Window(a, a + pd.DateOffset(months=2), f"Q{i + 1} ({fm(a)} to {fm(a + pd.DateOffset(months=2))})")
        found = []
        for w, num in MONTHS.items():
            for mt in re.finditer(rf"\b{w}\b(?: (\d{{4}}|\d{{2}}))?", q):
                if w == "may" and not re.search(r"\bmay\b (?:\d|month)|(?:in|for|of|during|and|to|between|from|vs|versus) may\b|^may\b", q):
                    continue
                yr = mt.group(1)
                cands = sorted(pd.to_datetime(self.d["period"].unique()))
                cands = [c for c in cands if c.month == num]
                if yr:
                    y = int(yr) + (2000 if len(yr) == 2 else 0)
                    cands = [c for c in cands if c.year == y]
                else:
                    cands = [c for c in cands if c <= max(p, self.fy1) and c >= self.fy0] or cands
                if cands:
                    found.append(cands[-1])
        found = sorted(set(found))
        if len(found) >= 2 and _has(q, "to", "between", "through", "from"):
            return Window(found[0], found[-1], f"{fm(found[0])} to {fm(found[-1])}")
        if found:
            return Window(found[0], found[0], fm(found[0]), True)
        if _has(q, "this month", "current month", "latest month", "mtd", "month to date", "in the month"):
            return Window(p, p, fm(p), True)
        if _has(q, "full year", "whole year", "entire year", "for the year", "annual", "year end", "full-year", "fy budget"):
            return Window(self.fy0, self.fy1, f"full year {fm(self.fy0)} to {fm(self.fy1)}", False, True)
        return Window(self.fy0, p, f"year to date ({fm(self.fy0)} to {fm(p)})")

    def sel(self, sc: Scope, w: Window | None = None, actual_only: bool = False) -> pd.DataFrame:
        d = self.d
        if sc.cc:
            d = d[d["cost_centre"].isin(sc.cc)]
        if sc.gl:
            d = d[d["gl_code"].astype(str).isin([g[0] for g in sc.gl])]
        if sc.groups:
            d = d[d["account_group"].isin(sc.groups)]
        if sc.entity:
            d = d[d["entity"].isin(sc.entity)]
        if w is not None:
            d = d[(d["period"] >= w.start) & (d["period"] <= w.end)]
        return d

    # ------------------------------------------------------------------ maths
    def agg(self, d: pd.DataFrame, w: Window | None = None) -> dict:
        """Budget, actual, last year and favourable impact for a slice. Mixed Revenue + cost slices are net result."""
        if d.empty:
            return {"budget": 0.0, "actual": 0.0, "ly": None, "impact": 0.0, "var": 0.0, "pct": None, "direction": "On target", "net": False, "n": 0}
        mixed = d["fav_sign"].nunique() > 1
        sg = d["fav_sign"] if mixed else 1
        b, a = float((d["budget"].fillna(0) * sg).sum()), float((d["actual"].fillna(0) * sg).sum())
        has_ly = bool(d["ly_actual"].notna().any()) and self.m.has_ly
        lyd = d[d["actual"].notna()] if w is not None and not w.full_year else d
        ly = float((lyd["ly_actual"].fillna(0) * (lyd["fav_sign"] if mixed else 1)).sum()) if has_ly else None
        if w is not None and w.full_year:                     # budget for the full year but actuals only to date
            a = float((d[d["period"] <= self.p]["actual"].fillna(0) * (d[d["period"] <= self.p]["fav_sign"] if mixed else 1)).sum())
        impact = float((d["fav_sign"] * (d["actual"].fillna(0) - d["budget"].fillna(0))).sum())
        var = a - b
        direction = str(V.classify(pd.Series([impact]), pd.Series([b])).iloc[0])
        return {"budget": b, "actual": a, "ly": ly, "impact": impact, "var": var, "pct": (var / abs(b)) if b else None, "direction": direction, "net": bool(mixed), "n": len(d)}

    def pct(self, x: float | None) -> str:
        return "n/m" if x is None or pd.isna(x) else f"{x * 100:+.1f}%"

    def amt(self, x: float | None, sign: bool = False) -> str:
        if x is None or pd.isna(x):
            return "n/m"
        s = self.ctx.amt(abs(x)) if not sign else self.ctx.amt(abs(x))
        return ("-" if x < 0 else "+" if sign and x > 0 else "") + s

    def by(self, d: pd.DataFrame, keys: list[str], w: Window | None) -> pd.DataFrame:
        rows = []
        for k, g in d.groupby(keys, dropna=False):
            k = k if isinstance(k, tuple) else (k,)
            a = self.agg(g, w)
            rows.append({**dict(zip(keys, k)), "budget": a["budget"], "actual": a["actual"], "ly_actual": a["ly"], "variance_abs": a["var"],
                         "variance_pct": a["pct"], "fav_impact": a["impact"], "direction": a["direction"]})
        return pd.DataFrame(rows)

    def res(self, q: str, text: str, table: pd.DataFrame | None = None, chart: object | None = None) -> QAResult:
        t = table if table is not None else pd.DataFrame()
        if "fav_impact" in t.columns:
            t = t.drop(columns=["fav_impact"])
        return QAResult(q, text, t.reset_index(drop=True), chart, LABEL_COMPUTED, self.s.filter_text(), "engine", True,
                        "Computed from the same monthly figures as the tabs. No estimate, no outside data.")


# =================================================================================== intents
def answer(ws: object, ctx: QACtx, text: str) -> QAResult | None:
    """Return an answer, or None when the question cannot be mapped to the data."""
    q = _n(text)
    if not q:
        return None
    e = Engine(ws, ctx)
    sc = e.scope(q)
    w = e.window(q)
    for fn in (_meta, _headcount, _forecast, _fy1, _rank, _compare, _trend, _count, _explain, _lookup):
        try:
            r = fn(e, text, q, sc, w)
        except Exception:                               # a parsing slip must never break the chat
            r = None
        if r is not None:
            return r
    return None


def _scale(vals) -> tuple[float, str]:
    mx = max([abs(float(v)) for v in vals if pd.notna(v)] or [0])
    return (1e7, "₹ Cr") if mx >= 1e7 else (1e5, "₹ Lacs") if mx >= 1e5 else (1.0, "₹")


def _bar_fig(df: pd.DataFrame, x: str, y: str, title: str, colors: list[str] | None = None):
    import plotly.graph_objects as go

    div, unit = _scale(df[y])
    fig = go.Figure(go.Bar(x=df[x], y=df[y] / div, marker_color=colors or "#2379DF", hovertemplate="%{x}: %{y:,.2f}<extra></extra>"))
    fig.update_layout(title=f"{title} ({unit})", height=320, margin=dict(l=10, r=10, t=40, b=10), yaxis=dict(tickformat=",.1f"))
    return fig


def _dir_colors(directions) -> list[str]:
    return ["#168A4F" if d == "Favourable" else "#D13438" if d == "Adverse" else "#9AA3AF" for d in directions]


def _help(e: Engine, text: str) -> QAResult:
    return e.res(text, "I can answer questions about: variance (budget, actual, last year, year-on-year) for any cost centre, GL line or account group "
                       "and any month, quarter, last-N-months or year to date; rankings (top/bottom lines, worst cost centre); comparisons (X vs Y); "
                       "monthly trends; the full-year forecast and the methods behind it; the FY+1 budget, growth and scenarios; headcount and volume; "
                       "data quality, the audit status and the active filters; and how any measure is calculated. "
                       "Try: \"What is IT's actual vs budget in September?\", \"Top 3 cost lines by overspend\", \"Compare Plant-A and Plant-B\", "
                       "\"Trend of Raw Materials by month\", \"Is the audit clean?\".")


def _meta(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if _has(q, "what can you do", "help", "what can i ask", "what do you know", "capabilities", "how do i use"):
        return _help(e, text)
    if _has(q, "audit", "reconcile", "reconciled", "are the numbers correct", "numbers correct", "verify", "verified", "checks pass", "accurate are"):
        from . import audit as A
        rows = A.run_controls(e.ws, e.m)
        sm = A.summarise(rows)
        bad = [r for r in rows if r["status"] == "FAIL"]
        t = pd.DataFrame([{"check": r["id"], "what": r["check"], "result": r["status"]} for r in rows if r["status"] != "PASS"][:20])
        txt = (f"All {sm['passed']} independent checks pass: budget, actual, variance, bridge, forecast and FY+1 totals were re-computed from the ledger rows and agree with the app within Rs 0.50. "
               if not bad else f"{sm['failed']} of {sm['passed'] + sm['failed']} audit checks disagree: " + "; ".join(r["check"] for r in bad[:4]) + ". ")
        return e.res(text, txt + "The Audit tab shows every check, the file fingerprints and the activity log.", t)
    if _has(q, "not in budget", "no budget", "without budget", "unbudgeted", "missing from budget", "not budgeted", "phantom"):
        from .qa_curated import gl_not_in_budget
        r = gl_not_in_budget(e.ctx)
        r.question, r.filters, r.label, r.qid = text, e.s.filter_text(), LABEL_COMPUTED, "engine"
        return r
    if _has(q, "data quality", "rejected", "rows rejected", "files loaded", "which files", "what files", "loaded files", "validation", "bad rows", "error rows"):
        rows = []
        for kind, rep in e.ws.reports.items():
            rows.append({"file": kind, "rows_in": rep.rows_in, "accepted": rep.n_accepted, "rejected": rep.n_rejected})
        t = pd.DataFrame(rows)
        return e.res(text, "Loaded files and how many rows were accepted or rejected (rejected rows are listed on the Data Quality tab with the reason and can be downloaded as CSV; nothing is dropped silently). "
                           + " ".join(w_ for r in e.ws.reports.values() for w_ in r.warnings[:2]), t)
    if _has(q, "filters", "settings", "what period", "which period", "threshold", "what is selected", "current selection", "fiscal year start"):
        s = e.s
        return e.res(text, f"Period {s.period:%b %Y}; fiscal year starts in month {s.fy_start_month}; materiality ₹{s.abs_threshold / 1e5:,.1f} Lacs or {s.pct_threshold:.0%}; comparison {s.comparison}; "
                           f"forecast method {s.method} (look-back {s.n_lookback} months). Filters: {s.filter_text()}.")
    if re.search(r"\b(what is|what s|whats|define|meaning of|explain|how is|how do you|how are|how does|how do we) ", q) or q.endswith(" mean"):
        for term in sorted(GLOSSARY, key=len, reverse=True):
            if _has(q, term) and not (sc.cc or sc.gl) :
                return e.res(text, GLOSSARY[term])
    return None


def _headcount(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if not _has(q, "headcount", "head count", "employees", "staff count", "number of staff", "manpower", "fte", "how many people", "people did we hire", "attrition", "hiring", "hired", "volume", "units", "cost per head", "cost per unit") or sc.gl:
        return None
    out = []
    hc, vol = getattr(e.ws, "headcount", None), getattr(e.ws, "volume", None)
    if _has(q, "volume", "units", "cost per unit"):
        if vol is None:
            return e.res(text, "No volume file is loaded. Upload one in Manage data to answer volume questions.")
        v = vol[(vol["period"] >= e.fy0) & (vol["period"] <= e.p)]
        ly = vol[(vol["period"] >= e.fy0 - pd.DateOffset(years=1)) & (vol["period"] <= e.p - pd.DateOffset(years=1))]
        return e.res(text, f"Units this fiscal year to {e.p:%b-%y}: {v['units'].sum():,.0f}" + (f" against {ly['units'].sum():,.0f} in the same months last year ({(v['units'].sum() / ly['units'].sum() - 1) * 100:+.1f}%)." if len(ly) and ly["units"].sum() else "."),
                     v.assign(period=v["period"].dt.strftime("%b-%y")))
    if hc is None:
        return e.res(text, "No headcount file is loaded. Upload one in Manage data to answer headcount questions.")
    d = hc[hc["period"] <= e.p]
    if sc.cc:
        d = d[d["cost_centre"].isin(sc.cc)]
    last = d[d["period"] == d["period"].max()]
    tbl = last[["cost_centre", "opening", "additions", "attrition", "closing"]].sort_values("closing", ascending=False)
    ytd = d[d["period"] >= e.fy0]
    return e.res(text, f"Closing headcount at {d['period'].max():%b-%y}: {int(last['closing'].sum()):,}. Year to date additions {int(ytd['additions'].sum()):,}, attrition {int(ytd['attrition'].sum()):,} "
                       f"(net {int(ytd['additions'].sum() - ytd['attrition'].sum()):+,}).", tbl)


def _forecast(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if not _has(q, "forecast", "fye", "full year estimate", "full-year estimate", "year end", "projected", "projection", "outlook", "will land", "will end", "end the year", "expected to finish", "run rate", "run-rate", "estimate for the year"):
        return None
    if _has(q, "next year", "fy+1", "fy 1"):
        return None
    m = e.m
    if m.fye_f is None:
        return e.res(text, f"The forecast is not available: {m.forecast_msg or 'it needs at least two months of actuals in the fiscal year.'}")
    f = m.fye_f
    if sc.cc:
        f = f[f["cost_centre"].isin(sc.cc)]
    if sc.gl:
        f = f[f["gl_code"].astype(str).isin([g[0] for g in sc.gl])]
    if sc.groups:
        f = f[f["account_group"].isin(sc.groups)]
    if f.empty:
        return None
    t = F.rollup_fye(f, []).iloc[0]
    word = "above" if t["fye_vs_budget_abs"] > 0 else "below"
    txt = (f"For {sc.label()}: the {m.settings.method} estimate puts the full year at {e.amt(t['fye'])} against a budget of {e.amt(t['fy_budget'])}, "
           f"{e.amt(abs(t['fye_vs_budget_abs']))} {word} budget ({e.pct(t['fye_vs_budget_pct'])}, {t['direction']}). Year to date actual is {e.amt(t['ytd_actual'])} and the remaining months are forecast at {e.amt(t['remaining_forecast'])}. "
           "This is an estimate, not a result.")
    if _has(q, "method", "methods", "accurate", "compare", "range"):
        from .views import v_forecast
        fv = v_forecast(e.ws, m, {"unit": "lacs"}, {"unit": "lacs", "blend_bad": False})
        tbl = pd.DataFrame(fv["methods"])[["method", "fye", "fy_budget", "fye_vs_budget_abs", "fye_vs_budget_pct", "direction"]]
        bt = pd.DataFrame(fv.get("backtest") or [])
        if len(bt):
            tbl = tbl.merge(bt[["method", "group_mape"]].rename(columns={"group_mape": "mape"}), on="method", how="left")
        txt += " The table shows every method with its back-test error (MAPE; lower is better)."
        return e.res(text, txt, tbl)
    by = "cost_centre" if not sc.cc or len(sc.cc) > 1 else "gl_name"
    g = F.rollup_fye(f, [by]).sort_values("fye_vs_budget_abs", ascending=False)
    return e.res(text, txt, g[[by, "ytd_actual", "remaining_forecast", "fye", "fy_budget", "fye_vs_budget_abs", "fye_vs_budget_pct", "direction"]].head(15))


def _fy1(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if not _has(q, "next year", "fy+1", "fy 1", "fy1", "proposed budget", "next year s budget", "scenario", "scenarios", "assumption", "assumptions", "inflation", "salary increment", "next fy"):
        return None
    b = e.ctx.build
    if b is None:
        return e.res(text, "The FY+1 build is not available yet; it needs the full-year forecast (at least two months of actuals).")
    L = b.lines
    if sc.cc:
        L = L[L["cost_centre"].isin(sc.cc)]
    if sc.gl:
        L = L[L["gl_code"].astype(str).isin([g[0] for g in sc.gl])]
    if sc.groups:
        L = L[L["account_group"].isin(sc.groups)]
    if _has(q, "scenario", "scenarios"):
        from . import scenarios as S
        cmp = S.compare(e.ctx.build_inputs, e.ws.scenarios, e.ws.driver_grid)
        tbl = pd.DataFrame(cmp) if not isinstance(cmp, pd.DataFrame) else cmp
        return e.res(text, f"Saved scenarios and their FY+1 results (active: {e.ws.active_scenario}). Change assumptions on the FY+1 tab to add more.", tbl)
    if _has(q, "assumption", "assumptions", "inflation", "salary increment", "growth rate") and not _has(q, "if inflation", "inflation is", "inflation higher"):
        a = e.ctx.assumptions
        if a is not None:
            return e.res(text, f"Active FY+1 assumptions (scenario {e.ws.active_scenario}): inflation {a.inflation * 100:.1f}%, salary increment {a.salary_increment * 100:.1f}%, revenue growth {a.revenue_growth * 100:.1f}%, volume growth {a.volume_growth * 100:.1f}%.")
    if L.empty:
        return None
    from .budget_build import rollup_build
    t = rollup_build(L, []).iloc[0]
    net = t["basis"] == "net result"
    txt = (f"FY+1 for {sc.label()}: {e.amt(t['fy1_annual'])} against {e.amt(t['cy_fye'])} full-year estimate this year ({e.pct(t['growth_vs_fye_pct'])}) and {e.amt(t['cy_budget'])} budget this year"
           f"{' (net result)' if net else ''}. The FY+1 base is this year's full-year estimate.")
    by = "account_group" if not sc.groups and not sc.cc else "cost_centre" if not sc.cc or len(sc.cc) > 1 else "gl_name"
    g = rollup_build(L, [by]).sort_values("growth_vs_fye_pct", ascending=False)
    return e.res(text, txt, g[[by, "ly_actual", "cy_budget", "cy_fye", "fy1_annual", "growth_vs_fye_pct"]].head(15))


def _dim(q: str, sc: Scope) -> str:
    if _has(q, "cost centre", "cost centres", "cost center", "cost centers", "department", "departments", "plant", "plants", "cc"):
        return "cost_centre"
    if _has(q, "account group", "account groups", "groups", "by group"):
        return "account_group"
    if _has(q, "month", "months"):
        return "period"
    if _has(q, "entity", "entities", "company", "companies"):
        return "entity"
    return "gl"


def _rank(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if not (_has(q, "top", "bottom", "largest", "biggest", "highest", "lowest", "smallest", "worst", "best", "most", "least", "rank", "ranking", "greatest", "leading", "biggest")
            or re.search(r"\bwhich (cost centre|cost center|line|gl|account|group|month|department|plant|expense|cost)", q)):
        return None
    if _has(q, "headcount", "staff"):
        return None
    dim = _dim(q, sc)
    n = 5
    mt = re.search(r"\b(?:top|bottom|first|last|worst|best)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", q) or re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:largest|biggest|worst|best|highest|lowest)", q)
    if mt:
        n = int(mt.group(1)) if mt.group(1).isdigit() else NUMW[mt.group(1)]
    elif re.search(r"\b(which|what)\b.*\b(is|has|was)\b", q) and not _has(q, "top", "bottom", "worst 3"):
        n = 1
    d = e.sel(sc, w)
    if d.empty:
        return e.res(text, f"No data for {sc.label()} in {w.label}.")
    keys = {"cost_centre": ["cost_centre"], "account_group": ["account_group"], "period": ["period"], "entity": ["entity"], "gl": ["gl_code", "gl_name", "cost_centre"]}[dim]
    t = e.by(d, keys, w)
    if dim == "period":
        t["period"] = pd.to_datetime(t["period"])
    adverse = _has(q, "adverse", "overspend", "overspent", "overrun", "overshoot", "worst", "over budget", "unfavourable", "unfavorable", "shortfall", "over spent")
    fav = _has(q, "favourable", "favorable", "best", "underspend", "underspent", "saving", "savings", "under budget", "ahead")
    low = _has(q, "lowest", "smallest", "least", "bottom")
    growth = _has(q, "growth", "growing", "increase", "grew", "yoy", "year on year")
    if growth and t["ly_actual"].notna().any():
        t["yoy_pct"] = np.where(t["ly_actual"].fillna(0) != 0, (t["actual"] - t["ly_actual"]) / t["ly_actual"].abs().replace(0, np.nan), np.nan)
        t = t.sort_values("yoy_pct", ascending=low)
        what = "year-on-year growth"
    elif adverse or fav or _has(q, "variance"):
        t = t.sort_values("fav_impact", ascending=not fav) if (adverse or fav) else t.assign(_k=t["fav_impact"].abs()).sort_values("_k", ascending=False).drop(columns="_k")
        what = "favourable variance" if fav else "adverse variance" if adverse else "variance size"
        if adverse:
            t = t[t["fav_impact"] < 0]
        if fav:
            t = t[t["fav_impact"] > 0]
    elif _has(q, "budget") and not _has(q, "actual"):
        t = t.assign(_k=t["budget"].abs()).sort_values("_k", ascending=low).drop(columns="_k")
        what = "budget"
    else:
        t = t.assign(_k=t["actual"].abs()).sort_values("_k", ascending=low).drop(columns="_k")
        what = "actual amount"
    if t.empty:
        return e.res(text, f"No {what.split()[0]} lines found for {sc.label()} in {w.label}.")
    top = t.head(n)
    if dim == "period":
        top = top.assign(period=top["period"].dt.strftime("%b-%y"))
    first = top.iloc[0]
    name = first["gl_name"] + f" ({first['cost_centre']})" if dim == "gl" else first[keys[0]]
    name = str(name)
    txt = (f"{'Top ' + str(len(top)) if len(top) > 1 else 'Answer'} by {what} for {sc.label()}, {w.label}. "
           f"{name}: budget {e.amt(first['budget'])}, actual {e.amt(first['actual'])}, variance {e.amt(first['variance_abs'], True)} ({e.pct(first['variance_pct'])}, {first['direction']}).")
    cols = [c for c in ["gl_code", "gl_name", "cost_centre", "account_group", "entity", "period", "budget", "actual", "ly_actual", "variance_abs", "variance_pct", "yoy_pct", "direction"] if c in top.columns]
    lab = "gl_name" if dim == "gl" else keys[0]
    chart = _bar_fig(top.assign(_v=top["variance_abs"] if (adverse or fav) else top["actual"]), lab, "_v", f"{what.capitalize()} · {w.label}",
                     _dir_colors(top["direction"]) if (adverse or fav) else None) if len(top) > 1 else None
    return e.res(text, txt, top[cols + (["fav_impact"] if False else [])], chart)


def _compare(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if not _has(q, "compare", "comparison", "versus", "vs", "difference between", "against each other", "or", "better than", "worse than"):
        return None
    items = [("cc", c) for c in sc.cc] + [("gl", g) for g in sc.gl] + [("grp", g) for g in zip(sc.groups, sc.groups)] if (len(sc.cc) + len(sc.gl) + len(sc.groups)) >= 2 else []
    if len(items) < 2:
        # two months?
        return None
    rows = []
    for kind, it in items[:6]:
        s2 = Scope(cc=[it] if kind == "cc" else [], gl=[it] if kind == "gl" else [], groups=[it[0]] if kind == "grp" else [])
        a = e.agg(e.sel(s2, w), w)
        rows.append({"item": it if kind == "cc" else it[1] if kind == "gl" else it[0], "budget": a["budget"], "actual": a["actual"], "ly_actual": a["ly"], "variance_abs": a["var"], "variance_pct": a["pct"], "direction": a["direction"]})
    t = pd.DataFrame(rows)
    worst = max(rows, key=lambda r: -(1 if r["direction"] == "Favourable" else -1 if r["direction"] == "Adverse" else 0) * 0 + (-r["variance_abs"] if r["direction"] == "Favourable" else r["variance_abs"]))
    parts = [f"{r['item']}: budget {e.amt(r['budget'])}, actual {e.amt(r['actual'])}, variance {e.amt(r['variance_abs'], True)} ({e.pct(r['variance_pct'])}, {r['direction']})" for r in rows]
    return e.res(text, f"Comparison for {w.label}. " + "; ".join(parts) + ".", t, _bar_fig(t, "item", "variance_abs", f"Variance · {w.label}", _dir_colors(t["direction"])))


def _trend(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if not _has(q, "trend", "monthly", "month by month", "each month", "by month", "over time", "month wise", "monthwise", "history", "pattern", "per month", "how has", "how have"):
        return None
    ww = Window(e.fy0, e.p, "fiscal year to date") if w.single or w.label.startswith("year to date") else w
    d = e.sel(sc, ww)
    if d.empty:
        return e.res(text, f"No data for {sc.label()}.")
    rows = []
    for per, g in d.groupby("period"):
        a = e.agg(g)
        rows.append({"period": f"{pd.Timestamp(per):%b-%y}", "budget": a["budget"], "actual": a["actual"], "ly_actual": a["ly"], "variance_abs": a["var"], "variance_pct": a["pct"], "direction": a["direction"]})
    t = pd.DataFrame(rows)
    adv = int((t["direction"] == "Adverse").sum())
    best, worst = t.loc[t["variance_abs"].idxmax()], t.loc[t["variance_abs"].idxmin()]
    import plotly.graph_objects as go
    fig = go.Figure()
    div, unit = _scale(pd.concat([t["budget"], t["actual"]]))
    fig.add_scatter(x=t["period"], y=t["budget"] / div, name="Budget", line=dict(dash="dash", color="#9aa3af"))
    fig.add_scatter(x=t["period"], y=t["actual"] / div, name="Actual", line=dict(color="#2379DF", width=3))
    if t["ly_actual"].notna().any():
        fig.add_scatter(x=t["period"], y=t["ly_actual"] / div, name="Last year", line=dict(color="#c3c9d2"))
    fig.update_layout(title=f"{sc.label()} · monthly ({unit})", height=330, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h"))
    net = e.agg(d)["net"]
    return e.res(text, f"{sc.label()}{' (net result)' if net else ''}, {ww.label}: adverse in {adv} of {len(t)} months. Largest positive gap to budget {e.amt(best['variance_abs'], True)} in {best['period']}, "
                       f"largest negative {e.amt(worst['variance_abs'], True)} in {worst['period']}. Variance = actual - budget; direction accounts for revenue vs cost.", t, fig)


def _count(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if not _has(q, "how many", "number of", "count of", "count"):
        return None
    y = e.m.ytd
    if sc.cc:
        y = y[y["cost_centre"].isin(sc.cc)]
    if sc.groups:
        y = y[y["account_group"].isin(sc.groups)]
    if _has(q, "material"):
        t = y[y["material"]]
        return e.res(text, f"{len(t)} of {len(y)} lines are material adverse variances year to date for {sc.label()}.", t[["cost_centre", "gl_code", "gl_name", "budget", "actual", "variance_abs", "variance_pct", "direction"]].head(50))
    if _has(q, "adverse", "overspent", "over budget"):
        t = y[y["direction"] == "Adverse"]
        return e.res(text, f"{len(t)} of {len(y)} lines are adverse year to date for {sc.label()}.", t[["cost_centre", "gl_code", "gl_name", "budget", "actual", "variance_abs", "variance_pct", "direction"]].head(50))
    if _has(q, "favourable", "favorable"):
        t = y[y["direction"] == "Favourable"]
        return e.res(text, f"{len(t)} of {len(y)} lines are favourable year to date for {sc.label()}.", t[["cost_centre", "gl_code", "gl_name", "budget", "actual", "variance_abs", "variance_pct", "direction"]].head(50))
    if _has(q, "persistent", "consecutive", "months in a row"):
        t = y[y["persistent_adverse"]]
        return e.res(text, f"{len(t)} line(s) have been adverse for three or more consecutive months for {sc.label()}.", t[["cost_centre", "gl_code", "gl_name", "variance_abs", "run_months"]].head(50))
    if _has(q, "cost centre", "cost centres", "cost center"):
        return e.res(text, f"There are {e.d['cost_centre'].nunique()} cost centres in the current selection: {', '.join(sorted(e.d['cost_centre'].unique()))}.")
    if _has(q, "gl", "lines", "gl codes", "accounts"):
        return e.res(text, f"There are {len(y)} GL lines ({e.d['gl_code'].nunique()} distinct GL codes) in the current selection.")
    return None


def _explain(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    if not _has(q, "why", "reason", "explain", "what happened", "what is driving", "what drives", "driver of", "drivers of", "behind", "caused", "cause", "contributing", "contributors", "breakdown", "break down", "drill", "composition", "made up"):
        return None
    if sc.empty():
        return None
    d = e.sel(sc, w if not w.single else Window(e.fy0, e.p, f"year to date to {e.p:%b-%y}"))
    ww = w if not w.single else Window(e.fy0, e.p, f"year to date to {e.p:%b-%y}")
    a = e.agg(d, ww)
    allv = e.agg(e.d[(e.d["period"] >= ww.start) & (e.d["period"] <= ww.end)], ww)
    lines = e.by(d, ["gl_name", "cost_centre"], ww).sort_values("fav_impact")
    months = [e.agg(g)["impact"] for _, g in d.groupby("period")]
    adv_m = sum(1 for v in months if v < -1)
    txt = (f"{sc.label()}, {ww.label}: budget {e.amt(a['budget'])}, actual {e.amt(a['actual'])}, variance {e.amt(a['var'], True)} ({e.pct(a['pct'])}, {a['direction']}). "
           f"It was adverse in {adv_m} of {len(months)} months. ")
    if a["ly"] is not None:
        txt += f"Last year the same period was {e.amt(a['ly'])}. "
    top = lines.head(3)
    if len(lines) > 1:
        txt += "Biggest contributors: " + "; ".join(f"{r.gl_name} ({r.cost_centre}) {e.amt(r.variance_abs, True)}" for r in top.itertuples()) + ". "
    txt += "The data shows size, pattern and where the variance sits; it does not record causes, so the reason needs input from the budget owner."
    return e.res(text, txt, lines.head(10)[["gl_name", "cost_centre", "budget", "actual", "variance_abs", "variance_pct", "direction"]])


def _lookup(e: Engine, text: str, q: str, sc: Scope, w: Window) -> QAResult | None:
    metric_words = _has(q, "budget", "actual", "actuals", "variance", "last year", "ly", "yoy", "year on year", "growth", "spent", "spend", "spending", "revenue", "sales", "cost", "costs", "expense", "expenses", "overspend", "underspend", "adverse", "favourable", "favorable", "how much", "what is", "what was", "show", "tell me", "status", "performance", "doing", "performing", "result")
    if sc.empty() and not _has(q, "total", "overall", "company", "everything", "net", "profit", "margin", "summary", "overview", "how are we", "how we doing", "how are we doing"):
        return None
    if not (metric_words or not sc.empty()):
        return None
    d = e.sel(sc, w)
    if d.empty:
        return e.res(text, f"There is no data for {sc.label()} in {w.label} under the current filters.")
    a = e.agg(d, w)
    if _has(q, "margin", "profit") and not sc.cc:
        tot = e.agg(e.sel(Scope(), w), w)
        rev = e.agg(e.sel(Scope(groups=["Revenue"]), w), w)
        if rev["actual"] and rev["budget"]:
            cost_b, cost_a = rev["budget"] - tot["budget"], rev["actual"] - tot["actual"]
            return e.res(text, f"{w.label}: net result {e.amt(tot['actual'])} actual vs {e.amt(tot['budget'])} budget ({e.amt(tot['var'], True)}). Net margin {tot['actual'] / rev['actual'] * 100:.1f}% of revenue against {tot['budget'] / rev['budget'] * 100:.1f}% budgeted.")
    if w.full_year:
        b_ = a["budget"]
        used = a["actual"]
        left = b_ - used
        rev = bool(len(d) and (d["fav_sign"] > 0).all())
        txt = (f"{sc.label()}, {w.label}: full-year budget {e.amt(b_)}; year to date {'actual' if not rev else 'achieved'} {e.amt(used)} "
               f"({used / b_ * 100:.0f}% of the budget); {'still to achieve' if rev else 'budget remaining'} {e.amt(left)}." if b_ else
               f"{sc.label()}, {w.label}: no full-year budget; year to date actual {e.amt(used)}.")
        return e.res(text, txt + " Ask for the forecast to see where the year is expected to land.")
    word = _has(q, "last year", "ly", "yoy", "year on year", "growth")
    bits = [f"budget {e.amt(a['budget'])}", f"actual {e.amt(a['actual'])}", f"variance {e.amt(a['var'], True)} ({e.pct(a['pct'])}, {a['direction']})"]
    if a["ly"] is not None:
        yoy = (a["actual"] - a["ly"]) / abs(a["ly"]) if a["ly"] else None
        bits.append(f"last year {e.amt(a['ly'])} (year-on-year {e.pct(yoy)})")
    elif word:
        bits.append("no last-year data for this selection")
    txt = f"{sc.label()}{' (net result: Revenue less costs)' if a['net'] else ''}, {w.label}: " + ", ".join(bits) + "."
    if w.full_year:
        txt += " Budget is the full-year budget; actual is year to date."
    sub = None
    bym = re.search(r"\b(?:by|per|across|for each|wise)\s+(cost centre|cost centres|cost center|gl|line|lines|account group|group|month|entity)", q) or re.search(r"\b(cost centre|month|gl|group)[ -]?wise", q)
    if bym:
        k = {"cost centre": "cost_centre", "cost centres": "cost_centre", "cost center": "cost_centre", "gl": "gl_name", "line": "gl_name", "lines": "gl_name", "account group": "account_group", "group": "account_group", "month": "period", "entity": "entity"}[bym.group(1)]
        sub = e.by(d, [k], w)
        if k == "period":
            sub["period"] = pd.to_datetime(sub["period"]).dt.strftime("%b-%y")
        sub = sub[[k, "budget", "actual", "ly_actual", "variance_abs", "variance_pct", "direction"]]
        return e.res(text, txt + f" The table splits it by {bym.group(1)}.", sub, _bar_fig(sub, k, "variance_abs", f"Variance by {bym.group(1)} · {w.label}", _dir_colors(sub["direction"])) if len(sub) > 1 else None)
    if len(d) > 1 and not w.single:
        keys = ["cost_centre"] if not sc.cc else ["gl_name"] if len(sc.cc) >= 1 and not sc.gl else ["cost_centre"]
        sub = e.by(d, keys, w)
        sub = sub.assign(_k=sub["fav_impact"].abs()).sort_values("_k", ascending=False).drop(columns="_k").head(10)
        sub = sub[[keys[0], "budget", "actual", "ly_actual", "variance_abs", "variance_pct", "direction"]]
    return e.res(text, txt, sub)
