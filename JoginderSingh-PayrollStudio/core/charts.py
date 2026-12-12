"""Plotly figure builders shared by the dashboard and (Phase 5) the HTML / PPT / PDF exports.

No Streamlit here. Plotly's JavaScript is served locally by Streamlit and will be
embedded inline in HTML exports, so no CDN is ever used.

Chart rules followed:
- One y-axis per chart. Different scales (rupees vs people) get separate charts.
- Series colours are fixed by position (navy, teal, amber, violet, slate);
  colour follows the series, never its rank. The palette was checked for
  colour-blind separation (all pairs >= 9.7 OKLab delta-E x100 under protan,
  deutan and tritan simulation).
- Amounts show Indian grouping in hover text; axes use the chosen unit
  (Rs, Lakhs, Crores).
- "not in file" months are gaps, never zeros.
"""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from core.fmt import money, scale

NAVY = "#14213D"
TEAL = "#0F766E"
AMBER = "#D97706"
VIOLET = "#7C3AED"
SLATE = "#94A3B8"
BG = "#F5F7FA"
INK = "#1E293B"
MUTED = "#64748B"
GRID = "#E2E8F0"
SERIES = [NAVY, TEAL, AMBER, VIOLET, SLATE]
FONT = "Segoe UI, Inter, -apple-system, Helvetica, Arial, sans-serif"

CONFIG = {"displaylogo": False, "responsive": True,
          "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d", "toggleSpikelines"],
          "toImageButtonOptions": {"format": "png", "scale": 2}}


def unit_title(unit: str) -> str:
    return {"Rs": "Rs", "Lakhs": "Rs lakhs", "Crores": "Rs crores"}[unit]


def base_layout(fig: go.Figure, title: str = "", height: int = 340, legend: bool = True) -> go.Figure:
    """Shared look: white plot, recessive grid, legend on top, system font."""
    n_series = len([t for t in fig.data if getattr(t, "showlegend", None) is not False])
    top = (34 if title else 12) + (52 if legend and n_series > 3 else 28 if legend else 16)
    fig.update_layout(
        title=dict(text=title, x=0, xanchor="left", y=1, yref="container", yanchor="top",
                   pad=dict(t=10, l=4), font=dict(size=15, color=NAVY)) if title else None,
        height=height, margin=dict(l=12, r=16, t=top, b=12),
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
        font=dict(family=FONT, size=12, color=INK),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, title=None,
                    font=dict(size=12, color=INK)),
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=GRID, font=dict(family=FONT, color=INK, size=12)),
        bargap=0.32, bargroupgap=0.06,
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickfont=dict(color=MUTED), ticks="", automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=True, zerolinecolor="#CBD5E1", linecolor=GRID, automargin=True,
                     tickfont=dict(color=MUTED), title_font=dict(color=MUTED, size=12))
    return fig


def _bar_marker(color: str) -> dict:
    return dict(color=color, cornerradius=4, line=dict(width=0))


def amount_trend(periods: Sequence[str], series: dict[str, Sequence[float]], unit: str,
                 title: str = "") -> go.Figure:
    """Grouped monthly bars for up to five amount series (label -> values in rupees)."""
    fig = go.Figure()
    for i, (label, vals) in enumerate(series.items()):
        v = np.asarray(vals, dtype=float)
        fig.add_bar(
            x=list(periods), y=[scale(x, unit) for x in v], name=label, marker=_bar_marker(SERIES[i % 5]),
            customdata=[money(x) for x in v],
            hovertemplate="%{x} · " + label + "<br><b>%{customdata}</b><extra></extra>",
        )
    fig.update_yaxes(title_text=unit_title(unit), tickformat=",.2f" if unit != "Rs" else ",.0f")
    return base_layout(fig, title, legend=len(series) > 1)


def line_trend(periods: Sequence[str], values: Sequence[float], name: str, title: str = "",
               color: str = NAVY, integer: bool = True, unit: Optional[str] = None) -> go.Figure:
    """Single series line with markers (headcount, average per head)."""
    v = np.asarray(values, dtype=float)
    shown = v if unit is None else np.array([scale(x, unit) for x in v])
    hover = [("" if np.isnan(x) else (f"{int(x):,}" if integer else money(x))) for x in v]
    fig = go.Figure(go.Scatter(
        x=list(periods), y=shown, mode="lines+markers", name=name, connectgaps=False,
        line=dict(color=color, width=2), marker=dict(size=8, color=color, line=dict(color="#FFFFFF", width=2)),
        customdata=hover, hovertemplate="%{x} · " + name + "<br><b>%{customdata}</b><extra></extra>",
    ))
    fig.update_yaxes(title_text=name if unit is None else unit_title(unit), rangemode="tozero",
                     tickformat=",d" if integer else ",.2f")
    return base_layout(fig, title, legend=False)


def joiners_leavers(periods: Sequence[str], joiners: Sequence[float], leavers: Sequence[float],
                    title: str = "") -> go.Figure:
    """Joiners above the axis, leavers below (people; one axis)."""
    j = np.asarray(joiners, dtype=float)
    lv = np.asarray(leavers, dtype=float)
    fig = go.Figure()
    fig.add_bar(x=list(periods), y=j, name="Joiners", marker=_bar_marker(TEAL),
                hovertemplate="%{x} · Joiners<br><b>%{y:,}</b><extra></extra>")
    fig.add_bar(x=list(periods), y=-lv, name="Leavers", marker=_bar_marker(AMBER),
                customdata=lv, hovertemplate="%{x} · Leavers<br><b>%{customdata:,}</b><extra></extra>")
    fig.update_layout(barmode="relative")
    top = int(max(np.nanmax(j) if len(j) else 0, np.nanmax(lv) if len(lv) else 0, 1))
    step = max(1, int(np.ceil(top / 4)))
    ticks = list(range(-step * 4, step * 4 + 1, step))
    fig.update_yaxes(title_text="People",tickvals=ticks, ticktext=[f"{abs(t):,}" for t in ticks],
                     range=[-step * 4.4, step * 4.4])
    return base_layout(fig, title)


def movement_waterfall(opening: int, joiners: int, leavers: int, closing: int,
                       prev_label: str, cur_label: str, title: str = "") -> go.Figure:
    """Opening headcount + joiners - leavers = closing."""
    fig = go.Figure(go.Waterfall(
        x=[f"Opening ({prev_label})", "Joiners", "Leavers", f"Closing ({cur_label})"],
        measure=["absolute", "relative", "relative", "total"],
        y=[opening, joiners, -leavers, closing],
        text=[f"{opening:,}", f"+{joiners:,}" if joiners else "0", f"-{leavers:,}" if leavers else "0",
              f"{closing:,}"], textposition="outside",
        textfont=dict(color=INK),
        connector=dict(line=dict(color=GRID, width=1)),
        increasing=dict(marker=dict(color=TEAL)), decreasing=dict(marker=dict(color=AMBER)),
        totals=dict(marker=dict(color=NAVY)),
        hovertemplate="%{x}<br><b>%{text}</b><extra></extra>",
    ))
    top = max(opening, closing, opening + joiners) * 1.15 + 1
    fig.update_yaxes(title_text="People", range=[0, top], tickformat=",d")
    return base_layout(fig, title, legend=False)


def hbar(labels: Sequence[str], amounts: Sequence[float], unit: str, title: str = "",
         color: str = NAVY, extra: Optional[Sequence[str]] = None, height: Optional[int] = None) -> go.Figure:
    """Horizontal bars, largest on top, with value labels (amount and share)."""
    a = np.asarray(amounts, dtype=float)
    total = np.nansum(a)
    texts = [f"{money(x, unit)} · {x / total:.0%}" if total else money(x, unit) for x in a]
    hover = [money(x) + (f"<br>{e}" if extra else "") for x, e in zip(a, extra or [""] * len(a))]
    fig = go.Figure(go.Bar(
        y=list(labels)[::-1], x=[scale(x, unit) for x in a][::-1], orientation="h",
        marker=_bar_marker(color), text=texts[::-1], textposition="outside", cliponaxis=False,
        textfont=dict(color=INK, size=11), customdata=hover[::-1],
        hovertemplate="%{y}<br><b>%{customdata}</b><extra></extra>",
    ))
    top = max((scale(x, unit) for x in a if np.isfinite(x)), default=0)
    fig.update_xaxes(title_text=unit_title(unit), showgrid=True, gridcolor=GRID,
                     tickformat=",.2f" if unit != "Rs" else ",.0f",
                     range=[0, top * 1.6] if top > 0 else None)  # room for the outside labels
    fig.update_yaxes(showgrid=False, automargin=True, tickfont=dict(color=INK))
    fig.update_layout(bargap=0.28)
    return base_layout(fig, title, height=height or max(240, 34 * len(a) + 130), legend=False)


def bridge_waterfall(start_label: str, start: float, steps: Sequence[tuple[str, float]], end_label: str,
                     end: float, unit: str, title: str = "") -> go.Figure:
    """Amount bridge: start total, signed steps, end total (increase teal, decrease amber)."""
    labels = [start_label] + [s[0] for s in steps] + [end_label]
    vals = [start] + [s[1] for s in steps] + [end]
    measure = ["absolute"] + ["relative"] * len(steps) + ["total"]
    text = [money(start, unit)] + [("+" if v > 0 else "-" if v < 0 else "") + money(abs(v), unit)
                                   for _, v in steps] + [money(end, unit)]
    fig = go.Figure(go.Waterfall(
        x=labels, measure=measure, y=[scale(v, unit) for v in vals], text=text, textposition="outside",
        textfont=dict(color=INK, size=11), cliponaxis=False,
        connector=dict(line=dict(color=GRID, width=1)),
        increasing=dict(marker=dict(color=TEAL)), decreasing=dict(marker=dict(color=AMBER)),
        totals=dict(marker=dict(color=NAVY)),
        customdata=[money(v) for v in vals], hovertemplate="%{x}<br><b>%{customdata}</b><extra></extra>",
    ))
    running = np.cumsum([start] + [s[1] for s in steps])
    levels = np.concatenate([[0.0], running, [end]])  # every bar edge
    lo, hi = float(np.min(levels[1:])), float(np.max(levels[1:]))
    top = max(hi, start, end)
    span = top - min(lo, start, end)
    tick = ",.2f" if unit != "Rs" else ",.0f"
    if lo > 0 and span < 0.25 * top:
        # steps are small next to the totals: zoom the axis to the steps (said on the chart)
        floor = max(0.0, min(lo, start, end) - span * 0.8)
        rng = [scale(floor, unit), scale(top + span * 0.35, unit)]
        fig.add_annotation(xref="paper", yref="paper", x=0, y=1.0, yanchor="bottom", showarrow=False,
                           text=f"Axis starts at {money(floor, unit)}, not zero, so the steps are visible",
                           font=dict(size=11, color=MUTED))
    else:
        low = min(0.0, lo)
        pad = (top - low) * 0.15 or 1
        rng = [scale(low - (pad if low < 0 else 0), unit), scale(top + pad, unit)]
    fig.update_yaxes(title_text=unit_title(unit), tickformat=tick, range=rng)
    fig.update_xaxes(tickangle=-20 if len(labels) > 6 else 0)
    return base_layout(fig, title, height=440, legend=False)


def change_bars(labels: Sequence[str], changes: Sequence[float], unit: str, title: str = "",
                extra: Optional[Sequence[str]] = None) -> go.Figure:
    """Diverging horizontal bars: increases teal (right), decreases amber (left), zero line neutral."""
    c = np.asarray(changes, dtype=float)
    colors = [TEAL if v >= 0 else AMBER for v in c]
    text = [("+" if v > 0 else "-" if v < 0 else "") + money(abs(v), unit) for v in c]
    hover = [("+" if v > 0 else "-" if v < 0 else "") + money(abs(v)) + (f"<br>{e}" if extra else "")
             for v, e in zip(c, extra or [""] * len(c))]
    fig = go.Figure(go.Bar(
        y=list(labels)[::-1], x=[scale(v, unit) for v in c][::-1], orientation="h",
        marker=dict(color=colors[::-1], cornerradius=4), text=text[::-1], textposition="outside",
        cliponaxis=False, textfont=dict(color=INK, size=11), customdata=hover[::-1],
        hovertemplate="%{y}<br><b>%{customdata}</b><extra></extra>",
    ))
    m = max((abs(scale(v, unit)) for v in c if np.isfinite(v)), default=0) or 1
    fig.update_xaxes(title_text=f"Change, {unit_title(unit)}", showgrid=True, gridcolor=GRID,
                     zeroline=True, zerolinecolor="#94A3B8", zerolinewidth=1.5,
                     tickformat=",.2f" if unit != "Rs" else ",.0f", range=[-m * 2.3, m * 2.3])
    fig.update_yaxes(showgrid=False, automargin=True, tickfont=dict(color=INK))
    return base_layout(fig, title, height=max(240, 32 * len(c) + 130), legend=False)


def paired_bars(labels: Sequence[str], a: Sequence[float], b: Sequence[float], name_a: str, name_b: str,
                unit: str, title: str = "") -> go.Figure:
    """Horizontal A vs B bars per line item (A navy, B teal); 'not in file' items show no bar."""
    fig = go.Figure()
    for vals, name, color in ((a, name_a, NAVY), (b, name_b, TEAL)):
        v = np.asarray(vals, dtype=float)
        fig.add_bar(y=list(labels)[::-1], x=[scale(x, unit) for x in v][::-1], orientation="h", name=name,
                    marker=_bar_marker(color), customdata=[money(x) for x in v][::-1],
                    hovertemplate="%{y} · " + name + "<br><b>%{customdata}</b><extra></extra>")
    fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.08)
    fig.update_xaxes(title_text=unit_title(unit), showgrid=True, gridcolor=GRID,
                     tickformat=",.2f" if unit != "Rs" else ",.0f")
    fig.update_yaxes(showgrid=False, automargin=True, tickfont=dict(color=INK))
    return base_layout(fig, title, height=max(260, 46 * len(labels) + 130))


def multi_line(periods: Sequence[str], series: dict[str, Sequence[float]], unit: Optional[str], title: str = "",
               integer: bool = False, pct_axis: bool = False) -> go.Figure:
    """Up to five lines on one axis; colours follow series order (fixed, never by rank)."""
    fig = go.Figure()
    for i, (name, vals) in enumerate(series.items()):
        v = np.asarray(vals, dtype=float)
        if pct_axis:
            shown, hover = v * 100, [("" if np.isnan(x) else f"{x * 100:+.1f}%") for x in v]
        elif unit is None:
            shown, hover = v, [("" if np.isnan(x) else (f"{x:,.0f}" if integer else f"{x:,.1f}")) for x in v]
        else:
            shown, hover = np.array([scale(x, unit) for x in v]), [money(x) for x in v]
        color = SERIES[i % len(SERIES)]
        fig.add_scatter(x=list(periods), y=shown, mode="lines+markers", name=name, connectgaps=False,
                        line=dict(color=color, width=2),
                        marker=dict(size=8, color=color, line=dict(color="#FFFFFF", width=2)),
                        customdata=hover, hovertemplate="%{x} · " + name + "<br><b>%{customdata}</b><extra></extra>")
    if pct_axis:
        fig.update_yaxes(title_text="Change vs previous, %", ticksuffix="%", zeroline=True,
                         zerolinecolor="#94A3B8")
    elif unit is None:
        fig.update_yaxes(rangemode="tozero", tickformat=",d" if integer else ",.1f")
    else:
        fig.update_yaxes(title_text=unit_title(unit), rangemode="tozero",
                         tickformat=",.2f" if unit != "Rs" else ",.0f")
    return base_layout(fig, title, legend=len(series) > 1)


def count_bars(labels: Sequence[str], counts: Sequence[float], title: str = "", color: str = NAVY,
               axis: str = "People", horizontal: bool = False) -> go.Figure:
    """Simple bars of counts (people, revisions) with value labels."""
    c = [0 if pd.isna(x) else int(x) for x in counts]
    if horizontal:
        fig = go.Figure(go.Bar(y=list(labels)[::-1], x=c[::-1], orientation="h", marker=_bar_marker(color),
                               text=[f"{x:,}" for x in c][::-1], textposition="outside", cliponaxis=False,
                               textfont=dict(color=INK), hovertemplate="%{y}<br><b>%{x:,}</b><extra></extra>"))
        fig.update_xaxes(title_text=axis, tickformat=",d", range=[0, max(c + [1]) * 1.25])
        fig.update_yaxes(showgrid=False, automargin=True, tickfont=dict(color=INK))
        return base_layout(fig, title, height=max(220, 36 * len(c) + 120), legend=False)
    fig = go.Figure(go.Bar(x=list(labels), y=c, marker=_bar_marker(color), text=[f"{x:,}" if x else "" for x in c],
                           textposition="outside", cliponaxis=False, textfont=dict(color=INK),
                           hovertemplate="%{x}<br><b>%{y:,}</b><extra></extra>"))
    fig.update_yaxes(title_text=axis, tickformat=",d", range=[0, max(c + [1]) * 1.25])
    return base_layout(fig, title, legend=False)


def presence_heatmap(matrix: pd.DataFrame, row_labels: Sequence[str], title: str = "") -> go.Figure:
    """Field x month grid: present (teal) / not in file (light grey)."""
    z = matrix.astype(int).to_numpy()
    hover = np.where(z == 1, "in file", "not in file")
    fig = go.Figure(go.Heatmap(
        z=z, x=list(matrix.columns), y=list(row_labels), colorscale=[[0, "#E2E8F0"], [1, TEAL]],
        zmin=0, zmax=1, showscale=False, xgap=2, ygap=2, customdata=hover,
        hovertemplate="%{y} · %{x}<br><b>%{customdata}</b><extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=INK, size=11))
    fig.update_xaxes(side="top", showgrid=False, tickangle=-45)
    base_layout(fig, title, height=max(280, 18 * len(row_labels) + 140), legend=False)
    fig.update_layout(margin=dict(t=120 if title else 70))  # month labels sit above the grid
    return fig


def count_heatmap(matrix: pd.DataFrame, title: str = "") -> go.Figure:
    """Check x month exception counts on a single-hue (amber) light-to-dark scale."""
    z = matrix.to_numpy(dtype=float)
    text = np.where(z > 0, z.astype(int).astype(str), "")
    fig = go.Figure(go.Heatmap(
        z=z, x=list(matrix.columns), y=list(matrix.index),
        colorscale=[[0, "#FFFFFF"], [0.0001, "#FEF3C7"], [0.5, "#F59E0B"], [1, "#92400E"]],
        showscale=False, xgap=2, ygap=2, text=text, texttemplate="%{text}",
        textfont=dict(color=INK, size=11),
        hovertemplate="%{y} · %{x}<br><b>%{z:,}</b> exception(s)<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True, tickfont=dict(color=INK))
    fig.update_xaxes(side="top", showgrid=False, tickangle=-45)
    base_layout(fig, title, height=max(240, 30 * len(matrix.index) + 150), legend=False)
    fig.update_layout(margin=dict(t=120 if title else 70))
    return fig


def severity_bars(counts: pd.DataFrame, title: str = "") -> go.Figure:
    """Exceptions by check, stacked by severity (status colours, always with a labelled legend)."""
    colors = {"error": "#B91C1C", "warning": AMBER, "info": SLATE}
    fig = go.Figure()
    for sev in ["error", "warning", "info"]:
        sub = counts[counts["severity"] == sev]
        if sub.empty:
            continue
        fig.add_bar(y=sub["check"], x=sub["count"], orientation="h", name=sev.capitalize(),
                    marker=_bar_marker(colors[sev]),
                    hovertemplate="%{y}<br><b>%{x:,}</b> " + sev + "(s)<extra></extra>")
    fig.update_layout(barmode="stack")
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True, tickfont=dict(color=INK))
    fig.update_xaxes(title_text="Exceptions", showgrid=True, gridcolor=GRID, tickformat=",d")
    n = counts["check"].nunique()
    return base_layout(fig, title, height=max(220, 34 * n + 110))
