"""Plotly figure builders (presentation only; all numbers arrive pre-computed)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .format import ADV, FAV, ONT, fmt_amount, palette

_LAYOUT = dict(height=380, margin=dict(l=10, r=10, t=50, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
               legend=dict(orientation="h", y=-0.15), hovermode="closest")
_NEUTRAL = ["#4C78A8", "#9AA3AF", "#B07AA1", "#59A14F"]


def _fig(title: str, **kw) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(title=dict(text=title, font=dict(size=14), x=0, xanchor="left"), **{**_LAYOUT, **kw})
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.2)")
    return fig


_ORDER = {"Revenue": 0, "COGS": 1, "OpEx": 2, "Other": 3}


def _zoom(fig: go.Figure, levels: list[float]) -> None:
    """Zoom the value axis around the bars so small variances are visible (noted in the title)."""
    lo, hi = min(levels), max(levels)
    pad = max((hi - lo) * 0.35, abs(hi) * 0.01, 1.0)
    fig.update_yaxes(range=[lo - pad, hi + pad], tickformat="~s")


def waterfall_budget_actual(by_group: pd.DataFrame, budget_net: float, actual_net: float, colourblind: bool = False,
                            number_mode: str = "indian") -> go.Figure:
    """Budget -> Actual by account group on a net-result basis (Revenue less costs)."""
    pal = palette(colourblind)
    g = by_group.assign(_o=by_group["account_group"].map(_ORDER).fillna(9)).sort_values("_o")
    x = ["Budget"] + g["account_group"].tolist() + ["Actual"]
    y = [budget_net] + g["fav_impact"].tolist() + [actual_net]
    levels, run = [budget_net], budget_net
    for v in g["fav_impact"]:
        run += v
        levels.append(run)
    levels.append(actual_net)
    fig = _fig("Budget to Actual by account group (axis zoomed, not from zero)")
    fig.add_trace(go.Waterfall(x=x, y=y, measure=["absolute"] + ["relative"] * len(g) + ["total"],
                               text=[fmt_amount(v, number_mode) if i in (0, len(y) - 1) else f"{v:+,.0f}" if abs(v) < 1e3 else
                                     ("+" if v > 0 else "-") + fmt_amount(abs(v), number_mode) for i, v in enumerate(y)],
                               textposition="outside", cliponaxis=False,
                               increasing=dict(marker=dict(color=pal[FAV])), decreasing=dict(marker=dict(color=pal[ADV])),
                               totals=dict(marker=dict(color=pal[ONT])), connector=dict(line=dict(color="rgba(128,128,128,0.4)")),
                               hovertemplate="%{x}: %{y:,.0f}<extra></extra>"))
    _zoom(fig, levels)
    return fig


def bridge_ly_budget_actual(ly_net: float, budget_net: float, actual_net: float, colourblind: bool = False,
                            number_mode: str = "indian") -> go.Figure:
    pal = palette(colourblind)
    fig = _fig("LY Actual to CY Budget to CY Actual (axis zoomed)")
    y = [ly_net, budget_net - ly_net, budget_net, actual_net - budget_net, actual_net]
    lab = [fmt_amount(ly_net, number_mode), ("+" if y[1] >= 0 else "-") + fmt_amount(abs(y[1]), number_mode), fmt_amount(budget_net, number_mode),
           ("+" if y[3] >= 0 else "-") + fmt_amount(abs(y[3]), number_mode), fmt_amount(actual_net, number_mode)]
    fig.add_trace(go.Waterfall(x=["LY Actual", "Budget change", "CY Budget", "Variance", "CY Actual"], y=y,
                               measure=["absolute", "relative", "total", "relative", "total"], text=lab, textposition="outside", cliponaxis=False,
                               increasing=dict(marker=dict(color=pal[FAV])), decreasing=dict(marker=dict(color=pal[ADV])),
                               totals=dict(marker=dict(color=pal[ONT])), hovertemplate="%{x}: %{y:,.0f}<extra></extra>"))
    _zoom(fig, [ly_net, budget_net, actual_net])
    return fig


def diverging(df: pd.DataFrame, label: str, impact_col: str = "fav_impact", title: str = "", colourblind: bool = False,
              top: int = 25, number_mode: str = "indian") -> go.Figure:
    """Adverse extends right (red), favourable left (green). Bars are profit-impact magnitudes."""
    pal = palette(colourblind)
    d = df.copy()
    d["_x"] = -d[impact_col]
    d = d.reindex(d["_x"].abs().sort_values(ascending=False).index).head(top).sort_values("_x")
    colours = np.where(d["_x"] > 0, pal[ADV], pal[FAV])
    fig = _fig(title or "Variance by item (adverse right, favourable left)", height=max(300, 24 * len(d) + 90))
    fig.add_trace(go.Bar(y=d[label].astype(str), x=d["_x"], orientation="h", marker_color=colours,
                         text=[fmt_amount(abs(v), number_mode) for v in d["_x"]], textposition="outside",
                         hovertemplate="%{y}<br>%{customdata}<extra></extra>",
                         customdata=[("Adverse " if v > 0 else "Favourable ") + fmt_amount(abs(v), number_mode) for v in d["_x"]]))
    fig.add_vline(x=0, line_color="rgba(128,128,128,0.6)")
    fig.update_yaxes(autorange=True, gridcolor="rgba(0,0,0,0)")
    return fig


def pareto(df: pd.DataFrame, label: str, colourblind: bool = False, top: int = 20) -> go.Figure:
    pal = palette(colourblind)
    d = df[df["adverse_amt"] > 0].sort_values("adverse_amt", ascending=False).head(top)
    fig = _fig("Pareto of adverse variance (bars) and cumulative share (line)")
    fig.add_trace(go.Bar(x=d[label].astype(str), y=d["adverse_amt"], marker_color=pal[ADV], name="Adverse variance"))
    fig.add_trace(go.Scatter(x=d[label].astype(str), y=d["cum_share"], yaxis="y2", mode="lines+markers", name="Cumulative share",
                             line=dict(color=_NEUTRAL[0])))
    fig.update_layout(yaxis2=dict(overlaying="y", side="right", range=[0, 1.05], tickformat=".0%", showgrid=False))
    return fig


def grouped_three(df: pd.DataFrame, label: str, colourblind: bool = False, top: int = 15) -> go.Figure:
    d = df.reindex(df["actual"].abs().sort_values(ascending=False).index).head(top)
    fig = _fig("Budget, Actual and Last Year")
    for col, name, colr in (("budget", "Budget", _NEUTRAL[1]), ("actual", "Actual", _NEUTRAL[0]), ("ly_actual", "Last year", _NEUTRAL[2])):
        fig.add_trace(go.Bar(x=d[label].astype(str), y=d[col], name=name, marker_color=colr))
    fig.update_layout(barmode="group")
    return fig


def trend_lines(ps: pd.DataFrame, title: str = "Monthly trend") -> go.Figure:
    fig = _fig(title)
    for col, name, colr, dash in (("budget", "Budget", _NEUTRAL[1], "dot"), ("actual", "Actual", _NEUTRAL[0], "solid"), ("ly_actual", "Last year", _NEUTRAL[2], "dash")):
        if col in ps and ps[col].notna().any():
            d = ps.dropna(subset=[col])
            if col == "actual":
                d = d[d["actual"].notna()]
            fig.add_trace(go.Scatter(x=d["period"], y=d[col], name=name, mode="lines+markers", line=dict(color=colr, dash=dash)))
    return fig


def ytd_area(ps: pd.DataFrame, fy_start_month: int) -> go.Figure:
    d = ps.copy()
    d["fy"] = d["period"].map(lambda p: p.year if p.month >= fy_start_month else p.year - 1)
    cur = d[d["fy"] == d["fy"].max()].sort_values("period")
    fig = _fig("Cumulative YTD (current fiscal year)")
    for col, name, colr in (("budget", "Budget", _NEUTRAL[1]), ("actual", "Actual", _NEUTRAL[0])):
        x = cur if col == "budget" else cur[cur["actual"].notna()]
        fig.add_trace(go.Scatter(x=x["period"], y=x[col].cumsum(), name=name, fill="tozeroy" if col == "actual" else None, mode="lines",
                                 line=dict(color=colr), opacity=0.9))
    return fig


def yoy_overlay(ps: pd.DataFrame, fy_start_month: int) -> go.Figure:
    """CY vs LY by fiscal-month position (same axis)."""
    d = ps.copy()
    d["pos"] = (d["period"].dt.month - fy_start_month) % 12 + 1
    d["lab"] = d["period"].dt.strftime("%b")
    fig = _fig("Current year versus last year, by fiscal month")
    dd = d.sort_values("pos")
    fig.add_trace(go.Scatter(x=dd["lab"], y=dd["actual"], name="CY Actual", mode="lines+markers", line=dict(color=_NEUTRAL[0])))
    if "ly_actual" in dd and dd["ly_actual"].notna().any():
        fig.add_trace(go.Scatter(x=dd["lab"], y=dd["ly_actual"], name="LY Actual", mode="lines+markers", line=dict(color=_NEUTRAL[2], dash="dash")))
    return fig


def projection(actual: pd.DataFrame, forecast: pd.DataFrame, budget: pd.DataFrame, method: str) -> go.Figure:
    """Actual (solid) then projection (dashed, labelled ESTIMATE) against budget."""
    fig = _fig(f"Monthly outlook (forecast is an ESTIMATE, method: {method})")
    fig.add_trace(go.Scatter(x=budget["period"], y=budget["v"], name="Budget", mode="lines", line=dict(color=_NEUTRAL[1], dash="dot")))
    fig.add_trace(go.Scatter(x=actual["period"], y=actual["v"], name="Actual", mode="lines+markers", line=dict(color=_NEUTRAL[0])))
    if len(forecast) and len(actual):
        f = pd.concat([actual.tail(1), forecast])
        fig.add_trace(go.Scatter(x=f["period"], y=f["v"], name="Forecast (estimate)", mode="lines+markers", line=dict(color=_NEUTRAL[0], dash="dash")))
    return fig


def method_bars(df: pd.DataFrame, col: str, title: str, pct: bool = False) -> go.Figure:
    fig = _fig(title, height=300)
    fig.add_trace(go.Bar(x=df["method"], y=df[col], marker_color=_NEUTRAL[0],
                         text=[f"{v:.1%}" if pct else fmt_amount(v) for v in df[col]], textposition="outside"))
    if pct:
        fig.update_yaxes(tickformat=".0%")
    return fig


def scenario_bars(cmp: pd.DataFrame) -> go.Figure:
    fig = _fig("FY+1 by scenario", height=320)
    for g, c in zip(("Revenue", "COGS", "OpEx", "Other"), _NEUTRAL):
        if g in cmp:
            fig.add_trace(go.Bar(x=cmp["scenario"], y=cmp[g], name=g, marker_color=c))
    fig.update_layout(barmode="group")
    return fig
