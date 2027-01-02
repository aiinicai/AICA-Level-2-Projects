"""Reports screen: every report is shown here first, and can then be saved."""
import textwrap
from pathlib import Path

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices, QPixmap
from PyQt5.QtWidgets import QFileDialog, QScrollArea, QStackedWidget, QTabWidget, QVBoxLayout, QWidget

from .. import report_view, reports, slips
from ..service import Problem, month_name
from .common import ask, asset, button, cell, combo, label, row, safely, table
from .monthly import MonthPage

SLIPS = "slips"
REPORTS = [("Salary sheet", reports.salary_sheet), ("Salary slips", SLIPS), ("Extra hours", reports.hours_report),
           ("Shortfall leave", reports.shortfall_report),           ("Leave summary", reports.leave_summary), ("Management report", reports.management_report),
           ("Yearly bonus", reports.bonus_report)]


class ReportsPage(MonthPage):
    title = "Reports"

    def build(self):
        self.which = combo([(name, i) for i, (name, _) in enumerate(REPORTS)], 0)
        self.which.currentIndexChanged.connect(self.refresh)
        self.excel = button("Save as Excel", self.save_excel, True)
        self.pdf = button("Save as one PDF", self.save_pdf, True)
        self.separate = button("Save a PDF for each employee", self.save_separate)
        self.before, self.after = button("Previous page", self.go_back), button("Next page", self.go_on)
        self.count = label("")
        self.box.addLayout(row(label("Report"), self.which, None, self.before, self.count, self.after,
                               self.separate, self.pdf, self.excel))
        self.message = label("", "note")
        self.box.addWidget(self.message)

        self.tabs = QTabWidget()
        self.picture = label("")
        self.picture.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.picture)
        self.area = QStackedWidget()
        for w in (self.tabs, scroll, QWidget()):
            self.area.addWidget(w)
        self.box.addWidget(self.area, 1)

    # ---- showing
    def fill(self):
        if not self.is_locked:
            self.state.setText("Not locked: provisional")
        self.name, self.report = REPORTS[self.which.currentData()]
        self.pages, self.at = [], 0
        is_slips = self.report == SLIPS
        for w, on in ((self.excel, not is_slips), (self.pdf, is_slips), (self.separate, is_slips)):
            w.setVisible(on)
            w.setEnabled(True)
        try:
            if is_slips:
                self.pages = report_view.slip_pages(self.pay, self.y, self.m, asset("logo.png"))
                self.message.setText("This is how the slips will print.")
                self.area.setCurrentIndex(1)
            else:
                self.show_tables(report_view.sheets(self.report(self.pay, self.y, self.m)))
                self.area.setCurrentIndex(0)
        except Problem as problem:      # for example, no timings yet: said on the page, not in a box
            self.message.setText(str(problem))
            self.area.setCurrentIndex(2)
            for w in (self.excel, self.pdf, self.separate):
                w.setEnabled(False)
        self.show_page()

    def show_tables(self, found):
        while self.tabs.count():
            old = self.tabs.widget(0)
            self.tabs.removeTab(0)
            old.deleteLater()
        self.message.setText(found[0]["note"])
        for s in found:
            page = QWidget()
            inside = QVBoxLayout(page)
            inside.addWidget(label(s["title"]))
            t = table([textwrap.fill(h, 18) for h in s["heads"]])
            t.setRowCount(len(s["rows"]))
            for r, (cells, bold, colour) in enumerate(s["rows"]):
                for c, (text, right) in enumerate(cells):
                    t.setItem(r, c, cell(text, right=right, bold=bold, shade=colour))
            inside.addWidget(t)
            self.tabs.addTab(page, s["name"])

    def show_page(self):
        for w in (self.before, self.count, self.after):
            w.setVisible(len(self.pages) > 1)
        if self.pages:
            shown = QPixmap()
            shown.loadFromData(self.pages[self.at])
            self.picture.setPixmap(shown)
            self.count.setText(f"Page {self.at + 1} of {len(self.pages)}")
            self.before.setEnabled(self.at > 0)
            self.after.setEnabled(self.at + 1 < len(self.pages))

    def go_back(self, *_):
        self.at = max(0, self.at - 1)
        self.show_page()

    def go_on(self, *_):
        self.at = min(len(self.pages) - 1, self.at + 1)
        self.show_page()

    # ---- saving
    def _save(self, make, name, kind, kinds):
        path, _ = QFileDialog.getSaveFileName(self, "Save report", f"{name}.{kind}", kinds)
        if not path:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
        make(path)
        if ask(self, f"Saved:\n{path}\n\nOpen it now?"):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @safely
    def save_excel(self):
        name = f"{self.name} {month_name(self.y, self.m)}"
        if self.report == reports.bonus_report:
            start = reports.bonus_year(self.y, self.m)
            name = f"Bonus {start}-{start + 1}"
        self._save(lambda path: self.report(self.pay, self.y, self.m).save(path), name, "xlsx", "Excel (*.xlsx)")

    @safely
    def save_pdf(self):
        self._save(lambda path: slips.make_slips(self.pay, self.y, self.m, path, asset("logo.png")),
                   f"Salary slips {month_name(self.y, self.m)}", "pdf", "PDF (*.pdf)")

    @safely
    def save_separate(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder for the salary slips")
        if folder:
            made = slips.separate_slips(self.pay, self.y, self.m, folder, asset("logo.png"))
            if ask(self, f"{len(made)} files saved in:\n{folder}\n\nOpen the folder?"):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(folder))))
