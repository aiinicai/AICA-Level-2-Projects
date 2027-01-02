"""Reading a handwritten register: choose, turn upright, read, save as Excel."""
import io

from PyQt5.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QPixmap
from PyQt5.QtWidgets import QCheckBox, QDialog, QFileDialog, QProgressBar, QScrollArea, QVBoxLayout

from .. import register_reader as reader
from ..service import Problem, month_name
from .common import ask, button, label, record_error, row, safely, warn


class Worker(QThread):
    """Keeps the window alive while the service reads. Touches no payroll data."""
    done = pyqtSignal(object, str)

    def __init__(self, parent, pages, details):
        super().__init__(parent)
        self.pages, self.details = pages, details

    def run(self):
        try:
            self.done.emit([reader.read_page(page, **self.details) for page in self.pages], "")
        except Problem as error:
            self.done.emit(None, str(error))
        except Exception:
            record_error()
            self.done.emit(None, "Something went wrong while reading. Details are saved in errors.txt in the data folder.")


class RegisterDialog(QDialog):
    def __init__(self, parent, payroll, year, month):
        super().__init__(parent)
        self.pay, self.y, self.m = payroll, year, month
        self.pages, self.at, self.worker, self.saved = [], 0, None, None
        self.setWindowTitle(f"Read the register: {month_name(year, month)}")
        self.resize(1000, 720)
        box = QVBoxLayout(self)
        self.pick = button("Choose PDF or photo...", self.choose)
        self.left, self.right = button("Turn left", self.turn_left), button("Turn right", self.turn_right)
        self.before, self.after = button("Previous page", self.go_back), button("Next page", self.go_on)
        self.count = label("")
        box.addLayout(row(self.pick, self.left, self.right, None, self.before, self.count, self.after))
        self.picture = label("Choose the scanned register of this month.")
        self.picture.setAlignment(Qt.AlignCenter)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.picture)
        box.addWidget(scroll, 1)
        box.addWidget(label("Turn the page until the writing is upright. Reading needs the internet: the picture, with "
                            "names and timings, and the employees' names are sent to Anthropic's Claude service. "
                            "No salary, bank or identity details are sent.", "note"))
        self.twice = QCheckBox("Read twice and mark differences (recommended)")
        self.twice.setChecked(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setVisible(False)
        self.start = button("Read register", self.read, True)
        self.close_button = button("Close", self.reject)
        box.addWidget(self.bar)
        box.addLayout(row(self.twice, None, self.close_button, self.start))
        self.show_page()

    def show_page(self):
        many = len(self.pages) > 1
        for b in (self.left, self.right, self.start):
            b.setEnabled(bool(self.pages))
        for w in (self.before, self.after, self.count):
            w.setVisible(many)
        if not self.pages:
            return
        self.count.setText(f"Page {self.at + 1} of {len(self.pages)}")
        small = self.pages[self.at].copy()
        small.thumbnail((940, 940))
        data = io.BytesIO()
        small.save(data, "PNG")
        shown = QPixmap()
        shown.loadFromData(data.getvalue())
        self.picture.setPixmap(shown)

    @safely
    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Scanned register", "", "Register (*.pdf *.jpg *.jpeg *.png)")
        if path:
            self.pages, self.at = reader.open_pages(path), 0
            self.show_page()

    def turn(self, angle):
        self.pages[self.at] = self.pages[self.at].rotate(angle, expand=True)
        self.show_page()

    def turn_left(self, *_):
        self.turn(90)

    def turn_right(self, *_):
        self.turn(-90)

    def go_back(self, *_):
        self.at = max(0, self.at - 1)
        self.show_page()

    def go_on(self, *_):
        self.at = min(len(self.pages) - 1, self.at + 1)
        self.show_page()

    def busy(self, on):
        for w in (self.pick, self.left, self.right, self.start, self.close_button, self.twice):
            w.setEnabled(not on)
        self.bar.setVisible(on)

    @safely
    def read(self):
        key = self.pay.api_key()
        if not key:
            raise Problem("Please enter the API key first, in Settings > Register reading.")
        names = [name for name, _, _ in reader.payroll_staff(self.pay, self.y, self.m)]
        if not names:
            raise Problem("There are no employees with leave or hours tracking in this month.")
        details = dict(names=names, types=reader.leave_types(self.pay), days=self.pay.days(self.y, self.m), key=key,
                       model=self.pay.db.get("reader_model") or reader.MODEL, twice=self.twice.isChecked())
        self.busy(True)
        self.worker = Worker(self, list(self.pages), details)
        self.worker.done.connect(self.finished_reading)
        self.worker.start()

    def finished_reading(self, pages, problem):
        self.busy(False)
        self.pages_read = pages
        if problem:
            warn(self, problem)
        else:
            self.save_sheet()

    @safely
    def save_sheet(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save attendance sheet",
                                              f"Attendance {month_name(self.y, self.m)} from register.xlsx", "Excel (*.xlsx)")
        if not path:
            if ask(self, "The reading has not been saved and will be lost. Save it?"):
                self.save_sheet()
            return
        names, doubtful, notes = reader.make_sheet(self.pay, self.y, self.m, self.pages_read, self.pages, path)
        self.pay.db.log("Register read", f"{month_name(self.y, self.m)}: {len(names)} employees")
        text = (f"{len(names)} employees read: {', '.join(names)}.\n\n{doubtful} entries are marked orange. " +
                "".join(f"\n{n}." for n in notes) +
                "\n\nPlease check the whole sheet against the register, save it, and then use 'Import Excel sheet'."
                "\n\nOpen the sheet now?")
        if ask(self, text):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        self.accept()

    def reject(self):
        if self.worker is None or not self.worker.isRunning():
            super().reject()

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            event.ignore()
        else:
            super().closeEvent(event)
