"""Reusable Qt widgets and the navy-and-gold style."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton, QScrollArea, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .charts import render_chart

NAVY, GOLD, INK, LIGHT, LINE = "#0B1F3A", "#C9A227", "#1B2433", "#F3F5F9", "#D5DAE3"

QSS = f"""
* {{ font-family: 'Segoe UI', 'Helvetica Neue', Arial; font-size: 10pt; color: {INK}; }}
QMainWindow, QWidget#page {{ background: #FFFFFF; }}
QWidget#sidebar {{ background: {NAVY}; }}
QLabel#brand {{ color: white; font-size: 13pt; font-weight: 700; }}
QLabel#brandsub {{ color: {GOLD}; font-size: 8pt; }}
QLabel#navgroup {{ color: {GOLD}; font-size: 8pt; font-weight: 700; padding: 10px 14px 2px 14px; }}
QPushButton#nav {{ color: #D6DCE8; background: transparent; border: none; text-align: left; padding: 7px 14px; border-left: 3px solid transparent; }}
QPushButton#nav:hover {{ background: #15305A; }}
QPushButton#nav:checked {{ background: #15305A; color: white; border-left: 3px solid {GOLD}; font-weight: 600; }}
QLabel#title {{ font-size: 18pt; font-weight: 700; color: {NAVY}; }}
QLabel#subtitle {{ color: #5A6478; }}
QFrame#kpi {{ background: {LIGHT}; border: 1px solid {LINE}; border-top: 3px solid {GOLD}; border-radius: 4px; }}
QLabel#kpiv {{ font-size: 15pt; font-weight: 700; color: {NAVY}; }}
QLabel#kpil {{ color: #5A6478; font-size: 8pt; }}
QLabel#note {{ background: #FFF7DB; border: 1px solid #E7D48A; color: #7A5B00; padding: 6px; border-radius: 3px; }}
QLabel#disclaimer {{ color: #5A6478; font-size: 8pt; }}
QPushButton {{ background: {NAVY}; color: white; border: none; border-radius: 3px; padding: 7px 14px; font-weight: 600; }}
QPushButton:hover {{ background: #15305A; }}
QPushButton:disabled {{ background: #9AA3B5; }}
QPushButton#gold {{ background: {GOLD}; color: {NAVY}; }}
QPushButton#gold:hover {{ background: #D9B73C; }}
QPushButton#ghost {{ background: white; color: {NAVY}; border: 1px solid {NAVY}; }}
QTableWidget {{ gridline-color: {LINE}; alternate-background-color: {LIGHT}; border: 1px solid {LINE}; }}
QHeaderView::section {{ background: {NAVY}; color: white; padding: 4px; border: none; font-weight: 600; }}
QLineEdit, QComboBox {{ border: 1px solid {LINE}; border-radius: 3px; padding: 4px; background: white; }}
QGroupBox {{ border: 1px solid {LINE}; border-radius: 4px; margin-top: 10px; padding-top: 10px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; color: {NAVY}; }}
"""

STATUS_COLORS = {"Pass": "#DDF3E4", "Met": "#DDF3E4", "Green": "#DDF3E4", "Safe harbour": "#DDF3E4", "Unchanged": "#DDF3E4",
                 "Warn": "#FFF1C9", "Amber": "#FFF1C9", "Updated": "#FFF1C9", "New": "#DCE9FB",
                 "Fail": "#F9D6D3", "Red": "#F9D6D3", "Failed": "#F9D6D3", "Exposure": "#F9D6D3"}


def make_table(headers, rows, max_height=420, status_col=None):
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels([str(h) for h in headers])
    t.setAlternatingRowColors(True)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.setWordWrap(True)
    for r, row in enumerate(rows):
        for c in range(len(headers)):
            v = row[c] if c < len(row) else ""
            it = QTableWidgetItem(str(v))
            s = str(v).replace(",", "").replace("%", "").replace("-", "", 1).replace(".", "", 1)
            if s.isdigit() and c > 0:
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if str(v) in STATUS_COLORS and (status_col is None or c == status_col):
                it.setBackground(QColor(STATUS_COLORS[str(v)]))
            t.setItem(r, c, it)
    hh = t.horizontalHeader()
    hh.setSectionResizeMode(QHeaderView.ResizeToContents)
    hh.setStretchLastSection(True)
    t.resizeRowsToContents()
    for i in range(len(rows)):
        t.setRowHeight(i, max(t.rowHeight(i) + 4, 26))
    h = t.horizontalHeader().height() + 8 + sum(t.rowHeight(i) for i in range(len(rows)))
    t.setFixedHeight(min(max_height, max(h, 60)))
    return t


class KpiCard(QFrame):
    def __init__(self, label, value):
        super().__init__()
        self.setObjectName("kpi")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        v = QLabel(str(value))
        v.setObjectName("kpiv")
        v.setAlignment(Qt.AlignCenter)
        l = QLabel(str(label))
        l.setObjectName("kpil")
        l.setAlignment(Qt.AlignCenter)
        l.setWordWrap(True)
        lay.addWidget(v)
        lay.addWidget(l)


def chart_label(kind, title, labels, series):
    png = render_chart(kind, title, labels, series, width=7.5, height=3.2, dpi=110)
    pm = QPixmap()
    pm.loadFromData(png)
    lab = QLabel()
    lab.setPixmap(pm)
    lab.setAlignment(Qt.AlignLeft)
    return lab


def render_blocks(layout: QVBoxLayout, blocks):
    for b in blocks:
        k = b[0]
        if k == "p":
            l = QLabel(str(b[1]))
            l.setWordWrap(True)
            layout.addWidget(l)
        elif k == "note":
            l = QLabel(str(b[1]))
            l.setObjectName("note")
            l.setWordWrap(True)
            layout.addWidget(l)
        elif k == "kpi":
            row = QHBoxLayout()
            for lab, val in b[1]:
                row.addWidget(KpiCard(lab, val))
            layout.addLayout(row)
        elif k == "table":
            layout.addWidget(make_table(b[1], b[2], status_col=None))
        elif k == "chart":
            layout.addWidget(chart_label(b[1], b[2], b[3], b[4]))


class SectionView(QScrollArea):
    """Scrollable page that renders one or more sections."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self._host = None

    def show_sections(self, sections, intro=None):
        host = QWidget()
        host.setObjectName("page")
        lay = QVBoxLayout(host)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(10)
        if intro:
            lay.addWidget(intro)
        for s in sections:
            if len(sections) > 1:
                t = QLabel(s["title"])
                t.setObjectName("title")
                lay.addWidget(t)
            render_blocks(lay, s["blocks"])
        lay.addStretch(1)
        self.setWidget(host)
        self._host = host


def title_block(title, subtitle=""):
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    t = QLabel(title)
    t.setObjectName("title")
    lay.addWidget(t)
    if subtitle:
        s = QLabel(subtitle)
        s.setObjectName("subtitle")
        s.setWordWrap(True)
        lay.addWidget(s)
    return w


def button(text, kind="", icon=None):
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if icon is not None:
        b.setIcon(icon)
    return b
