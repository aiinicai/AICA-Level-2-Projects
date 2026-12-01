"""Automatic dependency installer.

Called first thing by main.py so that a user who has only Python installed
can run the project with a single command - no manual `pip install` needed.
"""
from __future__ import annotations

import importlib
import subprocess
import sys

# import-name -> pip requirement spec
REQUIRED = {
    "pandas": "pandas>=2.0",
    "openpyxl": "openpyxl>=3.1",
    "pptx": "python-pptx>=0.6.23",
}

MIN_PYTHON = (3, 9)


def _can_import(name: str) -> bool:
    try:
        importlib.import_module(name)
        return True
    except ImportError:
        return False


def _pip_install(spec: str) -> bool:
    """Try several pip strategies (normal, --user, --break-system-packages)."""
    base = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", spec]
    for extra in ([], ["--user"], ["--break-system-packages"]):
        proc = subprocess.run(base + extra, capture_output=True, text=True)
        if proc.returncode == 0:
            return True
    print(proc.stderr.strip()[-600:])
    return False


def _pip_healthy() -> bool:
    # 'pip --version' is not enough: a half-synced pip still prints its version but fails on install
    return subprocess.run([sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "pip"],
                          capture_output=True, text=True).returncode == 0


def _repair_pip() -> bool:
    """Damaged pip (e.g. files half-synced by OneDrive or blocked by antivirus): try to re-create it."""
    subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"], capture_output=True, text=True)
    return _pip_healthy()


def ensure_packages(verbose: bool = True) -> None:
    if sys.version_info < MIN_PYTHON:
        sys.exit(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ is required "
                 f"(found {sys.version.split()[0]}). Please install a newer Python.")
    missing = [(imp, spec) for imp, spec in REQUIRED.items() if not _can_import(imp)]
    if not missing:
        if verbose:
            print("[setup] All required libraries are already installed.")
        return
    if not _pip_healthy() and not _repair_pip():
        sys.exit("[setup] pip (the Python installer) is damaged in this environment. This often happens when the folder is "
                 "inside OneDrive or an antivirus blocks files.\n"
                 "        Fix: delete the folder  %LOCALAPPDATA%\\MIS_Automation_Dashboard  and double-click the launcher again, "
                 "or move this project to  C:\\MIS_Automation  (outside OneDrive).")
    for imp, spec in missing:
        if verbose:
            print(f"[setup] Installing {spec} ...")
        if not _pip_install(spec):
            sys.exit(f"[setup] Could not install '{spec}'. Check your internet connection "
                     f"and run:  python -m pip install {spec}")
    importlib.invalidate_caches()
    still = [imp for imp, _ in missing if not _can_import(imp)]
    if still:
        sys.exit(f"[setup] Libraries still missing after install: {still}")
    if verbose:
        print("[setup] Libraries installed successfully.")
