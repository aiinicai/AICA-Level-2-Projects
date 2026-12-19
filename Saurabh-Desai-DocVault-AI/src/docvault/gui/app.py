"""Application entry point."""
from __future__ import annotations

import logging
import sys
import traceback

from .. import APP_NAME


def _setup_logging(paths):
    from logging.handlers import RotatingFileHandler
    h = RotatingFileHandler(paths.logs / "docvault.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.INFO)


def main(argv=None) -> int:
    args = list(argv or sys.argv)
    if "--self-test" in args:
        from ..selftest import run_self_test
        i = args.index("--self-test")
        out = args[i + 1] if i + 1 < len(args) else "docvault_selftest.json"
        return run_self_test(out)

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox, QSplashScreen
    from PySide6.QtGui import QPixmap

    from ..app_paths import AppPaths, resource_path
    from ..core.context import AppContext
    from ..util import mask_text
    from . import theme
    from .main_window import MainWindow

    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName("DocVaultAI")
    app = QApplication(argv or sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(theme.stylesheet("dark"))
    splash = None
    sp = resource_path("assets", "splash.png")
    if sp.exists():
        splash = QSplashScreen(QPixmap(str(sp)))
        splash.show()
        splash.showMessage("Initialising local database and classifier…", Qt.AlignBottom | Qt.AlignHCenter, Qt.white)
        app.processEvents()
    try:
        paths = AppPaths.default()
        _setup_logging(paths)
        ctx = AppContext(paths)
    except Exception as exc:
        QMessageBox.critical(None, APP_NAME, f"DocVault AI could not start:\n{exc}")
        return 1

    def excepthook(t, v, tb):
        logging.getLogger("docvault").error("Unhandled: %s", mask_text("".join(traceback.format_exception(t, v, tb))))
        try:
            from ..core.audit_log import record_exception
            record_exception(ctx.db, "system", f"Unexpected error: {t.__name__}", "", "".join(traceback.format_exception(t, v, tb)))
        except Exception:
            pass
        QMessageBox.warning(None, APP_NAME, f"An unexpected error occurred ({t.__name__}). It has been recorded in the "
                                            "Exception Centre; the application will continue.")
    sys.excepthook = excepthook
    win = MainWindow(ctx)
    win.show()
    if splash:
        splash.finish(win)
    rc = app.exec()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
