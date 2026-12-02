"""Application entry point for GENIUS FINANCIAL STATEMENT PREPARATION UTILITY."""
import sys
from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox
from app.config import APP_TITLE, get_data_paths, setup_logging
from app.db.database import DatabaseManager
from app.db.repository import Repository
from app.ui.context import AppContext
from app.ui.main_window import MainWindow
from app.ui.theme import LIGHT_THEME_QSS


def main() -> int:
    paths = get_data_paths()
    logger = setup_logging(paths["logs_dir"])
    logger.info("Starting %s", APP_TITLE)

    db = DatabaseManager(paths["db_file"])
    repo = Repository(db)

    app = QApplication(sys.argv)
    app.setStyleSheet(LIGHT_THEME_QSS)

    # Optional Password Protection (Section 22)
    saved_pw = repo.get_setting("app_password", "")
    if saved_pw:
        pw, ok = QInputDialog.getText(
            None, APP_TITLE, "Enter application password:", QLineEdit.EchoMode.Password
        )
        if not ok or pw != saved_pw:
            QMessageBox.critical(None, "Access Denied", "Invalid password.")
            return 1

    ctx = AppContext(db=db, repo=repo, paths=paths, logger=logger)
    win = MainWindow(ctx)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
