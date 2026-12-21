"""
native_charts.py - the charts in the desktop app, drawn directly with Qt (QPainter).

They are real widgets, not pictures: they stay sharp at any window size, redraw instantly when
you press a button, and show the exact numbers in a tooltip when you hover over a bar.
No other library is needed, so nothing heavy has to load.

Colours mean the same everywhere: green = on track / growing, amber = needs attention, red = off track / falling.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPen, QPainterPath
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

NAVY, INDIGO, TEAL, AMBER = "#0F2A43", "#4F46E5", "#0EA5A4", "#F59E0B"
GOOD, BAD, SLATE, GRID, INK = "#16A34A", "#DC2626", "#64748B", "#E8ECF4", "#1E293B"
STATUS_COLOR = {"On track": GOOD, "Needs attention": AMBER, "Off track": BAD, "No target": SLATE,
                "Ahead of pace": GOOD, "Near pace": AMBER, "Behind pace": BAD}
MON3 = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def nice_ticks(lo, hi, n=5):
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = mag
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if step >= raw:
            break
    v = math.ceil(lo / step - 1e-9) * step
    out = []
    while v <= hi + step * 1e-6:
        out.append(round(v, 10))
        v += step
    return out, step


def fmt_tick(v, step):
    return f"{v:,.0f}" if step >= 1 or abs(v - round(v)) < 1e-9 else f"{v:,.1f}"


def _font(px, bold=False):
    f = QFont()
    f.setPixelSize(int(round(px)))
    f.setBold(bold)
    return f


class ChartBase(QWidget):
    """Common parts: white background, a fixed height, tooltips on hover."""

    def __init__(self, height=300):
        super().__init__()
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self._hits = []                      # (rect, tooltip text), rebuilt on every paint
        self._empty = "Nothing to show for this file."
        self._has_data = False

    # drawing helpers -------------------------------------------------------------------
    def tip(self, rect, text):
        self._hits.append((QRectF(rect), text))

    def text(self, p, x, y, s, color=SLATE, px=11, bold=False, align="l", w=400):
        p.setFont(_font(px, bold))
        p.setPen(QColor(color))
        h = px + 8
        if align == "l":
            p.drawText(QRectF(x, y - h / 2, w, h), Qt.AlignLeft | Qt.AlignVCenter, s)
        elif align == "r":
            p.drawText(QRectF(x - w, y - h / 2, w, h), Qt.AlignRight | Qt.AlignVCenter, s)
        else:
            p.drawText(QRectF(x - w / 2, y - h / 2, w, h), Qt.AlignHCenter | Qt.AlignVCenter, s)

    def elide(self, s, width, px=12, bold=False):
        return QFontMetricsF(_font(px, bold)).elidedText(s, Qt.ElideRight, max(width, 20))

    def width_of(self, s, px=11, bold=False):
        return QFontMetricsF(_font(px, bold)).horizontalAdvance(s)

    def legend(self, p, items, x, y):
        """items: (name, colour, kind) with kind box or line. Returns the width used."""
        cur = x
        for name, col, kind in items:
            if kind == "line":
                p.setPen(QPen(QColor(col), 2.4))
                p.drawLine(QPointF(cur, y), QPointF(cur + 16, y))
                p.setBrush(QColor(col)); p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(cur + 8, y), 3, 3)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(col))
                p.drawRoundedRect(QRectF(cur, y - 5, 12, 10), 2, 2)
            cur += 18
            self.text(p, cur, y, name, SLATE, 11)
            cur += self.width_of(name, 11) + 18
        return cur - x

    def legend_width(self, items):
        return sum(18 + self.width_of(n, 11) + 18 for n, _, _ in items)

    # Qt events -------------------------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        self._hits = []
        r = QRectF(self.rect())
        try:
            if not self._has_data:
                self.text(p, r.width() / 2, r.height() / 2, self._empty, SLATE, 13, align="c", w=r.width())
            else:
                self.paint_chart(p, r)
        except Exception:                      # a drawing problem must never take the window down
            import traceback
            traceback.print_exc()
        p.end()

    def paint_chart(self, p, r):
        raise NotImplementedError

    def mouseMoveEvent(self, e):
        pos = e.position()
        for rect, text in reversed(self._hits):
            if rect.contains(pos):
                QToolTip.showText(e.globalPosition().toPoint(), text, self)
                return
        QToolTip.hideText()

    def leaveEvent(self, e):
        QToolTip.hideText()


# ======================================================================== horizontal bars
class HBarChart(ChartBase):
    """One bar per row. Bars start at `base` (0, or 100 for 'percent of target'), so green goes one way and red the other."""

    def set_data(self, rows, base=0.0, refs=(), band=None, xlabel="", legend=(), pad_min=None):
        """rows: dicts with label, value, color, text, tip.  refs: (value, color, label).  band: (a, b, color)."""
        self.rows, self.base, self.refs, self.band, self.xlabel, self.leg = list(rows), base, list(refs), band, xlabel, list(legend)
        self._has_data = bool(self.rows)
        self.update()

    def paint_chart(self, p, r):
        rows = self.rows
        top = 12 + (22 if self.leg else 0)
        bottom = 34 + (16 if self.xlabel else 0)
        lw = min(r.width() * 0.40, max(self.width_of(x["label"], 12) for x in rows) + 14)
        text_w = max(self.width_of(x.get("text", ""), 11, True) for x in rows) + 14
        left, right = lw + 8, 14
        plot = QRectF(r.left() + left, r.top() + top, r.width() - left - right, r.height() - top - bottom)
        vals = [x["value"] for x in rows] + [self.base] + [v for v, _, _ in self.refs]
        lo, hi = min(vals), max(vals)
        if self.band:
            lo, hi = min(lo, self.band[0]), max(hi, self.band[1])
        has_neg = any(x["value"] < self.base for x in rows)
        has_pos = any(x["value"] >= self.base for x in rows)
        padl = text_w if has_neg else 4
        padr = text_w if has_pos else 4
        span = (hi - lo) or 1.0
        unit = span / max(plot.width() - padl - padr, 60)           # value units per pixel
        lo -= padl * unit
        hi += padr * unit

        def X(v):
            return plot.left() + (v - lo) / (hi - lo) * plot.width()

        if self.leg:
            self.legend(p, self.leg, r.left() + left, r.top() + 13)
        if self.band:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(AMBER).lighter(185))
            p.drawRect(QRectF(X(self.band[0]), plot.top(), X(self.band[1]) - X(self.band[0]), plot.height()))
        ticks, step = nice_ticks(lo, hi, 6)
        for t in ticks:
            x = X(t)
            p.setPen(QPen(QColor(GRID), 1))
            p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            self.text(p, x, plot.bottom() + 14, fmt_tick(t, step), SLATE, 10, align="c", w=60)
        n = len(rows)
        rh = plot.height() / n
        bh = min(rh * 0.62, 30)
        for i, row in enumerate(rows):
            cy = plot.top() + rh * (i + 0.5)
            x0, x1 = X(self.base), X(row["value"])
            rect = QRectF(min(x0, x1), cy - bh / 2, max(abs(x1 - x0), 2), bh)
            path = QPainterPath()
            path.addRoundedRect(rect, 3, 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(row["color"]))
            p.drawPath(path)
            self.text(p, r.left() + lw, cy, self.elide(row["label"], lw), INK, 12, align="r", w=lw)
            if row.get("text"):
                if row["value"] >= self.base:
                    self.text(p, rect.right() + 6, cy, row["text"], INK, 11, True)
                else:
                    self.text(p, rect.left() - 6, cy, row["text"], INK, 11, True, align="r")
            self.tip(QRectF(r.left(), cy - rh / 2, r.width(), rh), row.get("tip") or row["label"])
        pen_base = QPen(QColor(NAVY), 1.6)
        p.setPen(pen_base)
        p.drawLine(QPointF(X(self.base), plot.top()), QPointF(X(self.base), plot.bottom()))
        for v, col, lab in self.refs:
            pen = QPen(QColor(col), 1.8, Qt.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(X(v), plot.top()), QPointF(X(v), plot.bottom()))
            if lab:
                self.text(p, X(v), plot.top() - 9, lab, col, 11, True, "c", w=150)
        if self.xlabel:
            self.text(p, plot.center().x(), r.bottom() - 8, self.xlabel, SLATE, 11, align="c", w=plot.width())


# ======================================================================== bars + line
class BarLineChart(ChartBase):
    """Grouped columns with an optional line. Used for month by month and the customer Pareto."""

    def set_data(self, cats, bars, line=None, ymax=None, secondary=False, rot=False, ylabel=""):
        """bars: dicts with name, values, fills (list of colours), edges (list or None), labels (bool), legend_color.
        line: dict with name, values, color.  secondary: the line uses its own 0-100 % axis on the right."""
        self.cats, self.bars, self.line, self.ymax, self.secondary, self.rot, self.ylabel = list(cats), list(bars), line, ymax, secondary, rot, ylabel
        self._has_data = bool(self.cats)
        self.update()

    def paint_chart(self, p, r):
        left = 46
        right = 46 if self.secondary else 14
        top = 36
        bottom = 78 if self.rot else 30
        plot = QRectF(r.left() + left, r.top() + top, r.width() - left - right, r.height() - top - bottom)
        allv = [v for b in self.bars for v in b["values"] if v is not None]
        if self.line and not self.secondary:
            allv += [v for v in self.line["values"] if v is not None]
        top_v = max(allv) if allv else 1
        ticks, step = nice_ticks(0, (self.ymax or top_v) * 1.04, 5)
        if ticks[-1] < top_v * 1.02:
            ticks.append(round(ticks[-1] + step, 10))
        ymax = ticks[-1]

        def Y(v):
            return plot.bottom() - v / ymax * plot.height()

        items = [(b["name"], b.get("legend_color") or b["fills"][-1], "box") for b in self.bars]
        for extra in self.bars:
            if extra.get("extra_legend"):
                items.append(extra["extra_legend"])
        if self.line:
            items.append((self.line["name"], self.line["color"], "line"))
        self.legend(p, items, plot.left(), r.top() + 14)
        for t in ticks:
            y = Y(t)
            p.setPen(QPen(QColor(GRID), 1))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            self.text(p, plot.left() - 8, y, fmt_tick(t, step), SLATE, 10, align="r", w=40)
        if self.secondary:
            for t in (0, 20, 40, 60, 80, 100):
                y = plot.bottom() - t / 100 * plot.height()
                self.text(p, plot.right() + 8, y, f"{t}%", SLATE, 10)
        n = len(self.cats)
        gw = plot.width() / n
        nb = len(self.bars)
        bw = min(gw * 0.78 / nb, 34)
        for i, c in enumerate(self.cats):
            cx = plot.left() + gw * (i + 0.5)
            x_start = cx - bw * nb / 2
            for k, b in enumerate(self.bars):
                v = b["values"][i]
                if v is None:
                    continue
                rect = QRectF(x_start + k * bw, Y(v), bw - 2, plot.bottom() - Y(v))
                edge = (b.get("edges") or [None] * n)[i]
                p.setBrush(QColor(b["fills"][i] if len(b["fills"]) > 1 else b["fills"][0]))
                if edge:
                    p.setPen(QPen(QColor(edge), 1.2, Qt.DashLine))
                else:
                    p.setPen(Qt.NoPen)
                path = QPainterPath()
                path.addRoundedRect(rect, 2.5, 2.5)
                p.drawPath(path)
                if b.get("labels") and bw > 17 and v > 0:
                    self.text(p, rect.center().x(), rect.top() - 8, f"{v:,.0f}", INK, 10, align="c", w=50)
                tipname = (b.get("tips") or [None] * n)[i] or f"{b['name']}"
                self.tip(QRectF(rect.left(), plot.top(), rect.width(), plot.height()), f"{c}: {tipname} {v:,.1f}")
            lab = c if not self.rot or len(c) <= 20 else c[:19] + "\u2026"
            if self.rot:
                p.save()
                p.translate(cx + 4, plot.bottom() + 8)
                p.rotate(32)
                p.setFont(_font(11))
                p.setPen(QColor(SLATE))
                p.drawText(QRectF(0, -8, 150, 16), Qt.AlignLeft | Qt.AlignVCenter, lab)
                p.restore()
            else:
                self.text(p, cx, plot.bottom() + 14, lab, SLATE, 11, align="c", w=gw + 10)
        p.setPen(QPen(QColor("#C9D1E3"), 1))
        p.drawLine(QPointF(plot.left(), plot.bottom()), QPointF(plot.right(), plot.bottom()))
        if self.line:
            pts = []
            for i, v in enumerate(self.line["values"]):
                if v is None:
                    continue
                x = plot.left() + gw * (i + 0.5)
                y = (plot.bottom() - v / 100 * plot.height()) if self.secondary else Y(v)
                pts.append((x, y, v, self.cats[i]))
            p.setPen(QPen(QColor(self.line["color"]), 2.4))
            for a, b in zip(pts, pts[1:]):
                p.drawLine(QPointF(a[0], a[1]), QPointF(b[0], b[1]))
            p.setBrush(QColor("white"))
            for x, y, v, c in pts:
                p.setPen(QPen(QColor(self.line["color"]), 2))
                p.drawEllipse(QPointF(x, y), 3.6, 3.6)
                unit = "%" if self.secondary else ""
                self.tip(QRectF(x - 8, y - 8, 16, 16), f"{c}: {self.line['name']} {v:,.1f}{unit}")
            if self.secondary:
                p.setPen(QPen(QColor(SLATE), 1, Qt.DotLine))
                y80 = plot.bottom() - 0.8 * plot.height()
                p.drawLine(QPointF(plot.left(), y80), QPointF(plot.right(), y80))
        if self.ylabel:
            p.save()
            p.translate(r.left() + 12, plot.center().y())
            p.rotate(-90)
            p.setFont(_font(11))
            p.setPen(QColor(SLATE))
            p.drawText(QRectF(-60, -10, 120, 20), Qt.AlignCenter, self.ylabel)
            p.restore()


# ======================================================================== donut
class DonutChart(ChartBase):
    sliceClicked = Signal(str)

    def set_data(self, slices, center_big, center_small):
        """slices: (label, value, colour)."""
        self.slices, self.cbig, self.csmall = list(slices), center_big, center_small
        self._has_data = sum(v for _, v, _ in self.slices) > 0
        self._geom = None
        self.update()

    def paint_chart(self, p, r):
        legend_h = 26 * len(self.slices) + 6
        size = min(r.width() - 30, r.height() - legend_h - 16)
        R = size / 2
        cx, cy = r.center().x(), r.top() + 10 + R
        inner = R * 0.64
        self._geom = (cx, cy, R, inner)
        total = sum(v for _, v, _ in self.slices)
        start = 90.0
        ring = QRectF(cx - R, cy - R, 2 * R, 2 * R)
        for name, v, col in self.slices:
            if v <= 0:
                continue
            ang = v / total * 360
            path = QPainterPath()
            path.arcMoveTo(ring, start)
            path.arcTo(ring, start, -ang)
            hole = QRectF(cx - inner, cy - inner, 2 * inner, 2 * inner)
            path.arcTo(hole, start - ang, ang)
            path.closeSubpath()
            p.setPen(QPen(QColor("white"), 3))
            p.setBrush(QColor(col))
            p.drawPath(path)
            start -= ang
        self.text(p, cx, cy - 8, self.cbig, NAVY, 30, True, "c", w=2 * inner)
        self.text(p, cx, cy + 20, self.csmall, SLATE, 12, align="c", w=2 * inner)
        y = cy + R + 22
        for name, v, col in self.slices:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col))
            p.drawRoundedRect(QRectF(cx - 70, y - 6, 12, 12), 3, 3)
            self.text(p, cx - 50, y, f"{name}: {v:g}", INK, 12, True, w=170)
            self.tip(QRectF(cx - 80, y - 12, 190, 24), f"{name}: {v:g}. Click to see which ones.")
            y += 26

    def mousePressEvent(self, e):
        if not self._geom:
            return
        cx, cy, R, inner = self._geom
        dx, dy = e.position().x() - cx, e.position().y() - cy
        d = math.hypot(dx, dy)
        total = sum(v for _, v, _ in self.slices) or 1
        if inner <= d <= R:
            ang = (math.degrees(math.atan2(dx, -dy)) + 360) % 360          # clockwise from the top
            acc = 0.0
            for name, v, _ in self.slices:
                acc += v / total * 360
                if ang <= acc:
                    self.sliceClicked.emit(name)
                    return
        else:
            y = cy + R + 22
            for name, v, _ in self.slices:
                if abs(e.position().y() - y) < 13 and abs(e.position().x() - cx) < 90:
                    self.sliceClicked.emit(name)
                    return
                y += 26

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        self.setCursor(Qt.PointingHandCursor)


# ======================================================================== heat map
class HeatChart(ChartBase):
    def set_data(self, rows, cols, matrix):
        self.rl, self.cl, self.m = list(rows), list(cols), matrix
        self._has_data = len(self.rl) > 0 and len(self.cl) > 0
        self.update()

    @staticmethod
    def _colour(v, lim):
        t = max(-1.0, min(1.0, v / lim)) if lim else 0
        neutral, pos, neg = (248, 250, 252), (22, 163, 74), (220, 38, 38)
        tgt = pos if t >= 0 else neg
        a = abs(t) ** 0.8
        return QColor(*[int(neutral[i] + (tgt[i] - neutral[i]) * a) for i in range(3)])

    def paint_chart(self, p, r):
        lw = max(self.width_of(x, 12) for x in self.rl) + 16
        top, pad = 34, 4
        grid = QRectF(r.left() + lw, r.top() + top, r.width() - lw - 8, r.height() - top - 8)
        n, k = len(self.rl), len(self.cl)
        cw, ch = grid.width() / k, grid.height() / n
        lim = max(abs(self.m[i][j]) for i in range(n) for j in range(k)) or 1
        for j, c in enumerate(self.cl):
            self.text(p, grid.left() + cw * (j + 0.5), r.top() + 16, c, SLATE, 11, True, "c", w=cw)
        for i, rl in enumerate(self.rl):
            self.text(p, grid.left() - 8, grid.top() + ch * (i + 0.5), rl, INK, 12, True, "r", w=lw)
            for j in range(k):
                v = self.m[i][j]
                rect = QRectF(grid.left() + cw * j + pad / 2, grid.top() + ch * i + pad / 2, cw - pad, ch - pad)
                p.setPen(Qt.NoPen)
                p.setBrush(self._colour(v, lim))
                p.drawRoundedRect(rect, 6, 6)
                self.text(p, rect.center().x(), rect.center().y(), f"{v:+,.1f}", "white" if abs(v) > lim * 0.6 else INK, 13, True, "c", w=cw)
                self.tip(rect, f"{rl}, {self.cl[j]}: {v:+,.1f}")


# ======================================================================== share bars (key client)
class ShareChart(ChartBase):
    def set_data(self, rows, name):
        """rows: (label, share in %)."""
        self.rows, self.name = list(rows), name
        self._has_data = bool(self.rows)
        self.update()

    def paint_chart(self, p, r):
        lw = max(self.width_of(x[0], 12, True) for x in self.rows) + 22
        track = QRectF(r.left() + lw, r.top() + 26, r.width() - lw - 18, r.height() - 70)
        n = len(self.rows)
        rh = track.height() / n
        for i, (lab, v) in enumerate(self.rows):
            cy = track.top() + rh * (i + 0.5)
            bar = QRectF(track.left(), cy - 18, track.width(), 36)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#E8ECF4"))
            p.drawRoundedRect(bar, 6, 6)
            fill = QRectF(bar.left(), bar.top(), max(bar.width() * v / 100, 4), bar.height())
            p.setBrush(QColor(AMBER))
            p.drawRoundedRect(fill, 6, 6)
            self.text(p, r.left() + lw - 10, cy, lab, INK, 12, True, "r", w=lw)
            self.text(p, fill.left() + 10, cy, f"{self.name} {v:.1f}%", NAVY, 13, True)
            self.text(p, bar.right() - 10, cy, "everyone else", SLATE, 11, align="r")
            self.tip(bar, f"{lab}: {self.name} is {v:.1f}% of orders")
        for t in (0, 25, 50, 75, 100):
            x = track.left() + track.width() * t / 100
            self.text(p, x, track.bottom() + 14, f"{t}%", SLATE, 10, align="c", w=50)


# ======================================================================== dumbbell (customers gone quiet)
class DumbbellChart(ChartBase):
    def set_data(self, rows, before_name, after_name):
        """rows: (label, before, after)."""
        self.rows, self.bn, self.an = list(rows), before_name, after_name
        self._has_data = bool(self.rows)
        self._empty = "No customer group has stalled."
        self.update()

    def paint_chart(self, p, r):
        lw = min(r.width() * 0.32, max(self.width_of(x[0], 12) for x in self.rows) + 14)
        plot = QRectF(r.left() + lw + 8, r.top() + 34, r.width() - lw - 30, r.height() - 66)
        hi = max(max(a, b) for _, a, b in self.rows) * 1.12 or 1
        ticks, step = nice_ticks(0, hi, 5)
        hi = max(hi, ticks[-1])
        lo = -hi * 0.07

        def X(v):
            return plot.left() + (v - lo) / (hi - lo) * plot.width()

        self.legend(p, [(self.bn, "#94A3B8", "box"), (self.an, BAD, "box")], plot.left(), r.top() + 14)
        for t in ticks:
            p.setPen(QPen(QColor(GRID), 1))
            p.drawLine(QPointF(X(t), plot.top()), QPointF(X(t), plot.bottom()))
            self.text(p, X(t), plot.bottom() + 14, fmt_tick(t, step), SLATE, 10, align="c", w=60)
        rh = plot.height() / len(self.rows)
        for i, (lab, a, b) in enumerate(self.rows):
            cy = plot.top() + rh * (i + 0.5)
            p.setPen(QPen(QColor("#CBD5E1"), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(X(b), cy), QPointF(X(a), cy))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#94A3B8"))
            p.drawEllipse(QPointF(X(a), cy), 7, 7)
            p.setBrush(QColor(BAD))
            p.drawEllipse(QPointF(X(b), cy), 7, 7)
            self.text(p, r.left() + lw, cy, self.elide(lab, lw), INK, 12, align="r", w=lw)
            self.text(p, X(a), cy - 15, f"{a:,.1f}", SLATE, 11, align="c", w=70)
            self.text(p, X(b), cy + 16 if abs(X(a) - X(b)) < 40 else cy - 15, f"{b:,.1f}", BAD, 11, True, "c", w=70)
            self.tip(QRectF(r.left(), cy - rh / 2, r.width(), rh), f"{lab}: {a:,.1f} last year, {b:,.1f} this year")
