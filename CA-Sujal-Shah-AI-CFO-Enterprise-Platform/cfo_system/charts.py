"""Plotly chart helpers with one consistent look."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .config import COLORS

S = COLORS["series"]


def _lab(df):
    """Datetime index -> 'Oct-26' labels so month-end ticks read correctly."""
    d = df.copy()
    if isinstance(d.index, pd.DatetimeIndex):
        d.index = d.index.strftime("%b-%y")
    return d


def _base(fig: go.Figure, title: str = "", height: int = 340, legend: bool = True) -> go.Figure:
    fig.update_layout(template="plotly_white", title=dict(text=title, x=0.01, font=dict(size=15)),
                      height=height, margin=dict(l=10, r=10, t=45, b=10), showlegend=legend,
                      legend=dict(orientation="h", y=-0.18), font=dict(size=12),
                      hoverlabel=dict(font_size=12))
    fig.update_yaxes(tickformat=",.0f", gridcolor="#E3E8EF")
    return fig


def bars(df: pd.DataFrame, cols: list[str], title="", height=340, barmode="group", colors=None) -> go.Figure:
    df = _lab(df)
    fig = go.Figure()
    for i, c in enumerate(cols):
        fig.add_bar(x=df.index, y=df[c], name=c, marker_color=(colors or S)[i % len(S)])
    fig.update_layout(barmode=barmode)
    return _base(fig, title, height)


def lines(df: pd.DataFrame, cols: list[str], title="", height=340, fmt=",.0f", suffix="") -> go.Figure:
    df = _lab(df)
    fig = go.Figure()
    for i, c in enumerate(cols):
        fig.add_scatter(x=df.index, y=df[c], name=c, mode="lines+markers", line=dict(color=S[i % len(S)], width=2.5))
    fig = _base(fig, title, height)
    fig.update_yaxes(tickformat=fmt, ticksuffix=suffix)
    return fig


def actual_vs_budget(df: pd.DataFrame, actual: str, budget: str | None, title="", height=340) -> go.Figure:
    df = _lab(df)
    fig = go.Figure()
    fig.add_bar(x=df.index, y=df[actual], name="Actual", marker_color=COLORS["primary"])
    if budget and budget in df:
        fig.add_scatter(x=df.index, y=df[budget], name="Budget", mode="lines+markers",
                        line=dict(color=COLORS["accent"], width=2.5, dash="dot"))
    return _base(fig, title, height)


def waterfall(labels: list[str], values: list[float], title="", height=380, total_label: str | None = None,
              start_label: str | None = None, start_value: float | None = None) -> go.Figure:
    x, y, measure = [], [], []
    if start_label is not None:
        x.append(start_label); y.append(start_value); measure.append("absolute")
    x += labels; y += values; measure += ["relative"] * len(values)
    if total_label:
        x.append(total_label); y.append(0); measure.append("total")
    run, texts = 0.0, []
    for yy, mm in zip(y, measure):
        run = yy if mm == "absolute" else run + yy if mm == "relative" else run
        texts.append(f"{run:,.0f}" if mm != "relative" else f"{yy:+,.0f}")
    fig = go.Figure(go.Waterfall(x=x, y=y, measure=measure, text=texts, connector=dict(line=dict(color="#B0B8C4")),
                                 increasing=dict(marker=dict(color=COLORS["good"])),
                                 decreasing=dict(marker=dict(color=COLORS["bad"])),
                                 totals=dict(marker=dict(color=COLORS["primary"])), texttemplate="%{text}",
                                 textposition="outside"))
    fig = _base(fig, title, height, legend=False)
    fig.update_xaxes(tickangle=-25)
    return fig


def hbar(labels, values, title="", height=340, color=None, signed=False) -> go.Figure:
    cols = [(COLORS["good"] if v >= 0 else COLORS["bad"]) for v in values] if signed else (color or COLORS["primary"])
    fig = go.Figure(go.Bar(y=labels, x=values, orientation="h", marker_color=cols, texttemplate="%{x:,.0f}"))
    fig = _base(fig, title, height, legend=False)
    fig.update_yaxes(autorange="reversed", tickformat=None)
    fig.update_xaxes(tickformat=",.0f", gridcolor="#E3E8EF")
    return fig


def donut(labels, values, title="", height=320) -> go.Figure:
    fig = go.Figure(go.Pie(labels=labels, values=values, hole=0.55, marker=dict(colors=S), textinfo="label+percent"))
    return _base(fig, title, height, legend=False)


def bucket_bar(summary: pd.DataFrame, title="", height=320, color=None) -> go.Figure:
    pal = ["#2E8B57", "#9DC3E6", "#E69F00", "#E67E22", "#C0392B", "#7B241C"]
    fig = go.Figure(go.Bar(x=summary.index, y=summary["Amount"], marker_color=color or pal[:len(summary)],
                           text=[f"{p:.0f}%" for p in summary["% of total"]], textposition="outside"))
    return _base(fig, title, height, legend=False)


def forecast_chart(hist: pd.Series, fc: pd.DataFrame, title="", height=360) -> go.Figure:
    fmt_ = lambda ix: [d.strftime("%b-%y") for d in ix]
    fig = go.Figure()
    fig.add_scatter(x=fmt_(hist.index), y=hist.values, name="Actual", mode="lines+markers", line=dict(color=COLORS["primary"], width=2.5))
    if len(fc):
        fig.add_scatter(x=fmt_(fc.index), y=fc["Upper"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=fmt_(fc.index), y=fc["Lower"], fill="tonexty", fillcolor="rgba(230,159,0,0.18)", mode="lines", line=dict(width=0),
                        name="80% range", hoverinfo="skip")
        fx = fmt_([hist.index[-1]] + list(fc.index))
        fy = [hist.values[-1]] + list(fc["Forecast"])
        fig.add_scatter(x=fx, y=fy, name="Projection", mode="lines+markers", line=dict(color=COLORS["accent"], width=2.5, dash="dash"))
    return _base(fig, title, height)
