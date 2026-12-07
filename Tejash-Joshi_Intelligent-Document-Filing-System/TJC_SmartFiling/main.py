"""TJC SmartFiling - application entry point."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def secure_data_dir(path: Path) -> None:
    """The data folder lives under %LOCALAPPDATA%, which Windows already restricts to the user, SYSTEM and
    administrators. ACLs are deliberately not rewritten (doing so can lock the application out of its own
    database). On other systems the folder is made owner-only."""
    if os.name != "nt":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def main() -> int:
    from utils.logging_utils import setup_logging
    from utils.paths import data_dir
    log = setup_logging()
    secure_data_dir(data_dir())

    from database.database_manager import Database, load_settings
    from core.recovery_engine import RecoveryEngine
    db = Database()
    settings = load_settings(db)
    if settings.get("backup_on_start", True):
        try:
            db.backup(settings.get("backup_dir") or None, int(settings.get("backup_keep", 10)))
        except Exception:
            log.exception("startup backup failed")
    rep = RecoveryEngine(db).recover()

    from PySide6.QtWidgets import QApplication, QMessageBox
    from PySide6.QtGui import QIcon
    from ui.app_context import AppContext
    from ui.main_window import MainWindow
    from ui.theme import STYLE
    from utils.paths import resource_dir

    app = QApplication(sys.argv)
    app.setApplicationName("TJC SmartFiling")
    app.setStyleSheet(STYLE)
    icon = resource_dir() / "assets" / "app.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    ctx = AppContext(db)
    win = MainWindow(ctx)
    win.show()
    if rep.examined:
        QMessageBox.information(win, "Recovery", f"{rep.examined} file operation(s) interrupted last time were resolved: "
                                                 f"{rep.completed} completed, {rep.rolled_back} rolled back (originals kept)."
                                + ("\nNeeds attention:\n" + "\n".join(rep.needs_attention) if rep.needs_attention else ""))
    if "--smoke-test" in sys.argv:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1500, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
