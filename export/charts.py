"""Trend charts for the PDF (matplotlib, Agg backend, no pyplot global state)."""
from __future__ import annotations

import datetime as dt
import io

import matplotlib

matplotlib.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from .model import TrendOut  # noqa: E402

COLOR_LINE = "#1f4e79"
COLOR_BAND = "#8fd19e"
COLOR_HIGH = "#c0392b"
COLOR_LOW = "#2563b8"


def trend_png(t: TrendOut, width_in: float = 3.6, height_in: float = 2.4, dpi: int = 200) -> bytes:
    """One parameter over time with the reference range as a shaded band."""
    fig = Figure(figsize=(width_in, height_in), dpi=dpi)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    xs = [dt.date.fromisoformat(d) if d else dt.date.today() for d in t.dates]
    ys = t.values
    # shaded reference band (uses each report's own range; gaps where no range was printed)
    seg_x, seg_lo, seg_hi = [], [], []
    ymin = min(v for v in ys if v is not None)
    ymax = max(v for v in ys if v is not None)
    for x, lo, hi in zip(xs, t.low, t.high):
        if lo is None and hi is None:
            continue
        seg_x.append(x)
        seg_lo.append(lo if lo is not None else min(ymin, (hi or ymin)) * 0.0)
        seg_hi.append(hi if hi is not None else max(ymax, lo or ymax) * 1.1)
    if seg_x:
        if len(seg_x) == 1:
            half = dt.timedelta(days=15)
            ax.fill_between([seg_x[0] - half, seg_x[0] + half], seg_lo * 2, seg_hi * 2, color=COLOR_BAND, alpha=0.35, linewidth=0, label="Reference range")
        else:
            ax.fill_between(seg_x, seg_lo, seg_hi, color=COLOR_BAND, alpha=0.35, linewidth=0, label="Reference range")
    ax.plot(xs, ys, "-", color=COLOR_LINE, linewidth=1.6, zorder=3)
    for x, y, f in zip(xs, ys, t.flags):
        col = COLOR_HIGH if f == "H" else COLOR_LOW if f == "L" else COLOR_LINE
        ax.plot([x], [y], "o", color=col, markersize=5, zorder=4)
        ax.annotate(f"{y:g}", (x, y), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=6.5)
    ax.set_title(f"{t.name} ({t.unit})" if t.unit else t.name, fontsize=8.5, loc="left")
    ax.tick_params(labelsize=6.5)
    ax.grid(True, linewidth=0.3, alpha=0.5)
    pad = (ymax - ymin) * 0.25 or max(abs(ymax) * 0.1, 0.5)
    lo_lim = min([ymin] + [v for v in t.low if v is not None]) - pad * 0.5
    hi_lim = max([ymax] + [v for v in t.high if v is not None]) + pad * 0.5
    ax.set_ylim(lo_lim, hi_lim)
    if len(xs) == 1:
        ax.set_xlim(xs[0] - dt.timedelta(days=15), xs[0] + dt.timedelta(days=15))
    fig.autofmt_xdate(rotation=30, ha="right")
    if seg_x:
        ax.legend(fontsize=6, loc="best", frameon=False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    return buf.getvalue()
