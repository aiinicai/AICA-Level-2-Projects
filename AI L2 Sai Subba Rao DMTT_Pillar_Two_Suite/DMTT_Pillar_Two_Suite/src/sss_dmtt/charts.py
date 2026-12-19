"""Chart rendering to PNG with matplotlib (headless Agg backend)."""
import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

NAVY, GOLD, GREY, TEAL = "#0B1F3A", "#C9A227", "#8A94A6", "#2E6F95"
PALETTE = [NAVY, GOLD, TEAL, GREY, "#7A9E7E", "#B5543C"]


def render_chart(kind, title, labels, series, width=7.0, height=3.2, dpi=150) -> bytes:
    fig, ax = plt.subplots(figsize=(width, height), dpi=dpi)
    names = list(series.keys())
    n = max(1, len(names))
    x = list(range(len(labels)))
    w = 0.8 / n
    for i, nm in enumerate(names):
        vals = [float(v or 0) for v in series[nm]]
        pos = [xi - 0.4 + w * (i + 0.5) for xi in x]
        bars = ax.bar(pos, vals, width=w * 0.92, label=nm, color=PALETTE[i % len(PALETTE)])
        for b, v in zip(bars, vals):
            if v:
                ax.annotate(f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.1f}", (b.get_x() + b.get_width() / 2, b.get_height()),
                            ha="center", va="bottom" if v >= 0 else "top", fontsize=6, color=NAVY)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=7, rotation=0 if len(labels) <= 4 else 30, ha="center" if len(labels) <= 4 else "right")
    ax.set_title(title, fontsize=9, color=NAVY, loc="left", fontweight="bold")
    ax.tick_params(axis="y", labelsize=7)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    if n > 1:
        ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()
