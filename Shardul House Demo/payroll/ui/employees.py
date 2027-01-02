"""List of employees and the profile, following the Employee Joining Form."""
import json
from datetime import date

from PyQt5.QtCore import QBuffer, QIODevice, Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                             QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from ..database import to_date
from ..service import MONTHS, Problem, number
from ..security import masked
from .common import (button, cell, combo, label, line, parse_date, parse_time, row, rupees, safely,
                     show_date, show_time, table, text_at)

PERSONAL = [("birth_date", "Date of birth"), ("birth_place", "Birth place"), ("height_weight", "Height / weight"),
            ("blood_group", "Blood group"), ("disability", "Disability, if any"),
            ("identification_mark", "Identification mark"), ("email", "Personal email"), ("mobile", "Mobile number"),
            ("marital_status", "Marital status"), ("children", "Number of children"), ("hobbies", "Hobbies"),
            ("nationality", "Nationality"), ("religion", "Religion")]
ADDRESS = [("door", "Door no."), ("street", "Street"), ("location", "Location"), ("city", "City"),
           ("district", "District"), ("state", "State"), ("country", "Country"), ("pin", "PIN code"),
           ("phone", "Contact no.")]
EMERGENCY = [("emergency_name", "Name"), ("emergency_relation", "Relationship"), ("emergency_phone", "Contact no.")]
REFERRED = [("referred_name", "Name"), ("referred_id", "Employee ID"), ("referred_post", "Post held"),
            ("referred_area", "Area"), ("referred_branch", "Branch")]
PARENTS = [("father_name", "Father's full name"), ("father_age", "Father's age"),
           ("father_occupation", "Father's occupation"), ("father_status", "Father's work status"),
           ("mother_name", "Mother's maiden name"), ("mother_occupation", "Mother's occupation")]
LISTS = [("education", "Education", ["Degree / diploma", "Specialization", "Grade", "University and city", "Year"]),
         ("experience", "Prior experience", ["Post held", "Department", "Company", "City", "Tenure"]),
         ("skills", "Skills", ["Area", "Skills acquired", "Certification and grade", "Job description"]),
         ("siblings", "Brothers and sisters", ["Name", "Work status", "Education", "Marital status", "Residing in"]),
         ("references", "References", ["Name", "Designation / occupation", "Organization / address",
                                       "Relationship", "Contact no."])]
DOCUMENTS = [("photos", "Photographs: 2 passport size, 2 stamp size"), ("identity", "Identity proof, photocopy"),
             ("relieving", "Relieving order, photocopy"), ("ug", "UG certificates, photocopy"),
             ("offer", "Offer letter signature, in duplicate"), ("pg", "PG certificates, photocopy")]
SECRET = [("bank_name", "Bank and branch"), ("bank_account", "Account number"), ("ifsc", "IFSC"), ("pan", "PAN"),
          ("aadhaar", "Aadhaar"), ("id_type", "Other identity proof"), ("id_number", "Identity proof number"),
          ("id_place", "Place of issue"), ("id_issue", "Date of issue"), ("id_expiry", "Date of expiry")]
HIDDEN = {"bank_account", "pan", "aadhaar", "id_number"}


class EmployeesPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_, self.pay = window, window.payroll
        self.search = line(hint="Search by name", width=240)
        self.search.textChanged.connect(self.refresh)
        self.former = QCheckBox("Show resigned employees")
        self.former.toggled.connect(self.refresh)
        self.list = table(["Name", "Designation", "Joined", "Last working date", "Monthly salary",
                           "Leave", "Hours", "Bonus"], stretch=0)
        self.list.doubleClicked.connect(self.edit)
        box = QVBoxLayout(self)
        box.addLayout(row(label("Employees", "title"), None, button("Edit profile", self.edit),
                          button("Add employee", self.add, True)))
        box.addLayout(row(self.search, self.former, None))
        box.addWidget(self.list)

    def refresh(self, *_):
        wanted, today = self.search.text().strip().lower(), date.today()
        self.shown = []
        for e in self.pay.db.employees():
            left = to_date(e["left_on"])
            if wanted in e["name"].lower() and (self.former.isChecked() or not left or left >= today):
                self.shown.append(e)
        self.list.setRowCount(len(self.shown))
        for r, e in enumerate(self.shown):
            rates = self.pay.db.rates(e["id"])
            salary = sum(int(float(a)) for a in rates[max(rates)].values()) if rates else 0
            values = [e["name"], e["designation"] or "-", show_date(to_date(e["joined"])) or "Not entered",
                      show_date(to_date(e["left_on"])) or "-", rupees(salary)]
            values += ["Yes" if e[k] else "No" for k in ("leave_on", "hours_on", "bonus_on")]
            for c, v in enumerate(values):
                self.list.setItem(r, c, cell(v, right=c == 4))

    @safely
    def add(self):
        if Profile(self, self.pay).exec_():
            self.refresh()

    @safely
    def edit(self):
        r = self.list.currentRow()
        if r < 0:
            raise Problem("Please choose an employee from the list.")
        if Profile(self, self.pay, self.shown[r]["id"]).exec_():
            self.refresh()


class Profile(QDialog):
    def __init__(self, parent, payroll, emp=None):
        super().__init__(parent)
        self.pay, self.emp = payroll, emp
        self.data = payroll.db.employee(emp) if emp else None
        self.more = json.loads(self.data["details"]) if emp else {}
        self.hidden = payroll.secret(emp) if emp else {}
        self.photo = self.data["photo"] if emp else None
        self.fields, self.lists, self.ticks = {}, {}, {}
        self.firms = payroll.db.firms()
        if not self.firms:
            raise Problem("Please add a firm in Settings first.")
        self.setWindowTitle(self.data["name"] if emp else "New employee")
        self.resize(900, 680)
        tabs = QTabWidget()
        for title, build in (("Employment and salary", self.employment), ("Bank and identity", self.identity),
                             ("Personal", self.personal), ("Addresses", self.addresses),
                             ("Background", self.background), ("Documents", self.documents)):
            page = QWidget()
            build(QVBoxLayout(page))
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            tabs.addTab(scroll, title)
        box = QVBoxLayout(self)
        box.addWidget(tabs)
        box.addLayout(row(None, button("Cancel", self.reject), button("Save", self.save, True)))

    def form(self, box, title, fields, prefix=""):
        group, layout = QGroupBox(title), QFormLayout()
        group.setLayout(layout)
        for key, text in fields:
            self.fields[prefix + key] = line(self.more.get(prefix + key))
            layout.addRow(text, self.fields[prefix + key])
        box.addWidget(group)

    # ---- tabs
    def employment(self, box):
        e = self.data
        self.name = line(e and e["name"])
        self.designation = line(e and e["designation"])
        self.joined = line(show_date(to_date(e["joined"])) if e else "", "dd-mm-yyyy")
        self.left = line(show_date(to_date(e["left_on"])) if e else "", "dd-mm-yyyy; only on resignation")
        self.opening = line(e["opening_leave"] if e else "0")
        group, layout = QGroupBox("Employment"), QFormLayout()
        group.setLayout(layout)
        for text, w in (("Full name *", self.name), ("Designation", self.designation), ("Joining date *", self.joined),
                        ("Last working date", self.left), ("Opening leave balance", self.opening)):
            layout.addRow(text, w)
        layout.addRow("", label("Opening leave is used only when the employee has no earlier month in this software.", "note"))
        self.leave_on, self.hours_on, self.bonus_on = (QCheckBox(t) for t in
                                                       ("Leave balance", "Hours tracking", "Yearly bonus"))
        for tick, key in ((self.leave_on, "leave_on"), (self.hours_on, "hours_on"), (self.bonus_on, "bonus_on")):
            tick.setChecked(bool(e[key]) if e else True)
        ticks = QWidget()
        line_ = QHBoxLayout(ticks)
        line_.setContentsMargins(0, 0, 0, 0)
        for tick in (self.leave_on, self.hours_on, self.bonus_on):
            line_.addWidget(tick)
        layout.addRow("Applies to this employee", ticks)
        box.addWidget(group)

        group, inner = QGroupBox("Monthly salary from each firm *"), QVBoxLayout()
        group.setLayout(inner)
        inner.addWidget(label("Add a new line for each increase. The old rate continues until the month you enter.", "note"))
        self.rates = table(["From month", "Year"] + list(self.firms.values()), editable=True)
        self.rates.setMinimumHeight(130)
        rates = self.pay.db.rates(self.emp) if self.emp else {}
        for (y, m), rate in sorted(rates.items()):
            self.add_rate(y, m, rate)
        if not rates:
            self.add_rate(date.today().year, date.today().month, {})
        inner.addWidget(self.rates)
        inner.addLayout(row(button("Add increase", self.new_rate), button("Remove line", self.remove_rate), None))
        box.addWidget(group)

        group, inner = QGroupBox("Special office timings (leave empty for standard timings)"), QVBoxLayout()
        group.setLayout(inner)
        self.timings = table(["From date", "Opening", "Closing"], stretch=0, editable=True)
        self.timings.setMinimumHeight(100)
        if self.emp:
            for t in self.pay.db.rows("SELECT * FROM timings WHERE employee=? ORDER BY from_date", self.emp):
                self.add_line(self.timings, [show_date(to_date(t["from_date"])), show_time(t["start"]), show_time(t["finish"])])
        inner.addWidget(self.timings)
        inner.addLayout(row(button("Add timing", lambda: self.add_line(self.timings)),
                            button("Remove line", lambda: self.timings.removeRow(self.timings.currentRow())), None))
        box.addWidget(group)

    def add_rate(self, year, month, rate):
        r = self.rates.rowCount()
        self.rates.insertRow(r)
        self.rates.setCellWidget(r, 0, combo([(m, i) for i, m in enumerate(MONTHS, 1)], month))
        self.rates.setItem(r, 1, cell(year, edit=True))
        for c, firm in enumerate(self.firms, 2):
            self.rates.setItem(r, c, cell(rate.get(firm, 0), right=True, edit=True))

    def new_rate(self, *_):
        last, rate = self.rates.rowCount() - 1, {}
        if last >= 0:
            rate = {firm: text_at(self.rates, last, c) for c, firm in enumerate(self.firms, 2)}
        self.add_rate(date.today().year, date.today().month, rate)

    def remove_rate(self, *_):
        self.rates.removeRow(self.rates.currentRow())

    @staticmethod
    def add_line(t, values=()):
        r = t.rowCount()
        t.insertRow(r)
        for c in range(t.columnCount()):
            t.setItem(r, c, cell(values[c] if c < len(values) else "", edit=True))

    def identity(self, box):
        group, layout = QGroupBox("Bank and identity details (stored encrypted)"), QFormLayout()
        group.setLayout(layout)
        self.secret_lines = {}
        for key, text in SECRET:
            w = line(self.hidden.get(key))
            if key in HIDDEN and self.hidden.get(key):
                w.setText(masked(self.hidden[key]))
                w.setReadOnly(True)
            self.secret_lines[key] = w
            layout.addRow(text, w)
        self.reveal = button("Show and edit full numbers", self.show_numbers)
        self.reveal.setVisible(any(self.hidden.get(k) for k in HIDDEN))
        layout.addRow("", self.reveal)
        box.addWidget(group)
        box.addStretch(1)

    def show_numbers(self, *_):
        for key in HIDDEN:
            if self.secret_lines[key].isReadOnly():
                self.secret_lines[key].setText(self.hidden[key])
                self.secret_lines[key].setReadOnly(False)
        self.reveal.setVisible(False)

    def personal(self, box):
        self.picture = label("No photo")
        self.picture.setFixedSize(110, 140)
        self.picture.setAlignment(Qt.AlignCenter)
        self.show_photo()
        box.addLayout(row(self.picture, button("Choose photo...", self.choose_photo),
                          button("Remove photo", self.remove_photo), None))
        self.form(box, "Personal details", PERSONAL)

    def show_photo(self):
        picture = QPixmap()
        if self.photo and picture.loadFromData(self.photo):
            self.picture.setPixmap(picture.scaled(110, 140, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.picture.clear()
            self.picture.setText("No photo")

    @safely
    def choose_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Photo", "", "Pictures (*.jpg *.jpeg *.png *.bmp)")
        if not path:
            return
        picture = QPixmap(path)
        if picture.isNull():
            raise Problem("This picture could not be opened.")
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        picture.scaled(440, 560, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(buffer, "JPG", 88)
        self.photo = bytes(buffer.data())
        self.show_photo()

    def remove_photo(self, *_):
        self.photo = None
        self.show_photo()

    def addresses(self, box):
        self.form(box, "Local address", ADDRESS, "local_")
        box.addLayout(row(button("Copy local address to permanent", self.copy_address), None))
        self.form(box, "Permanent address", ADDRESS, "permanent_")
        self.form(box, "Emergency contact", EMERGENCY)

    def copy_address(self, *_):
        for key, _ in ADDRESS:
            self.fields["permanent_" + key].setText(self.fields["local_" + key].text())

    def background(self, box):
        self.form(box, "Referred by", REFERRED)
        self.form(box, "Parents", PARENTS)
        for key, title, heads in LISTS:
            group, inner = QGroupBox(title), QVBoxLayout()
            group.setLayout(inner)
            t = self.lists[key] = table(heads, stretch=len(heads) - 1, editable=True)
            t.setMinimumHeight(120)
            for values in self.more.get(key, []):
                self.add_line(t, values)
            inner.addWidget(t)
            inner.addLayout(row(button("Add line", lambda _=False, t=t: self.add_line(t)),
                                button("Remove line", lambda _=False, t=t: t.removeRow(t.currentRow())), None))
            box.addWidget(group)

    def documents(self, box):
        box.addWidget(label("Tick what has been received.", "note"))
        for key, text in DOCUMENTS:
            self.ticks[key] = QCheckBox(text)
            self.ticks[key].setChecked(bool(self.more.get("received", {}).get(key)))
            box.addWidget(self.ticks[key])
        box.addStretch(1)

    # ---- saving
    @safely
    def save(self):
        rates = {}
        for r in range(self.rates.rowCount()):
            year = text_at(self.rates, r, 1)
            if not year.isdigit() or not 2000 <= int(year) <= 2100:
                raise Problem("Please type the year of each salary line, such as 2026.")
            key = (int(year), self.rates.cellWidget(r, 0).currentData())
            if key in rates:
                raise Problem("Two salary lines start from the same month.")
            rates[key] = {firm: number(text_at(self.rates, r, c), "Salary") for c, firm in enumerate(self.firms, 2)}
        if not rates:
            raise Problem("Please add a salary line.")
        timings = []
        for r in range(self.timings.rowCount()):
            values = [text_at(self.timings, r, c) for c in range(3)]
            if any(values):
                start = parse_time(values[1], False, "Opening time")
                finish = parse_time(values[2], True, "Closing time")
                if start is None or finish is None:
                    raise Problem("Please enter both opening and closing in special timings.")
                timings.append((parse_date(values[0], "the date of special timings", True), start, finish))
        details = {key: w.text().strip() for key, w in self.fields.items() if w.text().strip()}
        for key, t in self.lists.items():
            values = [[text_at(t, r, c) for c in range(t.columnCount())] for r in range(t.rowCount())]
            details[key] = [v for v in values if any(v)]
        details["received"] = {key: tick.isChecked() for key, tick in self.ticks.items()}
        secret = {}
        for key, w in self.secret_lines.items():
            secret[key] = self.hidden[key] if w.isReadOnly() else w.text().strip()
        for key in ("pan", "ifsc"):
            secret[key] = secret[key].upper().replace(" ", "")
        secret["aadhaar"] = secret["aadhaar"].replace(" ", "").replace("-", "")
        fields = dict(name=self.name.text(), designation=self.designation.text().strip(),
                      joined=parse_date(self.joined.text(), "the joining date"),
                      left_on=parse_date(self.left.text(), "the last working date"),
                      leave_on=self.leave_on.isChecked(), hours_on=self.hours_on.isChecked(),
                      bonus_on=self.bonus_on.isChecked(), opening_leave=self.opening.text())
        self.pay.save_employee(self.emp, fields, details, secret, rates, timings, self.photo)
        self.accept()
