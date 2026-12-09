"""
Upasthiti desktop app (this is what Upasthiti.exe runs).

  Upasthiti.exe            start the server for the office and open the Upasthiti window
  Upasthiti.exe --server   server only, no window (for a PC that just serves the others)

What happens on start:
  1. The database tables are created / updated if needed.
  2. If there is no Admin user yet, a small form asks for one.
  3. The web server starts in the background (other office PCs open it in their browser at
     the address shown in the window's toolbar), with the daily automatic backup.
     If Upasthiti is already running on this PC, the window simply connects to it.
  4. The Upasthiti window opens.

Closing the window asks whether to keep Upasthiti running for the other PCs (it then sits
in the system tray, near the clock) or to stop it.
"""
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "upasthiti.settings")
APP_TITLE = "Upasthiti — Attendance, Leave & Compliance, reconciled."


def resource(*parts) -> Path:
    """A file shipped with the app (inside the .exe bundle when frozen)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath(*parts)


def port_in_use(port) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def prepare_django():
    import django
    django.setup()
    from django.core.management import call_command
    call_command("migrate", interactive=False, verbosity=0)


def start_server(host, port):
    from waitress import serve
    from core.backup import start_scheduler
    from upasthiti.wsgi import application
    start_scheduler()
    t = threading.Thread(target=serve, args=(application,), kwargs={"host": host, "port": port, "threads": 12},
                         name="upasthiti-server", daemon=True)
    t.start()
    for _ in range(50):                      # wait until it answers (max ~10 s)
        if port_in_use(port):
            break
        time.sleep(0.2)


def server_only():
    from run_server import main
    main()


# ================================================================ window
def run_window():
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QAction, QIcon
    from PySide6.QtWebEngineCore import QWebEngineProfile
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QLabel,
                                   QLineEdit, QMainWindow, QMessageBox, QSystemTrayIcon, QToolBar, QMenu)

    app = QApplication(sys.argv)
    app.setApplicationName("Upasthiti")
    app.setQuitOnLastWindowClosed(False)
    icon = QIcon(str(resource("core", "static", "core", "img", "upasthiti.ico")))
    app.setWindowIcon(icon)
    app.setStyleSheet("""
        QWidget { font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 10pt; color: #0F172A; }
        QMainWindow, QDialog { background: #F4F5FA; }
        QToolBar { background: #FFFFFF; border: none; border-bottom: 1px solid #E2E8F0; padding: 4px 8px; spacing: 6px; }
        QToolButton { padding: 5px 10px; border-radius: 8px; }
        QToolButton:hover { background: #EEF0FB; }
        QLineEdit { padding: 6px 8px; border: 1px solid #CBD5E1; border-radius: 8px; background: white; }
        QPushButton { padding: 6px 14px; border-radius: 8px; background: #1E2A78; color: white; border: none; }
        QPushButton:hover { background: #2B3A99; }
        QLabel#net { color: #B45309; padding-left: 10px; }
    """)

    from django.conf import settings
    host = settings.CFG.get("server", "host", fallback="0.0.0.0")
    port = settings.CFG.getint("server", "port", fallback=8000)
    from run_server import local_ip

    try:
        prepare_django()
    except Exception as ex:                               # database not reachable, bad config.ini …
        QMessageBox.critical(None, "Upasthiti", f"Upasthiti could not open its database.\n\n{ex}\n\n"
                                                 f"Check config.ini in:\n{settings.APP_DIR}")
        return 1

    # ---- first Admin user
    from django.contrib.auth.models import User
    if not User.objects.filter(is_superuser=True).exists():
        dlg = QDialog()
        dlg.setWindowTitle("Upasthiti — create the Admin user")
        form = QFormLayout(dlg)
        form.addRow(QLabel("<b>Welcome to Upasthiti.</b><br>Create the first Admin user. Keep the password safe."))
        user, pw1, pw2 = QLineEdit("admin"), QLineEdit(), QLineEdit()
        pw1.setEchoMode(QLineEdit.Password)
        pw2.setEchoMode(QLineEdit.Password)
        form.addRow("User name", user)
        form.addRow("Password", pw1)
        form.addRow("Password again", pw2)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        form.addRow(box)
        box.rejected.connect(dlg.reject)

        def create():
            from django.contrib.auth.password_validation import ValidationError, validate_password
            if pw1.text() != pw2.text():
                QMessageBox.warning(dlg, "Upasthiti", "The two passwords are different.")
                return
            try:
                validate_password(pw1.text())
            except ValidationError as e:
                QMessageBox.warning(dlg, "Upasthiti", "\n".join(e.messages))
                return
            if not user.text().strip():
                return
            User.objects.create_superuser(user.text().strip(), "", pw1.text())
            dlg.accept()
        box.accepted.connect(create)
        if dlg.exec() != QDialog.Accepted:
            return 0

    owns_server = not port_in_use(port)
    if owns_server:
        start_server(host, port)
    url = f"http://127.0.0.1:{port}/"
    office_url = f"http://{local_ip()}:{port}"

    win = QMainWindow()
    win.setWindowTitle(APP_TITLE)
    win.resize(1440, 900)
    view = QWebEngineView()
    win.setCentralWidget(view)
    view.titleChanged.connect(lambda t: win.setWindowTitle(f"{t} · Upasthiti" if t and "Upasthiti" not in t else APP_TITLE))

    bar = QToolBar()
    bar.setMovable(False)
    win.addToolBar(bar)
    for text, fn in (("‹ Back", view.back), ("Reload", view.reload), ("Home", lambda: view.load(QUrl(url)))):
        a = QAction(text, win)
        a.triggered.connect(fn)
        bar.addAction(a)
    a = QAction("Open in browser", win)
    a.triggered.connect(lambda: webbrowser.open(view.url().toString()))
    bar.addAction(a)
    net = QLabel(f"Other office PCs: {office_url}" if owns_server else "Connected to Upasthiti already running on this PC")
    net.setObjectName("net")
    bar.addWidget(net)

    # downloads (Excel, PowerPoint, backups): ask where to save
    def on_download(item):
        path, _ = QFileDialog.getSaveFileName(win, "Save file", str(Path.home() / "Downloads" / item.downloadFileName()))
        if path:
            item.setDownloadDirectory(str(Path(path).parent))
            item.setDownloadFileName(Path(path).name)
            item.accept()
            item.isFinishedChanged.connect(lambda: win.statusBar().showMessage(f"Saved {path}", 8000))
        else:
            item.cancel()
    QWebEngineProfile.defaultProfile().downloadRequested.connect(on_download)

    # tray: keeps the server running when the window is closed
    tray = QSystemTrayIcon(icon)
    tray.setToolTip(f"Upasthiti is running · {office_url}")
    menu = QMenu()
    show_act, quit_act = QAction("Open Upasthiti", menu), QAction("Stop Upasthiti", menu)
    show_act.triggered.connect(lambda: (win.showNormal(), win.activateWindow()))

    stopping = {"now": False}            # set when the user chose to stop: closing then asks nothing

    def stop_now():
        stopping["now"] = True
        tray.hide()
        app.quit()

    def really_quit():
        if owns_server and QMessageBox.question(
                win, "Stop Upasthiti", "Stop Upasthiti? People using it from other PCs will be disconnected.") != QMessageBox.Yes:
            return
        stop_now()
    quit_act.triggered.connect(really_quit)
    menu.addAction(show_act)
    menu.addAction(quit_act)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: (win.showNormal(), win.activateWindow())
                           if reason == QSystemTrayIcon.Trigger else None)
    if owns_server:
        tray.show()

    def close_event(ev):
        if stopping["now"] or not owns_server:
            ev.accept()
            stop_now()
            return
        box = QMessageBox(win)
        box.setWindowTitle("Upasthiti")
        box.setText("Keep Upasthiti running for the other office PCs?")
        box.setInformativeText("It will wait in the system tray (near the clock). Right-click the icon there to stop it.")
        keep = box.addButton("Keep running", QMessageBox.AcceptRole)
        stop = box.addButton("Stop Upasthiti", QMessageBox.DestructiveRole)
        box.addButton("Cancel", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() == keep:
            ev.ignore()
            win.hide()
            tray.showMessage("Upasthiti", f"Still running for the office at {office_url}", QSystemTrayIcon.Information, 4000)
        elif box.clickedButton() == stop:
            ev.accept()
            stop_now()
        else:
            ev.ignore()
    win.closeEvent = close_event

    snap = os.environ.get("UPASTHITI_SNAPSHOT")          # testing aid: save a picture of the window, then quit
    if snap:
        from PySide6.QtCore import QTimer
        view.loadFinished.connect(lambda ok: QTimer.singleShot(1500, lambda: (win.grab().save(snap), stop_now())))
    view.load(QUrl(url))
    win.show()
    return app.exec()


def main():
    if "--server" in sys.argv:
        server_only()
        return
    code = run_window()
    # The web server runs in background threads; end the whole program now that the window
    # has been closed (database connections are closed first).
    try:
        from django.db import connections
        connections.close_all()
    except Exception:              # noqa: BLE001 - closing anyway
        pass
    os._exit(code or 0)


if __name__ == "__main__":
    main()
