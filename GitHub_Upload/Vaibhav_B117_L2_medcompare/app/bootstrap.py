"""Source-run only: offer to pip-install missing packages. Standard library only (imported before anything else).

Never active in the frozen exe, which bundles everything.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

# import name -> pip name
REQUIRED = {
    "PySide6": "PySide6-Essentials", "pypdfium2": "pypdfium2", "pdfplumber": "pdfplumber", "rapidocr": "rapidocr",
    "onnxruntime": "onnxruntime", "cv2": "opencv-python-headless", "numpy": "numpy", "PIL": "Pillow", "rapidfuzz": "rapidfuzz",
    "dateutil": "python-dateutil", "xlsxwriter": "XlsxWriter", "reportlab": "reportlab", "matplotlib": "matplotlib",
}


def missing_packages() -> list[str]:
    return [pip for mod, pip in REQUIRED.items() if importlib.util.find_spec(mod) is None]


def _ask(message: str) -> bool:
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        ok = messagebox.askyesno("MedCompare: missing packages", message)
        root.destroy()
        return bool(ok)
    except Exception:
        try:
            return input(message + " [y/N] ").strip().lower().startswith("y")
        except Exception:
            return False


def ensure_dependencies() -> bool:
    """True when everything is importable (after an optional, user-approved install)."""
    if getattr(sys, "frozen", False):
        return True
    miss = missing_packages()
    if not miss:
        return True
    req = Path(__file__).resolve().parent.parent / "requirements.txt"
    msg = ("These packages are missing:\n\n  " + "\n  ".join(miss) +
           "\n\nInstall them now with pip? (This needs an internet connection once; MedCompare itself never uses the network.)")
    if not _ask(msg):
        print("Missing packages:", ", ".join(miss), file=sys.stderr)
        return False
    cmd = [sys.executable, "-m", "pip", "install", "-r", str(req)] if req.exists() else [sys.executable, "-m", "pip", "install", *miss]
    rc = subprocess.call(cmd)
    importlib.invalidate_caches()
    return rc == 0 and not missing_packages()
