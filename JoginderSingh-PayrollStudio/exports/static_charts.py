"""Static (PNG) charts for the PDF report, drawn with matplotlib (no browser, no internet).

Same rules as the on-screen Plotly charts: one value axis per chart, fixed
series colours (navy, teal, amber, violet, slate), increases teal and decreases
amber, Indian digit grouping, and gaps - not zeros - where a column was not in
the file.
"""

from __future__ import annotations

import io
from typing import Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

from core.charts import AMBER, GRID, INK, MUTED, NAVY, SERIES, TEAL, unit_title  # noqa: E402
from core.fmt import group_indian, money, scale  # noqa: E402

_FONTS = {f.name for f in font_manager.fontManager.ttflist}
FONT = next((f for f in ("Segoe UI", "Calibri", "Arial", "DejaVu Sans") if f in _FONTS), "DejaVu Sans")
DPI = 200


def _style() -> None:
    plt.rcParams.update({
        "font.family": FONT, "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.titlesize": 11, "axes.titleweight": "bold",
        "axes.titlecolor": NAVY, "axes.titlelocation": "left", "axes.titlepad": 10,
        "legend.frameon": False, "legend.fontsize": 8.5, "svg.fonttype": "none",
    })


def _tick(unit: Optional[str]):
    def f(x, _pos):
        if unit in (None, "Rs"):
            s = group_indian(str(int(round(abs(x)))))
            return f"-{s}" if x < 0 else s
        return f"{x:,.2f}"
    return FuncFormatter(f)


def _axes(ax, value_axis: str = "y") -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0)
    ax.set_axisbelow(True)
    ax.grid(axis=value_axis, color=GRID, linewidth=0.8)


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def _signed(v: float, unit: str) -> str:
    return ("+" if v > 0 else "-" if v < 0 else "") + money(abs(v), unit)


# ------------------------------------------------------------------ charts

def waterfall(levels: Sequence[tuple[str, float, float, str]], floor: float, unit: str, title: str,
              amounts: Sequence[float], size=(10.5, 4.2)) -> bytes:
    """Bridge: (label, bottom, top, kind) bars; ``amounts`` are the signed values shown as labels."""
    _style()
    fig, ax = plt.subplots(figsize=size)
    colors = {"total": NAVY, "up": TEAL, "down": AMBER}
    xs = np.arange(len(levels))
    top_all = max(t for _, _, t, _ in levels)
    for i, ((label, bottom, top, kind), amt) in enumerate(zip(levels, amounts)):
        lo = max(bottom, floor) if kind == "total" else bottom
        ax.bar(i, scale(top - lo, unit), bottom=scale(lo, unit), color=colors[kind], width=0.62, zorder=3)
        txt = money(amt, unit) if kind == "total" else _signed(amt, unit)
        ax.text(i, scale(top, unit) + scale(top_all - floor, unit) * 0.02, txt, ha="center", va="bottom",
                fontsize=8, color=INK)
        if i < len(levels) - 1:  # connector
            nxt_level = top if kind in ("total", "up") else bottom
            ax.plot([i + 0.31, i + 0.69], [scale(nxt_level, unit)] * 2, color="#CBD5E1", linewidth=0.8, zorder=2)
    ax.set_xticks(xs, [lv[0] for lv in levels], rotation=20 if len(levels) > 6 else 0,
                  ha="right" if len(levels) > 6 else "center")
    ax.set_ylim(scale(floor, unit), scale(top_all + (top_all - floor) * 0.12, unit))
    ax.yaxis.set_major_formatter(_tick(unit))
    ax.set_ylabel(unit_title(unit))
    _axes(ax)
    ax.set_title(title)
    if floor > 0:
        ax.text(0, 1.0, f"Axis starts at {money(floor, unit)}, not zero, so the steps are visible",
                transform=ax.transAxes, fontsize=7.5, color=MUTED, va="bottom")
    return _png(fig)


def paired_hbar(labels: Sequence[str], a: Sequence[float], b: Sequence[float], name_a: str, name_b: str,
                unit: str, title: str, size: Optional[tuple] = None) -> bytes:
    """A (navy) vs B (teal) per line item; 'not in file' items show no bar."""
    _style()
    n = len(labels)
    fig, ax = plt.subplots(figsize=size or (10.5, max(2.4, 0.42 * n + 1.1)))
    y = np.arange(n)[::-1]
    h = 0.36
    va = np.array([scale(x, unit) for x in a], dtype=float)
    vb = np.array([scale(x, unit) for x in b], dtype=float)
    ax.barh(y + h / 2, np.nan_to_num(va), height=h, color=NAVY, label=name_a, zorder=3)
    ax.barh(y - h / 2, np.nan_to_num(vb), height=h, color=TEAL, label=name_b, zorder=3)
    ax.set_yticks(y, list(labels))
    ax.tick_params(axis="y", labelcolor=INK)
    ax.xaxis.set_major_formatter(_tick(unit))
    ax.set_xlabel(unit_title(unit))
    _axes(ax, "x")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, borderaxespad=0.2)
    ax.set_title(title, pad=22)
    return _png(fig)


def change_hbar(labels: Sequence[str], changes: Sequence[float], unit: str, title: str,
                size: Optional[tuple] = None) -> bytes:
    """Diverging bars: increases teal, decreases amber, value labels outside the bars."""
    _style()
    n = len(labels)
    fig, ax = plt.subplots(figsize=size or (10.5, max(2.4, 0.34 * n + 1.0)))
    c = np.array([scale(v, unit) for v in changes], dtype=float)
    y = np.arange(n)[::-1]
    ax.barh(y, c, color=[TEAL if v >= 0 else AMBER for v in c], height=0.62, zorder=3)
    m = np.nanmax(np.abs(c)) if n and np.isfinite(c).any() else 1.0
    m = m or 1.0
    for yi, v, raw in zip(y, c, changes):
        ax.text(v + (m * 0.03 if v >= 0 else -m * 0.03), yi, _signed(raw, unit), va="center",
                ha="left" if v >= 0 else "right", fontsize=8, color=INK)
    ax.set_xlim(-m * 1.9, m * 1.9)
    ax.axvline(0, color="#94A3B8", linewidth=1)
    ax.set_yticks(y, list(labels))
    ax.tick_params(axis="y", labelcolor=INK)
    ax.xaxis.set_major_formatter(_tick(unit))
    ax.set_xlabel(f"Change, {unit_title(unit)}")
    _axes(ax, "x")
    ax.set_title(title)
    return _png(fig)


def lines(periods: Sequence[str], series: dict[str, Sequence[float]], unit: Optional[str], title: str,
          integer: bool = False, size=(10.5, 3.4)) -> bytes:
    """Up to five lines on one axis; NaN = gap. ``unit=None`` plots counts."""
    _style()
    fig, ax = plt.subplots(figsize=size)
    x = np.arange(len(periods))
    for i, (name, vals) in enumerate(list(series.items())[:5]):
        v = np.array([x_ if unit is None else scale(x_, unit) for x_ in vals], dtype=float)
        ax.plot(x, v, color=SERIES[i], linewidth=2, marker="o", markersize=4.5,
                markeredgecolor="white", markeredgewidth=1, label=name, zorder=3)
    step = max(1, int(np.ceil(len(periods) / 12)))
    ax.set_xticks(x[::step], list(periods)[::step])
    ax.yaxis.set_major_formatter(_tick(unit) if unit else FuncFormatter(lambda v, _p: f"{v:,.0f}"))
    if integer:
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_ylabel(unit_title(unit) if unit else "People")
    ax.set_ylim(bottom=0)
    _axes(ax)
    if len(series) > 1:
        ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=min(5, len(series)), borderaxespad=0.2)
        ax.set_title(title, pad=22)
    else:
        ax.set_title(title)
    return _png(fig)
