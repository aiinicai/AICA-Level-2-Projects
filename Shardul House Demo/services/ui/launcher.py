"""The master application: choosing a module, first setup of a computer, and the server's icon."""
from PyQt5.QtCore import Qt, QThread, QTimer
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtWidgets import QAction, QApplication, QDialog, QFormLayout, QMenu, QSystemTrayIcon, QVBoxLayout

from payroll.ui.common import DEMO_EMPLOYEE, DEMO_PAYROLL, ask, asset, button, demo_note, label, line, record_error, row, safely

from ..connection import Connection
from ..server import PORT, Server, daily_copies
from ..setup import save_setup

MASTER = "Shardul House Demo"
PAYROLL, EMPLOYEE = "payroll", "employee"


class Home(QDialog):
    """Opened on the server computer: which module?"""

    def __init__(self, server_running):
        super().__init__()
        self.choice = None
        self.setWindowTitle(MASTER)
        self.setFixedWidth(560)
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 28, 32, 28)
        box.setSpacing(14)
        logo = label("")
        logo.setPixmap(QPixmap(asset("house-banner.png")).scaledToWidth(400, Qt.SmoothTransformation))
        box.addWidget(logo)
        for name, about, choice in (("Payroll Simplified", "Salary, leave, reports and employee logins. For the office only.", PAYROLL),
                                    ("Employee Services", "Day Beginning, Day End and work done. For every employee.", EMPLOYEE)):
            b = button(name, lambda _=False, c=choice: self.pick(c), choice == PAYROLL)
            b.setMinimumHeight(52)
            box.addWidget(b)
            box.addWidget(label(about, "note"))
        box.addWidget(demo_note("Demo login details", DEMO_PAYROLL, DEMO_EMPLOYEE))
        if not server_running:
            box.addWidget(label("The server program is not running, so other computers cannot connect. "
                                "See Payroll > Employee logins > Server.", "locked"))

    def pick(self, choice):
        self.choice = choice
        self.accept()


class ChooseRole(QDialog):
    """The first time the software is opened on a computer."""

    def __init__(self, folder, setup):
        super().__init__()
        self.folder, self.role = folder, None
        self.setWindowTitle(MASTER)
        self.setFixedWidth(560)
        box = QVBoxLayout(self)
        box.setContentsMargins(32, 28, 32, 28)
        box.setSpacing(12)
        logo = label("")
        logo.setPixmap(QPixmap(asset("house-banner.png")).scaledToWidth(400, Qt.SmoothTransformation))
        box.addWidget(logo)
        box.addWidget(label("Connect this computer to the server", "title"))
        box.addWidget(label("The computer name and code are on the server computer, in Payroll > Employee logins > Server.", "note"))
        form = QFormLayout()
        self.address = line(setup.get("address"), "For example OFFICE-PC")
        self.code = line(setup.get("code"), "ABCD-EFGH-JKLM-NPQR")
        form.addRow("Server's computer name", self.address)
        form.addRow("Connection code", self.code)
        box.addLayout(form)
        main = button("This computer is the server", self.be_server)
        main.setAutoDefault(False)
        again = setup.get("role") == "client"
        main.setVisible(not again)      # an employee's computer must not become a server by mistake
        box.addLayout(row(main, None, button("Try again" if again else "Connect to the server", self.connect_, True)))

    @safely
    def connect_(self):
        Connection(self.address.text(), self.code.text()).check()
        save_setup(self.folder, role="client", address=self.address.text().strip(), code=self.code.text().strip())
        self.role = "client"
        self.accept()

    def be_server(self, *_):
        if not ask(self, "Use this computer as the server? All data will be kept here, and Payroll will open here. "
                         "Choose this on one computer only."):
            return
        save_setup(self.folder, role="server")
        self.role = "server"
        self.accept()


class Serving(QThread):
    def __init__(self, server):
        super().__init__()
        self.server = server

    def run(self):
        self.server.serve_forever()


def run_server(app, folder, payroll_db):
    """The server program: an icon near the clock, and nothing else."""
    try:
        server = Server(folder, PORT, record_error)
    except OSError:
        return 1                    # already running
    thread = Serving(server)
    icon = QSystemTrayIcon(QIcon(asset("logo.ico")))
    icon.setToolTip(f"{MASTER}: server is running")
    menu = QMenu()
    stop = QAction("Stop the server", menu)
    stop.triggered.connect(lambda *_: server.shutdown())
    menu.addAction(stop)
    icon.setContextMenu(menu)
    icon.show()

    def copies(*_):
        try:
            daily_copies(folder, payroll_db)
        except Exception:
            record_error()

    timer = QTimer()
    timer.timeout.connect(copies)
    timer.start(3_600_000)
    copies()
    thread.finished.connect(app.quit)
    thread.start()
    app.exec_()
    icon.hide()
    server.server_close()
    thread.wait(3000)
    return 0
