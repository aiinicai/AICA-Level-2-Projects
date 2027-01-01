"""Layer 1 of the AI analyst: curated questions answered by deterministic pandas (no network, no LLM).

Each handler is a pure function (QACtx) -> QAResult(text, table, optional chart).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Callable

import numpy as np
import pandas as pd

from .budget_build import BuildInputs, BuildResult, rollup_build, run_build
from .drivers import Assumptions
from .format import ADV, FAV, NumberMode, fmt_amount, fmt_pct
from .pipeline import Model
from .variance import KEY, run_lengths

LABEL_COMPUTED = "computed"
LABEL_AI = "AI-assisted"


@dataclass
class QACtx:
    model: Model
    number_mode: NumberMode = "indian"
    build_inputs: BuildInputs | None = None
    assumptions: Assumptions | None = None
    grid: pd.DataFrame | None = None
    build: BuildResult | None = None

    def amt(self, x: float) -> str:
        return fmt_amount(x, self.number_mode)

    @property
    def period(self) -> pd.Timestamp:
        return self.model.settings.period

    @property
    def p(self) -> str:
        return f"{self.period:%b-%y}"


@dataclass
class QAResult:
    question: str
    text: str
    table: pd.DataFrame = field(default_factory=pd.DataFrame)
    chart: object | None = None
    label: str = LABEL_COMPUTED
    filters: str = ""
    qid: str = ""
    verified: bool = True
    check: str = ""


# --------------------------------------------------------------------------- helpers
def _line(df: pd.DataFrame, extra: list[str] | None = None) -> pd.DataFrame:
    cols = ["cost_centre", "gl_code", "gl_name", "account_group", "budget", "actual", "variance_abs", "variance_pct", "direction"]
    return df[cols + (extra or [])].reset_index(drop=True)


def _bar(df: pd.DataFrame, x: str, y: str, title: str, color: str = "#C0392B"):
    import plotly.graph_objects as go

    fig = go.Figure(go.Bar(x=df[x], y=df[y], marker_color=color))
    fig.update_layout(title=title, height=320, margin=dict(l=10, r=10, t=40, b=10))
    return fig


def _need_fye(ctx: QACtx, q: str) -> QAResult | None:
    if ctx.model.fye is None:
        return QAResult(q, ctx.model.forecast_msg or "Forecast is unavailable.", label=LABEL_COMPUTED)
    return None


def _need_build(ctx: QACtx, q: str) -> QAResult | None:
    if ctx.build is None:
        return QAResult(q, "The FY+1 build has not been created yet. Open the FY+1 Budget Build tab first "
                           "(it needs the forecast and driver assignment).", label=LABEL_COMPUTED)
    return None


# --------------------------------------------------------------------------- Variance
def top_adverse(ctx: QACtx) -> QAResult:
    q = "Top 5 adverse variances this month"
    t = ctx.model.mtd
    a = t[t["fav_impact"] < 0].sort_values("fav_impact").head(5)
    if a.empty:
        return QAResult(q, f"No adverse variances in {ctx.p}.")
    tot = float((-t.loc[t["fav_impact"] < 0, "fav_impact"]).sum())
    top = float((-a["fav_impact"]).sum())
    txt = (f"In {ctx.p} the five largest adverse variances total {ctx.amt(top)}, "
           f"{top / tot:.0%} of all adverse variance ({ctx.amt(tot)}). Largest: {a.iloc[0]['gl_name']} ({a.iloc[0]['cost_centre']}) "
           f"at {ctx.amt(abs(a.iloc[0]['fav_impact']))}.")
    return QAResult(q, txt, _line(a, ["share_of_adverse"]), _bar(a, "gl_name", "adverse_amt", q))


def top_favourable(ctx: QACtx) -> QAResult:
    q = "Top 5 favourable variances this month"
    t = ctx.model.mtd
    f = t[t["fav_impact"] > 0].sort_values("fav_impact", ascending=False).head(5)
    if f.empty:
        return QAResult(q, f"No favourable variances in {ctx.p}.")
    f = f.assign(favourable_amt=f["fav_impact"])
    txt = (f"In {ctx.p} the five largest favourable variances total {ctx.amt(float(f['fav_impact'].sum()))}. "
           f"Largest: {f.iloc[0]['gl_name']} ({f.iloc[0]['cost_centre']}) at {ctx.amt(float(f.iloc[0]['fav_impact']))}.")
    return QAResult(q, txt, _line(f), _bar(f, "gl_name", "favourable_amt", q, "#2E8B57"))


def cc_largest_adverse_ytd(ctx: QACtx) -> QAResult:
    q = "Which cost centre has the largest adverse variance YTD?"
    y = ctx.model.ytd
    g = y.groupby("cost_centre", as_index=False).agg(adverse_variance=("adverse_amt", "sum"), lines_adverse=("adverse_amt", lambda s: int((s > 0).sum())))
    g = g.sort_values("adverse_variance", ascending=False)
    if g.empty or g.iloc[0]["adverse_variance"] <= 0:
        return QAResult(q, "No cost centre has an adverse variance YTD.")
    r = g.iloc[0]
    txt = f"{r['cost_centre']} has the largest YTD adverse variance: {ctx.amt(r['adverse_variance'])} across {int(r['lines_adverse'])} adverse line(s) (gross of offsetting favourable lines)."
    return QAResult(q, txt, g, _bar(g.head(10), "cost_centre", "adverse_variance", q))


def persistent_overspend(ctx: QACtx) -> QAResult:
    q = "Which GL lines have overspent for 3+ consecutive months?"
    y = ctx.model.ytd
    p = y[y["persistent_adverse"]].sort_values("run_months", ascending=False)
    if p.empty:
        return QAResult(q, "No GL line has been adverse for 3 or more consecutive months.")
    txt = f"{len(p)} line(s) have been adverse for 3+ consecutive months up to {ctx.p}; the longest run is {int(p['run_months'].max())} months."
    return QAResult(q, txt, _line(p, ["run_months"]))


def top3_share(ctx: QACtx) -> QAResult:
    q = "What % of total adverse variance comes from the top 3 lines?"
    t = ctx.model.ytd
    a = t[t["adverse_amt"] > 0].sort_values("adverse_amt", ascending=False)
    if a.empty:
        return QAResult(q, "There is no adverse variance YTD.")
    top = a.head(3)
    share = float(top["adverse_amt"].sum() / a["adverse_amt"].sum())
    txt = (f"YTD, the top 3 adverse lines account for {share:.1%} of total adverse variance "
           f"({ctx.amt(float(top['adverse_amt'].sum()))} of {ctx.amt(float(a['adverse_amt'].sum()))}).")
    return QAResult(q, txt, _line(top, ["share_of_adverse", "cum_share"]))


def sign_flips(ctx: QACtx) -> QAResult:
    q = "Which lines are adverse this month but favourable YTD, and vice versa?"
    m = ctx.model.mtd[["cost_centre", "gl_code", "gl_name", "direction", "fav_impact"]].rename(columns={"direction": "mtd_direction", "fav_impact": "mtd_impact"})
    y = ctx.model.ytd[["cost_centre", "gl_code", "direction", "fav_impact"]].rename(columns={"direction": "ytd_direction", "fav_impact": "ytd_impact"})
    j = m.merge(y, on=["cost_centre", "gl_code"])
    f = j[((j["mtd_direction"] == ADV) & (j["ytd_direction"] == FAV)) | ((j["mtd_direction"] == FAV) & (j["ytd_direction"] == ADV))]
    if f.empty:
        return QAResult(q, "No line has opposite directions for the month and YTD.")
    a1 = int(((f["mtd_direction"] == ADV)).sum())
    return QAResult(q, f"{len(f)} line(s) differ: {a1} adverse in the month but favourable YTD, {len(f) - a1} favourable in the month but adverse YTD.", f.reset_index(drop=True))


def material_lines(ctx: QACtx) -> QAResult:
    q = "Show every line breaching the materiality threshold"
    s = ctx.model.settings
    y = ctx.model.ytd
    mm = y[y["material"]].sort_values("fav_impact")
    n_mtd = int(ctx.model.mtd["material"].sum()) if len(ctx.model.mtd) else 0
    txt = (f"{len(mm)} line(s) are material YTD (adverse and |variance| >= {ctx.amt(s.abs_threshold)} or >= {s.pct_threshold:.0%}); "
           f"{n_mtd} are material in {ctx.p}.")
    return QAResult(q, txt, _line(mm) if len(mm) else pd.DataFrame())


def net_variance(ctx: QACtx) -> QAResult:
    q = "Is the net variance favourable or adverse, and by how much?"
    rows = []
    for mode in ("MTD", "YTD"):
        r = ctx.model.rollup("total", mode)
        if len(r):
            x = r.iloc[0]
            rows.append(dict(period=mode, basis=x["basis"], budget=x["budget"], actual=x["actual"], variance_abs=x["variance_abs"],
                             variance_pct=x["variance_pct"], direction=x["direction"]))
    if not rows:
        return QAResult(q, "No data for the selected period.")
    t = pd.DataFrame(rows)
    y = t[t["period"] == "YTD"].iloc[0] if (t["period"] == "YTD").any() else t.iloc[0]
    txt = (f"YTD net variance is {y['direction']}: {ctx.amt(abs(y['variance_abs']))} ({fmt_pct(y['variance_pct'])}) on a {y['basis']} basis "
           f"(Revenue less costs where groups are mixed).")
    return QAResult(q, txt, t)


# --------------------------------------------------------------------------- Trend & YoY
def month_vs_ly(ctx: QACtx) -> QAResult:
    q = "How does this month compare with the same month last year?"
    if not ctx.model.has_ly:
        return QAResult(q, "No last-year file was supplied, so year-on-year comparison is unavailable.")
    r = ctx.model.rollup("account_group", "MTD")
    t = r[["account_group", "actual_lfl", "ly_actual", "yoy_abs", "yoy_pct", "yoy_direction"]]
    tot = ctx.model.rollup("total", "MTD").iloc[0]
    txt = f"{ctx.p} versus {(ctx.period - pd.DateOffset(years=1)):%b-%y}: net result {ctx.amt(tot['actual_lfl'])} (like-for-like lines with LY data) against {ctx.amt(tot['ly_actual'])} ({fmt_pct(tot['yoy_pct'])}, {tot['yoy_direction']})."
    return QAResult(q, txt, t.reset_index(drop=True))


def cost_faster_than_revenue(ctx: QACtx) -> QAResult:
    q = "Which costs are growing faster than revenue?"
    if not ctx.model.has_ly:
        return QAResult(q, "No last-year file was supplied, so growth cannot be computed.")
    y = ctx.model.ytd
    rev = y[y["account_group"] == "Revenue"]
    if rev.empty or not rev["ly_actual"].fillna(0).sum():
        return QAResult(q, "No revenue base last year, so revenue growth is not meaningful.")
    g = float(rev["actual_lfl"].sum() / rev["ly_actual"].sum() - 1)
    c = y[(y["account_group"] != "Revenue") & y["yoy_pct"].notna() & (y["yoy_pct"] > g)].sort_values("yoy_pct", ascending=False)
    txt = f"YTD revenue grew {fmt_pct(g)} year on year; {len(c)} cost line(s) grew faster."
    return QAResult(q, txt, c[["cost_centre", "gl_code", "gl_name", "account_group", "ly_actual", "actual", "yoy_abs", "yoy_pct"]].reset_index(drop=True))


def worsening_trend(ctx: QACtx) -> QAResult:
    q = "Which lines show a worsening trend over the last 3 months?"
    m = ctx.model.monthly_f
    last3 = sorted(m.loc[(m["period"] <= ctx.period) & m["actual"].notna(), "period"].unique())[-3:]
    if len(last3) < 3:
        return QAResult(q, "Fewer than 3 months of actuals, so a trend cannot be assessed.")
    d = m[m["period"].isin(last3)].copy()
    d["impact"] = d["fav_sign"] * (d["actual"].fillna(0) - d["budget"])
    p = d.pivot_table(index=[*KEY, "gl_name", "account_group"], columns="period", values="impact", aggfunc="sum").reset_index()
    a, b, c = last3
    w = p[(p[b] < p[a]) & (p[c] < p[b]) & (p[c] < 0)].copy()
    w.columns = [f"{x:%b-%y}" if isinstance(x, pd.Timestamp) else x for x in w.columns]
    w = w.sort_values(f"{c:%b-%y}")
    txt = f"{len(w)} line(s) got worse in each of the last 3 months (favourable impact falling and adverse in {c:%b-%y})."
    return QAResult(q, txt, w.drop(columns=["entity"]).reset_index(drop=True))


def yoy_by_group(ctx: QACtx) -> QAResult:
    q = "YTD YoY growth by account group"
    if not ctx.model.has_ly:
        return QAResult(q, "No last-year file was supplied, so year-on-year growth is unavailable.")
    r = ctx.model.rollup("account_group", "YTD")
    t = r[["account_group", "ly_actual", "actual_lfl", "yoy_abs", "yoy_pct", "yoy_direction"]].reset_index(drop=True)
    parts = [f"{x.account_group} {fmt_pct(x.yoy_pct)} ({x.yoy_direction})" for x in t.itertuples()]
    return QAResult(q, "YTD year-on-year growth: " + "; ".join(parts) + ".", t)


# --------------------------------------------------------------------------- Forecast
def projected_variance(ctx: QACtx) -> QAResult:
    q = "What is the projected full-year variance?"
    if (r := _need_fye(ctx, q)):
        return r
    from .forecast import rollup_fye

    t = rollup_fye(ctx.model.fye_f, ["account_group"])
    tot = rollup_fye(ctx.model.fye_f, []).iloc[0]
    txt = (f"ESTIMATE ({ctx.model.settings.method}): full-year estimate {ctx.amt(tot['fye'])} against budget {ctx.amt(tot['fy_budget'])}, "
           f"a {tot['direction']} variance of {ctx.amt(abs(tot['fye_vs_budget_abs']))} ({fmt_pct(tot['fye_vs_budget_pct'])}) on a {tot['basis']} basis.")
    return QAResult(q, txt, t[["account_group", "ytd_actual", "remaining_forecast", "fye", "fy_budget", "fye_vs_budget_abs", "fye_vs_budget_pct", "direction"]])


def cc_overshoot(ctx: QACtx) -> QAResult:
    q = "Which cost centres will overshoot their full-year budget?"
    if (r := _need_fye(ctx, q)):
        return r
    f = ctx.model.fye_f
    c = f[f["account_group"] != "Revenue"].groupby("cost_centre", as_index=False)[["ytd_actual", "fye", "fy_budget"]].sum()
    c["overshoot"] = c["fye"] - c["fy_budget"]
    c["overshoot_pct"] = np.where(c["fy_budget"] != 0, c["overshoot"] / c["fy_budget"], np.nan)
    o = c[c["overshoot"] > 0].sort_values("overshoot", ascending=False)
    txt = f"ESTIMATE ({ctx.model.settings.method}): {len(o)} cost centre(s) are projected to exceed their full-year cost budget (cost lines only)."
    return QAResult(q, txt, o.reset_index(drop=True))


def headroom(ctx: QACtx) -> QAResult:
    q = "How much budget headroom is left for the rest of the year?"
    if (r := _need_fye(ctx, q)):
        return r
    f = ctx.model.fye_f
    c = f[f["account_group"] != "Revenue"].groupby("cost_centre", as_index=False)[["fy_budget", "ytd_actual", "remaining_forecast"]].sum()
    c["unspent_budget"] = c["fy_budget"] - c["ytd_actual"]
    c["headroom_after_forecast"] = c["unspent_budget"] - c["remaining_forecast"]
    tot_u, tot_h = float(c["unspent_budget"].sum()), float(c["headroom_after_forecast"].sum())
    txt = (f"Cost budget not yet spent is {ctx.amt(tot_u)}. After the {ctx.model.settings.method} forecast for remaining months (estimate), "
           f"headroom is {ctx.amt(tot_h)} ({'positive' if tot_h >= 0 else 'negative: projected overshoot'}).")
    return QAResult(q, txt, c)


def best_method(ctx: QACtx) -> QAResult:
    q = "Which forecast method has been most accurate on our data?"
    bt = ctx.model.backtest
    if bt is None:
        return QAResult(q, ctx.model.backtest_msg or ctx.model.forecast_msg or "Back-test unavailable.")
    b = bt.sort_values("line_mape").iloc[0]
    txt = (f"On a back-test over the last 3 actual months, {b['method']} had the lowest line-level MAPE ({b['line_mape']:.1%}). "
           f"Lower MAPE means closer to what actually happened; it is a guide, not a guarantee.")
    return QAResult(q, txt, bt.drop(columns="best"), _bar(bt, "method", "line_mape", "Back-test MAPE by method", "#1F6FB5"))


# --------------------------------------------------------------------------- Next-year budget
def fy1_vs_fye(ctx: QACtx) -> QAResult:
    q = "How does the FY+1 budget compare with CY FYE?"
    if (r := _need_build(ctx, q)):
        return r
    g = rollup_build(ctx.build.lines, ["account_group"])
    t = rollup_build(ctx.build.lines, []).iloc[0]
    txt = f"FY+1 net result {ctx.amt(t['fy1_annual'])} versus CY FYE {ctx.amt(t['cy_fye'])} ({fmt_pct(t['growth_vs_fye_pct'])}), built from CY FYE as the base."
    return QAResult(q, txt, g[["account_group", "ly_actual", "cy_budget", "cy_fye", "fy1_annual", "growth_vs_fye_pct"]])


def fy1_growth_drivers(ctx: QACtx) -> QAResult:
    q = "Which lines grow the most next year, and which driver causes it?"
    if (r := _need_build(ctx, q)):
        return r
    l = ctx.build.lines
    t = l[l["filled"]].sort_values("growth_vs_fye_abs", ascending=False).head(10)
    cols = ["cost_centre", "gl_code", "gl_name", "account_group", "driver", "cy_fye", "fy1_annual", "growth_vs_fye_abs", "growth_vs_fye_pct", "formula"]
    return QAResult(q, f"The largest FY+1 increases over CY FYE are shown with the driver that produces each.", t[cols].reset_index(drop=True))


def inflation_sensitivity(ctx: QACtx) -> QAResult:
    q = "What happens to total cost if inflation is 2% higher?"
    if (r := _need_build(ctx, q)) or ctx.build_inputs is None or ctx.assumptions is None:
        return r or QAResult(q, "Build inputs are unavailable.")
    base = ctx.build.lines
    hi = run_build(ctx.build_inputs, ctx.assumptions.with_(inflation=ctx.assumptions.inflation + 0.02), ctx.grid).lines
    cost = lambda d: float(d.loc[d["account_group"] != "Revenue", "fy1_annual"].sum())  # noqa: E731
    b, h = cost(base), cost(hi)
    m = base[[*KEY, "gl_name", "driver", "fy1_annual"]].merge(hi[[*KEY, "fy1_annual"]], on=KEY, suffixes=("", "_inflation_plus_2pt"))
    m["change"] = m["fy1_annual_inflation_plus_2pt"] - m["fy1_annual"]
    m = m[m["change"].abs() > 0.005].sort_values("change", ascending=False)
    txt = (f"With inflation {ctx.assumptions.inflation + 0.02:.1%} instead of {ctx.assumptions.inflation:.1%}, total FY+1 cost moves from "
           f"{ctx.amt(b)} to {ctx.amt(h)}, an increase of {ctx.amt(h - b)} ({(h - b) / b:+.1%}) across {len(m)} inflation-sensitive line(s).")
    return QAResult(q, txt, m.drop(columns=["entity"]).reset_index(drop=True))


def zero_based_unfilled(ctx: QACtx) -> QAResult:
    q = "Which lines are still zero-based and unfilled?"
    if (r := _need_build(ctx, q)):
        return r
    l = ctx.build.lines
    z = l[(l["driver"] == "ZERO_BASED") & (~l["filled"])]
    return QAResult(q, f"{len(z)} ZERO_BASED line(s) have no figure entered yet.", z[["cost_centre", "gl_code", "gl_name", "account_group", "cy_fye"]].reset_index(drop=True))


# --------------------------------------------------------------------------- Data quality
def gl_not_in_budget(ctx: QACtx) -> QAResult:
    q = "Which GL codes exist in actuals but not in budget?"
    m = ctx.model.monthly
    g = m.groupby(KEY, as_index=False).agg(gl_name=("gl_name", "first"), budget_total=("budget", "sum"), actual_total=("actual", lambda s: s.sum(min_count=1)))
    no_bud = g[(g["budget_total"] == 0) & (g["actual_total"].fillna(0) != 0)]
    return QAResult(q, f"{len(no_bud)} line(s) have actuals but no budget (they show as 'n/m' variance and can create phantom variances).",
                    no_bud.drop(columns=["entity"]).reset_index(drop=True))


def dup_zero(ctx: QACtx) -> QAResult:
    q = "Are there duplicate or zero-budget lines?"
    m = ctx.model.monthly
    g = m.groupby(KEY, as_index=False).agg(gl_name=("gl_name", "first"), fy_budget=("budget", "sum"))
    z = g[g["fy_budget"] == 0]
    dup = int(m.duplicated([*KEY, "period"]).sum())
    return QAResult(q, f"{len(z)} line(s) have a zero full-year budget. After validation there are {dup} duplicate (period, cost centre, GL) keys "
                       "(duplicates in the raw files are aggregated at load and reported on the Data Quality tab).", z.drop(columns=["entity"]).reset_index(drop=True))


# --------------------------------------------------------------------------- registry & router
@dataclass(frozen=True)
class Question:
    qid: str
    theme: str
    label: str
    keywords: tuple[str, ...]
    fn: Callable[[QACtx], QAResult]


QUESTIONS: list[Question] = [
    Question("top_adv", "Variance", "Top 5 adverse variances this month", ("top 5 adverse", "biggest adverse", "largest adverse variances", "worst variances", "adverse variances this month", "top adverse"), top_adverse),
    Question("top_fav", "Variance", "Top 5 favourable variances this month", ("top 5 favourable", "top 5 favorable", "best variances", "largest favourable", "favourable variances this month"), top_favourable),
    Question("cc_adv", "Variance", "Which cost centre has the largest adverse variance YTD?", ("cost centre largest adverse", "which cost centre", "worst cost centre", "cost center adverse ytd"), cc_largest_adverse_ytd),
    Question("persist", "Variance", "Which GL lines have overspent for 3+ consecutive months?", ("consecutive months", "overspent for 3", "persistent overspend", "sustained overspend", "3 months in a row"), persistent_overspend),
    Question("top3", "Variance", "What % of total adverse variance comes from the top 3 lines?", ("top 3 lines", "share of adverse variance", "pareto", "concentration of adverse"), top3_share),
    Question("flips", "Variance", "Which lines are adverse this month but favourable YTD, and vice versa?", ("adverse this month but favourable", "favourable ytd", "vice versa", "reversal"), sign_flips),
    Question("material", "Variance", "Show every line breaching the materiality threshold", ("materiality", "material lines", "breaching threshold", "breach"), material_lines),
    Question("net", "Variance", "Is the net variance favourable or adverse, and by how much?", ("net variance", "overall variance", "total variance", "net favourable"), net_variance),
    Question("mom_ly", "Trend & YoY", "How does this month compare with the same month last year?", ("same month last year", "versus last year", "vs last year", "month compare last year", "compared to last year"), month_vs_ly),
    Question("faster", "Trend & YoY", "Which costs are growing faster than revenue?", ("growing faster than revenue", "faster than revenue", "cost growth vs revenue"), cost_faster_than_revenue),
    Question("worsen", "Trend & YoY", "Which lines show a worsening trend over the last 3 months?", ("worsening trend", "getting worse", "deteriorating", "worsening"), worsening_trend),
    Question("yoy_grp", "Trend & YoY", "YTD YoY growth by account group", ("yoy growth", "year on year", "year-on-year", "growth by account group", "yoy by group"), yoy_by_group),
    Question("proj_var", "Forecast", "What is the projected full-year variance?", ("projected full year", "full year variance", "full-year estimate", "fye variance", "projected variance", "where will we land"), projected_variance),
    Question("overshoot", "Forecast", "Which cost centres will overshoot their full-year budget?", ("overshoot", "exceed full year budget", "will overspend", "over budget by year end"), cc_overshoot),
    Question("headroom", "Forecast", "How much budget headroom is left for the rest of the year?", ("headroom", "budget left", "remaining budget", "unspent budget"), headroom),
    Question("method", "Forecast", "Which forecast method has been most accurate on our data?", ("forecast method accurate", "most accurate method", "back-test", "backtest", "mape", "which method"), best_method),
    Question("fy1_cmp", "Next-year budget", "How does the FY+1 budget compare with CY FYE?", ("fy+1 budget compare", "next year budget compare", "next year vs", "fy+1 vs fye", "next year budget"), fy1_vs_fye),
    Question("fy1_grow", "Next-year budget", "Which lines grow the most next year, and which driver causes it?", ("grow the most next year", "largest increase next year", "which driver", "biggest increases next year"), fy1_growth_drivers),
    Question("infl", "Next-year budget", "What happens to total cost if inflation is 2% higher?", ("inflation 2% higher", "inflation higher", "if inflation", "inflation sensitivity", "inflation increases"), inflation_sensitivity),
    Question("zero", "Next-year budget", "Which lines are still zero-based and unfilled?", ("zero-based", "zero based", "unfilled", "blank lines"), zero_based_unfilled),
    Question("gl_nb", "Data quality", "Which GL codes exist in actuals but not in budget?", ("actuals but not in budget", "gl codes not in budget", "missing from budget", "phantom variance"), gl_not_in_budget),
    Question("dupzero", "Data quality", "Are there duplicate or zero-budget lines?", ("duplicate", "zero-budget", "zero budget"), dup_zero),
]
BY_ID = {q.qid: q for q in QUESTIONS}
ROUTE_THRESHOLD = 0.62


def themes() -> dict[str, list[Question]]:
    out: dict[str, list[Question]] = {}
    for q in QUESTIONS:
        out.setdefault(q.theme, []).append(q)
    return out


def _norm(s: str) -> str:
    return " ".join("".join(ch if ch.isalnum() or ch in "+%- " else " " for ch in s.lower()).split())


def route(question: str) -> tuple[Question | None, float]:
    """Lightweight keyword + similarity scoring: curated question or None (-> free-form LLM)."""
    qn = _norm(question)
    if not qn:
        return None, 0.0
    best: tuple[Question | None, float] = (None, 0.0)
    for q in QUESTIONS:
        sim = SequenceMatcher(None, qn, _norm(q.label)).ratio()
        hit = max((len(_norm(k).split()) for k in q.keywords if _norm(k) in qn), default=0)
        kw = min(1.0, 0.45 + 0.2 * hit) if hit else 0.0
        score = max(sim, kw)
        if score > best[1]:
            best = (q, score)
    return (best[0], best[1]) if best[1] >= ROUTE_THRESHOLD else (None, best[1])


def answer(ctx: QACtx, q: Question) -> QAResult:
    res = q.fn(ctx)
    res.qid = q.qid
    res.filters = ctx.model.settings.filter_text()
    res.label = LABEL_COMPUTED
    return res
