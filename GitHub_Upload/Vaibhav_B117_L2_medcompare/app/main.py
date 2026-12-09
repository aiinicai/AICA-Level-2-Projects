"""MedCompare entry point.

    python -m app.main                      start the app (source)
    MedCompare.exe                          start the app (packaged)
    ... --selftest [--selftest-log FILE]    run the smoke test and exit 0/1
    ... --cli report.pdf [more.pdf]         plain-text extraction (no window)
"""
from __future__ import annotations

import multiprocessing
import os
import sys


def _arg_value(argv: list[str], flag: str) -> str | None:
    if flag in argv:
        i = argv.index(flag)
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


def main(argv: list[str] | None = None) -> int:
    multiprocessing.freeze_support()                      # required for PyInstaller on Windows
    for name in ("stdout", "stderr"):                     # a windowed exe has no console: libraries that print must not crash
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    argv = list(sys.argv[1:] if argv is None else argv)
    os.environ.setdefault("MPLBACKEND", "Agg")

    from app.bootstrap import ensure_dependencies

    if not ensure_dependencies():
        return 2

    from core import netguard

    netguard.install()                                    # first thing: nothing below can reach a network

    if "--selftest" in argv:
        from app.selftest import run

        log = _arg_value(argv, "--selftest-log") or os.path.join(os.environ.get("TEMP", "."), "medcompare_selftest.txt")
        return run(log)
    if "--cli" in argv:
        from core.cli import main as cli_main

        return cli_main([a for a in argv if a != "--cli"])

    from core.logutil import setup_logging

    setup_logging()
    from PySide6.QtWidgets import QApplication

    from app.ui.main_window import MainWindow

    app = QApplication(sys.argv[:1])
    app.setApplicationName("MedCompare")
    icon = _icon()
    if icon is not None:
        app.setWindowIcon(icon)
    win = MainWindow()
    if icon is not None:
        win.setWindowIcon(icon)
    win.show()
    return app.exec()


def _icon():
    try:
        from PySide6.QtGui import QIcon

        from core import paths

        p = paths.resource_path("assets", "icon.ico")
        return QIcon(str(p)) if p.exists() else None
    except Exception:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
