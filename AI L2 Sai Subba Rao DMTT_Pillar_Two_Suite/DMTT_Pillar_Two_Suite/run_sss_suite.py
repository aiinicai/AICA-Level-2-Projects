"""Launcher: installs missing libraries on first run, then starts the DMTT Pillar Two Suite.

Usage:  python run_sss_suite.py            start the app
        python run_sss_suite.py --selftest  load sample data, open every screen, click the export buttons
"""
import importlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))

REQUIRED = {"PySide6": "PySide6", "qtawesome": "qtawesome", "matplotlib": "matplotlib", "openpyxl": "openpyxl",
            "reportlab": "reportlab", "docx": "python-docx", "pptx": "python-pptx", "requests": "requests", "PIL": "pillow"}


def in_venv():
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix) or bool(os.environ.get("VIRTUAL_ENV"))


def ensure_libraries():
    missing = []
    for mod, pkg in REQUIRED.items():
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(pkg)
    if not missing:
        return
    print("Installing missing libraries (first run only):", ", ".join(missing), flush=True)
    cmd = [sys.executable, "-m", "pip", "install"] + ([] if in_venv() else ["--user"]) + missing
    r = subprocess.run(cmd)
    if r.returncode != 0:
        print("\nCould not install the libraries automatically. Run:\n  " + " ".join(cmd), flush=True)
        sys.exit(1)
    importlib.invalidate_caches()


def main():
    ensure_libraries()
    if "--selftest" in sys.argv:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from sss_dmtt.ui import selftest
        sys.exit(selftest())
    from sss_dmtt.ui import run_gui
    sys.exit(run_gui())


if __name__ == "__main__":
    main()
