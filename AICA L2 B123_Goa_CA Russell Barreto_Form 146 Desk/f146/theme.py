"""theme.py - the one place for the app's look: light/dark palettes, the Qt stylesheet, spacing and
small transitions. Styling only: nothing here touches data, logic, permissions or the filing flow."""
import colorsys
import html
from string import Template

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QPropertyAnimation, QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QApplication, QComboBox, QFormLayout, QGraphicsOpacityEffect, QGroupBox, QLabel,
                               QLayout, QListWidget, QMessageBox, QScrollArea, QTableWidget)

FIRM = "Barreto & Co."
APP = "Form 146 Desk"

LIGHT = {
    "bg": "#f5f6f8", "surface": "#ffffff", "surface2": "#f0f2f5", "input": "#ffffff", "alt": "#f8f9fb",
    "border": "#e4e7ec", "border_strong": "#d0d5dd", "text": "#1d2939", "muted": "#667085",
    "brand": "#1e3a5f", "primary": "#1e3a5f", "primary_hover": "#2a4f7d", "on_primary": "#ffffff",
    "focus": "#4f7cc4", "sel": "#e3ecfa", "scroll": "#c9ced6", "pressed": "#e4e7ec",
}
DARK = {
    "bg": "#13171d", "surface": "#1a1f27", "surface2": "#212732", "input": "#161a21", "alt": "#1e232c",
    "border": "#2b323d", "border_strong": "#3a4250", "text": "#e6e9ee", "muted": "#98a2b3",
    "brand": "#8db4e8", "primary": "#3a6bb0", "primary_hover": "#4a7cc2", "on_primary": "#ffffff",
    "focus": "#6f9fe0", "sel": "#26374f", "scroll": "#3a4250", "pressed": "#2b323d",
}

QSS = Template("""
* { font-family: 'Segoe UI', Arial; font-size: 10pt; }
QWidget { color: $text; }
QMainWindow, QDialog, QTabWidget > QStackedWidget > QWidget { background: $bg; }
QToolTip { background: $surface; color: $text; border: 1px solid $border; padding: 6px 8px; border-radius: 6px; }

#header { background: $surface; border-bottom: 1px solid $border; }
#appTitle { font-size: 15pt; font-weight: 600; color: $text; }
#appSub { color: $muted; font-size: 9pt; }
#userChip { background: $surface2; border: 1px solid $border; border-radius: 14px; padding: 5px 14px; color: $text; }
#summary { background: $surface; border: 1px solid $border; border-radius: 10px; padding: 12px 16px; font-size: 11pt; }
#statusPill { border-radius: 8px; padding: 7px 14px; }
#hint { color: $muted; }

QTabWidget::pane { border: none; background: $bg; }
QTabBar { qproperty-drawBase: 0; background: $surface; }
QTabBar::tab { background: transparent; color: $muted; padding: 11px 20px; margin: 0 2px; border: none;
               border-bottom: 2px solid transparent; font-weight: 600; }
QTabBar::tab:first { margin-left: 18px; }
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $brand; border-bottom: 2px solid $brand; }

QGroupBox { background: $surface; border: 1px solid $border; border-radius: 10px; margin-top: 20px;
            padding: 18px 14px 12px 14px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; top: 2px; padding: 0 6px; color: $brand; }
QGroupBox * { font-weight: 400; }

QPushButton { background: $surface; color: $text; border: 1px solid $border_strong; border-radius: 8px;
              padding: 7px 16px; min-height: 18px; }
QPushButton:hover { background: $surface2; border-color: $focus; }
QPushButton:pressed { background: $pressed; }
QPushButton:disabled { color: $muted; background: $surface2; border-color: $border; }
QPushButton#primary { background: $primary; color: $on_primary; border: 1px solid $primary; font-weight: 600; }
QPushButton#primary:hover { background: $primary_hover; border-color: $primary_hover; }
QPushButton#primary:disabled { background: $border_strong; border-color: $border_strong; color: $surface; }
QPushButton#ghost { background: transparent; border: 1px solid transparent; border-radius: 16px; padding: 6px 12px;
                    color: $muted; }
QPushButton#ghost:hover { background: $surface2; border-color: $border; color: $text; }

QLineEdit, QPlainTextEdit, QComboBox, QDateEdit { background: $input; color: $text; border: 1px solid $border_strong;
    border-radius: 7px; padding: 6px 9px; selection-background-color: $sel; selection-color: $text; }
QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover { border-color: $focus; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border: 1px solid $focus; }
QLineEdit:read-only, QPlainTextEdit[readOnly="true"] { background: $surface2; color: $muted; }
QComboBox:disabled { background: $surface2; color: $muted; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 26px; border: none; }
QComboBox::down-arrow { image: url("$arrow"); width: 10px; height: 6px; }
QComboBox QAbstractItemView { background: $surface; color: $text; border: 1px solid $border;
    selection-background-color: $sel; selection-color: $text; padding: 4px; outline: 0; }

QTableWidget, QListWidget { background: $surface; alternate-background-color: $alt; border: 1px solid $border;
    border-radius: 10px; gridline-color: $border; selection-background-color: $sel; selection-color: $text; outline: 0; }
QListWidget::item { padding: 6px 8px; }
QHeaderView { background: transparent; }
QHeaderView::section { background: $surface2; color: $muted; padding: 8px 10px; border: none;
    border-bottom: 1px solid $border; font-weight: 600; }
QTableCornerButton::section { background: $surface2; border: none; }

QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
QScrollBar::handle { background: $scroll; border-radius: 4px; min-height: 32px; min-width: 32px; }
QScrollBar::handle:hover { background: $muted; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QSplitter::handle { background: transparent; width: 10px; }
QAbstractScrollArea::corner { background: transparent; border: none; }

QCheckBox { spacing: 8px; }
QCheckBox::indicator, QTableView::indicator, QListView::indicator, QGroupBox::indicator {
    width: 15px; height: 15px; border: 1.5px solid $border_strong; border-radius: 4px; background: $input; }
QCheckBox::indicator:hover, QTableView::indicator:hover, QListView::indicator:hover { border-color: $focus; }
QCheckBox::indicator:checked, QTableView::indicator:checked, QListView::indicator:checked,
QGroupBox::indicator:checked { background: $primary; border-color: $primary; image: url("$tick"); }
QCheckBox::indicator:disabled, QTableView::indicator:disabled { background: $surface2; border-color: $border; }
#alertBox { background: $alert_bg; border: 1px solid $alert_border; border-radius: 8px; padding: 10px 12px; }
#noteBox { background: $sel; border: 1px solid $focus; border-radius: 8px; padding: 10px 12px; }
QStatusBar { background: $surface; border-top: 1px solid $border; color: $muted; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: $muted; padding: 2px 10px; font-size: 9pt; }
QMessageBox { background: $surface; }
QMessageBox QLabel#qt_msgbox_label { color: $text; padding: 2px 4px 6px 0; }
QMessageBox QLabel#qt_msgboxex_icon_label { padding: 4px 4px 0 0; }
QMessageBox QPushButton { min-width: 76px; }
QMenu { background: $surface; border: 1px solid $border; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 5px; }
QMenu::item:selected { background: $sel; }

#dropZone { background: $surface; border: 2px dashed $border_strong; border-radius: 12px; }
#dropZone:hover, #dropZone[hover="true"] { background: $sel; border-color: $focus; }
#dropTitle { font-size: 11pt; font-weight: 600; color: $brand; }
#okBanner { background: $sel; border: 1px solid $focus; border-radius: 10px; padding: 10px 14px; }
#rateLabel { color: $muted; font-style: italic; }
#lockNote { color: $muted; padding: 4px 2px; }
""")

_mode = "light"


def settings():
    return QSettings("Barreto and Co", "Form146Desk")


def current():
    return DARK if _mode == "dark" else LIGHT


def is_dark():
    return _mode == "dark"


def saved_mode():
    m = settings().value("theme", "")
    if m in ("light", "dark"):
        return m
    try:  # follow Windows until the user picks
        return "dark" if QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"
    except AttributeError:
        return "light"


def apply(app, mode=None, save=False):
    """Apply the light or dark theme to the whole app."""
    global _mode
    _mode = mode or saved_mode()
    if save:
        settings().setValue("theme", _mode)
    p = current()
    app.setStyle("Fusion")
    pal = QPalette()
    for role, key in ((QPalette.Window, "bg"), (QPalette.Base, "input"), (QPalette.AlternateBase, "alt"),
                      (QPalette.Button, "surface"), (QPalette.ToolTipBase, "surface"),
                      (QPalette.WindowText, "text"), (QPalette.Text, "text"), (QPalette.ButtonText, "text"),
                      (QPalette.ToolTipText, "text"), (QPalette.Highlight, "sel"), (QPalette.HighlightedText, "text"),
                      (QPalette.PlaceholderText, "muted"), (QPalette.Link, "brand"), (QPalette.Mid, "border_strong"),
                      (QPalette.Light, "surface"), (QPalette.Midlight, "border"), (QPalette.Dark, "border_strong")):
        pal.setColor(role, QColor(p[key]))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(p["muted"]))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(p["muted"]))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(p["muted"]))
    app.setPalette(pal)
    alert = ("#3b2a12", "#a16207") if _mode == "dark" else ("#fef3c7", "#f59e0b")
    app.setStyleSheet(QSS.substitute(p, arrow=_arrow(p["muted"]), tick=_tick(p["on_primary"]),
                                     alert_bg=alert[0], alert_border=alert[1]))
    if not getattr(app, "_f146_msg_polish", None):        # v5: every message box laid out the same, readable way
        app._f146_msg_polish = _MsgPolish(app)
        app.installEventFilter(app._f146_msg_polish)
    return _mode


def _arrow(colour):
    """Draw the small combo-box chevron as a PNG once per colour (nothing extra to bundle)."""
    import os
    import tempfile
    from PySide6.QtGui import QPainter, QPen, QPixmap
    path = os.path.join(tempfile.gettempdir(), f"f146-arrow-{colour.strip('#')}.png")
    if not os.path.exists(path):
        pm = QPixmap(20, 12)
        pm.fill(Qt.transparent)
        qp = QPainter(pm)
        qp.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(colour), 2.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        qp.setPen(pen)
        qp.drawPolyline([QPointF(3, 3), QPointF(10, 9), QPointF(17, 3)])
        qp.end()
        pm.save(path, "PNG")
    return path.replace("\\", "/")


def _tick(colour):
    """The check mark for tick boxes, drawn as a PNG once per colour (nothing extra to bundle)."""
    import os
    import tempfile
    from PySide6.QtGui import QPainter, QPen, QPixmap
    path = os.path.join(tempfile.gettempdir(), f"f146-tick-{colour.strip('#')}.png")
    if not os.path.exists(path):
        pm = QPixmap(32, 32)
        pm.fill(Qt.transparent)
        qp = QPainter(pm)
        qp.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(colour), 4.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        qp.setPen(pen)
        qp.drawPolyline([QPointF(7, 17), QPointF(13, 23), QPointF(25, 9)])
        qp.end()
        pm.save(path, "PNG")
    return path.replace("\\", "/")


class _MsgPolish(QObject):
    """v5: message boxes with the icon beside the text (not 300 px away), paragraph gaps and line spacing, and a
    sensible width (340 to 560 px)."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QMessageBox) and not obj.property("f146Polished"):
            obj.setProperty("f146Polished", True)
            t = obj.text()
            lab = obj.findChild(QLabel, "qt_msgbox_label")
            icon = obj.findChild(QLabel, "qt_msgboxex_icon_label")
            if icon is not None:
                icon.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
            if lab is not None and t and not t.lstrip().startswith("<"):
                longest = max((lab.fontMetrics().horizontalAdvance(x) for x in t.split("\n")), default=0)
                paras = [html.escape(x).replace("\n", "<br>") for x in t.split("\n\n")]
                obj.setTextFormat(Qt.RichText)
                obj.setText("".join(f"<p style='line-height:140%; margin:0 0 10px 0'>{x}</p>" for x in paras))
                lab.setWordWrap(True)
                lab.setFixedWidth(max(340, min(560, longest + 24)))
                lab.adjustSize()
                obj.adjustSize()
        return False


def _hls(hex_):
    c = QColor(hex_)
    return colorsys.rgb_to_hls(c.redF(), c.greenF(), c.blueF())


def _hex(h, l, s):
    r, g, b = colorsys.hls_to_rgb(h, max(0, min(1, l)), max(0, min(1, s)))
    return QColor.fromRgbF(r, g, b).name()


def bg(hex_):
    """A status background colour that suits the current theme (pastel in light, deep tint in dark)."""
    if not is_dark():
        return hex_
    h, l, s = _hls(hex_)
    if s < 0.08 or l > 0.985:
        return DARK["surface2"] if l < 0.985 else DARK["surface"]
    return _hex(h, 0.21, s * 0.32)


def fg(hex_):
    """A status text colour that stays readable on the current theme."""
    if not is_dark():
        return hex_
    h, l, s = _hls(hex_)
    return _hex(h, 0.72, min(s, 0.75))


# ------------------------------------------------------------------ spacing
def polish(widget, margin=20, spacing=12):
    """Generous, even spacing for a screen or dialog; tables get calm rows."""
    top = widget.layout()
    if top is not None:
        top.setContentsMargins(margin, margin, margin, margin)
        top.setSpacing(spacing)
    for lay in widget.findChildren(QLayout):
        if lay is top:
            continue
        if isinstance(lay, QFormLayout):
            lay.setHorizontalSpacing(16)
            lay.setVerticalSpacing(10)
            lay.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        elif lay.spacing() < 10:
            lay.setSpacing(10)
    for gb in widget.findChildren(QGroupBox):
        if gb.layout() is not None:
            gb.layout().setContentsMargins(16, 14, 16, 14)
    for cb in widget.findChildren(QComboBox):   # long list entries must not force sideways scrolling
        cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        cb.setMinimumContentsLength(14)
    for sa in widget.findChildren(QScrollArea):
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    for lw in widget.findChildren(QListWidget):
        if lw.wordWrap():
            lw.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    for t in widget.findChildren(QTableWidget):
        t.setAlternatingRowColors(True)
        t.setShowGrid(False)
        t.verticalHeader().setDefaultSectionSize(38)
        t.horizontalHeader().setHighlightSections(False)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return widget


# ------------------------------------------------------------------ transitions
def _keep(owner, anim):
    anims = owner.__dict__.setdefault("_theme_anims", set())
    anims.add(anim)
    anim.finished.connect(lambda: anims.discard(anim))


def fade_in(widget, ms=200):
    """Soft fade-in of a page (used when switching tabs)."""
    eff = QGraphicsOpacityEffect(widget)
    eff.setOpacity(0.0)
    widget.setGraphicsEffect(eff)
    a = QPropertyAnimation(eff, b"opacity", widget)
    a.setDuration(ms)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.finished.connect(lambda: widget.setGraphicsEffect(None))
    _keep(widget, a)
    a.start()


def fade_window(win, ms=220):
    """Fade a top-level window in when it first opens."""
    win.setWindowOpacity(0.0)
    a = QPropertyAnimation(win, b"windowOpacity", win)
    a.setDuration(ms)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    _keep(win, a)
    a.start()


def crossfade(win, change, ms=320):
    """Run change() (e.g. switch theme) behind a snapshot of the window, then fade the snapshot away."""
    shot = win.grab()
    cover = QLabel(win)
    cover.setPixmap(shot)
    cover.setGeometry(win.rect())
    cover.show()
    cover.raise_()
    change()
    eff = QGraphicsOpacityEffect(cover)
    cover.setGraphicsEffect(eff)
    a = QPropertyAnimation(eff, b"opacity", cover)
    a.setDuration(ms)
    a.setStartValue(1.0)
    a.setEndValue(0.0)
    a.setEasingCurve(QEasingCurve.InOutQuad)
    a.finished.connect(cover.deleteLater)
    _keep(win, a)
    a.start()
