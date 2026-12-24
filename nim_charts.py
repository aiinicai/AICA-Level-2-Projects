"""Shared chart drawing for the interactive dashboard and PDF."""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QToolTip, QWidget


SERIES = (
    ("income", "Interest income"),
    ("expense", "Interest expense"),
    ("nii", "Net interest income"),
    ("nim", "Annualized monthly NIM"),
)
COLORS = ("#475569", "#087f74", "#ad521d")


def values(forecast, metric):
    scale = 100 if metric == "nim" else 1
    return [getattr(row.metrics, metric) * scale for row in forecast.months]


def plot_bounds(rect):
    return rect.adjusted(63, 40, -22, -56)


def draw_chart(painter, rect, forecasts, metric, title, unit):
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillRect(rect, QColor("white"))
    painter.setPen(QColor("#102c44"))
    painter.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
    axis_unit = "%" if metric == "nim" else unit
    painter.drawText(rect.adjusted(14, 9, -10, 0), Qt.AlignmentFlag.AlignTop,
                     f"{title} ({axis_unit})")
    bounds = plot_bounds(rect)
    data = [values(item, metric) for item in forecasts]
    low = min(map(min, data))
    high = max(map(max, data))
    pad = (high - low) * 0.16 or max(abs(high) * 0.08, 0.01)
    low, high = low - pad, high + pad
    painter.setFont(QFont("Segoe UI", 8))

    def x_at(index):
        return bounds.left() + index * bounds.width() / 11

    def y_at(value):
        return bounds.bottom() - (value - low) * bounds.height() / (high - low)

    for index in range(5):
        value = low + (high - low) * index / 4
        y = y_at(value)
        painter.setPen(QColor("#e2e8f0"))
        painter.drawLine(QPointF(bounds.left(), y), QPointF(bounds.right(), y))
        painter.setPen(QColor("#475569"))
        label = f"{value:.2f}" if abs(value) < 1000 else f"{value:,.0f}"
        painter.drawText(QRectF(rect.left(), y - 9, 57, 18),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)
    marker = x_at(6)
    painter.setPen(QPen(QColor("#78909c"), 1, Qt.PenStyle.DashLine))
    painter.drawLine(QPointF(marker, bounds.top()), QPointF(marker, bounds.bottom()))
    for series, color in zip(data, COLORS):
        painter.setPen(QPen(QColor(color), 2))
        painter.setBrush(QColor(color))
        points = [QPointF(x_at(i), y_at(value)) for i, value in enumerate(series)]
        for previous, current in zip(points, points[1:]):
            painter.drawLine(previous, current)
        for point in points:
            painter.drawEllipse(point, 2.5, 2.5)
    painter.setPen(QColor("#475569"))
    for index in range(12):
        painter.drawText(QRectF(x_at(index) - 14, bounds.bottom() + 5, 28, 17),
                         Qt.AlignmentFlag.AlignCenter, str(index + 1))
    painter.drawText(QRectF(bounds.left(), bounds.bottom() + 25, bounds.width(), 17),
                     Qt.AlignmentFlag.AlignCenter, "Month  ·  Funding reprices at month 7")
    painter.restore()


class Chart(QWidget):
    def __init__(self, metric, title):
        super().__init__()
        self.metric = metric
        self.title = title
        self.forecasts = ()
        self.unit = ""
        self.setMinimumSize(310, 215)
        self.setMouseTracking(True)
        self.setAccessibleName(title)

    def paintEvent(self, event):
        if self.forecasts:
            painter = QPainter(self)
            try:
                draw_chart(painter, QRectF(self.rect()), self.forecasts,
                           self.metric, self.title, self.unit)
            finally:
                painter.end()

    def mouseMoveEvent(self, event):
        bounds = plot_bounds(QRectF(self.rect()))
        if not self.forecasts or not bounds.contains(event.position()):
            QToolTip.hideText()
            return
        index = round((event.position().x() - bounds.left()) / bounds.width() * 11)
        suffix = "%" if self.metric == "nim" else f" {self.unit}"
        lines = [f"Month {index + 1}"]
        for forecast in self.forecasts:
            value = values(forecast, self.metric)[index]
            lines.append(f"{forecast.scenario.name}: {value:,.4f}{suffix}")
        QToolTip.showText(event.globalPosition().toPoint(), "\n".join(lines), self)
