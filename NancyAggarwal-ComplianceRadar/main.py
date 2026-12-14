"""Entry point for ComplianceRadar with first-run dependency bootstrap."""

from __future__ import annotations

import importlib.util
import logging
import os
import subprocess
import sys
from pathlib import Path

REQUIRED_PACKAGES = [
    ("PyQt6", "PyQt6"),
    ("reportlab", "reportlab"),
    ("pydantic", "pydantic"),
    ("simpleeval", "simpleeval"),
    ("matplotlib", "matplotlib"),
    ("openpyxl", "openpyxl"),
]


def _missing_packages() -> list[str]:
    return [pkg for mod, pkg in REQUIRED_PACKAGES if importlib.util.find_spec(mod) is None]


def _bootstrap_dependencies() -> None:
    """Check for missing libraries on first launch and offer automatic installation."""
    if getattr(sys, "frozen", False):
        return

    missing = _missing_packages()
    if not missing:
        return

    req_file = Path(__file__).resolve().parent / "requirements.txt"
    msg = (
        f"ComplianceRadar is missing required packages: {', '.join(missing)}.\n\n"
        f"Install them automatically using:\n  {sys.executable} -m pip install -r {req_file.name}?"
    )

    install_confirmed = False
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        install_confirmed = messagebox.askyesno("ComplianceRadar – First-Run Setup", msg)
        root.destroy()
    except Exception:
        ans = input(f"{msg} [y/N]: ").strip().lower()
        install_confirmed = ans in ("y", "yes")

    if not install_confirmed:
        print("Cannot launch without required dependencies. Run: pip install -r requirements.txt")
        sys.exit(1)

    cmd = [sys.executable, "-m", "pip", "install", "-r", str(req_file)]
    subprocess.check_call(cmd)
    # Restart application cleanly with newly installed packages
    os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])


def main() -> int:
    _bootstrap_dependencies()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    from PyQt6.QtWidgets import QApplication
    from app.ui.main_window import MainWindow
    from app.ui.styles import APP_QSS

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_QSS)

    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
