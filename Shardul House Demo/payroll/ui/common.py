"""Small helpers and the Shardul House look, shared by every screen."""
import sys
import traceback
from datetime import date, datetime
from functools import wraps
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QMessageBox, QPushButton, QTableWidget,
                             QTableWidgetItem, QWidget)

from .. import security
from ..attendance_excel import read_time, show_time
from ..database import data_folder
from ..service import MONTHS, Problem

APP = "Payroll Simplified"
NAVY, GOLD = "#14294B", "#D9A441"

STYLE = f"""
* {{ font-family: 'Segoe UI', Arial; font-size: 10pt; color: #1F2A3D; }}
QMainWindow, QDialog, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: #F5F7FA; }}
#side {{ background: {NAVY}; }}
#side QLabel {{ color: white; background: transparent; }}
#brand {{ font-family: Georgia; font-size: 15pt; font-weight: bold; }}
#product {{ color: {GOLD}; }}
#side QPushButton {{ color: #DCE3EF; background: transparent; border: none; border-left: 4px solid transparent;
  text-align: left; padding: 10px 16px; font-size: 11pt; }}
#side QPushButton:hover {{ background: #1E3A66; }}
#side QPushButton:checked {{ background: #1E3A66; color: white; border-left: 4px solid {GOLD}; font-weight: bold; }}
#title {{ font-size: 17pt; font-weight: bold; color: {NAVY}; }}
#note {{ color: #4A5A75; }}
#locked {{ color: #8A5A00; font-weight: bold; }}
#demo {{ background: #FFF6E0; border: 1px solid #D9A441; border-radius: 6px; padding: 10px; }}
QPushButton {{ background: white; border: 1px solid #B9C3D4; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {NAVY}; }}
QPushButton:disabled {{ color: #9AA5B8; background: #EEF1F5; }}
QPushButton#main {{ background: {NAVY}; color: white; border: 1px solid {NAVY}; font-weight: bold; }}
QPushButton#main:hover {{ background: #1E3A66; }}
QPushButton#main:disabled {{ background: #9AA5B8; border-color: #9AA5B8; }}
QLineEdit, QComboBox, QSpinBox {{ background: white; border: 1px solid #B9C3D4; border-radius: 3px; padding: 4px 6px; }}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {NAVY}; }}
QTableWidget {{ background: white; border: 1px solid #D5DAE3; gridline-color: #E6EAF0;
  selection-background-color: #DCE7F7; selection-color: #1F2A3D; }}
QHeaderView::section {{ background: {NAVY}; color: white; padding: 6px 10px; border: none; border-right: 1px solid #2C456F; }}
QTabWidget::pane {{ border: 1px solid #D5DAE3; }}
QTabBar::tab {{ padding: 8px 18px; background: #E6EAF0; color: #4A5A75; border-bottom: 3px solid transparent; }}
QTabBar::tab:hover {{ background: #DCE3EF; }}
QTabBar::tab:selected {{ background: white; color: {NAVY}; border-bottom: 3px solid {GOLD}; }}
"""


def asset(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return str(base / "assets" / name)


def record_error():
    with open(data_folder() / "errors.txt", "a", encoding="utf-8") as f:
        f.write(f"\n{datetime.now():%d-%m-%Y %H:%M}\n{traceback.format_exc()}")


def tell(parent, text):
    QMessageBox.information(parent, APP, text)


def warn(parent, text):
    QMessageBox.warning(parent, APP, text)


def ask(parent, text):
    return QMessageBox.question(parent, APP, text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes


def safely(method):
    """Shows a plain message instead of closing the program when something fails."""
    @wraps(method)
    def wrapper(self, *args):
        try:
            return method(self)
        except (Problem, security.WrongPassword, ValueError) as error:
            warn(self, str(error))
        except PermissionError:
            warn(self, "The file is open in another program, or the folder is not allowed. "
                       "Close the file and try again.")
        except Exception:
            record_error()
            warn(self, f"Something went wrong. Details are saved in:\n{data_folder() / 'errors.txt'}")
    return wrapper


def label(text, kind=""):
    w = QLabel(text)
    w.setWordWrap(kind == "note")
    if kind:
        w.setObjectName(kind)
    return w


DEMO_PAYROLL = "<b>Payroll Simplified</b><br>Password: <b>Demo@2026</b>"
DEMO_EMPLOYEE = ("<b>Employee Services</b><br>Login name: <b>aarav, meera, rohan, kavya, farhan, priya</b> or <b>vikram</b>"
                 "<br>Password: <b>Demo@1234</b> (the same for all)")


def demo_note(*parts):
    """The demo passwords, shown on screen; they can be selected and copied."""
    w = label("<br><br>".join(parts), "demo")
    w.setTextFormat(Qt.RichText)
    w.setWordWrap(True)
    w.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return w


def button(text, action, main=False):
    b = QPushButton(text)
    if main:
        b.setObjectName("main")
    b.clicked.connect(action)
    return b


def row(*items):
    """Widgets side by side; None leaves a stretching gap."""
    line = QHBoxLayout()
    for item in items:
        if item is None:
            line.addStretch(1)
        else:
            line.addWidget(item)
    return line


def rupees(value):
    """Indian grouping: 1,23,456."""
    if not value:
        return "-"
    sign, text = ("-" if value < 0 else ""), str(abs(int(value)))
    head, tail = text[:-3], text[-3:]
    while len(head) > 2:
        head, tail = head[:-2], head[-2:] + "," + tail
    return sign + (head + "," if head else "") + tail


def days(value):
    return "-" if not value else f"{value.normalize():f}"


def cell(text, right=False, edit=False, shade=None, bold=False):
    item = QTableWidgetItem(str(text))
    if right:
        item.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
    if not edit:
        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
    if shade:
        item.setBackground(QColor(shade))
    if bold:
        font = item.font()
        font.setBold(True)
        item.setFont(font)
    return item


def table(heads, stretch=None, editable=False):
    t = QTableWidget(0, len(heads))
    t.setHorizontalHeaderLabels(heads)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(34)
    t.horizontalHeader().setHighlightSections(False)        # no bold headings, which get cut
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    if stretch is not None:
        t.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.Stretch)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    if not editable:
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return t


def text_at(t, r, c):
    item = t.item(r, c)
    return item.text().strip() if item else ""


class QuietCombo(QComboBox):
    """Scrolling the page over the box must not change its value."""

    def wheelEvent(self, event):
        event.ignore()


def choose(box, value):
    """Selects the item holding this value; stays as it is when not found."""
    for i in range(box.count()):
        if box.itemData(i) == value:
            box.setCurrentIndex(i)
            return


def combo(items, current=None):
    """items: [(text, value)]"""
    box = QuietCombo()
    box.setSizeAdjustPolicy(QComboBox.AdjustToContents)     # grows to fit long names
    for text, value in items:
        box.addItem(text, value)
    if current is not None:
        choose(box, current)
    return box


def line(text="", hint="", width=None):
    box = QLineEdit(str(text or ""))
    box.setPlaceholderText(hint)
    if width:
        box.setFixedWidth(width)
    return box


def parse_date(text, what, needed=False):
    text = text.strip()
    if not text:
        if needed:
            raise Problem(f"Please enter {what}.")
        return None
    for style in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, style).date()
        except ValueError:
            pass
    raise Problem(f"{what[:1].upper() + what[1:]}: type the date as 25-12-2026.")


def show_date(value):
    return f"{value:%d-%m-%Y}" if value else ""


def parse_time(text, leaving, what):
    try:
        return read_time(text, leaving)
    except ValueError as error:
        raise Problem(f"{what}: '{text}' - {error}.")


class MonthPicker(QWidget):
    """Month and year boxes, shared by the monthly screens."""

    def __init__(self, year, month, changed):
        super().__init__()
        now = date.today().year
        self.month = combo([(m, i) for i, m in enumerate(MONTHS, 1)], month)
        self.year = combo([(str(y), y) for y in range(2026, max(now, year) + 3)], year)
        line_ = QHBoxLayout(self)
        line_.setContentsMargins(0, 0, 0, 0)
        line_.addWidget(self.month)
        line_.addWidget(self.year)
        self.month.currentIndexChanged.connect(changed)
        self.year.currentIndexChanged.connect(changed)

    def value(self):
        return self.year.currentData(), self.month.currentData()
