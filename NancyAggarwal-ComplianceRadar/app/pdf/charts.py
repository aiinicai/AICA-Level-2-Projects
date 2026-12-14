"""Matplotlib summary chart generator for PDF executive summary."""

from __future__ import annotations

import io
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def create_summary_chart(counts: Dict[str, int]) -> io.BytesIO:
    """Render a clean horizontal bar chart of compliance statuses as PNG bytes."""
    labels = ["Mandatory", "Review / Borderline", "Voluntary", "Not Applicable"]
    values = [
        counts.get("Mandatory", 0),
        counts.get("Review", 0),
        counts.get("Voluntary", 0),
        counts.get("Not Applicable", 0),
    ]
    colors = ["#DC2626", "#D97706", "#0284C7", "#94A3B8"]

    fig, ax = plt.subplots(figsize=(6.2, 2.4), dpi=160)
    y_pos = list(range(len(labels)))
    bars = ax.barh(y_pos, values, color=colors, height=0.55)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9, fontweight="bold", color="#1E293B")
    ax.invert_yaxis()
    ax.set_xlabel("Number of Rules Evaluated", fontsize=8.5, color="#475569")
    ax.set_title("Compliance Applicability Breakdown", fontsize=10.5, fontweight="bold", color="#1B365D", pad=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", linestyle="--", alpha=0.35)

    max_v = max(values) if values else 1
    ax.set_xlim(0, max(max_v + 3, 5))
    for bar, v in zip(bars, values):
        ax.text(
            bar.get_width() + 0.3,
            bar.get_y() + bar.get_height() / 2,
            str(v),
            va="center",
            ha="left",
            fontsize=9,
            fontweight="bold",
            color="#1E293B",
        )

    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160)
    plt.close(fig)
    buf.seek(0)
    return buf
