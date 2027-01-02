"""Shardul House - Payroll Simplified and Employee Services. Start the software from this file."""
import os
import shutil
import sys
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

from payroll import starter
from payroll.database import Database, data_folder
from payroll.service import Problem
from payroll.ui.common import STYLE, asset, record_error, warn
from payroll.ui.login import Setup, SignIn
from payroll.ui.window import MainWindow
from services.connection import Connection
from services.setup import desktop_shortcut, ensure_server, own_server, read_setup, save_setup, use_own_icon
from services.store import Store
from services.ui.employee import EmployeeSignIn, EmployeeWindow
from services.ui.launcher import MASTER, PAYROLL, ChooseRole, Home, run_server


def unexpected(kind, error, trace):
    """Nothing should close the software without a word."""
    try:
        raise error
    except BaseException:
        record_error()
    warn(None, f"Something went wrong. Details are saved in:\n{data_folder() / 'errors.txt'}")


def show_window(app, window):
    app.setQuitOnLastWindowClosed(True)
    window.showMaximized()
    app.exec_()
    app.setQuitOnLastWindowClosed(False)


def payroll_module(app, db, store, beside):
    first = SignIn(db) if db.get("security") else Setup(db, beside / "starter_data.json")
    if first.exec_():
        show_window(app, MainWindow(db, first.master, store))


def employee_module(app, connection):
    """False when the employee closed the sign in window."""
    first = EmployeeSignIn(connection)
    if not first.exec_():
        return False
    try:
        window = EmployeeWindow(connection, first.name)
    except Problem as problem:
        warn(None, str(problem))
        return True
    show_window(app, window)
    return True


def demo_data(folder, beside):
    """The first time only: puts the fictional demo data in the demo's own data folder."""
    source = Path(getattr(sys, "_MEIPASS", beside)) / "demo_data"
    if not (folder / "payroll.db").exists():
        for name in ("services.db", "payroll.db"):
            shutil.copyfile(source / name, folder / name)


def on_server(app, folder, beside):
    demo_data(folder, beside)
    db = Database(folder / "payroll.db")
    starter.update_existing(db, beside / "starter_data.json")
    store = Store(folder / "services.db")
    shortcut(folder)
    app.setOverrideCursor(Qt.WaitCursor)
    try:
        running = ensure_server(folder, store)
    except OSError:
        record_error()
        running = False
    finally:
        app.restoreOverrideCursor()
    while True:
        home = Home(running)
        if not home.exec_():
            break
        if home.choice == PAYROLL:
            payroll_module(app, db, store, beside)
        else:
            employee_module(app, own_server(folder))
    store.close()
    db.close()
    return 0


def shortcut(folder):
    try:
        desktop_shortcut(folder)
    except Exception:
        record_error()              # only a convenience; the software goes on without it


def main():
    use_own_icon()
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QApplication.setAttribute(Qt.AA_DisableWindowContextHelpButton)
    app = QApplication(sys.argv)
    app.setApplicationName(MASTER)
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(asset("logo.ico")))
    app.setQuitOnLastWindowClosed(False)
    folder = data_folder()
    if "--server" in sys.argv:
        os.chdir(folder)            # so that the program folder can be replaced
        return run_server(app, folder, Database(folder / "payroll.db"))
    sys.excepthook = unexpected
    beside = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    setup = read_setup(folder)
    if not setup.get("role") and (folder / "payroll.db").exists():
        save_setup(folder, role="server")       # Payroll is already in use on this computer
        setup = read_setup(folder)
    if not setup.get("role"):
        first = ChooseRole(folder, setup)
        if not first.exec_():
            return 0
        setup = read_setup(folder)
    if setup["role"] == "server":
        return on_server(app, folder, beside)
    connection = Connection(setup["address"], setup["code"])
    try:
        connection.check()
    except Problem as problem:
        warn(None, str(problem))
        if not ChooseRole(folder, setup).exec_():
            return 0
        setup = read_setup(folder)
        if setup["role"] == "server":
            return on_server(app, folder, beside)
        connection = Connection(setup["address"], setup["code"])
    shortcut(folder)
    while employee_module(app, connection):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
